"""agents.rule_ai — 三档规则 AI（easy / normal / hard）。

口径：design/05-AI.md §2 三档表、§6 性能预算；design/11-模块接口.md `agents.base`。

| 档 | 策略 | 预算 |
|---|---|---|
| easy | 只看向听数，随机扰动 10% | < 5ms |
| normal | 向听 → 有效进张数 → 中间张优先 → 危险度 | < 30ms |
| hard | normal + 对手威胁加权 + 听牌后选最大番听口 | < 120ms |

几条实现约定：

- **不偷看**：决策只读 `base.public_view()` 之后的字段；对手手牌既不在读取范围，
  也不在 sanitized view 里（design/05 §1）。
- **缺门最高优先**：任何档位都把缺门牌排在候选池最前，其它评分不参与（design/05 §2）。
- **有胡必胡**：`view['actions']` 含 `win` 直接胡，不做任何期望计算（v7 §1.3）。
- **碰/杠按牌效率**：碰后（以及杠后补张再打出）的向听数不比当前差才要，
  否则 `pass`。这一条与档位无关，属动作规则而非搜索策略。
- **「中间张」按 v7 §2.5 理解**：相同叫口数时优先听 4/5/6（好牌），而不是先把
  中张打出去——`rules_v7.md` 的排序口径是「总听口数降序，同数按是否好牌」。
- **权威判定来自 core.hu**：`waiting()` 用于听牌/胡张数，`analyze_hu()` 用于听口番数。
  两者缺席或抛错时只用本地向听估算（`_shanten`，AI 侧排序用，不替代内核判定）。
- **预算**：`decide()` 里开 deadline，循环内检查；超预算或任何异常都回落
  `_fallback()` 的「最简单规则」（缺门 → 少张 → 边张），保证托管不卡牌局
  （design/05 §4）。
"""

from __future__ import annotations

import logging
import random
from collections import Counter

from ..core.tiles import TILE_TYPES, rank, suit
from ..core.clock import default_clock, read_clock
from .styles import StyleSpec, resolve as resolve_style
from .waits import classify as classify_wait, direction_health
from .opponents import read_all as read_opponents, tile_risk
from .base import (
    ACTION_KINDS,
    Action,
    View,
    actions_of,
    claim_tile,
    hand_counts,
    make_action,
    meld_kind,
    meld_tile,
    melds_of,
    missing_of,
    opponents,
    player_river,
    public_view,
    river_attributed,
    river_tiles,
    seat_of,
    visible_outside,
    wall_left,
)

log = logging.getLogger('mjpilot.agents.rule_ai')

# ---------------------------------------------------------------- core.hu 接入
# 内核 hu.py 由另一条线落地（design/11 core.hu）。这里按签名引用：
#   analyze_hu(hand, melds, void, new_tile=None, flags=()) -> HuResult
#   waiting(hand, melds, void) -> dict[int, int]
# 模块缺席时保留同名桩位（调用即 NotImplementedError），测试可 patch 掉；
# 决策层对异常一律降级到本地估算，不反向实现内核判定。
try:  # pragma: no cover - 有 hu.py 时走这一支
    from ..core.hu import analyze_hu, remaining_waits, waiting
except Exception:  # pragma: no cover - 依赖尚未落地
    HU_BACKEND = False

    def analyze_hu(hand, melds, void, new_tile=None, flags=()):  # type: ignore[misc]
        raise NotImplementedError('core.hu.analyze_hu 尚未落地')

    def waiting(hand, melds, void):  # type: ignore[misc]
        raise NotImplementedError('core.hu.waiting 尚未落地')

    def remaining_waits(hand, melds, void, river=(), other_melds=()):  # type: ignore[misc]
        raise NotImplementedError('core.hu.remaining_waits 尚未落地')
else:
    HU_BACKEND = True

#: 档位 -> 决策预算（秒）。design/05 §2 / §6。
BUDGETS: dict[str, float] = {'easy': 0.005, 'normal': 0.030, 'hard': 0.120}
LEVELS: tuple[str, ...] = ('easy', 'normal', 'hard')

#: 默认风格模板：`efficiency`（v0.2.x 的牌效率排序），保证既有行为与测试不变。
#: 想要「少输多赢」的期望分打法时传 `style='rational'`（见 design/16 §3）。
DEFAULT_STYLE = 'efficiency'

#: 理性型（`kind='ev'`）的常数。标定脚本 `tools/calibrate_ev.py` 调的就是这一组。
EV_DEFAULTS: dict[str, float] = {
    'w_g': 1.00,        # 多赢权重
    'w_l': 0.80,        # 少输权重
    'nerve': 0.50,      # 胆量：越高越晚转防守、越敢杠
    'tol': 1,           # 向听容忍：允许为 EV 牺牲几向听（0 或 1）
    'kappa_g': 1.00,    # 未听牌 Gain 校准（完成概率 × 番潜力）
    'kappa_w': 1.20,    # 已听牌 Gain 校准（平均胡分）
    'kappa_u': 1.10,    # 有效进张宽度的计价
    'p_rob': 0.10,      # 贴杠被抢概率
    'selfdraw': 0.50,   # 自摸近似加成（分）
    'p_base': 0.02,     # 对手听牌概率的基线
    'p_meld': 0.05,     # 每组副露的增量
    'p_hand': 0.01,     # 每少一张手牌的增量
    'p_round': 0.004,   # 每巡的增量
    'f_base': 0.80,     # 对手被胡番估计的基数
    'f_meld': 0.30,     # 副露 ≥2 组时的加番
    'f_suit': 0.30,     # 副露同花色时的额外加番
    'pung_value': 0.60, # 碰的「提速」价值（少等一张、早一轮听牌）
    'p_base_cap': 0.75, # 听牌概率上限
    'sacrifice': 1.20,  # 退向听闸：Loss 至少低这么多才允许牺牲一向听
    'loss_scale': 1.00, # 风险系数的总刻度：见 design/16 §7.4（Loss 只有 Gain 的几十分之一）
    'kappa_d': 0.90,    # 摸牌机会的计价：碰花掉一次摸牌、杠（补张）赚一次
    'kappa_loose': 0.60,   # 「对手爱放铳」带来的进攻加成
    'loose_mid': 0.50,     # 松紧估计：牌河中张占比的权重
    'loose_fresh': 0.50,   # 松紧估计：牌河「只出现过一次」占比的权重
    'loose_pull': 0.40,    # 松的对手听牌概率下调比例
    'early_rounds': 8.0,   # 「早巡」的长度：前 8 巡算早
    'early_k': 0.80,       # 早巡放铳的额外惩罚强度（0 = 不区分巡目）
}

_LEVEL_ALIASES = {
    'easy': 'easy', '简单': 'easy', '低': 'easy', 'e': 'easy',
    'normal': 'normal', '普通': 'normal', '中等': 'normal', '中': 'normal', 'n': 'normal',
    'hard': 'hard', '困难': 'hard', '高': 'hard', 'h': 'hard',
}

