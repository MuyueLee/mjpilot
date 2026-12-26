"""服务端/联网测试：裁剪、房间上限排队、token 一次性、并发入座、断线与帧边界。

口径：design/03-协议与联网.md §3–§7、design/12-测试清单.md 的「协议」段。
"""

import asyncio
import json
import sys
import unittest

sys.path.insert(0, '.')

from mjpilot.core.errors import Err
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.net.client import Client
from mjpilot.net.proto import MAX_FRAME, decode, encode, make
from mjpilot.net.server import (MAX_ROOMS, SEATS, QueueFull, Room, Seat,
                                Server, trim)


# ---------------------------------------------------------------- 桩


class FakeGame:
    """最小 Game 桩：只实现联网层用到的 actions/apply/events/snapshot。

    刻意在事件/快照里塞 ``seed`` / ``wall`` / ``void_left``，
    用来验证裁剪确实把服务端机密吃掉了。
    """

    def __init__(self, seed, rules):
        self.seed = seed
        self.rules = rules
        self.hands = [[i * 3, i * 3 + 1, i * 3 + 2] for i in range(4)]
        self._events = []
        self.acted = []
        self.over = False

    def actions(self, seat):
        return ['discard', 'pung', 'pass']

    def apply(self, seat, action):
        kind = action.get('kind')
        self.acted.append((seat, dict(action)))
        if kind == 'boom':
            raise Err('E_NOT_YOUR_TURN', '还没轮到你')
        events = []
        if kind == 'draw_all':
            for s in range(4):
                events.append({'e': 'draw', 'seat': s, 'tile': s * 3 + 1,
                               'seed': self.seed})
        elif kind == 'win':
            self.over = True
            events.append({'e': 'win', 'seat': seat, 'fan': 1})
        elif kind == 'discard':
            tile = action.get('tile')
            if not isinstance(tile, int) or not 0 <= tile < 27:
                raise Err('E_BAD_ACTION', '牌的 id 越界')
            events.append({'e': 'discard', 'seat': seat, 'tile': tile})
        else:
            events.append({'e': 'pass', 'seat': seat})
        events.append({'e': 'void', 'seat': seat, 'void': seat, 'void_left': 3})
        self._events.extend(events)
        return events

    def events(self):
        return list(self._events)

    def snapshot(self, seat):
        return {'you': seat,
                'seats': [{'seat': i, 'hand': list(self.hands[i]), 'melds': []}
                          for i in range(4)],
                'seed': self.seed, 'wall': [1, 2, 3]}


class FakeGameWithView(FakeGame):
    """带 ``view`` 的桩：验证服务端优先用 view、缺失时回退 snapshot。"""

    def view(self, seat):
        return {'marker': True, 'you': seat}


def import_error_factory(seed, rules):
    """模拟 core.state 尚未落地：Game 工厂导入失败。"""
    raise ImportError('no module named mjpilot.core.state')


class FakeClock:
    """可推进的单调整时钟。"""

    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


class Harness:
    """裸连接：按帧收发，方便测协议边界。"""

    def __init__(self, reader, writer):
        self.reader = reader
        self.writer = writer
        self.seq = 0

    @classmethod
    async def open(cls, port):
        reader, writer = await asyncio.open_connection(
            '127.0.0.1', port, limit=MAX_FRAME + 2)
        return cls(reader, writer)

    async def send(self, t, **payload):
        self.seq += 1
        self.writer.write(encode(make(t, self.seq, **payload)))
        await self.writer.drain()

    async def send_raw(self, raw):
        self.writer.write(raw)
        await self.writer.drain()

    async def recv(self, timeout=2.0):
        raw = await asyncio.wait_for(self.reader.readline(), timeout)
        if not raw:
            raise EOFError('连接已关闭')
        return decode(raw)

    async def wait(self, kind, timeout=2.0):
        while True:
            frame = await self.recv(timeout)
            if frame['t'] == kind:
                return frame

    async def read_all(self, timeout=1.0):
        chunks = []
        while True:
            try:
                chunk = await asyncio.wait_for(self.reader.read(4096), timeout)
            except asyncio.TimeoutError:
                break
            if not chunk:
                break
            chunks.append(chunk)
        return b''.join(chunks)

    async def close(self):
        try:
            self.writer.close()
        except Exception:
            pass


