"""أوامر البوت: اشتراك القناة + نقاط ودعوات + محادثة + قراءة صور/ملفات + توليد + إدارة."""

from __future__ import annotations

import html
import io
import json
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone

from aiogram import Bot, F, Router
from aiogram.enums import ChatAction
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from . import accounts, builders, i18n, prompts, readers, ui
from .ai import AIPool, AIError
from .config import Config
from .db import Database
from .keyboards import (
    admin_kb,
    feedback_kb,
    gate_kb,
    invite_kb,
    main_menu_kb,
    preview_kb,
)
from .quota import cost_for, costs_dict
from .ratelimit import RateLimiter

logger = logging.getLogger(__name__)
router = Router()
router.message.filter(F.chat.type == "private")
router.callback_query.filter(F.message.chat.type == "private")

NO_ACCESS_BANNED = "🚫 <b>حسابك موقوف.</b>\nلو ده حصل بالغلط كلّم الأدمن."

HELP_TEXT = (
    "🧠 <b>أوامر بوت «ذكي»</b>\n\n"
    "💬 <b>محادثة وذكاء:</b>\n"
    "• ابعت أي سؤال مباشرة أو <code>/ask سؤالك</code> — رد ذكي بيفتكر آخر رسايلك.\n"
    "• 🖼️ ابعت <b>صورة</b> (أو صورة كملف) مع سؤال في التعليق — هقراها وأحللها.\n"
    "• 📎 ابعت <b>ملف</b> (PDF · TXT/MD/JSON/CSV/كود · ZIP · APK) — هقراه وأحلله "
    "(تحليل ثابت بدون تشغيل).\n\n"
    "🛠️ <b>توليد:</b>\n"
    "• <code>/app وصف التطبيق</code> — ميني أب HTML كامل بمعاينة ولينك.\n"
    "• <code>/bot وصف البوت</code> — بوت تيليجرام كامل (aiogram 3).\n"
    "• <code>/file وصف الملف</code> — أي ملف (كود، JSON، تقرير…).\n"
    "• <code>/projects</code> — آخر أعمالك.\n\n"
    "🧠 <b>الذاكرة:</b>\n"
    "• <code>/remember حاجة</code> — احفظ معلومة عنك.\n"
    "• <code>/facts</code> — اعرض المحفوظ · <code>/forget رقم</code> — امسح حقيقة.\n"
    "• <code>/clear</code> — امسح ذاكرة المحادثة.\n\n"
    "🎁 <b>النقاط والدعوات:</b>\n"
    "• <code>/credits</code> — رصيدك وتكلفة كل عملية.\n"
    "• <code>/invite</code> — لينك الدعوة، وكل صاحب +{reward} رسالة.\n"
    "• <code>/mini</code> — افتح التطبيق المصغّر (مركز التحكم).\n\n"
    "⚙️ <code>/help</code> — الرسالة دي · <code>/id</code> — رقمك.\n"
    "قيّم أي رد بـ 👍 أو 👎 — التقييمات بتتحول لداتاسِت تدريب."
)


def _short_help() -> str:
    return (
        "<b>أهم الأوامر:</b>\n"
        "💬 ابعت أي سؤال · 📱 <code>/app وصف</code> · 🤖 <code>/bot وصف</code> · "
        "📄 <code>/file وصف</code>\n"
        "🖼️ ابعت صورة أو 📎 ملف (PDF / APK / ZIP / نص) وهحلله\n"
        "🧠 <code>/remember</code> · <code>/facts</code> · <code>/clear</code>\n"
        "🔋 <code>/credits</code> · 🎁 <code>/invite</code> · 📱 <code>/mini</code> · "
        "❓ <code>/help</code>"
    )


# ────────────────────────── helpers ──────────────────────────

def _is_admin(user_id: int, config: Config) -> bool:
    return user_id in config.admin_ids


def _https(config: Config) -> bool:
    return config.public_url.startswith("https://")


def _mini_url(config: Config) -> str:
    return config.mini_app_url if _https(config) else ""


def _channel_link(config: Config) -> str:
    return config.required_channel_url or accounts.channel_url(config.required_channel)


def _invite_urls(user_id: int, config: Config, runtime: dict) -> tuple[str, str]:
    username = runtime.get("bot_username") or config.bot_username
    link = accounts.referral_link(username, user_id) or config.public_url
    share = accounts.share_url(link, accounts.referral_share_text(config.referral_credits))
    return link, share


def _main_menu(user_id: int, config: Config, runtime: dict) -> object:
    _, share = _invite_urls(user_id, config, runtime)
    admin_url = f"{config.public_url}/admin/" if (_https(config) and _is_admin(user_id, config)) else ""
    return main_menu_kb(share, _mini_url(config), admin_url)


async def _send_long(message: Message, text: str, reply_markup=None) -> None:
    """يبعت رد الذكاء الاصطناعي كنص خام (بدون HTML) عشان ميتكسرش."""
    parts = builders.split_long(text)
    for index, part in enumerate(parts):
        await message.answer(
            part,
            parse_mode=None,
            reply_markup=reply_markup if index == len(parts) - 1 else None,
        )


async def _typing(message: Message) -> None:
    try:
        await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING)
    except Exception:  # فشل الإشعار مش مشكلة
        pass


async def _channel_status(bot: Bot, channel: str, user_id: int) -> bool | None:
    """True مشترك، False مش مشترك، None فشل التحقق (إعدادات/شبكة)."""
    if not channel:
        return True
    try:
        member = await bot.get_chat_member(channel, user_id)
    except Exception as exc:
        logger.warning("فشل التحقق من الاشتراك في القناة %s: %s", channel, exc)
        return None
    return accounts.channel_member_ok(getattr(member, "status", None))


def _gate_text(config: Config, error: bool = False) -> str:
    if error:
        return (
            "⚠️ مش قادر أتأكد من اشتراكك في القناة دلوقتي.\n"
            "جرّب تاني بعد شوية أو كلّم الأدمن."
        )
    return (
        "📢 <b>خطوة أخيرة قبل ما تبدأ!</b>\n\n"
        "علشان تستخدم <b>ذكي</b> لازم تكون مشترك في قناتنا:\n"
        f"<code>{html.escape(config.required_channel)}</code>\n\n"
        "اضغط «اشترك في القناة» وبعدين «✅ تحققت من الاشتراك»."
    )


def _gate_markup(config: Config):
    return gate_kb(_channel_link(config))


async def _guard_message(message: Message, bot: Bot, config: Config, db: Database) -> dict | None:
    """يتأكد إن المستخدم مش موقوف ومشترك في القناة المطلوبة (لو مفعّلة)."""
    from_user = message.from_user
    if from_user is None:
        return None
    user, _ = await db.ensure_user(
        from_user.id, from_user.username or "", from_user.first_name or "", config.welcome_credits
    )
    if user["banned"]:
        await message.answer(NO_ACCESS_BANNED)
        return None
    if config.required_channel and not _is_admin(from_user.id, config):
        status = await _channel_status(bot, config.required_channel, from_user.id)
        if not status:
            await message.answer(_gate_text(config, error=status is None), reply_markup=_gate_markup(config))
            return None
    return user


async def _guard_callback(callback: CallbackQuery, bot: Bot, config: Config, db: Database) -> dict | None:
    from_user = callback.from_user
    user, _ = await db.ensure_user(
        from_user.id, from_user.username or "", from_user.first_name or "", config.welcome_credits
    )
    if user["banned"]:
        await callback.answer("حسابك موقوف.", show_alert=True)
        return None
    if config.required_channel and not _is_admin(from_user.id, config):
        status = await _channel_status(bot, config.required_channel, from_user.id)
        if not status:
            await callback.answer("لازم تكون مشترك في القناة الأول.", show_alert=True)
            if callback.message:
                await callback.message.answer(
                    _gate_text(config, error=status is None), reply_markup=_gate_markup(config)
                )
            return None
    return user


async def _rate_ok(message: Message, user: dict, config: Config, limiter: RateLimiter) -> bool:
    if _is_admin(user["user_id"], config):
        return True
    allowed, reason = limiter.check(user["user_id"])
    if not allowed:
        await message.answer(
            "⏳ " + html.escape(reason) + f"\nرصيدك الحالي: <b>{user['credits']}</b> رسالة."
        )
    return allowed


