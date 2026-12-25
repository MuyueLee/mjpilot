"""安卓桥接层：状态序列化、定缺、自动推进、结算与持续游戏（宿主侧测试）。"""
import json
import tempfile
import unittest

from mjpilot.android_bridge import Table


class TestAndroidBridge(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.t = Table(self.dir, level='easy', seed=20261217)

    def _step(self, s):
        """自动推进一轮：人类已胡时改用 ai_step（剩余牌局逐张打过）。"""
        return json.loads(self.t.ai_step() if s.get('ai_only') else self.t.auto_step())

    def test_initial_state_and_miss(self):
        s = json.loads(self.t.state())
        self.assertEqual(s['phase'], 'miss')
        self.assertEqual(s['actions'], ['miss'])
        self.assertIn('last_discard', s)
        self.assertIsNone(s['last_discard'])
        self.assertEqual(s['me']['hand_count'], 14)
        self.assertEqual(len(s['players']), 4)
        self.assertEqual(s['dealer'], 0)
        self.assertEqual(s['hand'], sorted(s['hand']))
        self.assertTrue(s['players'][0]['nick'] == '你')

    def test_miss_then_discard(self):
        self.t.act('miss', suit=0)
        s = json.loads(self.t.state())
        self.assertEqual(s['phase'], 'play')
        self.assertIn('discard', s['actions'])
        self.assertEqual(s['me']['missing'], 0)
        tile = s['hand'][0]
        self.t.act('discard', tile=tile)
        s2 = json.loads(self.t.state())
        self.assertEqual(s2['hand'].count(tile), s['hand'].count(tile) - 1)

    def test_invalid_action_raises(self):
        with self.assertRaises(ValueError):
            self.t.act('pung')
        with self.assertRaises(ValueError):
            self.t.act('discard', tile=99)

    def test_full_round_settles_and_totals(self):
        self.t.act('miss', suit=2)
        s = json.loads(self.t.state())
        n = 0
        while not s.get('settled') and n < 600:
            s = self._step(s)
            n += 1
        self.assertTrue(s['settled'])
        self.assertTrue(s['over'])
        settle = s['settle']
        self.assertEqual(sum(int(v) for v in settle['delta'].values()), 0)
        self.assertEqual(len(settle['rows']), 4)
        self.assertEqual(s['totals'], settle['totals'])
        self.assertEqual(sum(s['totals']), sum(0 for _ in range(4)))
        for row in settle['rows']:
            self.assertIn('desc', row)
            self.assertIn('hand', row)

    def test_next_round_keeps_players_and_dealer(self):
        self.t.act('miss', suit=1)
        s = json.loads(self.t.state())
        n = 0
        while not s.get('settled') and n < 600:
            s = self._step(s)
            n += 1
        self.assertTrue(s['settled'])
        nicks = [p['nick'] for p in s['players']]
        nd = s['settle']['next_dealer']
        s2 = json.loads(self.t.next_round())
        self.assertEqual(s2['round'], s['round'] + 1)
        self.assertEqual(s2['dealer'], nd)
        self.assertEqual([p['nick'] for p in s2['players']], nicks)
        self.assertEqual(s2['totals'], s['totals'], '累计分跨局保留')

    def test_two_rounds_with_auto(self):
        self.t.act('miss', suit=0)
        rounds = 0
        s = json.loads(self.t.state())
        while rounds < 2:
            n = 0
            while not s.get('settled') and n < 600:
                s = self._step(s)
                n += 1
            self.assertTrue(s['settled'])
            rounds += 1
            if rounds < 2:
                s = json.loads(self.t.next_round())
                # 下一局从定缺开始，托管自动选缺
        self.assertEqual(s['round'], 2)

    def test_roster_persisted(self):
        self.t.act('miss', suit=0)
        s = json.loads(self.t.state())
        n = 0
        while not s.get('settled') and n < 600:
            s = self._step(s)
            n += 1
        with open(self.t.profile_path, encoding='utf-8') as fh:
            data = json.load(fh)
        self.assertGreaterEqual(len(data['profiles']), 12)
        # 有一局回写记录
        self.assertTrue(any(p.get('games', 0) > 0 for p in data['profiles']))

    def test_no_actions_after_over(self):
        self.t.act('miss', suit=0)
        s = json.loads(self.t.state())
        n = 0
        while not s.get('settled') and n < 600:
            s = self._step(s)
            n += 1
        with self.assertRaises(ValueError):
            self.t.act('discard', tile=0)

    def test_debug_preview_miss(self):
        """定缺预览状态可直接驱动放大手牌界面。"""
        from mjpilot.android_bridge import debug_preview

        s = json.loads(debug_preview('miss'))
        self.assertEqual(s['phase'], 'miss')
        self.assertEqual(s['actions'], ['miss'])
        self.assertEqual(len(s['hand']), 13)
        self.assertEqual(s['me']['suit_counts'], [5, 4, 4])
        self.assertEqual(s['drawn'], -1)

    def test_last_discard_helper(self):
        from mjpilot.android_bridge import _last_discard_from_rows

        self.assertIsNone(_last_discard_from_rows([]))
        self.assertEqual(_last_discard_from_rows([[(1, 7, '')]]),
                         {'seat': 1, 'tile': 7})
        self.assertEqual(
            _last_discard_from_rows([[(1, 7, '')], [(2, 9, ''), (0, 3, '')]]),
            {'seat': 0, 'tile': 3})
        self.assertIsNone(_last_discard_from_rows([[(1, 7, '碰', 0)]]),
                          '最新一张已被碰走时不展示旧弃牌')
        self.assertIsNone(_last_discard_from_rows([[(1, 7, '')], [(2, 9, '胡', 1)]]),
                          '最新一张已被胡走时不展示更早的弃牌')

    def test_debug_preview_table(self):
        """普通行牌预览带「刚出」牌与上方玩家副露，可用于界面验收。"""
        from mjpilot.android_bridge import debug_preview

        s = json.loads(debug_preview('table'))
        self.assertEqual(s['phase'], 'play')
        self.assertIsNone(s['window'])
        self.assertEqual(s['actions'], ['discard'])
        self.assertEqual(s['last_discard'], {'seat': 1, 'tile': 7})
        self.assertTrue(s['players'][2]['melds'])

    def test_debug_preview_kongs(self):
        """杠型预览：暗杠 / 补杠 / 打杠都带齐所需字段。"""
        from mjpilot.android_bridge import debug_preview

        s = json.loads(debug_preview('kongs'))
        melds = [m for p in s['players'] for m in p['melds']]
        kinds = {m['kind'] for m in melds}
        self.assertEqual(kinds, {'kong_an', 'kong_add', 'kong_direct'})
        for m in melds:
            self.assertIn('from', m)
        self.assertEqual(s['me']['melds'][0]['from'], 1)

    def test_debug_preview_win_announce(self):
        """胡牌播报预览：两家同一张弃牌点炮，供一炮双响界面验收。"""
        from mjpilot.android_bridge import debug_preview

        s = json.loads(debug_preview('win'))
        self.assertFalse(s['settled'])
        self.assertIsNone(s['window'])
        self.assertEqual(s['players'][1]['win_from'], 0)
        self.assertEqual(s['players'][2]['win_from'], 0)
        self.assertEqual(s['players'][1]['win_tile'], s['players'][2]['win_tile'])
        self.assertTrue(s['players'][1]['won'])
        self.assertTrue(s['players'][2]['won'])

    def test_debug_preview_selfwin(self):
        """自己可自摸预览：动作包含 win 与 discard。"""
        from mjpilot.android_bridge import debug_preview

        s = json.loads(debug_preview('selfwin'))
        self.assertEqual(s['actions'], ['win', 'discard'])
        self.assertIsNone(s['window'])
        self.assertEqual(s['turn'], 0)


if __name__ == '__main__':
    unittest.main()