async def collect(client, pred, count, timeout=2.0):
    """等客户端收满 count 条满足条件的事件。"""
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while loop.time() < end:
        hits = [e for e in client.events if pred(e)]
        if len(hits) >= count:
            return hits
        await asyncio.sleep(0.01)
    hits = [e for e in client.events if pred(e)]
    raise AssertionError(f'只收到 {len(hits)} 条，期望 {count}')


# ---------------------------------------------------------------- 裁剪（纯函数）


class TestTrim(unittest.TestCase):
    def test_other_player_draw_hides_tile(self):
        event = {'e': 'draw', 'seat': 1, 'tile': 5}
        self.assertEqual(trim(event, 0), {'e': 'draw', 'seat': 1, 'count': 1})
        self.assertEqual(trim(event, 1), event)

    def test_public_discard_keeps_tile(self):
        event = {'e': 'discard', 'seat': 1, 'tile': 5}
        self.assertEqual(trim(event, 0)['tile'], 5)

    def test_other_hand_only_count(self):
        view = {'seats': [{'seat': 0, 'hand': [1, 2, 3]},
                          {'seat': 1, 'hand': [4, 5]}], 'you': 0}
        got = trim(view, 0)
        self.assertEqual(got['seats'][0]['hand'], [1, 2, 3])
        self.assertNotIn('hand', got['seats'][1])
        self.assertEqual(got['seats'][1]['count'], 2)

    def test_seed_and_wall_never_sent(self):
        payload = {'e': 'deal', 'seat': 0, 'tile': 3, 'seed': 42,
                   'wall': [1, 2], 'void_left': 2, 'rng': 'x'}
        got = trim(payload, 0)
        for key in ('seed', 'wall', 'void_left', 'rng'):
            self.assertNotIn(key, got)

    def test_void_left_hidden_from_everyone(self):
        event = {'e': 'void', 'seat': 1, 'void': 1, 'void_left': 3}
        self.assertNotIn('void_left', trim(event, 0))
        self.assertNotIn('void_left', trim(event, 1))

    def test_seat_keyed_map_is_trimmed(self):
        payload = {'hands': {'0': {'hand': [1, 2]}, '1': {'hand': [3, 4, 5]}}}
        got = trim(payload, 0)
        self.assertEqual(got['hands']['0']['hand'], [1, 2])
        self.assertNotIn('hand', got['hands']['1'])
        self.assertEqual(got['hands']['1']['count'], 3)

    def test_trim_does_not_mutate_source(self):
        event = {'e': 'draw', 'seat': 1, 'tile': 5}
        trim(event, 0)
        self.assertEqual(event, {'e': 'draw', 'seat': 1, 'tile': 5})


# ---------------------------------------------------------------- 房间 API


