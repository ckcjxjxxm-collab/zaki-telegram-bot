"""التحقق من initData اللي بيبعته Telegram.WebApp.

المرجع: https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

DEFAULT_MAX_AGE = 24 * 60 * 60  # 24 ساعة


def validate_init_data(
    init_data: str,
    bot_token: str,
    max_age_seconds: int = DEFAULT_MAX_AGE,
) -> dict | None:
    """يرجع {"user": ..., "auth_date": ...} لو التوقيع سليم، وإلا None."""
    if not init_data or not bot_token:
        return None

    try:
        parsed = dict(parse_qsl(init_data, strict_parsing=True, keep_blank_values=True))
    except ValueError:
        return None

    received_hash = parsed.pop("hash", "")
    if not received_hash:
        return None

    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(parsed.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    calculated = hmac.new(
        secret_key, data_check_string.encode("utf-8"), hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(calculated, received_hash):
        return None

    try:
        auth_date = int(parsed.get("auth_date", "0"))
    except ValueError:
        return None

    if max_age_seconds > 0 and abs(time.time() - auth_date) > max_age_seconds:
        return None

    user: dict = {}
    if parsed.get("user"):
        try:
            user = json.loads(parsed["user"])
        except json.JSONDecodeError:
            return None
        if not isinstance(user, dict):
            return None

    return {"user": user, "auth_date": auth_date}


def admin_from_init_data(
    init_data: str,
    bot_token: str,
    admin_ids: tuple[int, ...] | list[int],
    max_age_seconds: int = DEFAULT_MAX_AGE,
) -> dict | None:
    """يرجع بيانات المستخدم لو initData موقّع صح وصاحبه ضمن الأدمنية، وإلا None."""
    validated = validate_init_data(init_data, bot_token, max_age_seconds)
    if not validated:
        return None
    user = validated.get("user") or {}
    user_id = user.get("id")
    if not isinstance(user_id, int) or user_id not in {int(x) for x in admin_ids}:
        return None
    return user


def admin_from_token(provided: str, expected: str) -> bool:
    """مقارنة آمنة ضد هجمات التوقيت لرمز لوحة الأدمن (ADMIN_PANEL_TOKEN)."""
    provided = (provided or "").strip()
    expected = (expected or "").strip()
    if not provided or not expected:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))
