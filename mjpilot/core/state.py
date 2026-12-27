"""对局状态机（v7 §1.1 §1.10 §1.11 §2.3 §2.4 §6.1.2 §6.4）。

纯内存、无 IO；所有随机只来自 ``self.rng``（种子可复现）。
对外只有四个入口：``Game(seed, rules)`` / ``actions(seat)`` / ``apply(seat, action)`` / ``view(seat)``。
"""
from __future__ import annotations

import random
from collections import Counter
from dataclasses import asdict, dataclass, field

from .errors import Err
from .hu import HuResult, analyze_hu, size_check, void_check, waiting
from .rules import DEFAULT_RULES, Rules
from .tiles import TILE_TYPES, tname
from .clock import default_clock, read_clock

SEATS = ('东', '南', '西', '北')
KONG_KINDS = ('kong_direct', 'kong_add', 'kong_an')
MELD_CN = {'pung': '碰', 'kong_direct': '杠', 'kong_add': '杠', 'kong_an': '暗杠'}
ACTION_CN = {'discard': '打出', 'pung': '碰', 'kong_direct': '杠', 'kong_add': '杠',
             'kong_an': '暗杠', 'win': '胡', 'pass': '过', 'miss': '定缺'}


@dataclass
class Meld:
    kind: str
    tile: int
    from_seat: int | None = None

    @property
    def size(self) -> int:
        return 3 if self.kind == 'pung' else 4


@dataclass
class Player:
    seat: int
    hand: list[int] = field(default_factory=lambda: [0] * TILE_TYPES)
    melds: list[Meld] = field(default_factory=list)
    missing: int | None = None
    won: bool = False
    win_tile: int | None = None
    win_from: int | None = None
    hosted: bool = False
    out: bool = False
    draws: int = 0          # 本局摸牌次数，用于天胡/地胡判定
    kong_draw: bool = False     # 手里的这张是杠后补牌
    last_draw_was_end: bool = False   # 最近一次摸的是牌墙最后一张
    exchange_tiles: list[int] | None = None   # 换三张已选的三张牌 id

    @property
    def hand_count(self) -> int:
        return sum(self.hand)

    @property
    def meld_count(self) -> int:
        return sum(m.size for m in self.melds)

    @property
    def kong_count(self) -> int:
        return sum(1 for m in self.melds if m.kind in KONG_KINDS)

    @property
    def f(self) -> int:
        return len(self.melds)

    def residue(self, void: int | None = None) -> int:
        v = self.missing if void is None else void
        if v is None:
            return 0
        return sum(self.hand[v * 9:v * 9 + 9])

    def copy_hand(self) -> list[int]:
        return list(self.hand)


