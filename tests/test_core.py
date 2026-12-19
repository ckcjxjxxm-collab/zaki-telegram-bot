"""اختبارات الوحدات النقية (بدون aiogram / شبكة): حسابات، نقاط، مزوّدين، قراءة ملفات، تحقق initData.

    python3 -m tests.test_core
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import json
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from bot import accounts, builders, providers, quota, readers, webapp_auth  # noqa: E402


def ok(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(f"فشل: {label}")
    print(f"  ✅ {label}")


def sign_init_data(
    user: dict,
    bot_token: str,
    auth_date: int | None = None,
    extra: dict | None = None,
) -> str:
    """يبني initData موقّع بنفس طريقة تيليجرام (للاختبارات)."""
    fields = {
        "auth_date": str(int(time.time()) if auth_date is None else auth_date),
        "query_id": "AAF_test",
        "user": json.dumps(user, separators=(",", ":"), ensure_ascii=False),
    }
    fields.update({k: str(v) for k, v in (extra or {}).items()})
    check_string = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    secret = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    digest = hmac.new(secret, check_string.encode("utf-8"), hashlib.sha256).hexdigest()
    return urlencode({**fields, "hash": digest})


# ────────────────────────── الحسابات والدعوات ──────────────────────────

def test_accounts() -> None:
    ok(accounts.parse_referral_payload("ref_123456") == 123456, "ref_<id> بيتفك صح")
    ok(accounts.parse_referral_payload("ref-999") == 999, "ref-<id> مقبول")
    ok(accounts.parse_referral_payload("ref123") == 123, "ref<id> مقبول")
    ok(accounts.parse_referral_payload("ref_12") is None, "ID أقل من 3 أرقام مرفوض")
    ok(accounts.parse_referral_payload("abc") is None, "payload غريب مرفوض")
    ok(accounts.parse_referral_payload(None) is None, "None آمن")
    ok(accounts.parse_referral_payload("ref_000") == 0, "الأصفار مقبولة شكليًا")

    ok(
        accounts.referral_link("@ZakiBot", 42) == "https://t.me/ZakiBot?start=ref_42",
        "لينك الدعوة صح وبيشيل @",
    )
    ok(accounts.referral_link("", 42) == "", "من غير اسم بوت مفيش لينك")
    share = accounts.share_url("https://t.me/x?start=ref_1", "جرّب ذكي")
    ok(share.startswith("https://t.me/share/url?url=") and "text=" in share, "لينك المشاركة صح")
    ok("+20" in accounts.referral_share_text(20), "نص المشاركة فيه المكافأة")

    ok(accounts.channel_member_ok("member"), "member مقبول")
    ok(accounts.channel_member_ok("administrator"), "administrator مقبول")
    ok(accounts.channel_member_ok("creator"), "creator مقبول")
    ok(not accounts.channel_member_ok("left"), "left مرفوض")
    ok(not accounts.channel_member_ok("kicked"), "kicked مرفوض")
    ok(not accounts.channel_member_ok("restricted"), "restricted مرفوض")
    ok(not accounts.channel_member_ok(None), "None مرفوض")

    class Status:
        def __init__(self, value: str) -> None:
            self.value = value

    ok(accounts.channel_member_ok(Status("member")), "enum وهمي بقيمة member مقبول")
    ok(not accounts.channel_member_ok(Status("left")), "enum وهمي بقيمة left مرفوض")

    ok(accounts.channel_url("@my_channel") == "https://t.me/my_channel", "لينك القناة من @username")
    ok(accounts.channel_url("https://t.me/private_invite") == "https://t.me/private_invite", "لينك جاهز مقبول")
    ok(accounts.channel_url("-100123456") == "", "ID رقمي مالوش لينك")

    ok(accounts.can_afford(10, 4) and not accounts.can_afford(3, 4), "can_afford صح")
    ok(accounts.low_credits_note(2, 20).startswith("🔋"), "تنبيه الرصيد القليل")
    ok(accounts.low_credits_note(5, 20) == "", "مفيش تنبيه والرصيد كافي")
    ok(accounts.low_credits_note(0, 20) == "", "رصيد صفر مالوش تنبيه هنا")


# ────────────────────────── النقاط ──────────────────────────

def test_quota() -> None:
    costs = quota.Costs(chat=1, vision=2, file=2, app=4, bot=4)
    ok(quota.cost_for(costs, "chat") == 1, "تكلفة المحادثة")
    ok(quota.cost_for(costs, "app") == 4, "تكلفة الميني أب")
    ok(
        quota.costs_dict(costs)
        == {"chat": 1, "vision": 2, "file": 2, "app": 4, "bot": 4, "image": 2},
        "قاموس التكاليف",
    )
    try:
        quota.cost_for(costs, "unknown")
        raise AssertionError("المفروض يرفع ValueError")
    except ValueError:
        print("  ✅ إجراء غير معروف بيرفع ValueError")
    ok(quota.after_spend(10, 4) == 6 and quota.after_spend(2, 4) == 2, "after_spend مش بيبقى سالب")
    ok(quota.can_afford(4, 4) and not quota.can_afford(3, 4), "can_afford")


# ────────────────────────── المزوّدين ──────────────────────────

def test_providers() -> None:
    raw = {
        "providers": [
            {
                "name": "a",
                "base_url": "https://a.test/v1/",
                "api_key": "k1",
                "model": "m1",
                "supports_vision": True,
                "headers": {"X-Title": "Zaki", "": "skip"},
            },
            {"name": "no-key", "base_url": "https://b.test/v1", "api_key": "", "model": "m2"},
            {"name": "disabled", "base_url": "https://c.test/v1", "api_key": "k", "model": "m3", "enabled": False},
            {"name": "a", "base_url": "https://a.test/v1/", "api_key": "k1", "model": "m1"},
            {"name": "b", "base_url": "https://b.test/v1", "api_key": "k2", "model": "m2", "max_tokens": 10},
            {"name": "c", "base_url": "https://c.test/v1", "api_key": "k3", "model": "m3", "max_tokens": 999999},
            "not-a-dict",
        ]
    }
    result = providers.parse_providers(raw, default_max_tokens=2048)
    ok([p.name for p in result] == ["a", "b", "c"], "المزوّدين الصالحين بس + إزالة التكرار")
    ok(result[0].base_url == "https://a.test/v1", "السلاش الأخير اتشال")
    ok(result[0].supports_vision is True, "supports_vision صح")
    ok(result[0].extra_headers == (("X-Title", "Zaki"),), "الهيدرز الفاضية اتشالت")
    ok(result[0].max_tokens == 2048 and result[0].api_key == "k1", "القيم الافتراضية")
    ok(result[1].max_tokens == 256, "الحد الأدنى للتوكنز 256")
    ok(result[2].max_tokens == 32000, "الحد الأقصى للتوكنز 32000")

    ok(providers.parse_providers({}, 2048) == [], "JSON فاضي بيرجع قائمة فاضية")
    ok(providers.parse_providers({"providers": "x"}, 2048) == [], "شكل غلط بيتجاهل")

    env = {"AI_API_KEY": "env-key", "AI_BASE_URL": "https://env.test/v1", "AI_MODEL": "env-model", "AI_SUPPORTS_VISION": "true"}
    fallback = providers.fallback_provider_from_env(env, 1024)
    ok(len(fallback) == 1 and fallback[0].name == "default", "البديل من .env")
    ok(fallback[0].api_key == "env-key" and fallback[0].supports_vision and fallback[0].max_tokens == 1024, "قيم .env صح")
    ok(providers.fallback_provider_from_env({}, 1024) == [], "من غير AI_API_KEY مفيش بديل")
    ok(providers.fallback_provider_from_env({"AI_API_KEY": "  "}, 1024) == [], "مفتاح فاضي بيتجاهل")

    with tempfile.TemporaryDirectory(prefix=".test-providers-", dir=ROOT) as tmp:
        path = Path(tmp) / "providers.json"
        ok(providers.load_provider_configs(path, env=env, default_max_tokens=1024)[0].name == "default", "ملف مش موجود → .env")
        path.write_text("{not json", encoding="utf-8")
        ok(providers.load_provider_configs(path, env=env, default_max_tokens=1024)[0].name == "default", "JSON تالف → .env")
        path.write_text(json.dumps({"providers": [{"name": "file-only", "base_url": "https://f.test", "model": "m"}]}), encoding="utf-8")
        ok(providers.load_provider_configs(path, env=env, default_max_tokens=1024)[0].name == "default", "مفاتيح فاضية → .env")
        path.write_text(json.dumps(raw), encoding="utf-8")
        loaded = providers.load_provider_configs(path, env=env, default_max_tokens=1024)
        ok([p.name for p in loaded][:3] == ["a", "b", "c"], "ملف فيه مزوّدين صالحين ليه الأولوية")
        ok(len(loaded) > 3, "الكتالوج المدمج بيتضاف بعد الإعداد الصريح")
        ok(
            providers.load_provider_configs(
                path, env=env, default_max_tokens=1024, include_catalog=False
            )[0].name == "a",
            "include_catalog=False بيقفل الكتالوج",
        )


# ────────────────────────── كتالوج المزوّدين المجانيين ──────────────────────────

def test_provider_catalog() -> None:
    keyless = providers.catalog_providers({}, 4096)
    names = [p.name for p in keyless]
    ok(len(names) >= 5, f"الكتالوج فيه مزوّدين من غير مفتاح ({len(names)})")
    ok(
        all(p.keyless == (p.api_key == "") for p in keyless),
        "المزوّد بدون مفتاح فعلًا: مفيش Authorization",
    )
    ok(sum(1 for p in keyless if p.keyless) >= 5, "خمسة مزوّدين على الأقل بدون أي مفتاح")
    ok([p.priority for p in keyless] == sorted(p.priority for p in keyless), "الترتيب حسب الأولوية")
    ok(any(p.supports_vision for p in keyless), "فيه مزوّد بصري من غير مفتاح")

    keyed = providers.catalog_providers({"OPENROUTER_API_KEY": "sk-test"}, 4096)
    orp = [p for p in keyed if p.name == "openrouter"]
    ok(len(orp) == 1 and orp[0].api_key == "sk-test", "المزوّد بمفتاح بيتفعّل لما المفتاح في البيئة")
    ok(orp[0].api_key_env == "OPENROUTER_API_KEY", "اسم متغير المفتاح محفوظ للمراجعة")
    ok(orp[0].keyless is False, "المزوّد بمفتاح مش keyless")
    ok(
        not any(p.name == "openrouter" for p in providers.catalog_providers({}, 4096)),
        "المزوّد بمفتاح مش بيتفعّل من غير مفتاح",
    )

    disabled = [p.name for p in providers.catalog_providers({"PROVIDERS_DISABLED": "kilo, beaver"}, 4096)]
    ok("kilo" not in disabled and "beaver" not in disabled, "PROVIDERS_DISABLED بيشيل المزوّدين")
    ok([p.name for p in providers.catalog_providers({"PROVIDERS_ONLY": "flm"}, 4096)] == ["flm"], "PROVIDERS_ONLY")

    env = {"CLOUDFLARE_API_TOKEN": "t", "CLOUDFLARE_ACCOUNT_ID": "acc123"}
    cf = [p for p in providers.catalog_providers(env, 4096) if p.name == "cloudflare"]
    ok(len(cf) == 1 and "acc123" in cf[0].base_url, "متغير ${...} في base_url بيتعوّض")
    ok(
        not any(p.name == "cloudflare" for p in providers.catalog_providers({"CLOUDFLARE_API_TOKEN": "t"}, 4096)),
        "مزوّد ناقص متغير في base_url بيتخطى",
    )

    env_key = providers.parse_providers(
        {"providers": [{"name": "e", "base_url": "https://e.test/v1", "api_key_env": "MY_KEY", "model": "m"}]},
        4096,
        {"MY_KEY": "k-env"},
    )
    ok(len(env_key) == 1 and env_key[0].api_key == "k-env", "api_key_env بيتقرأ من البيئة")
    ref = providers.parse_providers(
        {"providers": [{"name": "r", "base_url": "https://r.test/v1", "api_key": "${OTHER_KEY}", "model": "m"}]},
        4096,
        {"OTHER_KEY": "k-ref"},
    )
    ok(len(ref) == 1 and ref[0].api_key == "k-ref", "صيغة ${VAR} في api_key بتشتغل")
    ok(
        providers.parse_providers(
            {"providers": [{"name": "n", "base_url": "https://n.test/v1", "api_key_env": "MISSING", "model": "m"}]},
            4096,
            {},
        )
        == [],
        "مزوّد بمفتاح مش موجود في البيئة بيتخطى",
    )
    keyless_entry = providers.parse_providers(
        {"providers": [{"name": "k", "base_url": "https://k.test/v1", "keyless": True, "model": "m"}]},
        4096,
        {},
    )
    ok(len(keyless_entry) == 1 and keyless_entry[0].keyless, "keyless:true بيسمح بمزوّد بدون مفتاح")


# ────────────────────────── قراءة الملفات ──────────────────────────

def test_readers() -> None:
    ok(readers.image_mime(b"\x89PNG\r\n\x1a\nrest") == "image/png", "كشف PNG")
    ok(readers.image_mime(b"\xff\xd8\xff\xe0rest") == "image/jpeg", "كشف JPEG")
    ok(readers.image_mime(b"GIF89a...") == "image/gif", "كشف GIF")
    ok(readers.image_mime(b"RIFF1234WEBPVP8 ") == "image/webp", "كشف WEBP")
    ok(readers.image_mime(b"BM123456") == "image/bmp", "كشف BMP")
    ok(readers.image_mime(b"not an image") is None, "ملف عادي مش صورة")
    ok(readers.image_mime(b"") is None, "بايتات فاضية")

    url = readers.image_data_url(b"\x89PNG\r\n\x1a\nabc")
    ok(url.startswith("data:image/png;base64,"), "data URL للصور")
    ok(base64.b64decode(url.split(",", 1)[1]) == b"\x89PNG\r\n\x1a\nabc", "محتوى data URL صح")

    ok(readers.kind_for("photo.png") == "image", "امتداد صورة")
    ok(readers.kind_for("photo.JPG") == "image", "امتداد صورة كبير")
    ok(readers.kind_for("file.bin", "image/jpeg") == "image", "MIME صورة")
    ok(readers.kind_for("doc.pdf") == "pdf" and readers.kind_for("x", "application/pdf") == "pdf", "PDF")
    ok(readers.kind_for("app.apk") == "apk" and readers.kind_for("x.apk", "application/vnd.android.package-archive") == "apk", "APK")
    ok(readers.kind_for("archive.zip") == "zip", "ZIP")
    ok(readers.kind_for("notes.txt") == "text" and readers.kind_for("main.py") == "text", "ملفات نصية")
    ok(readers.kind_for("x", "application/json") == "text", "MIME JSON")
    ok(readers.kind_for("video.mp4", "video/mp4") == "unsupported", "نوع غير مدعوم")

    ok(readers.decode_text("مرحبا".encode("utf-8")) == "مرحبا", "فك ترميز UTF-8")
    ok(readers.decode_text("مرحبا".encode("utf-16")) == "مرحبا", "فك ترميز UTF-16")
    ok(readers.decode_text(b"") == "", "نص فاضي")
    ok(len(readers.decode_text(b"a" * 50000, limit=100)) == 100, "حد النص الأقصى")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("AndroidManifest.xml", "<manifest/>")
        archive.writestr("classes.dex", b"dex\n035\x00")
        archive.writestr("lib/arm64-v8a/libnative.so", b"\x7fELF")
        archive.writestr("lib/armeabi-v7a/libnative.so", b"\x7fELF")
        archive.writestr("assets/config.json", "{}")
        archive.writestr("META-INF/CERT.RSA", b"sig")
    data = buffer.getvalue()
    summary = readers.summarize_zip(data)
    ok(summary["kind"] == "zip" and "عدد الملفات: 6" in summary["text"], "ملخص ZIP فيه عدد الملفات")
    ok("arm64-v8a" in summary["text"] and "armeabi-v7a" in summary["text"], "استخراج المعماريات")
    ok("ملفات DEX: 1" in summary["text"], "عدّ ملفات DEX")
    ok("AndroidManifest.xml" in summary["text"] and "CERT.RSA" in summary["text"], "الملفات المميزة")
    ok("assets/config.json" in summary["text"], "سرد الملفات")

    apk = readers.file_summary(data, "game.apk", "application/vnd.android.package-archive")
    ok(apk["kind"] == "apk" and "static" in apk["note"], "ملخص APK ثابت بدون تنفيذ")

    broken = readers.summarize_zip(b"not a zip at all")
    ok(broken["text"] == "" and broken["note"], "ZIP تالف بيرجع ملاحظة")

    text_summary = readers.file_summary("hello مرحبا".encode("utf-8"), "notes.txt", "text/plain")
    ok(text_summary["kind"] == "text" and text_summary["text"] == "hello مرحبا", "قراءة ملف نصي")
    ok(readers.file_summary(b"", "empty.txt")["note"] == "الملف فاضي.", "ملف نصي فاضي")

    pdf_summary = readers.file_summary(b"%PDF-1.4 broken", "doc.pdf", "application/pdf")
    ok(pdf_summary["kind"] == "pdf" and (pdf_summary["text"] or pdf_summary["note"]), "PDF مش صالح بيرجع رسالة بدون كسر")

    unsupported = readers.file_summary(b"\x00\x01", "video.mp4", "video/mp4")
    ok(unsupported["kind"] == "unsupported" and unsupported["text"] == "", "نوع غير مدعوم")

    ok(builders.split_long("x" * 10, limit=4) == ["xxxx", "xxxx", "xx"], "تقسيم النص الطويل")


# ────────────────────────── تحقق initData ──────────────────────────

def test_webapp_auth() -> None:
    token = "123456:TEST-TOKEN"
    user = {"id": 42, "first_name": "أحمد", "username": "ahmed"}
    good = sign_init_data(user, token)
    validated = webapp_auth.validate_init_data(good, token)
    ok(validated is not None and validated["user"]["id"] == 42, "initData صحيح مقبول")
    ok(validated["user"]["first_name"] == "أحمد", "بيانات المستخدم العربية سليمة")

    ok(webapp_auth.validate_init_data(good, "other-token") is None, "توكن بوت غلط مرفوض")
    ok(webapp_auth.validate_init_data(good + "&x=1", token) is None, "تعديل بعد التوقيع مرفوض")
    ok(webapp_auth.validate_init_data("", token) is None, "initData فاضي مرفوض")
    ok(webapp_auth.validate_init_data("user=%7B%7D&hash=deadbeef", token) is None, "hash غلط مرفوض")

    old = sign_init_data(user, token, auth_date=int(time.time()) - 200000)
    ok(webapp_auth.validate_init_data(old, token) is None, "initData قديم (أكبر من 24 ساعة) مرفوض")
    ok(webapp_auth.validate_init_data(old, token, max_age_seconds=300000) is not None, "max_age مخصص")

    admin_data = sign_init_data({"id": 777, "first_name": "Admin"}, token)
    ok(webapp_auth.admin_from_init_data(admin_data, token, (777,)) is not None, "أدمن مقبول")
    ok(webapp_auth.admin_from_init_data(admin_data, token, (1, 2)) is None, "غير أدمن مرفوض")
    ok(webapp_auth.admin_from_init_data(good, token, (42,)) is not None, "المطابقة بالـ ID مش بالاسم")
    ok(webapp_auth.admin_from_init_data("bad", token, (777,)) is None, "initData تالف مرفوض")

    ok(webapp_auth.admin_from_token("secret", "secret") is True, "رمز الأدمن الصح")
    ok(webapp_auth.admin_from_token("secret ", "secret") is True, "مسافات حوالين الرمز مقبولة")
    ok(webapp_auth.admin_from_token("wrong", "secret") is False, "رمز الأدمن الغلط")
    ok(webapp_auth.admin_from_token("", "secret") is False, "رمز فاضي")
    ok(webapp_auth.admin_from_token("secret", "") is False, "مفيش رمز متوقع")
    ok(webapp_auth.admin_from_token("", "") is False, "الاتنين فاضيين")

    # payload مزيّف: مستخدم مش أدمن بيدّعي إنه أدمن
    fake = sign_init_data({"id": 5, "first_name": "x"}, token)
    ok(webapp_auth.admin_from_init_data(fake, token, (777,)) is None, "مستخدم عادي مش هيتخطى الفحص")


def main() -> None:
    for func in (
        test_accounts,
        test_quota,
        test_providers,
        test_provider_catalog,
        test_readers,
        test_webapp_auth,
    ):
        print(f"▶ {func.__name__}")
        func()
    print("\nكل اختبارات الوحدات نجحت ✅")


if __name__ == "__main__":
    main()
