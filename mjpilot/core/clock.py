"""可注入时钟接口（核心层不直接依赖系统时间）。

核心对象（Game / RuleAI）接受 `clock`：默认由 `mjpilot` 包初始化时注入系统时钟；
测试/跨平台调用方可传入假时钟或原生时钟包装。允许 `.now()` 对象或可调用对象。
"""
from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class Clock(Protocol):
    def now(self) -> float:
        """返回单调递增的秒数。"""


_DEFAULT_CLOCK: Any = None


def set_default_clock(clock: Any) -> None:
    """设置进程级默认时钟；由 mjpilot/__init__.py 在包初始化时调用。"""
    global _DEFAULT_CLOCK
    _DEFAULT_CLOCK = clock


def default_clock() -> Any:
    if _DEFAULT_CLOCK is None:
        raise RuntimeError('mjpilot 默认时钟未初始化：请 import mjpilot 或显式传入 clock')
    return _DEFAULT_CLOCK


def read_clock(clock: Any) -> float:
    """统一读取 `.now()` 或可调用时钟；核心只用这个入口读取时间。"""
    now = getattr(clock, 'now', None)
    if callable(now):
        return float(now())
    return float(clock())
