"""نقطة التشغيل.

وضعين:
  * webhook (الافتراضي لما PUBLIC_URL موجود): سيرفر واحد = ويبهوك تيليجرام +
    معاينة + التطبيق المصغّر + لوحة الأدمن. ده اللي بيتشغّل على الاستضافة.
  * polling (لما مفيش دومين): البوت بيجيب التحديثات بنفسه. مناسب للتشغيل
    المحلي والتجربة السريعة.
"""

from __future__ import annotations

import asyncio
import html
import logging
from datetime import datetime, timezone

import httpx

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, MenuButtonWebApp, WebAppInfo
from aiogram.webhook.aiohttp_server import SimpleRequestHandler
from aiohttp import web

from . import handlers, i18n, web_routes
from .ai import AIPool
from .config import Config, load_config
from .db import Database
from .providers import load_provider_configs
from .ratelimit import RateLimiter

logger = logging.getLogger(__name__)


def build_pool(config: Config) -> AIPool:
    providers = load_provider_configs(config.providers_file, default_max_tokens=config.ai_max_tokens)
    if not providers:
        raise SystemExit(
            "مفيش مزوّد ذكاء اصطناعي متاح.\n"
            "الكتالوج المدمج لازم يوفّر مزوّدين بدون مفتاح؛ لو كله متعطّل شوف "
            "PROVIDERS_DISABLED، أو املأ AI_API_KEY أو providers.json."
        )
    return AIPool(providers)


