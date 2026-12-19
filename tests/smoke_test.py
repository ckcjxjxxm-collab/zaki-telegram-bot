"""اختبار تشغيل كامل بالويبهوك (يتشغّل على VPS بعد تثبيت المكتبات — محتاج aiogram 3).

    python3 -m tests.smoke_test

بيقلع التطبيق فعليًا بمزوّد ذكاء اصطناعي وهمي وواجهة تيليجرام وهمية (Bot.__call__)،
ويبعت تحديثات ويبهوك بنفس شكل تحديثات تيليجرام الحقيقية — من غير أي اتصال شبكي.
لو aiogram 3 مش متثبّت (زي بيئة التطوير على الموبايل) الاختبار بيتخطّى برسالة واضحة.
"""

from __future__ import annotations

import asyncio
import io
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _skip(reason: str) -> None:
    print(f"⏭️  تخطي اختبار التشغيل: {reason}")
    print("   (شغّله على VPS بعد: pip install -r requirements.txt)")
    raise SystemExit(0)


try:
    import aiogram
    from aiogram import Bot
    from aiogram.types import Chat, ChatMemberMember, Message, User
except Exception as exc:  # pragma: no cover - مكتبة مش متثبّتة
    _skip(f"aiogram مش متاح ({exc})")

if not getattr(aiogram, "__version__", "").startswith("3."):
    _skip(f"المطلوب aiogram 3 والمتاح {getattr(aiogram, '__version__', '?')}")

TMP = Path(tempfile.mkdtemp(prefix="tgbot-smoke-"))
os.environ.update(
    {
        "BOT_TOKEN": "123456:TEST-TOKEN",
        "BOT_USERNAME": "smoke_test_bot",
        "AI_API_KEY": "test-key",
        "AI_BASE_URL": "http://127.0.0.1:1/v1",
        "AI_MODEL": "fake-model",
        "AI_SUPPORTS_VISION": "1",
        "PROVIDERS_FILE": "tests/.no_such_providers.json",
        "PUBLIC_URL": "https://example.test",
        "WEBHOOK_SECRET": "test-secret",
        "WEBHOOK_PATH": "/tg/webhook",
        "ADMIN_IDS": "777",
        "ADMIN_PANEL_TOKEN": "smoke-admin-token",
        "REQUIRED_CHANNEL": "",
        "REQUIRED_CHANNEL_URL": "",
        "WELCOME_CREDITS": "10",
        "REFERRAL_CREDITS": "20",
        "DB_PATH": str(TMP / "app.db"),
        "WORKSPACE_DIR": str(TMP / "workspace"),
    }
)

from aiohttp import ClientSession, web  # noqa: E402

from bot.config import load_config  # noqa: E402
from bot.main import create_app, send_due_reminders  # noqa: E402
from tests.test_core import sign_init_data  # noqa: E402

TINY_PNG = b"\x89PNG\r\n\x1a\nfake-png-bytes"
TEXT_FILE = b"hello world\n"

# مخرجات واجهة تيليجرام الوهمية
sent_messages: list[dict] = []
sent_documents: list[dict] = []
callback_answers: list[dict] = []
api_calls: list[str] = []
every_text: list[str] = []  # كل نص طلع للمستخدم، لفحص الجودة في الآخر


