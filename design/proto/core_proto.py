#!/usr/bin/env python3
"""内核原型：27 位编码 / analyze_hu / 张数校验 / 封顶 —— 验证 02-规则内核.md 的可行性。
跑: python3 core_proto.py
"""
from dataclasses import dataclass, field
from itertools import combinations

TILE_TYPES = 27
SUIT_CN = '条筒万'

def tid(suit, rank): return suit * 9 + rank - 1
def suit(t): return t // 9
def rank(t): return t % 9 + 1
def tname(t): return f'{rank(t)}{SUIT_CN[suit(t)]}'

def parse(s):
    """'1ti 2to 3w' 或 '123m/456p' 紧凑式 -> 27 计数"""
    out = [0] * TILE_TYPES
    for tok in s.split():
        if tok[-2:] in ('ti', 'to'):
            n, sfx = int(tok[:-2]), tok[-2:]
            out[tid(0 if sfx == 'ti' else 1, n)] += 1
        elif tok[-1] == 'w':
            out[tid(2, int(tok[:-1]))] += 1
        else:
            raise ValueError(tok)
    return out

@dataclass
class Meld:
    kind: str          # pung | kong_direct | kong_add | kong_an
    tile: int

@dataclass
class HuResult:
    ok: bool = False
    types: list = field(default_factory=list)
    fan: int = 0
    roots: int = 0
    capped: int = 0
    err: str = ''

PATTERN_FAN = {'十八罗汉': 3, '金钩钓': 1, '清龙七对': 3, '龙七对': 3, '清七对': 3,
               '七对': 2, '清大对': 3, '大对子': 1, '清一色': 2, '平胡': 0}
ORDER = ['十八罗汉', '金钩钓', '清龙七对', '龙七对', '清七对', '七对', '清大对', '大对子', '清一色', '平胡']

def size_check(hand, melds):
    f = len(melds)
    need = 14 - 3 * f
    if sum(hand) != need:
        return f'手牌部分 {sum(hand)} 张，应为 {need} 张（{f} 个固定搭）'
    for m in melds:
        if hand[m.tile] + (3 if m.kind == 'pung' else 4) > 4:
            return f'{tname(m.tile)} 超出 4 张'
    return ''

def void_check(hand, melds, void):
    if any(hand[tid(void, r)] for r in range(1, 10)):
        return '手牌含定缺花色'
    if any(suit(m.tile) == void for m in melds):
        return '固定搭含定缺花色'
    return ''

def standard(c, need, pair_i=None):
    if need == 0:
        return all(x == 0 for x in c)
    i = next((k for k, x in enumerate(c) if x), None)
    if i is None:
        return False
    if c[i] >= 3:
        c[i] -= 3
        if standard(c, need - 1): c[i] += 3; return True
        c[i] += 3
    if rank(i) <= 7 and c[i+1] and c[i+2] and suit(i+1) == suit(i) == suit(i+2):
        for k in (i, i+1, i+2): c[k] -= 1
        if standard(c, need - 1):
            for k in (i, i+1, i+2): c[k] += 1
            return True
        for k in (i, i+1, i+2): c[k] += 1
    return False

def analyze_hu(hand, melds, void, new_tile=None, flags=()):
    r = HuResult()
    h = list(hand)
    if new_tile is not None:
        if h[new_tile] >= 4: r.err = '同牌已 4 张'; return r
        h[new_tile] += 1
    err = size_check(h, melds) or void_check(h, melds, void)
    if err: r.err = err; return r

    f = len(melds)
    kong_n = sum(1 for m in melds if m.kind != 'pung')
    kinds = set()
    total = sum(h)

    if f == 4 and all(m.kind != 'pung' for m in melds) and total == 2 and any(x == 2 for x in h):
        kinds.add('十八罗汉')
    if f == 4 and total == 2 and any(x == 2 for x in h):
        kinds.add('金钩钓')

    if f == 0 and total == 14:
        pairs, quads, ok = 0, 0, True
        for x in h:
            if x == 0: continue
            if x == 2: pairs += 1
            elif x == 4: pairs += 2; quads += 1
            else: ok = False
        if ok and pairs == 7:
            one = sum(1 for r_ in range(3) if any(h[tid(r_, n)] for n in range(1, 10))) == 1
            kinds.add('清龙七对' if quads and one else '龙七对' if quads else '清七对' if one else '七对')

    need = 4 - f
    for p in range(TILE_TYPES):
        if h[p] >= 2:
            h[p] -= 2
            if standard(h, need):
                rest = [x for x in h]
                if f == 0:
                    one = len({suit(t) for t in range(TILE_TYPES) for _ in range(rest[t])}) == 1
                    triplet_only = all(x in (0, 3) for x in rest)
                    kinds.add('清大对' if one and triplet_only else '大对子' if triplet_only else '清一色' if one else '平胡')
                else:
                    kinds.add('平胡')
            h[p] += 2
            break

    if not kinds: return r
    best = max(kinds, key=lambda k: (PATTERN_FAN[k], -ORDER.index(k)))
    roots = kong_n + sum(1 for x in h if x == 4) + (1 if any(h[m.tile] == 1 for m in melds if m.kind == 'pung') else 0)
    fan = PATTERN_FAN[best] + roots + sum(1 for f_ in flags if f_ in ('杠上开花', '金钩钓', '海底捞月', '抢杠胡', '海底炮'))
    if best in ('龙七对', '清龙七对', '十八罗汉'): fan -= roots
    r.ok, r.types, r.roots, r.fan = True, [best], roots, fan
    r.capped = min(fan, 3)
    return r

def pay(capped, selfdraw, payers): return (2 ** capped) + (1 if selfdraw else 0), payers

if __name__ == '__main__':
    # v7 §2.6 示例：定缺万，14 张平胡
    hand = parse('1ti 2ti 3ti 5ti 7ti 8ti 9ti 1to 2to 3to 5ti 5ti 1ti 1ti')
    r = analyze_hu(hand, [], 2)
    print('示例1', r.ok, r.types, '番', r.fan, '封顶', r.capped)

    # 龙七对（4 张算两对）
    hand = parse('1w 1w 1w 1w 2w 2w 2w 2w 3ti 3ti 4ti 4ti 5ti 5ti')
    r = analyze_hu(hand, [], 1)
    print('龙七对', r.ok, r.types, '根', r.roots, '番', r.fan, '封顶', r.capped)

    # 1 碰 + 11 张手牌：张数合法、平胡成立
    h = parse('1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to')
    r = analyze_hu(h, [Meld('pung', tid(1, 5))], 2)
    print('1碰11张', r.ok, r.types, r.err)

    # 张数错误
    r = analyze_hu(parse('1ti 2ti 3ti'), [], 2)
    print('3张', r.ok, r.err)

    # 十八罗汉: 4 杠 + 对子
    h = parse('5ti 5ti')
    ms = [Meld('kong_an', tid(0, n)) for n in (1, 2, 3)] + [Meld('kong_direct', tid(1, 9))]
    r = analyze_hu(h, ms, 2)
    print('十八罗汉', r.ok, r.types, '封顶', r.capped)

    # 结算：自摸 3 番 = 8 + 1
    print('自摸3番收', pay(3, True, 3))
    print('点炮3番收', pay(3, False, 1))
