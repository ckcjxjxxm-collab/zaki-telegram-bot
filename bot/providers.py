"""تحميل إعدادات مزوّدي الذكاء الاصطناعي.

مصادر الإعداد بالترتيب:
  1) ``providers.json`` — إعداد صريح من المستخدم (أعلى أولوية).
  2) متغيرات ``AI_*`` في البيئة (للتوافق مع الإعداد القديم).
  3) الكتالوج المدمج في ``bot/catalog.py``: مزوّدين مجانيين شغالين من غير مفتاح،
     ومزوّدين بمفتاح بيتفعّلوا تلقائيًا لما مفتاحهم موجود في البيئة.

قواعد المفاتيح:
  * المفاتيح بتتقرأ من متغيرات البيئة فقط (اسم المتغير في ``api_key_env``)،
    أو من ``${ENV_NAME}`` جوه ``api_key``. مفيش مفتاح مكتوب في الملف.
  * المزوّد اللي عنده ``keyless: true`` بيشتغل من غير أي مفتاح (مفيش هيدر
    Authorization خالص).

كل الدوال هنا نقية (stdlib فقط) وقابلة للاختبار بدون مكتبات خارجية.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

_ENV_REF = re.compile(r"^\$\{([A-Za-z_][A-Za-z0-9_]*)\}$")


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    base_url: str
    api_key: str
    model: str
    max_tokens: int = 4096
    supports_vision: bool = False
    temperature: float = 0.6
    extra_headers: tuple[tuple[str, str], ...] = field(default_factory=tuple)
    extra_body: tuple[tuple[str, object], ...] = field(default_factory=tuple)
    api_key_env: str = ""
    label: str = ""
    tier: str = "free"
    priority: int = 100
    notes: str = ""
    keyless: bool = False
    timeout_seconds: float = 180.0

    @property
    def display(self) -> str:
        return self.label or self.name



_VAR_REF = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def _expand_env(value: str, env: dict[str, str]) -> str:
    """يبدّل ${VAR} بقيمة البيئة. لو متغير مطلوب مش موجود يرجع نص فاضي (المزوّد يتخطى)."""
    missing = False

    def _sub(match: re.Match[str]) -> str:
        nonlocal missing
        val = str(env.get(match.group(1), "") or "").strip()
        if not val:
            missing = True
        return val

    out = _VAR_REF.sub(_sub, value or "")
    return "" if missing else out


def _norm_url(url: str) -> str:
    return str(url or "").strip().rstrip("/")


def _int_in(value, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(int(value), high))
    except (TypeError, ValueError):
        return default


def _float_in(value, default: float, low: float, high: float) -> float:
    try:
        return max(low, min(float(value), high))
    except (TypeError, ValueError):
        return default


def _clean_headers(raw) -> tuple[tuple[str, str], ...]:
    if not isinstance(raw, dict):
        return ()
    return tuple((str(k), str(v)) for k, v in raw.items() if str(k).strip())


def _clean_body(raw) -> tuple[tuple[str, object], ...]:
    if not isinstance(raw, dict):
        return ()
    return tuple((str(k), v) for k, v in raw.items() if str(k).strip())


def resolve_key(entry: dict, env: dict[str, str]) -> tuple[str, str]:
    """يرجع (المفتاح، اسم متغير البيئة). المفتاح بييجي من البيئة بس."""
    key_env = str(entry.get("api_key_env") or "").strip()
    raw_key = str(entry.get("api_key") or "").strip()

    match = _ENV_REF.match(raw_key)
    if match:
        key_env = key_env or match.group(1)
        raw_key = ""

    if key_env:
        return str(env.get(key_env, "") or "").strip(), key_env
    return raw_key, ""


def parse_providers(
    raw: dict,
    default_max_tokens: int = 4096,
    env: dict[str, str] | None = None,
) -> list[ProviderConfig]:
    """يحوّل JSON المزوّدين إلى قائمة ProviderConfig صالحة فقط."""
    env = dict(os.environ) if env is None else env
    result: list[ProviderConfig] = []
    seen: set[tuple[str, str, str]] = set()
    entries = (raw or {}).get("providers") if isinstance(raw, dict) else None

    for index, entry in enumerate(entries or []):
        if not isinstance(entry, dict):
            continue
        if entry.get("enabled", True) is False:
            continue

        base_url = _norm_url(entry.get("base_url", ""))
        model = str(entry.get("model", "")).strip()
        if not base_url or not model:
            continue

        keyless_ok = bool(entry.get("keyless", False))
        api_key, key_env = resolve_key(entry, env)
        if not api_key and not keyless_ok:
            continue
        if api_key:
            keyless_ok = False

        name = str(entry.get("name") or f"provider-{index + 1}").strip()
        key = (name, base_url, model)
        if key in seen:
            continue
        seen.add(key)

        result.append(
            ProviderConfig(
                name=name,
                base_url=base_url,
                api_key=api_key,
                model=model,
                max_tokens=_int_in(entry.get("max_tokens"), default_max_tokens, 256, 32000),
                supports_vision=bool(entry.get("supports_vision", False)),
                temperature=_float_in(entry.get("temperature", 0.6), 0.6, 0.0, 2.0),
                extra_headers=_clean_headers(entry.get("headers")),
                extra_body=_clean_body(entry.get("body")),
                api_key_env=key_env,
                label=str(entry.get("label") or "").strip(),
                tier=str(entry.get("tier") or ("keyless" if keyless_ok else "account")).strip(),
                priority=_int_in(entry.get("priority"), 100, 0, 9999),
                notes=str(entry.get("notes") or "").strip(),
                keyless=keyless_ok,
                timeout_seconds=_float_in(entry.get("timeout_seconds", 180), 180.0, 5.0, 600.0),
            )
        )
    return result


def catalog_providers(
    env: dict[str, str] | None = None,
    default_max_tokens: int = 4096,
) -> list[ProviderConfig]:
    """مزوّدين الكتالوج المدمج المتاحين حاليًا (بدون مفتاح أو بمفتاح موجود في البيئة)."""
    env = dict(os.environ) if env is None else env
    disabled = {
        part.strip().lower()
        for part in str(env.get("PROVIDERS_DISABLED", "")).split(",")
        if part.strip()
    }
    only = {
        part.strip().lower()
        for part in str(env.get("PROVIDERS_ONLY", "")).split(",")
        if part.strip()
    }

    try:
        from .catalog import CATALOG
    except ImportError:  # pragma: no cover - الكتالوج جزء من الحزمة
        return []

    picked: list[ProviderConfig] = []
    for entry in CATALOG:
        name = str(entry.get("name", "")).strip().lower()
        if not name:
            continue
        if name in disabled:
            continue
        if only and name not in only:
            continue

        keyless_ok = bool(entry.get("keyless", False))
        api_key, key_env = resolve_key(entry, env)
        if not api_key and not keyless_ok:
            continue

        model_env = str(entry.get("model_env") or "").strip()
        model = str(env.get(model_env, "") or "").strip() if model_env else ""
        model = model or str(entry.get("model", "")).strip()
        if not model:
            continue

        base_url = _expand_env(str(entry.get("base_url", "")), env)
        if not base_url:
            continue

        picked.append(
            ProviderConfig(
                name=name,
                base_url=_norm_url(base_url),
                api_key=api_key,
                model=model,
                max_tokens=_int_in(entry.get("max_tokens"), default_max_tokens, 256, 32000),
                supports_vision=bool(entry.get("supports_vision", False)),
                temperature=_float_in(entry.get("temperature", 0.6), 0.6, 0.0, 2.0),
                extra_headers=_clean_headers(entry.get("headers")),
                extra_body=_clean_body(entry.get("body")),
                api_key_env=key_env,
                label=str(entry.get("label") or "").strip(),
                tier=str(entry.get("tier") or ("keyless" if not api_key else "account")),
                priority=_int_in(entry.get("priority"), 100, 0, 9999),
                notes=str(entry.get("notes") or "").strip(),
                keyless=not api_key,
                timeout_seconds=_float_in(entry.get("timeout_seconds", 180), 180.0, 5.0, 600.0),
            )
        )

    picked.sort(key=lambda item: (item.priority, item.name))
    return picked


def fallback_provider_from_env(env: dict[str, str], default_max_tokens: int = 4096) -> list[ProviderConfig]:
    """مزوّد واحد من متغيرات AI_* في .env (للتوافق مع الإعداد القديم)."""
    api_key = str(env.get("AI_API_KEY", "")).strip()
    if not api_key:
        return []
    raw = {
        "providers": [
            {
                "name": "default",
                "base_url": env.get("AI_BASE_URL", "https://api.openai.com/v1"),
                "api_key": api_key,
                "model": env.get("AI_MODEL", "gpt-4o-mini"),
                "supports_vision": env.get("AI_SUPPORTS_VISION", "0").strip().lower()
                in ("1", "true", "yes", "on"),
                "max_tokens": env.get("AI_MAX_TOKENS", str(default_max_tokens)),
                "priority": 50,
            }
        ]
    }
    return parse_providers(raw, default_max_tokens, env)


def _dedupe(items: list[ProviderConfig]) -> list[ProviderConfig]:
    seen: set[tuple[str, str, str]] = set()
    out: list[ProviderConfig] = []
    for item in items:
        key = (item.base_url, item.model, item.api_key)
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def load_provider_configs(
    path: Path,
    env: dict[str, str] | None = None,
    default_max_tokens: int = 4096,
    include_catalog: bool = True,
) -> list[ProviderConfig]:
    """الإعداد الصريح الأول، وبعده الكتالوج المدمج (مزوّدين مجانيين)."""
    env = dict(os.environ) if env is None else env
    providers: list[ProviderConfig] = []

    if path.exists():
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raw = None
        if isinstance(raw, dict):
            providers = parse_providers(raw, default_max_tokens, env)

    if not providers:
        providers = fallback_provider_from_env(env, default_max_tokens)

    if include_catalog and env.get("PROVIDERS_CATALOG", "1").strip().lower() not in ("0", "false", "no", "off"):
        providers = providers + catalog_providers(env, default_max_tokens)

    return _dedupe(providers)
