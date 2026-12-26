"""胡牌检测与番数（v7 §1.9 / §3.3 / §3.4 / §6.1）。

纯函数：只读 27 位手牌计数、固定搭的 ``.kind`` / ``.tile``、定缺花色，
不碰 IO、随机与全局状态。判定顺序固定为 §6.1.1：

1. 定缺校验（§6.4-2）
2. 张数校验（§6.1.2 / §6.4-1、-3、-4）
3. 标准型 4 面子 + 1 将（§6.1.3，带花色余数 %3 剪枝）
4. 七对 / 龙七对（仅 f=0、14 张；4 张算两对、不再计根，§6.1.4）
5. 金钩钓（f=4 全碰杠 + 对子，加 1 番，§6.1.5）
6. 十八罗汉（f=4 全杠 + 对子，封顶 3，§6.1.6）
7. 番与根（§3.3 / §3.4），``capped = min(fan, 封顶)``（§1.6）

返回全部成立的牌型，取番最高者；同番按 §5 的优先级。
"""
from dataclasses import dataclass, field
from typing import Iterable, Sequence

try:  # tiles 模块由 core.tiles 提供；尚未落地时按 design/11 §core.tiles 的签名兜底
    from .tiles import TILE_TYPES, tid, suit, rank, tname
except ImportError:  # pragma: no cover - 仅在 tiles.py 缺失时走到
    TILE_TYPES = 27

    def tid(s: int, r: int) -> int:
        return s * 9 + r - 1

    def suit(t: int) -> int:
        return t // 9

    def rank(t: int) -> int:
        return t % 9 + 1

    def tname(t: int) -> str:
        return f"{rank(t)}{'条筒万'[suit(t)]}"


CAP_FAN = 3
"""番封顶（§1.6，默认 3 番）。"""

MELD_KINDS = ("pung", "kong_direct", "kong_add", "kong_an")
KONG_KINDS = frozenset(("kong_direct", "kong_add", "kong_an"))

PATTERN_FAN = {
    "平胡": 0,
    "大对子": 1,
    "清一色": 2,
    "清大对": 3,
    "七对": 2,
    "清七对": 3,
    "龙七对": 3,
    "清龙七对": 3,
    "十八罗汉": 3,
    "天胡": 3,
    "地胡": 3,
}
"""牌型底番（§3.3）。金钩钓是加番项，见 GOLD_HOOK_FAN。"""

GOLD_HOOK_FAN = 1
"""金钩钓加番（§3.4）。"""

ORDER = (
    "十八罗汉",
    "天胡",
    "地胡",
    "金钩钓",
    "清龙七对",
    "龙七对",
    "清七对",
    "七对",
    "清大对",
    "大对子",
    "清一色",
    "平胡",
)
"""同番时的牌型优先级（§5）。"""

NO_ROOT = frozenset(("七对", "清七对", "龙七对", "清龙七对", "十八罗汉"))
"""不再叠加根的牌型：七对系四张按两对计、罗汉四杠只算杠分（§3.3 / §3.2-8）。"""

ADDON_FLAGS = frozenset(("杠上开花", "海底捞月", "海底炮"))


"""各加 1 番的加番标记（§3.4）。"""

FLAG_PATTERNS = {"天胡": "天胡", "地胡": "地胡"}
"""作为牌型标记的 flag（§3.3，按封顶 3 番）。"""

ROB_KONG = "抢杠胡"

ADDON_ORDER = ("杠上开花", "海底捞月", "海底炮", ROB_KONG)
"""仅贴杠（kong_add）可抢，加 1 番（§3.4 / §1.10）。"""


@dataclass
class HuResult:
    ok: bool = False
    types: list[str] = field(default_factory=list)
    fan: int = 0
    roots: int = 0
    capped: int = 0
    err: str = ""


@dataclass
class _Shape:
    """一次结构判定的结果。"""

    types: set[str] = field(default_factory=set)
    gold_hook: bool = False


