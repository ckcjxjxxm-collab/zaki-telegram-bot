"""اختبارات آليّة لسلوك البوت في الجروبات (بدون شبكة ولا تيليجرام حقيقي).

    python3 -m tests.test_groups

القاعدة اللي بنختبرها: في الجروب البوت ميردش غير لما يتعمله منشن أو حد يرد على رسالته.
"""

from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bot import handlers  # noqa: E402
from bot.config import Config  # noqa: E402
from bot.db import Database  # noqa: E402
from bot.quota import Costs  # noqa: E402
from bot.ratelimit import RateLimiter  # noqa: E402

BOT_USERNAME = "zaki_test_bot"


def ok(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(f"فشل: {label}")
    print(f"  ✅ {label}")


class FakeBot:
    def __init__(self) -> None:
        self.actions: list[tuple[int, str]] = []

    async def send_chat_action(self, chat_id, action) -> None:
        self.actions.append((int(chat_id), str(action)))

    async def get_chat_member(self, chat_id, user_id):
        return SimpleNamespace(status=SimpleNamespace(value="member"))


class FakeAI:
    def __init__(self) -> None:
        self.calls = 0

    async def chat(self, messages, prefer=None, budget=None):
        self.calls += 1
        return "رد تجريبي من ذكي"

    @property
    def provider_count(self) -> int:
        return 1

    def status(self):
        return []


class FakeMessage:
    def __init__(
        self,
        *,
        text: str = "",
        user_id: int = 42,
        chat_id: int = -1001,
        chat_type: str = "group",
        reply_to=None,
    ) -> None:
        self.text = text
        self.chat = SimpleNamespace(id=chat_id, type=chat_type)
        self.from_user = SimpleNamespace(
            id=user_id, username="tester", first_name="Tester", is_bot=False
        )
        self.reply_to_message = reply_to
        self.answers: list[str] = []
        self.replies: list[str] = []
        self.message_id = 1

    async def answer(self, text, **kwargs):
        self.answers.append(str(text))
        return self

    async def reply(self, text, **kwargs):
        self.replies.append(str(text))
        return self

    async def edit_text(self, text, **kwargs):
        self.answers.append(str(text))
        return self


def bot_message(user_id: int = 999) -> FakeMessage:
    """رسالة سابقة من البوت نفسه (عشان اختبار الرد عليها)."""
    message = FakeMessage(text="رد قديم من البوت", user_id=user_id)
    message.from_user = SimpleNamespace(id=user_id, username=BOT_USERNAME, first_name="Zaki", is_bot=True)
    return message


async def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        config = Config(
            bot_token="123456:TEST-TOKEN",
            bot_username=BOT_USERNAME,
            ai_api_key="",
            ai_base_url="https://api.openai.com/v1",
            ai_model="gpt-4o-mini",
            ai_max_tokens=1024,
            ai_supports_vision=False,
            providers_file=Path(tmp) / "providers.json",
            public_url="https://example.com",
            mode="webhook",
            host="127.0.0.1",
            port=8080,
            webhook_path="/tg/webhook",
            webhook_secret="secret",
            admin_ids=(777,),
            admin_panel_token="panel",
            db_path=Path(tmp) / "app.db",
            workspace_dir=Path(tmp) / "workspace",
            rate_per_min=8,
            rate_per_day=150,
            max_history=6,
            welcome_credits=10,
            referral_credits=20,
            costs=Costs(chat=1, vision=2, file=2, app=4, bot=4),
            required_channel="",
            required_channel_url="",
            max_file_mb=15,
            keepalive_minutes=0,
        )
        db = Database(config.db_path)
        await db.connect()
        bot = FakeBot()
        ai = FakeAI()
        limiter = RateLimiter(config.rate_per_min, config.rate_per_day)
        runtime = {"bot_username": BOT_USERNAME}

        async def send(message: FakeMessage) -> None:
            await handlers.on_group_text(
                message=message,
                bot=bot,
                config=config,
                db=db,
                ai=ai,
                limiter=limiter,
                runtime=runtime,
            )

        async def send_private(message: FakeMessage) -> None:
            await handlers.on_text(
                message=message,
                bot=bot,
                config=config,
                db=db,
                ai=ai,
                limiter=limiter,
                runtime=runtime,
            )

        print("▶ الجروبات")
        plain = FakeMessage(text="ازيك يا جماعة، فيه حد هنا؟")
        await send(plain)
        ok(not plain.answers and not plain.replies and ai.calls == 0, "رسالة عادية من غير منشن → مفيش رد")

        mention = FakeMessage(text=f"@{BOT_USERNAME} اشرح لي الذكاء الاصطناعي")
        await send(mention)
        ok(bool(mention.answers or mention.replies) and ai.calls == 1, "@منشن → رد")

        reply_to_bot = FakeMessage(text="كمّل كلامك", reply_to=bot_message())
        await send(reply_to_bot)
        ok(bool(reply_to_bot.answers or reply_to_bot.replies) and ai.calls == 2, "رد على رسالة البوت → رد")

        human = bot_message(user_id=55)
        human.from_user = SimpleNamespace(id=55, username="someone", first_name="Someone", is_bot=False)
        reply_to_human = FakeMessage(text="أنا برد على صاحبي", reply_to=human)
        await send(reply_to_human)
        ok(not reply_to_human.answers and not reply_to_human.replies and ai.calls == 2, "رد على حد تاني → مفيش رد")

        empty = FakeMessage(text=f"@{BOT_USERNAME}")
        await send(empty)
        ok(bool(empty.replies) and "سؤالك" in empty.replies[0], "منشن لوحده → بيطلب السؤال")

        print("▶ الخاص")
        private = FakeMessage(text="ازيك", chat_id=42, chat_type="private")
        await send_private(private)
        ok(bool(private.answers) and ai.calls == 3, "الخاص → رد عادي من غير منشن")

        await db.close()
    print("\nكل اختبارات الجروبات نجحت ✅")


if __name__ == "__main__":
    asyncio.run(main())
