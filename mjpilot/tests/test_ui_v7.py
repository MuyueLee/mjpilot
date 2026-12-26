"""v7：碰/杠与胡同时可选时的优先级与提示。"""
import sys, unittest
sys.path.insert(0, '.')
from dataclasses import replace
from mjpilot.core.state import Game as _Game
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.core.tiles import parse, tid
from mjpilot.cli.input import prompt


def Game(*args, **kwargs):
    kwargs.setdefault('rules', replace(DEFAULT_RULES, allow_pinghu=True))
    return _Game(*args, **kwargs)


def conflict_game():
    """东家碰 7筒 后手牌即成 4 面子 + 将；碰前 胡 与 碰 同时可选。"""
    g = Game(seed=1)
    for s in range(4):
        g.apply(s, {'kind': 'miss', 'suit': s % 3})
    g.players[0].hand = parse('123m456m789m11p7p7p')
    g.players[3].hand = parse('123m456m789m111p7p')
    g.players[3].missing = 0
    g.players[3].hand[tid(1, 7)] += 1
    g.turn, g.drawn = 3, None
    g.apply(3, {'kind': 'discard', 'tile': tid(1, 7)})
    return g


class TestWinAndClaimCoexist(unittest.TestCase):
    def test_both_offered(self):
        g = conflict_game()
        self.assertIn('win', g.actions(0))
        self.assertIn('pung', g.actions(0))

    def test_pung_forfeits_win(self):
        g = conflict_game()
        for s in list(g.pending):
            g.apply(s, {'kind': 'pung'} if s == 0 else {'kind': 'pass'})
        self.assertNotIn('win', g.actions(0), '碰完没摸牌，不能还挂着一个 胡')
        self.assertIn('discard', g.actions(0))

    def test_win_still_available_if_passed_then_draw(self):
        """过掉这次胡，后面摸到成胡的牌仍可胡。"""
        g = conflict_game()
        for s in list(g.pending):
            g.apply(s, {'kind': 'pass'})
        self.assertFalse(g.players[0].won)

    def test_no_phantom_win_after_pung_without_draw(self):
        g = conflict_game()
        for s in list(g.pending):
            g.apply(s, {'kind': 'pung'} if s == 0 else {'kind': 'pass'})
        h = g.players[0]
        self.assertEqual(h.hand_count + h.meld_count, 14)
        self.assertNotIn('win', g.actions(0))


class TestKongStillAllowsWinAfterSupplement(unittest.TestCase):
    def test_win_after_kong_supplement(self):
        """杠后补牌若成胡，仍应给 胡（杠上开花）。"""
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        # 手牌 14 张：123m 456m 789m 1p + 7p×4；杠 7p 后补 1p → 3 面子+将，配杠成胡
        g.players[0].hand = parse('123m456m789m1p')
        g.players[0].hand[tid(1, 7)] = 4
        g.players[0].melds = []
        g.turn, g.drawn = 0, tid(1, 7)        # 视为东家刚摸到第 4 张 7p
        self.assertIn('kong_an', g.actions(0))
        g.wall = [tid(1, 1)] * 3              # 补牌正好是 1p
        g.apply(0, {'kind': 'kong_an', 'tile': tid(1, 7)})
        self.assertIn('win', g.actions(0), '杠后补牌成胡应可选胡')


class TestPromptWarns(unittest.TestCase):
    def test_warns_when_win_plus_claim(self):
        text = prompt(['win', 'pung', 'pass'], 13)
        self.assertIn('放弃本次胡', text)
        self.assertIn('选碰', text)

    def test_warns_for_kong_with_claim(self):
        text = prompt(['win', 'kong_direct', 'pass'], 13)
        self.assertIn('选杠', text)
        self.assertIn('k 杠', text)

    def test_plain_win_prompt(self):
        text = prompt(['win', 'pass'], 13)
        self.assertEqual(text, 'h 胡  空格 过')

    def test_kong_keys_recognised(self):
        self.assertIn('k 杠', prompt(['kong_an', 'pung', 'pass'], 11))


