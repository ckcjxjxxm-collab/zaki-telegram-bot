"""مسارات الويب: الصفحة الرئيسية + الصحة + معاينة الميني أب + API التطبيق المصغّر + API لوحة الأدمن.

الملف ده مش بيستورد aiogram عشان يسهل اختباره بالـ aiohttp مباشرة.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from aiohttp import web

from . import accounts, i18n, prompts, webapp_auth
from .config import Config
from .db import Database
from .quota import cost_for, costs_dict

logger = logging.getLogger(__name__)

PREVIEW_CSP = (
    "sandbox allow-scripts allow-same-origin allow-modals allow-popups; "
    "default-src 'none'; "
    "style-src 'unsafe-inline' https://fonts.googleapis.com; "
    "script-src 'unsafe-inline' https://telegram.org; "
    "img-src data: https:; "
    "font-src data: https://fonts.gstatic.com; "
    "connect-src 'none'; "
    "base-uri 'none'; "
    "form-action 'none'"
)

OWN_PAGES_CSP = (
    "default-src 'self'; "
    "script-src 'self' https://telegram.org; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com data:; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "base-uri 'none'; "
    "form-action 'self'; "
    "frame-ancestors 'self' https://web.telegram.org https://telegram.org https://*.telegram.org"
)

_PAGE_HEADERS = {
    "Content-Security-Policy": OWN_PAGES_CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-cache",
}


# ────────────────────────── helpers ──────────────────────────

def _json_error(status: int, message: str) -> web.Response:
    return web.json_response({"error": message}, status=status)


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False)


async def _read_json(request: web.Request) -> tuple[dict | None, web.Response | None]:
    try:
        data = await request.json()
    except Exception:
        return None, _json_error(400, "JSON غير صالح.")
    if not isinstance(data, dict):
        return None, _json_error(400, "المطلوب object JSON.")
    return data, None


def _to_int(value) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().lstrip("-").isdigit():
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


def _invite_urls(user_id: int, config: Config, runtime: dict) -> tuple[str, str]:
    username = runtime.get("bot_username") or config.bot_username
    link = accounts.referral_link(username, user_id) or config.public_url
    share = accounts.share_url(link, accounts.referral_share_text(config.referral_credits))
    return link, share


def _mini_user(request: web.Request) -> dict | None:
    config: Config = request.app["config"]
    init_data = request.headers.get("X-Telegram-Init-Data", "")
    validated = webapp_auth.validate_init_data(init_data, config.bot_token)
    if not validated:
        return None
    user = validated.get("user") or {}
    user_id = user.get("id")
    if not isinstance(user_id, int) or isinstance(user_id, bool) or user_id <= 0:
        return None
    return {
        "id": user_id,
        "first_name": str(user.get("first_name") or ""),
        "username": str(user.get("username") or ""),
    }


def _is_admin_request(request: web.Request) -> bool:
    config: Config = request.app["config"]
    init_data = request.headers.get("X-Telegram-Init-Data", "")
    if init_data:
        return (
            webapp_auth.admin_from_init_data(init_data, config.bot_token, config.admin_ids)
            is not None
        )
    token = request.headers.get("X-Admin-Token", "")
    auth = request.headers.get("Authorization", "")
    if not token and auth.lower().startswith("bearer "):
        token = auth[7:]
    return webapp_auth.admin_from_token(token, config.admin_panel_token)


async def _channel_ok(bot, channel: str, user_id: int) -> bool:
    if not channel:
        return True
    try:
        member = await bot.get_chat_member(channel, user_id)
    except Exception as exc:
        logger.warning("فشل التحقق من القناة %s: %s", channel, exc)
        return False
    return accounts.channel_member_ok(getattr(member, "status", None))


def _page_response(path: Path, missing: str) -> web.Response:
    if not path.is_file():
        return web.Response(
            status=503,
            text=missing,
            content_type="text/plain",
            charset="utf-8",
        )
    return web.Response(
        body=path.read_bytes(),
        content_type="text/html",
        charset="utf-8",
        headers=_PAGE_HEADERS,
    )


# ────────────────────────── صفحات عامة ──────────────────────────

async def _index(request: web.Request) -> web.Response:
    return web.json_response({"ok": True, "service": "tg-ai-bot", "version": "2.0"})


async def _i18n_js(request: web.Request) -> web.Response:
    """قاموس الترجمة المشترك بين التطبيق المصغّر ولوحة الأدمن."""
    path = Path(__file__).resolve().parent.parent / "web" / "i18n.js"
    if not path.exists():
        raise web.HTTPNotFound()
    return web.FileResponse(
        path,
        headers={"Content-Type": "application/javascript; charset=utf-8", "Cache-Control": "no-cache"},
    )

async def _healthz(request: web.Request) -> web.Response:
    """فحص صحة الخدمة: المزوّدين المتاحين وآخر تحديث وصل للبوت."""
    ai = request.app["ai"]
    runtime: dict = request.app["runtime"]
    db: Database = request.app["db"]
    try:
        users = await db.stats()
        users_count = users.get("users", 0)
        messages = users.get("messages", 0)
    except Exception:  # noqa: BLE001 - الفحص ميفشلش بسبب قاعدة البيانات
        users_count = messages = None
    status = ai.status()
    return web.json_response(
        {
            "ok": True,
            "service": "tg-ai-bot",
            "version": "2.1",
            "bot": runtime.get("bot_username") or "",
            "providers": {
                "total": len(status),
                "ready": sum(1 for item in status if item.get("state") == "ready"),
                "keyless": sum(1 for item in status if item.get("keyless")),
                "vision": any(item.get("supports_vision") for item in status),
            },
            "updates": {
                "count": runtime.get("update_count", 0),
                "last_at": runtime.get("last_update_at", ""),
                "last_reply_ok": runtime.get("last_reply_ok", None),
            },
            "db": getattr(db, "backend", "sqlite"),
            "users": users_count,
            "messages": messages,
        }
    )


def _sign_init_data(user: dict, bot_token: str) -> str:
    """يبني initData موقّع (نفس خوارزمية تيليجرام) — للمعاينة الإدارية بس."""
    import hashlib
    import hmac
    import json as _json
    import time as _time
    from urllib.parse import urlencode

    fields = {
        "auth_date": str(int(_time.time())),
        "query_id": "AAF_preview",
        "user": _json.dumps(user, separators=(",", ":"), ensure_ascii=False),
    }
    check = "\n".join(f"{k}={fields[k]}" for k in sorted(fields))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


async def _mini_preview(request: web.Request) -> web.Response:
    """معاينة التطبيق المصغّر للمطوّر (محتاجة PREVIEW_TOKEN + بتشتغل بحساب الأدمن)."""
    config: Config = request.app["config"]
    expected = os.getenv("PREVIEW_TOKEN", "").strip()
    if not expected or request.query.get("t", "") != expected or not config.admin_ids:
        raise web.HTTPNotFound()
    admin_id = int(config.admin_ids[0])
    user = {"id": admin_id, "first_name": "معاينة", "username": "preview", "language_code": "ar"}
    init_data = _sign_init_data(user, config.bot_token)
    page = (config.mini_dir / "index.html").read_text(encoding="utf-8")
    # لازم الحقن يحصل بعد تحميل telegram-web-app.js، لأن الـ SDK بيعمل override
    # لـ window.Telegram.WebApp ويصفّر initData بره تيليجرام.
    stub = (
        "<script>(function(){var w=window.Telegram&&window.Telegram.WebApp;"
        "if(!w){window.Telegram={WebApp:{}};w=window.Telegram.WebApp;}"
        "w.initData=%s;w.initDataUnsafe={user:%s};w.colorScheme='dark';"
        "w.themeParams=w.themeParams||{};w.platform='web';w.version='7.10';"
        "['ready','expand','close','onEvent','offEvent','setHeaderColor',"
        "'setBackgroundColor','enableClosingConfirmation','disableVerticalSwipes'"
        "].forEach(function(k){if(typeof w[k]!=='function'){w[k]=function(){};}});"
        "w.HapticFeedback=w.HapticFeedback||{impactOccurred:function(){},"
        "notificationOccurred:function(){},selectionChanged:function(){}};"
        "w.MainButton=w.MainButton||{setParams:function(){},show:function(){},"
        "hide:function(){},onClick:function(){}};})();</script>"
    ) % (json.dumps(init_data), json.dumps(user, ensure_ascii=False))
    # آخر الـ body: بيتنفّذ بعد SDK (اللي بيعمل override) وقبل app.js المؤجّل.
    # بنستبدل window.Telegram بالكامل لأن SDK بيعرّف WebApp بـ getter فالكتابة عليه بتضيع.
    stub = (
        "<script>(function(){var w={initData:%s,initDataUnsafe:{user:%s},"
        "colorScheme:'dark',themeParams:{},platform:'web',version:'7.10',"
        "isExpanded:true,viewportHeight:800,viewportStableHeight:800};"
        "['ready','expand','close','onEvent','offEvent','setHeaderColor',"
        "'setBackgroundColor','enableClosingConfirmation','disableVerticalSwipes',"
        "'disableVerticalSwipes','showPopup','hidePopup','requestWriteAccess',"
        "'openTelegramLink','openLink','switchInlineQuery','showAlert','showConfirm'"
        "].forEach(function(k){w[k]=function(){};});"
        "w.HapticFeedback={impactOccurred:function(){},notificationOccurred:function(){},"
        "selectionChanged:function(){}};"
        "w.MainButton={setParams:function(){return w.MainButton;},show:function(){},"
        "hide:function(){},onClick:function(){},offClick:function(){},setText:function(){}};"
        "w.BackButton={show:function(){},hide:function(){},onClick:function(){}};"
        "w.initDataUnsafe.start_param='';"
        "var obj={WebApp:w,Utils:{urlSafeDecode:function(v){return v;}}};"
        "try{Object.defineProperty(window,'Telegram',{value:obj,configurable:true,"
        "writable:true,enumerable:true});}catch(e){window.Telegram=obj;}})();</script>"
    ) % (json.dumps(init_data), json.dumps(user, ensure_ascii=False))
    if "</body>" in page:
        page = page.replace("</body>", stub + "</body>", 1)
    else:
        page = page + stub
    return web.Response(text=page, content_type="text/html", charset="utf-8")


async def _preview(request: web.Request) -> web.Response:
    """يعرض index.html لمشروع ميني أب حسب التوكن، جوه sandbox بـ CSP صارم."""
    token = request.match_info.get("token", "")
    db: Database = request.app["db"]
    config: Config = request.app["config"]

    project = await db.project_by_token(token)
    if not project or project["kind"] != "app":
        raise web.HTTPNotFound(text="المعاينة مش موجودة")

    workspace = config.workspace_dir.resolve()
    file_path = (workspace / project["rel_path"]).resolve()
    try:
        file_path.relative_to(workspace)
    except ValueError:
        raise web.HTTPNotFound(text="المعاينة مش موجودة")
    if not file_path.is_file():
        raise web.HTTPNotFound(text="الملف مش موجود")

    headers = {
        "Content-Security-Policy": PREVIEW_CSP,
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-store",
    }
    return web.Response(
        body=file_path.read_bytes(),
        content_type="text/html",
        charset="utf-8",
        headers=headers,
    )


async def _mini_index(request: web.Request) -> web.Response:
    config: Config = request.app["config"]
    return _page_response(config.mini_dir / "index.html", "ملف التطبيق المصغّر مش موجود.")


async def _admin_index(request: web.Request) -> web.Response:
    config: Config = request.app["config"]
    return _page_response(config.admin_dir / "index.html", "ملف لوحة الأدمن مش موجود.")


# ────────────────────────── API التطبيق المصغّر ──────────────────────────

async def api_me(request: web.Request) -> web.Response:
    auth = _mini_user(request)
    if auth is None:
        return _json_error(401, "افتح التطبيق من جوه تيليجرام.")
    config: Config = request.app["config"]
    db: Database = request.app["db"]
    bot = request.app["bot"]
    runtime: dict = request.app["runtime"]

    user, _ = await db.ensure_user(
        auth["id"], auth["username"], auth["first_name"], config.welcome_credits
    )
    if user["banned"]:
        return _json_error(403, "حسابك موقوف.")
    profile = await db.user_profile(auth["id"])
    link, share = _invite_urls(auth["id"], config, runtime)

    channel_ok = True
    if config.required_channel and auth["id"] not in config.admin_ids:
        channel_ok = await _channel_ok(bot, config.required_channel, auth["id"])

    return web.json_response(
        {
            "user": {
                "id": auth["id"],
                "first_name": auth["first_name"],
                "username": auth["username"],
            },
            "credits": user["credits"],
            "referral_count": user["referral_count"],
            "invited_count": profile.get("invited_count", 0),
            "used_total": user["used_total"],
            "facts_count": profile.get("facts_count", 0),
            "projects_count": profile.get("projects_count", 0),
            "invite_link": link,
            "share_url": share,
            "welcome_credits": config.welcome_credits,
            "referral_credits": config.referral_credits,
            "costs": costs_dict(config.costs),
            "action_names": accounts.ACTION_NAMES,
            "is_admin": auth["id"] in config.admin_ids,
            "channel": {
                "required": bool(config.required_channel),
                "ok": channel_ok,
                "url": config.required_channel_url
                or accounts.channel_url(config.required_channel),
            },
            "bot_username": runtime.get("bot_username") or config.bot_username,
            "mode": await db.get_pref(auth["id"], "mode") or prompts.DEFAULT_MODE,
            "modes": [
                {"key": key, "label": info["label"], "emoji": info["emoji"], "hint": info["hint"]}
                for key, info in prompts.MODES.items()
            ],
            "prompts": prompts.PROMPT_LIBRARY,
        },
        dumps=_dumps,
    )


async def api_mode(request: web.Request) -> web.Response:
    """تغيير وضع الرد من التطبيق المصغّر."""
    auth = _mini_user(request)
    if auth is None:
        return _json_error(401, "افتح التطبيق من جوه تيليجرام.")
    db: Database = request.app["db"]
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        return _json_error(400, "طلب غير صالح.")
    mode = str((body or {}).get("mode", "")).strip()
    if mode not in prompts.MODES:
        return _json_error(400, "الوضع ده مش موجود.")
    await db.set_pref(auth["id"], "mode", mode)
    info = prompts.mode_info(mode)
    return web.json_response({"mode": mode, "label": info["label"], "emoji": info["emoji"]})


async def api_ask(request: web.Request) -> web.Response:
    """سؤال من التطبيق المصغّر نفسه — نفس مسار الشات في البوت بنفس التكلفة."""
    auth = _mini_user(request)
    if auth is None:
        return _json_error(401, "افتح التطبيق من جوه تيليجرام.")
    config: Config = request.app["config"]
    db: Database = request.app["db"]
    ai = request.app["ai"]
    bot = request.app["bot"]

    try:
        body = await request.json()
    except Exception:  # noqa: BLE001 - جسم مش JSON
        return _json_error(400, "طلب غير صالح.")
    text = str((body or {}).get("text", "")).strip()[:4000]
    if not text:
        return _json_error(400, "اكتب سؤالك الأول.")

    user, _ = await db.ensure_user(
        auth["id"], auth["username"], auth["first_name"], config.welcome_credits
    )
    if user["banned"]:
        return _json_error(403, "حسابك موقوف.")

    is_admin = auth["id"] in config.admin_ids
    if config.required_channel and not is_admin:
        if not await _channel_ok(bot, config.required_channel, auth["id"]):
            return _json_error(403, "لازم تكون مشترك في قناة البوت الأول.")

    cost = 0 if is_admin else cost_for(config.costs, "chat")
    if cost > 0:
        if user["credits"] < cost or not await db.try_spend(auth["id"], cost):
            return _json_error(402, "رصيدك خلص. ادعي صحابك من تاب «الدعوات» وترجعلك رسايل.")

    mode = await db.get_pref(auth["id"], "mode") or prompts.DEFAULT_MODE
    facts = await db.relevant_facts(auth["id"], text)
    history = await db.history(auth["id"], config.max_history, 0)
    messages = [
        {"role": "system", "content": prompts.build_chat_system(facts, mode)},
        *history,
        {"role": "user", "content": text},
    ]
    try:
        answer = await ai.chat(
            messages, prefer=await db.get_pref(auth["id"], "provider"), budget=70
        )
    except Exception as exc:  # noqa: BLE001 - فشل كل المزوّدين
        if cost > 0:
            await db.add_credits(auth["id"], cost)
        logger.warning("ask من التطبيق فشل: %s", exc)
        return _json_error(502, "المزوّدين مش متاحين دلوقتي. جرّب تاني بعد شوية.")

    await db.add_message(auth["id"], "user", text, 0)
    await db.add_message(auth["id"], "assistant", answer, 0)
    await db.add_feedback(auth["id"], text, answer)
    if cost > 0:
        await db.record_usage(auth["id"], "chat", cost)
    profile = await db.user_profile(auth["id"])
    return web.json_response(
        {
            "answer": answer,
            "credits": profile.get("credits", 0),
            "mode": mode,
            "cost": cost,
        }
    )


async def api_me_projects(request: web.Request) -> web.Response:
    auth = _mini_user(request)
    if auth is None:
        return _json_error(401, "غير مصرح.")
    config: Config = request.app["config"]
    db: Database = request.app["db"]
    projects = await db.user_projects(auth["id"], limit=20)
    items = []
    for project in projects:
        url = ""
        if project["kind"] == "app":
            url = f"{config.public_url}/preview/{project['token']}/"
        items.append(
            {
                "id": project["id"],
                "kind": project["kind"],
                "title": project["title"],
                "filename": str(project["rel_path"]).rsplit("/", 1)[-1],
                "created_at": project["created_at"],
                "url": url,
            }
        )
    return web.json_response({"projects": items}, dumps=_dumps)


async def api_me_facts_get(request: web.Request) -> web.Response:
    auth = _mini_user(request)
    if auth is None:
        return _json_error(401, "غير مصرح.")
    facts = await request.app["db"].facts_with_ids(auth["id"], limit=100)
    return web.json_response({"facts": facts}, dumps=_dumps)


async def api_me_facts_add(request: web.Request) -> web.Response:
    auth = _mini_user(request)
    if auth is None:
        return _json_error(401, "غير مصرح.")
    db: Database = request.app["db"]
    user = await db.get_user(auth["id"])
    if user is None or user["banned"]:
        return _json_error(403, "حسابك موقوف.")
    data, error = await _read_json(request)
    if error:
        return error
    fact = str(data.get("fact") or "").strip()
    if not fact:
        return _json_error(400, "اكتب الحاجة اللي تحب أفتكرها.")
    if len(fact) > 500:
        return _json_error(400, "الحقيقة أطول من 500 حرف.")
    existing = await db.facts_with_ids(auth["id"], limit=101)
    if len(existing) >= 100:
        return _json_error(400, "وصلت للحد الأقصى (100 حقيقة). امسح حقيقة الأول.")
    fact_id = await db.add_fact(auth["id"], fact)
    return web.json_response({"ok": True, "id": fact_id}, dumps=_dumps)


async def api_me_facts_delete(request: web.Request) -> web.Response:
    auth = _mini_user(request)
    if auth is None:
        return _json_error(401, "غير مصرح.")
    fact_id = _to_int(request.match_info.get("fact_id", ""))
    if fact_id is None:
        return _json_error(400, "رقم غير صالح.")
    db: Database = request.app["db"]
    user = await db.get_user(auth["id"])
    if user is None or user["banned"]:
        return _json_error(403, "حسابك موقوف.")
    if not await db.delete_fact(auth["id"], fact_id):
        return _json_error(404, "الحقيقة مش موجودة.")
    return web.json_response({"ok": True})


# ── لغة المستخدم (مشتركة بين البوت والتطبيق) ──

async def api_lang_get(request: web.Request) -> web.Response:
    auth = _mini_user(request)
    if auth is None:
        return _json_error(401, "افتح التطبيق من جوه تيليجرام.")
    lang = await i18n.lang_for(request.app["db"], auth["id"])
    return web.json_response({"lang": lang, "langs": list(i18n.LANGS)}, dumps=_dumps)


async def api_lang_set(request: web.Request) -> web.Response:
    auth = _mini_user(request)
    if auth is None:
        return _json_error(401, "افتح التطبيق من جوه تيليجرام.")
    data, error = await _read_json(request)
    if error:
        return error
    value = str(data.get("lang") or "").strip().lower()
    if value not in i18n.LANGS:
        return _json_error(400, "لغة غير مدعومة.")
    lang = await i18n.set_user_lang(request.app["db"], auth["id"], value)
    return web.json_response({"ok": True, "lang": lang}, dumps=_dumps)

# ── تذكيرات التطبيق المصغّر ──

async def api_me_reminders_get(request: web.Request) -> web.Response:
    auth = _mini_user(request)
    if auth is None:
        return _json_error(401, "افتح التطبيق من جوه تيليجرام.")
    rows = await request.app["db"].user_reminders(auth["id"], limit=50)
    return web.json_response({"reminders": rows}, dumps=_dumps)


async def api_me_reminders_add(request: web.Request) -> web.Response:
    auth = _mini_user(request)
    if auth is None:
        return _json_error(401, "افتح التطبيق من جوه تيليجرام.")
    db: Database = request.app["db"]
    user = await db.get_user(auth["id"])
    if user is None or user["banned"]:
        return _json_error(403, "حسابك موقوف.")
    data, error = await _read_json(request)
    if error:
        return error
    text = str(data.get("text") or "").strip()
    if not text:
        return _json_error(400, "اكتب التذكير الأول.")
    if len(text) > 400:
        return _json_error(400, "التذكير أطول من 400 حرف.")
    raw_due = str(data.get("due_at") or "").strip()
    try:
        due = datetime.fromisoformat(raw_due.replace("Z", "+00:00"))
    except ValueError:
        return _json_error(400, "الميعاد مش صالح.")
    if due.tzinfo is None:
        due = due.replace(tzinfo=timezone.utc)
    due = due.astimezone(timezone.utc)
    now = datetime.now(timezone.utc)
    if due <= now:
        return _json_error(400, "الميعاد لازم يكون في المستقبل.")
    if due - now > timedelta(days=30):
        return _json_error(400, "أقصى مدة للتذكير 30 يوم.")
    reminder_id = await db.add_reminder(auth["id"], text, due.isoformat(timespec="seconds"))
    return web.json_response(
        {
            "ok": True,
            "id": reminder_id,
            "reminder": {
                "id": reminder_id,
                "text": text,
                "due_at": due.isoformat(timespec="seconds"),
            },
        },
        dumps=_dumps,
    )


async def api_me_reminders_delete(request: web.Request) -> web.Response:
    auth = _mini_user(request)
    if auth is None:
        return _json_error(401, "افتح التطبيق من جوه تيليجرام.")
    reminder_id = _to_int(request.match_info.get("reminder_id", ""))
    if reminder_id is None:
        return _json_error(400, "رقم غير صالح.")
    db: Database = request.app["db"]
    user = await db.get_user(auth["id"])
    if user is None or user["banned"]:
        return _json_error(403, "حسابك موقوف.")
    if not await db.delete_reminder(auth["id"], reminder_id):
        return _json_error(404, "التذكير مش موجود.")
    return web.json_response({"ok": True})



# ────────────────────────── API لوحة الأدمن ──────────────────────────

def _admin_guard(request: web.Request):
    if not _is_admin_request(request):
        return _json_error(401, "غير مصرح — سجّل دخولك كأدمن.")
    return None


async def admin_overview(request: web.Request) -> web.Response:
    denied = _admin_guard(request)
    if denied:
        return denied
    config: Config = request.app["config"]
    db: Database = request.app["db"]
    ai = request.app["ai"]
    runtime: dict = request.app["runtime"]

    stats = await db.stats()
    recent = await db.list_users(limit=6)
    payload = {
        **stats,
        "providers": ai.status(),
        "provider_count": ai.provider_count,
        "has_vision": ai.has_vision(),
        "costs": costs_dict(config.costs),
        "action_names": accounts.ACTION_NAMES,
        "welcome_credits": config.welcome_credits,
        "referral_credits": config.referral_credits,
        "required_channel": config.required_channel,
        "bot_username": runtime.get("bot_username") or config.bot_username,
        "recent_users": recent["users"],
    }
    return web.json_response(payload, dumps=_dumps)


async def admin_users(request: web.Request) -> web.Response:
    denied = _admin_guard(request)
    if denied:
        return denied
    query = request.query.get("q", "")
    limit = _to_int(request.query.get("limit", "50")) or 50
    offset = _to_int(request.query.get("offset", "0")) or 0
    result = await request.app["db"].list_users(query, limit=limit, offset=offset)
    return web.json_response(result, dumps=_dumps)


async def admin_user_credits(request: web.Request) -> web.Response:
    denied = _admin_guard(request)
    if denied:
        return denied
    user_id = _to_int(request.match_info.get("user_id", ""))
    if user_id is None:
        return _json_error(400, "رقم مستخدم غير صالح.")
    data, error = await _read_json(request)
    if error:
        return error
    db: Database = request.app["db"]
    target = await db.get_user(user_id)
    if target is None:
        return _json_error(404, "المستخدم مش موجود.")

    if "set" in data:
        value = _to_int(data["set"])
        if value is None or value < 0 or value > 10_000_000:
            return _json_error(400, "قيمة الرصيد لازم تكون رقم من 0 لـ 10 مليون.")
        new_balance = await db.set_credits(user_id, value)
    elif "delta" in data:
        delta = _to_int(data["delta"])
        if delta is None or abs(delta) > 1_000_000:
            return _json_error(400, "التغيير لازم يكون رقم معقول.")
        new_balance = await db.add_credits(user_id, delta)
    else:
        return _json_error(400, "ابعت delta أو set.")
    return web.json_response(
        {"ok": True, "user_id": user_id, "credits": new_balance}, dumps=_dumps
    )


async def admin_user_ban(request: web.Request) -> web.Response:
    denied = _admin_guard(request)
    if denied:
        return denied
    config: Config = request.app["config"]
    user_id = _to_int(request.match_info.get("user_id", ""))
    if user_id is None:
        return _json_error(400, "رقم مستخدم غير صالح.")
    data, error = await _read_json(request)
    if error:
        return error
    if not isinstance(data.get("banned"), bool):
        return _json_error(400, "ابعت banned: true أو false.")
    if user_id in config.admin_ids and data["banned"]:
        return _json_error(400, "مش ممكن توقف حساب أدمن.")
    db: Database = request.app["db"]
    if await db.get_user(user_id) is None:
        return _json_error(404, "المستخدم مش موجود.")
    await db.set_banned(user_id, data["banned"])
    return web.json_response({"ok": True, "user_id": user_id, "banned": data["banned"]})


async def admin_feedback(request: web.Request) -> web.Response:
    denied = _admin_guard(request)
    if denied:
        return denied
    raw_rating = request.query.get("rating", "")
    rating = _to_int(raw_rating) if raw_rating in ("1", "-1") else None
    limit = _to_int(request.query.get("limit", "40")) or 40
    rows = await request.app["db"].recent_feedback(limit=limit, rating=rating)
    return web.json_response({"items": rows}, dumps=_dumps)


async def admin_projects(request: web.Request) -> web.Response:
    denied = _admin_guard(request)
    if denied:
        return denied
    limit = _to_int(request.query.get("limit", "40")) or 40
    rows = await request.app["db"].recent_projects(limit=limit)
    workspace = request.app["config"].workspace_dir
    for row in rows:
        row["size_bytes"] = 0
        try:
            path = (workspace / row["rel_path"]).resolve()
            path.relative_to(workspace.resolve())
            if path.is_file():
                row["size_bytes"] = path.stat().st_size
        except (OSError, ValueError):
            pass
        row.pop("rel_path", None)
    return web.json_response({"items": rows}, dumps=_dumps)


async def admin_providers(request: web.Request) -> web.Response:
    denied = _admin_guard(request)
    if denied:
        return denied
    ai = request.app["ai"]
    return web.json_response(
        {
            "items": ai.status(),
            "provider_count": ai.provider_count,
            "has_vision": ai.has_vision(),
        },
        dumps=_dumps,
    )


async def admin_provider_action(request: web.Request) -> web.Response:
    denied = _admin_guard(request)
    if denied:
        return denied
    name = request.match_info.get("name", "")
    action = request.match_info.get("action", "")
    ai = request.app["ai"]
    if action == "reset":
        ok = ai.reset_provider(name)
    elif action == "fail":
        ok = ai.fail_provider(name)
    else:
        return _json_error(400, "إجراء غير معروف.")
    if not ok:
        return _json_error(404, "المزوّد مش موجود.")
    return web.json_response({"ok": True, "items": ai.status()}, dumps=_dumps)


async def admin_broadcast(request: web.Request) -> web.Response:
    denied = _admin_guard(request)
    if denied:
        return denied
    data, error = await _read_json(request)
    if error:
        return error
    text = str(data.get("text") or "").strip()
    if not text:
        return _json_error(400, "اكتب نص الرسالة.")
    if len(text) > 3500:
        return _json_error(400, "النص أطول من 3500 حرف.")
    db: Database = request.app["db"]
    bot = request.app["bot"]
    user_ids = await db.all_user_ids(limit=5000)
    sent = 0
    failed = 0
    for user_id in user_ids:
        try:
            await bot.send_message(user_id, text, parse_mode=None)
            sent += 1
        except Exception as exc:
            failed += 1
            logger.info("فشل إرسال إذاعة لـ %s: %s", user_id, exc)
        await asyncio.sleep(0.05)
    return web.json_response({"ok": True, "sent": sent, "failed": failed, "total": len(user_ids)})


def dataset_jsonl(rows: list[dict]) -> str:
    """يحوّل صفوف التقييمات الإيجابية لصيغة OpenAI chat JSONL."""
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
    return "\n".join(lines) + ("\n" if lines else "")


async def admin_dataset(request: web.Request) -> web.Response:
    denied = _admin_guard(request)
    if denied:
        return denied
    rows = await request.app["db"].export_feedback(min_rating=1)
    payload = dataset_jsonl(rows)
    return web.Response(
        text=payload,
        content_type="application/x-ndjson",
        charset="utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="finetune_dataset.jsonl"',
            "Cache-Control": "no-store",
        },
    )


# ────────────────────────── تسجيل المسارات ──────────────────────────

def setup_web_routes(
    app: web.Application,
    config: Config,
    db: Database,
    ai,
    bot,
    runtime: dict,
) -> None:
    app["config"] = config
    app["db"] = db
    app["ai"] = ai
    app["bot"] = bot
    app["runtime"] = runtime

    config.mini_dir.mkdir(parents=True, exist_ok=True)
    config.admin_dir.mkdir(parents=True, exist_ok=True)

    router = app.router
    router.add_get("/", _index)
    router.add_get("/healthz", _healthz)
    router.add_get("/preview/{token}/", _preview)
    router.add_get("/preview/{token}", _preview)

    router.add_get("/app/preview", _mini_preview)
    router.add_get("/app", _mini_index)
    router.add_get("/app/", _mini_index)
    router.add_get("/admin", _admin_index)
    router.add_get("/admin/", _admin_index)

    # API التطبيق المصغّر (مصادقة Telegram WebApp initData)
    router.add_get("/api/me", api_me)
    router.add_post("/api/ask", api_ask)
    router.add_post("/api/mode", api_mode)
    router.add_get("/api/me/projects", api_me_projects)
    router.add_get("/api/me/facts", api_me_facts_get)
    router.add_post("/api/me/facts", api_me_facts_add)
    router.add_delete("/api/me/facts/{fact_id}", api_me_facts_delete)
    router.add_get("/api/lang", api_lang_get)
    router.add_post("/api/lang", api_lang_set)
    router.add_get("/api/me/reminders", api_me_reminders_get)
    router.add_post("/api/me/reminders", api_me_reminders_add)
    router.add_delete("/api/me/reminders/{reminder_id}", api_me_reminders_delete)

    # API لوحة الأدمن (initData أدمن أو ADMIN_PANEL_TOKEN)
    router.add_get("/admin/api/overview", admin_overview)
    router.add_get("/admin/api/users", admin_users)
    router.add_post("/admin/api/users/{user_id}/credits", admin_user_credits)
    router.add_post("/admin/api/users/{user_id}/ban", admin_user_ban)
    router.add_get("/admin/api/feedback", admin_feedback)
    router.add_get("/admin/api/projects", admin_projects)
    router.add_get("/admin/api/providers", admin_providers)
    router.add_post("/admin/api/providers/{name}/{action}", admin_provider_action)
    router.add_post("/admin/api/broadcast", admin_broadcast)
    router.add_get("/admin/api/dataset.jsonl", admin_dataset)

    router.add_get("/i18n.js", _i18n_js)
    router.add_static("/app/static", config.mini_dir, name="mini-static")
    router.add_static("/admin/static", config.admin_dir, name="admin-static")
