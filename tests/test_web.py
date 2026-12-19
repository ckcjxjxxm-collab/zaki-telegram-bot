"""اختبار تكامل حقيقي لمسارات الويب + قاعدة البيانات + التطبيق المصغّر + لوحة الأدمن.

    python3 -m tests.test_web

بيشتغل من غير aiogram (بيستخدم aiohttp + aiosqlite + dotenv بس) عن طريق تركيب
مسارات web_routes على سيرفر aiohttp محلي مع bot و AI وهميين.
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from aiohttp import ClientSession, web  # noqa: E402

from bot import prompts, web_routes  # noqa: E402
from bot.config import Config  # noqa: E402
from bot.db import Database  # noqa: E402
from bot.quota import Costs  # noqa: E402
from tests.test_core import sign_init_data  # noqa: E402

TOKEN = "123456:TEST-TOKEN"
ADMIN_TOKEN = "panel-secret"
NAME_A = {"id": 42, "first_name": "أحمد", "username": "ahmed"}
NAME_B = {"id": 43, "first_name": "منة", "username": "menna"}
NAME_ADMIN = {"id": 777, "first_name": "الأدمن", "username": "boss"}
NAME_C = {"id": 44, "first_name": "سارة", "username": "sara"}


def ok(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(f"فشل: {label}")
    print(f"  ✅ {label}")


class FakeBot:
    def __init__(self) -> None:
        self.not_member: set[int] = set()
        self.member_calls: list[tuple[str, int]] = []
        self.messages: list[tuple[int, str]] = []
        self.blocked: set[int] = set()
        self.fail_member = False

    async def get_chat_member(self, chat_id: str, user_id: int):
        self.member_calls.append((str(chat_id), int(user_id)))
        if self.fail_member:
            raise RuntimeError("telegram is down")
        status = "left" if int(user_id) in self.not_member else "member"
        return SimpleNamespace(status=SimpleNamespace(value=status))

    async def send_message(self, chat_id: int, text: str, **kwargs):
        if int(chat_id) in self.blocked:
            raise RuntimeError("Forbidden: bot was blocked by the user")
        self.messages.append((int(chat_id), text))
        return True


class FakeAI:
    def __init__(self, providers: list[dict]) -> None:
        self._providers = providers
        self.reset_calls: list[str] = []
        self.fail_calls: list[str] = []
        self.closed = False

    @property
    def provider_count(self) -> int:
        return len(self._providers)

    def has_vision(self) -> bool:
        return any(p["supports_vision"] for p in self._providers)

    def status(self) -> list[dict]:
        return [dict(p) for p in self._providers]

    def reset_provider(self, name: str) -> bool:
        self.reset_calls.append(name)
        for item in self._providers:
            if item["name"] == name:
                item["state"] = "ready"
                item["cooldown_seconds"] = 0
                return True
        return False

    def fail_provider(self, name: str) -> bool:
        self.fail_calls.append(name)
        for item in self._providers:
            if item["name"] == name:
                item["state"] = "cooldown"
                item["cooldown_seconds"] = 900
                item["last_error"] = "disabled by admin"
                return True
        return False

    async def close(self) -> None:
        self.closed = True


def provider(name: str, state: str = "ready", vision: bool = False) -> dict:
    return {
        "name": name,
        "model": "model-" + name,
        "base_url": "https://" + name + ".test/v1",
        "supports_vision": vision,
        "state": state,
        "cooldown_seconds": 0,
        "failures": 0,
        "successes": 3,
        "last_error": "",
        "last_latency_ms": 120,
    }


async def main() -> None:
    with tempfile.TemporaryDirectory(prefix=".test-web-", dir=ROOT) as tmp:
        tmp_path = Path(tmp)
        config = Config(
            bot_token=TOKEN,
            bot_username="zaki_test_bot",
            ai_api_key="",
            ai_base_url="https://api.openai.com/v1",
            ai_model="gpt-4o-mini",
            ai_max_tokens=1024,
            ai_supports_vision=False,
            providers_file=tmp_path / "providers.json",
            public_url="https://example.test",
            mode="webhook",
            host="127.0.0.1",
            port=0,
            webhook_path="/tg/webhook",
            webhook_secret="test-secret",
            admin_ids=(777,),
            admin_panel_token=ADMIN_TOKEN,
            db_path=tmp_path / "app.db",
            workspace_dir=tmp_path / "workspace",
            rate_per_min=8,
            rate_per_day=150,
            max_history=12,
            welcome_credits=10,
            referral_credits=20,
            costs=Costs(chat=1, vision=2, file=2, app=4, bot=4),
            required_channel="@zakichan",
            required_channel_url="https://t.me/zakichan",
            max_file_mb=15,
            keepalive_minutes=0,
        )
        db = Database(config.db_path)
        await db.connect()
        bot = FakeBot()
        ai = FakeAI([provider("alpha", vision=True), provider("beta", state="cooldown")])
        runtime: dict = {"bot_username": "zaki_test_bot"}
        app = web.Application()
        web_routes.setup_web_routes(app, config, db, ai, bot, runtime)

        # مستخدمين أساسيين
        await db.ensure_user(42, "ahmed", "أحمد", 10)
        await db.ensure_user(43, "menna", "منة", 10)
        await db.ensure_user(44, "sara", "سارة", 10)
        await db.ensure_user(777, "boss", "الأدمن", 10)

        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        base = f"http://127.0.0.1:{port}"

        init_a = sign_init_data(NAME_A, TOKEN)
        init_b = sign_init_data(NAME_B, TOKEN)
        init_admin = sign_init_data(NAME_ADMIN, TOKEN)
        admin_token_h = {"X-Admin-Token": ADMIN_TOKEN}

        async with ClientSession() as session:
            async def get(path: str, headers: dict | None = None):
                async with session.get(base + path, headers=headers or {}) as resp:
                    body = await resp.read()
                    return resp, body

            async def get_json(path: str, headers: dict | None = None):
                resp, body = await get(path, headers)
                return resp, json.loads(body.decode("utf-8"))

            async def send_json(method: str, path: str, payload, headers: dict | None = None):
                h = {"Content-Type": "application/json", **(headers or {})}
                async with session.request(method, base + path, data=json.dumps(payload), headers=h) as resp:
                    body = await resp.read()
                    return resp, json.loads(body.decode("utf-8"))

            # ── الصفحات العامة ──
            print("▶ الصفحات والملفات الثابتة")
            resp, data = await get_json("/")
            ok(resp.status == 200 and data["ok"] and data["version"] == "2.0", "الصفحة الرئيسية")
            resp, data = await get_json("/healthz")
            ok(data.get("providers", {}).get("total") is not None, "/healthz فيه حالة المزوّدين")
            ok(resp.status == 200 and data["ok"], "/healthz")

            resp, body = await get("/app/")
            html_app = body.decode("utf-8")
            ok(resp.status == 200 and "ذكي — مركز التحكم" in html_app, "واجهة التطبيق المصغّر")
            csp = resp.headers.get("Content-Security-Policy", "")
            ok("default-src 'self'" in csp and "frame-ancestors" in csp, "CSP صارم لصفحة التطبيق")
            ok("unsafe-eval" not in csp, "مفيش unsafe-eval")
            resp, body = await get("/app")
            ok(resp.status == 200, "/app بدون سلاش")

            resp, body = await get("/app/static/app.js")
            js = body.decode("utf-8")
            ok(resp.status == 200 and "X-Telegram-Init-Data" in js and "sendData" in js, "جافاسكربت التطبيق")
            resp, body = await get("/app/static/style.css")
            ok(resp.status == 200 and "--violet" in body.decode("utf-8"), "ستايل التطبيق")
            resp, body = await get("/app/static/logo.svg")
            ok(resp.status == 200 and b"<svg" in body, "لوجو SVG")
            resp, body = await get("/app/static/logo.png")
            ok(resp.status == 200 and body.startswith(b"\x89PNG\r\n\x1a\n") and len(body) > 10000, "لوجو PNG")

            resp, body = await get("/admin/")
            html_admin = body.decode("utf-8")
            ok(resp.status == 200 and "لوحة تحكم ذكي" in html_admin, "واجهة لوحة الأدمن")
            resp, body = await get("/admin/static/app.js")
            ok(resp.status == 200 and b"X-Admin-Token" in body, "جافاسكربت اللوحة")
            resp, body = await get("/admin/static/style.css")
            ok(resp.status == 200 and b".stat-card" in body, "ستايل اللوحة")

            # ── API التطبيق المصغّر ──
            print("▶ مصادقة API التطبيق")
            resp, data = await get_json("/api/me")
            ok(resp.status == 401 and "error" in data, "/api/me بدون مصادقة → 401")
            resp, data = await get_json("/api/me", {"X-Telegram-Init-Data": "user=%7B%7D&hash=dead"})
            ok(resp.status == 401, "initData مزيّف → 401")
            resp, data = await get_json("/api/me", {"X-Telegram-Init-Data": sign_init_data(NAME_A, "other:token")})
            ok(resp.status == 401, "initData بتوكن بوت غلط → 401")

            resp, me = await get_json("/api/me", {"X-Telegram-Init-Data": init_a})
            ok(resp.status == 200 and me["user"]["id"] == 42 and me["credits"] == 10, "بيانات المستخدم ورصيده")
            ok(me["invite_link"] == "https://t.me/zaki_test_bot?start=ref_42", "لينك الدعوة")
            ok(me["share_url"].startswith("https://t.me/share/url?url="), "لينك المشاركة")
            ok(me["referral_credits"] == 20 and me["welcome_credits"] == 10, "قيم الترحيب والدعوة")
            ok(
                me["costs"] == {"chat": 1, "vision": 2, "file": 2, "app": 4, "bot": 4, "image": 2},
                "التكاليف",
            )
            ok(me["action_names"]["app"].startswith("📱"), "أسماء العمليات")
            ok(me["channel"]["required"] and me["channel"]["ok"], "القناة مطلوبة والمستخدم مشترك")
            ok(me["is_admin"] is False and me["bot_username"] == "zaki_test_bot", "بيانات إضافية")
            ok(any(call == ("@zakichan", 42) for call in bot.member_calls), "التحقق من الاشتراك اتنفذ")

            # عضو مش مشترك
            bot.not_member.add(43)
            resp, me_b = await get_json("/api/me", {"X-Telegram-Init-Data": init_b})
            ok(resp.status == 200 and me_b["channel"]["ok"] is False, "غير المشترك channel.ok=False")

            # الأدمن بيتخطى فحص القناة
            bot.not_member.add(777)
            before = len(bot.member_calls)
            resp, me_admin = await get_json("/api/me", {"X-Telegram-Init-Data": init_admin})
            ok(resp.status == 200 and me_admin["is_admin"] is True and me_admin["channel"]["ok"] is True, "الأدمن is_admin")
            ok(len(bot.member_calls) == before, "الأدمن مش بيتحقق من القناة")
            bot.not_member.discard(777)
            bot.not_member.discard(43)

            # فشل التحقق من تيليجرام → مشترك احتياطيًا مش مقبول
            bot.fail_member = True
            resp, me_fail = await get_json("/api/me", {"X-Telegram-Init-Data": init_a})
            ok(resp.status == 200 and me_fail["channel"]["ok"] is False, "فشل التحقق → القناة مش متحققة")
            bot.fail_member = False

            # ── الذاكرة ──
            print("▶ ذاكرة المستخدم (API)")
            resp, data = await get_json("/api/me/facts", {"X-Telegram-Init-Data": init_a})
            ok(resp.status == 200 and data["facts"] == [], "مفيش حقائق في البداية")
            resp, data = await send_json("POST", "/api/me/facts", {"fact": "بحب القهوة السادة"}, {"X-Telegram-Init-Data": init_a})
            ok(resp.status == 200 and isinstance(data.get("id"), int), "إضافة حقيقة")
            fact_id = data["id"]
            resp, data = await send_json("POST", "/api/me/facts", {"fact": "   "}, {"X-Telegram-Init-Data": init_a})
            ok(resp.status == 400, "حقيقة فاضية → 400")
            resp, data = await send_json("POST", "/api/me/facts", {"fact": "x" * 501}, {"X-Telegram-Init-Data": init_a})
            ok(resp.status == 400, "حقيقة أطول من 500 → 400")
            async with session.post(base + "/api/me/facts", data="not json", headers={"X-Telegram-Init-Data": init_a}) as resp:
                ok(resp.status == 400, "JSON غير صالح → 400")
            resp, data = await send_json("POST", "/api/me/facts", {"fact": "أنا من القاهرة"}, {"X-Telegram-Init-Data": init_a})
            fact_id2 = data["id"]
            resp, data = await get_json("/api/me/facts", {"X-Telegram-Init-Data": init_a})
            ok(resp.status == 200 and len(data["facts"]) == 2 and data["facts"][0]["fact"] == "أنا من القاهرة", "الحقائق بترجع بالترتيب")
            resp, data = await get_json("/api/me/facts", {"X-Telegram-Init-Data": init_b})
            ok(resp.status == 200 and data["facts"] == [], "عزل الحقائق بين المستخدمين")
            resp, data = await send_json("DELETE", f"/api/me/facts/{fact_id}", {}, {"X-Telegram-Init-Data": init_b})
            ok(resp.status == 404, "مستخدم تاني مش قادر يمسح حقيقة غيره")
            resp, data = await send_json("DELETE", f"/api/me/facts/{fact_id}", {}, {"X-Telegram-Init-Data": init_a})
            ok(resp.status == 200 and data["ok"], "مسح حقيقة")
            resp, data = await send_json("DELETE", f"/api/me/facts/{fact_id}", {}, {"X-Telegram-Init-Data": init_a})
            ok(resp.status == 404, "مسح حقيقة ممسوحة → 404")
            resp, data = await send_json("DELETE", "/api/me/facts/abc", {}, {"X-Telegram-Init-Data": init_a})
            ok(resp.status == 400, "رقم حقيقة غير صالح → 400")

            # ── التذكيرات ──
            print("▶ تذكيرات التطبيق (API)")
            resp, data = await get_json("/api/me/reminders", {"X-Telegram-Init-Data": init_a})
            ok(resp.status == 200 and data["reminders"] == [], "مفيش تذكيرات في البداية")
            soon = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
            resp, data = await send_json(
                "POST",
                "/api/me/reminders",
                {"text": "اتصل بالدكتور", "due_at": soon},
                {"X-Telegram-Init-Data": init_a},
            )
            ok(
                resp.status == 200
                and isinstance(data.get("id"), int)
                and data["reminder"]["text"] == "اتصل بالدكتور",
                "إضافة تذكير",
            )
            reminder_id = data["id"]
            resp, data = await send_json(
                "POST", "/api/me/reminders", {"text": "  ", "due_at": soon}, {"X-Telegram-Init-Data": init_a}
            )
            ok(resp.status == 400, "تذكير فاضي → 400")
            past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
            resp, data = await send_json(
                "POST", "/api/me/reminders", {"text": "قديم", "due_at": past}, {"X-Telegram-Init-Data": init_a}
            )
            ok(resp.status == 400, "ميعاد في الماضي → 400")
            far = (datetime.now(timezone.utc) + timedelta(days=31)).isoformat()
            resp, data = await send_json(
                "POST", "/api/me/reminders", {"text": "بعيد", "due_at": far}, {"X-Telegram-Init-Data": init_a}
            )
            ok(resp.status == 400, "أبعد من 30 يوم → 400")
            resp, data = await send_json(
                "POST", "/api/me/reminders", {"text": "بلا ميعاد"}, {"X-Telegram-Init-Data": init_a}
            )
            ok(resp.status == 400, "من غير ميعاد → 400")
            resp, data = await get_json("/api/me/reminders", {"X-Telegram-Init-Data": init_a})
            ok(resp.status == 200 and len(data["reminders"]) == 1, "التذكير ظاهر لصاحبه")
            resp, data = await get_json("/api/me/reminders", {"X-Telegram-Init-Data": init_b})
            ok(resp.status == 200 and data["reminders"] == [], "عزل التذكيرات بين المستخدمين")
            resp, data = await send_json(
                "DELETE", f"/api/me/reminders/{reminder_id}", {}, {"X-Telegram-Init-Data": init_b}
            )
            ok(resp.status == 404, "مستخدم تاني مش قادر يمسح تذكير غيره")
            resp, data = await send_json(
                "DELETE", f"/api/me/reminders/{reminder_id}", {}, {"X-Telegram-Init-Data": init_a}
            )
            ok(resp.status == 200 and data["ok"], "مسح تذكير")

            # حد 100 حقيقة
            init_c = sign_init_data(NAME_C, TOKEN)
            for index in range(100):
                await db.add_fact(44, f"حقيقة رقم {index}")
            resp, data = await send_json("POST", "/api/me/facts", {"fact": "زيادة"}, {"X-Telegram-Init-Data": init_c})
            ok(resp.status == 400 and "الأقصى" in data["error"], "حد 100 حقيقة")
            resp, data = await get_json("/api/me", {"X-Telegram-Init-Data": init_c})
            ok(resp.status == 200 and data["facts_count"] == 100, "عدّ الحقائق في /api/me")

            # ── المشاريع والمعاينة ──
            print("▶ المشاريع والمعاينة")
            workspace = config.workspace_dir
            app_rel = "u42/app-demo/index.html"
            (workspace / app_rel).parent.mkdir(parents=True, exist_ok=True)
            (workspace / app_rel).write_text(
                '<!DOCTYPE html><html><body><h1>آلة حاسبة</h1><script>console.log("ok")</script></body></html>',
                encoding="utf-8",
            )
            bot_rel = "u42/bot-demo/bot.py"
            (workspace / bot_rel).parent.mkdir(parents=True, exist_ok=True)
            (workspace / bot_rel).write_text("print('hi')\n", encoding="utf-8")
            await db.add_project(42, "app", "آلة حاسبة بسيطة", app_rel, "tok_app_1")
            await db.add_project(42, "bot", "بوت ترحيب", bot_rel, "tok_bot_1")
            await db.add_project(43, "app", "محاولة خروج", "../../bot.py", "tok_escape")

            resp, body = await get("/preview/tok_app_1/")
            html = body.decode("utf-8")
            ok(resp.status == 200 and "آلة حاسبة" in html, "معاينة الميني أب شغالة")
            csp = resp.headers.get("Content-Security-Policy", "")
            ok("sandbox allow-scripts" in csp and "default-src 'none'" in csp and "connect-src 'none'" in csp, "CSP صارم للمعاينة")
            ok("form-action 'none'" in csp and "base-uri 'none'" in csp, "قيود إضافية في CSP")
            ok(resp.headers.get("X-Content-Type-Options") == "nosniff", "nosniff")
            resp, body = await get("/preview/tok_app_1")
            ok(resp.status == 200, "المعاينة بدون سلاش")
            resp, _ = await get("/preview/tok_bot_1/")
            ok(resp.status == 404, "معاينة مشروع مش ميني أب → 404")
            resp, _ = await get("/preview/not-a-real-token/")
            ok(resp.status == 404, "توكن غلط → 404")
            resp, _ = await get("/preview/tok_escape/")
            ok(resp.status == 404, "محاولة خروج من مجلد العمل → 404")

            resp, data = await get_json("/api/me/projects", {"X-Telegram-Init-Data": init_a})
            ok(resp.status == 200 and len(data["projects"]) == 2, "قائمة مشاريع المستخدم")
            app_item = next(p for p in data["projects"] if p["kind"] == "app")
            ok(app_item["url"] == "https://example.test/preview/tok_app_1/", "لينك معاينة الميني أب")
            ok(app_item["filename"] == "index.html", "اسم ملف الميني أب")
            bot_item = next(p for p in data["projects"] if p["kind"] == "bot")
            ok(bot_item["url"] == "" and bot_item["filename"] == "bot.py", "مشروع البوت مالوش لينك معاينة")
            resp, data = await get_json("/api/me/projects", {"X-Telegram-Init-Data": init_b})
            ok(all(p["title"] != "آلة حاسبة بسيطة" for p in data["projects"]), "عزل المشاريع بين المستخدمين")

            # مستخدم محظور
            await db.set_banned(42, True)
            resp, data = await get_json("/api/me", {"X-Telegram-Init-Data": init_a})
            ok(resp.status == 403 and "موقوف" in data["error"], "حساب موقوف → 403")
            resp, data = await send_json("POST", "/api/me/facts", {"fact": "x"}, {"X-Telegram-Init-Data": init_a})
            ok(resp.status == 403, "إضافة حقيقة لحساب موقوف → 403")
            await db.set_banned(42, False)

            # ── مصادقة لوحة الأدمن ──
            print("▶ مصادقة لوحة الأدمن")
            for path in ("/admin/api/overview", "/admin/api/users", "/admin/api/providers"):
                resp, _ = await get_json(path)
                ok(resp.status == 401, f"{path} بدون مصادقة → 401")
            resp, _ = await get_json("/admin/api/overview", {"X-Admin-Token": "wrong"})
            ok(resp.status == 401, "رمز أدمن غلط → 401")
            resp, _ = await get_json("/admin/api/overview", {"X-Telegram-Init-Data": init_a})
            ok(resp.status == 401, "initData مستخدم عادي → 401")
            resp, _ = await get_json("/admin/api/overview", {"Authorization": "Bearer " + ADMIN_TOKEN})
            ok(resp.status == 200, "Bearer token مقبول")
            resp, overview = await get_json("/admin/api/overview", admin_token_h)
            ok(resp.status == 200 and overview["provider_count"] == 2 and overview["has_vision"] is True, "نظرة عامة")
            ok(overview["welcome_credits"] == 10 and overview["referral_credits"] == 20, "قيم الرصيد")
            ok(overview["costs"]["chat"] == 1 and "chat" in overview["action_names"], "التكاليف في النظرة")
            ok(overview["required_channel"] == "@zakichan", "القناة المطلوبة")
            ok(overview["users"] == 4 and len(overview["recent_users"]) == 4, "إحصائيات المستخدمين")
            ok(isinstance(overview["top_referrers"], list) and isinstance(overview["usage"], list), "حقول إضافية")
            resp, overview = await get_json("/admin/api/overview", {"X-Telegram-Init-Data": init_admin})
            ok(resp.status == 200 and overview["bot_username"] == "zaki_test_bot", "أدمن عبر initData")

            # ── المستخدمين ──
            print("▶ إدارة المستخدمين")
            resp, data = await get_json("/admin/api/users?q=sara", admin_token_h)
            ok(resp.status == 200 and data["total"] == 1 and data["users"][0]["user_id"] == 44, "بحث بالاسم/اليوزر")
            resp, data = await get_json("/admin/api/users?q=43", admin_token_h)
            ok(resp.status == 200 and any(u["user_id"] == 43 for u in data["users"]), "بحث بالـ ID")
            resp, data = await get_json("/admin/api/users?limit=2&offset=1", admin_token_h)
            ok(resp.status == 200 and len(data["users"]) == 2 and data["total"] == 4, "ترقيم الصفحات")

            resp, data = await send_json("POST", "/admin/api/users/42/credits", {"delta": 5}, admin_token_h)
            ok(resp.status == 200 and data["credits"] == 15, "زيادة الرصيد +5")
            resp, data = await send_json("POST", "/admin/api/users/42/credits", {"delta": -100}, admin_token_h)
            ok(resp.status == 200 and data["credits"] == 0, "الرصيد مبيبقاش سالب")
            resp, data = await send_json("POST", "/admin/api/users/42/credits", {"set": 77}, admin_token_h)
            ok(resp.status == 200 and data["credits"] == 77, "تعيين الرصيد")
            ok((await db.get_user(42))["credits"] == 77, "الرصيد اتحدث في الداتابيز")
            for bad in ({"set": -1}, {"set": 10_000_001}, {"delta": "abc"}, {"delta": True}, {}, {"set": 1.5}):
                resp, data = await send_json("POST", "/admin/api/users/42/credits", bad, admin_token_h)
                ok(resp.status == 400, f"طلب رصيد غير صالح مرفوض: {bad}")
            resp, _ = await send_json("POST", "/admin/api/users/99999/credits", {"delta": 1}, admin_token_h)
            ok(resp.status == 404, "مستخدم غير موجود → 404")
            resp, _ = await send_json("POST", "/admin/api/users/abc/credits", {"delta": 1}, admin_token_h)
            ok(resp.status == 400, "رقم مستخدم غير صالح → 400")

            resp, data = await send_json("POST", "/admin/api/users/44/ban", {"banned": True}, admin_token_h)
            ok(resp.status == 200 and data["banned"] is True and (await db.get_user(44))["banned"] == 1, "حظر مستخدم")
            resp, _ = await get_json("/api/me", {"X-Telegram-Init-Data": init_c})
            ok(resp.status == 403, "المحظور مرفوض من التطبيق")
            resp, data = await send_json("POST", "/admin/api/users/44/ban", {"banned": False}, admin_token_h)
            ok(resp.status == 200 and (await db.get_user(44))["banned"] == 0, "فك الحظر")
            resp, _ = await send_json("POST", "/admin/api/users/44/ban", {"banned": "yes"}, admin_token_h)
            ok(resp.status == 400, "قيمة banned غير منطقية → 400")
            resp, _ = await send_json("POST", "/admin/api/users/777/ban", {"banned": True}, admin_token_h)
            ok(resp.status == 400 and (await db.get_user(777))["banned"] == 0, "مش ممكن حظر أدمن")
            resp, _ = await send_json("POST", "/admin/api/users/99999/ban", {"banned": True}, admin_token_h)
            ok(resp.status == 404, "حظر مستخدم غير موجود → 404")

            # ── التقييمات والداتاسِت ──
            print("▶ التقييمات والداتاسِت")
            fb1 = await db.add_feedback(42, "سؤال إيجابي 1", "رد إيجابي 1")
            fb2 = await db.add_feedback(42, "سؤال سلبي", "رد سلبي")
            fb3 = await db.add_feedback(43, "سؤال إيجابي 2", "رد إيجابي 2")
            await db.add_feedback(43, "سؤال بدون تقييم", "رد بدون تقييم")
            await db.set_feedback_rating(fb1, 42, 1)
            await db.set_feedback_rating(fb2, 42, -1)
            await db.set_feedback_rating(fb3, 43, 1)

            resp, data = await get_json("/admin/api/feedback", admin_token_h)
            ok(resp.status == 200 and len(data["items"]) == 3, "التقييمات المُقيَّمة بس")
            ok(data["items"][0]["id"] == fb3, "الأحدث الأول")
            resp, data = await get_json("/admin/api/feedback?rating=1", admin_token_h)
            ok(len(data["items"]) == 2 and all(i["rating"] == 1 for i in data["items"]), "فلتر 👍")
            resp, data = await get_json("/admin/api/feedback?rating=-1", admin_token_h)
            ok(len(data["items"]) == 1 and data["items"][0]["prompt"] == "سؤال سلبي", "فلتر 👎")
            resp, data = await get_json("/admin/api/feedback?rating=9", admin_token_h)
            ok(resp.status == 200 and len(data["items"]) == 3, "قيمة فلتر غير معروفة بتتجاهل")

            resp, body = await get("/admin/api/dataset.jsonl", admin_token_h)
            ok(resp.status == 200 and "application/x-ndjson" in resp.headers.get("Content-Type", ""), "تنزيل JSONL")
            ok("attachment" in resp.headers.get("Content-Disposition", ""), "كـ attachment")
            lines = [line for line in body.decode("utf-8").splitlines() if line.strip()]
            ok(len(lines) == 2, "الإيجابية بس اللي دخلت الملف")
            rows = [json.loads(line) for line in lines]
            ok(all(set(row.keys()) == {"messages"} and len(row["messages"]) == 3 for row in rows), "صيغة OpenAI chat")
            ok(rows[0]["messages"][0] == {"role": "system", "content": prompts.SYSTEM_BASE}, "رسالة النظام")
            ok(rows[0]["messages"][1] == {"role": "user", "content": "سؤال إيجابي 1"}, "سؤال المستخدم")
            ok(rows[0]["messages"][2] == {"role": "assistant", "content": "رد إيجابي 1"}, "رد المساعد")
            ok([r["messages"][1]["content"] for r in rows] == ["سؤال إيجابي 1", "سؤال إيجابي 2"], "ترتيب الأمثلة")
            resp, _ = await get("/admin/api/dataset.jsonl")
            ok(resp.status == 401, "تنزيل الداتاسِت بدون مصادقة → 401")

            resp, overview = await get_json("/admin/api/overview", admin_token_h)
            ok(overview["dataset_examples"] == 2 and overview["rated_up"] == 2 and overview["rated_down"] == 1, "إحصائيات التقييمات")

            # ── المشاريع في اللوحة ──
            print("▶ مشاريع اللوحة والمزوّدين والإذاعة")
            resp, data = await get_json("/admin/api/projects", admin_token_h)
            ok(resp.status == 200 and len(data["items"]) == 3, "قائمة المشاريع")
            item = next(p for p in data["items"] if p["token"] == "tok_app_1")
            ok(item["size_bytes"] > 0 and "rel_path" not in item, "حجم المشروع بدون كشف المسار")
            ok(item["username"] == "ahmed" and item["kind"] == "app", "بيانات صاحب المشروع")

            resp, data = await get_json("/admin/api/providers", admin_token_h)
            ok(resp.status == 200 and len(data["items"]) == 2 and data["has_vision"] is True, "قائمة المزوّدين")
            resp, data = await send_json("POST", "/admin/api/providers/alpha/reset", {}, admin_token_h)
            ok(resp.status == 200 and data["ok"] and ai.reset_calls == ["alpha"], "إعادة تفعيل مزوّد")
            resp, data = await send_json("POST", "/admin/api/providers/beta/fail", {}, admin_token_h)
            ok(resp.status == 200 and data["items"][1]["state"] == "cooldown" and ai.fail_calls == ["beta"], "تعطيل مزوّد")
            resp, _ = await send_json("POST", "/admin/api/providers/zzz/reset", {}, admin_token_h)
            ok(resp.status == 404, "مزوّد غير موجود → 404")
            resp, _ = await send_json("POST", "/admin/api/providers/alpha/boom", {}, admin_token_h)
            ok(resp.status == 400, "إجراء غير معروف → 400")

            # إذاعة
            await db.ensure_user(50, "banned_user", "مستخدم محظور", 10)
            await db.set_banned(50, True)
            bot.blocked.add(43)
            expected_total = len(await db.all_user_ids(limit=5000))
            ok(50 not in await db.all_user_ids(limit=5000), "المحظور مش ضمن قائمة المرسل إليهم")
            bot.messages.clear()
            resp, data = await send_json("POST", "/admin/api/broadcast", {"text": "مرحبًا بالجميع 🎉"}, admin_token_h)
            ok(resp.status == 200 and data["ok"] and data["total"] == expected_total, "إحصائيات الإذاعة")
            ok(data["sent"] == expected_total - 1 and data["failed"] == 1, "الإرسال الناجح والفاشل")
            ok(all(uid != 50 for uid, _ in bot.messages), "المحظور مش ضمن المستلمين")
            ok(all(text == "مرحبًا بالجميع 🎉" for _, text in bot.messages), "نص الإذاعة اتبعت")
            ok(all(uid != 43 for uid, _ in bot.messages), "المستخدم اللي حاظر البوت فشل إرساله")
            bot.blocked.clear()
            for bad in ({"text": "   "}, {"text": "x" * 3501}):
                resp, _ = await send_json("POST", "/admin/api/broadcast", bad, admin_token_h)
                ok(resp.status == 400, "نص إذاعة غير صالح → 400")
            resp, _ = await send_json("POST", "/admin/api/broadcast", {"text": "hi"})
            ok(resp.status == 401, "إذاعة بدون مصادقة → 401")

        await runner.cleanup()
        await db.close()
        await ai.close()
        ok(ai.closed is True, "إغلاق عميل الذكاء الاصطناعي")

    print("\nكل اختبارات الويب والتكامل نجحت ✅")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except BaseException:
        import os
        import sys
        import traceback

        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