class TestChooseWinVsPung(unittest.TestCase):
    """点炮时既能碰也能胡：两条路各自走一遍。"""

    def test_choose_win(self):
        g = conflict_game()
        self.assertEqual(g.actions(0).count('win'), 1)
        for s in list(g.pending):
            g.apply(s, {'kind': 'win'} if s == 0 else {'kind': 'pass'})
        self.assertTrue(g.players[0].won)
        self.assertEqual(g.players[0].win_from, 3)

    def test_choose_pung_then_no_win(self):
        g = conflict_game()
        for s in list(g.pending):
            g.apply(s, {'kind': 'pung'} if s == 0 else {'kind': 'pass'})
        self.assertFalse(g.players[0].won)
        self.assertNotIn('win', g.actions(0))
        self.assertIn('discard', g.actions(0))
        self.assertEqual(len(g.players[0].melds), 1, '碰成立，进副露')

    def test_after_pung_can_still_win_later(self):
        """放弃本次胡只是这一张，之后摸成胡型仍可胡。"""
        g = conflict_game()
        for s in list(g.pending):
            g.apply(s, {'kind': 'pung'} if s == 0 else {'kind': 'pass'})
        # 直接把状态摆成「碰完后摸进一张 1p」：3 面子 + 将 + 已碰 7p = 胡型
        g.players[0].hand = parse('123m456m789m11p')  # 11 张
        g.turn, g.drawn = 0, tid(1, 1)
        g.phase = 'play'
        self.assertIn('win', g.actions(0), '碰过后再摸成胡型应能胡')


class TestRoundNarrative(unittest.TestCase):
    """巡行保留被打断的牌并打标记，扁平牌河剔除。"""

    def _pung_game(self):
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        g.players[0].hand = parse('123m456m789m11p7p7p')
        g.players[3].hand = parse('123m456m789m111p7p')
        g.players[3].missing = 0
        g.players[3].hand[tid(1, 7)] += 1
        g.turn, g.drawn = 3, None
        g.apply(3, {'kind': 'discard', 'tile': tid(1, 7)})
        for s in list(g.pending):
            g.apply(s, {'kind': 'pung'} if s == 0 else {'kind': 'pass'})
        return g

    def test_pung_marked_in_row(self):
        g = self._pung_game()
        rows = [e for row in g.river_rows for e in row]
        punct = [e for e in rows if e[2] == '碰']
        self.assertEqual(len(punct), 1)
        self.assertEqual(punct[0][1], tid(1, 7))

    def test_flat_river_excludes_claimed(self):
        g = self._pung_game()
        self.assertNotIn(tid(1, 7), g.river)

    def test_render_marks(self):
        from mjpilot.cli.render import river_round_lines
        rows = [[(0, tid(0, 1), ''), (1, tid(1, 2), '碰'), (2, tid(2, 3), '杠'),
                 (3, tid(0, 4), '胡')]]
        line = river_round_lines(rows, 120, names=list('东南西北'))[0]
        self.assertIn('东1T', line)
        self.assertIn('南2G[碰]', line)
        self.assertIn('西3W[杠]', line)
        self.assertIn('北4T[胡]', line)

    def test_two_tuple_still_supported(self):
        from mjpilot.cli.render import river_round_lines
        line = river_round_lines([[(0, tid(0, 1))]], 120, names=list('东南西北'))[0]
        self.assertIn('东1T', line)
        self.assertNotIn('[', line)


class TestMarkShowsClaimer(unittest.TestCase):
    """标记要带「谁拿走的」：`南4T[碰→东]`。"""

    def _pung(self):
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        g.players[0].hand = parse('123m456m789m11p7p7p')
        g.players[3].hand = parse('123m456m789m111p7p')
        g.players[3].missing = 0
        g.players[3].hand[tid(1, 7)] += 1
        g.turn, g.drawn = 3, None
        g.apply(3, {'kind': 'discard', 'tile': tid(1, 7)})
        for s in list(g.pending):
            g.apply(s, {'kind': 'pung'} if s == 0 else {'kind': 'pass'})
        return g

    def test_entry_records_claimer(self):
        g = self._pung()
        e = [x for row in g.river_rows for x in row if x[2] == '碰'][0]
        self.assertEqual(e[0], 3, '出牌者=北')
        self.assertEqual(e[3], 0, '取牌者=东')

    def test_render_arrow(self):
        from mjpilot.cli.render import river_round_lines
        g = self._pung()
        names = ['东', '南', '西', '北']
        line = river_round_lines(g.river_rows, 120, names=names)[0]
        self.assertIn('[碰→东]', line)

    def test_win_mark_shows_winner(self):
        from mjpilot.cli.render import river_round_lines
        rows = [[(2, tid(1, 6), '胡', 1)]]
        line = river_round_lines(rows, 120, names=['东', '南', '西', '北'])[0]
        self.assertIn('西6G[胡→南]', line)

    def test_kong_mark(self):
        from mjpilot.cli.render import river_round_lines
        rows = [[(0, tid(0, 3), '杠', 3)]]
        line = river_round_lines(rows, 120, names=['东', '南', '西', '北'])[0]
        self.assertIn('东3T[杠→北]', line)

    def test_old_three_tuple_still_renders(self):
        from mjpilot.cli.render import river_round_lines
        line = river_round_lines([[(1, tid(1, 2), '碰')]], 120,
                                 names=['东', '南', '西', '北'])[0]
        self.assertIn('南2G[碰]', line)
