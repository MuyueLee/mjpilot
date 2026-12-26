"""安卓端联网桥接层（v0.6.2-android）。

复用 `mjpilot.net.client.Client` 与服务器协议：在一个后台线程里跑 asyncio 事件循环，
Java 侧只轮询 `state()`、调用 `connect/create/join/ready/start/act/again/leave`。

对外全部返回 JSON 字符串；`state()` 的结构：

    {
      "stage": "lobby" | "room" | "playing" | "settled" | "error",
      "connected": bool, "error": "...", "info": "...",
      "you": 0, "room": {...} | null, "hall": [...], "cumulative": [4],
      "table": { ...与 android_bridge 的 _state() 同构... }   # 仅 playing/settled
    }

`table` 的形状与单机版完全一致，所以 Android 的 GameView 不用区分单机/联网。
"""
from __future__ import annotations

import asyncio
import json
import threading

from . import __version__
from .core.errors import Err
from .core.tiles import sort_tiles
from .net.client import Client
from .android_bridge import _last_discard_from_rows

SUITS = ('条', '筒', '万')
MELD_CN = {'pung': '碰', 'kong_direct': '杠', 'kong_add': '贴杠', 'kong_an': '暗杠'}


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'))


def _kind_cn(kind: str) -> str:
    return MELD_CN.get(kind, kind)


def _parse_tiles(raw) -> list[int]:
    """解析 Java 侧传来的三张牌串（"0,0,9"）或列表。"""
    if isinstance(raw, (list, tuple)):
        return [int(x) for x in raw]
    if raw is None or raw == '':
        return []
    text = str(raw).replace(' ', ',').replace('，', ',')
    return [int(x) for x in text.split(',') if x != '']


def _seat_map(you: int):
    """把服务端绝对座位映射成「自己固定 0 号位」的相对座位。"""
    return lambda seat: ((int(seat) - int(you)) % 4
                         if isinstance(seat, int) and 0 <= seat < 4 else seat)


def _meld_list(melds, seat_map=None) -> list[dict]:
    out = []
    for m in melds or []:
        if isinstance(m, dict):
            kind = m.get('kind', '')
            src = m.get('from', m.get('from_seat', -1))
            if isinstance(src, bool) or not isinstance(src, int):
                src = -1
            elif seat_map is not None and 0 <= src < 4:
                src = seat_map(src)
            out.append({'kind': kind, 'kind_cn': _kind_cn(kind),
                        'tile': int(m.get('tile', 0)), 'from': int(src)})
    return out