def size_check(hand: Sequence[int], melds: Sequence["Meld"]) -> str:
    """张数与同 ID 总数校验（§6.1.2 / §6.4-1、-3、-4）。返回 '' 即通过。"""
    if len(hand) != TILE_TYPES:
        return f"手牌计数须为 {TILE_TYPES} 位"
    if any(x < 0 for x in hand):
        return "手牌计数不能为负"
    f = len(melds)
    if f > 4:
        return f"固定搭 {f} 组，超过 4 组"
    for m in melds:
        if getattr(m, "kind", None) not in MELD_KINDS:
            return f"固定搭类型非法：{getattr(m, 'kind', None)!r}"
        if not 0 <= m.tile < TILE_TYPES:
            return "固定搭牌 id 越界"
    need = 14 - 3 * f
    total = sum(hand)
    if total != need:
        return f"手牌部分 {total} 张，应为 {need} 张（{f} 个固定搭）"
    ext = list(hand)
    for m in melds:
        ext[m.tile] += 3 if m.kind == "pung" else 4
    for t, n in enumerate(ext):
        if n > 4:
            return f"{tname(t)} 合计 {n} 张，超过 4 张"
    return ""


def void_check(hand: Sequence[int], melds: Sequence["Meld"], void: int) -> str:
    """定缺校验（§6.4-2）：手牌与固定搭都不许含缺门花色。返回 '' 即通过。"""
    if void not in (0, 1, 2):
        return f"定缺花色非法：{void!r}"
    if any(hand[tid(void, r)] for r in range(1, 10)):
        return "手牌含定缺花色"
    if any(suit(m.tile) == void for m in melds):
        return "固定搭含定缺花色"
    return ""


def _suit_leftovers_ok(c: Sequence[int]) -> bool:
    """剪枝：扣除将牌后每种花色余数必须能被 3 整除（§6.1.3）。"""
    for s in range(3):
        if sum(c[s * 9 : s * 9 + 9]) % 3:
            return False
    return True


def _split(c: list[int], need: int) -> bool:
    """递归拆刻子/顺子；成功返回 True 并复原 c。"""
    if need == 0:
        return not any(c)
    i = next((k for k in range(TILE_TYPES) if c[k]), None)
    if i is None:
        return False
    if c[i] >= 3:
        c[i] -= 3
        if _split(c, need - 1):
            c[i] += 3
            return True
        c[i] += 3
    if rank(i) <= 7 and c[i + 1] and c[i + 2]:
        c[i] -= 1
        c[i + 1] -= 1
        c[i + 2] -= 1
        if _split(c, need - 1):
            c[i] += 1
            c[i + 1] += 1
            c[i + 2] += 1
            return True
        c[i] += 1
        c[i + 1] += 1
        c[i + 2] += 1
    return False


def _all_triplets(c: Sequence[int], need: int) -> bool:
    """余牌是否全为刻子（大对子判定用）。"""
    return sum(c) == 3 * need and all(x in (0, 3) for x in c)


def _single_suit(hand: Sequence[int], melds: Sequence["Meld"]) -> bool:
    """手牌与固定搭是否同属一门（清一色判定用）。"""
    suits = {suit(t) for t, n in enumerate(hand) if n}
    suits |= {suit(m.tile) for m in melds}
    return len(suits) == 1


def _seven_pairs(c: Sequence[int], melds: Sequence["Meld"]) -> set[str]:
    """七对族判定（§6.1.4，仅 f=0、14 张时调用）。"""
    quads = sum(1 for x in c if x == 4)
    if not all(x % 2 == 0 for x in c) or sum(c) // 2 != 7:
        return set()
    one = _single_suit(c, melds)
    if quads:
        return {"清龙七对"} if one else {"龙七对"}
    return {"清七对"} if one else {"七对"}


