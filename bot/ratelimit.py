"""حدود استخدام بسيطة لكل مستخدم (في الذاكرة)."""

from __future__ import annotations

import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, per_minute: int, per_day: int) -> None:
        self.per_minute = max(1, per_minute)
        self.per_day = max(1, per_day)
        self._hits: dict[int, deque[float]] = defaultdict(deque)

    def check(self, user_id: int) -> tuple[bool, str]:
        """(مسموح؟، سبب الرفض)."""
        now = time.time()
        hits = self._hits[user_id]

        while hits and now - hits[0] > 86400:
            hits.popleft()

        if len(hits) >= self.per_day:
            return False, "وصلت للحد اليومي للاستخدام. جرّب تاني بكرة."

        last_minute = sum(1 for stamp in hits if now - stamp < 60)
        if last_minute >= self.per_minute:
            return False, f"استنى شوية — الحد {self.per_minute} طلبات في الدقيقة."

        hits.append(now)
        return True, ""
