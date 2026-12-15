"""端到端：单机驱动一局到底 + 落库 + 回放。"""
import io, os, sys, tempfile, unittest
from contextlib import redirect_stdout
sys.path.insert(0, '.')

class TestSoloE2E(unittest.TestCase):
    def setUp(self):
        os.environ['MJPILOT_DB'] = os.path.join(tempfile.mkdtemp(), 'e2e.db')
        from mjpilot.core.state import Game
        from mjpilot.agents.rule_ai import make_agent
        self.g = Game(seed=123)
        agents = {s: make_agent('normal') for s in range(4)}
        steps = 0
        while not self.g.over and steps < 5000:
            steps += 1
            seat = next((s for s in range(4) if self.g.actions(s)), None)
            if seat is None:
                break
            self.g.apply(seat, agents[seat].decide(self.g.view(seat)))
        self.steps = steps

    def test_game_reaches_over(self):
        self.assertTrue(self.g.over)
        self.assertLess(self.steps, 5000)

    def test_settle_zero_sum(self):
        d = self.g.settle()
        self.assertEqual(sum(d.values()), 0)

    def test_save_and_replay(self):
        from mjpilot.store import db
        from mjpilot.cli.replay import run_replay
        gid = db.save_game({'seed': 123}, self.g.events)
        meta, evs = db.load_game(gid)
        self.assertEqual(len(evs), len(self.g.events))
        out = io.StringIO()
        with redirect_stdout(out):
            run_replay(gid, speed=0, limit=5)
        self.assertIn('deal', out.getvalue())

    def test_render_all_widths(self):
        from mjpilot.cli.solo import build_view
        from mjpilot.cli.render import render
        from mjpilot.cli.width import dwidth
        v = build_view(self.g, 0, '你')
        for w in (100, 120, 132):
            for line in render(v, w):
                self.assertEqual(dwidth(line), w, line)

    def test_screen_reader_lines(self):
        from mjpilot.cli.solo import build_view
        from mjpilot.cli.screen_reader import speak_view
        v = build_view(self.g, 0, '你')
        lines = speak_view(v)
        self.assertTrue(lines and lines[0].startswith('['))

if __name__ == '__main__':
    unittest.main()


class TestEOFHandling(unittest.TestCase):
    def test_solo_eof_at_miss_exits_zero(self):
        import subprocess, sys
        r = subprocess.run([sys.executable, '-m', 'mjpilot', '--no-log', '--seed', '1', 'solo'],
                           input=b'', capture_output=True, timeout=30, cwd='.')
        out = (r.stdout + r.stderr).decode('utf-8', 'replace')
        self.assertEqual(r.returncode, 0, out[-400:])
        self.assertIn('本局中止', out)

    def test_solo_eof_at_discard_exits_zero(self):
        import subprocess, sys
        r = subprocess.run([sys.executable, '-m', 'mjpilot', '--no-log', '--seed', '1', '--compact', 'solo'],
                           input=b't\n', capture_output=True, timeout=30, cwd='.')
        out = (r.stdout + r.stderr).decode('utf-8', 'replace')
        self.assertEqual(r.returncode, 0, out[-400:])
        self.assertIn('输入结束', out)
