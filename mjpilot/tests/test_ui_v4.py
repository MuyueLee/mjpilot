"""v4 界面修正：定缺前亮牌、逆时针顺序、按巡一行、结算切换。"""
import io, subprocess, sys, unittest
from contextlib import redirect_stdout
sys.path.insert(0, '.')
from mjpilot.core.state import Game
from mjpilot.core.tiles import tid
from mjpilot.agents.rule_ai import make_agent


def play(seed=8, limit=4000):
    g = Game(seed=seed)
    a = {s: make_agent('normal') for s in range(4)}
    for _ in range(limit):
        seat = next((s for s in range(4) if g.actions(s)), None)
        if seat is None or g.over:
            break
        g.apply(seat, a[seat].decide(g.view(seat)))
    return g


class TestMissAfterDeal(unittest.TestCase):
    def test_hand_shown_before_miss_prompt(self):
        r = subprocess.run([sys.executable, '-m', 'mjpilot', '--no-log', '--seed', '5', '--compact', 'solo'],
                           input=b'', capture_output=True, timeout=40, cwd='.')
        out = (r.stdout + r.stderr).decode('utf-8', 'replace')
        i_hand = out.find('手牌 14')
        i_miss = out.find('请定缺')
        self.assertGreater(i_hand, 0, out[:300])
        self.assertGreater(i_miss, 0, out[:300])
        self.assertLess(i_hand, i_miss, '定缺提示应出现在展示手牌之后')

    def test_miss_phase_has_full_hand(self):
        g = Game(seed=5)
        self.assertEqual(g.phase, 'miss')
        self.assertEqual(g.players[0].hand_count, 14)


class TestCounterClockwise(unittest.TestCase):
    def test_discard_order_is_plus_one(self):
        g = play(seed=42)
        seats = [e[0] for row in g.river_rows for e in row]
        diffs = [(seats[i + 1] - seats[i]) % 4 for i in range(len(seats) - 1)]
        # 逆时针 = 座位 +1；跳号只可能来自已胡/已走
        self.assertGreater(diffs.count(1), len(diffs) * 0.7, diffs[:20])

    def test_rel_labels(self):
        from mjpilot.cli.render import rel_label
        self.assertEqual(rel_label(1, 0), '下家')
        self.assertEqual(rel_label(2, 0), '对家')
        self.assertEqual(rel_label(3, 0), '上家')
        self.assertEqual(rel_label(0, 0), '你')


class TestRiverRows(unittest.TestCase):
    def test_one_row_per_round(self):
        g = play(seed=7)
        self.assertTrue(g.river_rows)
        first = g.river_rows[0]
        self.assertEqual([e[0] for e in first], [0, 1, 2, 3])

    def test_render_one_line_per_round(self):
        from mjpilot.cli.render import river_round_lines
        rows = [[(0, tid(0, 1)), (1, tid(1, 2)), (2, tid(2, 3)), (3, tid(0, 4))]]
        lines = river_round_lines(rows, 110, names=list('东南西北'))
        self.assertEqual(len(lines), 1)
        self.assertIn('东1T', lines[0])
        self.assertIn('南2G', lines[0])
        self.assertIn('西3W', lines[0])

    def test_long_round_truncated(self):
        from mjpilot.cli.render import river_round_lines
        from mjpilot.cli.width import dwidth
        rows = [[(i % 4, tid(0, i % 9 + 1)) for i in range(40)]]
        for line in river_round_lines(rows, 60, names=list('东南西北')):
            self.assertLessEqual(dwidth(line), 60, line)

    def test_fold_marker(self):
        from mjpilot.cli.render import river_round_lines
        rows = [[(0, 0)]] * 8
        lines = river_round_lines(rows, 110, max_rows=3)
        self.assertIn('折叠', lines[0])


class TestSettleToggle(unittest.TestCase):
    def test_brief_and_detail_differ(self):
        from mjpilot.cli.solo import settle_rows
        g = play(seed=8)
        g.settle()
        names = {p.seat: g.nicks[p.seat] for p in g.players}
        summary, rows = settle_rows(g, names)
        self.assertIn('本局', summary)
        self.assertTrue(rows)
        self.assertNotEqual(summary, rows[0])
        self.assertTrue(any('付' in r for r in rows), rows)

    def test_detail_mentions_kind(self):
        from mjpilot.cli.solo import settle_rows
        g = play(seed=3)
        g.settle()
        names = {p.seat: g.nicks[p.seat] for p in g.players}
        _, rows = settle_rows(g, names)
        text = '\n'.join(rows)
        self.assertTrue(('暗杠' in text) or ('贴杠' in text) or ('打杠' in text) or ('胡' in text))


if __name__ == '__main__':
    unittest.main()


class TestSettleScreenLoop(unittest.TestCase):
    """D 键应能在简要/明细之间来回切换，且切到明细后内容可见。"""

    def _run(self, keys):
        import builtins
        from unittest import mock
        from mjpilot.cli import solo as solo_mod
        g = play(seed=8)
        g.settle()
        it = iter(keys)
        out = io.StringIO()
        with mock.patch.object(builtins, 'input', lambda *a, **k: next(it)):
            with redirect_stdout(out):
                # 只跑到结算循环：伪造一个最小 args
                class A:
                    screen_reader = False; width = 120; compact = True
                names = {p.seat: g.nicks[p.seat] for p in g.players}
                summary, detail = solo_mod.settle_rows(g, names)
                detailed = False
                need = True
                for _ in range(6):
                    if need:
                        solo_mod._draw(g, 0, '你', A(),
                                       summary=summary, detail=detail if detailed else None)
                        print(f"[{'明细' if detailed else '简要'}]")
                        need = False
                    k = next(it, 'q').strip().lower()
                    if k == 'd':
                        detailed = not detailed; need = True
                    elif k in ('q', ''):
                        break
        return out.getvalue()

    def test_toggle_shows_detail(self):
        text = self._run(['d', 'd', 'q'])
        self.assertIn('[简要]', text)
        self.assertIn('[明细]', text)
        self.assertIn('付', text)