class TestRoomApi(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.clock = FakeClock()
        self.server = Server(DEFAULT_RULES, game_factory=FakeGame,
                             clock=self.clock)
        self.addAsyncCleanup(self.server.close)

    async def test_room_cap_and_queue_position(self):
        for i in range(MAX_ROOMS):
            self.server.create_room(f'p{i}')
        self.assertEqual(len(self.server.rooms), MAX_ROOMS)
        with self.assertRaises(QueueFull) as first:
            self.server.create_room('p20')
        self.assertEqual(first.exception.position, 1)
        self.assertEqual(first.exception.code, 'E_SERVER_FULL')
        with self.assertRaises(QueueFull) as second:
            self.server.create_room('p21')
        self.assertEqual(second.exception.position, 2)
        # 腾一间房就能出队建房
        self.server.close_room(next(iter(self.server.rooms)))
        room_id, nick = self.server.dequeue()
        self.assertEqual(nick, 'p20')
        self.assertIn(room_id, self.server.rooms)

    async def test_concurrent_join_at_most_four(self):
        room_id = self.server.create_room('owner')   # 房主占 0 号位

        async def try_join(nick):
            await asyncio.sleep(0)                  # 让 8 个协程真正交错
            try:
                return self.server.join_room(room_id, nick)
            except Err as exc:
                return exc.code

        results = await asyncio.gather(
            *[try_join(f'p{i}') for i in range(1, 9)])
        seats = [r for r in results if isinstance(r, int)]
        codes = [r for r in results if not isinstance(r, int)]
        self.assertEqual(sorted(seats), [1, 2, 3])
        self.assertEqual(len(codes), 5)
        self.assertTrue(all(code == 'E_ROOM_FULL' for code in codes))
        self.assertEqual(self.server.rooms[room_id].size(), SEATS)   # 绝不超 4 人

    async def test_join_rejects_unknown_and_full_room(self):
        with self.assertRaises(Err) as ctx:
            self.server.join_room('ZZZZ', 'A')
        self.assertEqual(ctx.exception.code, 'E_NO_ROOM')

        room_id = self.server.create_room('owner')
        for i in range(1, SEATS):
            self.server.join_room(room_id, f'p{i}')
        with self.assertRaises(Err) as ctx:
            self.server.join_room(room_id, 'p5')
        self.assertEqual(ctx.exception.code, 'E_ROOM_FULL')
        # 同名重复加入幂等
        self.assertEqual(self.server.join_room(room_id, 'p1'), 1)

    async def test_protocol_join_without_token_cannot_take_existing_seat(self):
        """仅凭同名不能顶掉原座位：协议 join 没带当前 token 时另占空位。"""
        room_id = self.server.create_room('owner')
        owner = self.server.rooms[room_id].seats[0]
        token = owner.token
        self.assertEqual(self.server.join_room(room_id, 'owner', None), 1)
        self.assertEqual(self.server.rooms[room_id].seats[0].token, token)
        self.assertEqual(self.server.rooms[room_id].seats[1].nick, 'owner')
        # 带上当前 token 才回到原座位
        self.assertEqual(self.server.join_room(room_id, 'owner', token), 0)

    async def test_resume_token_once(self):
        room_id = self.server.create_room('A')
        seat = self.server.rooms[room_id].seats[0]
        token = seat.token

        back = self.server.resume(token)
        self.assertIsNotNone(back)
        self.assertEqual(back.seat, 0)
        self.assertEqual(back.nick, 'A')
        self.assertNotEqual(back.token, token)      # 换发了新 token
        self.assertIsNone(self.server.resume(token))  # 旧 token 一次性

    async def test_resume_token_expires_and_falls_back_to_trust(self):
        room_id = self.server.create_room('A')
        seat = self.server.rooms[room_id].seats[0]
        token = seat.token
        self.clock.now += 61.0
        self.assertIsNone(self.server.resume(token))
        self.assertTrue(seat.trust)
        self.assertFalse(seat.connected)

    async def test_gc_expired_token_marks_trust(self):
        room_id = self.server.create_room('A')
        seat = self.server.rooms[room_id].seats[0]
        token = seat.token
        self.clock.now += 61.0
        self.server._gc_tokens(self.clock.now)
        self.assertTrue(seat.trust)
        self.assertIsNone(self.server.resume(token))

    async def test_resume_unknown_token(self):
        self.assertIsNone(self.server.resume('nope'))
        self.assertIsNone(self.server.resume(''))

    async def test_heartbeat_marks_offline(self):
        room_id = self.server.create_room('A')
        seat = self.server.rooms[room_id].seats[0]
        seat.connected = True
        seat.last_seen = self.clock.now
        self.assertEqual(self.server.check_offline(self.clock.now), [])
        self.clock.now += 16.0
        hits = self.server.check_offline(self.clock.now)
        self.assertEqual([s.seat for s in hits], [0])
        self.assertTrue(seat.trust)

    async def test_view_prefers_view_then_snapshot(self):
        room = Room('TEST', 'A')
        room.seats[0] = Seat(room_id='TEST', seat=0, nick='A')
        room.game = FakeGame(7, DEFAULT_RULES)
        self.assertIn('seats', self.server._view(room, room.seats[0]))
        room.game = FakeGameWithView(7, DEFAULT_RULES)
        self.assertTrue(self.server._view(room, room.seats[0])['marker'])

    async def test_start_game_fill_ai(self):
        room_id = self.server.create_room('A')
        self.server.join_room(room_id, 'B')
        await self.server.start_game(room_id, fill=True)
        room = self.server.rooms[room_id]
        self.assertEqual(room.status, 'playing')
        self.assertEqual(room.size(), SEATS)
        self.assertTrue(room.seats[2].trust)
        self.assertTrue(room.game_id.startswith(room_id))

    async def test_window_timeout_autopass(self):
        room = Room('WIN1', 'A')
        room.status = 'playing'
        game = FakeGame(1, DEFAULT_RULES)
        room.game = game
        game.window_deadline = self.clock.now + 5.0
        game.pending = 2
        await self.server._window_timeout(room)       # 未到点不动
        self.assertEqual(game.acted, [])
        game.window_deadline = self.clock.now - 1.0
        await self.server._window_timeout(room)       # 超时自动 pass
        self.assertEqual(game.acted, [(2, {'kind': 'pass'})])

    async def test_import_error_maps_to_e_no_core(self):
        # 联网层不依赖 core.state：工厂导入失败只降级成协议错误，房间状态不被破坏
        server = Server(DEFAULT_RULES, game_factory=import_error_factory)
        self.addAsyncCleanup(server.close)
        room_id = server.create_room('A')
        with self.assertRaises(Err) as ctx:
            await server.start_game(room_id, fill=True)
        self.assertEqual(ctx.exception.code, 'E_NO_CORE')
        self.assertEqual(server.rooms[room_id].status, 'waiting')

    async def test_start_game_too_few_players(self):
        room_id = self.server.create_room('A')
        with self.assertRaises(Err) as ctx:
            await self.server.start_game(room_id)
        self.assertEqual(ctx.exception.code, 'E_BAD_STATE')


# ---------------------------------------------------------------- 真实套接字


class WireCase(unittest.IsolatedAsyncioTestCase):
    game_factory = FakeGame

    async def asyncSetUp(self):
        self.server = Server(DEFAULT_RULES, game_factory=self.game_factory)
        self._serve = asyncio.create_task(self.server.serve('127.0.0.1', 0))
        await asyncio.wait_for(self.server._started.wait(), 2)
        self.addAsyncCleanup(self._shutdown)

    async def _shutdown(self):
        await self.server.close()
        try:
            await asyncio.wait_for(self._serve, 2)
        except (asyncio.CancelledError, asyncio.TimeoutError, Exception):
            pass

    async def new_client(self, nick):
        client = Client()
        await client.connect('127.0.0.1', self.server.port, nick)
        self.addAsyncCleanup(client.close)
        return client

    async def four_clients(self):
        clients = [await self.new_client(f'p{i}') for i in range(SEATS)]
        room_id = await clients[0].create()
        for client in clients[1:]:
            await client.join(room_id)
        for client in clients:
            await client.send('ready')
        for client in clients:
            await client.wait_event(lambda e: e.get('e') == 'start')
        return clients, room_id

    async def test_hello_create_join(self):
        harness = await Harness.open(self.server.port)
        self.addAsyncCleanup(harness.close)
        await harness.send('act', kind='hello', nick='A')
        await harness.wait('ack')
        await harness.send('act', kind='create')
        ack = await harness.wait('ack')
        self.assertTrue(ack['p']['ok'])
        self.assertEqual(ack['p']['seat'], 0)
        self.assertEqual(len(ack['p']['room']), 4)
        self.assertTrue(ack['p']['token'])

    async def test_ping_pong(self):
        harness = await Harness.open(self.server.port)
        self.addAsyncCleanup(harness.close)
        await harness.send('ping', ts=123.5)
        frame = await harness.wait('pong')
        self.assertEqual(frame['p']['ts'], 123.5)

    async def test_oversize_frame_closed(self):
        harness = await Harness.open(self.server.port)
        self.addAsyncCleanup(harness.close)
        await harness.send_raw(b'x' * (MAX_FRAME + 800))
        data = await harness.read_all()            # 读到 EOF 即证明已断开
        self.assertTrue(data == b'' or b'E_TOO_LONG' in data)

    async def test_bad_frame_closed_with_err(self):
        harness = await Harness.open(self.server.port)
        self.addAsyncCleanup(harness.close)
        await harness.send_raw(b'not json\n')
        data = await harness.read_all()
        self.assertIn(b'E_BAD_FRAME', data)

    async def test_seq_must_increase(self):
        harness = await Harness.open(self.server.port)
        self.addAsyncCleanup(harness.close)
        await harness.send('act', kind='hello', nick='A')
        await harness.wait('ack')
        await harness.send_raw(encode({'seq': 1, 't': 'act',
                                       'p': {'kind': 'hello', 'nick': 'A'}}))
        data = await harness.read_all()
        self.assertIn(b'E_BAD_SEQ', data)

    async def test_hidden_tile_not_sent(self):
        clients, _ = await self.four_clients()
        me = clients[0]
        await me.send('draw_all')
        for client in clients:
            draws = await collect(client, lambda e: e.get('e') == 'draw', 4)
            for event in draws:
                if event['seat'] == client.seat:
                    self.assertIn('tile', event)
                else:
                    self.assertNotIn('tile', event)
                    self.assertEqual(event.get('count'), 1)
            blob = json.dumps(client.events, ensure_ascii=False)
            self.assertNotIn('seed', blob)
            self.assertNotIn('wall', blob)
            self.assertNotIn('void_left', blob)

    async def test_snapshot_trimmed_per_seat(self):
        clients, _ = await self.four_clients()
        snap = clients[0].snapshot
        self.assertIsNotNone(snap)
        self.assertEqual(snap['you'], clients[0].seat)
        game = snap['game']
        self.assertEqual(game['seats'][0]['hand'], [0, 1, 2])
        self.assertNotIn('hand', game['seats'][1])
        self.assertEqual(game['seats'][1]['count'], 3)
        self.assertNotIn('seed', game)
        self.assertNotIn('wall', game)

    async def test_action_error_returns_ack_false(self):
        clients, _ = await self.four_clients()
        with self.assertRaises(Err) as ctx:
            await clients[0].send('boom')
        self.assertEqual(ctx.exception.code, 'E_NOT_YOUR_TURN')
        self.assertTrue(clients[0].connected)

    async def test_settle_then_again(self):
        clients, room_id = await self.four_clients()
        room = self.server.rooms[room_id]
        self.assertEqual(room.status, 'playing')
        await clients[0].send('win')
        self.assertEqual(room.status, 'settled')
        first_game = room.game_id
        await clients[0].send('again')
        self.assertEqual(room.status, 'playing')
        self.assertEqual(room.round, 2)
        self.assertNotEqual(room.game_id, first_game)

    async def test_action_seat_must_match_connection(self):
        clients, _ = await self.four_clients()
        with self.assertRaises(Err) as ctx:
            await clients[1].send('discard', tile=3, seat=0)   # 冒充 0 号位
        self.assertEqual(ctx.exception.code, 'E_BAD_ACTION')
        # 带上自己的真座位即可通过
        await clients[1].send('discard', tile=3, seat=clients[1].seat)

    async def test_join_full_room_over_wire(self):
        clients = [await self.new_client(f'p{i}') for i in range(SEATS)]
        room_id = await clients[0].create()
        for client in clients[1:]:
            await client.join(room_id)
        extra = await self.new_client('late')
        with self.assertRaises(Err) as ctx:
            await extra.join(room_id)
        self.assertEqual(ctx.exception.code, 'E_ROOM_FULL')

    async def test_client_auto_reconnect(self):
        client = await self.new_client('A')
        room_id = await client.create()
        old_token, old_seat = client.token, client.seat
        self.assertEqual(old_seat, 0)

        await client.drop()
        self.assertFalse(client.connected)
        await client.auto_reconnect()
        self.assertTrue(client.connected)
        self.assertEqual(client.seat, old_seat)
        self.assertEqual(client.room, room_id)
        self.assertNotEqual(client.token, old_token)
        self.assertIsNotNone(client.snapshot)

        # 重连后通道照常可用
        await client.ping()
        self.assertIsNotNone(client.last_pong)
        await client.send('rooms')

    async def test_on_event_callback(self):
        seen = []
        client = await self.new_client('A')
        client.on_event(seen.append)
        await client.create()
        await asyncio.sleep(0.05)
        self.assertTrue(any(e.get('e') in ('seats', 'rooms') for e in seen))


if __name__ == '__main__':
    unittest.main()
