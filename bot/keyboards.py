"""أزرار البوت (inline + WebApp)."""

from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    WebAppInfo,
)


def _rows_kb(rows: list[list[InlineKeyboardButton]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[row for row in rows if row])


def feedback_kb(feedback_id: int) -> InlineKeyboardMarkup:
    return _rows_kb(
        [
            [
                InlineKeyboardButton(text="👍 أعجبني", callback_data=f"fb:up:{feedback_id}"),
                InlineKeyboardButton(text="👎 لم يعجبني", callback_data=f"fb:down:{feedback_id}"),
            ]
        ]
    )


def preview_kb(url: str, https: bool) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(text="👁️ معاينة في المتصفح", url=url)]]
    if https:
        rows.append([InlineKeyboardButton(text="📱 فتح جوه تيليجرام", web_app=WebAppInfo(url=url))])
    return _rows_kb(rows)


def gate_kb(channel_url: str) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if channel_url:
        rows.append([InlineKeyboardButton(text="📢 اشترك في القناة", url=channel_url)])
    rows.append(
        [InlineKeyboardButton(text="✅ تحققت من الاشتراك", callback_data="gate:check")]
    )
    return _rows_kb(rows)


def invite_kb(share_url: str, mini_app_url: str = "") -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if share_url:
        rows.append(
            [InlineKeyboardButton(text="🎁 ادعُ صحابك واكسب رسايل", url=share_url)]
        )
    rows.append([InlineKeyboardButton(text="👥 إحالاتي", callback_data="ref:info")])
    if mini_app_url:
        rows.append(
            [
                InlineKeyboardButton(
                    text="📱 مركز التحكم", web_app=WebAppInfo(url=mini_app_url)
                )
            ]
        )
    return _rows_kb(rows)


def main_menu_kb(
    share_url: str, mini_app_url: str = "", admin_url: str = ""
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if mini_app_url:
        rows.append(
            [
                InlineKeyboardButton(
                    text="📱 افتح تطبيق ذكي", web_app=WebAppInfo(url=mini_app_url)
                )
            ]
        )
    if admin_url:
        rows.append(
            [
                InlineKeyboardButton(
                    text="🛠️ لوحة الأدمن", web_app=WebAppInfo(url=admin_url)
                )
            ]
        )
    if share_url:
        rows.append(
            [InlineKeyboardButton(text="🎁 ادعُ صحابك (+رسايل مجانية)", url=share_url)]
        )
    return _rows_kb(rows)


def admin_kb(url: str, https: bool) -> InlineKeyboardMarkup:
    if https:
        return _rows_kb(
            [
                [InlineKeyboardButton(text="🛠️ افتح لوحة الأدمن", web_app=WebAppInfo(url=url))],
                [InlineKeyboardButton(text="🌐 فتح في المتصفح", url=url)],
            ]
        )
    return _rows_kb([[InlineKeyboardButton(text="🛠️ لوحة الأدمن", url=url)]])