def _shape(hand: list[int], melds: Sequence["Meld"], f: int, kongs: int) -> _Shape:
    """结构判定：标准型、七对族、金钩钓、十八罗汉（§5 第 3-5 步）。"""
    out = _Shape()
    total = sum(hand)
    if f == 0 and total == 14:
        out.types |= _seven_pairs(hand, melds)

    pair = any(x == 2 for x in hand)
    if f == 4 and total == 2 and pair:
        out.gold_hook = True
        out.types.add("金钩钓")
        if kongs == 4:
            out.types.add("十八罗汉")

    need = 4 - f
    won = False
    triplet_only = False
    for p in range(TILE_TYPES):
        if hand[p] < 2:
            continue
        hand[p] -= 2
        if _suit_leftovers_ok(hand) and _split(hand, need):
            won = True
            if _all_triplets(hand, need):
                triplet_only = True
        hand[p] += 2
        if triplet_only:
            break

    if won:
        one = _single_suit(hand, melds)
        out.types.add("平胡")
        if triplet_only:
            out.types.add("大对子")
        if one:
            out.types.add("清一色")
        if triplet_only and one:
            out.types.add("清大对")
    # 平胡 = 没有特殊牌型加成（§3.3），有别的牌型成立就不列
    if out.types - {"平胡"}:
        out.types.discard("平胡")
    return out


def _roots(hand: Sequence[int], melds: Sequence["Meld"]) -> int:
    """根 = 杠数 + 未杠四张 + 碰三张且胡牌补齐第四张（§3.4 / §6.3.6）。"""
    roots = sum(1 for m in melds if m.kind in KONG_KINDS)
    roots += sum(1 for x in hand if x == 4)
    roots += sum(1 for m in melds if m.kind == "pung" and hand[m.tile] >= 1)
    return roots


def analyze_hu(
    hand: Sequence[int],
    melds: Sequence["Meld"],
    void: int,
    new_tile: int | None = None,
    flags: Iterable[str] = (),
    allow_pinghu: bool = True,
) -> HuResult:
    """胡牌检测入口（§6.1.1）。返回全部成立牌型，fan 取最高；纯函数。

    ``allow_pinghu=False`` 时，只以平胡成立的牌型判为不胡（返回 ``err``）；
    天胡/地胡、清一色、大对子、金钩钓、七对等有番牌型不受影响。
    """
    r = HuResult()
    if len(hand) != TILE_TYPES:
        r.err = f"手牌计数须为 {TILE_TYPES} 位"
        return r
    h = list(hand)
    if new_tile is not None:
        if not 0 <= new_tile < TILE_TYPES:
            r.err = "新牌 id 越界"
            return r
        if h[new_tile] >= 4:
            r.err = f"{tname(new_tile)} 已 4 张，不能再进"
            return r
        h[new_tile] += 1

    r.err = void_check(h, melds, void) or size_check(h, melds)
    if r.err:
        return r

    f = len(melds)
    kongs = sum(1 for m in melds if m.kind in KONG_KINDS)
    flag_set = set(flags)
    shape = _shape(h, melds, f, kongs)
    for flag, name in FLAG_PATTERNS.items():
        if flag in flag_set:
            shape.types.add(name)
    if not shape.types:
        return r

    roots = _roots(h, melds)
    addons = sum(1 for flag in flag_set if flag in ADDON_FLAGS)
    if ROB_KONG in flag_set:
        addons += 1        # 抢杠胡加 1 番；「只认贴杠」由引擎在开抢前保证

    def fan_of(name: str) -> int:
        fan = PATTERN_FAN[name] + addons + (GOLD_HOOK_FAN if shape.gold_hook else 0)
        if name not in NO_ROOT:
            fan += roots
        return fan

    def rank_key(name: str) -> tuple:
        """选型只比**牌型底番**（+金钩），不看根。

        原因：七对系与十八罗汉不吃根，若按实得番比较，会出现「大对子+4根(5番)」
        压过「十八罗汉(3番)」这种与 v7 §3.3 冲突的选法。先按底番取最特殊牌型，
        再对它计根与加番；同底番时 ORDER 靠前者胜。
        """
        base = PATTERN_FAN[name] + (GOLD_HOOK_FAN if shape.gold_hook else 0)
        return base, -ORDER.index(name)

    pool = [name for name in shape.types if name != "金钩钓"] or ["金钩钓"]
    best = max(pool, key=rank_key)

    if best == "平胡" and not allow_pinghu:
        r.err = "不允许平胡"
        return r

    r.ok = True
    r.types = [name for name in ORDER if name in shape.types]
    # 加番项虽然不是独立牌型，但要出现在牌型说明里，否则结算屏看不到「杠上开花」
    for name in ADDON_ORDER:
        if name in flag_set:
            # 「抢杠胡只在贴杠成立」由引擎保证（只有贴杠才开抢）；
            # 这里信任调用方传入的标记，否则抢杠的那家自己没有 kong_add 副露，会被误判掉。
            r.types.append(name)
    r.roots = roots
    r.fan = fan_of(best)
    r.capped = min(r.fan, CAP_FAN)
    return r


