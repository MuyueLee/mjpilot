"""终端初始化：Windows 控制台 UTF-8 + ANSI VT；其它平台直接返回。

Windows 的 cmd/PowerShell 默认代码页 936（GBK），中文会变问号；旧版 conhost
默认不解析 ANSI 转义。这里两件事都处理掉，失败时静默降级（不外抛）。
"""
import os
import sys

ENABLED = {'utf8': False, 'vt': False, 'tty': False}

_STD_OUTPUT_HANDLE = -11
_ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
_ENABLE_PROCESSED_OUTPUT = 0x0001


def is_windows() -> bool:
    return os.name == 'nt'


def enable_utf8() -> bool:
    """把 stdout/stderr 切到 UTF-8，并尽量改控制台代码页。"""
    ok = False
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')  # 3.7+
            ok = True
        except Exception:
            pass
    if is_windows():
        try:
            import ctypes
            if ctypes.windll.kernel32.SetConsoleOutputCP(65001):
                ok = True
            if ctypes.windll.kernel32.SetConsoleCP(65001):
                ok = True
        except Exception:
            pass
    ENABLED['utf8'] = ok
    return ok


def enable_vt() -> bool:
    """打开 Windows 控制台的虚拟终端序列（ANSI 颜色/光标）。"""
    if not is_windows():
        ENABLED['vt'] = True
        return True
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(_STD_OUTPUT_HANDLE)
        mode = wintypes.DWORD()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        new_mode = mode.value | _ENABLE_VIRTUAL_TERMINAL_PROCESSING | _ENABLE_PROCESSED_OUTPUT
        if not kernel32.SetConsoleMode(handle, new_mode):
            return False
        ENABLED['vt'] = True
        return True
    except Exception:
        return False


def init_console() -> dict:
    """入口统一调用；返回各能力是否可用，便于 --diag 打印。"""
    ENABLED['tty'] = bool(getattr(sys.stdout, 'isatty', lambda: False)())
    enable_utf8()
    if is_windows():
        enable_vt()
    return dict(ENABLED)


def describe() -> str:
    import shutil
    size = shutil.get_terminal_size((120, 30))
    return (f"平台 {sys.platform} · {size.columns}x{size.lines} · "
            f"UTF-8 {'on' if ENABLED['utf8'] else 'off'} · "
            f"VT {'on' if ENABLED['vt'] else 'off'} · "
            f"TTY {'on' if ENABLED['tty'] else 'off'}")
