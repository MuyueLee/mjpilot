"""agents.waits — 听口质量分档 + 牌型方向健康度（只看自己手牌与已见牌）。

口径：`design/16-电脑玩家策略规则.md` §7。用户的排序很明确：
**先把自己能掌控的牌算准（听口质量 / 剩余进张），再去猜对手。**

三件事：

1. `classify(waits)` —— 把「听几张」变成五档：`dead / thin / normal / good / wide`，
   带一个 0–1.3 的 `quality` 倍率，进 `Gain` 时直接乘；
2. `direction_health(...)` —— 牌型方向还剩多少「活牌」：清一色要的那门如果被人打光了、
   或自己手里已经没有可用的进张，就该**放弃大牌方向、转保听**；
3. `ukeire_quality(...)` —— 进听质量（差一张就听时，摸到哪些牌能落到好形听口）。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..core.tiles import TILE_TYPES, rank, suit

#: 档位 → quality 倍率（进 Gain）
TIER_QUALITY: dict[str, float] = {
    'dead': 0.0,
    'thin': 0.75,      # 只剩 1–2 张 / 单钓
    'normal': 1.0,     # 3–5 张
    'good': 1.12,      # 6–8 张
    'wide': 1.28,      # ≥9 张或多面听
}


@dataclass(frozen=True)
class WaitQuality:
    tier: str
    kinds: int
    live: int
    quality: float = 1.0

    @property
    def dead(self) -> bool:
        return self.tier == 'dead'


def classify(waits: dict[int, int]) -> WaitQuality:
    """把听口表分档。`waits` 是 `{牌id: 剩余张数}`（已扣河/明牌/手牌）。"""
    waits = {int(t): int(n) for t, n in (waits or {}).items() if int(n) > 0}
    kinds = len(waits)
    live = sum(waits.values())
    if live <= 0:
        return WaitQuality('dead', kinds, 0, TIER_QUALITY['dead'])
    if kinds == 1 and live <= 2:
        tier = 'thin'
    elif live <= 5:
        tier = 'normal'
    elif kinds >= 2 and live >= 8:
        tier = 'wide'
    elif live >= 6:
        tier = 'good'
    else:
        tier = 'normal'
    return WaitQuality(tier, kinds, live, TIER_QUALITY[tier])


@dataclass(frozen=True)
class DirectionHealth:
    """牌型方向的「活牌健康度」：1 = 方向还很活，0 = 基本打光。"""

    best: str = ''                  # '清一色' / '大对子' / '七对' / ''
    health: float = 1.0

    @property
    def should_abandon(self) -> bool:
        return self.health < 0.35


def direction_health(counts: list[int], melds, void: int | None,
                     remaining: list[int] | None = None) -> DirectionHealth:
    """该不该放弃「做大牌」方向。

    清一色方向的活牌 = 该门尚未见光的张数；大对子/七对方向 = 还能凑成对子的牌种数。
    低于 0.35 视为「这个方向基本做死了」，调用方应把番潜力折掉、退回保听。
    """
    suits = [s for s in range(3) if s != void
             and any(counts[s * 9 + i] for i in range(9))]
    pairs = sum(1 for t in range(TILE_TYPES)
                if (void is None or suit(t) != void) and counts[t] >= 2)
    if remaining is None:
        remaining = [4] * TILE_TYPES

    best = ''
    health = 1.0
    if len(suits) == 1:
        s = suits[0]
        live = sum(remaining[t] for t in range(s * 9, s * 9 + 9)
                   if remaining[t] > 0 and counts[t] > 0)
        spread = sum(1 for t in range(s * 9, s * 9 + 9) if counts[t] > 0)
        h = min(1.0, live / 10.0) * (0.6 + 0.4 * min(1.0, spread / 5.0))
        if h >= 0.35 or health >= 1.0:
            best, health = '清一色', min(health, h) if best else h
    if pairs >= 3 and len(melds) <= 1:
        pair_live = sum(1 for t in range(TILE_TYPES)
                        if (void is None or suit(t) != void)
                        and 0 < counts[t] < 4 and remaining[t] > 0)
        h = min(1.0, pair_live / 5.0)
        if h < health or not best:
            best, health = '大对子', h
    if pairs >= 4 and not melds:
        h = min(1.0, pairs / 5.0)
        best, health = '七对', h
    return DirectionHealth(best, max(0.0, min(1.0, health)))


def classify_ucc(waits: dict[int, int]) -> float:
    """兼容别名：听口 quality 倍率。"""
    return classify(waits).quality