class FakePool:
    """مزوّد ذكاء اصطناعي وهمي بنفس واجهة AIPool."""

    def __init__(self) -> None:
        self.last_messages: list[dict] | None = None
        self.vision_calls = 0
        self.chat_calls = 0

    @property
    def provider_count(self) -> int:
        return 2

    def has_vision(self) -> bool:
        return True

    def status(self) -> list[dict]:
        return [
            {
                "name": "fake-primary",
                "model": "fake-model",
                "base_url": "https://fake.test/v1",
                "supports_vision": True,
                "state": "ready",
                "cooldown_seconds": 0,
                "failures": 0,
                "successes": 5,
                "last_error": "",
                "last_latency_ms": 12,
            },
            {
                "name": "fake-backup",
                "model": "fake-backup",
                "base_url": "https://fake2.test/v1",
                "supports_vision": False,
                "state": "cooldown",
                "cooldown_seconds": 30,
                "failures": 2,
                "successes": 0,
                "last_error": "http 429",
                "last_latency_ms": 0,
            },
        ]

    def reset_provider(self, name: str) -> bool:
        return name in ("fake-primary", "fake-backup")

    def fail_provider(self, name: str) -> bool:
        return name in ("fake-primary", "fake-backup")

    async def close(self) -> None:
        return None

    async def chat(
        self,
        messages: list[dict],
        temperature: float | None = None,
        max_tokens: int | None = None,
        require_vision: bool = False,
        prefer: str = "",
        budget: float | None = None,
    ) -> str:
        self.chat_calls += 1
        self.last_messages = messages
        last = messages[-1]["content"]
        if isinstance(last, list) or require_vision:
            self.vision_calls += 1
            return "دي صورة فيها مربع أزرق."
        if "ابنِ تطبيق ويب" in last:
            return (
                "اتفضل:\n```html\n<!DOCTYPE html>\n<html lang=\"ar\" dir=\"rtl\">"
                "<head><meta charset=\"utf-8\"><title>آلة</title></head>"
                "<body><h1 id=\"title\">آلة حاسبة</h1></body></html>\n```"
            )
        if "اكتب بوت تيليجرام" in last:
            return (
                "```python\nimport os\n\n"
                "def main():\n    print(os.getenv('BOT_TOKEN'))\n```"
            )
        if "اكتب الملف المطلوب" in last:
            return 'FILE: data.json\n```json\n{"ok": true}\n```'
        if "--- محتوى / ملخص الملف ---" in last:
            return "ده ملخص الملف: hello world."
        return "أهلاً بيك: " + last[:80]


def _first_user(message: Message) -> User:
    return message.from_user or User(id=0, is_bot=False, first_name="?")


async def fake_call(self, method, request_timeout=None):
    """بديل Bot.__call__: بيرد على استدعاءات Telegram API محليًا."""
    name = type(method).__name__
    api_calls.append(name)

    if name == "GetMe":
        return User(id=999, is_bot=True, first_name="Zaki", username="smoke_test_bot")
    if name == "SetWebhook":
        return True
    if name == "SetChatMenuButton":
        return True
    if name == "SendMessage":
        markup = getattr(method, "reply_markup", None)
        every_text.append(method.text or "")
        sent_messages.append(
            {
                "chat_id": int(method.chat_id),
                "text": method.text,
                "markup": markup,
                "parse_mode": method.parse_mode,
            }
        )
        return Message(
            message_id=len(sent_messages),
            date=datetime.now(),
            chat=Chat(id=int(method.chat_id), type="private"),
            text=method.text,
        )
    if name == "SendDocument":
        document = method.document
        filename = getattr(document, "filename", None) or "document"
        sent_documents.append({"chat_id": int(method.chat_id), "filename": filename})
        sent_messages.append(
            {
                "chat_id": int(method.chat_id),
                "text": method.caption or "[document]",
                "markup": None,
                "parse_mode": None,
            }
        )
        return Message(
            message_id=len(sent_messages),
            date=datetime.now(),
            chat=Chat(id=int(method.chat_id), type="private"),
            caption=method.caption,
        )
    if name == "SendChatAction":
        return True
    if name == "GetChatMember":
        user = User(id=int(method.user_id), is_bot=False, first_name="Member")
        return ChatMemberMember(user=user)
    if name == "AnswerCallbackQuery":
        callback_answers.append({"text": method.text, "alert": method.show_alert})
        return True
    if name == "EditMessageReplyMarkup":
        return True
    return True


async def fake_download(self, file, destination=None, **kwargs):
    data = TINY_PNG if "photo" in str(file) else TEXT_FILE
    if destination is not None and hasattr(destination, "write"):
        destination.write(data)
        if hasattr(destination, "seek"):
            destination.seek(0)
        return destination
    return io.BytesIO(data)


def user_json(user_id: int, first_name: str = "Tester", username: str = "tester") -> dict:
    return {"id": user_id, "is_bot": False, "first_name": first_name, "username": username}


