"""v9：k 键要落到引擎真实产出的杠种类（回归：退回「当前不能杠」）。"""
import sys, unittest
sys.path.insert(0, '.')
from mjpilot.core.state import Game
from mjpilot.core.tiles import parse, tid, tcode
from mjpilot.cli.input import parse as parse_input, prompt, resolve_kind


class TestKeyMapping(unittest.TestCase):
    def test_k_maps_to_kong_direct(self):
        self.assertEqual(parse_input('k', 13, ['pung', 'kong_direct', 'pass']),
                         {'kind': 'kong_direct'})

    def test_k_maps_to_an_kong(self):
        self.assertEqual(parse_input('k', 11, ['discard', 'kong_an']),
                         {'kind': 'kong_an'})

    def test_k_maps_to_add_kong(self):
        self.assertEqual(parse_input('k', 11, ['discard', 'kong_add']),
                         {'kind': 'kong_add'})

    def test_k_prefers_direct_over_others(self):
        opts = ['kong_add', 'kong_direct', 'pass']
        self.assertEqual(resolve_kind('kong', opts), 'kong_direct')

    def test_k_rejected_without_any_kong(self):
        from mjpilot.core.errors import Err
        with self.assertRaises(Err):
            parse_input('k', 13, ['pung', 'pass'])

    def test_prompt_k_when_kong_direct(self):
        self.assertIn('k 杠', prompt(['pung', 'kong_direct', 'pass'], 13))


class TestWindowKongWorks(unittest.TestCase):
    """真实牌局：手里 3 张同牌，别人打出第 4 张 → 可以杠。"""

    def _window(self):
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        g.players[0].hand = parse('123m456m789m11p3G3G3G')
        g.players[3].hand = parse('123m456m789m111p3G')
        g.players[3].missing = 0
        g.players[3].hand[tid(1, 3)] += 1
        g.turn, g.drawn = 3, None
        g.apply(3, {'kind': 'discard', 'tile': tid(1, 3)})
        return g

    def test_options_offer_kong_direct(self):
        g = self._window()
        self.assertIn('kong_direct', g.actions(0))

    def test_press_k_actually_kongs(self):
        g = self._window()
        act = parse_input('k', len(g.players[0].hand), g.actions(0))
        self.assertEqual(act['kind'], 'kong_direct')
        for s in list(g.pending):
            g.apply(s, act if s == 0 else {'kind': 'pass'})
        p = g.players[0]
        self.assertEqual(p.kong_count, 1, '杠应成立')
        self.assertTrue(any(m.kind == 'kong_direct' and m.tile == tid(1, 3)
                            for m in p.melds))
        self.assertEqual(len(g.kong_log), 1, '杠分应记账')


class TestSelfKongWorks(unittest.TestCase):
    def test_an_kong_press_k(self):
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        g.players[0].hand = parse('123m456m789m1p')
        g.players[0].hand[tid(1, 7)] = 4
        g.turn, g.drawn = 0, tid(1, 7)
        self.assertIn('kong_an', g.actions(0))
        act = parse_input('k', 11, g.actions(0))
        self.assertEqual(act['kind'], 'kong_an')
        before = g.wall_left
        g.apply(0, act)
        self.assertEqual(g.players[0].kong_count, 1)
        self.assertEqual(g.wall_left, before - 1, '杠后补一张')


class TestPromptMatchesActions(unittest.TestCase):
    """提示里出现的键必须真能按（防止再次出现「提示有 k 杠 但按了报错」）。"""

    def test_all_offered_keys_parse(self):
        cases = [
            (['pung', 'pass'], 13),
            (['pung', 'kong_direct', 'pass'], 13),
            (['win', 'pung', 'pass'], 13),
            (['discard', 'kong_an'], 11),
            (['discard'], 14),
        ]
        for opts, hand in cases:
            text = prompt(opts, hand)
            if 'p 碰' in text:
                self.assertIn(parse_input('p', hand, opts)['kind'], opts)
            if 'k 杠' in text:
                self.assertIn(parse_input('k', hand, opts)['kind'], opts)
            if 'h 胡' in text:
                self.assertIn(parse_input('h', hand, opts)['kind'], opts)
            if '空格 过' in text:
                self.assertIn(parse_input(' ', hand, opts)['kind'], opts)