#: 碰/杠各自从手牌消耗的张数。
_CLAIM_CONSUME = {'pung': 2, 'kong_direct': 3, 'kong_an': 4, 'kong_add': 1}
#: 同效优先杠；杠种顺序固定（design/02 §4）。
_CLAIM_ORDER = ('kong_an', 'kong_direct', 'kong_add', 'pung')


class _Budget(Exception):
    """决策超出预算，回落最简单规则。"""


def normalize_level(level: str) -> str:
    """档位归一化（含中文别名）；未知档位抛 ValueError。"""
    key = str(level if level is not None else 'normal').strip().lower()
    if key in _LEVEL_ALIASES:
        return _LEVEL_ALIASES[key]
    raise ValueError(f'未知 AI 档位: {level!r}（可选 {" / ".join(LEVELS)}）')


# ------------------------------------------------------------------ 牌型估算
def _decompose(counts: list[int], void: int | None = None,
               pair_first: bool = False) -> tuple[int, int, int]:
    """贪心拆块 -> (刻顺数, 搭子数, 将牌数)。

    只用于 AI 侧排序（向听/进张的相对大小），不作胡牌判定；
    权威判定永远走 `core.hu`。缺门花色整门归零：那几张注定要打出，
    不参与搭子计算。

    `pair_first=False` 先拆刻顺再留将（111 当刻），`True` 先把对子留作将
    （111 也可拆成 11 + 1 去做顺子）。两种拆法在 `_shanten` 里都算一遍取小，
    避免"三张 1p 只能当刻子"这类贪心误差。
    """
    m = t = pair = 0
    for s in range(3):
        if void is not None and s == void:
            continue
        c = [counts[s * 9 + i] for i in range(9)]
        if pair_first:
            for i in range(9):
                if c[i] >= 2 and not pair:
                    pair = 1
                    c[i] -= 2
        for i in range(9):                      # 刻子
            if c[i] >= 3:
                k = c[i] // 3
                m += k
                c[i] -= 3 * k
        for i in range(7):                      # 顺子
            while c[i] and c[i + 1] and c[i + 2]:
                m += 1
                c[i] -= 1
                c[i + 1] -= 1
                c[i + 2] -= 1
        if not pair_first:
            for i in range(9):                  # 将牌（只留一对做头）
                if c[i] >= 2 and not pair:
                    pair = 1
                    c[i] -= 2
        for i in range(9):                      # 多出来的对子当搭子
            if c[i] >= 2:
                t += 1
                c[i] -= 2
        for i in range(8):                      # 两面/边搭
            while c[i] and c[i + 1]:
                t += 1
                c[i] -= 1
                c[i + 1] -= 1
        for i in range(7):                      # 坎张
            while c[i] and c[i + 2]:
                t += 1
                c[i] -= 1
                c[i + 2] -= 1
    return m, t, pair


def _shanten_of(counts: list[int], melds_n: int, void: int | None,
                pair_first: bool) -> int:
    m_c, t_c, pair = _decompose(counts, void, pair_first)
    m = min(4, melds_n + m_c)
    t = min(t_c, max(0, 4 - m))
    return 2 * (4 - m) - t - pair


def _shanten(counts: list[int], melds_n: int, void: int | None = None) -> int:
    """向听数估算（标准型两种拆法 + 七对，-1 表示已胡）。

    只用于比较不同打法的相对优劣；听牌/胡张的权威口径是 `core.hu.waiting()`。
    """
    best = min(_shanten_of(counts, melds_n, void, False),
               _shanten_of(counts, melds_n, void, True))
    if melds_n == 0:
        pairs = kinds = 0
        for t_ in range(TILE_TYPES):
            if void is not None and suit(t_) == void:
                continue
            n = counts[t_]
            if n:
                kinds += 1
                pairs += 1 if n >= 2 else 0
                pairs += 1 if n >= 4 else 0      # 4 张算两对（龙七对）
        best = min(best, 6 - pairs + max(0, 7 - kinds))
    return best


def _keep_value(counts: list[int], tile: int) -> float:
    """保留价值：自身张数 + 邻张/隔张张数。越高越该留。"""
    s, r = suit(tile), rank(tile)
    val = 3.0 * counts[tile]
    for delta, weight in ((-2, 1.0), (-1, 2.0), (1, 2.0), (2, 1.0)):
        rr = r + delta
        if 1 <= rr <= 9:
            val += weight * counts[s * 9 + rr - 1]
    return val


def _goodness(tile: int) -> int:
    """听口好牌度（v7 §2.5「听好牌」）：5 = 3，4/6 = 2，3/7 = 1，边张 = 0。

    `rules_v7.md` 的排序口径是「总听口数降序，同数按是否好牌（中间张优先）」，
    所以「中间张」比较的是**听口/进张**是否集中在 4/5/6，而不是先打中张。
    """
    return max(0, 3 - abs(rank(tile) - 5))


def _middle(tile: int) -> int:
    """中间张偏好：越小越中间（4/5/6 为 0，1/9 为 4）。"""
    return abs(rank(tile) - 5)


def _has_pung(melds: list, tile: int) -> bool:
    return any(meld_tile(m) == tile and meld_kind(m) == 'pung' for m in melds or [])


def _all_river(view: View) -> list[int]:
    """全量牌河：`river_rows` 优先（含已被碰/杠/胡拿走的牌），退化到扁平 `river`。"""
    rows = view.get('river_rows') if isinstance(view, dict) else None
    if isinstance(rows, (list, tuple)):
        out: list[int] = []
        for row in rows:
            for item in row if isinstance(row, (list, tuple)) else ():
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    t = item[1]
                    if isinstance(t, int) and not isinstance(t, bool) and 0 <= t < TILE_TYPES:
                        out.append(t)
        if out:
            return out
    return river_tiles(view)


def _remaining_counts(view: View) -> list[int]:
    """未见张数 = 4 − 牌河与明牌 − 自家手牌（design/05 §2 可见牌只算手牌外部）。

    效率型的老口径，保持原样（它同时是回归基线，改它会让自对弈种子漂移）。
    理性型用 `_remaining_counts_river()`，把被碰/杠/胡拿走的牌也算进已见。
    """
    outside = Counter(visible_outside(view))
    own = hand_counts(view)
    return [max(0, 4 - outside[t] - own[t]) for t in range(TILE_TYPES)]


def _remaining_counts_river(view: View) -> list[int]:
    """同 `_remaining_counts`，但牌河取全量（含已被碰/杠/胡拿走的牌）。"""
    outside = Counter(visible_outside(view))
    outside -= Counter(river_tiles(view))
    outside += Counter(_all_river(view))
    own = hand_counts(view)
    return [max(0, 4 - outside[t] - own[t]) for t in range(TILE_TYPES)]


def threat_factor(view: View) -> float:
    """对手威胁加权（仅 hard）。

    只按可见强度算：副露数为主、手牌残余为辅；**不加**「后期全体威胁上升」的
    线性时间项——design/05 §2 明确该口径在短牌墙下会失真。
    """
    ops = opponents(view)
    if not ops:
        return 1.0
    total = 0.0
    for p in ops:
        if isinstance(p, dict):
            melds = p.get('melds') or []
            hc = p.get('hand_count', 13)
        else:
            melds = getattr(p, 'melds', None) or []
            hc = getattr(p, 'hand_count', 13)
        hc = hc if isinstance(hc, int) else 13
        total += 1.0 + 0.5 * len(melds) + 0.05 * max(0, 13 - hc)
    return total / len(ops)