async def _charge(
    message: Message, user: dict, action: str, config: Config, db: Database, runtime: dict
) -> int:
    """يحجز تكلفة العملية من الرصيد. يرجع التكلفة المخصومة، أو -1 لو الرصيد مش كافي."""
    if _is_admin(user["user_id"], config):
        return 0
    cost = cost_for(config.costs, action)
    if cost <= 0:
        return 0
    if user["credits"] < cost or not await db.try_spend(user["user_id"], cost):
        _, share = _invite_urls(user["user_id"], config, runtime)
        await message.answer(
            "🔋 <b>رصيدك خلص!</b>\n\n"
            "علشان تكمّل لازم تدعو صحابك — كل صاحب يشترك ويستخدم البوت "
            f"تكسب <b>+{config.referral_credits} رسالة</b> 🎁\n"
            f"العملية دي محتاجة <b>{cost}</b> رسالة، واللي معاك <b>{user['credits']}</b>.",
            reply_markup=invite_kb(share, _mini_url(config)),
        )
        return -1
    return cost


async def _refund(db: Database, user_id: int, charge: int) -> None:
    if charge > 0:
        await db.add_credits(user_id, charge)


async def _after_success(
    bot: Bot,
    message: Message,
    user: dict,
    action: str,
    charge: int,
    config: Config,
    db: Database,
    runtime: dict,
) -> None:
    """بعد نجاح أي عملية مدفوعة: تسجيل الاستخدام + تأكيد الإحالة + تنبيه الرصيد."""
    user_id = user["user_id"]
    remaining: int | None = None
    if charge > 0:
        await db.record_usage(user_id, action, charge)
        fresh = await db.get_user(user_id)
        remaining = int(fresh["credits"]) if fresh else max(0, int(user["credits"]) - charge)

    awarded = await db.confirm_referral(user_id, config.referral_credits)
    if awarded:
        referrer_id, reward = awarded
        try:
            await bot.send_message(
                referrer_id,
                "🎉 <b>صاحبك اللي دعوته بدأ يستخدم البوت!</b>\n"
                f"كسبت <b>+{reward} رسالة</b> 🎁 استمتع بيها.",
            )
        except Exception as exc:
            logger.info("تعذر إشعار الداعي %s: %s", referrer_id, exc)

    if remaining is not None and remaining <= 2:
        _, share = _invite_urls(user_id, config, runtime)
        await message.answer(
            f"🔋 فاضل لك <b>{remaining}</b> رسالة بس.\n"
            f"ادعُ صحابك — كل صاحب +{config.referral_credits} رسالة:",
            reply_markup=invite_kb(share, _mini_url(config)),
        )


async def _save_project(
    config: Config,
    db: Database,
    user_id: int,
    kind: str,
    title: str,
    filename: str,
    content: str,
) -> dict:
    workdir = config.workspace_dir / f"u{user_id}" / builders.unique_dir_name(kind, title)
    workdir.mkdir(parents=True, exist_ok=True)
    file_path = (workdir / filename).resolve()
    file_path.relative_to(config.workspace_dir.resolve())  # حماية من الخروج من المجلد
    file_path.write_text(content, encoding="utf-8")

    token = secrets.token_urlsafe(12)
    rel_path = file_path.relative_to(config.workspace_dir.resolve()).as_posix()
    project_id = await db.add_project(user_id, kind, title[:120], rel_path, token)
    return {"id": project_id, "token": token, "rel_path": rel_path, "file_path": file_path}


def _short(text: str, limit: int = 80) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


async def _download(bot: Bot, file_id: str) -> bytes:
    buffer = io.BytesIO()
    returned = await bot.download(file_id, destination=buffer)
    data = buffer.getvalue()
    if not data and hasattr(returned, "getvalue"):
        data = returned.getvalue()
    return data


# ────────────────────────── أوامر عامة ──────────────────────────

@router.message(CommandStart())
async def cmd_start(
    message: Message,
    command: CommandObject,
    bot: Bot,
    config: Config,
    db: Database,
    runtime: dict,
    ai: AIPool,
) -> None:
    from_user = message.from_user
    if from_user is None:
        return
    referred_by = accounts.parse_referral_payload(command.args)
    user, is_new = await db.ensure_user(
        from_user.id,
        from_user.username or "",
        from_user.first_name or "",
        config.welcome_credits,
        referred_by=referred_by,
    )
    if user["banned"]:
        await message.answer(NO_ACCESS_BANNED)
        return

    if config.required_channel and not _is_admin(from_user.id, config):
        status = await _channel_status(bot, config.required_channel, from_user.id)
        if not status:
            await message.answer(
                _gate_text(config, error=status is None), reply_markup=_gate_markup(config)
            )
            return

    if is_new:
        name = html.escape(from_user.first_name or "يا فندم")
        intro = (
            f"أهلًا بيك {name} 👋\n"
            "أنا <b>ذكي</b> — مساعد ذكاء اصطناعي: بجاوب على أسئلتك، بقرا الصور والملفات، "
            "وبابني لك تطبيقات وبوتات وملفات.\n\n"
            f"🎁 هديتك: <b>{config.welcome_credits} رسالة</b> مجانية.\n"
            f"وكل صاحب تدعوه: <b>+{config.referral_credits} رسالة</b>."
        )
        await message.answer(intro)
    fresh = await db.get_user(from_user.id) or user
    text, markup = await _home_payload(fresh, config, db, ai)
    await message.answer(text, reply_markup=markup)


@router.message(Command("help"))
async def cmd_help(message: Message, bot: Bot, config: Config, db: Database, runtime: dict) -> None:
    user = await _guard_message(message, bot, config, db)
    if user is None:
        return
    await message.answer(
        ui.help_text(config.referral_credits),
        reply_markup=ui.help_kb(),
    )


@router.message(Command("id"))
async def cmd_id(message: Message) -> None:
    if message.from_user is None:
        return
    await message.answer(f"رقمك: <code>{message.from_user.id}</code>")


@router.message(Command("credits"))
async def cmd_credits(message: Message, bot: Bot, config: Config, db: Database, runtime: dict) -> None:
    user = await _guard_message(message, bot, config, db)
    if user is None:
        return
    fresh = await db.get_user(user["user_id"]) or user
    costs = costs_dict(config.costs)
    balance = "♾️ غير محدود (أدمن)" if _is_admin(user["user_id"], config) else f"{fresh['credits']} رسالة"
    lines = [
        f"🔋 <b>رصيدك: {balance}</b>",
        f"👥 إحالات ناجحة: <b>{fresh['referral_count']}</b>",
        "",
        "<b>تكلفة العمليات:</b>",
    ]
    for action, cost in costs.items():
        lines.append(f"• {accounts.ACTION_NAMES.get(action, action)}: <b>{cost}</b>")
    lines += [
        "",
        f"🎁 كل صاحب تدعوه: <b>+{config.referral_credits} رسالة</b>",
        "📌 <code>/invite</code> يجيبلك لينك الدعوة · <code>/mini</code> يفتح مركز التحكم.",
    ]
    _, share = _invite_urls(user["user_id"], config, runtime)
    await message.answer("\n".join(lines), reply_markup=invite_kb(share, _mini_url(config)))


@router.message(Command("invite"))
async def cmd_invite(message: Message, bot: Bot, config: Config, db: Database, runtime: dict) -> None:
    user = await _guard_message(message, bot, config, db)
    if user is None:
        return
    fresh = await db.get_user(user["user_id"]) or user
    link, share = _invite_urls(user["user_id"], config, runtime)
    text = (
        "🎁 <b>ادعُ صحابك واكسب رسايل!</b>\n\n"
        "كل صاحب جديد يدخل من لينكك، يشترك في القناة (لو مطلوبة) ويعمل أول عملية "
        f"بنجاح — تكسب <b>+{config.referral_credits} رسالة</b>.\n\n"
        f"👥 إحالاتك الناجحة: <b>{fresh['referral_count']}</b>\n"
        f"🔋 رصيدك الحالي: <b>{fresh['credits']}</b>\n\n"
        f"🔗 لينك الدعوة:\n<code>{html.escape(link)}</code>"
    )
    await message.answer(text, reply_markup=invite_kb(share, _mini_url(config)))


