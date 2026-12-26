"""v10：删掉 V 折叠、牌河配色、结算展示各家手牌并排序。"""
import sys, unittest
sys.path.insert(0, '.')
from dataclasses import replace
from mjpilot.core.state import Game as _Game
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.agents.rule_ai import make_agent
from mjpilot.cli import color
from mjpilot.cli.render import render, river_lines, settle_board, MIN_WIDTH
from mjpilot.cli.solo import build_view, settle_rows
from mjpilot.cli.width import dwidth


def Game(*args, **kwargs):
    kwargs.setdefault('rules', replace(DEFAULT_RULES, allow_pinghu=True))
    return _Game(*args, **kwargs)


def play(seed=1, limit=4000):
    g = Game(seed=seed)
    a = {s: make_agent('normal') for s in range(4)}
    for _ in range(limit):
        seat = next((s for s in range(4) if g.actions(s)), None)
        if seat is None or g.over:
            break
        g.apply(seat, a[seat].decide(g.view(seat)))
    return g


class TestRiverNoFold(unittest.TestCase):
    def test_all_tiles_shown(self):
        river = [i % 27 for i in range(80)]
        lines = river_lines(river, 116)
        joined = ''.join(lines)
        self.assertEqual(joined.count('T') + joined.count('G') + joined.count('W'), 80)

    def test_no_fold_marker_in_view(self):
        g = play(seed=7)
        text = '\n'.join(render(build_view(g, 0, '你'), 120))
        self.assertNotIn('折叠', text)
        self.assertNotIn('按 V', text)

    def test_no_expand_parameter(self):
        import inspect
        self.assertNotIn('expand', inspect.signature(render).parameters)


class TestRiverColor(unittest.TestCase):
    def setUp(self):
        color.enable()

    def tearDown(self):
        color.disable()

    def test_river_tiles_colored(self):
        lines = river_lines([0, 10, 20], 60, colored=True)
        joined = ''.join(lines)
        self.assertIn('\033[32m', joined)   # 条 绿
        self.assertIn('\033[36m', joined)   # 筒 青
        self.assertIn('\033[31m', joined)   # 万 红
        self.assertEqual(dwidth(''.join(lines)), 9)

    def test_plain_when_disabled(self):
        color.disable()
        lines = river_lines([0, 10, 20], 60, colored=True)
        self.assertNotIn('\033[', ''.join(lines))


class TestSettleBoard(unittest.TestCase):
    def _board(self, seed=1, width=114):
        g = play(seed=seed)
        g.settle()
        names = {p.seat: g.nicks[p.seat] for p in g.players}
        summary, detail = settle_rows(g, names)
        v = build_view(g, 0, '你')
        return g, v, settle_board(v, g.delta, g.win_log, width), summary, detail

    def test_sorted_by_delta_desc(self):
        g, v, board, _, _ = self._board()
        deltas = []
        for line in board[1:]:
            parts = line.split()
            for tok in parts:
                if tok.startswith(('+', '-')) and tok[1:].lstrip('-').isdigit():
                    deltas.append(int(tok))
                    break
        self.assertEqual(deltas, sorted(deltas, reverse=True), board)

    def test_every_player_has_a_row(self):
        g, v, board, _, _ = self._board()
        rows = [l for l in board[1:] if l[:1].isdigit()]
        self.assertEqual(len(rows), 4)

    def test_hands_revealed(self):
        g, v, board, _, _ = self._board()
        text = '\n'.join(board)
        # 每家至少 13 张牌名
        tiles = sum(text.count(s) for s in ('T', 'G', 'W'))
        self.assertGreaterEqual(tiles, 13 * 3, board)

    def test_aligned_within_width(self):
        for width in (60, 100, 114):
            g, v, board, _, _ = self._board(width=width)
            for line in board:
                self.assertLessEqual(dwidth(line), width + 4, f'{width}: {line!r}')

    def test_rendered_screen_width(self):
        g, v, board, summary, detail = self._board()
        for w in (46, 120):
            for line in render(v, w, settle_summary=summary, board=board):
                self.assertEqual(dwidth(line), max(MIN_WIDTH, w), line)


class TestHandRevealGuarded(unittest.TestCase):
    def test_hands_hidden_during_play(self):
        g = Game(seed=5)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        v = g.view(0)
        for p in v['players']:
            self.assertNotIn('hand', p, '局中不得泄露他人手牌')

    def test_hands_revealed_after_over(self):
        g = play(seed=1)
        self.assertTrue(g.over)
        v = g.view(0)
        for p in v['players']:
            self.assertIn('hand', p)
