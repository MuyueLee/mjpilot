"""agents.base — AI 代理的最小公共接口与 view 归一化。

口径：design/05-AI.md §1「AI 只是另一种操作来源」、design/11-模块接口.md `agents.base`。

```python
class Agent(Protocol):
    def decide(self, view: View) -> Action
```

三条硬约束（design/05 §1「不偷看」）：

1. `view` 只含该座位可见信息，AI 不得读对手手牌。本模块所有读取函数都不碰
   `players[*]['hand']`，`public_view()` 还会把对手 hand 整键剥掉做二次保险。
2. 动作 dict 与内核同源：``{'kind': 'discard', 'index': 3, 'tile': 4}``。
   design/03 的帧用 `tile`，CLI 用「第 n 张」，所以两个键都带上：
   `index` 按 `me.hand` 的地址口径（27 位计数 → 牌 id；id 列表 → 列表下标）。
   托管、人类、AI 都经 `Game.apply()` 校验（design/05 §4）。
3. view 的字段在实施期可能增补，读取一律走 `.get`，缺字段不报错、只降级。

`me.hand` 允许两种形态（两种都能被 `Game.view` 产出，见 design/02 §2）：
- 27 位计数数组（`len == 27`，各值 0..4）；
- 牌 id 列表（`len <= 14+kongs`，元素 0..26，升序或乱序均可）。
`hand_counts()` 统一成 27 位计数，`hand_index()` 反推动作里的 `index` 口径。
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from ..core.tiles import TILE_TYPES

View = dict[str, Any]
Action = dict[str, Any]

#: 只允许 AI 读的对手公开字段；`hand` 刻意不在其中。
PUBLIC_PLAYER_KEYS: tuple[str, ...] = (
    'seat', 'nick', 'name', 'hand_count', 'melds', 'missing',
    'out', 'won', 'river', 'discards', 'hosted',
)

#: `actions` 里可能出现的动作名（design/02 §4 + design/03 声明窗口的合并写法）。
ACTION_KINDS: tuple[str, ...] = (
    'win', 'kong_an', 'kong_add', 'kong_direct', 'kong', 'pung', 'discard', 'pass',
)


@runtime_checkable
class Agent(Protocol):
    """AI 代理：同一 `decide(view)` 接口，供 LocalDriver / ServerDriver 托管调用。"""

    def decide(self, view: View) -> Action:
        """按该座位可见信息返回一个动作 dict。"""
        ...


# --------------------------------------------------------------------------
# 低层读取
# --------------------------------------------------------------------------

def _raw(obj: Any, key: str, default: Any = None) -> Any:
    """dict / 对象两态取字段，缺字段返回 default。"""
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def action_kind(action: Any) -> str:
    """动作（str 或 dict）-> 归一化动作名；无法识别返回 ''。"""
    if isinstance(action, str):
        return action.strip().lower()
    kind = _raw(action, 'kind', _raw(action, 'type', ''))
    return str(kind or '').strip().lower()


def public_view(view: View) -> dict:
    """剥掉对手手牌后的 view 副本（不偷看的第二道保险）。

    `me.hand` 保留；`players[*]['hand']`（以及任何非公开键 `hand`）一律删除。
    其它未知字段原样透传，避免与内核新增字段打架。
    """
    if not isinstance(view, dict):
        return view
    out = dict(view)
    players = view.get('players')
    if isinstance(players, list):
        out['players'] = [
            {k: v for k, v in p.items() if k != 'hand'} if isinstance(p, dict) else p
            for p in players
        ]
    me = view.get('me')
    if isinstance(me, dict):
        out['me'] = dict(me)
    return out


def me_of(view: View) -> dict:
    return _raw(view, 'me', {}) or {}


def seat_of(view: View) -> int | None:
    seat = _raw(me_of(view), 'seat')
    return seat if isinstance(seat, int) else None


def hand_raw(view: View) -> Any:
    """`me.hand` 原始值；兼容 counts/tiles/手牌别名。"""
    me = me_of(view)
    for key in ('hand', 'hand_counts', 'tiles', 'counts'):
        val = _raw(me, key)
        if val is not None:
            return val
    return []


def _is_counts(seq: Any) -> bool:
    """27 位计数判定：长度 27、值域 0..4、总量不超过一局手牌上限。"""
    if not isinstance(seq, (list, tuple)) or len(seq) != TILE_TYPES:
        return False
    total = 0
    for x in seq:
        if not isinstance(x, int) or isinstance(x, bool) or not 0 <= x <= 4:
            return False
        total += x
    return total <= 18


def hand_counts(view: View) -> list[int]:
    """`me.hand` -> 27 位计数（两种 view 形态都支持）。"""
    raw = hand_raw(view)
    if isinstance(raw, dict):  # {'counts': [...]} / {'tiles': [...]}
        raw = raw.get('counts', raw.get('tiles', []))
    if _is_counts(raw):
        return [int(x) for x in raw]
    out = [0] * TILE_TYPES
    for t in raw or ():
        if isinstance(t, int) and not isinstance(t, bool) and 0 <= t < TILE_TYPES:
            out[t] += 1
    return out


def hand_tiles(view: View) -> list[int]:
    """`me.hand` -> 升序牌 id 列表。"""
    c = hand_counts(view)
    return [t for t in range(TILE_TYPES) for _ in range(c[t])]


def hand_count(view: View) -> int:
    """手牌张数；只有 `hand_count` 字段时退用它。"""
    counts = hand_counts(view)
    n = sum(counts)
    if n:
        return n
    val = _raw(me_of(view), 'hand_count')
    return val if isinstance(val, int) else 0


def missing_of(view: View) -> int | None:
    """本座定缺花色（0 条 / 1 筒 / 2 万）；未定缺返回 None。"""
    val = _raw(me_of(view), 'missing')
    if isinstance(val, int) and not isinstance(val, bool) and 0 <= val < 3:
        return val
    if isinstance(val, str) and val in ('条', '筒', '万'):
        return '条筒万'.index(val)
    return None


def meld_kind(meld: Any) -> str:
    return str(_raw(meld, 'kind', '') or '').lower()


def meld_tile(meld: Any) -> int | None:
    val = _raw(meld, 'tile', _raw(meld, 'id'))
    if isinstance(val, int) and not isinstance(val, bool) and 0 <= val < TILE_TYPES:
        return val
    return None


def melds_of(view: View, seat: int | None = None) -> list:
    """某座位（默认自己）的明牌列表。"""
    if seat is None or seat == seat_of(view):
        return list(_raw(me_of(view), 'melds', []) or [])
    for p in players(view):
        if _raw(p, 'seat') == seat:
            return list(_raw(p, 'melds', []) or [])
    return []


def players(view: View) -> list:
    return list(_raw(view, 'players', []) or [])


def is_me(player: Any, view: View) -> bool:
    seat = _raw(player, 'seat')
    mine = seat_of(view)
    return mine is not None and seat == mine


def opponents(view: View) -> list:
    """未出局、未胡的对手座位（不含自己）。"""
    out = []
    for p in players(view):
        if is_me(p, view):
            continue
        if _raw(p, 'out', False) or _raw(p, 'won', False):
            continue
        out.append(p)
    return out


def actions_of(view: View) -> list[str]:
    """该座位当前合法动作名列表（去重、保序）；兼容 `options` 别名与 dict 动作。"""
    raw = _raw(view, 'actions')
    if raw is None:
        raw = _raw(view, 'options')
    kinds: list[str] = []
    for a in raw or ():
        kind = action_kind(a)
        if kind and kind not in kinds:
            kinds.append(kind)
    return kinds


def wall_left(view: View) -> int:
    val = _raw(view, 'wall_left', _raw(view, 'wall_remaining', 0))
    return val if isinstance(val, int) and val >= 0 else 0


def _tile_list(raw: Any) -> list[int]:
    """把牌河/明牌的各种写法摊平成 id 列表。"""
    out: list[int] = []
    if isinstance(raw, dict):
        for val in raw.values():
            out.extend(_tile_list(val))
        return out
    if isinstance(raw, (list, tuple)):
        for item in raw:
            if isinstance(item, int) and not isinstance(item, bool):
                if 0 <= item < TILE_TYPES:
                    out.append(item)
            elif isinstance(item, dict) or hasattr(item, 'tile'):
                t = meld_tile(item)
                if t is not None:
                    out.append(t)
        return out
    if isinstance(raw, int) and not isinstance(raw, bool) and 0 <= raw < TILE_TYPES:
        out.append(raw)
    return out


def river_tiles(view: View) -> list[int]:
    """全场牌河（自己的 + 对手的）摊平成 id 列表。"""
    tiles = _tile_list(_raw(view, 'river', []))
    if tiles:
        return tiles
    for p in players(view):
        tiles.extend(_tile_list(_raw(p, 'river', _raw(p, 'discards', []))))
    return tiles


def _rows_river(view: View, seat: Any) -> list[int]:
    """从 `river_rows` 里还原某座位打过的牌（内核真实产出的唯一带归属的牌河）。

    `river_rows` 每巡一行，每项是 `(seat, tile, tag[, by])`：tag 为空是普通弃牌，
    `碰/杠/胡` 表示这张已被谁拿走。对被拿走的牌，**它仍然是该家打过的牌**，
    所以现物与筋牌判定照样算它。
    """
    out: list[int] = []
    rows = _raw(view, 'river_rows')
    if not isinstance(rows, (list, tuple)):
        return out
    for row in rows:
        for item in row if isinstance(row, (list, tuple)) else ():
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                if item[0] != seat:
                    continue
                t = item[1]
                if isinstance(t, int) and not isinstance(t, bool) and 0 <= t < TILE_TYPES:
                    out.append(t)
    return out


def player_river(view: View, player: Any) -> list[int]:
    """单个座位的牌河：优先用该家自带 river，其次全局带头字段，最后查 `river_rows`。"""
    tiles = _tile_list(_raw(player, 'river', _raw(player, 'discards', [])))
    if tiles or is_me(player, view):
        return tiles
    seat = _raw(player, 'seat')
    river = _raw(view, 'river')
    if isinstance(river, dict):
        got = _tile_list(river.get(seat, river.get(str(seat), [])))
        if got:
            return got
    elif isinstance(river, list):
        picked = []
        for item in river:
            if isinstance(item, dict) and _raw(item, 'seat') == seat:
                t = meld_tile(item)
                if t is not None:
                    picked.append(t)
        if picked:
            return picked
    return _rows_river(view, seat)


def river_attributed(view: View) -> bool:
    """牌河能否按座位归属（每家自带 river/discards，或全局 river 带 seat）。

    合并牌河（只有牌 id、没有 seat）无法归属，危险度里的「某家打过这张」
    与筋牌判定只能降权近似，见 `agents.rule_ai.danger`。
    """
    for p in players(view):
        if _raw(p, 'river') is not None or _raw(p, 'discards') is not None:
            return True
    rows = _raw(view, 'river_rows')
    if isinstance(rows, (list, tuple)):          # 内核 view 走这条：每项带 seat
        for row in rows:
            for item in row if isinstance(row, (list, tuple)) else ():
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    return True
    river = _raw(view, 'river')
    if isinstance(river, dict):
        return True
    if isinstance(river, list):
        return any(isinstance(item, dict) and _raw(item, 'seat') is not None
                   for item in river)
    return False


def visible_outside(view: View) -> list[int]:
    """已落明的牌（牌河 + 所有明牌），**不含**自家手牌。

    design/05 §2 口径修正：可见牌只算手牌外部，用于剩余张数与危险度。
    """
    seen = list(river_tiles(view))
    for p in players(view):
        for m in _raw(p, 'melds', []) or []:
            t = meld_tile(m)
            if t is not None:
                seen.append(t)
    for m in _raw(me_of(view), 'melds', []) or []:
        t = meld_tile(m)
        if t is not None:
            seen.append(t)
    return seen


def _claim_value(val: Any, me_seat: int | None, plain_ok: bool) -> int | None:
    """从一个候选字段里取「待响应弃牌」；拿不准就返回 None（宁可过，不可非法）。"""
    if isinstance(val, dict):
        seat = val.get('seat')
        if seat is None:
            seat = val.get('from_seat', val.get('from'))
        if seat is not None and me_seat is not None and seat == me_seat:
            return None                      # 自己的弃牌，不是可响应对象
        return meld_tile(val)
    if isinstance(val, int) and not isinstance(val, bool):
        return val if plain_ok and 0 <= val < TILE_TYPES else None
    if isinstance(val, (list, tuple)) and plain_ok:
        tiles = _tile_list(val)
        if len(tiles) == 1:
            return tiles[0]
    return None


def claim_tile(view: View) -> int | None:
    """待响应的那张弃牌（响应窗口里发起碰/杠/胡的对象）。

    只认显式字段：`window_tile` / `claim` / `last_discard` / `last` / `discard`，
    带 `seat` 时排除自己。`pending`（design/02 §4 是「有合法响应的座位列表」）刻意不读，
    避免把座位号当成牌 id。拿不到就返回 None——碰杠宁可过，不可给出非法动作。

    ``window_tile`` 是内核 ``Game.view()`` 实际给出的字段；早年只认
    ``claim/last_discard/...``，导致 AI 在真实对局里**永远碰不到牌**，
    只能过——碰/直杠/贴杠/杠分转移全部失效。
    """
    me_seat = seat_of(view)
    for holder in (view, me_of(view)):
        for key in ('window_tile', 'claim', 'last_discard', 'last', 'discard'):
            t = _claim_value(_raw(holder, key), me_seat, True)
            if t is not None:
                return t
    return None


def hand_index(view: View, tile: int) -> int:
    """动作里的 `index`：counts 形态 = 牌 id；id 列表形态 = 列表下标。"""
    raw = hand_raw(view)
    if _is_counts(raw):
        return tile
    seq = list(raw or ())
    try:
        return seq.index(tile)
    except ValueError:
        return tile


def make_action(kind: str, tile: int | None = None, view: View | None = None) -> Action:
    """构造动作 dict，discard 带三套口径，谁读都不歧义：

    - `tile`：牌 id（design/03 的帧口径，`apply()` 直接可用）；
    - `index`：`me.hand` 的地址（counts → 牌 id；id 列表 → 列表下标）；
    - `pos`：按升序手牌列表的第几张（CLI「1..9 选第 n 张」口径）。
    """
    act: Action = {'kind': kind}
    if tile is not None:
        act['tile'] = tile
        if kind == 'discard' and view is not None:
            act['index'] = hand_index(view, tile)
            tiles = hand_tiles(view)
            act['pos'] = tiles.index(tile) if tile in tiles else act['index']
    return act


__all__ = [
    'Agent', 'View', 'Action', 'PUBLIC_PLAYER_KEYS', 'ACTION_KINDS',
    'action_kind', 'public_view', 'me_of', 'seat_of', 'hand_raw', 'hand_counts',
    'hand_tiles', 'hand_count', 'missing_of', 'meld_kind', 'meld_tile',
    'melds_of', 'players', 'opponents', 'is_me', 'actions_of', 'wall_left',
    'river_tiles', 'player_river', 'river_attributed', 'visible_outside',
    '_rows_river',
    'claim_tile',
    'hand_index', 'make_action',
]