@router.message(Command("mini"))
async def cmd_mini(message: Message, bot: Bot, config: Config, db: Database) -> None:
    user = await _guard_message(message, bot, config, db)
    if user is None:
        return
    if not _https(config):
        await message.answer("⚠️ التطبيق المصغّر محتاج <code>PUBLIC_URL</code> يبدأ بـ <code>https://</code>.")
        return
    await message.answer(
        "📱 <b>مركز تحكم ذكي</b>\n"
        "رصيدك، دعواتك، ذاكرتك، وأعمالك — في تطبيق واحد بواجهة مميزة.",
        reply_markup=invite_kb("", config.mini_app_url),
    )


# ────────────────────────── الذاكرة ──────────────────────────

@router.message(Command("remember"))
async def cmd_remember(
    message: Message, command: CommandObject, bot: Bot, config: Config, db: Database
) -> None:
    user = await _guard_message(message, bot, config, db)
    if user is None:
        return
    fact = (command.args or "").strip()
    if not fact:
        await message.answer(
            "اكتب الحاجة اللي تحب أفتكرها:\n"
            "<code>/remember أنا اسمي أحمد وبحب القهوة السادة</code>"
        )
        return
    await db.add_fact(user["user_id"], fact[:500])
    await message.answer("🧠 تمام، حفظتها وهفتكرها في المحادثات الجاية.")


@router.message(Command("facts"))
async def cmd_facts(message: Message, bot: Bot, config: Config, db: Database) -> None:
    user = await _guard_message(message, bot, config, db)
    if user is None:
        return
    facts = await db.facts_with_ids(user["user_id"], limit=30)
    if not facts:
        await message.answer("مفيش حاجات محفوظة. استخدم <code>/remember ...</code>.")
        return
    lines = "\n".join(
        f"<b>#{row['id']}</b> {html.escape(row['fact'])}" for row in facts
    )
    await message.answer(
        "🧠 <b>اللي فاكره عنك</b>\n\n" + lines[:4000] + "\n\nلمسح حقيقة: <code>/forget رقمها</code>"
    )


@router.message(Command("forget"))
async def cmd_forget(
    message: Message, command: CommandObject, bot: Bot, config: Config, db: Database
) -> None:
    user = await _guard_message(message, bot, config, db)
    if user is None:
        return
    raw = (command.args or "").strip().lstrip("#")
    if not raw.isdigit():
        await message.answer("اكتب رقم الحقيقة: <code>/forget 3</code> — الأرقام في /facts.")
        return
    if await db.delete_fact(user["user_id"], int(raw)):
        await message.answer(f"🧹 مسحت الحقيقة <b>#{raw}</b>.")
    else:
        await message.answer("مفيش حقيقة بالرقم ده عندك.")


@router.message(Command("clear"))
async def cmd_clear(message: Message, bot: Bot, config: Config, db: Database) -> None:
    user = await _guard_message(message, bot, config, db)
    if user is None:
        return
    removed = await db.clear_history(user["user_id"])
    await message.answer(
        f"🧹 مسحت ذاكرة المحادثة ({removed} رسالة). المحفوظات في /facts لسه موجودة."
    )


# ────────────────────────── المولّدات ──────────────────────────

async def _do_app(
    message: Message, description: str, *, bot: Bot, config: Config, db: Database, ai: AIPool, user: dict, runtime: dict
) -> None:
    charge = await _charge(message, user, "app", config, db, runtime)
    if charge < 0:
        return
    await message.answer("⏳ جاري تصميم الميني أب…")
    await _typing(message)
    try:
        raw = await ai.chat(
            prompts.miniapp_messages(description),
            temperature=0.4,
            prefer=await db.get_pref(user["user_id"], "provider"),
        )
    except AIError as exc:
        await _refund(db, user["user_id"], charge)
        await message.answer("⚠️ " + html.escape(str(exc)))
        return

    doc, error = builders.build_miniapp(raw)
    if error:
        await _refund(db, user["user_id"], charge)
        await message.answer("⚠️ " + html.escape(error))
        return

    try:
        project = await _save_project(config, db, user["user_id"], "app", description, "index.html", doc)
    except OSError:
        await _refund(db, user["user_id"], charge)
        await message.answer("⚠️ مش قادر أحفظ الملف على السيرفر. جرّب تاني.")
        return

    url = f"{config.public_url}/preview/{project['token']}/"
    await message.answer(
        "✅ <b>الميني أب جاهز</b>\n"
        f"<i>{html.escape(_short(description))}</i>\n\n"
        f"👁️ المعاينة: {html.escape(url)}",
        reply_markup=preview_kb(url, _https(config)),
    )
    await message.answer_document(
        BufferedInputFile(doc.encode("utf-8"), filename="index.html"),
        caption="📄 الكود كامل — تقدر تحتفظ بيه أو تعدّله.",
    )
    await _after_success(bot, message, user, "app", charge, config, db, runtime)


async def _do_bot(
    message: Message, description: str, *, bot: Bot, config: Config, db: Database, ai: AIPool, user: dict, runtime: dict
) -> None:
    charge = await _charge(message, user, "bot", config, db, runtime)
    if charge < 0:
        return
    await message.answer("⏳ جاري بناء البوت…")
    await _typing(message)
    try:
        raw = await ai.chat(
            prompts.bot_messages(description),
            temperature=0.3,
            prefer=await db.get_pref(user["user_id"], "provider"),
        )
    except AIError as exc:
        await _refund(db, user["user_id"], charge)
        await message.answer("⚠️ " + html.escape(str(exc)))
        return

    code, error = builders.build_bot(raw)
    if error:
        await _refund(db, user["user_id"], charge)
        await message.answer("⚠️ " + html.escape(error))
        return

    try:
        await _save_project(config, db, user["user_id"], "bot", description, "bot.py", code)
    except OSError:
        await _refund(db, user["user_id"], charge)
        await message.answer("⚠️ مش قادر أحفظ الملف على السيرفر. جرّب تاني.")
        return
    requirements = "aiogram>=3.13,<4\npython-dotenv>=1.0,<2\n"

    await message.answer(
        "✅ <b>البوت جاهز</b>\n"
        f"<i>{html.escape(_short(description))}</i>\n\n"
        "شغّله: حط <code>BOT_TOKEN</code> في متغيرات البيئة ثم <code>python bot.py</code>.",
    )
    await message.answer_document(
        BufferedInputFile(code.encode("utf-8"), filename="bot.py"), caption="🤖 bot.py"
    )
    await message.answer_document(
        BufferedInputFile(requirements.encode("utf-8"), filename="requirements.txt"),
        caption="📦 requirements.txt",
    )
    await _after_success(bot, message, user, "bot", charge, config, db, runtime)


async def _do_file(
    message: Message, description: str, *, bot: Bot, config: Config, db: Database, ai: AIPool, user: dict, runtime: dict
) -> None:
    charge = await _charge(message, user, "file", config, db, runtime)
    if charge < 0:
        return
    await message.answer("⏳ جاري تجهيز الملف…")
    await _typing(message)
    try:
        raw = await ai.chat(
            prompts.file_messages(description),
            temperature=0.3,
            prefer=await db.get_pref(user["user_id"], "provider"),
        )
    except AIError as exc:
        await _refund(db, user["user_id"], charge)
        await message.answer("⚠️ " + html.escape(str(exc)))
        return

    filename, content, error = builders.build_file(raw)
    if error:
        await _refund(db, user["user_id"], charge)
        await message.answer("⚠️ " + html.escape(error))
        return

    try:
        await _save_project(config, db, user["user_id"], "file", description, filename, content)
    except OSError:
        await _refund(db, user["user_id"], charge)
        await message.answer("⚠️ مش قادر أحفظ الملف على السيرفر. جرّب تاني.")
        return
    await message.answer(f"✅ <b>الملف جاهز:</b> <code>{html.escape(filename)}</code>")
    await message.answer_document(
        BufferedInputFile(content.encode("utf-8"), filename=filename),
        caption=f"📄 {filename}",
    )
    await _after_success(bot, message, user, "file", charge, config, db, runtime)