def danger(view: View, tile: int) -> float:
    """危险度：生张 / 筋牌 / 对手缺门 / 中张，全部来自可见信息。

    - 生张（牌河与明牌里都没见过）加权重；
    - 同一花色已见多张则减权重（剩余量少，成刻成顺概率低）；
    - 某对手的筋牌（同花色点数差 3 的弃牌）降权；
    - 该花色是某对手缺门 -> 对该家完全安全；
    - 中张（4/5/6）比边张更容易被顺子利用，略加权重。
    """
    void = missing_of(view)
    if void is not None and suit(tile) == void:
        return 0.0
    outside = Counter(visible_outside(view))
    own = hand_counts(view)[tile]
    live = max(0, 4 - outside[tile] - own)
    score = 0.0
    if outside[tile] == 0:
        score += 1.0 + 0.2 * live            # 生张
    elif outside[tile] >= 2:
        score -= 0.4 * (outside[tile] - 1)   # 已见多张
    score += 0.15 * (3 - abs(rank(tile) - 5))  # 中张
    score = max(0.0, score)

    alive = opponents(view)
    if not alive:
        return round(score, 4)
    attributed = river_attributed(view)
    merged = river_tiles(view)
    safe = 0.0
    s = suit(tile)
    r = rank(tile)
    for p in alive:
        miss = p.get('missing') if isinstance(p, dict) else getattr(p, 'missing', None)
        if miss == s:
            safe += 1.0
            continue
        river = player_river(view, p)
        weight = 1.0
        if not river and not attributed:     # 合并牌河无法归属：安全性降权近似
            river = merged
            weight = 0.5
        if tile in river:
            safe += weight                   # 该家打过这张，对其安全
            continue
        if any(suit(d) == s and abs(rank(d) - r) == 3 for d in river):
            safe += 0.45 * weight            # 筋牌
    return round(score * max(0.0, 1.0 - safe / len(alive)), 4)


def _waits_quality(waits: dict[int, int]) -> tuple[int, int]:
    """听口表 -> (总胡张数, 好牌度)，用于「相同叫口数时优先听中间张」。"""
    total = sum(waits.values())
    good = sum(cnt * _goodness(t) for t, cnt in waits.items())
    return total, good


