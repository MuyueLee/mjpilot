"""安卓端桥接层（v0.6.2-android）。

Android UI 只和本模块打交道：所有对局规则、AI、结算、庄家轮转都复用
`mjpilot.core` 与 `mjpilot.agents`，本模块只做「桌面状态 -> 扁平 JSON」的适配。

设计约定：

* 人类固定坐 0 号位（东/下家），三家电脑从档案池抽取后本局不再变化；
* 每局结束调用 `Game.settle()`，随后 `record_result()` 回写档案战绩；
* 下一局庄家按 `core/rotation.next_dealer`（一炮多响优先→点炮者，其次最先胡牌者，
  流局连庄），与 CLI 的持续游戏口径一致；
* 接口返回 JSON 字符串，避免 Chaquopy 对嵌套 dict 的类型转换细节。
"""
from __future__ import annotations

import json
import os
import random
import time

from . import __version__
from .core.rotation import next_dealer
from .core.state import Game
from .core.tiles import tname, sort_tiles
from .agents.profiles import ensure_profiles, pick_profiles, record_result
from .agents.rule_ai import make_agent

SEATS_CN = ('东', '南', '西', '北')


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'))


def _kind_cn(kind: str) -> str:
    return {'pung': '碰', 'kong_direct': '杠', 'kong_an': '暗杠', 'kong_add': '贴杠'}.get(kind, kind)