@router.message(Command("app"))
async def cmd_app(
    message: Message,
    command: CommandObject,
    bot: Bot,
    config: Config,
    db: Database,
    ai: AIPool,
    limiter: RateLimiter,
    runtime: dict,
) -> None:
    description = (command.args or "").strip()
    if not description:
        await message.answer(
            "اكتب وصف الميني أب بعد الأمر:\n"
            "<code>/app حاسبة ضرايب بسيطة للراتب المصري</code>"
        )
        return
    user = await _guard_message(message, bot, config, db)
    if user is None or not await _rate_ok(message, user, config, limiter):
        return
    await _do_app(
        message, description[:1500], bot=bot, config=config, db=db, ai=ai, user=user, runtime=runtime
    )


@router.message(Command("bot"))
async def cmd_bot(
    message: Message,
    command: CommandObject,
    bot: Bot,
    config: Config,
    db: Database,
    ai: AIPool,
    limiter: RateLimiter,
    runtime: dict,
) -> None:
    description = (command.args or "").strip()
    if not description:
        await message.answer(
            "اكتب وصف البوت بعد الأمر:\n"
            "<code>/bot بوت استقبال رسائل وتحويلها لصاحب المحل</code>"
        )
        return
    user = await _guard_message(message, bot, config, db)
    if user is None or not await _rate_ok(message, user, config, limiter):
        return
    await _do_bot(
        message, description[:1500], bot=bot, config=config, db=db, ai=ai, user=user, runtime=runtime
    )


@router.message(Command("file"))
async def cmd_file(
    message: Message,
    command: CommandObject,
    bot: Bot,
    config: Config,
    db: Database,
    ai: AIPool,
    limiter: RateLimiter,
    runtime: dict,
) -> None:
    description = (command.args or "").strip()
    if not description:
        await message.answer(
            "اكتب وصف الملف بعد الأمر:\n"
            "<code>/file ملف JSON فيه 10 أسئلة ثقافية وإجاباتها</code>"
        )
        return
    user = await _guard_message(message, bot, config, db)
    if user is None or not await _rate_ok(message, user, config, limiter):
        return
    await _do_file(
        message, description[:1500], bot=bot, config=config, db=db, ai=ai, user=user, runtime=runtime
    )


@router.message(Command("projects"))
async def cmd_projects(message: Message, bot: Bot, config: Config, db: Database) -> None:
    user = await _guard_message(message, bot, config, db)
    if user is None:
        return
    projects = await db.user_projects(user["user_id"], limit=5)
    if not projects:
        await message.answer("لسه معملتش أي حاجة. جرّب <code>/app</code> أو <code>/bot</code> أو ابعتلي سؤال.")
        return

    labels = {"app": "📱 ميني أب", "bot": "🤖 بوت", "file": "📄 ملف"}
    lines = ["📁 <b>آخر أعمالك</b>", ""]
    for project in projects:
        label = labels.get(project["kind"], project["kind"])
        line = f"{label} — {html.escape(_short(project['title'], 50))}"
        if project["kind"] == "app":
            url = f"{config.public_url}/preview/{project['token']}/"
            line += f"\n   👁️ {html.escape(url)}"
        lines.append(line)
    await message.answer("\n\n".join(lines))


# ────────────────────────── المحادثة ──────────────────────────

async def _do_chat(
    message: Message, text: str, *, bot: Bot, config: Config, db: Database, ai: AIPool, user: dict, runtime: dict
) -> None:
    charge = await _charge(message, user, "chat", config, db, runtime)
    if charge < 0:
        return
    user_id = user["user_id"]
    template = await db.get_pref(user_id, "pending_prompt")
    if template:
        text = template + text
        await db.delete_pref(user_id, "pending_prompt")
    facts = await db.relevant_facts(user_id, text)
    mode = await _mode(db, user_id)
    conv_id = await _active_conv(db, user_id)
    history = await db.history(user_id, config.max_history, conv_id)
    messages = [
        {"role": "system", "content": prompts.build_chat_system(facts, mode)},
        *history,
        {"role": "user", "content": text},
    ]

    await _typing(message)
    try:
        reply = await ai.chat(
            messages, prefer=await db.get_pref(user_id, "provider"), budget=70
        )
    except AIError as exc:
        await _refund(db, user_id, charge)
        await message.answer("⚠️ " + html.escape(str(exc)))
        return

    await db.add_message(user_id, "user", text, conv_id)
    await db.add_message(user_id, "assistant", reply, conv_id)
    if conv_id:
        await db.touch_conversation(conv_id, title=text[:40])
    feedback_id = await db.add_feedback(user_id, text, reply)
    await _send_long(message, reply, reply_markup=feedback_kb(feedback_id))
    await _after_success(bot, message, user, "chat", charge, config, db, runtime)


@router.message(Command("ask"))
async def cmd_ask(
    message: Message,
    command: CommandObject,
    bot: Bot,
    config: Config,
    db: Database,
    ai: AIPool,
    limiter: RateLimiter,
    runtime: dict,
) -> None:
    question = (command.args or "").strip()
    if not question:
        await message.answer("اكتب سؤالك بعد الأمر: <code>/ask إيه أفضل طريقة لحفظ البيانات؟</code>")
        return
    user = await _guard_message(message, bot, config, db)
    if user is None or not await _rate_ok(message, user, config, limiter):
        return
    await _do_chat(
        message, question[:4000], bot=bot, config=config, db=db, ai=ai, user=user, runtime=runtime
    )


# ────────────────────────── الصور والملفات ──────────────────────────

async def _do_vision(
    message: Message, data: bytes, question: str, *, bot: Bot, config: Config, db: Database, ai: AIPool, user: dict, runtime: dict
) -> None:
    if len(data) > 5 * 1024 * 1024:
        await message.answer("⚠️ الصورة أكبر من 5 ميجا. صغّرها أو ابعتها كصورة عادية مش ملف.")
        return
    mime = readers.image_mime(data)
    if not mime:
        await message.answer("⚠️ الملف ده مش صورة مدعومة (PNG / JPG / WEBP / GIF / BMP).")
        return
    if not ai.has_vision():
        await message.answer(
            "⚠️ مفيش مزوّد ذكاء اصطناعي بيدعم قراءة الصور مفعّل حاليًا.\n"
            "ضيف مزوّد بـ <code>\"supports_vision\": true</code> في <code>providers.json</code> "
            "(زي Gemini أو OpenRouter — شوف <code>providers.example.json</code>)."
        )
        return

    charge = await _charge(message, user, "vision", config, db, runtime)
    if charge < 0:
        return
    question_text = (question or "").strip()[:1000] or "اشرح الصورة دي بالتفصيل."
    data_url = readers.image_data_url(data, mime)

    await _typing(message)
    try:
        reply = await ai.chat(
            prompts.vision_messages(question_text, data_url),
            require_vision=True,
            prefer=await db.get_pref(user["user_id"], "provider"),
        )
    except AIError as exc:
        await _refund(db, user["user_id"], charge)
        await message.answer("⚠️ " + html.escape(str(exc)))
        return

    feedback_id = await db.add_feedback(user["user_id"], f"[صورة] {question_text}", reply)
    await _send_long(message, reply, reply_markup=feedback_kb(feedback_id))
    await _after_success(bot, message, user, "vision", charge, config, db, runtime)


@router.message(F.photo)
async def on_photo(
    message: Message,
    bot: Bot,
    config: Config,
    db: Database,
    ai: AIPool,
    limiter: RateLimiter,
    runtime: dict,
) -> None:
    user = await _guard_message(message, bot, config, db)
    if user is None or not await _rate_ok(message, user, config, limiter):
        return
    if not message.photo:
        return
    photo = message.photo[-1]
    if photo.file_size and photo.file_size > config.max_file_mb * 1024 * 1024:
        await message.answer(f"⚠️ الصورة أكبر من {config.max_file_mb} ميجا.")
        return
    try:
        data = await _download(bot, photo.file_id)
    except Exception as exc:
        logger.warning("فشل تنزيل الصورة: %s", exc)
        await message.answer("⚠️ مش قادر أنزّل الصورة. جرّب تبعتها تاني.")
        return
    await _do_vision(
        message, data, message.caption or "", bot=bot, config=config, db=db, ai=ai, user=user, runtime=runtime
    )


