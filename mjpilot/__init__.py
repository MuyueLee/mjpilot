"""mjpilot — 命令行四川麻将（单机 / 联网）。"""
__version__ = "0.7.0"

# 默认时钟在包初始化时注入；core 本身不 import time。
from .core.clock import set_default_clock as _set_default_clock
from .platform.clock import SystemClock as _SystemClock
_set_default_clock(_SystemClock())
