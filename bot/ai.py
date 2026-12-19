"""مجموعة مزوّدي الذكاء الاصطناعي مع تبديل تلقائي عند الفشل (failover).

كل مزوّد متوافق مع OpenAI Chat Completions:
  POST {base_url}/chat/completions

مبادئ التشغيل:
  * الترتيب حسب الأولوية (priority) وبعده الأقل فشلًا.
  * أي مزوّد بيفشل بيتحط في cooldown بمدة حسب نوع الخطأ (مفتاح غلط ≠ ازدحام مؤقت)،
    والبوت بيكمّل على اللي بعده في نفس الطلب — المستخدم مش بيشوف الخطأ غير لو الكل فشل.
  * مزوّدين بدون مفتاح (keyless) بيتبعتلهم الطلب من غير هيدر Authorization خالص.
  * لا تسجيل لأي مفتاح في اللوجز: بنسجّل اسم المزوّد بس.
"""

from __future__ import annotations

import logging
import asyncio
import time
from dataclasses import dataclass, field

import httpx

from .providers import ProviderConfig

logger = logging.getLogger(__name__)

# مدة الـcooldown بالثواني حسب نوع الخطأ
COOLDOWN_AUTH = 1800.0
COOLDOWN_QUOTA = 3600.0
COOLDOWN_NOT_FOUND = 1800.0
COOLDOWN_BAD_REQUEST = 300.0
COOLDOWN_RATE_LIMIT = 120.0
COOLDOWN_SERVER = 60.0
COOLDOWN_NETWORK = 30.0
COOLDOWN_UNKNOWN = 60.0


class AIError(RuntimeError):
    """خطأ مفيهوش تفاصيل حساسة، مناسب للعرض للمستخدم."""


@dataclass
class _Runtime:
    cfg: ProviderConfig
    client: httpx.AsyncClient
    failures: int = 0
    cooldown_until: float = 0.0
    successes: int = 0
    calls: int = 0
    last_error: str = ""
    last_status: int = 0
    last_latency_ms: int = 0
    last_used_at: float = 0.0
    disabled: bool = False


def _build_client(cfg: ProviderConfig) -> httpx.AsyncClient:
    headers = {str(k): str(v) for k, v in cfg.extra_headers}
    if cfg.api_key:
        headers.setdefault("Authorization", f"Bearer {cfg.api_key}")
    headers.setdefault("User-Agent", "ZakiBot/2.1 (+https://t.me)")
    headers.setdefault("Content-Type", "application/json")
    return httpx.AsyncClient(
        base_url=cfg.base_url.rstrip("/"),
        headers=headers,
        timeout=httpx.Timeout(
            connect=10.0,
            read=cfg.timeout_seconds,
            write=30.0,
            pool=10.0,
        ),
    )


def _extract_content(data: dict) -> str:
    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        raise ValueError("bad response")

    content = message.get("content")
    if isinstance(content, list):  # بعض المزوّدين بيرجعوا أجزاء
        content = "".join(
            str(part.get("text", ""))
            for part in content
            if isinstance(part, dict) and part.get("type") in (None, "text")
        )
    if not isinstance(content, str) or not content.strip():
        # بعض موديلات الاستنتاج بتحط النص في reasoning / reasoning_content
        for key in ("reasoning_content", "reasoning"):
            reasoning = message.get(key)
            if isinstance(reasoning, str) and reasoning.strip():
                return reasoning.strip()
        raise ValueError("empty content")
    return content.strip()


def _retry_after_seconds(response: httpx.Response) -> float | None:
    raw = response.headers.get("retry-after", "").strip()
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    return max(1.0, min(value, 900.0))