@router.message(F.document)
async def on_document(
    message: Message,
    bot: Bot,
    config: Config,
    db: Database,
    ai: AIPool,
    limiter: RateLimiter,
    runtime: dict,
) -> None:
    user = await _guard_message(message, bot, config, db)
    if user is None or not await _rate_ok(message, user, config, limiter):
        return
    document = message.document
    if document is None:
        return
    filename = document.file_name or "file"
    mime = (document.mime_type or "").lower()
    size = document.file_size or 0
    if size > config.max_file_mb * 1024 * 1024:
        await message.answer(f"⚠️ الملف أكبر من {config.max_file_mb} ميجابايت.")
        return
    try:
        data = await _download(bot, document.file_id)
    except Exception as exc:
        logger.warning("فشل تنزيل الملف: %s", exc)
        await message.answer("⚠️ مش قادر أنزّل الملف. جرّب تبعته تاني.")
        return
    if not data:
        await message.answer("⚠️ الملف فاضي.")
        return

    kind = readers.kind_for(filename, mime)
    if kind == "image":
        await _do_vision(
            message, data, message.caption or "", bot=bot, config=config, db=db, ai=ai, user=user, runtime=runtime
        )
        return
    if kind == "unsupported":
        await message.answer(
            "⚠️ نوع الملف ده مش مدعوم.\n"
            "المدعوم: صور (PNG/JPG/WEBP/GIF/BMP) · PDF · ZIP · APK · وملفات نصية وكود "
            "(TXT / MD / JSON / CSV / PY / JS / HTML …)."
        )
        return

    charge = await _charge(message, user, "file", config, db, runtime)
    if charge < 0:
        return
    summary = readers.file_summary(data, filename, mime)
    text = (summary.get("text") or "").strip()
    note = (summary.get("note") or "").strip()

    if not text:
        await _refund(db, user["user_id"], charge)
        if summary["kind"] == "text":
            await message.answer("⚠️ الملف فاضي أو مش نص قابل للقراءة.")
        else:
            await message.answer("ℹ️ " + html.escape(note or "مش قادر أستخرج محتوى من الملف ده."))
        return

    question = (message.caption or "").strip()[:1000] or "حلّل الملف ده واشرح أهم حاجة فيه."
    await message.answer("⏳ جاري قراءة الملف وتحليله…")
    await _typing(message)
    try:
        reply = await ai.chat(
            prompts.document_messages(filename, text, question),
            temperature=0.3,
            prefer=await db.get_pref(user["user_id"], "provider"),
        )
    except AIError as exc:
        await _refund(db, user["user_id"], charge)
        await message.answer("⚠️ " + html.escape(str(exc)))
        return

    if note:
        reply = f"ℹ️ {note}\n\n{reply}"
    feedback_id = await db.add_feedback(
        user["user_id"], f"[ملف: {filename}] {question}", reply
    )
    await _send_long(message, reply, reply_markup=feedback_kb(feedback_id))
    await _after_success(bot, message, user, "file", charge, config, db, runtime)


# ────────────────────────── تطبيق الويب المصغّر ──────────────────────────

@router.message(F.web_app_data)
async def on_web_app_data(
    message: Message,
    bot: Bot,
    config: Config,
    db: Database,
    ai: AIPool,
    limiter: RateLimiter,
    runtime: dict,
) -> None:
    user = await _guard_message(message, bot, config, db)
    if user is None or not await _rate_ok(message, user, config, limiter):
        return
    raw = (message.web_app_data.data if message.web_app_data else "") or ""
    raw = raw.strip()
    action = "ask"
    text = raw
    if raw.startswith("{"):
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = None
        if isinstance(payload, dict):
            action = str(payload.get("type") or "ask").lower()
            text = str(payload.get("text") or "").strip()
    if not text:
        await message.answer("اكتب طلبك الأول.")
        return
    text = text[:1500]
    if action == "app":
        await _do_app(message, text, bot=bot, config=config, db=db, ai=ai, user=user, runtime=runtime)
    elif action == "bot":
        await _do_bot(message, text, bot=bot, config=config, db=db, ai=ai, user=user, runtime=runtime)
    elif action == "file":
        await _do_file(message, text, bot=bot, config=config, db=db, ai=ai, user=user, runtime=runtime)
    else:
        await _do_chat(message, text, bot=bot, config=config, db=db, ai=ai, user=user, runtime=runtime)


@router.message(Command("admin"))
async def cmd_admin(message: Message, config: Config) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id, config):
        await message.answer("⛔ الأمر ده للأدمن فقط.")
        return
    url = f"{config.public_url}/admin/"
    extra = ""
    if not config.admin_panel_token:
        extra = (
            "\n\nℹ️ للدخول من المتصفح (بره تيليجرام) حط <code>ADMIN_PANEL_TOKEN</code> في <code>.env</code> "
            "وشغّل السيرفر تاني، وبعدين أدخل الرمز في صفحة اللوحة."
        )
    await message.answer(
        "🛠️ <b>لوحة الأدمن</b>\n"
        "تحكم كامل: المستخدمين والرصيد، الحظر، المزوّدين، التقييمات، "
        "الإذاعة، وتصدير داتاسِت التدريب.\n"
        f"🔗 {html.escape(url)}"
        + extra,
        reply_markup=admin_kb(url, _https(config)),
    )


@router.message(Command("providers"))
async def cmd_providers(message: Message, config: Config, ai: AIPool) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id, config):
        await message.answer("⛔ الأمر ده للأدمن فقط.")
        return
    rows = ai.status()
    lines = [
        f"🧩 <b>مزوّدو الذكاء الاصطناعي ({ai.provider_count})</b>",
        f"👁️ دعم الصور: {'✅ متاح' if ai.has_vision() else '❌ مش مفعّل'}",
        "",
    ]
    for item in rows:
        emoji = "🟢" if item["state"] == "ready" else "🟡"
        vision = " · 👁️" if item["supports_vision"] else ""
        cooldown = f" · إيقاف مؤقت {item['cooldown_seconds']}ث" if item["cooldown_seconds"] else ""
        error = f"\n   ⚠️ {html.escape(str(item['last_error'])[:80])}" if item["last_error"] else ""
        lines.append(
            f"{emoji} <b>{html.escape(item['name'])}</b> — <code>{html.escape(item['model'])}</code>{vision}\n"
            f"   ✅ {item['successes']} · ❌ {item['failures']} · ⏱️ {item['last_latency_ms']}ms{cooldown}{error}"
        )
    await message.answer("\n".join(lines)[:4000])


@router.message(Command("export"))
async def cmd_export(message: Message, config: Config, db: Database) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id, config):
        await message.answer("⛔ الأمر ده للأدمن فقط.")
        return
    rows = await db.export_feedback(min_rating=1)
    if not rows:
        await message.answer("مفيش تقييمات 👍 لسه. التقييمات الإيجابية هي اللي تتحوّل لداتاسِت.")
        return

    lines = [
        json.dumps(
            {
                "messages": [
                    {"role": "system", "content": prompts.SYSTEM_BASE},
                    {"role": "user", "content": row["prompt"]},
                    {"role": "assistant", "content": row["answer"]},
                ]
            },
            ensure_ascii=False,
        )
        for row in rows
    ]
    payload = "\n".join(lines).encode("utf-8")
    await message.answer_document(
        BufferedInputFile(payload, filename="finetune_dataset.jsonl"),
        caption=f"📚 {len(rows)} مثال جاهز للـ fine-tuning (صيغة OpenAI chat JSONL).",
    )


@router.message(Command("stats"))
async def cmd_stats(message: Message, config: Config, db: Database) -> None:
    if message.from_user is None or not _is_admin(message.from_user.id, config):
        await message.answer("⛔ الأمر ده للأدمن فقط.")
        return
    stats = await db.stats()
    await message.answer(
        "📊 <b>إحصائيات</b>\n"
        f"👥 مستخدمين: {stats['users']} (نشطين النهارده: {stats['active_today']} · جداد: {stats['new_today']})\n"
        f"🚫 موقوفين: {stats['banned_users']}\n"
        f"💬 رسايل: {stats['messages']}\n"
        f"🛠️ مشاريع: {stats['projects']}\n"
        f"🧠 حقائق محفوظة: {stats['facts']}\n"
        f"🎁 إحالات ناجحة: {stats['referrals']}\n"
        f"🔋 رصيد متبقي عند المستخدمين: {stats['credits_left']} · مستهلك: {stats['credits_spent']}\n"
        f"👍 تقييمات إيجابية: {stats['rated_up']} · 👎 سلبية: {stats['rated_down']}\n"
        f"📚 أمثلة جاهزة للتدريب: {stats['dataset_examples']}"
    )


