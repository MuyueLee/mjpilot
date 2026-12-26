"""安卓联网桥接层：对着真实服务端跑完整链路（大厅→房间→对局→结算→再来一局）。"""
import asyncio
import json
import threading
import time
import unittest

from mjpilot import android_online as ao
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.net.server import Server


class _ServerThread:
    """在后台线程里起一个真实服务端（fill_ai=True，空位自动补齐）。"""

    def __init__(self):
        self.loop = asyncio.new_event_loop()
        self.srv = Server(DEFAULT_RULES, auto_start=False, fill_ai=True)
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self.srv.serve('127.0.0.1', 0))
        try:
            self.loop.run_forever()
        finally:
            self.loop.close()

    def start(self):
        self.thread.start()
        for _ in range(200):
            if self.srv.port:
                break
            time.sleep(0.01)
        if not self.srv.port:
            raise RuntimeError('server did not start')
        return self.srv.port

    def stop(self):
        try:
            asyncio.run_coroutine_threadsafe(self.srv.close(), self.loop).result(5)
        except Exception:
            pass
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(timeout=5)


class TestAndroidOnline(unittest.TestCase):
    def setUp(self):
        ao._SESSION = None
        self.srv = _ServerThread()
        self.port = self.srv.start()

    def tearDown(self):
        try:
            ao.close()
        except Exception:
            pass
        self.srv.stop()
        ao._SESSION = None

    def _state(self):
        return json.loads(ao.state())

    def _play_one_game(self, st, limit=600):
        at = 0
        while st.get('stage') != 'settled' and at < limit:
            if st.get('stage') != 'playing':
                time.sleep(0.02)
                st = self._state()
                continue
            table = st.get('table') or {}
            acts = table.get('actions') or []
            if not acts:
                time.sleep(0.02)
                st = self._state()
                continue
            if 'win' in acts:
                ao.act('win')
            elif 'discard' in acts:
                ao.act('discard', tile=table['hand'][0])
            elif 'miss' in acts:
                ao.act('miss', suit=0)
            elif 'exchange' in acts:
                hand = table.get('hand') or []
                pick = []
                for suit in range(3):
                    same = [t for t in hand if t // 9 == suit]
                    if len(same) >= 3:
                        pick = same[:3]
                        break
                ao.act('exchange', tiles=','.join(str(t) for t in pick))
            elif 'pass' in acts:
                ao.act('pass')
            else:
                ao.act(acts[0])
            at += 1
            st = self._state()
        return st

    def test_connect_stage_and_hall(self):
        st = json.loads(ao.connect('127.0.0.1', self.port, '测试玩家'))
        self.assertTrue(st['connected'], st.get('error'))
        self.assertEqual(st['stage'], 'lobby')
        self.assertEqual(st['you'], 0)
        self.assertIsInstance(st['hall'], list)

    def test_room_and_bad_code(self):
        ao.connect('127.0.0.1', self.port, '测试玩家')
        st = json.loads(ao.create())
        self.assertEqual(st['stage'], 'room')
        room = st['room']
        self.assertTrue(room['id'])
        self.assertEqual(room['you'], 0)
        self.assertEqual(room['seats'][0]['nick'], '测试玩家')
        # 离开后回到大厅
        st = json.loads(ao.leave())
        self.assertEqual(st['stage'], 'lobby')
        # 加入一个不存在的房间 → 报错信息出现在 error 里，但连接还在
        st = json.loads(ao.join('NOPE'))
        self.assertTrue(st.get('error'))
        self.assertTrue(st.get('connected'))

    def test_full_game_and_again(self):
        ao.connect('127.0.0.1', self.port, '测试玩家')
        ao.create()
        st = json.loads(ao.start())
        self.assertEqual(st['stage'], 'playing')
        self.assertIn('table', st)
        table = st['table']
        for key in ('round', 'dealer', 'wall_left', 'phase', 'turn', 'players', 'me',
                    'hand', 'actions', 'river', 'totals', 'last_discard'):
            self.assertIn(key, table)
        self.assertEqual(len(table['players']), 4)
        st = self._play_one_game(st)
        self.assertEqual(st['stage'], 'settled', st.get('error'))
        settle = st['table']['settle']
        self.assertEqual(sum(int(v) for v in settle['delta'].values()), 0)
        self.assertEqual(len(settle['rows']), 4)
        self.assertLess(settle['next_dealer'], 0, '联网模式不猜下一局庄家')
        self.assertEqual(settle['totals'], st['table']['totals'])
        # 逐笔得分明细：按座位汇总必须等于 delta；自己的手牌公开、他人隐藏但保留张数
        self.assertIn('ledger', settle)
        ld = {}
        for it in settle['ledger']:
            ld[int(it['to'])] = ld.get(int(it['to']), 0) + int(it['points'])
            ld[int(it['from'])] = ld.get(int(it['from']), 0) - int(it['points'])
        self.assertEqual({k: v for k, v in ld.items() if v},
                         {int(k): int(v) for k, v in settle['delta'].items() if int(v)})
        my_seat = st['table']['me']['seat']
        for r in settle['rows']:
            self.assertIn('hand_count', r)
            if r['seat'] == my_seat:
                self.assertEqual(r['hand_count'], len(r['hand']))
            else:
                self.assertEqual(r['hand'], [])
        # 再来一局：局数 +1、累计分保留
        before = list(st['table']['totals'])
        st2 = json.loads(ao.again())
        self.assertEqual(st2['stage'], 'playing')
        self.assertEqual(st2['table']['round'], 2)
        self.assertEqual(st2['table']['totals'], before)

    def test_disconnect_state(self):
        ao.connect('127.0.0.1', self.port, '测试玩家')
        st = json.loads(ao.close())
        self.assertFalse(st['connected'])
        self.assertEqual(st['stage'], 'error')

    def test_exchange_three_game(self):
        ao.connect('127.0.0.1', self.port, '测试玩家')
        ao.create(exchange_three=True)
        st = json.loads(ao.start())
        table = st['table']
        self.assertEqual(table['phase'], 'exchange')
        self.assertEqual(table['actions'], ['exchange'])
        st = self._play_one_game(st)
        self.assertEqual(st['stage'], 'settled', st.get('error'))

    def test_meld_list_keeps_source_seat(self):
        from mjpilot.android_online import _meld_list

        out = _meld_list([{'kind': 'kong_direct', 'tile': 3, 'from': 2}])
        self.assertEqual(out[0]['kind'], 'kong_direct')
        self.assertEqual(out[0]['from'], 2)

    def test_table_rotates_self_to_seat_zero(self):
        """非房主视角：服务端座位 1 的我方状态必须翻成 0 号位，牌河/庄家同步旋转。"""
        s = ao._Session()
        s.cumulative = [0, 10, 20, 30]
        s.room_round = 1
        s.dealer = 0
        players = []
        for seat in range(4):
            players.append({
                'seat': seat, 'nick': f'P{seat}', 'hand_count': 13,
                'missing': 2 if seat % 2 else 0, 'won': False,
                'win_tile': None, 'win_from': None, 'melds': [],
            })
        snap = {
            'room': 'TEST', 'you': 1, 'status': 'playing',
            'game': {
                'me': {'seat': 1, 'hand_count': 14, 'missing': 0, 'residue': 0,
                       'melds': []},
                'players': players, 'dealer': 0, 'turn': 1, 'wall_left': 30,
                'phase': 'play', 'over': False, 'actions': ['discard'],
                'river_rows': [[(0, 3, ''), (2, 4, '')]],
                'window_tile': None, 'window_from': None, 'window_left': None,
                'drawn': 5,
            },
        }
        table = s._table(snap)
        self.assertEqual(table['me']['seat'], 0)
        self.assertEqual([p['seat'] for p in table['players']], [0, 1, 2, 3])
        self.assertEqual(table['players'][0]['nick'], 'P1')
        self.assertEqual(table['dealer'], 3)       # 原东家 0 变成我的上家
        self.assertEqual(table['turn'], 0)         # 轮到自己
        self.assertEqual(table['totals'], [10, 20, 30, 0])
        # 原座位 2 的弃牌在相对座位 1；原座位 0 在相对座位 3
        self.assertEqual(table['river'][0], [])
        self.assertEqual(table['river'][1], [4])
        self.assertEqual(table['river'][3], [3])


if __name__ == '__main__':
    unittest.main()