def _split_melds(c: list[int], need: int, groups: list[list[int]]) -> bool:
    """拆刻子/顺子；**成功时 c 保持扣减状态**（供后续成搭），失败时复原。"""
    if need == 0:
        return not any(c)
    i = next((k for k in range(TILE_TYPES) if c[k]), None)
    if i is None:
        return False
    if c[i] >= 3:
        c[i] -= 3
        if _split_melds(c, need - 1, groups):
            groups.append([i, i, i])
            return True
        c[i] += 3
    if rank(i) <= 7 and c[i + 1] and c[i + 2]:
        for k in (i, i + 1, i + 2):
            c[k] -= 1
        if _split_melds(c, need - 1, groups):
            groups.append([i, i + 1, i + 2])
            return True
        for k in (i, i + 1, i + 2):
            c[k] += 1
    return False


def _taatsu(c: list[int]) -> list[list[int]]:
    """剩下的牌按「对子 > 两面/边张 > 嵌张」贪心成搭，用于摆盘展示。"""
    groups = []
    for i in range(TILE_TYPES):
        while c[i] >= 2:
            c[i] -= 2
            groups.append([i, i])
    for i in range(TILE_TYPES):
        if c[i] and rank(i) <= 8 and c[i + 1]:
            c[i] -= 1
            c[i + 1] -= 1
            groups.append([i, i + 1])
    for i in range(TILE_TYPES):
        if c[i] and rank(i) <= 7 and c[i + 2]:
            c[i] -= 1
            c[i + 2] -= 1
            groups.append([i, i + 2])
    for i in range(TILE_TYPES):
        while c[i]:
            c[i] -= 1
            groups.append([i])
    return groups