# ────────────────────────── التقييم والدعوات والبوابة ──────────────────────────

@router.callback_query(F.data.startswith("fb:"))
async def on_feedback(callback: CallbackQuery, db: Database) -> None:
    try:
        _, direction, raw_id = (callback.data or "").split(":", 2)
        feedback_id = int(raw_id)
    except (ValueError, AttributeError):
        await callback.answer("زر غير صالح", show_alert=True)
        return

    rating = 1 if direction == "up" else -1
    saved = await db.set_feedback_rating(feedback_id, callback.from_user.id, rating)
    if saved:
        try:
            if callback.message:
                await callback.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        await callback.answer(
            "👍 شكرًا! اتسجلت للتقييم." if rating > 0 else "👎 شكرًا على الملاحظة، اتسجلت."
        )
    else:
        await callback.answer("التقييم ده اتسجل قبل كده.")


@router.callback_query(F.data == "gate:check")
async def on_gate_check(
    callback: CallbackQuery, bot: Bot, config: Config, db: Database, runtime: dict
) -> None:
    from_user = callback.from_user
    user, _ = await db.ensure_user(
        from_user.id, from_user.username or "", from_user.first_name or "", config.welcome_credits
    )
    if user["banned"]:
        await callback.answer("حسابك موقوف.", show_alert=True)
        return
    if not config.required_channel or _is_admin(from_user.id, config):
        status: bool | None = True
    else:
        status = await _channel_status(bot, config.required_channel, from_user.id)
    if status is None:
        await callback.answer("مش قادر أتأكد دلوقتي، جرّب تاني.", show_alert=True)
        return
    if not status:
        await callback.answer("لسه مش مشترك في القناة! اشترك الأول وبعدين اضغط تحققت ✅", show_alert=True)
        return

    await callback.answer("✅ تم التحقق من الاشتراك!")
    try:
        if callback.message:
            await callback.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    fresh = await db.get_user(from_user.id) or user
    text = (
        "✅ <b>تم التحقق من الاشتراك!</b>\n"
        f"🔋 رصيدك: <b>{fresh['credits']}</b> رسالة.\n\n" + _short_help()
    )
    if callback.message:
        await callback.message.answer(text, reply_markup=_main_menu(from_user.id, config, runtime))


@router.callback_query(F.data == "ref:info")
async def on_ref_info(
    callback: CallbackQuery, bot: Bot, config: Config, db: Database, runtime: dict
) -> None:
    user = await _guard_callback(callback, bot, config, db)
    if user is None:
        return
    await callback.answer()
    fresh = await db.get_user(user["user_id"]) or user
    link, _ = _invite_urls(user["user_id"], config, runtime)
    if callback.message:
        await callback.message.answer(
            "🎁 <b>نظام الدعوات</b>\n\n"
            f"👥 إحالاتك الناجحة: <b>{fresh['referral_count']}</b>\n"
            f"🔋 رصيدك الحالي: <b>{fresh['credits']}</b> رسالة\n"
            f"💰 مكافأة كل صاحب: <b>+{config.referral_credits} رسالة</b>\n\n"
            f"🔗 لينك الدعوة:\n<code>{html.escape(link)}</code>\n\n"
            "صاحبك لازم يشترك في القناة (لو مطلوبة) ويعمل أول عملية بنجاح.",
            reply_markup=_main_menu(user["user_id"], config, runtime),
        )


# ────────────────────────── واجهة القوائم (inline) ──────────────────────────

async def _home_payload(user: dict, config: Config, db: Database, ai: AIPool) -> tuple[str, object]:
    """نص الشاشة الرئيسية وأزرارها."""
    status = ai.status()
    pref = await db.get_pref(user["user_id"], "provider")
    if pref:
        label = next(
            (str(item.get("label") or item["name"]) for item in status if item["name"] == pref),
            pref,
        )
    else:
        label = "تلقائي"
    credits = "♾️ غير محدود" if _is_admin(user["user_id"], config) else str(user.get("credits", 0))
    text = ui.home_text(
        user.get("first_name") or "",
        credits,
        label,
        len(status),
        ai.has_vision(),
    )
    return text, ui.home_kb(_is_admin(user["user_id"], config))


async def _edit_screen(query, text: str, markup) -> None:
    """يعدّل الرسالة نفسها بدل ما يبعت رسالة جديدة (أنضف في الشات)."""
    try:
        await query.message.edit_text(text, reply_markup=markup)
    except Exception:
        await query.message.answer(text, reply_markup=markup)


@router.message(Command("menu"))
async def cmd_menu(message: Message, bot: Bot, config: Config, db: Database, runtime: dict, ai: AIPool) -> None:
    user = await _guard_message(message, bot, config, db)
    if user is None:
        return
    text, markup = await _home_payload(user, config, db, ai)
    await message.answer(text, reply_markup=markup)


@router.callback_query(F.data.startswith("menu:"))
async def menu_callback(
    query, config: Config, db: Database, ai: AIPool, runtime: dict
) -> None:
    section = (query.data or "").split(":", 1)[1]
    user_id = query.from_user.id
    user = await db.get_user(user_id)
    if user is None:
        await query.answer("ابعت /start الأول", show_alert=False)
        return

    if section == "home":
        text, markup = await _home_payload(user, config, db, ai)
        await _edit_screen(query, text, markup)
    elif section == "providers":
        pref = await db.get_pref(user_id, "provider")
        await _edit_screen(query, ui.providers_text(ai.status(), pref), ui.providers_kb(ai.status()))
    elif section == "models":
        pref = await db.get_pref(user_id, "provider")
        await _edit_screen(query, ui.models_text(pref), ui.models_kb(ai.status(), pref))
    elif section == "account":
        profile = await db.user_profile(user_id)
        await _edit_screen(
            query,
            ui.account_text(profile, _is_admin(user_id, config)),
            ui.account_kb(_mini_url(config)),
        )
    elif section == "help":
        await _edit_screen(query, ui.help_text(config.referral_credits), ui.help_kb())
    elif section in ui.HOWTO:
        await _edit_screen(query, ui.HOWTO[section], ui.howto_kb())
    elif section == "admin":
        if not _is_admin(user_id, config):
            await query.answer("الأمر ده للأدمن بس.", show_alert=True)
            return
        status = ai.status()
        keyed = sum(1 for item in status if not item.get("keyless"))
        env_keys = sum(1 for item in status if item.get("tier") == "account")
        await _edit_screen(query, ui.admin_text(status, keyed, env_keys), ui.admin_kb())
    elif section == "invite":
        link, share = _invite_urls(user_id, config, runtime)
        text = (
            "🎁 <b>ادعُ صحابك</b>\n"
            f"لينكك: <code>{html.escape(link) or 'لسه مش جاهز'}</code>\n\n"
            f"كل صاحب يدخل من لينكك ويعمل أول عملية: <b>+{config.referral_credits}</b> رسالة لك."
        )
        await _edit_screen(query, text, invite_kb(share, _mini_url(config)))
    elif section == "facts":
        facts = await db.facts_with_ids(user_id, 20)
        if not facts:
            body = "مفيش حقائق محفوظة. ابعت <code>/remember نص</code> وأنا هفتكرها."
        else:
            body = "\n".join(f"• <code>{row['id']}</code> {html.escape(row['fact'])}" for row in facts)
        await _edit_screen(query, "🧠 <b>الحقائق المحفوظة</b>\n\n" + body, ui.howto_kb())
    elif section == "projects":
        items = await db.user_projects(user_id, 10)
        if not items:
            body = "مفيش مشاريع لسه. جرّب <code>/app وصف</code>."
        else:
            body = "\n".join(
                f"• {html.escape(row['title'])} — <code>/{row['kind']}</code>" for row in items
            )
        await _edit_screen(query, "📦 <b>مشاريعي</b>\n\n" + body, ui.howto_kb())
    elif section == "modes":
        current = await _mode(db, user_id)
        info = prompts.mode_info(current)
        await _edit_screen(
            query, ui.modes_text(current, info["label"], info["hint"]), ui.modes_kb(prompts.MODES, current)
        )
    elif section == "chats":
        active = await _active_conv(db, user_id)
        rows = await db.list_conversations(user_id, 8)
        await _edit_screen(query, ui.chats_text(rows, active), ui.chats_kb(rows, active))
    elif section == "library":
        await _edit_screen(query, ui.library_text(prompts.PROMPT_LIBRARY), ui.library_kb(prompts.PROMPT_LIBRARY))
    elif section == "reminders":
        rows = await db.user_reminders(user_id, 10)
        await _edit_screen(query, ui.reminders_text(rows), ui.reminders_kb(rows))
    elif section == "clear":
        removed = await db.clear_history(user_id)
        await _edit_screen(
            query,
            f"🧹 اتمسحت ذاكرة المحادثة ({removed} رسالة). الحقائق محفوظة زي ما هي.",
            ui.howto_kb(),
        )
    else:
        text, markup = await _home_payload(user, config, db, ai)
        await _edit_screen(query, text, markup)
    await query.answer()


