"""v5：牌河扁平（剔除碰杠牌）、本巡单独一行、胡后交权给胡家下家、胡后界面不简化。"""
import io, subprocess, sys, unittest
from contextlib import redirect_stdout
sys.path.insert(0, '.')
from dataclasses import replace
from mjpilot.core.state import Game as _Game
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.core.tiles import tid, parse
from mjpilot.agents.rule_ai import make_agent


def Game(*args, **kwargs):
    kwargs.setdefault('rules', replace(DEFAULT_RULES, allow_pinghu=True))
    return _Game(*args, **kwargs)


def play(seed=8, limit=4000):
    g = Game(seed=seed)
    a = {s: make_agent('normal') for s in range(4)}
    for _ in range(limit):
        seat = next((s for s in range(4) if g.actions(s)), None)
        if seat is None or g.over:
            break
        g.apply(seat, a[seat].decide(g.view(seat)))
    return g


class TestWinPassesToWinnerNext(unittest.TestCase):
    """v7 §2.3.4：胡后摸牌权交给胡牌者逆时针下家。"""

    def test_win_on_discard_turn_goes_to_winner_next(self):
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        g.players[3].hand = parse('123m456m789m111p9p'); g.players[3].missing = 0
        g.players[0].hand = parse('123m456m789m111p9p'); g.players[0].missing = 0
        g.players[0].hand[tid(1, 9)] += 1
        g.turn, g.drawn = 0, None
        g.apply(0, {'kind': 'discard', 'tile': tid(1, 9)})
        self.assertEqual(g.phase, 'window')
        for s in list(g.pending):
            g.apply(s, {'kind': 'win'} if s == 3 else {'kind': 'pass'})
        self.assertTrue(g.players[3].won)
        self.assertEqual(g.turn, 0, '北(3) 胡后应由北的下家(0=东)继续，而不是放炮者东的下家')


class TestRiverClaims(unittest.TestCase):
    def _seat0_pungs(self):
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        g.players[0].hand = parse('5p5p123m456m789m11p'); g.players[0].missing = 0
        g.players[3].hand = parse('123m456m789m111p5p'); g.players[3].missing = 0
        g.players[3].hand[tid(1, 5)] += 1
        g.turn, g.drawn = 3, None
        g.apply(3, {'kind': 'discard', 'tile': tid(1, 5)})
        return g

    def test_claimed_tile_leaves_river(self):
        g = self._seat0_pungs()
        self.assertIn(tid(1, 5), g.river)
        if 'pung' not in g.actions(0):
            self.skipTest('0 家不能碰')
        for s in list(g.pending):
            if s == 0:
                g.apply(0, {'kind': 'pung'})
            else:
                g.apply(s, {'kind': 'pass'})
        self.assertNotIn(tid(1, 5), g.river, '被碰的牌应从牌河移除')
        self.assertNotIn(tid(1, 5), [e[1] for row in g.river_rows for e in row if not e[2]],
                         '未被打标记的巡行里不应再有这张')

    def test_other_tiles_stay(self):
        g = self._seat0_pungs()
        before = len(g.river)
        if 'pung' not in g.actions(0):
            self.skipTest('0 家不能碰')
        for s in list(g.pending):
            if s == 0:
                g.apply(0, {'kind': 'pung'})
            else:
                g.apply(s, {'kind': 'pass'})
        self.assertEqual(len(g.river), before - 1)


class TestCurrentRound(unittest.TestCase):
    def test_cur_row_is_last_row(self):
        g = play(seed=7)
        v = g.view(0)
        self.assertEqual(v['cur_row'], [list(r) for r in g.river_rows[-1:]])
        self.assertEqual(v['cur_round'], max(1, len(g.river_rows)))

    def test_render_has_current_round_line(self):
        from mjpilot.cli.solo import build_view
        from mjpilot.cli.render import render
        g = play(seed=7)
        v = build_view(g, 0, '你')
        text = '\n'.join(render(v, 120))
        self.assertIn('巡 :', text)
        self.assertIn('牌河（按打出顺序', text)


class TestWonMarker(unittest.TestCase):
    def test_seat_line_shows_won(self):
        from mjpilot.cli.render import seat_line
        p = {'seat_cn': '南', 'nick': 'A', 'hand_count': 13, 'meld_count': 0,
             'total': 13, 'missing_cn': '筒', 'missing_residue': None,
             'melds': [], 'won': True, 'rel': '下家'}
        self.assertIn('已胡', seat_line(p))

    def test_not_won_has_no_marker(self):
        from mjpilot.cli.render import seat_line
        p = {'seat_cn': '南', 'nick': 'A', 'hand_count': 13, 'meld_count': 0,
             'total': 13, 'missing_cn': '筒', 'missing_residue': None,
             'melds': [], 'won': False, 'rel': '下家'}
        self.assertNotIn('已胡', seat_line(p))


