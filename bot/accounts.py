"""قواعد الحساب: النقاط، الدعوات، بوابة الاشتراك في القناة — دوال نقية (stdlib فقط)."""

from __future__ import annotations

import re
from urllib.parse import quote

# حالات عضو القناة المقبولة في Bot API (getChatMember)
MEMBER_STATUSES = {"member", "administrator", "creator"}

ACTION_NAMES = {
    "chat": "💬 محادثة / سؤال",
    "vision": "🖼️ قراءة صورة",
    "file": "📄 قراءة ملف / APK / PDF",
    "app": "📱 بناء ميني أب",
    "bot": "🤖 بناء بوت",
}

_REF_PATTERN = re.compile(r"^ref[_-]?(\d{3,})$")


def parse_referral_payload(payload: str | None) -> int | None:
    """يستخرج رقم الداعي من deep-link زي ref_123456 أو ref123456."""
    if not payload:
        return None
    match = _REF_PATTERN.match(str(payload).strip())
    if not match:
        return None
    return int(match.group(1))


def referral_link(bot_username: str, user_id: int) -> str:
    """لينك الدعوة: https://t.me/<bot>?start=ref_<id> (فاضي لو اسم البوت مش معروف)."""
    name = (bot_username or "").strip().lstrip("@")
    if not name:
        return ""
    return f"https://t.me/{name}?start=ref_{int(user_id)}"


def share_url(link: str, text: str) -> str:
    """لينك مشاركة تيليجرام الجاهز."""
    return f"https://t.me/share/url?url={quote(link or '', safe='')}&text={quote(text or '', safe='')}"


def referral_share_text(reward: int) -> str:
    return (
        "🎁 جرّب بوت «ذكي» للذكاء الاصطناعي — بيجاوبك ويبني لك تطبيقات وبوتات وملفات "
        f"وبيفهم الصور! وكل صاحب يدعوك تكسبوا رسايل مجانية. +{int(reward)} رسالة لكل إحالة."
    )


def channel_member_ok(status) -> bool:
    """يقبل enum أو نص: member / administrator / creator."""
    value = getattr(status, "value", status)
    return str(value or "").strip().lower() in MEMBER_STATUSES


def channel_url(channel: str) -> str:
    """يحوّل @username للينك تيليجرام، ويرجع فاضي لو القناة برقم ID خاص."""
    value = (channel or "").strip()
    if value.startswith("@"):
        return f"https://t.me/{value[1:]}"
    if value.startswith("https://t.me/") or value.startswith("http://t.me/"):
        return value
    return ""


def can_afford(credits: int, cost: int) -> bool:
    return int(credits) >= int(cost)


def low_credits_note(credits: int, reward: int) -> str:
    """تنبيه قصير لما الرصيد يقرب يخلص."""
    if credits <= 0:
        return ""
    if credits <= 2:
        return f"🔋 فاضل لك {credits} رسالة بس. ادعُ صحابك بـ /invite وكل صاحب +{int(reward)} رسالة."
    return ""