def msg_update(
    update_id: int,
    text: str,
    user_id: int = 42,
    first_name: str = "Tester",
    username: str = "tester",
    **extra,
) -> dict:
    message = {
        "message_id": update_id,
        "date": int(time.time()),
        "chat": {"id": user_id, "type": "private"},
        "from": user_json(user_id, first_name, username),
        "text": text,
    }
    message.update(extra)
    return {"update_id": update_id, "message": message}


def check(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(f"فشل: {label}")
    print(f"  ✅ {label}")


async def main() -> None:
    Bot.__call__ = fake_call  # type: ignore[method-assign]
    Bot.download = fake_download  # type: ignore[method-assign]

    config = load_config()
    pool = FakePool()
    app = create_app(config, pool=pool)
    db = app["db"]

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]  # type: ignore[union-attr]
    base = f"http://127.0.0.1:{port}"
    headers = {"X-Telegram-Bot-Api-Secret-Token": config.webhook_secret}

    counter = 0

    def next_id() -> int:
        nonlocal counter
        counter += 1
        return counter

    async def send_update(session: ClientSession, update: dict, expect_status: int = 200) -> None:
        async with session.post(
            f"{base}{config.webhook_path}", json=update, headers=headers
        ) as resp:
            assert resp.status == expect_status, f"webhook رجع {resp.status}"
        await asyncio.sleep(0.45)

    async def send_text(session, text: str, user_id: int = 42, **kw) -> None:
        await send_update(session, msg_update(next_id(), text, user_id=user_id, **kw))

    try:
        async with ClientSession() as session:
            async with session.get(f"{base}/healthz") as resp:
                data = await resp.json()
                check(resp.status == 200 and data.get("ok") is True, "/healthz شغال")

            # ── /start والترحيب ──
            print("▶ /start والترحيب")
            sent_messages.clear()
            await send_text(session, "/start", first_name="أحمد", username="ahmed")
            welcome = [m for m in sent_messages if "أهلًا بيك" in (m["text"] or "")]
            check(bool(welcome), "ترحيب /start اتبعت")
            check("🎁" in welcome[0]["text"] and "10" in welcome[0]["text"], "الترحيب فيه هدية الرصيد")
            user42 = await db.get_user(42)
            check(user42 is not None and user42["credits"] == 10, "المستخدم اتسجل برصيد 10")
            menu_msgs = [m for m in sent_messages if m["markup"] is not None]
            check(bool(menu_msgs), "شاشة القائمة (بأزرارها) اتبعتت بعد الترحيب")
            markup = menu_msgs[0]["markup"]
            rows = getattr(markup, "inline_keyboard", None)
            if rows is None:
                rows = (markup or {}).get("inline_keyboard", [])
            labels = [
                (getattr(btn, "text", None) or (btn.get("text") if isinstance(btn, dict) else ""))
                for row in rows
                for btn in row
            ]
            check(any("المزوّد" in lab for lab in labels), "زرار المزوّد موجود في القائمة")
            check(any("مساعدة" in lab for lab in labels), "زرار المساعدة موجود في القائمة")

            # ── محادثة حرة + تقييم ──
            print("▶ المحادثة الحرة")
            sent_messages.clear()
            await send_text(session, "قولي حاجة")
            replies = [m for m in sent_messages if (m["text"] or "").startswith("أهلاً بيك")]
            check(bool(replies), "رد المحادثة اتبعت")
            check(replies[-1]["parse_mode"] is None, "رد الذكاء اتبعت كنص خام")
            check(replies[-1]["markup"] is not None, "أزرار 👍/👎 اتبعتت")
            buttons = replies[-1]["markup"].inline_keyboard
            check(
                len(buttons) == 1
                and len(buttons[0]) == 2
                and buttons[0][0].callback_data.startswith("fb:up:")
                and buttons[0][1].callback_data.startswith("fb:down:"),
                "صيغة أزرار التقييم صح",
            )
            feedback_id = int(buttons[0][0].callback_data.split(":")[-1])
            check((await db.get_user(42))["credits"] == 9, "المحادثة خصمت رسالة واحدة")
            check(replies[-1]["text"].startswith("أهلاً بيك"), "شكل الرد مطابق للوهمي")

            # ── /credits و /invite ──
            print("▶ /credits و /invite")
            sent_messages.clear()
            await send_text(session, "/credits")
            check(any("رصيدك: 9" in (m["text"] or "") for m in sent_messages), "/credits بيعرض الرصيد")
            sent_messages.clear()
            await send_text(session, "/invite")
            invite_text = "\n".join(m["text"] or "" for m in sent_messages)
            check("ref_42" in invite_text, "/invite فيه لينك الدعوة")
            check("smoke_test_bot" in invite_text, "اسم البوت جاي من getMe")

            # ── الأوامر الصغيرة: help / id / menu / mode / new / chats / prompts / remind / reminders / mini / lang ──
            print("▶ /help و /id و /menu")
            sent_messages.clear()
            await send_text(session, "/help")
            check(any("/credits" in (m["text"] or "") for m in sent_messages), "/help بيرجع دليل الأوامر")
            check(any(m["markup"] is not None for m in sent_messages), "/help فيه أزرار")
            sent_messages.clear()
            await send_text(session, "/id")
            check(
                any("رقمك" in (m["text"] or "") and "42" in (m["text"] or "") for m in sent_messages),
                "/id بيرجع رقم المستخدم",
            )
            sent_messages.clear()
            await send_text(session, "/menu")
            check(
                any(m["markup"] is not None and (m["text"] or "").strip() for m in sent_messages),
                "/menu بيرجع شاشة القائمة",
            )

            print("▶ سؤال الهوية")
            calls_before = pool.chat_calls
            credits_before = (await db.get_user(42))["credits"]
            sent_messages.clear()
            await send_text(session, "مين انت؟")
            identity = "\n".join(m["text"] or "" for m in sent_messages)
            check("ذكي" in identity, "سؤال الهوية بيرد باسم ذكي")
            check("Flint" not in identity, "سؤال الهوية مابيذكرش اسم الموديل")
            check(pool.chat_calls == calls_before, "سؤال الهوية مابيستهلكش استدعاء AI")
            check((await db.get_user(42))["credits"] == credits_before, "سؤال الهوية مجاني")

            print("▶ /mode و /new و /chats")
            sent_messages.clear()
            await send_text(session, "/mode")
            mode_msg = [m for m in sent_messages if m["markup"] is not None]
            check(bool(mode_msg), "/mode بيرجع شاشة الأوضاع")
            mode_buttons = [
                b.callback_data for row in mode_msg[0]["markup"].inline_keyboard for b in row
            ]
            check(
                sum(cb.startswith("mode:") for cb in mode_buttons) >= 3
                and all(cb.startswith(("mode:", "menu:")) for cb in mode_buttons),
                "كل الأوضاع معروضة كأزرار",
            )
            sent_messages.clear()
            await send_text(session, "/new")
            new_text = "\n".join(m["text"] or "" for m in sent_messages)
            check("محادثة جديدة" in new_text, "/new بيعمل محادثة جديدة")
            check("\\n" not in new_text, "/new مفيهوش \\n مكتوب بالغلط")
            sent_messages.clear()
            await send_text(session, "/chats")
            chats_msg = [m for m in sent_messages if m["markup"] is not None]
            check(bool(chats_msg) and "محادث" in (chats_msg[0]["text"] or ""), "/chats بيعرض المحادثات")

            print("▶ /prompts و /mini و /lang")
            sent_messages.clear()
            await send_text(session, "/prompts")
            lib_msg = [m for m in sent_messages if m["markup"] is not None]
            check(bool(lib_msg), "/prompts بيرجع مكتبة البرومبتات")
            lib_buttons = [
                b.callback_data for row in lib_msg[0]["markup"].inline_keyboard for b in row
            ]
            check(
                sum(cb.startswith("lib:") for cb in lib_buttons) >= 3
                and all(cb.startswith(("lib:", "menu:")) for cb in lib_buttons),
                "أزرار المكتبة كلها lib:",
            )
            sent_messages.clear()
            await send_text(session, "/mini")
            mini_text = "\n".join(m["text"] or "" for m in sent_messages)
            check("مركز تحكم" in mini_text, "/mini بيعرض لينك التطبيق")
            sent_messages.clear()
            await send_text(session, "/lang")
            check(
                any("الإنجليزي في البوت لسه مش متاح" in (m["text"] or "") for m in sent_messages),
                "/lang بيرد إن الإنجليزي مش متاح في البوت",
            )

            print("▶ /remind و /reminders")
            sent_messages.clear()
            await send_text(session, "/remind")
            remind_help = "\n".join(m["text"] or "" for m in sent_messages)
            check("/remind 10m" in remind_help, "/remind من غير وسائط بيعرض الصيغة")
            check("\\n" not in remind_help, "رسالة /remind مفيهاش \\n مكتوب بالغلط")
            sent_messages.clear()
            await send_text(session, "/remind 10m جرّب التذكير")
            remind_ok = "\n".join(m["text"] or "" for m in sent_messages)
            check("هفكّرك" in remind_ok and "جرّب التذكير" in remind_ok, "/remind 10m سجّل التذكير")
            check("\\n" not in remind_ok, "تأكيد /remind مفيهوش \\n مكتوب بالغلط")
            sent_messages.clear()
            await send_text(session, "/reminders")
            reminders_text = "\n".join(m["text"] or "" for m in sent_messages)
            check("جرّب التذكير" in reminders_text, "/reminders بيعرض التذكير المحفوظ")
            reminder_rows = await db.user_reminders(42, 10)
            check(len(reminder_rows) == 1, "التذكير متسجل في قاعدة البيانات")

            print("▶ تسليم التذكيرات (حلقة الإرسال)")
            past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(timespec="seconds")
            await db.add_reminder(42, "اشرب مياه", past)
            sent_messages.clear()
            delivered_count = await send_due_reminders(app["bot"], db)
            check(delivered_count == 1, "تذكير واحد اتبعت في الجولة")
            delivered = [m for m in sent_messages if "تذكير" in (m["text"] or "")]
            check(
                bool(delivered) and "اشرب مياه" in delivered[0]["text"],
                "نص التذكير وصل للمستخدم",
            )
            check("\\n" not in delivered[0]["text"], "رسالة التذكير مفيهاش \\n مكتوب بالغلط")
            check(await send_due_reminders(app["bot"], db) == 0, "نفس التذكير مابيتكررش")
            rows_after = await db.user_reminders(42, 10)
            check(
                all(r["text"] != "اشرب مياه" for r in rows_after),
                "التذكير المشحون خرج من قائمة المستخدم",
            )

            print("▶ الأمر المجهول")
            sent_messages.clear()
            await send_text(session, "/حاجة_مش_موجودة")
            check(
                any("الأمر ده مش معروف" in (m["text"] or "") for m in sent_messages),
                "الأمر المجهول بيرد برسالة مفهومة",
            )

            # ── الذاكرة ──
            print("▶ الذاكرة (remember/facts/forget/clear)")
            sent_messages.clear()
            await send_text(session, "/remember اسمي أحمد وبحب القهوة السادة")
            check(any("حفظتها" in (m["text"] or "") for m in sent_messages), "الحقيقة اتحفظت")
            facts = await db.list_facts(42)
            check(any("أحمد" in fact for fact in facts), "الحقيقة في الداتابيز")
            sent_messages.clear()
            await send_text(session, "اسمي إيه؟")
            system_prompt = (pool.last_messages or [{}])[0].get("content", "")
            check("اسمي أحمد" in system_prompt, "الحقيقة اتحقنت في الـ system prompt")
            sent_messages.clear()
            await send_text(session, "/facts")
            facts_text = "\n".join(m["text"] or "" for m in sent_messages)
            check("اسمي أحمد" in facts_text, "/facts بيعرض المحفوظ")
            fact_id = (await db.facts_with_ids(42))[0]["id"]
            sent_messages.clear()
            await send_text(session, f"/forget {fact_id}")
            check(await db.list_facts(42) == [], "/forget مسحت الحقيقة")
            sent_messages.clear()
            await send_text(session, "/clear")
            check(any("مسحت ذاكرة المحادثة" in (m["text"] or "") for m in sent_messages), "/clear بيصفّر التاريخ")

            # ── التقييم 👍 ──
            print("▶ أزرار التقييم")
            callback_answers.clear()
            callback_update = {
                "update_id": next_id(),
                "callback_query": {
                    "id": "cb-1",
                    "from": user_json(42),
                    "chat_instance": "ci-1",
                    "data": f"fb:up:{feedback_id}",
                    "message": {
                        "message_id": 1,
                        "date": int(time.time()),
                        "chat": {"id": 42, "type": "private"},
                        "from": {"id": 999, "is_bot": True, "first_name": "Zaki"},
                        "text": "رد",
                    },
                },
            }
            await send_update(session, callback_update)
            exported = await db.export_feedback(min_rating=1)
            check(len(exported) == 1 and exported[0]["prompt"] == "قولي حاجة", "تقييم 👍 اتسجل في الداتابيز")
            check(bool(callback_answers), "callback اتجاوب عليه")
            # نفس التقييم تاني → لأ
            await send_update(session, {**callback_update, "update_id": next_id()})
            check(len(await db.export_feedback(min_rating=1)) == 1, "التقييم المكرر مش بيتعدّل")

            # ── رفع رصيد المستخدم من API الأدمن عشان اختبارات التوليد ──
            admin_headers = {"X-Admin-Token": "smoke-admin-token"}
            async with session.post(
                f"{base}/admin/api/users/42/credits",
                json={"set": 100},
                headers=admin_headers,
            ) as resp:
                check(resp.status == 200 and (await resp.json())["credits"] == 100, "الأدمن زوّد الرصيد")

            # ── /app ──
            print("▶ /app (ميني أب + معاينة)")
            sent_messages.clear()
            sent_documents.clear()
            await send_text(session, "/app آلة حاسبة بسيطة")
            check(any("الميني أب جاهز" in (m["text"] or "") for m in sent_messages), "رسالة جاهزية الميني أب")
            check(any(d["filename"] == "index.html" for d in sent_documents), "ملف index.html اتبعت")
            projects = await db.user_projects(42)
            app_project = next((p for p in projects if p["kind"] == "app"), None)
            check(app_project is not None, "المشروع اتسجل في الداتابيز")
            check((await db.get_user(42))["credits"] == 96, "الميني أب خصم 4 رسايل")
            if app_project is not None:
                async with session.get(f"{base}/preview/{app_project['token']}/") as resp:
                    body = await resp.text()
                    check(resp.status == 200, "صفحة المعاينة شغالة")
                    check("آلة حاسبة" in body, "محتوى الميني أب ظاهر")
                    csp = resp.headers.get("Content-Security-Policy", "")
                    check("sandbox" in csp and "connect-src 'none'" in csp, "CSP بيمنع أي اتصال شبكة")
                async with session.get(f"{base}/preview/not-a-real-token/") as resp:
                    check(resp.status == 404, "توكن غلط بيرجع 404")

            # ── /bot ──
            print("▶ /bot")
            sent_messages.clear()
            sent_documents.clear()
            await send_text(session, "/bot بوت ترحيب")
            names = {d["filename"] for d in sent_documents}
            check("bot.py" in names, "ملف bot.py اتبعت")
            check("requirements.txt" in names, "ملف requirements.txt اتبعت")
            check((await db.get_user(42))["credits"] == 92, "البوت خصم 4 رسايل")

            # ── /file ──
            print("▶ /file")
            sent_messages.clear()
            sent_documents.clear()
            await send_text(session, "/file ملف إعدادات JSON")
            check(any(d["filename"] == "data.json" for d in sent_documents), "الملف المولّد اتبعت بالاسم الصح")
            check((await db.get_user(42))["credits"] == 90, "الملف خصم 2 رسالة")

            # ── قراءة ملف مرفوع (TXT) ──
            print("▶ قراءة الملفات المرفوعة")
            sent_messages.clear()
            sent_documents.clear()
            doc_update = msg_update(
                next_id(),
                "",
                caption="لخص الملف ده",
                document={
                    "file_id": "doc-1",
                    "file_unique_id": "doc-u1",
                    "file_name": "notes.txt",
                    "mime_type": "text/plain",
                    "file_size": len(TEXT_FILE),
                },
            )
            await send_update(session, doc_update)
            reply_text = "\n".join(m["text"] or "" for m in sent_messages)
            check("ده ملخص الملف" in reply_text, "تحليل الملف رجع رد")
            check((await db.get_user(42))["credits"] == 88, "قراءة الملف خصمت 2 رسالة")

            # ── قراءة صورة ──
            print("▶ قراءة الصور (vision)")
            sent_messages.clear()
            photo_update = msg_update(
                next_id(),
                "",
                caption="ايه ده؟",
                photo=[
                    {
                        "file_id": "photo-1",
                        "file_unique_id": "photo-u1",
                        "width": 10,
                        "height": 10,
                        "file_size": len(TINY_PNG),
                    }
                ],
            )
            await send_update(session, photo_update)
            reply_text = "\n".join(m["text"] or "" for m in sent_messages)
            check("مربع أزرق" in reply_text, "رد الصورة رجع من مسار vision")
            check(pool.vision_calls >= 1, "require_vision اتبعت للمزوّد")
            check((await db.get_user(42))["credits"] == 86, "الصورة خصمت 2 رسايل")

            # ── /projects ──
            print("▶ /projects")
            sent_messages.clear()
            await send_text(session, "/projects")
            check(any("آخر أعمالك" in (m["text"] or "") for m in sent_messages), "/projects بيرجع الأعمال")

            # ── الإحالات ──
            print("▶ نظام الإحالات")
            sent_messages.clear()
            await send_text(session, "/start", user_id=4242, first_name="داعي", username="da3i")
            await send_text(session, "/start ref_4242", user_id=43, first_name="منة", username="menna")
            user43 = await db.get_user(43)
            check(user43 is not None and user43["referred_by"] == 4242, "referred_by اتسجل")
            check(user43["credits"] == 10, "المدعو واخد هدية الترحيب")
            check((await db.get_user(42))["credits"] == 86, "مفيش مكافأة قبل أول استخدام")
            sent_messages.clear()
            await send_text(session, "سلام", user_id=43, first_name="منة", username="menna")
            referrer = await db.get_user(4242)
            check(referrer["credits"] == 30, "الداعي خد +20 بعد أول عملية ناجحة للمدعو")
            check(referrer["referral_count"] == 1, "عدّاد إحالات الداعي زاد")
            check(
                any(m["chat_id"] == 4242 and "كسبت" in (m["text"] or "") for m in sent_messages),
                "الداعي وصله إشعار المكافأة",
            )
            sent_messages.clear()
            await send_text(session, "رسالة تانية", user_id=43, first_name="منة", username="menna")
            check((await db.get_user(4242))["credits"] == 30, "المكافأة مش بتتكرر")

            # ── الرصيد القليل والمنتهي ──
            print("▶ تنبيهات الرصيد")
            await db.set_credits(43, 3)
            sent_messages.clear()
            await send_text(session, "باقي شوية", user_id=43, first_name="منة", username="menna")
            low = [m for m in sent_messages if "فاضل لك" in (m["text"] or "")]
            check(bool(low) and low[0]["markup"] is not None, "تنبيه الرصيد القليل اتبعت مع أزرار الدعوة")
            check((await db.get_user(43))["credits"] == 2, "الرصيد اتخصم صح")
            await db.set_credits(43, 0)
            sent_messages.clear()
            calls_before = pool.chat_calls
            await send_text(session, "مش هقدر", user_id=43, first_name="منة", username="menna")
            exhausted = [m for m in sent_messages if "رصيدك خلص" in (m["text"] or "")]
            check(bool(exhausted) and exhausted[0]["markup"] is not None, "رسالة نفاد الرصيد اتبعتت")
            check((await db.get_user(43))["credits"] == 0, "مفيش خصم لما الرصيد مش كافي")
            check(pool.chat_calls == calls_before, "مفيش استدعاء AI لما الرصيد صفر")

            # ── أوامر الأدمن ──
            print("▶ أوامر الأدمن")
            sent_messages.clear()
            await send_text(session, "/admin", user_id=42)
            check(any("للأدمن فقط" in (m["text"] or "") for m in sent_messages), "غير الأدمن مرفوض")
            sent_messages.clear()
            await send_text(session, "/admin", user_id=777, first_name="الأدمن", username="boss")
            check(any("لوحة الأدمن" in (m["text"] or "") for m in sent_messages), "/admin فتح للأدمن")
            await db.ensure_user(777, "boss", "الأدمن", 10)
            sent_messages.clear()
            await send_text(session, "/providers", user_id=777, first_name="الأدمن", username="boss")
            prov_text = "\n".join(m["text"] or "" for m in sent_messages)
            check("fake-primary" in prov_text and "🟡" in prov_text, "/providers بيعرض حالة المزوّدين")
            sent_messages.clear()
            sent_documents.clear()
            await send_text(session, "/export", user_id=777, first_name="الأدمن", username="boss")
            check(any(d["filename"] == "finetune_dataset.jsonl" for d in sent_documents), "/export صدّر JSONL")
            sent_messages.clear()
            await send_text(session, "/stats", user_id=777, first_name="الأدمن", username="boss")
            check(any("إحصائيات" in (m["text"] or "") for m in sent_messages), "/stats شغال")

            # ── API التطبيق المصغّر + لوحة الأدمن ──
            print("▶ التطبيق المصغّر ولوحة الأدمن (HTTP)")
            async with session.get(f"{base}/app/") as resp:
                check(resp.status == 200 and "ذكي" in await resp.text(), "صفحة التطبيق المصغّر شغالة")
            init_42 = sign_init_data(user_json(42, "أحمد", "ahmed"), config.bot_token)
            async with session.get(
                f"{base}/api/me", headers={"X-Telegram-Init-Data": init_42}
            ) as resp:
                me = await resp.json()
                check(
                    resp.status == 200
                    and me["credits"] == 86
                    and me["invite_link"].endswith("?start=ref_42"),
                    "/api/me بيرجع الرصيد والدعوات",
                )
            async with session.get(f"{base}/api/me") as resp:
                check(resp.status == 401, "/api/me بدون مصادقة → 401")
            async with session.get(f"{base}/admin/") as resp:
                check(resp.status == 200 and "لوحة تحكم" in await resp.text(), "صفحة لوحة الأدمن شغالة")
            async with session.get(f"{base}/admin/api/overview", headers=admin_headers) as resp:
                overview = await resp.json()
                check(
                    resp.status == 200
                    and overview["users"] >= 3
                    and overview["referrals"] == 1
                    and overview["provider_count"] == 2,
                    "/admin/api/overview بيرجع الإحصائيات",
                )
            async with session.get(f"{base}/admin/api/overview") as resp:
                check(resp.status == 401, "لوحة الأدمن بدون مصادقة → 401")

        # ── الويبوك بيفحص السر ──
        async with ClientSession() as session:
            async with session.post(
                f"{base}{config.webhook_path}",
                json=msg_update(99999, "سلام"),
                headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"},
            ) as resp:
                check(resp.status in (401, 403), "ويبهوك بسر غلط بيترفض")
    finally:
        await runner.cleanup()

    # ── فحص جودة كل النصوص اللي طلعت للمستخدم في الجولة ──
    print("▶ فحص نصوص الرسائل")
    check(bool(every_text), "في نصوص اتفحصت")
    check(not [t for t in every_text if "\\n" in t], "مفيش رسالة فيها \\n مكتوب بالغلط")
    check(not [t for t in every_text if "{" in t and "}" in t], "مفيش رسالة فيها متغيّر {…} ماتعوّضش")
    check(not [t for t in every_text if "None" in t], "مفيش رسالة فيها None")
    check(not [t for t in every_text if not t.strip()], "مفيش رسالة فاضية")

    print("\nكل اختبارات التشغيل الكامل نجحت ✅")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except AssertionError:
        import traceback

        traceback.print_exc()
        sys.exit(1)