def build_runtime(config: Config, pool: AIPool) -> tuple[Bot, Dispatcher, Database]:
    db = Database(config.db_path, config.db_url, config.db_auth_token)
    limiter = RateLimiter(config.rate_per_min, config.rate_per_day)
    runtime: dict = {"bot_username": config.bot_username}

    bot = Bot(
        config.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher["config"] = config
    dispatcher["db"] = db
    dispatcher["ai"] = pool
    dispatcher["limiter"] = limiter
    dispatcher["runtime"] = runtime
    dispatcher.include_router(handlers.router)

    @dispatcher.update.outer_middleware()
    async def _user_language(handler, event, data):
        """بيحمّل لغة المستخدم مرة واحدة لكل تحديث (prefs) قبل أي رد."""
        try:
            user = getattr(event, "from_user", None)
            db = data.get("db")
            if user is not None and db is not None:
                i18n.set_lang(await i18n.lang_for(db, user.id))
            else:
                i18n.set_lang(i18n.DEFAULT_LANG)
        except Exception:  # noqa: BLE001 - الترجمة مش بتكسر البوت
            i18n.set_lang(i18n.DEFAULT_LANG)
        return await handler(event, data)

    @dispatcher.update.outer_middleware()
    async def _count_updates(handler, event, data):
        """يعدّ التحديثات اللي وصلت (بيتعرض في /healthz) — مش بيغيّر أي سلوك."""
        import datetime as _dt

        runtime["update_count"] = int(runtime.get("update_count", 0)) + 1
        runtime["last_update_at"] = _dt.datetime.now(_dt.timezone.utc).isoformat(
            timespec="seconds"
        )
        try:
            event_user = getattr(event, "from_user", None)
            if event_user is not None:
                runtime["last_user_id"] = event_user.id
                logger.info(
                    "تحديث من مستخدم id=%s username=@%s admin=%s",
                    event_user.id,
                    event_user.username or "-",
                    event_user.id in config.admin_ids,
                )
        except Exception:  # noqa: BLE001 - تسجيل بس
            pass
        result = await handler(event, data)
        runtime["last_reply_ok"] = True
        return result

    return bot, dispatcher, db


async def send_due_reminders(bot: Bot, db: Database) -> int:
    """يبعت كل تذكير ميعاده جيه ويرجّع عدد اللي اتبعت (بيتنادى من حلقة التذكيرات)."""
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    sent = 0
    for row in await db.due_reminders(now_iso):
        try:
            await bot.send_message(
                row["user_id"], "⏰ <b>تذكير</b>\n" + html.escape(row["text"])
            )
        except Exception as exc:  # noqa: BLE001 - مستخدم حاجب البوت مثلًا
            logger.warning("تذكير %s فشل: %s", row["id"], exc)
        await db.mark_reminder_sent(row["id"])
        sent += 1
    return sent


def create_app(config: Config, pool: AIPool | None = None) -> web.Application:
    pool = pool or build_pool(config)
    bot, dispatcher, db = build_runtime(config, pool)
    runtime = dispatcher["runtime"]

    app = web.Application()
    app["dispatcher"] = dispatcher
    web_routes.setup_web_routes(app, config, db, pool, bot, runtime)

    SimpleRequestHandler(
        dispatcher=dispatcher,
        bot=bot,
        secret_token=config.webhook_secret,
    ).register(app, path=config.webhook_path)

    keepalive: dict = {}

    async def keepalive_loop(url: str, minutes: int) -> None:
        """بينبّه البوت نفسه كل شوية عشان الاستضافة المجانية متوقفوش (spin-down)."""
        interval = max(60, minutes * 60)
        while True:
            await asyncio.sleep(interval)
            try:
                async with httpx.AsyncClient(timeout=20.0) as client:
                    await client.get(f"{url}/healthz")
            except Exception as exc:  # noqa: BLE001 - تنبيه بس
                logger.warning("self-ping فشل: %s", exc)

    async def reminder_loop() -> None:
        """كل 20 ثانية: يبعت أي تذكير ميعاده جيه."""
        while True:
            await asyncio.sleep(20)
            try:
                await send_due_reminders(bot, db)
            except Exception as exc:  # noqa: BLE001 - الحلقة متقفش
                logger.warning("حلقة التذكيرات: %s", exc)

    async def on_startup(_: web.Application) -> None:
        await db.connect()
        try:
            me = await bot.get_me()
            runtime["bot_username"] = me.username or config.bot_username
        except Exception as exc:
            logger.warning("تعذر جلب بيانات البوت (getMe): %s", exc)
        await bot.set_webhook(
            url=config.webhook_url,
            secret_token=config.webhook_secret,
            drop_pending_updates=True,
            allowed_updates=dispatcher.resolve_used_update_types(),
        )
        try:
            await bot.set_my_commands(
                [
                    BotCommand(command="start", description="ابدأ من الأول"),
                    BotCommand(command="menu", description="القائمة والأزرار"),
                    BotCommand(command="mode", description="غيّر أسلوب الرد"),
                    BotCommand(command="new", description="محادثة جديدة"),
                    BotCommand(command="chats", description="محادثاتي"),
                    BotCommand(command="prompts", description="مكتبة برومبتات"),
                    BotCommand(command="image", description="ولّد صورة"),
                    BotCommand(command="remind", description="تذكير"),
                    BotCommand(command="reminders", description="تذكيراتي"),
                    BotCommand(command="app", description="ابني تطبيق صغير"),
                    BotCommand(command="bot", description="ابني بوت تيليجرام"),
                    BotCommand(command="file", description="ابني ملف"),
                    BotCommand(command="remember", description="خلّيني أفتكر حاجة"),
                    BotCommand(command="credits", description="رصيدي"),
                    BotCommand(command="invite", description="ادعُ صحابك"),
                    BotCommand(command="help", description="مساعدة"),
                ]
            )
        except Exception as exc:  # noqa: BLE001 - مش حرج
            logger.warning("تعذر ضبط أوامر البوت: %s", exc)
        if config.public_url.startswith("https://"):
            try:
                await bot.set_chat_menu_button(
                    menu_button=MenuButtonWebApp(
                        text="تطبيق ذكي",
                        web_app=WebAppInfo(url=config.mini_app_url),
                    )
                )
            except Exception as exc:
                logger.warning("تعذر ضبط زر القائمة للتطبيق المصغّر: %s", exc)
        keepalive["reminders"] = asyncio.create_task(reminder_loop())
        if config.keepalive_minutes and config.public_url.startswith("http"):
            keepalive["task"] = asyncio.create_task(
                keepalive_loop(config.public_url, config.keepalive_minutes)
            )
            logger.info("self-ping كل %d دقيقة مفعّل", config.keepalive_minutes)
        logger.info(
            "البوت شغال (webhook) | %s | المزوّدين: %d | @%s",
            config.webhook_url,
            pool.provider_count,
            runtime.get("bot_username") or "-",
        )

    async def on_cleanup(_: web.Application) -> None:
        for key in ("task", "reminders"):
            task = keepalive.get(key)
            if task is not None:
                task.cancel()
        await pool.close()
        await db.close()
        await bot.session.close()

    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    return app


async def run_polling(config: Config, pool: AIPool | None = None) -> None:
    pool = pool or build_pool(config)
    bot, dispatcher, db = build_runtime(config, pool)
    runtime = dispatcher["runtime"]
    await db.connect()
    try:
        me = await bot.get_me()
        runtime["bot_username"] = me.username or config.bot_username
        await bot.delete_webhook(drop_pending_updates=True)
        logger.info(
            "البوت شغال (polling) | المزوّدين: %d | @%s",
            pool.provider_count,
            runtime.get("bot_username") or "-",
        )
        await dispatcher.start_polling(bot, allowed_updates=dispatcher.resolve_used_update_types())
    finally:
        await pool.close()
        await db.close()
        await bot.session.close()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    config = load_config()
    if config.mode == "polling":
        asyncio.run(run_polling(config))
    else:
        web.run_app(create_app(config), host=config.host, port=config.port, print=None)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
