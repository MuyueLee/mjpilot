"""房间与对局服务端（标准库 asyncio，无第三方依赖）。

口径：design/03-协议与联网.md §3–§7、design/11-模块接口.md `net.server`。

设计要点
- **服务端权威**：洗牌/校验/结算都在 ``room.game``（core.state.Game）里，
  本层只负责连接、房间、串行化、裁剪与广播，绝不把种子或牌墙发出去。
- **每房一把锁**：``Room.lock`` 串行 ``game.apply``，锁内应用后立即广播增量。
- **按座位裁剪**：``trim`` 把他人摸到的牌降级为 ``count``，他人手牌只留张数，
  种子/牌墙/缺门余张等服务端机密字段一律剔除。
- **重连**：token 一次性、默认 60s 有效；成功重连即换发新 token，
  过期则座位置为彻底托管。
- **房间上限 20**：超限抛 ``QueueFull(position)`` 给出排队位次。
"""

from __future__ import annotations

import asyncio
import hmac
import random
import secrets
import ssl
import time
import traceback
from dataclasses import dataclass, field, replace
from typing import Any, Callable

from ..core.errors import Err
from ..core.rules import DEFAULT_RULES
from .proto import MAX_FRAME, decode, encode, msg_for, valid
from .security import auth_response

SEATS = 4
"""每房座位数。"""
_JOIN_LEGACY = object()
"""直接调用 join_room 时的旧幂等语义；协议 join 会显式传入 token（可缺省为 None）。"""
MAX_ROOMS = 20
"""同时在线房间上限，超限排队。"""
MAX_LOG = 200
"""每房保留的最近事件条数（重连回放用）。"""
RESUME_TTL = 60.0
"""重连 token 有效期（秒）。"""
HEARTBEAT = 5.0
"""心跳间隔（秒）。"""
OFFLINE_AFTER = 15.0
"""心跳 3 次失败判离线（秒）。"""

#: 任何人都不该收到的服务端机密字段（§7 防作弊）。
SECRET_KEYS = frozenset({'seed', 'rng', 'wall', 'wall_order', 'deck',
                         'void_left', 'shuffle'})
#: 属于"摸进手牌"的私有事件：他人收到时只给张数。
HIDDEN_EVENTS = frozenset({'draw', 'deal', 'hand', 'draw_tile'})
#: 私有事件里承载牌面的字段。
HIDDEN_FIELDS = ('tile', 'tiles', 'hand', 'hand_tiles')


# ---------------------------------------------------------------- 裁剪


def _count_of(value: Any) -> int:
    """把牌面字段折算成张数。"""
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, (list, tuple)):
        if len(value) == 27 and all(isinstance(x, int) for x in value):
            return sum(value)
        return len(value)
    if isinstance(value, dict):
        return sum(_count_of(v) for v in value.values())
    return 0


def _hidden_count(obj: dict) -> int | None:
    """私有事件里被隐藏的牌面张数：单张 ``tile`` 记 1，其余字段折算。"""
    if 'tile' in obj:
        value = obj['tile']
        if isinstance(value, int) and not isinstance(value, bool):
            return 1
        return _count_of(value)
    for key in ('tiles', 'hand', 'hand_tiles'):
        if key in obj:
            return _count_of(obj[key])
    return None


def _is_hidden(obj: dict) -> bool:
    """该 dict 是否描述"某个座位的私有牌面"。"""
    if obj.get('e') in HIDDEN_EVENTS:
        return True
    return 'hand' in obj or 'hand_tiles' in obj


def trim(obj: Any, viewer: int, owner: int | None = None) -> Any:
    """按座位裁剪：他人私有牌面只留张数，机密字段一律剔除。

    语义（design/03 §3）：
    - 他人摸到的牌不带 ``tile``，只带 ``count``；
    - 他人手牌只给张数，牌河/明牌/已胡等公开信息原样保留；
    - ``SECRET_KEYS`` 无论谁看都删掉。
    """
    if isinstance(obj, dict):
        seat = obj.get('seat', owner)
        is_mine = seat is None or seat == viewer
        hidden = (not is_mine) and _is_hidden(obj)
        out: dict = {}
        for key, val in obj.items():
            if key in SECRET_KEYS:
                continue
            if hidden and key in HIDDEN_FIELDS:
                continue
            # 以座位号为键的映射：顺手把 owner 传下去，防止无 seat 字段的泄漏
            if (isinstance(val, dict) and val
                    and all(isinstance(k, str) and k.isdigit() for k in val)):
                out[key] = {k: trim(v, viewer, int(k)) for k, v in val.items()}
                continue
            out[key] = trim(val, viewer, owner)
        if hidden:
            count = _hidden_count(obj)
            if count is not None:
                out['count'] = count
        return out
    if isinstance(obj, (list, tuple)):
        return [trim(item, viewer, owner) for item in obj]
    return obj


# ---------------------------------------------------------------- 数据结构


class QueueFull(Err):
    """房间数达到上限：携带排队位次（从 1 开始）。"""

    def __init__(self, position: int, msg: str = '', limit: int | None = None):
        cap = MAX_ROOMS if limit is None else int(limit)
        super().__init__('E_SERVER_FULL',
                         msg or f'服务器已满 {cap} 房，排队位次 {position}')
        self.position = position
        self.limit = cap