class Game:
    def __init__(self, seed: int = 0, rules=DEFAULT_RULES, *, dealer: int = 0,
                 nicks: list[str] | None = None, clock=None, rng=None):
        self.rules = rules
        self.seed = int(seed) & 0xFFFFFFFF
        self.clock = clock if clock is not None else default_clock()
        self.rng = rng if rng is not None else random.Random(self.seed)
        self.round = 1
        self.dealer = dealer % rules.seat_count
        self.players = [Player(seat=i) for i in range(rules.seat_count)]
        self.nicks = nicks or [SEATS[i] for i in range(rules.seat_count)]
        self.wall: list[int] = []
        self.river: list[int] = []          # 扁平牌河（兼容旧接口）
        self.river_rows: list[list[tuple[int, int]]] = []   # 每巡一行：[(seat, tile)]
        self.discard_counts = [0] * rules.seat_count
        self.events: list[dict] = []
        self.phase = 'deal'
        self.turn = self.dealer
        self.drawn: int | None = None
        self.pending: list[int] = []          # 尚未响应的座位
        self.responded: dict[int, str] = {}   # 已响应座位 -> 动作
        self._window_options: dict[int, list[str]] = {}
        self.window_tile: int | None = None
        self.window_from: int | None = None
        self.window_deadline: float | None = None
        self.window_seconds = 8.0
        self.kong_log: list[dict] = []
        self._pending_kong: dict[int, int] = {}   # 座位 -> kong_log 下标（杠后待打）
        self._discard_from_kong: int | None = None  # 这张弃牌是「杠后打的」
        self._rob_kong_seat: int | None = None      # 正在被抢杠的座位
        self.win_log: list[dict] = []
        self.settle_ledger: list[dict] = []   # 结算逐笔明细（分-原因-谁给谁）
        self.multi_ron_log: list[dict] = []   # 一炮多响记录（下一局庄家判定用）
        self.over = False
        self.delta: dict[int, int] = {}
        self._build_wall()
        self._deal()
        # 换三张在定缺之前；关闭时保持 v7 口径，直接进入定缺。
        self.phase = 'exchange' if self.rules.exchange_three else 'miss'
        self._emit({'e': 'deal', 'dealer': self.dealer})

    # ---------------------------------------------------------------- 发牌
    def _build_wall(self) -> None:
        w = []
        for t in range(TILE_TYPES):
            w.extend([t] * 4)
        self.rng.shuffle(w)
        self.wall = w

    def _deal(self) -> None:
        """v7 §1.1：每次摸 4 张共 3 轮；第 4 轮庄家 2 张、其余各 1 张。

        结果：庄家 14 张、其余 13 张，牌墙剩 108-53=55 张。
        """
        n = self.rules.seat_count
        for _ in range(3):
            for i in range(n):
                seat = (self.dealer + i) % n
                for _ in range(4):
                    self.players[seat].hand[self.wall.pop()] += 1
        for i in range(n):
            seat = (self.dealer + i) % n
            take = 2 if seat == self.dealer else 1
            for _ in range(take):
                self.players[seat].hand[self.wall.pop()] += 1
        # 庄家起手 14 张视为"已摸"，第一步直接打
        self.drawn = None
        self.turn = self.dealer

    # ---------------------------------------------------------------- 工具
    def _emit(self, ev: dict) -> None:
        ev.setdefault('seq', len(self.events) + 1)   # 1 起，便于落库
        self.events.append(ev)

    def seat_name(self, seat: int) -> str:
        return self.nicks[seat] if seat < len(self.nicks) else SEATS[seat]

    @property
    def wall_left(self) -> int:
        return len(self.wall)

    def alive(self) -> list[int]:
        return [p.seat for p in self.players if not p.out]

    def _melds(self, seat: int) -> list[Meld]:
        return self.players[seat].melds

    def _void(self, seat: int) -> int | None:
        return self.players[seat].missing

    def _can_touch(self, seat: int, tile: int) -> bool:
        v = self.players[seat].missing
        return v is None or tile // 9 != v

    # ---------------------------------------------------------------- 动作
    def actions(self, seat: int) -> list[str]:
        if self.over or not 0 <= seat < len(self.players):
            return []
        p = self.players[seat]
        if p.out or p.won:
            return []
        if self.phase == 'exchange':
            return ['exchange'] if p.exchange_tiles is None else []
        if self.phase == 'miss':
            return ['miss'] if p.missing is None else []
        if self.phase == 'window':
            if seat not in self.pending:
                return []
            return list(self._window_options.get(seat, []))
        if self.phase != 'play' or seat != self.turn:
            return []
        return self._self_options(seat)

    def _self_options(self, seat: int) -> list[str]:
        p = self.players[seat]
        opts = ['discard']
        if p.hand == [0] * TILE_TYPES and not p.melds:
            return []
        # 暗杠：手里 4 张且非缺门
        for t in range(TILE_TYPES):
            if p.hand[t] == 4 and self._can_touch(seat, t):
                opts.append('kong_an')
                break
        # 贴杠：已碰该牌且手里有第 4 张
        for m in p.melds:
            if m.kind == 'pung' and p.hand[m.tile] >= 1 and self._can_touch(seat, m.tile):
                opts.append('kong_add')
                break
        if self.wall_left == 0:
            opts = [o for o in opts if o not in ('kong_an', 'kong_add')]
        # 只有「刚摸进一张」才可能自摸胡：碰/杠（不含补牌）之后不能直接胡。
        # 庄家起手 14 张未摸也算，用于天胡。
        just_drew = self.drawn is not None
        dealer_opening = (seat == self.dealer and not self.river
                          and not p.melds and p.hand_count == 14)
        if p.missing is not None and (just_drew or dealer_opening):
            r = self._win_result(seat, self.drawn, None, True)
            if r.allowed(self.rules.no_ping_hu, selfdraw=True):
                opts.append('win')
        return opts

    def apply(self, seat: int, action: dict | str) -> list[dict]:
        if isinstance(action, str):
            action = {'kind': action}
        kind = (action or {}).get('kind')
        if self.over:
            raise Err('E_OVER', '本局已结束')
        opts = self.actions(seat)
        if not opts:
            raise Err('E_NOT_YOUR_TURN', '现在不该你动')
        if kind not in opts:
            raise Err('E_ILLEGAL', f'不能{"、".join(ACTION_CN.get(k, k) for k in opts)}')
        before = len(self.events)
        if self.phase == 'exchange':
            self._do_exchange(seat, action)
        elif self.phase == 'miss':
            self._do_miss(seat, action)
        elif self.phase == 'window':
            self._do_respond(seat, action)
        else:
            self._do_turn(seat, action)
        return self.events[before:]

    # ---------------------------------------------------------------- 换三张
    def _do_exchange(self, seat: int, action: dict) -> None:
        """收下一家的三张同花色牌；四家都选定后一次性按逆时针下家交换。

        规则口径：
        - 每人恰好 3 张，花色完全相同（不能混花色）；
        - 选定期间不公开牌面（事件只报座位）；
        - seat -> seat+1（东→南→西→北→东），与摸牌方向一致；
        - 交换完成才进入定缺，定缺时可按换到的新手牌重新决策。
        """
        p = self.players[seat]
        tiles = action.get('tiles')
        if tiles is None:
            tiles = action.get('hand_tiles')
        if not isinstance(tiles, (list, tuple)) or len(tiles) != 3:
            raise Err('E_BAD_EXCHANGE', '换三张必须恰好选择 3 张牌')
        picked: list[int] = []
        for t in tiles:
            if isinstance(t, bool) or not isinstance(t, int) or not 0 <= t < TILE_TYPES:
                raise Err('E_BAD_TILE', f'{t!r} 不是合法牌')
            picked.append(t)
        if len({t // 9 for t in picked}) != 1:
            raise Err('E_BAD_EXCHANGE', '换三张的三张牌必须同一花色')
        need = Counter(picked)
        for t, n in need.items():
            if p.hand[t] < n:
                raise Err('E_BAD_TILE', f'{tname(t)} 张数不足')
        p.exchange_tiles = picked
        self._emit({'e': 'exchange_set', 'seat': seat})
        if all(q.exchange_tiles is not None for q in self.players):
            self._resolve_exchange()

    def _resolve_exchange(self) -> None:
        """四家同时交付：先逐家扣除，再按 seat+1 发给下家。"""
        offers = [list(p.exchange_tiles or []) for p in self.players]
        for p, tiles in zip(self.players, offers):
            for t in tiles:
                p.hand[t] -= 1
        n = self.rules.seat_count
        for seat, tiles in enumerate(offers):
            receiver = (seat + 1) % n
            for t in tiles:
                self.players[receiver].hand[t] += 1
        for p in self.players:
            p.exchange_tiles = None
        self.phase = 'miss'
        self.turn = self.dealer
        self._emit({'e': 'exchange_done', 'direction': 'next', 'seats': n})

    # ---------------------------------------------------------------- 定缺
    def _do_miss(self, seat: int, action: dict) -> None:
        suit = action.get('suit')
        if suit is None:
            suit = action.get('missing')
        if isinstance(suit, str):
            suit = {'条': 0, '筒': 1, '万': 2, 'T': 0, 'G': 1, 'W': 2}.get(suit[0].upper() if suit else '', None)
        if suit not in (0, 1, 2):
            raise Err('E_BAD_SUIT', '定缺只能是 条/筒/万')
        self.players[seat].missing = int(suit)
        self._emit({'e': 'miss_set', 'seat': seat, 'suit': int(suit)})
        if all(p.missing is not None for p in self.players if not p.out):
            self.phase = 'play'
            self.turn = self.dealer
            self._emit({'e': 'miss_done'})

    # ---------------------------------------------------------------- 自己回合
    def _do_turn(self, seat: int, action: dict) -> None:
        p = self.players[seat]
        kind = action['kind']
        if kind == 'win':
            self._declare_win(seat, self.drawn, from_seat=None, selfdraw=True)
            if not self.over:
                self._next_turn(seat)          # 胡后摸牌权交给逆时针下家
            return
        if kind == 'kong_an':
            tile = action.get('tile')
            if tile is None:
                tile = next(t for t in range(TILE_TYPES)
                            if p.hand[t] == 4 and self._can_touch(seat, t))
            p.hand[tile] -= 4
            p.melds.append(Meld('kong_an', tile, seat))
            self._kong_score(seat, 'kong_an', tile, None)
            self._emit({'e': 'kong', 'seat': seat, 'kind': 'kong_an', 'tile': tile})
            self._supplement(seat)
            return
        if kind == 'kong_add':
            tile = action.get('tile')
            if tile is None:
                tile = next(m.tile for m in p.melds
                            if m.kind == 'pung' and p.hand[m.tile] >= 1)
            robbers = self._robbers(seat, tile)
            if robbers:
                # 抢杠胡：原杠不成立，直接按点炮结算（v7 §1.10）
                self._rob_kong_seat = seat
                self.players[seat].hand[tile] -= 1
                for w in robbers:
                    self._declare_win(w, tile, from_seat=seat, selfdraw=False)
                self._rob_kong_seat = None
                self.phase = 'play'
                if not self.over:
                    self._next_turn(robbers[-1])
                return
            for i, m in enumerate(p.melds):
                if m.kind == 'pung' and m.tile == tile:
                    p.melds[i] = Meld('kong_add', tile, m.from_seat)
                    break
            p.hand[tile] -= 1
            self._kong_score(seat, 'kong_add', tile, None)
            self._emit({'e': 'kong', 'seat': seat, 'kind': 'kong_add', 'tile': tile})
            self._supplement(seat)
            return
        # discard
        hand = p.copy_hand()                       # 摸到的牌已在手里
        tile = action.get('tile')
        if tile is None:
            idx = action.get('index')
            if idx is None:
                raise Err('E_BAD_TILE', '没指定打哪张')
            ids = [t for t in range(TILE_TYPES) for _ in range(hand[t])]
            if not 0 <= idx < len(ids):
                raise Err('E_BAD_TILE', f'没有第 {idx + 1} 张牌')
            tile = ids[idx]
        if not 0 <= tile < TILE_TYPES or hand[tile] <= 0:
            raise Err('E_BAD_TILE', f'{tname(tile)} 不在手里')
        hand[tile] -= 1
        p.hand = hand
        self.drawn = None
        p.kong_draw = False                     # 牌已打出，补牌标记作废
        # 若这一张是「刚开完杠打出来的」，记下来等着判杠上炮
        self._discard_from_kong = seat if seat in self._pending_kong else None
        self.river.append(tile)
        active = [p.seat for p in self.players if not p.won and not p.out]
        row = min((self.discard_counts[s] for s in active), default=0)  # 只看还在打的人
        while len(self.river_rows) <= row:
            self.river_rows.append([])
        self.river_rows[row].append((seat, tile, ''))   # tag: '' / 碰 / 杠 / 胡
        self.discard_counts[seat] += 1
        self._emit({'e': 'discard', 'seat': seat, 'tile': tile,
                    'round': row + 1})
        self._open_window(seat, tile)

    # ---------------------------------------------------------------- 响应窗口
    def _robbers(self, kong_seat: int, tile: int) -> list[int]:
        """贴杠时能抢杠胡的座位（只看胡，且必须有真胡型）。"""
        out = []
        for s in self.alive():
            if s == kong_seat or self.players[s].won or self.players[s].out:
                continue
            if not self._can_touch(s, tile):
                continue
            r = self._win_result(s, tile, kong_seat, False, rob_kong=True)
            if r.allowed(self.rules.no_ping_hu):
                out.append(s)
        if not out:
            return []
        return sorted(out)[:1] if not self.rules.multi_ron else out

    def _responses(self, seat: int, tile: int, from_seat: int | None = None) -> list[str]:
        p = self.players[seat]
        if p.out or p.won or not self._can_touch(seat, tile):
            return []
        opts = []
        r = self._win_result(seat, tile, from_seat, False)
        if r.allowed(self.rules.no_ping_hu):
            opts.append('win')
        if p.hand[tile] >= 2:
            opts.append('pung')
        if p.hand[tile] >= 3 and self.wall_left > 0:
            opts.append('kong_direct')
        return opts

    def _open_window(self, from_seat: int, tile: int) -> None:
        cands = {s: self._responses(s, tile, from_seat) for s in self.alive() if s != from_seat}
        cands = {s: o for s, o in cands.items() if o}
        if not cands:
            self._next_turn(from_seat)
            return
        self.phase = 'window'
        self.window_tile = tile
        self.window_from = from_seat
        self.pending = sorted(cands)
        self.responded = {}
        self._window_options = {s: o + ['pass'] for s, o in cands.items()}
        self.window_deadline = read_clock(self.clock) + self.window_seconds
        for s in self.pending:
            self._emit({'e': 'claim_req', 'seat': s, 'tile': tile, 'from': from_seat,
                        'options': list(self._window_options[s])})

    def _do_respond(self, seat: int, action: dict) -> None:
        kind = action['kind']
        self.responded[seat] = kind
        if seat in self.pending:
            self.pending.remove(seat)
        self._emit({'e': 'pass' if kind == 'pass' else 'claim_hold', 'seat': seat})
        if not self.pending:
            self._resolve_window()

    def _resolve_window(self) -> None:
        tile = self.window_tile
        from_seat = self.window_from
        acts = dict(self.responded)
        winners = [s for s, a in acts.items() if a == 'win']
        self.pending = []
        self.responded = {}
        self._window_options = {}
        self.window_deadline = None
        if winners:
            if not self.rules.multi_ron:
                winners = winners[:1]
            if len(winners) >= 2:                  # 一炮双响/三响：点炮者下局做庄
                self.multi_ron_log.append({'kind': 'discard', 'from': from_seat,
                                           'tile': tile, 'winners': list(winners)})
            for w in winners:
                self._declare_win(w, tile, from_seat=from_seat, selfdraw=False)
            # 杠上炮：只有**这张弃牌**的胡牌者拿该杠收入（一炮多响时平分）；
            # 不能按「本局所有胡牌者」分，后者会把后来自摸的人也算进去。
            self._mark_kong_transfer(from_seat, tile, winners)
            self.phase = 'play'
            if not self.over:
                # v7 §2.3.4：摸牌权交给胡牌者逆时针下家（不是放炮者的下家）
                self._next_turn(winners[-1])
            return
        for kind in ('kong_direct', 'pung'):
            who = [s for s, a in acts.items() if a == kind]
            if not who:
                continue
            s = who[0]
            p = self.players[s]
            p.hand[tile] -= 2 if kind == 'pung' else 3
            p.melds.append(Meld(kind, tile, from_seat))
            self._take_from_river(tile, '碰' if kind == 'pung' else '杠', s)
            self._emit({'e': 'claim', 'seat': s, 'kind': kind, 'tile': tile, 'from': from_seat})
            # 杠后打出的这张被碰/杠走，它已经是过去时：清掉开杠者的
            # 待转移标记，避免同一家下一次普通弃牌被误判成杠上炮。
            self._pending_kong.pop(from_seat, None)
            self._discard_from_kong = None
            if kind == 'kong_direct':
                self._kong_score(s, 'kong_direct', tile, from_seat)
                self._supplement(s)
            else:
                self.phase = 'play'
                self.turn = s
                self.drawn = None
            return
        self.phase = 'play'
        self._next_turn(from_seat)

    def _mark_kong_transfer(self, from_seat: int, tile: int | None,
                            winners: list[int]) -> None:
        """记录「杠后打出的这张牌被谁胡了」；仅这些座位接收该杠收入。"""
        if not winners or self._discard_from_kong != from_seat:
            return
        idx = self._pending_kong.pop(from_seat, None)
        if idx is None or not 0 <= idx < len(self.kong_log):
            return
        record = self.kong_log[idx]
        record['transfer'] = True
        record['to'] = [int(w) for w in winners]
        for w in winners:
            self._emit({'e': 'kong_transfer', 'seat': from_seat,
                        'to': int(w), 'tile': tile})

    def current_round(self) -> int:
        """当前巡数：只看仍在行牌的人，已胡者的计数会冻住。"""
        active = [p.seat for p in self.players if not p.won and not p.out]
        if not active:
            return max(1, len(self.river_rows))
        return min(self.discard_counts[s] for s in active) + 1

    def _take_from_river(self, tile: int, tag: str = '取', by: int | None = None) -> None:
        """牌被碰/杠/胡走：从扁平牌河摘掉一张，巡行里保留并打标记。

        扁平牌河只列「还在场上」的牌；巡行是叙事，保留被打断的那张并标注，
        否则碰/杠/胡一打断，读者就看不出这一巡发生了什么。

        **一炮多响只摘一张**：多家胡同一张实体牌时，第一次调用打标记并从牌河摘除，
        后续调用只把赢家追加到同一标记上，绝不能重复摘除同款牌的其它弃张。
        """
        target = None
        for row in reversed(self.river_rows):
            for i in range(len(row) - 1, -1, -1):
                cur = row[i]
                if cur[1] != tile:
                    continue
                if not cur[2]:
                    target = (row, i)
                    break
                if cur[2] == tag == '胡' and len(cur) > 3:
                    prev = cur[3]
                    seats = list(prev) if isinstance(prev, (list, tuple)) else [prev]
                    if by is not None and by not in seats:
                        seats.append(by)
                    row[i] = (cur[0], tile, tag, list(seats))
                    return                     # 同一张实体牌，不重复摘除
            if target:
                break
        if target is None:
            return
        row, i = target
        row[i] = (row[i][0], tile, tag, by)
        for k in range(len(self.river) - 1, -1, -1):
            if self.river[k] == tile:
                self.river.pop(k)
                return

    def _next_turn(self, from_seat: int) -> None:
        # 这一张没人胡 → 该家「杠后打牌」的转移窗口关闭
        self._pending_kong.pop(from_seat, None)
        self._discard_from_kong = None
        self.phase = 'play'
        if self._check_end():
            return
        seat = from_seat
        for _ in range(self.rules.seat_count):
            seat = (seat + 1) % self.rules.seat_count
            if not self.players[seat].out and not self.players[seat].won:
                break
        self._draw_for(seat)

    def _draw_for(self, seat: int) -> None:
        self.players[seat].draws += 1
        if not self.wall:
            self._check_end(force=True)
            return
        tile = self.wall.pop(0)
        self.players[seat].hand[tile] += 1
        self.turn = seat
        self.drawn = tile
        self.phase = 'play'
        p = self.players[seat]
        p.kong_draw = False                     # 普通摸牌，不是杠后补牌
        p.last_draw_was_end = not self.wall     # 摸的是牌墙最后一张
        self._emit({'e': 'draw', 'seat': seat, 'tile': tile, 'left': len(self.wall)})

    def _supplement(self, seat: int) -> None:
        """杠后补牌：从牌墙尾取。"""
        if not self.wall:
            self._check_end(force=True)
            return
        tile = self.wall.pop()
        self.players[seat].hand[tile] += 1
        self.turn = seat
        self.drawn = tile
        self.phase = 'play'
        p = self.players[seat]
        p.kong_draw = True                      # 杠后补牌，自摸即「杠上开花」
        p.last_draw_was_end = not self.wall
        self._emit({'e': 'draw', 'seat': seat, 'tile': tile, 'left': len(self.wall), 'kong': True})

    def expire_window(self) -> list[dict]:
        """响应窗口超时：未响应者按「过」处理。返回新增事件。"""
        if self.phase != 'window' or not self.pending:
            return []
        before = len(self.events)
        for seat in list(self.pending):
            self.responded[seat] = 'pass'
            self.pending.remove(seat)
            self._emit({'e': 'pass', 'seat': seat, 'timeout': True})
        if not self.pending:
            self._resolve_window()
        return self.events[before:]

    # ---------------------------------------------------------------- 胡
    def _first_turn_bonus(self, seat: int, selfdraw: bool) -> str | None:
        """天胡：庄家起手即胡；地胡：闲家第一次摸牌即胡。均要求全桌无碰杠。"""
        if not selfdraw:
            return None
        if any(pl.melds for pl in self.players):
            return None
        p = self.players[seat]
        if p.draws > 1:
            return None
        if seat == self.dealer:
            if p.draws == 0 and not self.river:
                return '天胡'
        else:
            if p.draws == 1 and len(self.river) <= 1:
                return '地胡'
        return None

    def _win_result(self, seat: int, tile: int | None, from_seat: int | None,
                    selfdraw: bool, *, rob_kong: bool = False) -> HuResult:
        p = self.players[seat]
        void = p.missing if p.missing is not None else -1
        new_tile = None if selfdraw else tile
        # 先确认成牌，再计天胡、地胡等局势番，避免起手未成牌也能胡。
        base = analyze_hu(p.hand, p.melds, void, new_tile=new_tile)
        if not base.ok:
            return base
        flags = ['自摸'] if selfdraw else []
        first = self._first_turn_bonus(seat, selfdraw)
        if first:
            flags.append(first)
        if selfdraw and self.drawn is not None:
            if p.kong_draw:
                flags.append('杠上开花')
            if p.last_draw_was_end:
                flags.append('海底捞月')
        elif not selfdraw and from_seat is not None:
            src = self.players[from_seat]
            if src.last_draw_was_end:
                flags.append('海底炮')          # 放炮者刚摸的是牌墙最后一张
            if rob_kong or self._rob_kong_seat == from_seat:
                flags.append('抢杠胡')          # 这张是贴杠的那张，被抢
        if not flags or flags == ['自摸']:
            return base
        return analyze_hu(p.hand, p.melds, void, new_tile=new_tile, flags=tuple(flags))

    def _declare_win(self, seat: int, tile: int | None, from_seat: int | None, selfdraw: bool) -> None:
        p = self.players[seat]
        r = self._win_result(seat, tile, from_seat, selfdraw)
        if not r.allowed(self.rules.no_ping_hu, selfdraw=selfdraw):
            raise Err('E_NOT_WIN', r.err or '不满足胡牌条件')
        # 先算付款方：自摸向「此刻尚未胡牌者」收，点炮只向放炮者收
        if selfdraw:
            payers = [pl.seat for pl in self.players
                      if pl.seat != seat and not pl.won and not pl.out]
        else:
            payers = [from_seat] if from_seat is not None else []
        p.won = True
        p.win_tile = tile
        p.win_from = from_seat
        if tile is not None:
            if selfdraw:
                # 自摸：把胡的那张从手牌里单独拿出来（张数 -1，界面上显示「已胡 X」）
                if p.hand[tile] > 0:
                    p.hand[tile] -= 1
            elif self._rob_kong_seat is not None and self._rob_kong_seat == from_seat:
                pass                                    # 抢杠胡：这张来自贴杠，不在牌河里
            else:
                self._take_from_river(tile, '胡', seat)   # 点炮：从牌河收走，巡行标注「胡→赢家」
        rec = {'seat': seat, 'tile': tile, 'from': from_seat, 'selfdraw': selfdraw,
               'fan': r.capped, 'capped': r.capped, 'types': list(r.types), 'roots': r.roots,
               'payers': payers}
        self.win_log.append(rec)
        self._emit({'e': 'win', 'seat': seat, 'tile': tile, 'from': from_seat,
                    'selfdraw': selfdraw, 'types': list(r.types), 'fan': r.fan, 'capped': r.capped})
        self._check_end()

    def _check_end(self, force: bool = False) -> bool:
        if self.over:
            return True
        won = [p for p in self.players if p.won]
        if len(won) >= self.rules.seat_count - 1 or force or not self.wall:
            self.over = True
            self.phase = 'over'
            self._emit({'e': 'gameover', 'reason': 'liuju' if not won or len(won) < self.rules.seat_count - 1 else 'san_jia'})
            return True
        return False

    # ---------------------------------------------------------------- 杠分
    def _kong_score(self, seat: int, kind: str, tile: int, from_seat: int | None) -> None:
        alive = [s for s in self.alive() if s != seat and not self.players[s].won]
        if kind == 'kong_direct':
            payers = [from_seat] if from_seat is not None else []
            unit = self.rules.kong_direct
        elif kind == 'kong_add':
            payers = alive
            unit = self.rules.kong_add
        else:
            payers = alive
            unit = self.rules.kong_an
        rec = {'kind': kind, 'actor': seat, 'tile': tile,
               'payers': {p: unit for p in payers if p is not None and p != seat},
               'transfer': False}
        self.kong_log.append(rec)
        # 杠上炮的前提：该家开杠后打出的下一张被胡 → 这一杠的收入转移
        self._pending_kong[seat] = len(self.kong_log) - 1
        self._emit({'e': 'kong_score', 'kind': kind, 'seat': seat, 'tile': tile,
                    'payers': list(rec['payers']), 'unit': unit})

    # ---------------------------------------------------------------- 视图
    def view(self, seat: int, reveal: bool = False) -> dict:
        """reveal=True 或本局已结束时，各家的手牌 id 一并给出（结算展示用）。"""
        me = self.players[seat]
        players = []
        for p in self.players:
            players.append({
                'seat': p.seat,
                'nick': self.nicks[p.seat],
                'hand_count': p.hand_count,
                'meld_count': p.meld_count,
                'kong_count': p.kong_count,
                'missing': p.missing,
                'won': p.won,
                'win_tile': p.win_tile,
                'win_from': p.win_from,
                'hosted': p.hosted,
                'melds': [{'kind': m.kind, 'kind_cn': MELD_CN[m.kind], 'tile': m.tile,
                           'from': m.from_seat} for m in p.melds],
                **({'hand': [t for t in range(TILE_TYPES) for _ in range(p.hand[t])]}
                   if (reveal or self.over) else {}),
            })
        return {
            'room': getattr(self, 'room', 'LOCAL'),
            'round': self.round,
            'turn': self.turn,
            'phase': self.phase,
            'wall_left': self.wall_left,
            'your_turn': self.turn == seat and not self.over,
            'river': list(self.river),
            'river_rows': [list(r) for r in self.river_rows],
            'cur_round': max(1, len(self.river_rows)),   # 本巡 = 最后一行所属巡
            'cur_row': [list(r) for r in self.river_rows[-1:]],
            'players': players,
            'actions': self.actions(seat),
            'me': {
                'seat': seat,
                'hand': list(me.hand),
                'hand_count': me.hand_count,
                'meld_count': me.meld_count,
                'missing': me.missing,
                'residue': me.residue(),
                'exchange_selected': list(me.exchange_tiles or []),
                'melds': [{'kind': m.kind, 'kind_cn': MELD_CN[m.kind], 'tile': m.tile}
                          for m in me.melds],
            },
            'pending': list(self.pending),
            'window_tile': self.window_tile,
            'window_left': (max(0, int(round(self.window_deadline - read_clock(self.clock))))
                            if self.window_deadline is not None else None),
            'drawn': self.drawn,
        }

    def save_state(self) -> dict:
        """导出完整可恢复状态（含未公开手牌；只给受信存储/测试，不进 UI 状态）。"""
        clock = self.clock
        remaining = None
        if self.window_deadline is not None:
            remaining = max(0.0, float(self.window_deadline) - read_clock(clock))
        return {
            'state_version': 1,
            'seed': self.seed,
            'rules': self.rules.as_dict(),
            'round': self.round,
            'dealer': self.dealer,
            'nicks': list(self.nicks),
            'players': [asdict(p) for p in self.players],
            'wall': list(self.wall),
            'river': list(self.river),
            'river_rows': [[list(x) for x in row] for row in self.river_rows],
            'discard_counts': list(self.discard_counts),
            'events': list(self.events),
            'phase': self.phase,
            'turn': self.turn,
            'drawn': self.drawn,
            'pending': list(self.pending),
            'responded': {str(k): v for k, v in self.responded.items()},
            '_window_options': {str(k): list(v) for k, v in self._window_options.items()},
            'window_tile': self.window_tile,
            'window_from': self.window_from,
            'window_seconds': self.window_seconds,
            'window_remaining': remaining,
            'kong_log': list(self.kong_log),
            '_pending_kong': {str(k): v for k, v in self._pending_kong.items()},
            '_discard_from_kong': self._discard_from_kong,
            '_rob_kong_seat': self._rob_kong_seat,
            'win_log': list(self.win_log),
            'settle_ledger': list(self.settle_ledger),
            'multi_ron_log': list(self.multi_ron_log),
            'over': self.over,
            'delta': {str(k): v for k, v in self.delta.items()},
        }

    @classmethod
    def from_state(cls, data: dict, *, clock=None) -> 'Game':
        """从 save_state() 恢复；窗口剩余时间按当前时钟重新起算。"""
        if not isinstance(data, dict) or data.get('state_version') != 1:
            raise ValueError('不支持的 Game 状态版本')
        obj = cls.__new__(cls)
        obj.rules = Rules(**data['rules'])
        obj.seed = int(data['seed'])
        obj.clock = clock if clock is not None else default_clock()
        obj.rng = random.Random(obj.seed)
        obj.round = int(data['round'])
        obj.dealer = int(data['dealer'])
        obj.nicks = list(data['nicks'])
        obj.players = []
        for raw in data['players']:
            p = dict(raw)
            p['melds'] = [Meld(**m) for m in p.get('melds', [])]
            obj.players.append(Player(**p))
        obj.wall = list(data['wall'])
        obj.river = list(data['river'])
        obj.river_rows = [[tuple(x) for x in row] for row in data['river_rows']]
        obj.discard_counts = list(data['discard_counts'])
        obj.events = list(data['events'])
        obj.phase = data['phase']
        obj.turn = int(data['turn'])
        obj.drawn = data['drawn']
        obj.pending = list(data['pending'])
        obj.responded = {int(k): v for k, v in data['responded'].items()}
        obj._window_options = {int(k): list(v) for k, v in data['_window_options'].items()}
        obj.window_tile = data['window_tile']
        obj.window_from = data['window_from']
        obj.window_seconds = float(data['window_seconds'])
        remaining = data.get('window_remaining')
        obj.window_deadline = (read_clock(obj.clock) + float(remaining)
                               if remaining is not None else None)
        obj.kong_log = list(data['kong_log'])
        obj._pending_kong = {int(k): int(v) for k, v in data['_pending_kong'].items()}
        obj._discard_from_kong = data['_discard_from_kong']
        obj._rob_kong_seat = data['_rob_kong_seat']
        obj.win_log = list(data['win_log'])
        obj.settle_ledger = list(data['settle_ledger'])
        obj.multi_ron_log = list(data['multi_ron_log'])
        obj.over = bool(data['over'])
        obj.delta = {int(k): int(v) for k, v in data['delta'].items()}
        return obj

    def snapshot(self, seat: int) -> dict:
        v = self.view(seat)
        v['hand'] = list(self.players[seat].hand)
        return v

    # ---------------------------------------------------------------- 结算
    # ---------------------------------------------------------------- 流局判定
    def is_liuju(self) -> bool:
        """流局：牌墙摸完且不足三家胡（v7 §3.7）。"""
        return self.over and len(self.win_log) < self.rules.seat_count - 1

    def pigs(self) -> list[int]:
        """花猪：流局时手里还留着定缺花色的人。"""
        if not self.is_liuju():
            return []
        return [p.seat for p in self.players if not p.won and p.residue() > 0]

    def max_theory_fan(self, seat: int) -> int | None:
        """听牌者的理论最大番（封顶后）；不听返回 None。

        流局查叫时，玩家手里可能正挂着**刚摸到还没打出的那张**（14-3f 张）或**杠后补的牌**
        （15-3f 张）。这两种形态直接调 :func:`waiting` 会因张数不对而一律判「不听」，
        于是听牌的人被当成无叫者（既被查叫罚分，又被退杠分）。v0.6.1 修正：先枚举
        打出多余的那几张，再按「打出后是否上听」判定，取最大番。
        """
        p = self.players[seat]
        if p.missing is None:
            return None
        # 每个副露占「一组面子」的额度：碰 3 张，杠 4 张；杠多出的那张由补牌抵掉，
        # 所以打完牌后手牌张数恒为 13 - 3×副露数（含杠）。
        base = 13 - 3 * len(p.melds)               # 打完牌后应有的手牌张数
        total = sum(p.hand)
        if base < 0 or total < base:
            return None
        forms = _trim_forms(p.hand, total - base)
        best = None
        for hand in forms:
            for t in waiting(hand, p.melds, p.missing, no_ping_hu=self.rules.no_ping_hu):
                r = analyze_hu(hand, p.melds, p.missing, new_tile=t)
                if not r.ok:
                    continue
                best = r.capped if best is None else max(best, r.capped)
        return best

    def check_call(self) -> tuple[dict[int, int], list[int]]:
        """返回 (听牌者->理论最大番, 无叫者列表)，已排除花猪与已胡。"""
        pigs = set(self.pigs())
        callers: dict[int, int] = {}
        no_call: list[int] = []
        for p in self.players:
            if p.won or p.seat in pigs:
                continue
            fan = self.max_theory_fan(p.seat)
            if fan is None:
                no_call.append(p.seat)
            else:
                callers[p.seat] = fan
        return callers, no_call

    def settle(self) -> dict[int, int]:
        from .score import settle_detail as _settle_detail
        pigs = self.pigs()
        callers, no_call = self.check_call() if self.is_liuju() else ({}, [])
        res = _settle_detail(winners=self.win_log, kong_log=self.kong_log,
                             pig=pigs or None,
                             callers=callers or None, no_call=no_call,
                             players=[{'seat': p.seat, 'won': p.won, 'missing': p.missing,
                                       'residue': p.residue()} for p in self.players],
                             rules=self.rules)
        delta = res['delta']
        # 零分座位也要在 delta 里：调用方直接 delta[seat] 不应 KeyError
        delta = {p.seat: int(delta.get(p.seat, 0)) for p in self.players}
        self.delta = delta
        self.settle_ledger = list(res.get('items') or [])
        self.phase = 'settled'
        self._emit({'e': 'settle', 'delta': {str(k): v for k, v in delta.items()},
                    'pigs': pigs, 'callers': {str(k): v for k, v in callers.items()},
                    'no_call': no_call})
        return delta

def _trim_forms(hand: list[int], extra: int, limit: int = 64) -> list[list[int]]:
    """把多出的 ``extra`` 张（摸到的/杠后补的）逐个打掉，返回所有候选手牌形态。

    ``extra`` 正常是 0 或 1（每次摸/补牌后必然打一张）；万一因为异常状态更大，
    也只枚举到 ``limit`` 种组合，避免组合爆炸。
    """
    if extra <= 0:
        return [list(hand)]
    idx = [t for t in range(TILE_TYPES) if hand[t]]
    if not idx:
        return [list(hand)]
    forms: list[list[int]] = []
    def walk(pos: int, left: int, cur: list[int]) -> None:
        if len(forms) >= limit:
            return
        if left == 0:
            forms.append(list(cur))
            return
        for i in range(pos, len(idx)):
            t = idx[i]
            if cur[t] <= 0:
                continue
            cur[t] -= 1
            walk(i, left - 1, cur)
            cur[t] += 1
    walk(0, extra, list(hand))
    return forms or [list(hand)]
