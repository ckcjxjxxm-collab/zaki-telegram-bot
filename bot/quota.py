"""نظام النقاط: تكلفة كل عملية بالرسائل/النقاط."""

from __future__ import annotations

from dataclasses import dataclass

ACTIONS = ("chat", "vision", "file", "app", "bot", "image")


@dataclass(frozen=True)
class Costs:
    chat: int = 1      # سؤال نصي
    vision: int = 2    # تحليل صورة
    file: int = 2      # تحليل ملف
    app: int = 4       # بناء ميني أب
    bot: int = 4       # بناء بوت
    image: int = 2     # توليد صورة


def cost_for(costs: Costs, action: str) -> int:
    if action not in ACTIONS:
        raise ValueError(f"action غير معروف: {action}")
    return max(0, int(getattr(costs, action)))


def can_afford(credits: int, cost: int) -> bool:
    return credits >= cost


def after_spend(credits: int, cost: int) -> int:
    return credits - cost if credits >= cost else credits


def costs_dict(costs: Costs) -> dict:
    return {action: cost_for(costs, action) for action in ACTIONS}