@router.callback_query(F.data.startswith("pick:"))
async def pick_provider(query, config: Config, db: Database, ai: AIPool) -> None:
    choice = (query.data or "").split(":", 1)[1]
    user_id = query.from_user.id
    names = {item["name"] for item in ai.status()}
    if choice == "auto":
        await db.delete_pref(user_id, "provider")
        await query.answer("خلاص، تلقائي.")
    elif choice in names:
        await db.set_pref(user_id, "provider", choice)
        await query.answer(f"تم — هجرّب {choice} الأول.")
    else:
        await query.answer("المزوّد ده مش متاح دلوقتي.")
        return
    pref = await db.get_pref(user_id, "provider")
    await _edit_screen(query, ui.models_text(pref), ui.models_kb(ai.status(), pref))


# ────────────────────────── أوامر غير معروفة (لازم يبقى آخر حاجة) ──────────────────────────

# ══════════════════════ الأوضاع والمحادثات والمكتبة والتذكيرات ══════════════════════

async def _active_conv(db: Database, user_id: int) -> int:
    raw = await db.get_pref(user_id, "conv")
    try:
        return int(raw) if raw else 0
    except ValueError:
        return 0


async def _mode(db: Database, user_id: int) -> str:
    return await db.get_pref(user_id, "mode") or prompts.DEFAULT_MODE


@router.message(Command("mode"))
async def cmd_mode(message: Message, db: Database) -> None:
    user = await db.get_user(message.from_user.id)
    if user is None:
        await message.answer("ابعت /start الأول.")
        return
    current = await _mode(db, message.from_user.id)
    info = prompts.mode_info(current)
    await message.answer(
        ui.modes_text(current, info["label"], info["hint"]),
        reply_markup=ui.modes_kb(prompts.MODES, current),
    )


@router.callback_query(F.data.startswith("mode:"))
async def mode_callback(query, db: Database) -> None:
    key = (query.data or "").split(":", 1)[1]
    if key not in prompts.MODES:
        await query.answer("الوضع ده مش موجود.")
        return
    await db.set_pref(query.from_user.id, "mode", key)
    info = prompts.mode_info(key)
    await query.answer(f"تم — الوضع بقى: {info['label']}")
    await _edit_screen(
        query, ui.modes_text(key, info["label"], info["hint"]), ui.modes_kb(prompts.MODES, key)
    )


@router.message(Command("new"))
async def cmd_new(message: Message, db: Database) -> None:
    user = await db.get_user(message.from_user.id)
    if user is None:
        await message.answer("ابعت /start الأول.")
        return
    rows = await db.list_conversations(message.from_user.id, 1)
    title = f"محادثة {len(rows) + 1}"
    conv = await db.new_conversation(message.from_user.id, title)
    await db.set_pref(message.from_user.id, "conv", str(conv["id"]))
    await message.answer(
        f"🗂️ <b>محادثة جديدة</b>\n{html.escape(title)} — ذاكرتها لوحدها، "
        "ومش هتختلط بالمحادثات القديمة.\nابعت أول رسالة وابدأ.",
        reply_markup=ui.chats_kb(await db.list_conversations(message.from_user.id, 8), conv["id"]),
    )


@router.message(Command("chats"))
async def cmd_chats(message: Message, db: Database) -> None:
    user = await db.get_user(message.from_user.id)
    if user is None:
        await message.answer("ابعت /start الأول.")
        return
    active = await _active_conv(db, message.from_user.id)
    rows = await db.list_conversations(message.from_user.id, 8)
    await message.answer(ui.chats_text(rows, active), reply_markup=ui.chats_kb(rows, active))


@router.callback_query(F.data.startswith("chat:"))
async def chat_callback(query, db: Database) -> None:
    payload = (query.data or "").split(":", 1)[1]
    user_id = query.from_user.id
    if payload == "new":
        rows = await db.list_conversations(user_id, 1)
        conv = await db.new_conversation(user_id, f"محادثة {len(rows) + 1}")
        await db.set_pref(user_id, "conv", str(conv["id"]))
        await query.answer("محادثة جديدة ✅")
    else:
        try:
            conv_id = int(payload)
        except ValueError:
            await query.answer("محادثة غير معروفة.")
            return
        if await db.get_conversation(user_id, conv_id) is None:
            await query.answer("المحادثة دي مش موجودة.")
            return
        await db.set_pref(user_id, "conv", str(conv_id))
        await query.answer("تمام، كملنا في المحادثة دي ✅")
    active = await _active_conv(db, user_id)
    rows = await db.list_conversations(user_id, 8)
    await _edit_screen(query, ui.chats_text(rows, active), ui.chats_kb(rows, active))


@router.message(Command("prompts"))
async def cmd_prompts(message: Message, db: Database) -> None:
    user = await db.get_user(message.from_user.id)
    if user is None:
        await message.answer("ابعت /start الأول.")
        return
    await message.answer(
        ui.library_text(prompts.PROMPT_LIBRARY), reply_markup=ui.library_kb(prompts.PROMPT_LIBRARY)
    )


@router.callback_query(F.data.startswith("lib:"))
async def lib_callback(query, db: Database) -> None:
    key = (query.data or "").split(":", 1)[1]
    item = prompts.library_item(key)
    if item is None:
        await query.answer("البرومبت ده مش موجود.")
        return
    await db.set_pref(query.from_user.id, "pending_prompt", item["prompt"])
    await query.answer("ابعت التفاصيل في رسالة واحدة ✍️")
    await _edit_screen(
        query,
        f"{item['emoji']} <b>{html.escape(item['title'])}</b>\n\n"
        "ابعت النص/الموضوع في رسالة واحدة وأنا هجهّز الطلب كامل بالبرومبت ده.",
        ui.library_kb(prompts.PROMPT_LIBRARY),
    )


DURATION_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "د": 86400}


def _parse_duration(token: str) -> int | None:
    token = token.strip().lower()
    if not token:
        return None
    unit = token[-1]
    if unit in DURATION_UNITS:
        number = token[:-1]
        if number.isdigit():
            return int(number) * DURATION_UNITS[unit]
        return None
    if token.isdigit():
        return int(token) * 60
    return None


@router.message(Command("remind"))
async def cmd_remind(message: Message, command: CommandObject, db: Database) -> None:
    user = await db.get_user(message.from_user.id)
    if user is None:
        await message.answer("ابعت /start الأول.")
        return
    args = (command.args or "").strip()
    parts = args.split(maxsplit=1)
    seconds = _parse_duration(parts[0]) if parts else None
    if seconds is None or len(parts) < 2 or not parts[1].strip():
        await message.answer(
            "⏰ <b>تذكير</b>\n"
            "اكتب كده: <code>/remind 10m اتصور بالدوا</code>\n"
            "المدد: <code>30s</code> · <code>10m</code> · <code>2h</code> · <code>1d</code>"
        )
        return
    if seconds > 30 * 86400:
        await message.answer("أقصى مدة للتذكير 30 يوم.")
        return
    text = parts[1].strip()[:400]
    due = datetime.now(timezone.utc) + timedelta(seconds=seconds)
    await db.add_reminder(message.from_user.id, text, due.isoformat(timespec="seconds"))
    await message.answer(
        f"⏰ تمام، هفكّرك: <b>{html.escape(text)}</b>\n"
        f"الميعاد: <code>{due.strftime('%Y-%m-%d %H:%M')}</code> UTC"
    )


