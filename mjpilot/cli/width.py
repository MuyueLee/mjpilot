"""显示宽度与换行工具（EAW 感知，ASCII 兜底）。"""
import re
import unicodedata

_ANSI_RE = re.compile(r'\033\[[0-9;]*[A-Za-z]')

def strip_ansi(s: str) -> str:
    """去掉 ANSI 转义序列，宽度计算与截断都以它为准。"""
    return _ANSI_RE.sub('', s)


def eaw(ch: str) -> int:
    return 2 if unicodedata.east_asian_width(ch) in ('W', 'F') else 1

def dwidth(s: str) -> int:
    return sum(eaw(c) for c in strip_ansi(s))

def pad(s: str, width: int) -> str:
    return s + ' ' * max(0, width - dwidth(s))

def wrap_items(items: list[str], width: int, item_w: int) -> list[str]:
    """按项宽换行，保证每行不超 width。"""
    lines, cur, curw = [], [], 0
    for it in items:
        if curw + item_w > width and cur:
            lines.append(''.join(cur)); cur, curw = [], 0
        cur.append(pad(it, item_w)); curw += item_w
    if cur: lines.append(''.join(cur))
    return lines


def fit(s: str, width: int, ellipsis: str = '…') -> str:
    """按显示宽度截断，超宽时末尾补省略号。"""
    if dwidth(s) <= width:
        return s
    had_ansi = strip_ansi(s) != s
    out, used = [], 0
    limit = width - dwidth(ellipsis)
    for ch in strip_ansi(s):
        w = eaw(ch)
        if used + w > limit:
            break
        out.append(ch)
        used += w
    text = ''.join(out) + ellipsis
    return text + '\033[0m' if had_ansi else text