@dataclass
class Seat:
    """一个座位：座位号、昵称、重连 token、连接与心跳状态。"""

    room_id: str
    seat: int
    nick: str
    token: str = ''
    ready: bool = False
    trust: bool = False
    connected: bool = False
    writer: Any = field(default=None, repr=False)
    seq_in: int = 0
    seq_out: int = 0
    epoch: int = 0
    last_seen: float = 0.0

    def next_out(self) -> int:
        """下行 evt 序号（每座位独立，重连后延续）。"""
        self.seq_out += 1
        return self.seq_out


class Room:
    """一间房：4 个座位 + 一把锁 + 一局状态。"""

    def __init__(self, room_id: str, owner: str):
        self.room_id = room_id
        self.owner = owner
        self.seats: list[Seat | None] = [None] * SEATS
        self.status = 'waiting'      # idle / waiting / ready / playing / settled
        self.game = None
        self._settled = False
        self.lock = asyncio.Lock()
        self.log: list[dict] = []
        self.round = 0
        self.seed = 0
        self.game_id = ''
        self.created = 0.0
        self.task: asyncio.Task | None = None
        self.rules = None            # 房间级规则覆盖；None 时用服务端默认规则

    def players(self) -> list[Seat]:
        return [s for s in self.seats if s is not None]

    def size(self) -> int:
        return sum(1 for s in self.seats if s is not None)

    def full(self) -> bool:
        return self.size() == SEATS

    def free_seat(self) -> int | None:
        for idx, seat in enumerate(self.seats):
            if seat is None:
                return idx
        return None

    def all_ready(self) -> bool:
        return self.full() and all(s.ready for s in self.players())

    def seat_of(self, nick: str) -> int | None:
        for idx, seat in enumerate(self.seats):
            if seat is not None and seat.nick == nick:
                return idx
        return None

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return f'<Room {self.room_id} {self.status} {self.size()}/{SEATS}>'


@dataclass
class _Token:
    """一次性重连 token 的登记项。"""

    room_id: str
    seat: int
    expires: float


class _Session:
    """一条连接的会话状态（未入座时也能收发 err/ack）。"""

    __slots__ = ('server', 'reader', 'writer', 'nick', 'seat', 'seq_in',
                 'epoch', 'auth_nonce', 'authed')

    def __init__(self, server: 'Server', reader: asyncio.StreamReader,
                 writer: asyncio.StreamWriter):
        self.server = server
        self.reader = reader
        self.writer = writer
        self.nick = ''
        self.seat: Seat | None = None
        self.seq_in = 0
        self.epoch = 0
        self.auth_nonce: str | None = None
        self.authed = not bool(server.app_secret)


# ---------------------------------------------------------------- 服务端


