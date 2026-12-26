"""联网客户端：连接、入房、上行 act、事件回调、断线重连。

口径：design/03-协议与联网.md §2/§6、design/11-模块接口.md `net.client`。

- 上行统一走 ``act``，``seq`` 自己递增，服务端 ``ack`` 才算这条动作落地。
- ``on_event`` 注册回调，收到 ``evt`` 就回调（同步/协程都支持）。
- ``auto_reconnect`` 用一次性 token 收回座位；新 token 由服务端在 ``snap`` 里下发。
"""

from __future__ import annotations

import asyncio
import ssl
import time
from typing import Any, Callable

from ..core.errors import Err
from .proto import MAX_FRAME, decode, encode, make
from .security import auth_response

#: 客户端本地保留的最近事件条数（够重绘即可）。
MAX_EVENTS = 512


class Client:
    """一个玩家的连接。生命周期：``connect → create/join → … → close``。"""

    def __init__(self, *, timeout: float = 5.0, retries: int = 3,
                 backoff: float = 0.2, ssl_context: ssl.SSLContext | None = None,
                 auth_secret: str | bytes | None = None,
                 server_hostname: str | None = None):
        self.host = ''
        self.port = 0
        self.nick = ''
        self.room = ''
        self.seat: int | None = None
        self.token = ''
        self.game_id = ''
        self.snapshot: dict | None = None
        self.last_ack: dict | None = None
        self.last_err: dict | None = None
        self.last_pong: Any = None
        self.events: list[dict] = []
        self.connected = False
        self.timeout = timeout
        self.retries = retries
        self.backoff = backoff
        self.ssl_context = ssl_context
        self.auth_secret = auth_secret
        self.server_hostname = server_hostname
        self._auth_nonce: str | None = None

        self.reader: asyncio.StreamReader | None = None
        self.writer: asyncio.StreamWriter | None = None
        self._seq = 0
        self._pending: dict[int, asyncio.Future] = {}
        self._waiters: list[tuple[Callable, asyncio.Future]] = []
        self._callbacks: list[Callable[[dict], Any]] = []
        self._frame_callbacks: list[Callable[[str, dict], Any]] = []
        self._reader_task: asyncio.Task | None = None

    # ------------------------------------------------------------ 连接

    async def connect(self, host: str, port: int, nick: str) -> None:
        """建连并握手（`hello`），成功后 ``self.connected`` 为真。"""
        if not isinstance(nick, str) or not nick.strip():
            raise Err('E_BAD_ACTION', '昵称为空')
        self.host, self.port, self.nick = host, int(port), nick
        self._auth_nonce = None
        try:
            await self._open()
        except OSError as e:
            raise Err('E_CONNECT', f'连不上 {host}:{port}（{e.strerror or e}）') from e
        self._reader_task = asyncio.create_task(self._read_loop())
        try:
            await self._hello(nick)
        except asyncio.TimeoutError:
            await self._abort()
            raise Err('E_AUTH', '应用认证超时') from None
        except Err:
            await self._abort()
            raise

    async def join(self, room_id: str) -> None:
        """入房：座位号与 token 记在 ``seat`` / ``token`` 上。"""
        ack = await self.request('join', room=str(room_id).upper())
        self.room = ack.get('room') or self.room
        if ack.get('seat') is not None:
            self.seat = ack['seat']
        if ack.get('token'):
            self.token = ack['token']

    async def create(self, **payload) -> str:
        """建房（房主坐 0 号位），可带房间规则（如 exchange_three），返回房间号。"""
        ack = await self.request('create', **payload)
        self.room = ack.get('room') or self.room
        if ack.get('seat') is not None:
            self.seat = ack['seat']
        if ack.get('token'):
            self.token = ack['token']
        return self.room

    async def send(self, kind: str, **payload) -> None:
        """上行一条动作（``act``），等服务端 ``ack`` 后返回。"""
        await self.request(kind, **payload)

    async def request(self, kind: str, *, timeout: float | None = None,
                      **payload) -> dict:
        """发送并等待 ack；``ok=false`` 时抛 ``Err(code, msg)``。"""
        seq = self._next_seq()
        frame = make('act', seq, kind=kind, **payload)
        loop = asyncio.get_running_loop()
        future: asyncio.Future = loop.create_future()
        self._pending[seq] = future
        try:
            await self._write_frame(frame)
            try:
                ack = await asyncio.wait_for(future, timeout or self.timeout)
            finally:
                self._pending.pop(seq, None)
        except asyncio.TimeoutError:
            raise Err('E_TIMEOUT', f'等待 ack 超时: {kind}') from None
        self.last_ack = ack
        return ack

    async def ping(self, timeout: float | None = None):
        """发心跳并等 ``pong``，返回服务端回显的 ts。"""
        seq = self._next_seq()
        future = asyncio.get_running_loop().create_future()
        entry = (lambda kind, payload: kind == 'pong', future)
        self._waiters.append(entry)
        try:
            await self._write_frame(make('ping', seq, ts=time.time()))
            _, payload = await asyncio.wait_for(future, timeout or self.timeout)
        except asyncio.TimeoutError:
            raise Err('E_TIMEOUT', '心跳超时') from None
        finally:
            if entry in self._waiters:
                self._waiters.remove(entry)
        self.last_pong = payload.get('ts')
        return self.last_pong

    async def auto_reconnect(self) -> None:
        """用 token 重连收座；失败按指数退避重试，最终抛 ``Err('E_RECONNECT')``。"""
        if not self.token:
            raise Err('E_TOKEN_INVALID', '没有可用的重连 token')
        last: Exception | None = None
        for attempt in range(1, self.retries + 1):
            try:
                await self._abort()
                self._auth_nonce = None
                await self._open()
                self._reader_task = asyncio.create_task(self._read_loop())
                await self._hello(self.nick)
                seq = self._next_seq()
                await self._write_frame(make('resume', seq, token=self.token))
                _, payload = await self._wait(
                    lambda kind, body: kind == 'snap', self.timeout)
                self.snapshot = payload
                return
            except (OSError, asyncio.TimeoutError, Err) as exc:
                last = exc
                await asyncio.sleep(self.backoff * attempt)
        raise Err('E_RECONNECT', f'重连失败: {last}')

    async def drop(self) -> None:
        """模拟掉线：断 socket 但保留 token（测试与容错用）。"""
        await self._abort()

    async def close(self) -> None:
        """正常关闭：清掉 token，服务端将视为彻底离线。"""
        self.token = ''
        await self._abort()

    # ------------------------------------------------------------ 事件

    def on_event(self, cb: Callable[[dict], Any]) -> None:
        """注册事件回调（只收 ``evt`` 的 payload）。"""
        self._callbacks.append(cb)

    def on_frame(self, cb: Callable[[str, dict], Any]) -> None:
        """注册全帧回调 ``cb(kind, payload)``，含 ``snap`` / ``ack`` 等。"""
        self._frame_callbacks.append(cb)

    async def wait_event(self, pred: Callable[[dict], bool] | None = None,
                         timeout: float | None = None) -> dict:
        """等一条满足条件的事件（先扫已收到的，避免竞态丢事件）。"""
        for payload in self.events:
            if pred is None or pred(payload):
                return payload
        _, payload = await self._wait(
            lambda kind, body: kind == 'evt' and (pred is None or pred(body)),
            timeout)
        return payload

    # ------------------------------------------------------------ 内部

    def _next_seq(self) -> int:
        self._seq += 1
        return self._seq

    async def _open(self) -> None:
        kwargs = {}
        if self.ssl_context is not None:
            kwargs['ssl'] = self.ssl_context
            kwargs['server_hostname'] = self.server_hostname or self.host
        self.reader, self.writer = await asyncio.open_connection(
            self.host, self.port, limit=MAX_FRAME + 2, **kwargs)
        self.connected = True

    async def _hello(self, nick: str) -> None:
        payload = {'nick': nick}
        if self.auth_secret is not None:
            nonce = self._auth_nonce
            if nonce is None:
                _, body = await self._wait(
                    lambda kind, _payload: kind == 'auth', self.timeout)
                nonce = body.get('nonce')
            if not isinstance(nonce, str) or not nonce:
                raise Err('E_AUTH', '服务端未发送认证挑战')
            payload['auth'] = auth_response(self.auth_secret, nonce)
        await self.request('hello', **payload)

    async def _write_frame(self, frame: dict) -> None:
        if self.writer is None or not self.connected:
            raise Err('E_OFFLINE', '连接已断开')
        try:
            self.writer.write(encode(frame))
            await self.writer.drain()
        except (ConnectionError, OSError, RuntimeError) as exc:
            self.connected = False
            raise Err('E_OFFLINE', f'发送失败: {exc}') from None

    async def _read_loop(self) -> None:
        reader = self.reader
        if reader is None:
            return
        try:
            while True:
                raw = await reader.readline()
                if not raw:
                    break
                if not raw.strip():
                    continue
                try:
                    frame = decode(raw)
                except Err as exc:
                    self.last_err = {'code': exc.code, 'msg': exc.msg}
                    break
                self._handle(frame)
        except (ConnectionError, OSError, asyncio.CancelledError):
            pass
        finally:
            self.connected = False
            for future in list(self._pending.values()):
                if not future.done():
                    future.set_exception(Err('E_OFFLINE', '连接已断开'))
            self._pending.clear()

    def _handle(self, frame: dict) -> None:
        kind = frame['t']
        payload = frame.get('p') or {}
        if kind == 'ack':
            future = self._pending.get(payload.get('seq'))
            if future is not None and not future.done():
                if payload.get('ok', False):
                    future.set_result(payload)
                else:
                    future.set_exception(Err(payload.get('code', 'E_BAD_ACTION'),
                                             payload.get('msg', '')))
        elif kind == 'auth':
            self._auth_nonce = payload.get('nonce')
        elif kind == 'evt':
            self.events.append(payload)
            if len(self.events) > MAX_EVENTS:
                del self.events[:len(self.events) - MAX_EVENTS]
            for cb in list(self._callbacks):
                try:
                    result = cb(payload)
                    if asyncio.iscoroutine(result):
                        asyncio.create_task(result)
                except Exception:
                    pass
        elif kind == 'snap':
            self.snapshot = payload
            self.room = payload.get('room') or self.room
            if payload.get('you') is not None:
                self.seat = payload['you']
            if payload.get('token'):
                self.token = payload['token']
            self.game_id = payload.get('game_id') or self.game_id
        elif kind == 'err':
            self.last_err = payload
            for future in list(self._pending.values()):
                if not future.done():
                    future.set_exception(
                        Err(payload.get('code', 'E_BAD_FRAME'),
                            payload.get('msg', '')))
            self._pending.clear()
        elif kind == 'pong':
            self.last_pong = payload.get('ts')
        for cb in list(self._frame_callbacks):
            try:
                result = cb(kind, payload)
                if asyncio.iscoroutine(result):
                    asyncio.create_task(result)
            except Exception:
                pass
        self._notify(kind, payload)

    def _notify(self, kind: str, payload: dict) -> None:
        for entry in list(self._waiters):
            pred, future = entry
            if future.done():
                if entry in self._waiters:
                    self._waiters.remove(entry)
                continue
            try:
                hit = pred(kind, payload)
            except Exception:
                hit = False
            if hit:
                future.set_result((kind, payload))
                self._waiters.remove(entry)

    async def _wait(self, pred: Callable[[str, dict], bool],
                    timeout: float | None = None):
        future = asyncio.get_running_loop().create_future()
        entry = (pred, future)
        self._waiters.append(entry)
        try:
            return await asyncio.wait_for(future, timeout or self.timeout)
        finally:
            if entry in self._waiters:
                self._waiters.remove(entry)

    async def _abort(self) -> None:
        self.connected = False
        self._auth_nonce = None
        task, self._reader_task = self._reader_task, None
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass
        writer, self.writer = self.writer, None
        self.reader = None
        if writer is not None:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass
