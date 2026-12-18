"""واجهة البوت: نصوص وأزرار القوائم (كلها inline، مفيش أوامر محفوظة).

الفكرة: المستخدم يمشي بالقوائم بدل ما يحفظ أوامر — نفس نمط القوائم متعددة
المستويات (main → section → back) اللي بيتستخدم في بوتات aiogram الاحترافية.
"""

from __future__ import annotations

import html

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

DIVIDER = "━━━━━━━━━━━━━━━"

STATE_ICON = {"ready": "🟢", "cooldown": "🟡"}


def _kb(rows: list[list[InlineKeyboardButton]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[row for row in rows if row])


def _btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text=text, callback_data=data)


def _back_row(section: str = "home") -> list[InlineKeyboardButton]:
    return [_btn("◀️ رجوع", f"menu:{section}")]


# ───────────────────────── الرئيسية ─────────────────────────

def home_text(name: str, credits: str, preferred: str, provider_count: int, vision: bool) -> str:
    who = html.escape(name or "صاحبي")
    return (
        f"🤖 <b>ذكي</b> — مساعدك الذكي\n{DIVIDER}\n"
        f"أهلاً <b>{who}</b> 👋\n\n"
        f"🔋 رصيدك: <b>{credits}</b>\n"
        f"🧠 المزوّد المفضّل: <b>{html.escape(preferred)}</b>\n"
        f"🔌 مزوّدين متاحين: <b>{provider_count}</b> · "
        f"الصور: <b>{'متاحة ✅' if vision else 'مش مفعّلة'}</b>\n\n"
        f"اكتب سؤالك في أي وقت، أو اختار من تحت 👇"
    )


def home_kb(is_admin: bool) -> InlineKeyboardMarkup:
    rows = [
        [_btn("💬 اسأل سؤال", "menu:howto"), _btn("🖼️ اقرا صورة", "menu:howto_photo")],
        [_btn("📄 حلّل ملف", "menu:howto_file"), _btn("🧠 المزوّد والموديل", "menu:models")],
        [_btn("📊 حالة المزوّدين", "menu:providers"), _btn("👤 حسابي", "menu:account")],
        [_btn("❓ مساعدة", "menu:help")],
    ]
    if is_admin:
        rows.append([_btn("⚙️ الإدارة", "menu:admin")])
    return _kb(rows)


# ───────────────────────── المزوّدين ─────────────────────────

def providers_text(status: list[dict], preferred: str) -> str:
    ready = sum(1 for item in status if item.get("state") == "ready")
    keyless = sum(1 for item in status if item.get("keyless"))
    lines = [
        f"📊 <b>حالة المزوّدين</b>\n{DIVIDER}",
        f"🟢 شغال: <b>{ready}</b> من <b>{len(status)}</b> · 🔓 بدون مفتاح: <b>{keyless}</b>",
        "",
    ]
    for item in status:
        icon = STATE_ICON.get(item.get("state"), "⚪")
        kind = "🔓" if item.get("keyless") else "🔑"
        mark = " ⭐" if item.get("name") == preferred else ""
        latency = item.get("last_latency_ms") or 0
        speed = f" · {latency}ms" if latency else ""
        lines.append(
            f"{icon} {kind} <b>{html.escape(str(item.get('label') or item.get('name')))}</b>{mark}\n"
            f"     <code>{html.escape(str(item.get('model')))}</code>{speed}"
        )
        if item.get("state") == "cooldown" and item.get("last_error"):
            lines.append(f"     ⏳ متوقف {item.get('cooldown_seconds')}ث ({html.escape(str(item['last_error']))})")
    lines += ["", "⭐ = المفضّل عندك. البوت بيدوّر عليه الأول ولو وقع يكمّل لوحده."]
    return "\n".join(lines)


def providers_kb(status: list[dict]) -> InlineKeyboardMarkup:
    return _kb([[_btn("🔄 تحديث", "menu:providers"), _btn("◀️ رجوع", "menu:home")]])


# ───────────────────────── المزوّد والموديل ─────────────────────────

def models_text(preferred: str) -> str:
    label = "تلقائي (الأسرع والمتاح)" if not preferred else html.escape(preferred)
    return (
        f"🧠 <b>المزوّد والموديل</b>\n{DIVIDER}\n"
        f"المفضّل حاليًا: <b>{label}</b>\n\n"
        "اختار مزوّد تفضّله، والبوت هيجرّبه الأول. لو وقع أو وصل حده، "
        "بيروح للي بعده لوحده — مفيش رسالة خطأ بتوصلك إلا لو الكل وقع."
    )


def models_kb(status: list[dict], preferred: str) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    auto_mark = " ✅" if not preferred else ""
    rows.append([_btn(f"تلقائي{auto_mark}", "pick:auto")])
    for item in status:
        name = str(item.get("name"))
        label = str(item.get("label") or name)
        icon = STATE_ICON.get(item.get("state"), "⚪")
        mark = " ✅" if name == preferred else ""
        rows.append([_btn(f"{icon} {label}{mark}", f"pick:{name}")])
    rows.append(_back_row("home"))
    return _kb(rows)


# ───────────────────────── حسابي ─────────────────────────

