"""ANSI 颜色：Linux/macOS 与 Windows 统一入口。

启用条件（全部满足才上色）：stdout 是 tty、未设 NO_COLOR / TERM=dumb、
未传 --no-color、且 Windows 上已成功打开 VT 处理。
渲染前用 `enable()/disable()` 切换；宽度计算会自动忽略转义序列。
"""
import os
import sys

_ANSI = {
    'reset': '\033[0m',
    'bold': '\033[1m',
    'dim': '\033[2m',
    'red': '\033[31m',
    'green': '\033[32m',
    'yellow': '\033[33m',
    'blue': '\033[34m',
    'magenta': '\033[35m',
    'cyan': '\033[36m',
    'white': '\033[37m',
    'grey': '\033[90m',
    'bred': '\033[91m',
    'bgreen': '\033[92m',
    'byellow': '\033[93m',
    'bcyan': '\033[96m',
}

_state = {'on': False}


def enabled() -> bool:
    return _state['on']


def enable() -> None:
    _state['on'] = True


def disable() -> None:
    _state['on'] = False


def detect(no_color_flag: bool = False, stream=None) -> bool:
    """按环境判断是否该上色；返回是否启用并同步内部状态。"""
    stream = stream or sys.stdout
    if no_color_flag or os.environ.get('NO_COLOR'):
        disable()
        return False
    if os.environ.get('TERM') == 'dumb':
        disable()
        return False
    if not getattr(stream, 'isatty', lambda: False)():
        disable()
        return False
    if os.name == 'nt':
        try:
            from .tty import ENABLED
            if not ENABLED.get('vt'):
                disable()
                return False
        except Exception:
            disable()
            return False
    enable()
    return True


def paint(text: str, *names: str) -> str:
    if not _state['on'] or not names:
        return text
    prefix = ''.join(_ANSI[n] for n in names if n in _ANSI)
    return f'{prefix}{text}{_ANSI["reset"]}' if prefix else text
