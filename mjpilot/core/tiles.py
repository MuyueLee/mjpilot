"""牌编码：27 位计数数组与牌面文本互转。

口径：v7 §6.3.1、design/02-规则内核.md §1、design/11-模块接口.md core.tiles。
花色索引固定 0=条 / 1=筒 / 2=万，牌 id = suit*9 + rank-1（0..26）。
展示用中文名 `1条` 与 ASCII 代号 `1T`；输入同时接受后缀 ti/to/w 与 s/p/m。
"""

from __future__ import annotations

import re

TILE_TYPES = 27
SUIT_CN = '条筒万'
SUIT_KEY = 'T/G/W'   # 展示用常量
SUIT_LETTER = 'TGW'  # 按花色索引的代号字母
MAX_COPIES = 4

# 后缀 -> 花色：ti=条、to=筒、w=万；s=条、p=筒、m=万；另收单字母 T/G/W。
_SUFFIX_SUIT = {
    'ti': 0, 's': 0, 't': 0,
    'to': 1, 'p': 1, 'g': 1,
    'w': 2, 'm': 2,
}
# 一条牌面 = 数字串 + 后缀；'123m' 这类紧凑式逐个数字展开。
_TOKEN_RE = re.compile(r'(\d+)(ti|to|[mpswgt])', re.IGNORECASE)
_SEP_RE = re.compile(r'[\s/]+')


def _check_tile(t: int) -> int:
    """校验 id 在 0..26，返回原值。"""
    if not isinstance(t, int) or not 0 <= t < TILE_TYPES:
        raise ValueError(f'牌 id 越界: {t!r}')
    return t


def _counts_of(counts) -> list[int]:
    """校验并复制 27 位非负整数计数。"""
    try:
        c = list(counts)
    except TypeError:
        raise ValueError(f'计数必须是 27 个整数: {counts!r}') from None
    if len(c) != TILE_TYPES:
        raise ValueError(f'计数长度应为 {TILE_TYPES}，实际 {len(c)}')
    for t, n in enumerate(c):
        if not isinstance(n, int) or isinstance(n, bool) or n < 0:
            raise ValueError(f'{t} 号牌计数非法: {n!r}')
    return c


def tid(suit: int, rank: int) -> int:
    """花色 + 点数 -> id（suit*9 + rank-1）。"""
    if not isinstance(suit, int) or isinstance(suit, bool) or not 0 <= suit < 3:
        raise ValueError(f'花色越界: {suit!r}')
    if not isinstance(rank, int) or isinstance(rank, bool) or not 1 <= rank <= 9:
        raise ValueError(f'点数越界: {rank!r}')
    return suit * 9 + rank - 1


def suit(t: int) -> int:
    """id -> 花色（0=条 / 1=筒 / 2=万）。"""
    return _check_tile(t) // 9


def rank(t: int) -> int:
    """id -> 点数（1..9）。"""
    return _check_tile(t) % 9 + 1


def tname(t: int) -> str:
    """id -> 中文牌名，如 '1条'。"""
    return f'{rank(t)}{SUIT_CN[suit(t)]}'


def deftcode(t: int) -> str:
    """id -> ASCII 代号，如 '1T'。"""
    return f'{rank(t)}{SUIT_LETTER[suit(t)]}'


tcode = deftcode  # 规范名；deftcode 为历史拼写保留


def _parse_token(tok: str, counts: list[int]) -> None:
    """解析一个不含分隔符的牌面串，累加到 counts；超 4 张或含非法字符即抛错。"""
    pos = 0
    for m in _TOKEN_RE.finditer(tok):
        if m.start() != pos:
            raise ValueError(f'非法牌面: {tok!r}')
        s = _SUFFIX_SUIT[m.group(2).lower()]
        for ch in m.group(1):
            n = int(ch)
            if not 1 <= n <= 9:
                raise ValueError(f'点数越界: {tok!r}')
            t = tid(s, n)
            counts[t] += 1
            if counts[t] > MAX_COPIES:
                raise ValueError(f'{tname(t)} 超过 {MAX_COPIES} 张')
        pos = m.end()
    if pos != len(tok):
        raise ValueError(f'非法牌面: {tok!r}')


def parse(text: str) -> list[int]:
    """牌面文本 -> 27 位计数。

    支持空格分隔的长后缀（'1ti 2to 3w'）、紧凑式（'123m/456p'）与 dump 输出（'1T2T3T5G'）。
    空串返回全零；非法字符、点数越界、同牌超 4 张均抛 ValueError。
    """
    if not isinstance(text, str):
        raise ValueError(f'牌面必须是字符串: {text!r}')
    out = [0] * TILE_TYPES
    for tok in _SEP_RE.split(text.strip()):
        if tok:
            _parse_token(tok, out)
    return out


def dump(counts: list[int]) -> str:
    """27 位计数 -> 代号串，顺序固定 条1-9 → 筒1-9 → 万1-9。"""
    c = _counts_of(counts)
    return ''.join(deftcode(t) * c[t] for t in range(TILE_TYPES))


def sort_tiles(counts: list[int]) -> list[int]:
    """计数 -> 升序 id 列表（条→筒→万，点数升序）。"""
    c = _counts_of(counts)
    return [t for t in range(TILE_TYPES) for _ in range(c[t])]


def counts_from(ids) -> list[int]:
    """id 序列 -> 27 位计数。"""
    try:
        seq = list(ids)
    except TypeError:
        raise ValueError(f'牌 id 序列不可迭代: {ids!r}') from None
    out = [0] * TILE_TYPES
    for t in seq:
        out[_check_tile(t)] += 1
    return out


def total(counts: list[int]) -> int:
    """计数总张数。"""
    return sum(_counts_of(counts))