class Table:
    """一桌持续对局（可连续多局，累计记分）。"""

    def __init__(self, data_dir: str, level: str = 'normal', seed: int | None = None):
        self.data_dir = data_dir
        self.level = level if level in ('easy', 'normal', 'hard') else 'normal'
        self.profile_path = os.path.join(data_dir, 'ai_profiles.json')
        self.profiles = []
        self.pool = []                     # 完整档案池（战绩回写必须写整池，不能只写抽中的 3 人）
        self.seats_pid: dict[int, str] = {}
        self.agents: dict[int, object] = {}
        self.nicks: list[str] = []
        self.totals = [0, 0, 0, 0]
        self.round_no = 0
        self.dealer = 0
        self.seed_base = int(seed) if seed is not None and int(seed) >= 0 else random.randrange(1 << 30)
        self.settled = False
        self.next_dealer = 0
        self.last_delta: dict[int, int] = {}
        self._msgs: list[str] = []
        self._pick_opponents()
        self._new_game()

    # ------------------------------------------------------------ 选人
    def _pick_opponents(self):
        picker = random.Random(self.seed_base * 7 + 13)
        try:
            profiles = ensure_profiles(self.profile_path)
            picked = pick_profiles(picker, 3, profiles=profiles)
        except OSError:
            profiles, picked = [], []
        if len(picked) < 3:
            self.nicks = ['电脑A', '电脑B', '电脑C']
            self.agents = {s: make_agent(self.level, rng=random.Random(self.seed_base * 31 + s))
                           for s in (1, 2, 3)}
            self.seats_pid = {}
            self.profiles = []
            self.pool = []
            return
        agents, nicks, seats_pid = {}, [], {}
        used: dict[str, int] = {}
        for seat, prof in zip((1, 2, 3), picked):
            label = prof.nick
            if label in used:
                used[label] += 1
                label = f'{label}{used[label]}'
            else:
                used[label] = 1
            # 难度在档案档位之外可被玩家覆盖；风格永远跟档案走
            from dataclasses import replace
            prof2 = replace(prof, level=self.level) if self.level else prof
            agents[seat] = prof2.make_agent()
            seats_pid[seat] = prof2.id
            nicks.append(label)
        self.nicks, self.agents, self.seats_pid = nicks, agents, seats_pid
        self.profiles = picked
        self.pool = profiles

    # ------------------------------------------------------------ 开局
    def _new_game(self):
        self.round_no += 1
        seed = (self.seed_base + self.round_no - 1) & 0xFFFFFFFF
        self.game = Game(seed=seed, dealer=self.dealer, nicks=['你'] + self.nicks)
        self.game.round = self.round_no
        self.settled = False
        self.next_dealer = self.dealer
        self.last_delta = {}
        self._msgs = [f'第 {self.round_no} 局开始']
        self._advance()

    # ------------------------------------------------------------ AI 推进
    def _advance(self) -> list[str]:
        """让电脑连续行动，直到轮到人类（或有窗口要人类响应）。"""
        msgs: list[str] = []
        for _ in range(400):
            if self.game.over:
                break
            seat = next((s for s in range(4) if self.game.actions(s)), None)
            if seat is None or seat == 0:
                break
            try:
                act = self.agents[seat].decide(self.game.view(seat))
            except Exception as exc:                            # noqa: BLE001
                act = {'kind': 'pass'} if 'pass' in self.game.actions(seat) else {'kind': 'discard',
                        'tile': next(t for t in range(27) if self.game.players[seat].hand[t])}
                msgs.append(f'电脑异常：{exc}')
            evs = self.game.apply(seat, act)
            msgs.extend(self._fmt(evs))
        if self.game.over and not self.settled:
            self._settle()
        return msgs

    # ------------------------------------------------------------ 事件
    def _fmt(self, evs) -> list[str]:
        out = []
        for e in evs or ():
            kind = e.get('e')
            s = e.get('seat')
            t = e.get('tile')
            who = self.game.nicks[s] if s is not None and 0 <= s < 4 else '?'
            if kind == 'discard':
                out.append(f'{who} 打出 {tname(t)}')
            elif kind == 'draw':
                if s == 0:
                    out.append(f'你摸到 {tname(t)}')
            elif kind == 'claim':
                out.append(f'{who} {_kind_cn(e.get("kind", ""))} {tname(t)}')
            elif kind == 'kong':
                k = {'kong_an': '暗杠', 'kong_add': '贴杠'}.get(e.get('kind'), '杠')
                out.append(f'{who} {k} {tname(t)}')
            elif kind == 'kong_transfer':
                out.append('杠上炮：杠分转移')
            elif kind == 'win':
                how = '自摸' if e.get('selfdraw') else '点炮'
                types = ' '.join(e.get('types') or [])
                out.append(f'{who} 胡 {tname(t)} {how} {types}'.strip())
        return out

    # ------------------------------------------------------------ 结算
    def _settle(self):
        delta = self.game.settle()
        self.last_delta = delta
        for s, v in delta.items():
            if 0 <= s < 4:
                self.totals[s] += int(v)
        if self.seats_pid:
            try:
                record_result(self.pool, delta, seats=self.seats_pid, path=self.profile_path)
            except OSError:
                pass
        self.settled = True
        self.next_dealer = next_dealer(self.game)
        self._msgs.append('本局结束')

    # ------------------------------------------------------------ 视图
    def _state(self) -> dict:
        g = self.game
        me = g.players[0]
        actions = g.actions(0) if not g.over else []
        # 手牌：去掉当前摸到的那张（单独显示在右侧）
        hand_all = sort_tiles(me.hand)
        drawn = -1
        if (not g.over) and g.turn == 0 and g.drawn is not None and 'discard' in actions:
            drawn = int(g.drawn)
            try:
                hand_all.remove(drawn)
            except ValueError:
                drawn = -1
        players = []
        for p in g.players:
            players.append({
                'seat': p.seat,
                'nick': g.nicks[p.seat],
                'hand_count': p.hand_count,
                'missing': -1 if p.missing is None else int(p.missing),
                'won': bool(p.won),
                'win_tile': -1 if p.win_tile is None else int(p.win_tile),
                'win_from': -1 if p.win_from is None else int(p.win_from),
                'melds': [{'kind': m.kind, 'kind_cn': _kind_cn(m.kind),
                           'tile': int(m.tile)} for m in p.melds],
                'score': int(self.totals[p.seat]),
            })
        # 已打出的牌（按座位分列，碰/杠/胡 拿走的牌不再显示）
        river = [[], [], [], []]
        for row in g.river_rows:
            for ent in row:
                if len(ent) >= 3 and not ent[2]:
                    seat, tile = ent[0], ent[1]
                    if 0 <= seat < 4:
                        river[seat].append(int(tile))
        own = {
            'seat': 0,
            'nick': '你',
            'hand_count': me.hand_count,
            'missing': -1 if me.missing is None else int(me.missing),
            'residue': me.residue(),
            'melds': [{'kind': m.kind, 'kind_cn': _kind_cn(m.kind),
                       'tile': int(m.tile)} for m in me.melds],
            'suit_counts': [sum(me.hand[i * 9:(i + 1) * 9]) for i in range(3)],
        }
        st = {
            'ok': True,
            'version': __version__,
            'round': self.round_no,
            'dealer': int(g.dealer),
            'wall_left': int(g.wall_left),
            'phase': g.phase,
            'turn': int(g.turn),
            'over': bool(g.over),
            'settled': bool(self.settled),
            'totals': [int(x) for x in self.totals],
            'players': players,
            'me': own,
            'hand': [int(t) for t in hand_all],
            'drawn': drawn,
            'actions': list(actions),
            'window': None,
            'kongs': [],
            'river': river,
            'message': self._msgs[-1] if self._msgs else '',
            'messages': self._msgs[-6:],
        }
        if g.phase == 'window' and actions:
            left = 0
            if g.window_deadline is not None:
                left = max(0, int(round(g.window_deadline - time.monotonic())))
            st['window'] = {
                'tile': -1 if g.window_tile is None else int(g.window_tile),
                'from': -1 if g.window_from is None else int(g.window_from),
                'left': left,
            }
        # 可杠的牌（同种动作可能有多种牌可选）
        if 'kong_an' in actions or 'kong_add' in actions:
            opts = []
            if 'kong_an' in actions:
                for t in range(27):
                    if me.hand[t] == 4 and (me.missing is None or t // 9 != me.missing):
                        opts.append({'kind': 'kong_an', 'tile': int(t)})
            if 'kong_add' in actions:
                for m in me.melds:
                    if (m.kind == 'pung' and me.hand[m.tile] >= 1
                            and (me.missing is None or m.tile // 9 != me.missing)):
                        opts.append({'kind': 'kong_add', 'tile': int(m.tile)})
            st['kongs'] = opts
        if g.over:
            win_by = {w['seat']: w for w in g.win_log}
            pigs = set(g.pigs()) if g.is_liuju() else set()
            callers, no_call = g.check_call() if g.is_liuju() else ({}, [])
            inc = []
            for p in players:
                w = win_by.get(p['seat'])
                if w:
                    desc = f"{' '.join(w.get('types') or [])} {w.get('capped', 0)}番 " + (
                        '自摸' if w.get('selfdraw') else '点炮')
                elif p['seat'] in pigs:
                    res = g.players[p['seat']].residue()
                    desc = f'花猪（缺门残留 {res}）'
                elif p['seat'] in no_call:
                    desc = '未胡·未听'
                elif p['seat'] in callers:
                    desc = f'未胡·听{int(callers[p["seat"]])}番'
                else:
                    desc = '未胡'
                inc.append({'seat': p['seat'], 'nick': p['nick'],
                            'delta': int((g.delta or {}).get(p['seat'], 0)),
                            'desc': desc, 'won': bool(p['won']),
                            'melds': p['melds'],
                            'hand': [int(t) for t in sort_tiles(g.players[p['seat']].hand)],
                            'missing': p['missing']})
            st['settle'] = {
                'delta': {str(k): int(v) for k, v in (g.delta or {}).items()},
                'totals': [int(x) for x in self.totals],
                'liuju': bool(g.is_liuju()),
                'next_dealer': int(self.next_dealer),
                'pigs': sorted(int(x) for x in pigs),
                'callers': {str(k): int(v) for k, v in callers.items()},
                'no_call': [int(x) for x in no_call],
                'wins': [{'seat': int(w['seat']), 'tile': int(w['tile']),
                          'types': list(w.get('types') or []),
                          'fan': int(w.get('capped', 0)),
                          'selfdraw': bool(w.get('selfdraw', False)),
                          'from': -1 if w.get('from') is None else int(w['from'])}
                         for w in g.win_log],
                'rows': inc,
            }
        return st

    def _is_pig(self, seat: int) -> bool:
        try:
            return seat in set(self.game.pigs())
        except Exception:
            return False

    def _payload(self, msgs=None) -> str:
        if msgs:
            self._msgs.extend(m for m in msgs if m)
            self._msgs = self._msgs[-12:]
        return _json(self._state())

    # ------------------------------------------------------------ 人类动作
    def act(self, kind: str, tile: int = -1, suit: int = -1) -> str:
        g = self.game
        if g.over:
            raise ValueError('本局已结束')
        acts = g.actions(0)
        if kind not in acts:
            raise ValueError(f'当前不能做「{kind}」；可做：{acts}')
        if kind == 'miss':
            act = {'kind': 'miss', 'suit': int(suit)}
        elif kind == 'discard':
            apply = {'kind': 'discard', 'tile': int(tile)}
            if int(tile) < 0 or int(tile) >= 27:
                raise ValueError('bad tile')
            act = apply
        elif kind in ('kong_an', 'kong_add'):
            act = {'kind': kind}
            if int(tile) >= 0:
                act['tile'] = int(tile)
        else:
            act = {'kind': kind}
        evs = g.apply(0, act)
        msgs = self._fmt(evs) + self._advance()
        return self._payload(msgs)

    def auto_step(self) -> str:
        """托管：当前轮到人类时，用内部代理代打一步；AI 轮流照常推进。"""
        g = self.game
        if g.over:
            return self._payload()
        if not g.actions(0):
            self._advance()
            if g.over:
                return self._payload()
        acts = g.actions(0)
        if not acts:
            return self._payload()
        if 'miss' in acts:
            # 自动定缺，选张数最少的那门
            cnt = [sum(g.players[0].hand[i * 9:(i + 1) * 9]) for i in range(3)]
            suit = min(range(3), key=lambda i: cnt[i])
            act = {'kind': 'miss', 'suit': suit}
        else:
            if not hasattr(self, '_auto_agent'):
                self._auto_agent = make_agent(self.level, style='rational')
            act = self._auto_agent.decide(g.view(0))
        evs = g.apply(0, act)
        msgs = self._fmt(evs) + self._advance()
        return self._payload(msgs)

    def next_round(self) -> str:
        if not self.settled:
            raise ValueError('本局还没结束')
        self.dealer = self.next_dealer
        self.game = None
        self._new_game()
        return self._payload()

    def state(self) -> str:
        return self._payload()


# ------------------------------------------------------------------ 模块级入口
_TABLE: Table | None = None


def create_table(data_dir: str, level: str = 'normal', seed: int = -1) -> str:
    """新建一桌。level：easy/normal/hard；seed=-1 表示随机。"""
    global _TABLE
    _TABLE = Table(data_dir, level=level, seed=None if int(seed) < 0 else int(seed))
    return _TABLE.state()


def act(kind: str, tile: int = -1, suit: int = -1) -> str:
    if _TABLE is None:
        raise ValueError('还没有开局')
    return _TABLE.act(kind, tile=tile, suit=suit)


def auto_step() -> str:
    if _TABLE is None:
        raise ValueError('还没有开局')
    return _TABLE.auto_step()


def next_round() -> str:
    if _TABLE is None:
        raise ValueError('还没有开局')
    return _TABLE.next_round()


def state() -> str:
    if _TABLE is None:
        raise ValueError('还没有开局')
    return _TABLE.state()


def new_session(data_dir: str, level: str = 'normal') -> str:
    """回大厅后再开一桌：重新抽对手、清累计分。"""
    global _TABLE
    _TABLE = Table(data_dir, level=level, seed=None)
    return _TABLE.state()


def version() -> str:
    return __version__


def debug_preview(kind: str = 'window') -> str:
    """开发预览：返回一份合成的状态，供 UI 检查碰/杠/胡/过 等浮层（不参与真实对局）。"""
    hand = [0, 3, 7, 11, 14, 18, 20, 21, 22, 23, 24, 25, 26, 13]
    players = [
        {'seat': 0, 'nick': '你', 'hand_count': 14, 'missing': 0, 'won': False,
         'win_tile': -1, 'win_from': -1, 'melds': [], 'score': 6},
        {'seat': 1, 'nick': '何叔', 'hand_count': 10, 'missing': 2, 'won': False,
         'win_tile': -1, 'win_from': -1,
         'melds': [{'kind': 'pung', 'kind_cn': '碰', 'tile': 5}], 'score': -2},
        {'seat': 2, 'nick': '三妹', 'hand_count': 13, 'missing': 1, 'won': False,
         'win_tile': -1, 'win_from': -1, 'melds': [], 'score': 0},
        {'seat': 3, 'nick': '王婶', 'hand_count': 11, 'missing': 2, 'won': True,
         'win_tile': 9, 'win_from': 0,
         'melds': [{'kind': 'kong_add', 'kind_cn': '贴杠', 'tile': 3}], 'score': -4},
    ]
    d = {
        'ok': True, 'version': __version__, 'round': 3, 'dealer': 1, 'wall_left': 31,
        'phase': 'window', 'turn': 0, 'over': False, 'settled': False,
        'totals': [6, -2, 0, -4], 'players': players,
        'me': {'seat': 0, 'nick': '你', 'hand_count': 14, 'missing': 0, 'residue': 3,
               'melds': [{'kind': 'pung', 'kind_cn': '碰', 'tile': 20}],
               'suit_counts': [3, 5, 5]},
        'hand': hand, 'drawn': -1, 'actions': ['win', 'pung', 'pass'],
        'window': {'tile': 7, 'from': 1, 'left': 8},
        'kongs': [], 'river': [[5, 13], [9, 20, 2], [11], [1, 18, 6]],
        'message': '何叔 打出 2条', 'messages': []
    }
    return _json(d)
