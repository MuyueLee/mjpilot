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


if __name__ == '__main__':
    unittest.main()