# ---------------------------------------------------------------------- 主体
class RuleAI:
    """三档规则 AI：与人类共用 `decide(view) -> action`。

    两个正交维度（design/16 §3.5）：

    - **档位 `level`**：算得多细（预算 5/30/120ms、看多少信息）；
    - **风格 `style`**：往哪边偏。`efficiency`（默认）= 牌效率贪心（v0.2.x 老策略）；
      `rational` = 少输多赢，按本局期望分打分。风格可注册扩展（`agents.styles`）。

    `rng` 用于 easy 的 10% 扰动与风格参数抖动（调用方可传种子化 Random 以保证
    可复现，design/13 §3）；档案（`agents.profiles`）会按个体种子派生 rng，
    所以「同一个电脑永远是同一个性格」。`budget` 覆盖默认预算（秒）。
    `ev_params` 覆盖理性型的常数，标定脚本用它扫参。
    """

    def __init__(self, level: str = 'normal', rng: random.Random | None = None,
                 budget: float | None = None, style=None,
                 ev_params: dict | None = None, clock=None) -> None:
        self.level = normalize_level(level)
        self.clock = clock if clock is not None else default_clock()
        self.budget = float(BUDGETS[self.level] if budget is None else budget)
        self.rng = rng if rng is not None else random.Random()
        self.style_spec: StyleSpec = resolve_style(DEFAULT_STYLE if style is None else style)
        # 风格参数由 rng 抖动 → 同一档案（同一 rng 种子）永远同一套权重
        self.style_params = dict(self.style_spec.params)
        self.style_params.update(self.style_spec.sample(self.rng))
        if ev_params:
            self.style_params.update(ev_params)
        self.stats = {'calls': 0, 'over_budget': 0, 'errors': 0, 'hu_errors': 0}
        #: 调试用：置为 list 后，`_ev_discard` 会把候选打分记进来（复盘/标定分析用）
        self.debug_rows: list | None = None
        self._deadline = 0.0
        self._memo: dict[tuple, int] = {}
        self._remaining: list[int] = [4] * TILE_TYPES
        self._view: View = {}

    @property
    def style(self) -> str:
        """风格 key（`rational` / `efficiency` / …）。"""
        return self.style_spec.key

    def ev(self, key: str, default: float = 0.0) -> float:
        """取一个 EV 常数：风格参数优先，其次 `EV_DEFAULTS`。"""
        val = self.style_params.get(key, EV_DEFAULTS.get(key, default))
        try:
            return float(val)
        except (TypeError, ValueError):
            return float(EV_DEFAULTS.get(key, default))

    # -- 公共接口 ---------------------------------------------------------
    def decide(self, view: View) -> Action:
        """按该座位可见信息返回动作 dict（托管与人类同源，见 design/05 §4）。"""
        started = read_clock(self.clock)
        self.stats['calls'] += 1
        self._deadline = started + self.budget
        self._memo = {}
        self._view = public_view(view)           # 不偷看：剥掉对手手牌
        safe = self._view
        try:
            action = self._dispatch(safe, actions_of(safe))
            if read_clock(self.clock) > self._deadline:
                raise _Budget('决策超预算')
            return action
        except _Budget:
            self.stats['over_budget'] += 1
            log.debug('%s 档超预算，回落最简单规则', self.level)
            return self._fallback(safe)
        except Exception:                        # 托管要活着：任何异常都不掀桌
            self.stats['errors'] += 1
            log.debug('%s 档决策异常，回落最简单规则', self.level, exc_info=True)
            return self._fallback(safe)

    # -- 决策主干 ---------------------------------------------------------
    def _dispatch(self, view: View, kinds: list[str]) -> Action:
        """按风格模板选决策算子（`rank` = 牌效率，`ev` = 期望分）。"""
        if 'exchange' in kinds:
            # 换三张：换出最少那门里最孤立的 3 张（Q9 口径）。
            return {'kind': 'exchange', 'tiles': self._exchange_tiles(view)}
        if self.style_spec.kind == 'ev':
            return self._decide_ev(view, kinds)
        return self._decide(view, kinds)

    def _decide(self, view: View, kinds: list[str]) -> Action:
        hand = hand_counts(view)
        melds = melds_of(view)
        void = missing_of(view)
        f = len(melds)
        tile = claim_tile(view)

        if 'win' in kinds:                       # 有胡必胡（v7 §1.3）
            return make_action('win', tile)

        if not any(hand):                        # 没有手牌信息：只能过
            return self._fallback(view, kinds)

        claim = self._claim_choice(kinds, hand, melds, f, void, tile)
        if claim is not None:
            return claim

        if 'discard' in kinds:
            return self._pick_discard(view, kinds, hand, melds, f, void)

        if 'pass' in kinds:
            return make_action('pass')
        return self._first_legal(kinds, view)

    def _first_legal(self, kinds: list[str], view: View) -> Action:
        """兜底：把第一个合法动作原样返回，并给已知的参数型动作补齐参数。

        典型场景是定缺（`miss_req`）：design/05 只要求 AI 走同一动作接口，
        定缺也是动作；按手牌最少的一门补 `suit`，让托管不会卡在定缺阶段。
        """
        for kind in ACTION_KINDS:
            if kind in kinds:
                return make_action(kind)
        if not kinds:
            return make_action('pass')
        kind = kinds[0]
        action: Action = {'kind': kind}
        if isinstance(kind, str) and (kind.startswith('miss') or kind in ('void', 'set_missing')):
            counts = hand_counts(view)
            action['suit'] = min(range(3), key=lambda s: sum(counts[s * 9:s * 9 + 9]))
        elif kind == 'exchange':
            action['tiles'] = self._exchange_tiles(view)
        return action

    def _exchange_tiles(self, view: View) -> list[int]:
        """从张数最少且不少于 3 张的花色里挑 3 张孤张。

        先保证花色一致；同花色候选按「相邻搭子价值 + 中张潜力」升序取前三张，
        重复牌按张数逐个进入候选池。该策略不偷看对手，符合 Q9 的换牌口径。
        """
        counts = hand_counts(view)
        suits = [s for s in range(3) if sum(counts[s * 9:s * 9 + 9]) >= 3]
        if not suits:
            return []
        suit = min(suits, key=lambda s: (sum(counts[s * 9:s * 9 + 9]), s))
        base = suit * 9
        candidates: list[tuple[float, int]] = []
        for r in range(9):
            t = base + r
            c = counts[t]
            if c <= 0:
                continue
            utility = abs(r - 4) * 0.5
            if r > 0:
                utility += counts[t - 1] * 4
            if r < 8:
                utility += counts[t + 1] * 4
            if r > 1:
                utility += counts[t - 2] * 2
            if r < 7:
                utility += counts[t + 2] * 2
            for _ in range(c):
                candidates.append((utility, t))
        candidates.sort()
        return [t for _, t in candidates[:3]]

    # -- 碰 / 杠 -----------------------------------------------------------
    def _claim_choice(self, kinds: list[str], hand: list[int], melds: list,
                      f: int, void: int | None, tile: int | None) -> Action | None:
        """按牌效率决定碰/杠：动作后向听不变差才要，否则 None（继续走 pass）。"""
        options = [k for k in _CLAIM_ORDER if k in kinds]
        if 'kong' in kinds:                      # design/03 的合并写法
            options.extend(k for k in self._kong_options(kinds, hand, melds, tile)
                           if k not in options)
        options = [k for k in _CLAIM_ORDER if k in options]
        if not options:
            return None

        tiles = self._claim_tiles(hand, melds, options, tile)
        if not tiles:
            return None
        base = self._rest_value(hand, f, void)
        best: tuple[int, str, int] | None = None
        for t in tiles:
            for kind in options:
                need = _CLAIM_CONSUME[kind]
                if hand[t] < need:
                    continue
                if kind == 'kong_add' and not _has_pung(melds, t):
                    continue
                after = list(hand)
                after[t] -= need
                f_after = f if kind == 'kong_add' else f + 1
                val = self._rest_value(after, f_after, void)
                if self._over():
                    raise _Budget('碰杠评估超预算')
                if val > base:                   # 变差，不碰不杠
                    continue
                if best is None or val < best[0]:
                    best = (val, kind, t)
        if best is None:
            return None
        return make_action(best[1], best[2])

    def _claim_tiles(self, hand: list[int], melds: list, options: list[str],
                     tile: int | None) -> list[int]:
        """待评估的牌：优先响应窗口那张；自家回合的暗杠/贴杠从手牌里找。"""
        tiles: list[int] = []
        if tile is not None and 0 <= tile < TILE_TYPES and hand[tile] > 0:
            tiles.append(tile)                   # 响应窗口那张：碰/明杠/贴杠的对象
        if 'kong_an' in options:                 # 暗杠在自家回合，与响应牌无关
            tiles.extend(t for t in range(TILE_TYPES)
                         if hand[t] >= 4 and t not in tiles)
        if 'kong_add' in options:
            tiles.extend(t for t in range(TILE_TYPES)
                         if hand[t] == 1 and _has_pung(melds, t) and t not in tiles)
        return tiles

    def _kong_options(self, kinds: list[str], hand: list[int], melds: list,
                      tile: int | None) -> list[str]:
        """`kong` -> 具体杠种：4 张暗杠、3 张明杠、1 张且已碰贴杠。

        有响应牌时只看那一张；自家回合（无响应牌）从手牌里找可杠的牌，
        明杠必须外来弃牌，无响应牌时不能判定。
        """
        if 'kong' not in kinds:
            return []
        if tile is not None and 0 <= tile < TILE_TYPES:
            n = hand[tile]
            if n >= 4:
                return ['kong_an']
            if n == 3:
                return ['kong_direct']
            if n == 1 and _has_pung(melds, tile):
                return ['kong_add']
            return []
        opts: list[str] = []
        if any(hand[t] >= 4 for t in range(TILE_TYPES)):
            opts.append('kong_an')
        if any(hand[t] == 1 and _has_pung(melds, t) for t in range(TILE_TYPES)):
            opts.append('kong_add')
        return opts

    def _rest_value(self, counts: list[int], f: int, void: int | None) -> int:
        """局面静止态的向听：14 张形态取最优打出后的值，13 张形态直接算。

        张数口径按 design/02 §3：手牌部分（含新牌）= 14 − 3f，
        静止形态 = 13 − 3f；杠的补张 + 打牌不改变张数，因此杠后仍按
        静止形态比较（不额外折算）。
        """
        n = sum(counts)
        if n == 14 - 3 * f:                      # 还需打一张
            return min(
                (self._shanten_after(counts, t, f, void)
                 for t in range(TILE_TYPES) if counts[t]),
                default=self._shanten(counts, f, void),
            )
        return self._shanten(counts, f, void)

    def _shanten_after(self, counts: list[int], tile: int, f: int,
                       void: int | None) -> int:
        rest = list(counts)
        rest[tile] -= 1
        return self._shanten(rest, f, void)

    def _shanten(self, counts: list[int], f: int, void: int | None) -> int:
        key = (bytes(counts), f, -1 if void is None else void)
        val = self._memo.get(key)
        if val is None:
            val = _shanten(counts, f, void)
            self._memo[key] = val
        return val

    # -- 出牌 -------------------------------------------------------------
    def _pick_discard(self, view: View, kinds: list[str], hand: list[int],
                      melds: list, f: int, void: int | None) -> Action:
        cands = [t for t in range(TILE_TYPES) if hand[t] > 0]
        if not cands:                            # pragma: no cover - 与 not any(hand) 等价
            return self._fallback(view, kinds)

        pool = cands
        if void is not None:                     # 缺门牌永远优先打出
            void_c = [t for t in cands if suit(t) == void]
            if void_c:
                pool = void_c

        if self.level == 'easy' and self.rng.random() < 0.10:
            return make_action('discard', self.rng.choice(pool), view)   # 10% 随机扰动

        self._remaining = _remaining_counts(view)
        threat = threat_factor(view) if self.level == 'hard' else 1.0
        scored: list[tuple[tuple, int]] = []
        for t in pool:
            after = list(hand)
            after[t] -= 1
            shanten = self._shanten(after, f, void)
            waits = self._waits(after, melds, f, void) if self.level != 'easy' else {}
            ukeire = good = 0
            if self.level != 'easy':
                if waits:
                    ukeire, good = _waits_quality(waits)
                else:
                    ukeire, good = self._ukeire(after, f, void, shanten)
            fan = ev = 0
            if self.level == 'hard' and waits:
                fan, ev = self._fan_ev(after, melds, void, waits)
            risk = danger(view, t) * threat if self.level != 'easy' else 0.0
            scored.append(
                (self._sort_key(t, shanten, ukeire, good, fan, ev, risk, hand), t))
            if self._over():
                break                            # 已有候选就带着当前结果收尾
        if not scored:                           # pragma: no cover
            return self._fallback(view, kinds)
        scored.sort(key=lambda item: item[0])
        return make_action('discard', scored[0][1], view)

    def _sort_key(self, tile: int, shanten: int, ukeire: int, good: int, fan: int,
                  ev: int, risk: float, hand: list[int]) -> tuple:
        """档位权重（design/05 §2 的顺序，逐项比较）：

        - easy：只看向听，再按保留价值（邻张/对子）留牌，末位牌 id 定序；
        - normal：向听 → 有效进张数 → 中间张（听口/进张好牌度）→ 危险度 → 保留价值；
        - hard：normal + 听牌后按封顶番 → 期望分 → 进张，危险度再乘对手威胁。
        """
        if self.level == 'easy':
            return (shanten, _keep_value(hand, tile), tile)
        if self.level == 'normal':
            return (shanten, -ukeire, -good, risk, _keep_value(hand, tile), tile)
        return (shanten, -fan, -ev, -ukeire, -good, risk, tile)

    # -- 进张 / 听口 / 番 --------------------------------------------------
    def _waits(self, after: list[int], melds: list, f: int,
               void: int | None) -> dict[int, int]:
        """听牌即听口表（仅 13 张形态；权威来自 core.hu.waiting）。"""
        if sum(after) != 13 - 3 * f:
            return {}
        try:
            if self._allow_pinghu():
                raw = waiting(after, melds, void)
            else:
                raw = waiting(after, melds, void, allow_pinghu=False)
        except Exception:
            self.stats['hu_errors'] += 1
            return {}
        if not isinstance(raw, dict):
            return {}
        out: dict[int, int] = {}
        for t, n in raw.items():
            if not isinstance(t, int) or not 0 <= t < TILE_TYPES:
                continue
            try:
                cnt = int(n)
            except (TypeError, ValueError):
                continue
            if cnt > 0:
                out[t] = cnt
        return out

    def _waits_river(self, after: list[int], melds: list, f: int,
                     void: int | None, view: View | None = None) -> dict[int, int]:
        """EV 专用听口：**扣掉牌河与全部明牌**后的剩余张数（design/16 §8 G2）。

        `hu.waiting()` 只扣手牌与自家明牌，会高估死听口（实测同一手牌 3 张 vs 1 张）。
        效率型仍走老口径 `_waits()`，避免改变回归基线；理性型走这一条。
        """
        view = view if view is not None else self._view
        if sum(after) != 13 - 3 * f:
            return {}
        try:
            river = _all_river(view) if view else []
            mine = seat_of(view) if view else None
            others: list = []
            for p in (view.get('players') or []) if view else ():
                if isinstance(p, dict) and p.get('seat') == mine:
                    continue
                others.extend((p.get('melds') or []) if isinstance(p, dict) else ())
            if self._allow_pinghu():
                raw = remaining_waits(after, melds, void, river=river,
                                      other_melds=others)
            else:
                raw = remaining_waits(after, melds, void, river=river,
                                      other_melds=others, allow_pinghu=False)
        except Exception:
            self.stats['hu_errors'] += 1
            return {}
        if not isinstance(raw, dict):
            return {}
        out = {}
        for t, n in raw.items():
            if isinstance(t, int) and 0 <= t < TILE_TYPES:
                try:
                    cnt = int(n)
                except (TypeError, ValueError):
                    continue
                if cnt > 0:
                    out[t] = cnt
        return out

    def _ukeire(self, after: list[int], f: int, void: int | None,
                base: int) -> tuple[int, int]:
        """有效进张数与它的好牌度：Σ未见张数、Σ未见张数·好牌度（v7 §2.5）。"""
        total = 0
        good = 0
        for t in range(TILE_TYPES):
            left = self._remaining[t]
            if not left:
                continue
            if void is not None and suit(t) == void:
                continue
            draw = list(after)
            draw[t] += 1
            if self._shanten(draw, f, void) < base:
                total += left
                good += left * _goodness(t)
            if self._over():
                break
        return total, good

    def _fan_ev(self, after: list[int], melds: list, void: int | None,
                waits: dict[int, int]) -> tuple[int, int]:
        """听口番：返回 (最大封顶番, 期望分权重 Σ张数·2^番)（硬档专用）。"""
        best = 0
        ev = 0
        for t, cnt in waits.items():
            try:
                if self._allow_pinghu():
                    res = analyze_hu(after, melds, void, new_tile=t)
                else:
                    res = analyze_hu(after, melds, void, new_tile=t,
                                     allow_pinghu=False)
            except Exception:
                self.stats['hu_errors'] += 1
                break
            if not getattr(res, 'ok', False):
                continue
            capped = getattr(res, 'capped', None)
            if capped is None:
                capped = getattr(res, 'fan', 0)
            try:
                capped = max(0, min(3, int(capped)))
            except (TypeError, ValueError):
                capped = 0
            best = max(best, capped)
            ev += cnt * (2 ** capped)
            if self._over():
                break
        return best, ev

    def _allow_pinghu(self) -> bool:
        """本局规则（由内核 view 透传；旧视图缺字段时保持兼容）。"""
        return self._view.get('allow_pinghu', True) is not False

    # -- 理性型：期望分算子（design/16 §2） --------------------------------
    def _decide_ev(self, view: View, kinds: list[str]) -> Action:
        """少输多赢：把动作换算成本局期望分，`score = w_g·(Gain+Bold) − w_l·(Loss+Penalty)`。

        三段式：① 合法性（kinds 已由内核给）② 效率门（向听 > 最优 + tol 淘汰）
        ③ 打分排序。有胡必胡优先于一切（C14，可由 EV 证明：胡后不再承担任何损失）。
        """
        hand = hand_counts(view)
        melds = melds_of(view)
        void = missing_of(view)
        f = len(melds)
        tile = claim_tile(view)

        if 'win' in kinds:                       # C14：有胡必胡，不受风格影响
            return make_action('win', tile)

        if not any(hand):
            return self._fallback(view, kinds)

        claim = self._ev_claim(kinds, view, hand, melds, f, void, tile)
        if claim is not None:
            return claim

        if 'discard' in kinds:
            return self._ev_discard(view, kinds, hand, melds, f, void)

        if 'pass' in kinds:
            return make_action('pass')
        return self._first_legal(kinds, view)

    def _tol(self) -> int:
        try:
            return max(0, min(1, int(self.ev('tol'))))
        except (TypeError, ValueError):
            return 1

    def _looseness(self, view: View) -> list[float]:
        """对手「松紧」0–1：松 = 爱打中张/生张，紧 = 只打现物。

        只看该家牌河（`river_rows` 提供归属）：中张（4/5/6）占比 + 「全场只出现
        一次」的牌占比。松的对手更可能点炮给我，也更不容易已经听牌——
        这两件事在 EV 里分别进 Gain 与 Loss（design/16 §2.2）。
        """
        ops = opponents(view)
        if not ops:
            return []
        outside = Counter(visible_outside(view))
        out: list[float] = []
        for p in ops:
            river = player_river(view, p)
            if not river:
                out.append(0.5)                  # 还没出过牌：按中性处理
                continue
            n = float(len(river))
            mid = sum(1 for t in river if 4 <= rank(t) <= 6) / n
            fresh = sum(1 for t in river if outside.get(t, 0) <= 1) / n
            loose = (self.ev('loose_mid') * min(1.0, mid / 0.34)
                     + self.ev('loose_fresh') * min(1.0, fresh / 0.50))
            out.append(max(0.0, min(1.0, loose)))
        return out

    def _opp_pressure(self, view: View) -> list[tuple[float, float]]:
        """对手威胁表：`[(听牌概率 p_i, 被胡番 f_i)]`，只用可见信息。

        `p_i` 随副露数、手牌残数、巡目上升（上限 0.85）；`f_i` 以 1 番为基，
        副露 ≥2 组加 0.5，副露同花色再加 0.5（多半在做清一色/大对子）。
        """
        ops = opponents(view)
        if not ops:
            return []
        try:
            rnd = int(view.get('cur_round') or 1)
        except (TypeError, ValueError):
            rnd = 1
        loose = self._looseness(view)
        out: list[tuple[float, float]] = []
        for idx, p in enumerate(ops):
            if isinstance(p, dict):
                melds = p.get('melds') or []
                hc = p.get('hand_count', 13)
            else:
                melds = getattr(p, 'melds', None) or []
                hc = getattr(p, 'hand_count', 13)
            hc = hc if isinstance(hc, int) else 13
            p_i = (self.ev('p_base') + self.ev('p_meld') * len(melds)
                   + self.ev('p_hand') * max(0, 13 - hc)
                   + self.ev('p_round') * rnd)
            suits = {suit(t) for t in (meld_tile(m) for m in melds) if t is not None}
            f_i = self.ev('f_base') + (self.ev('f_meld') if len(melds) >= 2 else 0.0) \
                + (self.ev('f_suit') if len(melds) >= 2 and len(suits) == 1 else 0.0)
            if idx < len(loose):                 # 松的对手不太可能已经听牌
                p_i *= max(0.1, 1.0 - self.ev('loose_pull') * loose[idx])
            out.append((max(0.0, min(self.ev('p_base_cap'), p_i)),
                        max(1.0, min(3.0, f_i))))
        return out

    def _early_factor(self, view: View) -> float:
        """早巡放铳的额外惩罚系数（design/16 §2.2）。

        理由：早巡的牌还有大把时间改，此时点炮等于「本可以不点」；
        越早越贵。`early_k = 0` 时退化为不区分巡目。

        **注意**：这不是「越晚越安全」的线性时间项（那条已按 design/05 明确不做），
        只惩罚开局阶段的放铳。
        """
        rounds = self.ev('early_rounds', 8.0)
        if rounds <= 0:
            return 1.0
        try:
            rnd = max(1.0, float(view.get('cur_round') or 1))
        except (TypeError, ValueError):
            rnd = 1.0
        overshoot = max(0.0, (rounds - rnd) / rounds)
        return 1.0 + self.ev('early_k', 0.0) * overshoot

    def _reads(self, view: View):
        """对未胡对手做一次阅读（只用公开信息）。参数取自 EV 常数表。"""
        return read_opponents(
            view, p_base=self.ev('p_base', 0.02), p_meld=self.ev('p_meld', 0.05),
            p_hand=self.ev('p_hand', 0.01), p_round=self.ev('p_round', 0.004),
            p_cap=self.ev('p_base_cap', 0.75),
            f_base=self.ev('f_base', 0.8), f_meld=self.ev('f_meld', 0.3),
            f_suit=self.ev('f_suit', 0.3),
            loose_mid=self.ev('loose_mid', 0.5), loose_fresh=self.ev('loose_fresh', 0.5),
            loose_pull=self.ev('loose_pull', 0.4), remaining=self._remaining)

    def _loss(self, view: View, tile: int | None) -> float:
        """点炮期望失分 = `Σ 对手 P(胡这张)·付款 × 一炮多响修正 × 早巡系数`。

        v0.4 起不再用 `danger()` 那条匿名曲线，而是每个对手各读一份：
        是否上听 / 重点花色 / 大牌番型 / 可能胡哪门哪张 → `agents.opponents`。
        现物、筋、壁、缺门都在读 (`wait_tiles` 里已经扣掉) 体现。
        """
        if tile is None:
            return 0.0
        risk, _worst = tile_risk(self._reads(view), tile)
        return risk * self._early_factor(view)

    def _bonus(self, view: View, kind: str, hand: list[int] | None = None,
               f: int | None = None, void: int | None = None) -> float:
        """主动收益（Bold）：杠分 − 退税风险 − 杠上炮转移 − 被抢（只贴杠）。

        三条风险（v0.6 补齐，design/16 §7.4）：

        - **流局退税**：开杠者最后流局且未听 → 杠分原路退回。概率 `p_liuju × (未听概率)`；
        - **杠上炮转移**：杠后打出的那张被胡 → 该杠收入整笔转给胡牌者。概率取「手里最安全
          那张的放铳概率」（你会挑最安全的打）；
        - **被抢**：仅贴杠，按 `p_rob × 平均被胡分` 计。
        """
        if kind == 'pung':
            return self.ev('pung_value')         # 副露提速：不改变向听也少等一张
        if not kind.startswith('kong'):
            return 0.0
        alive = max(1, len(opponents(view)))
        unit = {'kong_an': 2.0, 'kong_add': 1.0, 'kong_direct': 2.0}.get(kind, 0.0)
        income = unit if kind == 'kong_direct' else unit * alive

        # 未听概率（用向听近似）；没给手牌就按中性 0.5
        p_not_tenpai = 0.5
        if hand is not None and f is not None:
            sh = self._shanten(hand, f, void)
            p_not_tenpai = max(0.05, min(1.0, 1.0 - max(0.02, 0.62 ** max(0, sh))))

        refund = self._p_liuju(view) * p_not_tenpai * income

        # 杠上炮：找手里放铳概率最低的那张（你会挑它打）
        transfer = 0.10 * income
        if hand is not None:
            reads = self._reads(view)
            if reads:
                probs = []
                for t in range(TILE_TYPES):
                    if hand[t] > 0:
                        probs.append(min(1.0, sum(r.wait_tiles.get(t, 0.0) for r in reads)))
                if probs:
                    transfer = min(probs) * income

        score = income - refund - transfer
        if kind == 'kong_add':                   # 贴杠可被抢：只此一种
            reads = self._reads(view) if hand is not None else []
            payout = max((r.payout for r in reads), default=4.0)
            score -= self.ev('p_rob') * payout
        return score

    def _fan_potential(self, counts: list[int], melds: list, void: int | None) -> int:
        """番潜力 `Φ`（0–3）：清一色 / 大对子 / 七对 / 根，取加分最大者，封 3。"""
        suits = {s for s in range(3) if s != void
                 and any(counts[s * 9 + i] for i in range(9))}
        pairs = sum(1 for t in range(TILE_TYPES)
                    if (void is None or suit(t) != void) and counts[t] >= 2)
        best = 0
        if len(suits) == 1:
            best = max(best, 2)                  # 清一色
        if pairs >= 3 and len(melds) <= 1:
            best = max(best, 1)                  # 大对子
        if pairs >= 4 and not melds:
            best = max(best, 2)                  # 七对
        if any(counts[t] >= 4 for t in range(TILE_TYPES)):
            best = max(best, 1)                  # 根
        return max(0, min(3, best))

    def _p_liuju(self, view: View) -> float:
        """流局概率估计（牌墙越少越高）。花猪 Penalty 与杠的退税风险共用这一把尺。"""
        return max(0.0, min(0.9, 0.10 + 0.5 * (1.0 - wall_left(view) / 55.0)))

    def _penalty(self, view: View, after: list[int], void: int | None) -> float:
        """结构性损失（Penalty）：花猪风险。随牌墙减少而变大。"""
        p_liuju = self._p_liuju(view)
        if void is None:
            return 0.0
        residue = sum(after[void * 9:void * 9 + 9])
        if not residue:
            return 0.0
        payers = len(opponents(view)) or 3
        return p_liuju * 8.0 * payers

    def _ukeire_kinds(self, after: list[int], f: int, void: int | None,
                      base: int) -> int:
        """有效进张的**种类数**（不是张数）：种类越多，听口越容易落到好形。"""
        kinds = 0
        for t in range(TILE_TYPES):
            if self._remaining[t] <= 0:
                continue
            if void is not None and suit(t) == void:
                continue
            draw = list(after)
            draw[t] += 1
            if self._shanten(draw, f, void) < base:
                kinds += 1
            if self._over():
                break
        return kinds

    def _gain(self, view: View, after: list[int], melds: list, f: int,
              void: int | None, waits: dict[int, int]) -> float:
        """进攻价值（Gain，单位：分）：`完成概率 × 平均胡分`。

        - 已听牌：完成概率 ≈ 1，平均胡分 = `Σ张数·2^番/Σ张数 + 自摸近似`；
        - 未听牌：完成概率按向听衰减（`0.62^向听`），胡分取番潜力 `2^Φ`。
          衰减指数必须真的压过「进张变多」，否则 `tol=1` 时会为了多出来的进张
          主动退向听——这条曾经把理性型打到 20 局 0 胡（见 design/16 §6 标定记录）。
        - 牌墙越少，进攻越不值（`horizon`），与末期 `w_l ×1.5` 配合转向防守。
        """
        kappa_w, kappa_g = self.ev('kappa_w', 0.55), self.ev('kappa_g', 0.60)
        wall = max(1, wall_left(view))
        horizon = min(1.0, wall / 45.0)
        # 对手越松（爱打中张/生张），越可能给我放炮 → 同样的听牌更值钱
        loose = self._looseness(view)
        loose_bonus = 1.0 + self.ev('kappa_loose') * (
            sum(loose) / len(loose) if loose else 0.0)
        if waits:
            _fan, ev = self._fan_ev(after, melds, void, waits)
            total = max(1, sum(waits.values()))
            e_points = ev / total + self.ev('selfdraw')
            # 听口质量分档（v0.4）：同样「听 4 张」，薄形与宽形不是一个价
            tq = classify_wait(waits).quality
            return kappa_w * e_points * max(0.5, horizon) * loose_bonus * tq
        shanten = self._shanten(after, f, void)
        p_finish = max(0.02, 0.62 ** max(0, shanten))
        phi = self._fan_potential(after, melds, void)
        # 方向健康度（v0.4）：清一色/大对子/七对要的那门如果被人打光、或手里的
        # 可用进张已经见底，就承认这个方向做死了——折掉番潜力、退回保听。
        dh = direction_health(after, melds, void, self._remaining)
        if phi > 0 and dh.best:
            phi_weight = 0.55 + 0.45 * dh.health
            if dh.should_abandon:
                phi = 0                      # 方向已死：按平胡算，优先保听
        else:
            phi_weight = 1.0
        # 番潜力要打折：清一色/大对子是「方向」不是「已到手」，按 0.6 折算，
        # 否则一有单门花色就压过听牌，AI 会一直追番直到流局。
        e_points = 1.0 if phi <= 0 else 0.6 * (2 ** min(3, phi)) * phi_weight
        ukeire, _good = self._ukeire(after, f, void, shanten)
        kinds = self._ukeire_kinds(after, f, void, shanten) if self.level != 'easy' else 0
        # 进张宽度单独计价：同向听候选之间，「留得多进张」必须能压过「打得安全」，
        # 否则 AI 每巡都挑最安全的牌，手牌慢慢变死（标定实测：流局率翻三倍）。
        # v0.5：除了张数，再按「种类数」给一点加成（种类多→更容易摸到好形听口）。
        breadth = 0.7 + 0.3 * min(1.0, kinds / 6.0) if kinds else 1.0
        width = self.ev('kappa_u') * (ukeire / 8.0) * horizon * breadth
        return (kappa_g * p_finish * e_points * horizon + width) * loose_bonus

    def _ev_claim(self, kinds: list[str], view: View, hand: list[int], melds: list,
                  f: int, void: int | None, tile: int | None) -> Action | None:
        """碰/杠的 EV 判据：向听变好就要；持平则要「杠分为正」或「番潜力上升」。"""
        options = [k for k in _CLAIM_ORDER if k in kinds]
        if 'kong' in kinds:                      # design/03 的合并写法
            options.extend(k for k in self._kong_options(kinds, hand, melds, tile)
                           if k not in options)
            options = [k for k in _CLAIM_ORDER if k in options]
        if not options:
            return None
        tiles = self._claim_tiles(hand, melds, options, tile)
        if not tiles:
            return None
        self._remaining = _remaining_counts_river(view)   # 对手模型要用「未见张数」
        base = self._rest_value(hand, f, void)
        best: tuple[float, str, int] | None = None
        for t in tiles:
            for kind in options:
                need = _CLAIM_CONSUME[kind]
                if hand[t] < need:
                    continue
                if kind == 'kong_add' and not _has_pung(melds, t):
                    continue
                after = list(hand)
                after[t] -= need
                f_after = f if kind == 'kong_add' else f + 1
                shanten = self._rest_value(after, f_after, void)
                if shanten > base + self._tol():     # 效率门：不许把牌打散
                    continue
                bold = self._bonus(view, kind, after, f_after, void)
                phi_now = self._fan_potential(hand, melds, void)
                phi_after = self._fan_potential(after, melds if kind == 'kong_add'
                                                else melds + [t], void)
                fan_gain = (2 ** min(3, phi_after)) - (2 ** min(3, phi_now))
                # 向听「不变差」即可进场（与效率型同口径），但账面必须是正的：
                # 拿一次摸牌换副露，若既不加番、也不带来杠分、还要冒放铳风险，就不做。
                # 摸牌机会的计价：碰花掉一次摸牌（成本），杠补一张（收益）。
                # 越接近听牌，一次摸牌越值钱，所以按 1/(1+向听) 折算。
                draw_value = self.ev('kappa_d') / (1.0 + max(0, base))
                if kind == 'pung':
                    draw_value = -draw_value
                score = self.ev('w_g') * (bold + max(0.0, fan_gain) + draw_value) \
                    - self.ev('w_l') * self.ev('loss_scale') * self._loss(view, t)
                if shanten < base:
                    score += 1.0                     # 向听进步本身值 1 分
                if score <= 0:
                    continue
                if best is None or score > best[0]:
                    best = (score, kind, t)
                if self._over():
                    raise _Budget('理性型碰杠评估超预算')
        if best is None or best[0] <= 0:
            return None
        return make_action(best[1], best[2])

    def _ev_discard(self, view: View, kinds: list[str], hand: list[int],
                    melds: list, f: int, void: int | None) -> Action:
        """出牌：效率门筛掉「向听恶化超过 tol」的牌，其余按 EV 打分。"""
        cands = [t for t in range(TILE_TYPES) if hand[t] > 0]
        if not cands:                            # pragma: no cover
            return self._fallback(view, kinds)
        self._remaining = _remaining_counts_river(view)
        w_g, w_l = self.ev('w_g'), self.ev('w_l')
        wall = wall_left(view)
        if wall <= max(0, int(round(4 + 8 * (1.0 - self.ev('nerve', 0.5))))):
            w_l *= 1.5                           # 末期：多怕输一点（S10）
        scored: list[tuple[float, int, int, int]] = []
        rows: list[tuple[int, int]] = []         # (向听, 牌)
        for t in cands:
            after = list(hand)
            after[t] -= 1
            shanten = self._shanten(after, f, void)
            rows.append((shanten, t))
            if self._over():
                break
        if not rows:                             # pragma: no cover
            return self._fallback(view, kinds)
        best_shanten = min(r[0] for r in rows)
        limit = best_shanten + self._tol()
        # 先算一遍每个候选的 Gain/Loss，再决定「退向听」要不要放行
        detail: list[tuple[int, int, float, float, float]] = []
        for shanten, t in rows:
            after = list(hand)
            after[t] -= 1
            waits = (self._waits_river(after, melds, f, void, view)
                     if self.level != 'easy' else {})
            gain = self._gain(view, after, melds, f, void, waits)
            loss = self._loss(view, t)
            pen = self._penalty(view, after, void)
            detail.append((shanten, t, gain, loss, pen))
            if self._over():
                break
        safe_loss = min((d[3] for d in detail if d[0] == best_shanten), default=0.0)
        for shanten, t, gain, loss, pen in detail:
            if shanten > limit:                  # 效率门
                continue
            # 退向听的「牺牲闸」：只有确实躲掉一张危险牌（Loss 明显更低）才允许，
            # 否则一律待在最优向听上。没有这道闸，tol=1 会让 AI 每巡都打安全牌、
            # 手牌永远不前进（标定实测：4 家理性型 24 局流局 20 局）。
            if shanten > best_shanten and loss + self.ev('sacrifice') >= safe_loss:
                continue
            score = w_g * gain - w_l * self.ev('loss_scale') * (loss + pen)
            if shanten < best_shanten:
                score += 1.0 + 0.5 * (best_shanten - shanten)   # 向听进步折算成分
            scored.append((score, -shanten, int(_keep_value(hand, t) * 10), -t))
            if self.debug_rows is not None:
                self.debug_rows.append({'tile': t, 'shanten': shanten, 'gain': round(gain, 3),
                                        'loss': round(loss, 3), 'pen': round(pen, 3),
                                        'score': round(score, 3)})
            if self._over():
                break
        if not scored:                           # pragma: no cover
            return self._fallback(view, kinds)
        scored.sort(reverse=True)
        tile = -scored[0][3]
        return make_action('discard', tile, view)

    # -- 回落 -------------------------------------------------------------
    def _fallback(self, view: View, kinds: list[str] | None = None) -> Action:
        """最简单规则：有胡就胡 → 缺门/少张/边张先打 → 过。

        预算超限、内核异常、view 缺字段都走这里，保证托管永远给出合法动作。
        """
        kinds = actions_of(view) if kinds is None else kinds
        tile = claim_tile(view)
        if 'win' in kinds:
            return make_action('win', tile)
        hand = hand_counts(view)
        cands = [t for t in range(TILE_TYPES) if hand[t] > 0]
        if 'discard' in kinds and cands:
            void = missing_of(view)
            pool = [t for t in cands if void is not None and suit(t) == void] or cands
            pool.sort(key=lambda t: (hand[t], -_middle(t), t))
            return make_action('discard', pool[0], view)
        if 'pass' in kinds:
            return make_action('pass')
        return self._first_legal(kinds, view)

    def _over(self) -> bool:
        return read_clock(self.clock) > self._deadline


def make_agent(level: str = 'normal', rng: random.Random | None = None,
               style=None, ev_params: dict | None = None, clock=None) -> RuleAI:
    """按档位 + 风格造代理（design/05 §4：托管统一走该入口）。

    传 ``rng`` 可让该座位的随机决策与风格参数可复现（档案走这一条）；
    不传 ``style`` 时是 ``efficiency``（牌效率贪心，v0.2.x 行为）。
    """
    return RuleAI(level, rng=rng, style=style, ev_params=ev_params, clock=clock)


def quality(view: View, hand: list[int] | None = None) -> int:
    """只读辅助：当前手牌的向听估算（渲染提示/AI 面板共用，也便于自检）。"""
    counts = hand_counts(view) if hand is None else hand
    return _shanten(counts, len(melds_of(view)), missing_of(view))


__all__ = [
    'RuleAI', 'make_agent', 'normalize_level', 'quality', 'danger', 'threat_factor',
    'BUDGETS', 'LEVELS', 'HU_BACKEND',
]