class _Session:
    def __init__(self):
        self.lock = threading.Lock()
        self.loop: asyncio.AbstractEventLoop | None = None
        self.thread: threading.Thread | None = None
        self.client: Client | None = None
        self.host = ''
        self.port = 0
        self.nick = ''
        self.connected = False
        self.error = ''
        self.info = ''
        self.snap: dict | None = None
        self.settle: dict | None = None
        self.hall: list = []
        self.cumulative = [0, 0, 0, 0]
        self.dealer = 0
        self.room_round = 0
        self.settled_gid: str | None = None
        self.hb_task: asyncio.Task | None = None

    # ------------------------------------------------------------ 事件循环
    def _ensure_loop(self) -> None:
        if self.loop is not None:
            return
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self._loop_main, daemon=True)
        self.thread.start()

    def _loop_main(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def _call(self, coro, timeout: float = 25.0):
        self._ensure_loop()
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)
        return fut.result(timeout)

    # ------------------------------------------------------------ 服务器事件
    def _on_frame(self, kind: str, payload: dict) -> None:
        with self.lock:
            if kind == 'snap':
                self.snap = payload
                if payload.get('status') == 'playing':
                    self.settle = None
            elif kind == 'evt':
                e = payload.get('e')
                if e == 'settle':
                    gid = (self.snap or {}).get('game_id')
                    if gid != self.settled_gid:
                        self.settled_gid = gid
                        for k, v in (payload.get('delta') or {}).items():
                            try:
                                seat = int(k)
                            except (TypeError, ValueError):
                                continue
                            if 0 <= seat < 4:
                                self.cumulative[seat] += int(v)
                    self.settle = payload
                elif e == 'rooms':
                    self.hall = list(payload.get('rooms') or [])
                elif e == 'deal':
                    try:
                        self.dealer = int(payload.get('dealer', 0))
                    except (TypeError, ValueError):
                        self.dealer = 0
                elif e == 'start':
                    self.settle = None
                    self.settled_gid = None
                    try:
                        self.room_round = int(payload.get('round', self.room_round))
                    except (TypeError, ValueError):
                        pass
                    self.dealer = 0
                    if self.snap is not None:
                        self.snap['status'] = 'playing'
                elif e == 'seats':
                    if self.snap is not None:
                        self.snap['seats'] = list(payload.get('seats') or [])
                elif e == 'ready':
                    self._mark_roster(payload.get('seat'), 'ready', True)
                elif e == 'trust':
                    self._mark_roster(payload.get('seat'), 'trust', bool(payload.get('on')))

    def _mark_roster(self, seat, key: str, val) -> None:
        if self.snap is None or not isinstance(seat, int):
            return
        for item in self.snap.get('seats') or []:
            if item.get('seat') == seat:
                item[key] = val

    # ------------------------------------------------------------ 公开操作
    async def _connect(self, host: str, port: int, nick: str,
                       secure: bool = False) -> None:
        await self._close_client()
        self.info = '正在连接…'
        if secure:
            from . import app_auth
            client = Client(timeout=8.0, ssl_context=app_auth.app_ssl_context(),
                            auth_secret=app_auth.APP_AUTH_SECRET)
        else:
            client = Client(timeout=8.0)
        try:
            await client.connect(host, int(port), nick)
        except Exception as exc:                       # noqa: BLE001
            self.connected = False
            self.error = str(exc) or '连接失败'
            self.info = ''
            raise
        client.on_frame(self._on_frame)
        self.hb_task = asyncio.ensure_future(self._heartbeat(client))
        with self.lock:
            self.client = client
            self.host, self.port, self.nick = host, int(port), nick
            self.connected = True
            self.error = ''
            self.info = f'已连接 {host}:{port}'
            self.snap = client.snapshot
            self.settle = None
            self.settled_gid = None
            self.cumulative = [0, 0, 0, 0]
            self.dealer = 0
            self.room_round = 0
            self.hall = []

    async def _heartbeat(self, c: Client) -> None:
        """每 5 秒发一次 ping：服务器 15 秒收不到任何帧就会判离线并托管。"""
        try:
            while True:
                await asyncio.sleep(5.0)
                if c is not self.client:
                    return
                try:
                    await c.ping(timeout=4.0)
                except Err:
                    self._mark_lost()
                    return
                except Exception:                      # noqa: BLE001
                    self._mark_lost()
                    return
        except asyncio.CancelledError:
            pass

    def _mark_lost(self) -> None:
        with self.lock:
            self.connected = False
            self.error = '连接已断开'
            self.info = '连接已断开'

    async def _close_client(self) -> None:
        task, self.hb_task = self.hb_task, None
        if task is not None and not task.done():
            task.cancel()
        c = self.client
        self.client = None
        if c is not None:
            try:
                await c.close()
            except Exception:                          # noqa: BLE001
                pass
        with self.lock:
            self.connected = False
            self.snap = None
            self.settle = None

    async def _create(self, exchange_three: bool = False,
                      allow_pinghu: bool = False) -> str:
        c = self.client
        if c is None:
            raise RuntimeError('尚未连接')
        room = await c.create(exchange_three=bool(exchange_three),
                              allow_pinghu=bool(allow_pinghu))
        with self.lock:
            self.snap = c.snapshot or self.snap
            self.settle = None
            self.cumulative = [0, 0, 0, 0]
            self.info = f'已创建房间 {room}'
        return room

    async def _join(self, room: str) -> None:
        c = self.client
        if c is None:
            raise RuntimeError('尚未连接')
        await c.join(room.upper())
        with self.lock:
            self.snap = c.snapshot or self.snap
            self.settle = None
            self.cumulative = [0, 0, 0, 0]
            self.info = f'已加入房间 {room.upper()}'

    async def _send(self, kind: str, **payload) -> None:
        c = self.client
        if c is None:
            raise RuntimeError('尚未连接')
        await c.send(kind, **payload)

    async def _leave(self) -> None:
        c = self.client
        if c is None:
            return
        try:
            await c.send('leave')
        finally:
            with self.lock:
                self.snap = None
                self.settle = None
                self.settled_gid = None
                self.info = '已离开房间'
        try:
            await c.send('rooms')                  # 顺手刷新大厅列表
        except Exception:                          # noqa: BLE001
            pass

    async def _rooms(self) -> None:
        await self._send('rooms')

    async def _close(self) -> None:
        await self._close_client()
        with self.lock:
            self.info = '已断开'

    # ------------------------------------------------------------ 视图
    def _room_info(self) -> dict | None:
        s = self.snap
        if not s or not s.get('room'):
            return None
        return {
            'id': s.get('room') or '',
            'status': s.get('status') or '',
            'you': int(s.get('you', s.get('seat', 0)) or 0),
            'seats': [dict(x) for x in (s.get('seats') or [])],
            'game_id': s.get('game_id') or '',
        }

    def _table(self, s: dict) -> dict:
        g = s.get('game') or {}
        you = int(s.get('you', 0) or 0)
        rot = _seat_map(you)
        me = g.get('me') or {}
        actions = list(g.get('actions') or [])
        counts = list(me.get('hand') or [])
        hand = [t for t, c in enumerate(counts) for _ in range(int(c))]
        drawn = g.get('drawn')
        drawn_id = -1
        if (drawn is not None and not g.get('over') and 'discard' in actions
                and int(g.get('turn', -1)) == you):
            try:
                hand.remove(int(drawn))
                drawn_id = int(drawn)
            except ValueError:
                drawn_id = -1
        players = []
        for p in g.get('players') or []:
            old_seat = int(p.get('seat', 0))
            seat = rot(old_seat)
            players.append({
                'seat': seat,
                'nick': p.get('nick', '?'),
                'hand_count': int(p.get('hand_count', 0)),
                'missing': -1 if p.get('missing') is None else int(p.get('missing')),
                'won': bool(p.get('won')),
                'win_tile': -1 if p.get('win_tile') is None else int(p.get('win_tile')),
                'win_from': (-1 if p.get('win_from') is None
                             else rot(int(p.get('win_from')))),
                'melds': _meld_list(p.get('melds'), rot),
                'score': int(self.cumulative[old_seat]) if 0 <= old_seat < 4 else 0,
            })
        players.sort(key=lambda p: p['seat'])
        river = [[], [], [], []]
        for row in g.get('river_rows') or []:
            for ent in row or []:
                if isinstance(ent, (list, tuple)) and len(ent) >= 3 and not ent[2]:
                    old = int(ent[0])
                    if 0 <= old < 4:
                        river[rot(old)].append(int(ent[1]))
        raw_rows = g.get('river_rows') or []
        resolved_rows = []
        for row in raw_rows:
            new_row = []
            for ent in row or []:
                if isinstance(ent, (list, tuple)) and len(ent) >= 3:
                    new_row.append((rot(int(ent[0])), int(ent[1]), ent[2]))
            resolved_rows.append(new_row)
        own = {
            'seat': 0, 'nick': '你', 'hand_count': int(me.get('hand_count', 0)),
            'missing': -1 if me.get('missing') is None else int(me.get('missing')),
            'residue': int(me.get('residue', 0) or 0),
            'melds': _meld_list(me.get('melds'), rot),
            'suit_counts': [sum(counts[i * 9:(i + 1) * 9]) for i in range(3)]
            if len(counts) == 27 else [0, 0, 0],
        }
        st = {
            'ok': True, 'version': __version__, 'online': True,
            'room_code': s.get('room') or '',
            'round': max(1, int(self.room_round or 1)),
            'dealer': rot(int(self.dealer)),
            'wall_left': int(g.get('wall_left', 0)),
            'phase': g.get('phase') or '',
            'turn': rot(int(g.get('turn', -1))),
            'over': bool(g.get('over')),
            'settled': bool(self.settle is not None),
            'totals': [int(self.cumulative[old]) for old in self._rotated_seats(you)],
            'players': players,
            'me': own,
            'hand': hand,
            'drawn': drawn_id,
            'actions': actions,
            'window': None,
            'kongs': [],
            'river': river,
            'last_discard': _last_discard_from_rows(resolved_rows),
            'message': '',
            'messages': [],
            'contract_version': 'mobile-view/v1',
            'core_version': __version__,
            'ai_only': False,
        }
        if g.get('phase') == 'window' and actions:
            st['window'] = {
                'tile': -1 if g.get('window_tile') is None else int(g['window_tile']),
                'from': (-1 if g.get('window_from') is None
                         else rot(int(g['window_from']))),
                'left': int(g.get('window_left') or 0),
            }
        if 'kong_an' in actions or 'kong_add' in actions:
            opts = []
            if 'kong_an' in actions and len(counts) == 27:
                missing = own['missing']
                for t in range(27):
                    if counts[t] == 4 and (missing < 0 or t // 9 != missing):
                        opts.append({'kind': 'kong_an', 'tile': t})
            if 'kong_add' in actions:
                for m in me.get('melds') or []:
                    m = m if isinstance(m, dict) else {}
                    t = int(m.get('tile', 0))
                    if (m.get('kind') == 'pung' and (len(counts) != 27 or counts[t] >= 1)
                            and (own['missing'] < 0 or t // 9 != own['missing'])):
                        opts.append({'kind': 'kong_add', 'tile': t})
            st['kongs'] = opts
        if self.settle is not None:
            st['settle'] = self._settle_view(g, players, you, rot)
        return st

    @staticmethod
    def _rotated_seats(you: int) -> list[int]:
        """相对座位 0..3 对应的服务端绝对座位。"""
        return [(you + rel) % 4 for rel in range(4)]

    def _settle_view(self, g: dict, players: list, you: int, rot) -> dict:
        settle = self.settle or {}
        delta = {}
        for k, v in (settle.get('delta') or {}).items():
            try:
                delta[rot(int(k))] = int(v)
            except (TypeError, ValueError):
                continue
        wins = {}
        for w in (settle.get('wins') or []):
            if isinstance(w, dict):
                w = dict(w)
                w['seat'] = rot(int(w.get('seat', -1)))
                if w.get('from') is not None:
                    w['from'] = rot(int(w['from']))
                wins[w['seat']] = w
        pigs = {rot(int(x)) for x in (settle.get('pigs') or [])}
        callers = {}
        for k, v in (settle.get('callers') or {}).items():
            try:
                callers[rot(int(k))] = int(v)
            except (TypeError, ValueError):
                continue
        no_call = {rot(int(x)) for x in (settle.get('no_call') or [])}
        raw_players = {}
        for rp in (g.get('players') or []):
            if isinstance(rp, dict):
                try:
                    raw_players[rot(int(rp.get('seat', 0)))] = rp
                except (TypeError, ValueError):
                    pass
        rows = []
        for p in players:
            seat = p['seat']
            w = wins.get(seat)
            if w:
                desc = f"{' '.join(w.get('types') or [])} {w.get('capped', 0)}番 " + (
                    '自摸' if w.get('selfdraw') else '点炮')
            elif seat in pigs:
                desc = '花猪'
            elif seat in no_call:
                desc = '未胡·未听'
            elif seat in callers:
                desc = f'未胡·听{callers[seat]}番'
            else:
                desc = '未胡'
            raw = raw_players.get(seat, {})
            hand_raw = raw.get('hand')
            rows.append({
                'seat': seat, 'nick': p['nick'], 'delta': delta.get(seat, 0),
                'desc': desc, 'won': bool(p.get('won')), 'melds': p['melds'],
                'hand': [int(t) for t in hand_raw] if isinstance(hand_raw, list) else [],
                'hand_count': int(raw.get('hand_count', p.get('hand_count', 0)) or 0),
                'missing': p['missing'],
            })
        return {
            'delta': {str(k): v for k, v in delta.items()},
            'totals': [int(self.cumulative[old]) for old in self._rotated_seats(you)],
            'liuju': bool(settle.get('liuju')),
            'next_dealer': -1,                    # 由服务端决定，客户端不猜
            'pigs': sorted(pigs),
            'callers': {str(k): v for k, v in callers.items()},
            'no_call': sorted(no_call),
            'wins': [{'seat': rot(int(w.get('seat', 0))),
                      'tile': int(w.get('tile', 0)),
                      'types': list(w.get('types') or []),
                      'fan': int(w.get('capped', 0)),
                      'selfdraw': bool(w.get('selfdraw', False)),
                      'from': -1 if w.get('from') is None else rot(int(w['from']))}
                     for w in (settle.get('wins') or []) if isinstance(w, dict)],
            'rows': rows,
            'ledger': [dict(it, **{
                'from': rot(int(it.get('from', 0))),
                'to': rot(int(it.get('to', 0))),
            }) for it in (settle.get('ledger') or []) if isinstance(it, dict)],
        }

    def state(self) -> dict:
        c = self.client
        if c is not None and not c.connected:
            self._mark_lost()
        with self.lock:
            s = self.snap or {}
            stage = 'lobby'
            if not self.connected:
                stage = 'error'
            elif s.get('room'):
                status = s.get('status') or ''
                if status == 'playing' and self.settle is None:
                    stage = 'playing'
                elif status == 'settled' or self.settle is not None:
                    stage = 'settled'
                else:
                    stage = 'room'
            out = {
                'ok': True, 'version': __version__, 'stage': stage,
                'connected': bool(self.connected),
                'error': self.error, 'info': self.info,
                'you': int(s.get('you', s.get('seat', 0)) or 0),
                'room': self._room_info(),
                'hall': [dict(x) for x in self.hall if isinstance(x, dict)],
                'cumulative': [int(x) for x in self.cumulative],
            }
            if stage in ('playing', 'settled'):
                out['table'] = self._table(s)
            return out


_SESSION: _Session | None = None


def _session() -> _Session:
    global _SESSION
    if _SESSION is None:
        _SESSION = _Session()
    return _SESSION


def _run_state(fn, *args):
    s = _session()
    try:
        s._call(fn(*args) if asyncio.iscoroutinefunction(fn) else _wrap(fn, *args))
    except Exception as exc:                          # noqa: BLE001
        s.error = str(exc) or exc.__class__.__name__
        s.info = s.error
    return _json(s.state())


async def _wrap(fn, *args):
    return fn(*args)


def connect(host: str, port: str | int, nick: str, secure: bool = False) -> str:
    s = _session()
    try:
        port_i = int(port)
    except (TypeError, ValueError):
        s.error = '端口必须是数字'
        return _json(s.state())
    if not str(nick).strip():
        s.error = '昵称不能为空'
        return _json(s.state())
    try:
        s._call(s._connect(str(host).strip(), port_i, str(nick).strip(),
                           bool(secure)))
        s.error = ''
    except Exception as exc:                          # noqa: BLE001
        s.error = str(exc) or exc.__class__.__name__
        s.info = s.error
    return _json(s.state())


def create(exchange_three: bool = False, allow_pinghu: bool = False) -> str:
    return _run_state(_session()._create, bool(exchange_three),
                      bool(allow_pinghu))


def join(room: str) -> str:
    return _run_state(_session()._join, str(room or '').strip().upper())


def ready() -> str:
    return _run_state(_session()._send, 'ready')


def start() -> str:
    return _run_state(_session()._send, 'start')


def rooms() -> str:
    return _run_state(_session()._rooms)


def leave() -> str:
    return _run_state(_session()._leave)


def again() -> str:
    return _run_state(_session()._send, 'again')


def close() -> str:
    return _run_state(_session()._close)


def act(kind: str, tile: int = -1, suit: int = -1, tiles='') -> str:
    """转发一局内的动作（discard/pung/kong/win/pass/exchange/miss）。"""
    s = _session()
    payload = {}
    if kind == 'discard':
        payload['tile'] = int(tile)
    elif kind in ('kong_an', 'kong_add'):
        if int(tile) >= 0:
            payload['tile'] = int(tile)
    elif kind == 'exchange':
        payload['tiles'] = _parse_tiles(tiles)
    elif kind == 'miss':
        payload['suit'] = int(suit)
    try:
        s._call(s._send(kind, **payload))
    except Exception as exc:                          # noqa: BLE001
        s.error = str(exc) or exc.__class__.__name__
    return _json(s.state())


def state() -> str:
    return _json(_session().state())


__all__ = ['connect', 'create', 'join', 'ready', 'start', 'rooms', 'leave', 'again',
           'close', 'act', 'state']
