"""طبقة الترجمة في البوت (عربي/إنجليزي).

العربي هو الافتراضي. لغة المستخدم بتتحفظ في prefs (مفتاح lang) وبتتحمّل مرة
واحدة لكل تحديث في contextvar، فأي نص في الواجهة بيتترجم من غير ما نمرّر اللغة
في كل دالة.

الاستخدام:
    from .i18n import t, tf
    t("أهلًا بيك")                      → النص بلغة المستخدم الحالية
    tf("رصيدك: {n}", n=credits)         → نفس الحاجة مع متغيّرات

كل نص عربي في الواجهة لازم يكون له مقابل إنجليزي في CATALOG (اختبار
tests/test_i18n.py بيفشل لو ناقص).
"""

from __future__ import annotations

import contextvars
from typing import Any

LANGS = ("ar", "en")
DEFAULT_LANG = "ar"

_current: contextvars.ContextVar[str] = contextvars.ContextVar("zaki_lang", default=DEFAULT_LANG)
_cache: dict[int, str] = {}


def normalize(lang: str | None) -> str:
    value = (lang or "").strip().lower()
    return value if value in LANGS else DEFAULT_LANG


def get_lang() -> str:
    return _current.get()


def set_lang(lang: str | None) -> str:
    value = normalize(lang)
    _current.set(value)
    return value


def forget(user_id: int) -> None:
    """يمسح لغة مستخدم من الكاش (بعد ما يغيّرها)."""
    _cache.pop(int(user_id), None)


async def lang_for(db, user_id: int) -> str:
    """لغة المستخدم من prefs، مع كاش في الذاكرة عشان ما نضربش قاعدة البيانات كل رسالة."""
    key = int(user_id)
    cached = _cache.get(key)
    if cached is not None:
        return cached
    try:
        value = normalize(await db.get_pref(key, "lang", DEFAULT_LANG))
    except Exception:  # noqa: BLE001 - الترجمة مش بتكسر البوت
        value = DEFAULT_LANG
    _cache[key] = value
    return value


async def set_user_lang(db, user_id: int, lang: str) -> str:
    value = normalize(lang)
    await db.set_pref(int(user_id), "lang", value)
    _cache[int(user_id)] = value
    return value


def t(text: str) -> str:
    """يترجم نص عربي للغة الحالية (بيرجّع النص زي ما هو لو مفيش ترجمة أو اللغة عربي)."""
    if get_lang() == DEFAULT_LANG:
        return text
    return CATALOG.get(text, text)


def tf(text: str, **vars: Any) -> str:
    """زي t() بس بيستبدل {name} بالقيم بعد الترجمة."""
    out = t(text)
    for key, value in vars.items():
        out = out.replace("{" + key + "}", str(value))
    return out


# القاموس: النص العربي زي ما هو في الكود → الإنجليزي.
CATALOG: dict[str, str] = {}