class TestViewKey(unittest.TestCase):
    """V 展开牌河已删除：牌河始终全量显示，按 q 退出。"""

    def test_v_is_no_longer_a_command(self):
        from mjpilot.cli.input import parse
        from mjpilot.core.errors import Err
        with self.assertRaises(Err):
            parse('v', 14, ['discard'])

    def test_quit_still_works(self):
        r = subprocess.run([sys.executable, '-m', 'mjpilot', '--no-log', '--seed', '5', 'solo'],
                           input=b't\nq\n', capture_output=True, timeout=40, cwd='.')
        out = (r.stdout + r.stderr).decode('utf-8', 'replace')
        self.assertIn('[退出]', out)
        self.assertEqual(r.returncode, 0, out[-300:])

    def test_river_not_folded(self):
        from mjpilot.cli.solo import build_view
        from mjpilot.cli.render import render
        g = play(seed=7)
        v = build_view(g, 0, '你')
        text = '\n'.join(render(v, 120))
        self.assertNotIn('折叠', text)


class TestHostedStates(unittest.TestCase):
    """托管要分三态：在打托管 / 已胡且曾托管 / 已胡真人。"""

    def _line(self, **kw):
        from mjpilot.cli.render import seat_line
        p = {'seat_cn': '南', 'nick': '电脑A', 'hand_count': 13, 'meld_count': 0,
             'total': 13, 'missing_cn': '筒', 'missing_residue': None,
             'melds': [], 'rel': '下家'}
        p.update(kw)
        return seat_line(p)

    def test_active_hosted(self):
        line = self._line(won=False, hosted=True)
        self.assertIn('托管中', line)
        self.assertNotIn('已胡', line)

    def test_won_hosted_is_not_hosting(self):
        line = self._line(won=True, hosted=True, win_tile=9)
        self.assertIn('已胡 1G', line)
        self.assertIn('托管已停', line)
        self.assertNotIn('托管中', line, '已胡的人不该再显示「托管中」')

    def test_won_human_no_host_flags(self):
        line = self._line(won=True, hosted=False, win_tile=9)
        self.assertIn('已胡 1G', line)
        self.assertNotIn('托管', line)

    def test_active_human_no_flags(self):
        line = self._line(won=False, hosted=False)
        self.assertNotIn('托管', line)
        self.assertNotIn('已胡', line)

    def test_active_hosted_differs_from_won_hosted(self):
        a = self._line(won=False, hosted=True)
        b = self._line(won=True, hosted=True, win_tile=9)
        self.assertNotEqual(a.split('副露 -')[1], b.split('副露 -')[1])


class TestWinRelation(unittest.TestCase):
    """已胡行要写清怎么胡的：自摸 / 谁点炮。"""

    def _line(self, **kw):
        from mjpilot.cli.render import seat_line
        p = {'seat_cn': '南', 'nick': '电脑A', 'hand_count': 13, 'meld_count': 0,
             'total': 13, 'missing_cn': '筒', 'missing_residue': None,
             'melds': [], 'rel': '下家'}
        p.update(kw)
        return seat_line(p)

    def test_self_draw(self):
        self.assertIn('已胡 9G 自摸', self._line(won=True, win_tile=17, selfdraw=True))

    def test_ron_from_other(self):
        self.assertIn('已胡 7G 南家点炮', self._line(won=True, win_tile=15, win_from_cn='南家'))

    def test_ron_from_me(self):
        self.assertIn('已胡 7G 你点炮', self._line(won=True, win_tile=15, win_from_cn='你'))

    def test_kernel_records_win_from(self):
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        g.players[1].hand = parse('123m456m789m111p9p'); g.players[1].missing = 0
        g.players[3].hand = parse('123m456m789m111p9p'); g.players[3].missing = 0
        g.players[3].hand[tid(1, 9)] += 1
        g.turn, g.drawn = 3, None
        g.apply(3, {'kind': 'discard', 'tile': tid(1, 9)})
        for s in list(g.pending):
            g.apply(s, {'kind': 'win'} if s == 1 else {'kind': 'pass'})
        self.assertEqual(g.players[1].win_from, 3, '应记住是北家点炮')

    def test_self_draw_has_no_win_from(self):
        g = Game(seed=2)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        g.players[0].hand = parse('123m456m789m111p9p'); g.players[0].missing = 0
        g.players[0].hand[tid(1, 9)] += 1
        g.turn, g.drawn = 0, tid(1, 9)
        g.apply(0, {'kind': 'win'})
        self.assertIsNone(g.players[0].win_from)

    def test_long_line_truncated_not_overflow(self):
        from mjpilot.cli.render import render
        from mjpilot.cli.width import dwidth
        g = play(seed=1)
        v = {'room': 'L', 'round': 1, 'wall_left': g.wall_left, 'your_turn': True,
             'players': [{'seat_cn': '南', 'nick': '超级长昵称' * 6, 'hand_count': 13,
                          'meld_count': 0, 'total': 13, 'missing_cn': '筒',
                          'missing_residue': None, 'melds': [], 'won': True,
                          'win_tile': 17, 'selfdraw': True, 'rel': '下家'}],
             'river': [], 'me': {'seat_cn': '东', 'nick': '你', 'hand_count': 13,
                                 'meld_count': 0, 'total': 13, 'missing_cn': '条',
                                 'missing_residue': 0, 'melds': [], 'hand': []}}
        for line in render(v, 120):
            self.assertEqual(dwidth(line), 120, line)
