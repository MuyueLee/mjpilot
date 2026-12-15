"""agents.opponents — 对手参考模型（只用公开信息）。

口径：`design/16-电脑玩家策略规则.md` §7。用户把优先级说得很清楚：
**对手分析因为信息缺失只能作参考**，要关注的是五件事：

1. 是否可能上听（`tenpai`）
2. 重点收什么花色（`suit_focus`）
3. 是否在做大牌 / 什么番型（`big_hand`）
4. 可能胡哪门（`wait_suits`）
5. 可能胡哪张、点炮风险（`wait_tiles` → `tile_risk`）

**只用可见信息**：`players[*]` 的副露/手牌数/缺门、`river_rows`（带座位归属的牌河）、
自己的手牌与全场已见张数。不读对手手牌、不读 `drawn`/`pending`。

每个量都带「参考」性质：`tenpai` 是概率不是判定，`wait_tiles` 是相对权重后归一化，
调用方拿它当 `Loss` 的输入，不要当「对手一定在等这张」。
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from ..core.tiles import TILE_TYPES, rank, suit
from .base import (meld_kind, meld_tile, opponents, player_river, seat_of,
                   visible_outside)


@dataclass
class OpponentRead:
    seat: int = -1
    tenpai: float = 0.0                          # 0–1：可能已经上听
    suit_focus: dict[int, float] = field(default_factory=dict)   # 花色 → 0–1
    big_hand: dict[str, float] = field(default_factory=dict)     # 番型 → 概率
    wait_suits: dict[int, float] = field(default_factory=dict)   # 花色 → 权重
    wait_tiles: dict[int, float] = field(default_factory=dict)   # 牌 → P(胡这张)
    payout: float = 2.0                          # 被胡时平均要付的分（2^番）
    wait_shapes: dict[str, float] = field(default_factory=dict)  # 听口形状：两面/嵌张/单钓/双碰
    loose: float = 0.5                           # 松紧：0 紧（只打安全牌）– 1 松（爱打中张/生张）
    source: str = ''                             # 该读的置信来源（调试用）

    @property
    def main_suit(self) -> int | None:
        if not self.suit_focus:
            return None
        return max(self.suit_focus, key=self.suit_focus.get)

    def likely_waits(self, k: int = 5) -> list[tuple[int, float]]:
        """最可能被胡的 k 张（给提示/复盘用）。"""
        return sorted(self.wait_tiles.items(), key=lambda kv: kv[1], reverse=True)[:k]


def _loop_info(view, seat: int):
    """从 view 里取某对手的 (副露, 手牌数, 缺门)。"""
    for p in (view.get('players') or []):
        if not isinstance(p, dict) or p.get('seat') != seat:
            continue
        melds = p.get('melds') or []
        hc = p.get('hand_count', 13)
        return melds, (hc if isinstance(hc, int) else 13), p.get('missing')
    return [], 13, None


def _suit_discards(view, seat: int) -> list[int]:
    return [int(t) for t in player_river(view, {'seat': seat}) if 0 <= int(t) < TILE_TYPES]


def read_one(view, ops_seat: int, *, me_seat: int | None = None,
             p_base: float = 0.02, p_meld: float = 0.05, p_hand: float = 0.01,
             p_round: float = 0.004, p_cap: float = 0.75,
             f_base: float = 0.8, f_meld: float = 0.3, f_suit: float = 0.3,
             loose_mid: float = 0.5, loose_fresh: float = 0.5, loose_pull: float = 0.4,
             remaining: list[int] | None = None) -> OpponentRead:
    """对某一个对手做一次阅读。所有参数由调用方（EV 常数表）传入。"""
    me_seat = seat_of(view) if me_seat is None else me_seat
    melds, hc, miss = _loop_info(view, ops_seat)
    discards = _suit_discards(view, ops_seat)
    try:
        rnd = int(view.get('cur_round') or 1)
    except (TypeError, ValueError):
        rnd = 1

    # ---- 1 可能上听：副露 + 手牌残数 + **按巡目加速的上听曲线**
    # 旧版是线性 p_round×巡目，前期偏乐观、后期偏保守；改成幂曲线的直觉是：
    # 前 4 巡几乎没人听，5–9 巡开始有人上听，10 巡以后快速攀升。
    curve = p_round * (max(1, rnd) ** 1.5)
    p = p_base + p_meld * len(melds) + p_hand * max(0, 13 - hc) + curve

    # 证据修正：副露 ≥2 组（已露两副以上，离胡很近）、后期仍打中张（在抢听/抢炮）
    if len(melds) >= 2:
        p += 0.08 * (len(melds) - 1)
    outside = Counter()
    for t in visible_outside(view):
        if 0 <= int(t) < TILE_TYPES:
            outside[int(t)] += 1
    loose_ = 0.5
    if discards:
        n = float(len(discards))
        mid = sum(1 for t in discards if 4 <= rank(t) <= 6) / n
        fresh = sum(1 for t in discards if outside.get(t, 0) <= 1) / n
        loose_ = (loose_mid * min(1.0, mid / 0.34) + loose_fresh * min(1.0, fresh / 0.50))
        loose_ = max(0.0, min(1.0, loose_))
    p *= max(0.1, 1.0 - loose_pull * loose_)
    tenpai = max(0.0, min(p_cap, p))

    # ---- 2 重点收什么花色：副露花色为主、弃牌分布为辅
    meld_tiles = [t for t in (meld_tile(m) for m in melds) if t is not None]
    disc_suit = [0, 0, 0]
    for t in discards:
        disc_suit[suit(t)] += 1
    focus = {}
    for s in range(3):
        w = 0.0
        if miss is not None and s == miss:
            focus[s] = 0.0
            continue
        w += 0.5 * sum(1 for t in meld_tiles if suit(t) == s)
        if meld_tiles and all(suit(t) == s for t in meld_tiles):
            w += 1.0
        # 某一门几乎没打过 → 可能在攒这一门
        total_disc = max(1, len(discards))
        w += 0.6 * (1.0 - disc_suit[s] / total_disc)
        focus[s] = max(0.0, min(1.0, w / 2.6))
    if sum(focus.values()) <= 0:
        focus = {0: 1 / 3, 1: 1 / 3, 2: 1 / 3}

    # ---- 3 是否在做大牌
    big: dict[str, float] = {}
    if meld_tiles:
        suits_ = {suit(t) for t in meld_tiles}
        kinds_ = {meld_kind(m) for m in melds}
        if len(suits_) == 1:
            big['清一色'] = 0.35 + 0.1 * min(3, len(melds))
        if kinds_ <= {'pung', 'kong_an', 'kong_add', 'kong_direct'}:
            big['大对子'] = 0.25 + 0.08 * min(4, len(melds))
    elif len(discards) >= 6:
        # 没副露、弃牌很多且花色分散 → 七对可能性（很弱的先验）
        distinct = len(set(discards))
        if distinct >= len(discards) - 1:
            big['七对'] = 0.15
    big = {k: max(0.0, min(1.0, v)) for k, v in big.items()}

    # ---- 4 可能胡哪门
    wait_suits = {s: focus.get(s, 0.0) for s in range(3)}
    total_ws = sum(wait_suits.values()) or 1.0
    wait_suits = {s: round(v / total_ws, 3) for s, v in wait_suits.items()}

    # ---- 5 可能胡哪张：牌型先验 × 花色关注 × 筋/现物/壁
    remaining = remaining if remaining is not None else [4] * TILE_TYPES
    wait_tiles: dict[int, float] = {}
    total = 0.0
    for t in range(TILE_TYPES):
        s = suit(t)
        if miss is not None and s == miss:
            continue
        if remaining[t] <= 0:
            continue
        if t in discards:                         # 现物：他自己打过，不会胡这张
            continue
        prior = 1.0 if 4 <= rank(t) <= 6 else (0.85 if rank(t) in (2, 8) else 0.7)
        prior *= 0.35 + 0.65 * wait_suits.get(s, 0.0)
        # 筋：他打过同花色 ±3 的牌 → 两张牌的风险下降
        if any(suit(d) == s and abs(rank(d) - rank(t)) == 3 for d in discards):
            prior *= 0.45
        # 壁：这张牌已经见光 ≥3 → 只能单钓，风险再降
        if outside.get(t, 0) >= 3:
            prior *= 0.5
        wait_tiles[t] = prior
        total += prior
    if total > 0:
        # 期望听口种类按 1.6 估：单个牌的概率不会无限大，也允许同时听多张
        scale = tenpai * 1.6 / total
        for t in list(wait_tiles):
            wait_tiles[t] = round(min(1.0, wait_tiles[t] * scale), 4)

    # ---- 5b 听口形状推断（很粗，只当参考）：两面/嵌张/单钓/双碰
    top = sorted(wait_tiles.items(), key=lambda kv: kv[1], reverse=True)[:4]
    shapes: dict[str, float] = {}
    if top:
        best, second = top[0][0], (top[1][0] if len(top) > 1 else None)
        if second is not None and suit(second) == suit(best) and abs(rank(best) - rank(second)) == 1:
            shapes['两面'] = 0.6
        elif second is not None and suit(second) == suit(best) and abs(rank(best) - rank(second)) == 2:
            shapes['嵌张'] = 0.4
        if any(remaining[t] <= 1 for t, _ in top):
            shapes['单钓'] = 0.3
        if len(top) >= 2 and suit(top[0][0]) == suit(top[1][0]):
            shapes['双碰'] = 0.3

    # ---- 6 被胡时付多少：副露数 + 同花色副露 + 大牌加成
    suits_ = {suit(t) for t in meld_tiles}
    f = f_base
    if len(melds) >= 2:
        f += f_meld
        if len(suits_) == 1:
            f += f_suit
    f += 0.5 * max(big.values()) if big else 0.0
    f = max(1.0, min(3.0, f))
    return OpponentRead(seat=ops_seat, tenpai=round(tenpai, 4), suit_focus=focus,
                        big_hand=big, wait_suits=wait_suits, wait_tiles=wait_tiles,
                        payout=round(2 ** f, 3), wait_shapes=shapes,
                        loose=round(loose_, 3), source='river+melds+visible')


def read_all(view, **kw) -> list[OpponentRead]:
    """读取全部未胡对手（顺序同 `base.opponents`，便于与威胁度对齐）。"""
    me_seat = seat_of(view)
    out = []
    for p in opponents(view):
        seat = p.get('seat') if isinstance(p, dict) else getattr(p, 'seat', None)
        if isinstance(seat, int):
            out.append(read_one(view, seat, me_seat=me_seat, **kw))
    return out


def tile_risk(reads: list[OpponentRead], tile: int) -> tuple[float, float]:
    """`(Σ P(胡这张)×付款, 单家最大风险)`：点炮风险的直接读数。"""
    total = 0.0
    worst = 0.0
    for r in reads:
        pr = r.wait_tiles.get(tile, 0.0)
        if pr <= 0:
            continue
        value = pr * r.payout
        total += value
        worst = max(worst, value)
    # 一炮多响放大：多家同时胡时总额会更大，但单张被多家等的概率不高
    multi = 1.0 + 0.35 * max(0, sum(1 for r in reads if r.wait_tiles.get(tile, 0) > 0) - 1)
    return round(total * multi, 4), round(worst, 4)


__all__ = ['OpponentRead', 'read_one', 'read_all', 'tile_risk']
