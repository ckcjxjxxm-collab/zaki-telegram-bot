"""مدخل Vercel: غلاف ASGI رقيق حوالين ويبهوك aiogram.

Vercel بيشغّل الدالة عند كل رسالة تيليجرام (webhook)، فالبوت مش محتاج سيرفر شغّال
٢٤ ساعة. الإعداد نفسه اللي في bot/ بالظبط — نفس المزوّدين والـfallback والأوامر.

المتغيرات المطلوبة على Vercel:
    BOT_TOKEN · WEBHOOK_SECRET · ADMIN_IDS · MODE=webhook
واختياري: DB_PATH=/tmp/app.db · PROVIDERS_DISABLED=grexlabs,aihorde
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aiogram.types import Update  # noqa: E402

from bot.ai import AIPool  # noqa: E402
from bot.config import load_config  # noqa: E402
from bot.db import Database  # noqa: E402
from bot.main import build_runtime  # noqa: E402
from bot.providers import load_provider_configs  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("vercel")

_state: dict = {}
_lock = asyncio.Lock()


async def _get_runtime() -> dict:
    """يهيّئ البوت مرة واحدة لكل نسخة من الدالة (cold start واحد)."""
    if _state.get("ready"):
        return _state
    async with _lock:
        if _state.get("ready"):
            return _state
        config = load_config()
        providers = load_provider_configs(config.providers_file, default_max_tokens=config.ai_max_tokens)
        if not providers:
            raise RuntimeError("مفيش مزوّد ذكاء اصطناعي متاح")
        pool = AIPool(providers)
        bot, dispatcher, db = build_runtime(config, pool)
        await db.connect()
        try:
            me = await bot.get_me()
            dispatcher["runtime"]["bot_username"] = me.username or config.bot_username
        except Exception as exc:  # noqa: BLE001 - مش حرج
            logger.warning("getMe فشل: %s", exc)
        _state.update(
            {"ready": True, "config": config, "pool": pool, "bot": bot, "dispatcher": dispatcher, "db": db}
        )
        return _state


async def _read_body(receive) -> bytes:
    body = b""
    while True:
        message = await receive()
        if message["type"] != "http.request":
            break
        body += message.get("body", b"")
        if not message.get("more_body"):
            break
    return body


async def _respond(send, status: int, payload: dict) -> None:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json; charset=utf-8"),
                (b"content-length", str(len(data)).encode()),
            ],
        }
    )
    await send({"type": "http.response.body", "body": data})


async def app(scope, receive, send) -> None:
    if scope["type"] == "lifespan":
        while True:
            message = await receive()
            if message["type"] == "lifespan.startup":
                await send({"type": "lifespan.startup.complete"})
            elif message["type"] == "lifespan.shutdown":
                await send({"type": "lifespan.shutdown.complete"})
                return
        return

    if scope["type"] != "http":
        return

    path = scope.get("path", "/")
    method = scope.get("method", "GET")

    if method == "GET":
        try:
            state = _state if _state.get("ready") else {}
            status = state.get("pool").status() if state else []
            await _respond(
                send,
                200,
                {
                    "ok": True,
                    "service": "zaki-telegram-bot",
                    "mode": "vercel",
                    "bot": (state.get("dispatcher") or {}).get("runtime", {}).get("bot_username", ""),
                    "providers": {
                        "total": len(status),
                        "keyless": sum(1 for item in status if item.get("keyless")),
                        "vision": any(item.get("supports_vision") for item in status),
                    },
                },
            )
        except Exception as exc:  # noqa: BLE001
            await _respond(send, 200, {"ok": True, "service": "zaki-telegram-bot", "mode": "vercel", "warm": False, "note": type(exc).__name__})
        return

    if method != "POST":
        await _respond(send, 405, {"ok": False, "error": "method not allowed"})
        return

    body = await _read_body(receive)
    try:
        payload = json.loads(body.decode("utf-8") or "{}")
    except json.JSONDecodeError:
        await _respond(send, 400, {"ok": False, "error": "bad json"})
        return

    state = await _get_runtime()
    config = state["config"]

    if config.webhook_secret:
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        if headers.get("x-telegram-bot-api-secret-token") != config.webhook_secret:
            await _respond(send, 401, {"ok": False, "error": "unauthorized"})
            return

    try:
        update = Update.model_validate(payload, context={"bot": state["bot"]})
        await state["dispatcher"].feed_update(state["bot"], update)
    except Exception as exc:  # noqa: BLE001 - لازم نرد ٢٠٠ عشان تيليجرام ميعيدش
        logger.exception("فشل معالجة تحديث: %s", exc)

    await _respond(send, 200, {"ok": True})
