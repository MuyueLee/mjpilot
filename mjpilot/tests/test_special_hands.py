"""定天缺、天胡/地胡、多牌型取最大番。"""
import sys, unittest
sys.path.insert(0, '.')
from dataclasses import replace
from mjpilot.core.state import Game as _Game
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.core.tiles import tid
from mjpilot.core.hu import analyze_hu, PATTERN_FAN, ORDER, NO_ROOT


def Game(*args, **kwargs):
    kwargs.setdefault('rules', replace(DEFAULT_RULES, allow_pinghu=True))
    return _Game(*args, **kwargs)


def H(*grp):
    h = [0] * 27
    for suit, ranks in grp:
        for rk in ranks:
            h[tid(suit, rk)] += 1
    return h


def fresh(dealer=0, void=2):
    g = Game(seed=1, dealer=dealer)
    for s in range(4):
        g.apply(s, {'kind': 'miss', 'suit': void})
    return g


class TestTianque(unittest.TestCase):
    """定天缺：起手就没有该花色，也可以指定它为缺门。"""

    def test_can_declare_absent_suit(self):
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        g.players[0].hand = H((0, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [1, 1]))
        g.players[0].missing = None
        g.turn, g.phase = 0, 'miss'
        g.apply(0, {'kind': 'miss', 'suit': 2})       # 手里一张万都没有
        self.assertEqual(g.players[0].missing, 2)
        self.assertEqual(g.players[0].residue(), 0, '天缺的残留必须是 0')

    def test_win_with_absent_void_suit(self):
        hand = H((0, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [1, 1, 2, 2]))
        r = analyze_hu(hand, [], 2, new_tile=tid(1, 1))
        self.assertTrue(r.ok, r.err)
        self.assertNotIn('花猪', r.types)

    def test_holding_void_suit_blocks_win(self):
        hand = H((0, [1, 2, 3, 4, 5, 6, 7, 8]), (1, [1, 1]), (2, [9]))
        r = analyze_hu(hand, [], 2, new_tile=tid(1, 9))
        self.assertFalse(r.ok)
        self.assertIn('定缺', r.err)


class TestTianhu(unittest.TestCase):
    def test_dealer_opening_win(self):
        g = fresh(dealer=0)
        g.players[0].hand = H((0, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [1, 1, 2, 2, 2]))
        g.turn, g.phase, g.drawn = 0, 'play', None
        self.assertIn('win', g.actions(0), '庄家起手成胡要能点胡')
        g.apply(0, {'kind': 'win'})
        rec = g.win_log[0]
        self.assertIn('天胡', rec['types'])
        self.assertEqual(rec['capped'], 3, '天胡 3 番')

    def test_no_tianhu_after_a_discard(self):
        g = fresh(dealer=0)
        g.players[0].hand = H((2, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [3, 4, 5, 6, 7]))
        g.turn, g.phase, g.drawn = 0, 'play', None
        g.apply(0, {'kind': 'discard', 'tile': tid(2, 9)})
        for s in list(g.pending):
            g.apply(s, {'kind': 'pass'})
        # 庄家这手已经打过了，再成胡也不是天胡
        g.players[0].hand = H((0, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [1, 1, 2, 2, 2]))
        g.turn, g.phase, g.drawn = 0, 'play', tid(0, 1)
        g.apply(0, {'kind': 'win'})
        self.assertNotIn('天胡', g.win_log[0]['types'])


class TestDihu(unittest.TestCase):
    def test_non_dealer_first_draw(self):
        g = fresh(dealer=0)
        g.players[0].hand = H((2, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [3, 4, 5, 6, 7]))
        g.players[1].hand = H((0, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [1, 1, 2, 2]))
        g.wall[-1] = tid(1, 1)                      # 让南第一摸就摸到 1筒
        g.turn, g.phase, g.drawn = 0, 'play', None
        g.apply(0, {'kind': 'discard', 'tile': tid(2, 9)})
        for s in list(g.pending):
            g.apply(s, {'kind': 'pass'})
        self.assertEqual(g.players[1].draws, 1)
        self.assertIn('win', g.actions(1))
        g.apply(1, {'kind': 'win'})
        rec = g.win_log[0]
        self.assertIn('地胡', rec['types'])
        self.assertEqual(rec['capped'], 3)


class TestMaxFanSelection(unittest.TestCase):
    def test_picks_special_over_plain(self):
        # 清一色 + 碰碰胡 → 清大对 3 番，而不是平胡 0
        hand = H((0, [1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5]))
        r = analyze_hu(hand, [], 2, new_tile=tid(0, 5))
        self.assertTrue(r.ok, r.err)
        self.assertIn('清大对', r.types)
        self.assertEqual(r.capped, 3)

    def test_seven_pairs_beat_plain(self):
        # 三花色各两对 + 一对，共 7 对 → 普通七对 2 番（不是清七对）
        hand = H((0, [1, 1, 2, 2, 3, 3, 4, 4]), (1, [1, 1, 2, 2, 3]))
        r = analyze_hu(hand, [], 2, new_tile=tid(1, 3))
        self.assertTrue(r.ok, r.err)
        self.assertIn('七对', r.types)
        self.assertEqual(r.capped, 2)

    def test_roots_stack_on_plain_patterns(self):
        # 1条×4（111 + 123 里各用一次）+ 456 + 789 + 55筒 → 平胡 1 根
        hand = H((0, [1, 1, 1, 1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [5, 5]))
        r = analyze_hu(hand, [], 2)
        self.assertTrue(r.ok, r.err)
        self.assertEqual(r.types, ['平胡'])
        self.assertEqual(r.roots, 1)
        self.assertEqual(r.fan, PATTERN_FAN['平胡'] + r.roots)

    def test_no_root_on_seven_pairs_family(self):
        # 1条×4 → 算两对（龙七对），四张不再叠加根
        hand = H((0, [1, 1, 1, 1, 2, 2, 3, 3]), (1, [1, 1, 2, 2, 3]))
        r = analyze_hu(hand, [], 2, new_tile=tid(1, 3))
        self.assertTrue(r.ok, r.err)
        self.assertIn('龙七对', r.types)
        self.assertEqual(r.fan, PATTERN_FAN['龙七对'],
                         '七对系不吃根：番数等于牌型底番')

    def test_max_over_all_types(self):
        """多种牌型同时成立时，取底番最高的那个。"""
        import random
        random.seed(3)
        for _ in range(400):
            h = [0] * 27
            for _ in range(14):
                while True:
                    t = random.randrange(27)
                    if h[t] < 4:
                        h[t] += 1
                        break
            r = analyze_hu(h, [], -1)
            if not r.ok:
                continue
            tops = [n for n in r.types if n in PATTERN_FAN]
            if tops:
                best_base = max(PATTERN_FAN[n] for n in tops)
                self.assertGreaterEqual(r.fan, best_base, (h, r.types, r.fan))


if __name__ == '__main__':
    unittest.main()