class Server:
    """异步房间服务端。``rules`` 默认取 ``core.rules`` 的 v7 口径。"""

    MAX_ROOMS = MAX_ROOMS

    def __init__(
        self,
        rules=DEFAULT_RULES,
        *,
        game_factory: Callable[[int, Any], Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
        token_ttl: float = RESUME_TTL,
        heartbeat: float = HEARTBEAT,
        offline_after: float = OFFLINE_AFTER,
        max_rooms: int = MAX_ROOMS,
        auto_start: bool = True,
        recent: int = MAX_LOG,
        seed: int | Callable[[], int] | None = None,
        ai_level: str = 'normal',
        fill_ai: bool = False,
        app_secret: str | bytes | None = None,
        ssl_context: ssl.SSLContext | None = None,
    ):
        self.rules = rules
        self._game_factory = game_factory or self._default_game
        self.clock = clock
        self.token_ttl = token_ttl
        self.heartbeat = heartbeat
        self.offline_after = offline_after
        self.max_rooms = max_rooms
        self.auto_start = auto_start
        self.recent = recent
        self.seed = seed
        self.ai_level = ai_level
        self.fill_ai = fill_ai
        self.app_secret = (app_secret.encode('utf-8')
                           if isinstance(app_secret, str) else app_secret)
        self.ssl_context = ssl_context
        self.require_auth = bool(self.app_secret)
        self._agents: dict[int, object] = {}

        self.rooms: dict[str, Room] = {}
        self.queue: list[tuple[str, float]] = []
        self.port = 0
        self.exceptions: list[str] = []   # 处理连接时的异常摘要，便于排障

        self._tokens: dict[str, _Token] = {}
        self._tasks: list[asyncio.Task] = []
        self._server: asyncio.AbstractServer | None = None
        self._started = asyncio.Event()
        self._stop = asyncio.Event()
        self._closed = False
        self._sweeper_task: asyncio.Task | None = None

    # ------------------------------------------------------------ 生命周期

    async def serve(self, host: str = '127.0.0.1', port: int = 9700) -> None:
        """监听 ``host:port`` 并常驻，直到 ``close()``。"""
        self._server = await asyncio.start_server(
            self._handle_conn, host, port, limit=MAX_FRAME + 2,
            ssl=self.ssl_context)
        sockets = self._server.sockets or []
        self.port = sockets[0].getsockname()[1] if sockets else port
        self._sweeper_task = asyncio.create_task(self._sweeper())
        self._started.set()
        try:
            await self._stop.wait()
        finally:
            await self._shutdown()

    async def close(self) -> None:
        """停止监听并清理所有连接与后台任务（幂等）。"""
        self._stop.set()
        await self._shutdown()

    async def _shutdown(self) -> None:
        if self._closed:
            return
        self._closed = True
        srv, self._server = self._server, None
        if srv is not None:
            srv.close()
            try:
                await srv.wait_closed()
            except Exception:  # pragma: no cover - 关停期偶发
                pass
        tasks = [t for t in self._tasks if not t.done()]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        for room in list(self.rooms.values()):
            for seat in room.players():
                writer, seat.writer = seat.writer, None
                seat.connected = False
                if writer is not None:
                    try:
                        writer.close()
                    except Exception:
                        pass

    # ------------------------------------------------------------ 房间 API

    def create_room(self, owner_nick: str, exchange_three: bool | None = None,
                    allow_pinghu: bool | None = None) -> str:
        """建房并返回 4 位房间号；房主坐 0 号位。

        房间数达到上限时登记排队并抛 ``QueueFull(position)``。
        """
        if not isinstance(owner_nick, str) or not owner_nick.strip():
            raise Err('E_BAD_ACTION', '昵称为空')
        if len(self.rooms) >= self.max_rooms:
            self.queue = [q for q in self.queue if q[0] != owner_nick]
            self.queue.append((owner_nick, self.clock()))
            raise QueueFull(len(self.queue), limit=self.max_rooms)
        room_id = self._new_room_id()
        room = Room(room_id, owner_nick)
        room.rules = self.rules
        if exchange_three is not None:
            room.rules = replace(room.rules, exchange_three=bool(exchange_three))
        if allow_pinghu is not None:
            room.rules = replace(room.rules, allow_pinghu=bool(allow_pinghu))
        room.created = self.clock()
        room.seats[0] = self._make_seat(room, 0, owner_nick)
        self.rooms[room_id] = room
        self._ensure_room_loop(room)
        return room_id

    def join_room(self, room_id: str, nick: str, token=_JOIN_LEGACY) -> int:
        """入座并返回座位号 0..3。满员抛 ``Err('E_ROOM_FULL')``。

        协议层只有带上该座位当前 token 才回到原座位；仅凭同名只能另占空位，
        避免他人用昵称抢座/踢掉原连接（重连仍走 ``resume``）。
        """
        if not isinstance(nick, str) or not nick.strip():
            raise Err('E_BAD_ACTION', '昵称为空')
        room = self._room(room_id)
        if room.status in ('playing', 'settled'):
            raise Err('E_BAD_STATE', '对局已开始，无法加入')
        existing = room.seat_of(nick)
        if existing is not None:
            seat_obj = room.seats[existing]
            if token is _JOIN_LEGACY:
                return existing
            if isinstance(token, str) and token and seat_obj.token == token:
                return existing
        idx = room.free_seat()
        if idx is None:
            raise Err('E_ROOM_FULL', '房间已满 4 人')
        room.seats[idx] = self._make_seat(room, idx, nick)
        if room.full():
            room.status = 'ready'
        return idx

    def leave_room(self, room_id: str, seat: int) -> None:
        """空出座位；房间空了就销毁。"""
        room = self.rooms.get(str(room_id or '').upper())
        if room is None:
            return
        if not 0 <= seat < SEATS or room.seats[seat] is None:
            return
        seat_obj = room.seats[seat]
        self._drop_tokens(seat_obj)
        room.seats[seat] = None
        if room.size() == 0:
            self.close_room(room.room_id)
        else:
            room.status = 'ready' if room.full() else 'waiting'

    def close_room(self, room_id: str, reason: str = '') -> None:
        """解散房间（``playing`` 中由上层按流局结算）。"""
        room = self.rooms.pop(str(room_id or '').upper(), None)
        if room is None:
            return
        if room.task is not None:
            room.task.cancel()
            room.task = None
        for seat in room.players():
            self._drop_tokens(seat)
            writer, seat.writer = seat.writer, None
            seat.connected = False
            if writer is not None:
                try:
                    writer.close()
                except Exception:
                    pass
        room.status = 'idle'

    def dequeue(self) -> tuple[str, str] | None:
        """腾出房位后从队列取一个房主建房，返回 ``(room_id, nick)``。"""
        if not self.queue or len(self.rooms) >= self.max_rooms:
            return None
        nick, _ = self.queue.pop(0)
        return self.create_room(nick), nick

    def resume(self, token: str) -> Seat | None:
        """用一次性 token 收回座位；无效/过期返回 ``None``。

        成功即作废旧 token 并换发新的（仍是一次性 + 60s）。
        过期则座位置为彻底托管，可由房主替换。
        """
        if not isinstance(token, str) or not token:
            return None
        entry = self._tokens.pop(token, None)
        if entry is None:
            return None
        room = self.rooms.get(entry.room_id)
        if room is None:
            return None
        seat = room.seats[entry.seat]
        if seat is None or seat.token != token:
            return None
        if self.clock() > entry.expires:
            seat.trust = True
            seat.connected = False
            return None
        self._issue_token(seat)
        seat.trust = False
        return seat

    # ------------------------------------------------------------ 对局

    async def start_game(self, room_id: str, *, fill: bool = False) -> None:
        """开局：建 ``Game``、广播 ``snap`` 与初始事件。

        ``fill=True`` 时空位由托管 AI 补齐（单机模式：房主 + 三家电脑）。
        """
        room = self._room(room_id)
        async with room.lock:
            if room.status == 'playing':
                raise Err('E_BAD_STATE', '对局进行中')
            seed = self._new_seed()
            # 先建 Game：缺 core.state 时在这里报 E_NO_CORE，房间状态不动
            game = self._make_game(seed, room)
            if fill:
                for idx in range(SEATS):
                    if room.seats[idx] is None:
                        room.seats[idx] = self._make_seat(
                            room, idx, f'AI{idx}', trust=True)
            players = room.players()
            if len(players) < SEATS:
                raise Err('E_BAD_STATE', f'人数不足: {len(players)}/{SEATS}')
            room.round += 1
            room.seed = seed
            room.game_id = f'{room.room_id}-{room.round}'
            room.game = game
            room.log.clear()
            room._settled = False
            room.status = 'playing'
            for seat in players:
                seat.ready = False
                await self._send_snap(room, seat)
            events = list(self._events_of(room.game))
            if events:
                self._log(room, events)
                await self._broadcast(room, events)
            await self._broadcast_event(room, {
                'e': 'start', 'game_id': room.game_id,
                'round': room.round, 'seats': self._roster(room)})
        await self._pump_hosted(room)

    async def _settle_room(self, room: Room) -> None:
        """终局结算：算一次分，写进房间日志并广播，同时补一帧终局快照。"""
        game = room.game
        if game is None or getattr(room, '_settled', False):
            return
        room._settled = True
        try:
            delta = game.settle() if hasattr(game, 'settle') else {}
        except Exception:
            self.exceptions.append(traceback.format_exc(limit=3))
            delta = {}
        seats = range(len(getattr(game, 'players', []) or [])) or range(4)
        # 零分座位也要列出来，客户端才能画满四行
        full = {str(s): int((delta or {}).get(s, 0)) for s in seats}
        liuju = bool(getattr(game, 'is_liuju', lambda: False)())
        payload = {
            'e': 'settle',
            'delta': full,
            'wins': list(getattr(game, 'win_log', []) or []),
            # 流局信息只在真流局时给，避免非流局被误读成「查过叫」
            'pigs': list(game.pigs()) if liuju else [],
            'callers': ({str(k): v for k, v in game.check_call()[0].items()}
                        if liuju else {}),
            'no_call': (list(game.check_call()[1]) if liuju else []),
            'liuju': liuju,
            # 逐笔得分明细（分 - 原因 - 谁给谁），来自同一套结算实现
            'ledger': [dict(it) for it in (getattr(game, 'settle_ledger', []) or [])
                       if isinstance(it, dict)],
        }
        # 写进房间日志，重连 replay 才看得到结算
        room.log.append(dict(payload, seq=len(room.log) + 1))
        await self._broadcast_event(room, payload)
        # 终局补一帧快照，客户端状态不会停在 playing
        for seat in room.players():
            await self._send_snap(room, seat)

    async def _room_loop(self, room: Room) -> None:
        """房间心跳：离线判托管、响应窗口超时自动 ``pass``。"""
        while not self._stop.is_set():
            try:
                await asyncio.wait_for(self._stop.wait(), self.heartbeat)
                return
            except asyncio.TimeoutError:
                pass
            if room.room_id not in self.rooms:
                return
            now = self.clock()
            for seat in self.check_offline(now, room=room):
                await self._broadcast_event(room, {
                    'e': 'trust', 'seat': seat.seat, 'on': True})
            await self._window_timeout(room)
            await self._pump_hosted(room)

    async def _pump_hosted(self, room: Room, rounds: int = 64) -> None:
        """连续推进托管位，直到轮不到电脑为止（不必等下一次心跳）。"""
        for _ in range(rounds):
            if not await self._drive_hosted(room):
                return

    async def _drive_hosted(self, room: Room) -> bool:
        """托管位由 AI 代打（也覆盖 ``start(fill=True)`` 补进来的电脑座位）。

        返回是否真的走了一步；无人可动返回 ``False``。
        """
        game = room.game
        if game is None or room.status != 'playing' or room.game.over:
            return False
        for seat in room.players():
            if not getattr(seat, 'trust', False):
                continue
            try:
                opts = game.actions(seat.seat)
            except Exception:
                continue
            if not opts:
                continue
            try:
                agent = self._agent_for(room, seat.seat)
                action = agent.decide(game.view(seat.seat))
                async with room.lock:
                    events = game.apply(seat.seat, action) or []
                self._log(room, events)
                await self._broadcast(room, events)
                if getattr(game, 'over', False):
                    room.status = 'settled'
                    await self._settle_room(room)
            except Exception:
                self.exceptions.append(traceback.format_exc(limit=3))
                return False
            return True
        return False

    def _agent_for(self, room, seat: int):
        """按（房间种子, 座位）派生 AI，保证同一 seed 的托管行为可复现。"""
        from ..agents.rule_ai import make_agent
        agents = getattr(self, '_agents', None)
        if agents is None:
            agents = self._agents = {}
        key = (getattr(room, 'game_id', '') or getattr(room, 'room_id', ''), seat)
        if key not in agents:
            seed = getattr(room, 'seed', 0) or 0
            agents[key] = make_agent(getattr(self, 'ai_level', 'normal'),
                                     rng=random.Random(seed * 31 + seat),
                                     clock=self.clock)
        return agents[key]

    async def _window_timeout(self, room: Room) -> None:
        """响应窗口（碰杠胡）超时：默认 8s 后自动 pass（由 game 暴露 deadline）。"""
        game = room.game
        if game is None or room.status != 'playing':
            return
        deadline = getattr(game, 'window_deadline', None)
        pending = getattr(game, 'pending', None)
        if not deadline or pending is None or self.clock() < deadline:
            return
        try:
            async with room.lock:
                if hasattr(game, 'expire_window'):
                    events = game.expire_window() or []
                else:
                    events = game.apply(pending, {'kind': 'pass'}) or []
                if not events:
                    return
                self._log(room, events)
                await self._broadcast(room, events)
                if getattr(game, 'over', False):
                    room.status = 'settled'
                    await self._settle_room(room)
        except Err:
            pass

    # ------------------------------------------------------------ 心跳 / 托管

    def check_offline(self, now: float | None = None,
                      room: Room | None = None) -> list[Seat]:
        """心跳超时（默认 15s）的座位置为托管，返回本次判离线的座位。"""
        now = self.clock() if now is None else now
        rooms = [room] if room is not None else list(self.rooms.values())
        out: list[Seat] = []
        for item in rooms:
            for seat in item.players():
                if not seat.connected or seat.trust:
                    continue
                if now - seat.last_seen >= self.offline_after:
                    seat.trust = True
                    seat.connected = False
                    writer, seat.writer = seat.writer, None
                    if writer is not None:
                        try:
                            writer.close()
                        except Exception:
                            pass
                    out.append(seat)
        return out

    # ------------------------------------------------------------ 连接处理

    async def _handle_conn(self, reader: asyncio.StreamReader,
                           writer: asyncio.StreamWriter) -> None:
        session = _Session(self, reader, writer)
        try:
            if self.require_auth:
                session.auth_nonce = secrets.token_urlsafe(24)
                await self._write(writer, {
                    't': 'auth', 'p': {'nonce': session.auth_nonce}})
            while not self._stop.is_set():
                try:
                    raw = await reader.readline()
                except (ValueError, asyncio.LimitOverrunError):
                    await self._write(writer, {
                        't': 'err',
                        'p': {'code': 'E_TOO_LONG',
                              'msg': f'单帧上限 {MAX_FRAME} 字节'}})
                    break
                if not raw:
                    break
                body = raw[:-2] if raw.endswith(b'\r\n') else raw[:-1]
                if len(body) > MAX_FRAME:
                    await self._write(writer, {
                        't': 'err',
                        'p': {'code': 'E_TOO_LONG',
                              'msg': f'单帧上限 {MAX_FRAME} 字节'}})
                    break
                if not body.strip():
                    continue
                try:
                    frame = decode(body)
                except Err as exc:
                    await self._write(writer, {
                        't': 'err', 'p': {'code': exc.code, 'msg': exc.msg}})
                    break
                if not await self._dispatch(session, frame):
                    break
        except (ConnectionError, asyncio.IncompleteReadError,
                asyncio.CancelledError):
            pass
        except Exception:  # 单连接故障不影响其它房间
            self.exceptions.append(traceback.format_exc(limit=3))
        finally:
            self._detach(session)
            try:
                writer.close()
            except Exception:
                pass

    async def _dispatch(self, session: _Session, frame: dict) -> bool:
        """处理一帧；返回 ``False`` 表示断开连接。"""
        kind = frame['t']
        payload = frame.get('p') or {}
        now = self.clock()
        if session.seat is not None:
            session.seat.last_seen = now
        if not valid(frame, session.seq_in):
            await self._err(session, 'E_BAD_SEQ',
                            f'seq 必须单调递增: {frame.get("seq")!r} <= {session.seq_in}')
            return False
        session.seq_in = frame['seq']
        seq = frame['seq']

        if self.require_auth and not session.authed:
            is_hello = kind == 'hello' or (
                kind == 'act' and payload.get('kind') == 'hello')
            if not is_hello:
                await self._err(session, 'E_AUTH', '请先完成应用认证')
                return False
            supplied = payload.get('auth')
            expected = auth_response(self.app_secret, session.auth_nonce or '')
            if not isinstance(supplied, str) or not hmac.compare_digest(supplied, expected):
                await self._err(session, 'E_AUTH', '应用认证失败')
                return False
            session.authed = True
            session.auth_nonce = None

        if kind == 'ping':
            await self._write(session.writer, {
                't': 'pong', 'p': {'ts': payload.get('ts')}})
            return True
        if kind == 'hello':
            session.nick = payload['nick']
            await self._ack(session, seq)
            await self._hall(session)
            return True
        if kind == 'resume':
            return await self._resume(session, payload, seq)
        return await self._act(session, payload, seq)

    async def _act(self, session: _Session, payload: dict, seq: int) -> bool:
        """所有房间/对局操作都集中在 act 的 ``p.kind`` 上。"""
        kind = payload.get('kind') or ''
        try:
            if kind == 'hello':
                session.nick = str(payload.get('nick') or session.nick)
                await self._ack(session, seq)
                await self._hall(session)
                return True
            if kind == 'rooms':
                await self._ack(session, seq)
                await self._hall(session)
                return True
            if kind == 'create':
                if session.seat is not None:
                    raise Err('E_BAD_STATE', '已在房间中，先离开再建房')
                nick = session.nick or '玩家'
                flag = payload.get('exchange_three')
                pinghu_flag = payload.get('allow_pinghu')
                room_id = self.create_room(
                    nick, exchange_three=(None if flag is None else bool(flag)),
                    allow_pinghu=(None if pinghu_flag is None
                                  else bool(pinghu_flag)))
                room = self.rooms[room_id]
                seat = room.seats[0]
                self._bind(session, seat)
                await self._send_snap(room, seat)
                await self._ack(session, seq, room=room_id, seat=0,
                                token=seat.token)
                await self._broadcast_roster(room)
                return True
            if kind == 'join':
                nick = session.nick or '玩家'
                room_id = str(payload.get('room') or '').upper()
                if (session.seat is not None
                        and session.seat.room_id != room_id):
                    raise Err('E_BAD_STATE', '已在其它房间中，先离开')
                idx = self.join_room(room_id, nick, payload.get('token'))
                room = self.rooms[room_id]
                seat = room.seats[idx]
                self._bind(session, seat)
                await self._send_snap(room, seat)
                await self._ack(session, seq, room=room_id, seat=idx,
                                token=seat.token)
                await self._broadcast_roster(room)
                return True
            if kind == 'ready':
                seat = self._need_seat(session)
                room = self._room(seat.room_id)
                if room.status == 'playing':
                    raise Err('E_BAD_STATE', '对局进行中')
                seat.ready = True
                await self._ack(session, seq)
                await self._broadcast_event(room, {
                    'e': 'ready', 'seat': seat.seat})
                if self.auto_start and room.all_ready():
                    await self.start_game(room.room_id, fill=self.fill_ai)
                return True
            if kind == 'start':
                seat = self._need_seat(session)
                room = self._room(seat.room_id)
                if seat.seat != 0:
                    raise Err('E_NOT_OWNER', '只有房主可以开始')
                await self.start_game(room.room_id, fill=self.fill_ai)
                await self._ack(session, seq)
                return True
            if kind == 'leave':
                seat = self._need_seat(session)
                room_id = seat.room_id
                self.leave_room(room_id, seat.seat)
                session.seat = None
                await self._ack(session, seq)
                room = self.rooms.get(room_id)
                if room is not None:
                    await self._broadcast_roster(room)
                return True
            if kind == 'kick':
                seat = self._need_seat(session)
                room = self._room(seat.room_id)
                if seat.seat != 0:
                    raise Err('E_NOT_OWNER', '只有房主可以踢人')
                target = payload.get('seat')
                if not isinstance(target, int) or not 0 <= target < SEATS:
                    raise Err('E_BAD_ACTION', '座位号非法')
                if target == seat.seat:
                    raise Err('E_BAD_ACTION', '不能踢自己')
                kicked = room.seats[target]
                if kicked is None:
                    raise Err('E_BAD_ACTION', '该座位没人')
                self.leave_room(room.room_id, target)
                await self._ack(session, seq)
                await self._broadcast_roster(room)
                if kicked.writer is not None:
                    await self._write(kicked.writer, {
                        't': 'err', 'p': {'code': 'E_KICKED', 'msg': '已被房主请出'}})
                return True
            if kind == 'dissolve':
                seat = self._need_seat(session)
                room = self._room(seat.room_id)
                if seat.seat != 0:
                    raise Err('E_NOT_OWNER', '只有房主可以解散')
                self.close_room(room.room_id)
                await self._ack(session, seq)
                return True
            if kind == 'again':
                seat = self._need_seat(session)
                room = self._room(seat.room_id)
                if room.status != 'settled':
                    raise Err('E_BAD_STATE', '当前不能再来一局')
                await self.start_game(room.room_id)
                await self._ack(session, seq)
                return True
            await self._game_action(session, payload, seq)
        except QueueFull as exc:
            await self._ack(session, seq, ok=False, code=exc.code,
                            msg=exc.msg, queue=exc.position)
        except Err as exc:
            await self._ack(session, seq, ok=False, code=exc.code,
                            msg=exc.msg or msg_for(exc.code))
        except Exception:
            self.exceptions.append(traceback.format_exc(limit=3))
            await self._ack(session, seq, ok=False, code='E_INTERNAL',
                            msg=msg_for('E_INTERNAL'))
        return True

    async def _game_action(self, session: _Session, payload: dict,
                           seq: int) -> None:
        """把 act 原样交给 ``game.apply``：座位由服务端定，客户端说了不算。"""
        seat = self._need_seat(session)
        room = self._room(seat.room_id)
        action = {k: v for k, v in payload.items() if k != 'game_id'}
        game_id = payload.get('game_id')
        claimed = payload.get('seat')
        if claimed is not None and claimed != seat.seat:
            # §7：动作带座位，服务端校验归属，客户端说了不算
            raise Err('E_BAD_ACTION', f'座位归属不匹配: {claimed} != {seat.seat}')
        async with room.lock:
            if room.game is None:
                raise Err('E_BAD_STATE', '对局尚未开始')
            if game_id is not None and game_id != room.game_id:
                raise Err('E_BAD_GAME', f'对局号不匹配: {game_id}')
            events = room.game.apply(seat.seat, action) or []
            self._log(room, events)
            await self._broadcast(room, events)
            if (getattr(room.game, 'over', False)
                    or getattr(room.game, 'settled', False)):
                room.status = 'settled'
                await self._settle_room(room)
        await self._pump_hosted(room)
        await self._ack(session, seq)

    async def _resume(self, session: _Session, payload: dict, seq: int) -> bool:
        """重连：token 一次性，成功后换发新 token，回 snap + 最近事件。"""
        seat = self.resume(payload['token'])
        if seat is None:
            await self._ack(session, seq, ok=False, code='E_TOKEN_INVALID',
                            msg=msg_for('E_TOKEN_INVALID'))
            return False
        room = self.rooms.get(seat.room_id)
        if room is None:
            await self._ack(session, seq, ok=False, code='E_TOKEN_INVALID',
                            msg=msg_for('E_TOKEN_INVALID'))
            return False
        old_writer = seat.writer
        seat.writer = session.writer
        seat.connected = True
        seat.trust = False
        seat.epoch += 1                  # 旧连接自此作废
        seat.last_seen = self.clock()
        session.seat = seat
        session.nick = seat.nick
        session.epoch = seat.epoch
        if old_writer is not None and old_writer is not session.writer:
            try:
                old_writer.close()
            except Exception:
                pass
        await self._send_snap(room, seat)
        for event in list(room.log)[-self.recent:]:
            await self._send_seat(seat, {
                'seq': seat.next_out(), 't': 'evt',
                'p': {**trim(event, seat.seat), 'replay': True}})
        await self._ack(session, seq, room=room.room_id, seat=seat.seat,
                        token=seat.token)
        await self._broadcast_roster(room)
        return True

    # ------------------------------------------------------------ 发送

    async def _send_snap(self, room: Room, seat: Seat) -> None:
        if seat.writer is None:
            return
        payload = {
            'room': room.room_id,
            'game_id': room.game_id,
            'status': room.status,
            'you': seat.seat,
            'seat': seat.seat,
            'seats': self._roster(room),
            'game': trim(self._view(room, seat), seat.seat),
            'token': seat.token,
        }
        await self._send_seat(seat, {'t': 'snap', 'p': payload})

    async def _send_seat(self, seat: Seat, frame: dict) -> bool:
        writer = seat.writer
        if writer is None:
            return False
        ok = await self._write(writer, frame)
        if not ok:
            seat.connected = False
            seat.writer = None
        return ok

    async def _write(self, writer: asyncio.StreamWriter | None,
                     frame: dict) -> bool:
        if writer is None:
            return False
        try:
            data = encode(frame)
        except Err:
            try:
                data = encode({'t': 'err', 'p': {
                    'code': 'E_TOO_LONG',
                    'msg': f'单帧上限 {MAX_FRAME} 字节'}})
            except Err:  # pragma: no cover - 兜底
                return False
        try:
            writer.write(data)
            await writer.drain()
            return True
        except (ConnectionError, OSError, RuntimeError):
            return False

    async def _broadcast(self, room: Room, events: list) -> None:
        """逐座位裁剪后广播事件；每条 evt 带该座位自己的下行 seq。

        事件之后补一条 ``snap``：客户端要靠它算合法动作，否则只有 evt 无法决策。
        """
        for event in events:
            for seat in room.players():
                if seat.writer is None:
                    continue
                await self._send_seat(seat, {
                    'seq': seat.next_out(), 't': 'evt',
                    'p': trim(event, seat.seat)})
        if events and room.game is not None:
            for seat in room.players():
                if seat.writer is None:
                    continue
                await self._send_seat(seat, {
                    't': 'snap',
                    'p': {
                        'room': room.room_id,
                        'game_id': room.game_id,
                        'status': room.status,
                        'you': seat.seat,
                        'seat': seat.seat,
                        'seats': self._roster(room),
                        'game': trim(self._view(room, seat), seat.seat),
                    }})

    async def _broadcast_event(self, room: Room, payload: dict) -> None:
        for seat in room.players():
            if seat.writer is None:
                continue
            await self._send_seat(seat, {
                'seq': seat.next_out(), 't': 'evt',
                'p': trim(payload, seat.seat)})

    async def _broadcast_roster(self, room: Room) -> None:
        await self._broadcast_event(room, {'e': 'seats',
                                           'seats': self._roster(room)})

    async def _hall(self, session: _Session) -> None:
        await self._write(session.writer, {'t': 'evt', 'p': {
            'e': 'rooms', 'rooms': self.rooms_info(),
            'queued': len(self.queue)}})

    async def _ack(self, session: _Session, seq: int, ok: bool = True,
                   **extra) -> None:
        payload = {'seq': seq, 'ok': ok}
        payload.update(extra)
        await self._write(session.writer, {'t': 'ack', 'p': payload})

    async def _err(self, session: _Session, code: str, msg: str = '') -> None:
        await self._write(session.writer, {
            't': 'err', 'p': {'code': code, 'msg': msg or msg_for(code)}})

    # ------------------------------------------------------------ 工具

    def rooms_info(self) -> list[dict]:
        """大厅列表：不泄漏 token 与种子。"""
        out = []
        for room_id in sorted(self.rooms):
            room = self.rooms[room_id]
            out.append({
                'room': room_id, 'status': room.status,
                'players': room.size(), 'size': SEATS,
                'full': room.full(), 'owner': room.owner,
                'round': room.round})
        return out

    def _roster(self, room: Room) -> list[dict]:
        return [{
            'seat': seat.seat, 'nick': seat.nick,
            'ready': seat.ready, 'trust': seat.trust,
            'online': seat.connected,
        } for seat in room.players()]

    def _view(self, room: Room, seat: Seat) -> Any:
        """取该座位视角；优先 ``view``，回退 ``snapshot``（design/11 两种命名都有）。"""
        game = room.game
        if game is None:
            return {'you': seat.seat, 'status': room.status}
        fn = getattr(game, 'view', None) or getattr(game, 'snapshot', None)
        if fn is None:
            return {'you': seat.seat}
        try:
            return fn(seat.seat)
        except Err:
            raise
        except Exception:
            self.exceptions.append(traceback.format_exc(limit=3))
            raise Err('E_INTERNAL', '游戏状态导出失败') from None

    def _events_of(self, game) -> list:
        ev = getattr(game, 'events', None)
        if ev is None:
            return []
        items = ev() if callable(ev) else ev
        return list(items or [])

    def _log(self, room: Room, events: list) -> None:
        room.log.extend(events)
        if len(room.log) > self.recent:
            del room.log[:len(room.log) - self.recent]

    def _room(self, room_id: str) -> Room:
        room = self.rooms.get(str(room_id or '').upper())
        if room is None:
            raise Err('E_NO_ROOM', f'房间不存在: {room_id}')
        return room

    def _need_seat(self, session: _Session) -> Seat:
        if session.seat is None:
            raise Err('E_BAD_ACTION', '尚未入座')
        if session.epoch != session.seat.epoch:
            raise Err('E_OFFLINE', '连接已被新的重连替换')
        return session.seat

    def _bind(self, session: _Session, seat: Seat) -> None:
        old_writer = seat.writer
        seat.writer = session.writer
        seat.connected = True
        seat.trust = False
        seat.last_seen = self.clock()
        self._issue_token(seat)          # 一座一连接：旧 token 作废
        session.seat = seat
        session.nick = seat.nick
        session.epoch = seat.epoch
        if old_writer is not None and old_writer is not session.writer:
            try:
                old_writer.close()
            except Exception:
                pass

    def _detach(self, session: _Session) -> None:
        seat = session.seat
        if seat is not None and seat.writer is session.writer:
            seat.writer = None
            seat.connected = False

    def _new_room_id(self) -> str:
        alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
        for _ in range(200):
            room_id = ''.join(secrets.choice(alphabet) for _ in range(4))
            if room_id not in self.rooms:
                return room_id
        raise Err('E_INTERNAL', '房间号分配失败')

    def _make_seat(self, room: Room, idx: int, nick: str,
                   trust: bool = False) -> Seat:
        seat = Seat(room_id=room.room_id, seat=idx, nick=nick, trust=trust)
        seat.last_seen = self.clock()
        self._issue_token(seat)
        return seat

    def _issue_token(self, seat: Seat) -> str:
        if seat.token:
            self._tokens.pop(seat.token, None)   # 旧 token 立即失效
        token = secrets.token_urlsafe(18)
        seat.token = token
        self._tokens[token] = _Token(seat.room_id, seat.seat,
                                     self.clock() + self.token_ttl)
        return token

    def _drop_tokens(self, seat: Seat) -> None:
        for token, entry in list(self._tokens.items()):
            if entry.room_id == seat.room_id and entry.seat == seat.seat:
                self._tokens.pop(token, None)
        seat.token = ''

    def _gc_tokens(self, now: float) -> None:
        """清理过期 token；座位若仍无人连接则转为彻底托管（§6）。"""
        for token, entry in list(self._tokens.items()):
            if entry.expires >= now:
                continue
            self._tokens.pop(token, None)
            room = self.rooms.get(entry.room_id)
            seat = room.seats[entry.seat] if room is not None else None
            if seat is not None and seat.token == token and not seat.connected:
                seat.trust = True

    def _ensure_room_loop(self, room: Room) -> None:
        if self._server is None or room.task is not None:
            return
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return
        room.task = asyncio.create_task(self._room_loop(room))
        self._tasks.append(room.task)

    def _new_seed(self) -> int:
        if callable(self.seed):
            return int(self.seed())
        if isinstance(self.seed, int):
            return self.seed
        return secrets.randbits(63)

    def _make_game(self, seed: int, room: 'Room | None' = None):
        try:
            rules = room.rules if room is not None and room.rules is not None else self.rules
            try:
                game = self._game_factory(seed, rules, room)
            except TypeError:
                game = self._game_factory(seed, rules)
        except ImportError as exc:
            raise Err('E_NO_CORE', f'缺少 core.state.Game: {exc}') from None
        # 让核心与服务器/测试使用同一个时钟（Game 构造默认是进程系统时钟）。
        if hasattr(game, 'clock'):
            game.clock = self.clock
        return game

    @staticmethod
    def _default_game(seed: int, rules, room=None):
        """延迟导入，避免联网层在 core.state 尚未就绪时无法导入。"""
        from ..core.state import Game
        nicks = None
        if room is not None:
            nicks = [room.seats[i].nick if room.seats[i] else f'空位{i}' for i in range(SEATS)]
        return Game(seed, rules, nicks=nicks)

    async def _sweeper(self) -> None:
        while not self._stop.is_set():
            try:
                await asyncio.wait_for(self._stop.wait(), self.heartbeat)
                return
            except asyncio.TimeoutError:
                pass
            now = self.clock()
            self._gc_tokens(now)
            for seat in self.check_offline(now):
                room = self.rooms.get(seat.room_id)
                if room is not None:
                    await self._broadcast_event(room, {
                        'e': 'trust', 'seat': seat.seat, 'on': True})
