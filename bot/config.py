"""قراءة الإعدادات من متغيرات البيئة / ملف .env."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from .quota import Costs

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _webhook_secret(public_url: str) -> str:
    """سر الويبهوك: من البيئة، أو مولّد تلقائيًا (نفس القيمة بتتسجل عند التشغيل)."""
    value = os.getenv("WEBHOOK_SECRET", "").strip()
    if value:
        return value
    return secrets.token_hex(32) if public_url else ""


def _require(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(
            f"المتغير {name} مش موجود. انسخ .env.example لـ .env واملأ القيم."
        )
    return value


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)) or default)
    except ValueError:
        return default


@dataclass(frozen=True)
class Config:
    bot_token: str
    bot_username: str
    ai_api_key: str
    ai_base_url: str
    ai_model: str
    ai_max_tokens: int
    ai_supports_vision: bool
    providers_file: Path
    public_url: str
    mode: str
    host: str
    port: int
    webhook_path: str
    webhook_secret: str
    admin_ids: tuple[int, ...]
    admin_panel_token: str
    db_path: Path
    workspace_dir: Path
    rate_per_min: int
    rate_per_day: int
    max_history: int
    welcome_credits: int
    referral_credits: int
    costs: Costs
    required_channel: str
    required_channel_url: str
    max_file_mb: int
    keepalive_minutes: int
    db_url: str = ""
    db_auth_token: str = ""

    @property
    def webhook_url(self) -> str:
        return f"{self.public_url}{self.webhook_path}"

    @property
    def mini_app_url(self) -> str:
        return f"{self.public_url}/app/"

    @property
    def mini_dir(self) -> Path:
        return BASE_DIR / "mini"

    @property
    def admin_dir(self) -> Path:
        return BASE_DIR / "admin_ui"


def load_config() -> Config:
    admin_raw = os.getenv("ADMIN_IDS", "")
    admin_ids = tuple(
        int(part) for part in admin_raw.replace(" ", "").split(",") if part.isdigit()
    )
    webhook_path = os.getenv("WEBHOOK_PATH", "/tg/webhook").strip() or "/tg/webhook"
    if not webhook_path.startswith("/"):
        webhook_path = "/" + webhook_path

    costs = Costs(
        chat=max(0, _int_env("COST_CHAT", 1)),
        vision=max(0, _int_env("COST_VISION", 2)),
        file=max(0, _int_env("COST_FILE", 2)),
        app=max(0, _int_env("COST_APP", 4)),
        bot=max(0, _int_env("COST_BOT", 4)),
    )

    public_url = os.getenv("PUBLIC_URL", "").strip().rstrip("/")
    mode = os.getenv("MODE", "").strip().lower()
    if mode not in ("webhook", "polling"):
        mode = "webhook" if public_url else "polling"
    if mode == "webhook" and not public_url:
        raise SystemExit("وضع webhook محتاج PUBLIC_URL (دومين https). أو خلي MODE=polling.")

    return Config(
        bot_token=_require("BOT_TOKEN"),
        bot_username=os.getenv("BOT_USERNAME", "").strip().lstrip("@"),
        ai_api_key=os.getenv("AI_API_KEY", "").strip(),
        ai_base_url=os.getenv("AI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/"),
        ai_model=os.getenv("AI_MODEL", "gpt-4o-mini").strip(),
        ai_max_tokens=_int_env("AI_MAX_TOKENS", 4096),
        ai_supports_vision=os.getenv("AI_SUPPORTS_VISION", "0").strip().lower()
        in ("1", "true", "yes", "on"),
        providers_file=BASE_DIR / os.getenv("PROVIDERS_FILE", "providers.json"),
        public_url=public_url,
        mode=mode,
        host=os.getenv("HOST", "0.0.0.0"),
        port=_int_env("PORT", 8080),
        webhook_path=webhook_path,
        webhook_secret=_webhook_secret(public_url),
        admin_ids=admin_ids,
        admin_panel_token=os.getenv("ADMIN_PANEL_TOKEN", "").strip(),
        db_path=BASE_DIR / os.getenv("DB_PATH", "data/app.db"),
        workspace_dir=BASE_DIR / os.getenv("WORKSPACE_DIR", "workspace"),
        rate_per_min=_int_env("RATE_LIMIT_PER_MIN", 8),
        rate_per_day=_int_env("RATE_LIMIT_PER_DAY", 150),
        max_history=_int_env("MAX_HISTORY", 12),
        welcome_credits=_int_env("WELCOME_CREDITS", 10),
        referral_credits=_int_env("REFERRAL_CREDITS", 20),
        costs=costs,
        required_channel=os.getenv("REQUIRED_CHANNEL", "").strip(),
        required_channel_url=os.getenv("REQUIRED_CHANNEL_URL", "").strip(),
        max_file_mb=max(1, _int_env("MAX_FILE_MB", 15)),
        keepalive_minutes=max(0, _int_env("KEEPALIVE_MINUTES", 0)),
        db_url=os.getenv("DB_URL", "").strip(),
        db_auth_token=os.getenv("DB_AUTH_TOKEN", "").strip(),
    )
