"""进程级系统时钟（平台适配层）。"""
from __future__ import annotations

import time


class SystemClock:
    """与旧代码 `time.monotonic()` 等价的时钟。"""

    def now(self) -> float:
        return time.monotonic()