class AIPool:
    def __init__(self, providers: list[ProviderConfig]) -> None:
        if not providers:
            raise ValueError("لازم مزوّد ذكاء اصطناعي واحد على الأقل")
        self._items = [_Runtime(cfg=cfg, client=_build_client(cfg)) for cfg in providers]
        logger.info(
            "مزوّدين الذكاء الاصطناعي: %s",
            ", ".join(f"{item.cfg.display}{'*' if item.cfg.keyless else ''}" for item in self._items),
        )

    # ───────────── معلومات ─────────────

    @property
    def provider_count(self) -> int:
        return len(self._items)

    def has_vision(self) -> bool:
        return any(item.cfg.supports_vision for item in self._items)

    def vision_providers(self) -> list[str]:
        return [item.cfg.name for item in self._items if item.cfg.supports_vision]

    # ───────────── الاختيار ─────────────

    def _ordered(self, require_vision: bool, prefer: str = "") -> list[_Runtime]:
        candidates = [
            item
            for item in self._items
            if not item.disabled and (not require_vision or item.cfg.supports_vision)
        ]
        if prefer:
            preferred = [item for item in candidates if item.cfg.name == prefer]
            candidates = preferred + [item for item in candidates if item.cfg.name != prefer]
        now = time.time()
        ready = [item for item in candidates if item.cooldown_until <= now]
        cooling = sorted(
            (item for item in candidates if item.cooldown_until > now),
            key=lambda item: item.cooldown_until,
        )
        ready.sort(key=lambda item: (item.cfg.priority, item.failures, -item.successes))
        return ready + cooling

    def _mark_failure(
        self,
        runtime: _Runtime,
        message: str,
        cooldown: float | None = None,
        status: int = 0,
    ) -> None:
        runtime.failures += 1
        runtime.last_error = message
        runtime.last_status = status
        if cooldown is None:
            cooldown = min(COOLDOWN_UNKNOWN * (2 ** (runtime.failures - 1)), 900.0)
        runtime.cooldown_until = time.time() + cooldown
        logger.warning(
            "مزوّد %s فشل (%s) — هيتوقف %d ثانية",
            runtime.cfg.name,
            message,
            int(cooldown),
        )

    def _mark_success(self, runtime: _Runtime, latency_ms: int) -> None:
        runtime.failures = 0
        runtime.cooldown_until = 0.0
        runtime.successes += 1
        runtime.last_error = ""
        runtime.last_status = 200
        runtime.last_latency_ms = latency_ms
        runtime.last_used_at = time.time()

    # ───────────── الطلب ─────────────

    async def chat(
        self,
        messages: list[dict],
        temperature: float | None = None,
        max_tokens: int | None = None,
        require_vision: bool = False,
        prefer: str = "",
        budget: float | None = None,
    ) -> str:
        order = self._ordered(require_vision, prefer)
        if not order:
            if require_vision:
                raise AIError("مفيش موديل بيقرا صور متاح حاليًا. جرّب تاني بعد شوية.")
            raise AIError("مفيش مزوّد ذكاء اصطناعي متاح حاليًا.")

        deadline = None if budget is None else time.monotonic() + float(budget)
        for runtime in order:
            cfg = runtime.cfg
            remaining = None if deadline is None else deadline - time.monotonic()
            if remaining is not None and remaining <= 2:
                break
            runtime.calls += 1
            payload: dict = {
                "model": cfg.model,
                "messages": messages,
                "temperature": cfg.temperature if temperature is None else temperature,
                "max_tokens": min(max_tokens or cfg.max_tokens, cfg.max_tokens),
                "stream": False,
            }
            for key, value in cfg.extra_body:
                payload.setdefault(key, value)

            started = time.monotonic()
            per_try = cfg.timeout_seconds if remaining is None else max(6.0, min(cfg.timeout_seconds, remaining))
            try:
                response = await asyncio.wait_for(
                    runtime.client.post("/chat/completions", json=payload), timeout=per_try
                )
            except (asyncio.TimeoutError, httpx.TimeoutException):
                self._mark_failure(runtime, "timeout", COOLDOWN_NETWORK)
                continue
            except httpx.HTTPError as exc:
                self._mark_failure(runtime, f"network ({type(exc).__name__})", COOLDOWN_NETWORK)
                continue

            status = response.status_code
            latency_ms = int((time.monotonic() - started) * 1000)

            if status in (401, 403):
                self._mark_failure(runtime, f"auth {status}", COOLDOWN_AUTH, status)
                continue
            if status == 402:
                self._mark_failure(runtime, "quota 402", COOLDOWN_QUOTA, status)
                continue
            if status == 404:
                self._mark_failure(runtime, "not found 404 (موديل أو مسار)", COOLDOWN_NOT_FOUND, status)
                continue
            if status == 429:
                wait = _retry_after_seconds(response) or COOLDOWN_RATE_LIMIT
                self._mark_failure(runtime, "rate limit 429", wait, status)
                continue
            if status >= 500:
                self._mark_failure(runtime, f"server {status}", COOLDOWN_SERVER, status)
                continue
            if status >= 400:
                self._mark_failure(runtime, f"bad request {status}", COOLDOWN_BAD_REQUEST, status)
                continue

            try:
                content = _extract_content(response.json())
            except (ValueError, KeyError, IndexError, TypeError):
                self._mark_failure(runtime, "bad response", COOLDOWN_SERVER, status)
                continue

            self._mark_success(runtime, latency_ms)
            logger.info("رد من %s في %dms", cfg.name, latency_ms)
            return content

        raise AIError("كل مزوّدين الذكاء الاصطناعي مشغولين أو رجعوا خطأ. استنى دقيقة وجرّب تاني.")

    # ───────────── تحكم ─────────────

    def fail_provider(self, name: str) -> bool:
        """تعطيل مؤقت يدوي من لوحة الأدمن (cooldown 15 دقيقة)."""
        for item in self._items:
            if item.cfg.name == name:
                item.last_error = "disabled by admin"
                item.cooldown_until = time.time() + 900.0
                return True
        return False

    def reset_provider(self, name: str) -> bool:
        """إعادة تفعيل مزوّد فورًا وتصفير عدّاد فشله (من لوحة الأدمن)."""
        for item in self._items:
            if item.cfg.name == name:
                item.cooldown_until = 0.0
                item.failures = 0
                item.last_error = ""
                item.disabled = False
                return True
        return False

    def status(self) -> list[dict]:
        now = time.time()
        return [
            {
                "name": item.cfg.name,
                "label": item.cfg.display,
                "model": item.cfg.model,
                "base_url": item.cfg.base_url,
                "supports_vision": item.cfg.supports_vision,
                "keyless": item.cfg.keyless,
                "tier": item.cfg.tier,
                "priority": item.cfg.priority,
                "state": "cooldown" if item.cooldown_until > now else "ready",
                "cooldown_seconds": max(0, int(item.cooldown_until - now)),
                "failures": item.failures,
                "successes": item.successes,
                "calls": item.calls,
                "last_error": item.last_error,
                "last_status": item.last_status,
                "last_latency_ms": item.last_latency_ms,
                "last_used_at": item.last_used_at,
                "notes": item.cfg.notes,
            }
            for item in self._items
        ]

    async def self_test(self, prompt: str = "Reply with exactly: OK") -> list[dict]:
        """بيجرب كل مزوّد لوحده ويجمع النتيجة (للفحص قبل النشر وبعده)."""
        results: list[dict] = []
        for item in self._items:
            payload = {
                "model": item.cfg.model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 64,
                "stream": False,
            }
            for key, value in item.cfg.extra_body:
                payload.setdefault(key, value)
            started = time.monotonic()
            try:
                response = await item.client.post("/chat/completions", json=payload)
                latency = int((time.monotonic() - started) * 1000)
                ok = response.status_code == 200
                text = ""
                if ok:
                    try:
                        text = _extract_content(response.json())[:120]
                    except ValueError:
                        ok = False
                        text = "bad response"
                results.append(
                    {
                        "name": item.cfg.name,
                        "model": item.cfg.model,
                        "keyless": item.cfg.keyless,
                        "status": response.status_code,
                        "ok": ok,
                        "latency_ms": latency,
                        "text": text,
                    }
                )
            except Exception as exc:  # noqa: BLE001 - تقرير فحص بس
                results.append(
                    {
                        "name": item.cfg.name,
                        "model": item.cfg.model,
                        "keyless": item.cfg.keyless,
                        "status": 0,
                        "ok": False,
                        "latency_ms": int((time.monotonic() - started) * 1000),
                        "text": type(exc).__name__,
                    }
                )
        return results

    async def close(self) -> None:
        for item in self._items:
            await item.client.aclose()