def account_text(user: dict, is_admin: bool) -> str:
    credits = "♾️ غير محدود" if is_admin else str(user.get("credits", 0))
    return (
        f"👤 <b>حسابك</b>\n{DIVIDER}\n"
        f"🆔 <code>{user.get('user_id')}</code>\n"
        f"🔋 الرصيد: <b>{credits}</b>\n"
        f"👥 إحالات: <b>{user.get('referral_count', 0)}</b>\n"
        f"🧠 حقائق محفوظة: <b>{user.get('facts_count', 0)}</b>\n"
        f"📦 مشاريع: <b>{user.get('projects_count', 0)}</b>\n"
        f"💬 رسائل: <b>{user.get('messages_count', 0)}</b>\n"
        f"👑 أدمن: <b>{'نعم' if is_admin else 'لا'}</b>"
    )


def account_kb(mini_url: str = "") -> InlineKeyboardMarkup:
    rows = [
        [_btn("🎁 ادعُ صحابك", "menu:invite"), _btn("🧠 الحقائق", "menu:facts")],
        [_btn("📦 مشاريعي", "menu:projects"), _btn("🧹 امسح المحادثة", "menu:clear")],
        _back_row("home"),
    ]
    if mini_url:
        from aiogram.types import WebAppInfo

        rows.insert(0, [InlineKeyboardButton(text="📱 مركز التحكم", web_app=WebAppInfo(url=mini_url))])
    return _kb(rows)


# ───────────────────────── مساعدة ─────────────────────────

def help_text(reward: int) -> str:
    return (
        f"❓ <b>مساعدة</b>\n{DIVIDER}\n"
        "<b>من غير أي أمر:</b>\n"
        "• ابعت سؤال → يرد عليك بذاكرة المحادثة\n"
        "• ابعت صورة → يقراها ويشرحها أو يستخرج منها نص\n"
        "• ابعت ملف (PDF · TXT · ZIP · APK) → يحلله\n\n"
        "<b>أوامر سريعة:</b>\n"
        "• <code>/app وصف</code> — يبني تطبيق صغير بملف ولينك\n"
        "• <code>/bot وصف</code> — يبني بوت تيليجرام كامل\n"
        "• <code>/file وصف</code> — يبني أي ملف ويرجعه\n"
        "• <code>/remember نص</code> · <code>/facts</code> · <code>/clear</code> — الذاكرة\n"
        "• <code>/credits</code> · <code>/invite</code> — النقاط والدعوات\n"
        "• <code>/menu</code> — تفتح القائمة دي في أي وقت\n\n"
        f"🎁 كل صاحب تدعوه: <b>+{int(reward)}</b> رسالة"
    )


def help_kb() -> InlineKeyboardMarkup:
    return _kb([[_btn("◀️ رجوع", "menu:home")]])


# ───────────────────────── الإدارة ─────────────────────────

def admin_text(status: list[dict], keyed: int, env_keys: int) -> str:
    return (
        f"⚙️ <b>الإدارة</b>\n{DIVIDER}\n"
        f"🔑 مزوّدين بمفتاح: <b>{keyed}</b> · مفاتيح من البيئة: <b>{env_keys}</b>\n\n"
        "<b>أوامر الأدمن:</b>\n"
        "• <code>/addkey provider key</code> — يضيف مفتاح مزوّد (بيتخزن مشفّر في قاعدة البيانات، والرسالة بتتمسح)\n"
        "• <code>/keys</code> — يعرض المزوّدين وحالة مفتاح كل واحد (من غير ما يظهر أي مفتاح)\n"
        "• <code>/delkey provider</code> — يشيل مفتاح\n"
        "• <code>/setbot token</code> — يغيّر توكن البوت ويعمل إعادة تشغيل\n"
        "• <code>/stats</code> · <code>/providers</code> · <code>/export</code>"
    )


def admin_kb() -> InlineKeyboardMarkup:
    return _kb([[_btn("📊 المزوّدين", "menu:providers"), _btn("◀️ رجوع", "menu:home")]])


# ───────────────────────── شاشات إرشادية ─────────────────────────

HOWTO = {
    "howto": (
        "💬 <b>اسأل أي حاجة</b>\n"
        "اكتب سؤالك عادي في الشات — مش محتاج أمر.\n"
        "البوت فاكر آخر رسايل المحادثة، وبيستخدم الحقائق اللي حفظتها بـ<code>/remember</code>."
    ),
    "howto_photo": (
        "🖼️ <b>اقرا صورة</b>\n"
        "ابعت الصورة كصورة عادية (مش كملف) وهيرد عليك بتحليلها.\n"
        "ممكن تكتب سؤالك مع الصورة: «استخرج النص» أو «إيه اللي غلط هنا؟»"
    ),
    "howto_file": (
        "📄 <b>حلّل ملف</b>\n"
        "ابعت الملف (PDF · TXT · MD · JSON · CSV · كود · ZIP · APK) وهيتقرا ويتحلل.\n"
        "APK وZIP بيتحللوا من الفهرس بدون تشغيل — آمن."
    ),
}


def howto_kb() -> InlineKeyboardMarkup:
    return _kb([[_btn("◀️ رجوع", "menu:home")]])
