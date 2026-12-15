"""持续游戏：下一局庄家判定 + 累计记分/日志命名（v0.6）。"""
import unittest
from unittest import mock

from mjpilot.core.state import Game
from mjpilot.core.tiles import tid
from mjpilot.core.rotation import next_dealer


class TestNextDealer(unittest.TestCase):
    def test_first_winner_takes_dealer(self):
        g = Game(seed=1)
        g.win_log = [{'seat': 3}, {'seat': 1}]
        g.multi_ron_log = []
        g.dealer = 0
        self.assertEqual(next_dealer(g), 3)

    def test_selfdraw_first_winner(self):
        g = Game(seed=1)
        g.win_log = [{'seat': 2, 'selfdraw': True}]
        g.multi_ron_log = []
        self.assertEqual(next_dealer(g), 2)

    def test_multi_ron_discarder_takes_dealer(self):
        g = Game(seed=1)
        g.win_log = [{'seat': 3}, {'seat': 1}, {'seat': 2}]  # 最先胡的是 3
        g.multi_ron_log = [{'kind': 'discard', 'from': 0, 'tile': tid(2, 5),
                            'winners': [1, 2]}]
        self.assertEqual(next_dealer(g), 0, '一炮双响优先：点炮者做庄')

    def test_liuju_keeps_dealer(self):
        g = Game(seed=1)
        g.win_log = []
        g.multi_ron_log = []
        g.dealer = 2
        self.assertEqual(next_dealer(g), 2)


class TestMultiRonRecorded(unittest.TestCase):
    def test_double_win_logged(self):
        g = Game(seed=1)
        g.window_tile = tid(2, 5)
        g.window_from = 0
        g.responded = {1: 'win', 2: 'win'}
        g.pending = []
        g._window_options = {}
        with mock.patch.object(g, '_declare_win'):
            g._resolve_window()
        self.assertEqual(len(g.multi_ron_log), 1)
        rec = g.multi_ron_log[0]
        self.assertEqual(rec['from'], 0)
        self.assertEqual(sorted(rec['winners']), [1, 2])

    def test_single_win_not_logged(self):
        g = Game(seed=1)
        g.window_tile = tid(2, 5)
        g.window_from = 0
        g.responded = {1: 'win'}
        g.pending = []
        g._window_options = {}
        with mock.patch.object(g, '_declare_win'):
            g._resolve_window()
        self.assertEqual(g.multi_ron_log, [])


class TestSoloHelpers(unittest.TestCase):
    def test_totals_line(self):
        from mjpilot.cli.solo import totals_line
        names = {0: '你', 1: '甲', 2: '乙', 3: '丙'}
        self.assertEqual(totals_line(names, [3, -1, 0, 2]),
                         '累计: 你 +3  甲 -1  乙 +0  丙 +2')

    def test_round_log_path(self):
        from mjpilot.cli.solo import _round_log_path
        self.assertEqual(_round_log_path('a/b.log', 1), 'a/b.log')
        self.assertEqual(_round_log_path('a/b.log', 2), 'a/b-r2.log')
        self.assertIsNone(_round_log_path(None, 3))


if __name__ == '__main__':
    unittest.main()