@router.message(Command("reminders"))
async def cmd_reminders(message: Message, db: Database) -> None:
    user = await db.get_user(message.from_user.id)
    if user is None:
        await message.answer("ابعت /start الأول.")
        return
    rows = await db.user_reminders(message.from_user.id, 10)
    await message.answer(ui.reminders_text(rows), reply_markup=ui.reminders_kb(rows))


@router.callback_query(F.data.startswith("rem:"))
async def rem_callback(query, db: Database) -> None:
    raw = (query.data or "").split(":", 1)[1]
    try:
        reminder_id = int(raw)
    except ValueError:
        await query.answer("تذكير غير معروف.")
        return
    ok = await db.delete_reminder(query.from_user.id, reminder_id)
    await query.answer("اتشال ✅" if ok else "مش موجود.")
    rows = await db.user_reminders(query.from_user.id, 10)
    await _edit_screen(query, ui.reminders_text(rows), ui.reminders_kb(rows))


@router.message(Command("image"))
async def cmd_image(
    message: Message,
    command: CommandObject,
    bot: Bot,
    config: Config,
    db: Database,
    ai: AIPool,
    limiter: RateLimiter,
    runtime: dict,
) -> None:
    prompt_text = (command.args or "").strip()
    if not prompt_text:
        await message.answer(
            "🖼️ <b>توليد صورة</b>\nاكتب وصف الصورة بعد الأمر: <code>/image قطة بتشرب قهوة</code>"
        )
        return
    user = await _guard_message(message, bot, config, db)
    if user is None or not await _rate_ok(message, user, config, limiter):
        return
    charge = await _charge(message, user, "image", config, db, runtime)
    if charge < 0:
        return
    from urllib.parse import quote

    seed = secrets.randbelow(10**6)
    url = (
        "https://image.pollinations.ai/prompt/"
        + quote(prompt_text[:600], safe="")
        + f"?width=1024&height=1024&nologo=true&seed={seed}"
    )
    await _typing(message)
    try:
        await message.answer_photo(url, caption=f"🖼️ {html.escape(prompt_text[:200])}")
    except Exception as exc:  # noqa: BLE001 - فشل المزوّد المجاني
        await _refund(db, user["user_id"], charge)
        logger.warning("توليد صورة فشل: %s", exc)
        await message.answer("⚠️ تعذر توليد الصورة دلوقتي. جرّب وصف تاني بعد شوية.")
        return
    await _after_success(bot, message, user, "image", charge, config, db, runtime)


# ────────────────────────── اللغة ──────────────────────────
# البوت عربي بالكامل. الإنجليزي متاح في التطبيق المصغّر ولوحة التحكم بس،
# فالأمر ده بيرد برسالة واضحة بدل ما يفتح تبديل لغة مش موجود.

@router.message(Command("lang"))
async def cmd_lang(message: Message, db: Database) -> None:
    user = await db.get_user(message.from_user.id)
    if user is None:
        await message.answer(i18n.t("ابعت /start الأول."))
        return
    await message.answer(i18n.t("الإنجليزي في البوت لسه مش متاح. البوت بيتكلم عربي."))


@router.callback_query(F.data.startswith("lang:"))
async def on_lang_choice(query: CallbackQuery, db: Database) -> None:
    await query.answer(i18n.t("الإنجليزي في البوت لسه مش متاح. البوت بيتكلم عربي."))


@router.message(F.text.startswith("/"))
async def cmd_unknown(message: Message, bot: Bot, config: Config, db: Database) -> None:
    user = await _guard_message(message, bot, config, db)
    if user is None:
        return
    await message.answer("الأمر ده مش معروف. اكتب /help عشان تشوف الأوامر المتاحة.")


# ────────────────────────── الرد العام على أي نص (آخر حاجة قبل المجهول) ──────────────────────────

def _bot_mentioned(message: Message, username: str) -> bool:
    """هل البوت اتعمله منشن أو حد رد على رسالته؟"""
    text = (message.text or "").lower()
    if username and ("@" + username.lower()) in text:
        return True
    reply = message.reply_to_message
    if reply is not None and reply.from_user is not None and reply.from_user.is_bot:
        return True
    return False


@router.message(F.chat.type.in_({"group", "supergroup"}), F.text)
async def on_group_text(
    message: Message,
    bot: Bot,
    config: Config,
    db: Database,
    ai: AIPool,
    limiter: RateLimiter,
    runtime: dict,
) -> None:
    """في الجروبات: البوت بيرد بس لما يتعمله منشن أو حد يرد على رسالته."""
    username = (runtime.get("bot_username") or config.bot_username or "").lstrip("@")
    if not _bot_mentioned(message, username):
        return
    text = (message.text or "")
    if username:
        text = text.replace("@" + username, "").replace("@" + username.lower(), "")
    text = text.strip()
    if not text:
        await message.reply(f"اكتب سؤالك بعد المنشن: <code>@{username} سؤالك</code>")
        return
    user = await _guard_message(message, bot, config, db)
    if user is None or not await _rate_ok(message, user, config, limiter):
        return
    await _do_chat(
        message, text[:4000], bot=bot, config=config, db=db, ai=ai, user=user, runtime=runtime
    )


# ────────────────────────── هوية البوت ──────────────────────────
# الموديلات المجانية اللي شغالة تحت الكواليس أحيانًا بتقول اسمها الحقيقي (مثلًا
# Flint) لما حد يسأل «مين انت؟». البوت اسمه ذكي، فبنرد على السؤال ده بنفسنا
# من غير استدعاء AI — أسرع وأرخص وبيضمن إن الاسم صح.

_IDENTITY_RE = re.compile(
    r"^(?:انت|أنت|انتي|أنتي|هو انت)\s+مين|^مين\s+(?:انت|أنت|حضرتك)|"
    r"^اسمك\s*(?:ايه|إيه|اي|إيه\؟)|^what(?:'s| is)? your name|^who are you",
    re.IGNORECASE,
)


def _is_identity_question(text: str) -> bool:
    value = (text or "").strip().replace("؟", "").replace("?", "")
    if not value or len(value) > 40:
        return False
    value = re.sub(r"[إأآ]", "ا", value)
    return bool(_IDENTITY_RE.match(value))


async def _answer_identity(message: Message) -> None:
    await message.answer(
        "أنا <b>ذكي</b> 🤖 — مساعدك في تيليجرام.\n"
        "بكتب وأفهم بالعربي المصري، بولّد صور، أقرا ملفات (PDF · ZIP · APK · كود)، "
        "أبني تطبيقات صغيرة وبوتات، وأفكّرك بحاجات.\n"
        "ابعت سؤالك على طول، أو <code>/help</code> تشوف كل الأوامر.",
        reply_markup=ui.help_kb(),
    )


@router.message(F.text, F.chat.type == "private")
async def on_text(
    message: Message,
    bot: Bot,
    config: Config,
    db: Database,
    ai: AIPool,
    limiter: RateLimiter,
    runtime: dict,
) -> None:
    user = await _guard_message(message, bot, config, db)
    if user is None or not await _rate_ok(message, user, config, limiter):
        return
    if _is_identity_question(message.text or ""):
        await _answer_identity(message)
        return
    await _do_chat(
        message, (message.text or "")[:4000], bot=bot, config=config, db=db, ai=ai, user=user, runtime=runtime
    )


@router.message()
async def on_other(message: Message) -> None:
    await message.answer(
        "أنا بفهم في النصوص والصور والملفات بس دلوقتي 📝\n"
        "اكتبلي سؤالك، أو ابعت صورة / ملف PDF / APK / ZIP / نص، أو اكتب /help."
    )


# ────────────────────────── إدارة (أدمن فقط) ──────────────────────────

def _deny_admin(message: Message) -> bool:
    return message.from_user is None