def decompose(hand: Sequence[int], melds: Sequence["Meld"], void: int,
              win_tile: int | None = None) -> list[list[int]]:
    """把胡牌按「成搭」拆开，供结算界面按算番结构排版。

    ``hand`` 是去掉胡牌张之后的 13-3f 张；内部先把它和 ``win_tile`` 复原成
    14-3f 再拆面子/将，最后从所在那组里取走胡牌张——所以胡牌那组会显示成
    它剩下的部分（例如顺子 4T5T6T 里 6T 是胡牌，就显示 `4T 5T`）。

    返回若干组，每组是一串牌 id：面子 3 张、对子 2 张、单张 1 张。
    """
    if len(hand) != TILE_TYPES:
        return []
    c = list(hand)
    if win_tile is not None:
        if c[win_tile] >= 4:
            return sorted(_taatsu(c), key=_group_key)
        c[win_tile] += 1
    f = len(melds)
    need = max(0, 4 - f)
    total = sum(c)

    groups: list[list[int]] = []

    # 七对：全偶数、无固定搭
    if f == 0 and total == 14 and all(x in (0, 2, 4) for x in c):
        pairs: list[list[int]] = []
        for i in range(TILE_TYPES):
            for _ in range(c[i] // 2):
                pairs.append([i, i])
        if len(pairs) == 7:
            groups = pairs

    if not groups:
        # 标准型：枚举将牌，再拆面子；剩下的按搭子贪心补齐。
        # 用副本试拆，成功那次的扣减状态才采用，避免将牌被重复计数。
        for p in range(TILE_TYPES):
            if c[p] < 2:
                continue
            trial = list(c)
            trial[p] -= 2
            part: list[list[int]] = []
            if _split_melds(trial, need, part):
                groups = part + [[p, p]] + _taatsu(trial)
                break
        if not groups:
            groups = _taatsu(c)

    # 把胡牌张从它所在那组里取走
    if win_tile is not None:
        for g in groups:
            if win_tile in g:
                g.remove(win_tile)
                break
        groups = [g for g in groups if g]

    return sorted(groups, key=_group_key)


def _group_key(g: list[int]) -> tuple:
    return (suit(g[0]), rank(g[0]), -len(g))


def remaining_waits(hand: Sequence[int], melds: Sequence["Meld"], void: int,
                    river: Sequence[int] = (), other_melds: Sequence = (),
                    allow_pinghu: bool = True) -> dict[int, int]:
    """听口剩余张数（v7 §2.2「听 X 张」口径）。

    对每个胡张，「剩余 = 4 − 自己手牌里已见 − 牌河已出 − 所有明牌（碰/杠）里已见」。
    只统计剩余 > 0 的张；总和即「听 X 张」。
    """
    waits = waiting(hand, melds, void, allow_pinghu=allow_pinghu)
    seen = list(hand)
    for t in river:
        seen[int(t)] += 1
    for m in list(melds) + list(other_melds):
        tile = getattr(m, 'tile', None)
        if tile is None and isinstance(m, dict):
            tile = m.get('tile')
        kind = getattr(m, 'kind', None) or (m.get('kind') if isinstance(m, dict) else None)
        if tile is None:
            continue
        copies = 4 if kind in ('kong_direct', 'kong_add', 'kong_an') else 3
        seen[int(tile)] += copies
    out = {}
    for t in waits:
        left = 4 - seen[t]
        if left > 0:
            out[int(t)] = left
    return out


def waiting(hand: Sequence[int], melds: Sequence["Meld"], void: int,
            allow_pinghu: bool = True) -> dict[int, int]:
    """听口 -> 剩余张数（§6.2.2）。

    ``hand`` 为尚未补牌的手牌部分（14-3f-1 张）；剩余张数 = 4 - 手牌 - 固定搭明牌，
    缺门花色与已见 4 张的牌不入听口。
    """
    if len(hand) != TILE_TYPES:
        return {}
    visible = list(hand)
    for m in melds:
        if 0 <= m.tile < TILE_TYPES:
            visible[m.tile] += 3 if m.kind == "pung" else 4
    out: dict[int, int] = {}
    for t in range(TILE_TYPES):
        if suit(t) == void or visible[t] >= 4:
            continue
        if analyze_hu(hand, melds, void, new_tile=t,
                      allow_pinghu=allow_pinghu).ok:
            out[t] = 4 - visible[t]
    return out


if __name__ == "__main__":  # 手工冒烟：定缺万的一手平胡
    demo = [0] * TILE_TYPES
    for s, r in ((0, 1), (0, 2), (0, 3), (0, 4), (0, 5), (0, 6), (0, 7), (0, 8),
                 (0, 9), (1, 1), (1, 1), (1, 1), (1, 5), (1, 5)):
        demo[tid(s, r)] += 1
    print(analyze_hu(demo, [], 2))
