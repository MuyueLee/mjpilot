"""验收：把设计文档的关键承诺逐条变成可执行断言。"""
import asyncio, io, os, sys, tempfile, unittest
from contextlib import redirect_stdout
sys.path.insert(0, '.')

from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.core.state import Game
from mjpilot.agents.rule_ai import make_agent
from mjpilot.cli.render import render
from mjpilot.cli.width import dwidth


def run_local(seed, level='normal', limit=5000):
    g = Game(seed=seed)
    agents = {s: make_agent(level) for s in range(4)}
    steps = 0
    while not g.over and steps < limit:
        steps += 1
        seat = next((s for s in range(4) if g.actions(s)), None)
        if seat is None:
            break
        g.apply(seat, agents[seat].decide(g.view(seat)))
    return g, steps


class TestA1RulesCore(unittest.TestCase):
    """A1：内核按 v7 跑完整局，分数守恒。"""

    def test_20_games_zero_sum(self):
        for seed in range(20):
            g, _ = run_local(seed)
            self.assertTrue(g.over, f'seed {seed} 未结束')
            d = g.settle()
            self.assertEqual(sum(d.values()), 0, f'seed {seed} {d}')

    def test_seed_reproducible(self):
        a, _ = run_local(2024)
        b, _ = run_local(2024)
        self.assertEqual([p.hand for p in a.players], [p.hand for p in b.players])
        self.assertEqual(len(a.win_log), len(b.win_log))
        self.assertEqual(a.settle(), b.settle())

    def test_hand_counts_formula(self):
        g = Game(seed=31)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        for p in g.players:
            want = 14 + p.kong_count - (0 if g.players[g.turn] is p else 1)
            self.assertEqual(p.hand_count + p.meld_count, want)

    def test_blood_battle_ends_at_three_wins(self):
        g, _ = run_local(8)
        self.assertLessEqual(len(g.win_log), 3)


class TestA2SinglePlayerCLI(unittest.TestCase):
    """A2：单机 CLI 可玩，渲染宽度与屏读可用。"""

    def test_render_120_all_lines(self):
        from mjpilot.cli.solo import build_view
        g, _ = run_local(11)
        v = build_view(g, 0, '你')
        for line in render(v, 120):
            self.assertEqual(dwidth(line), 120)

    def test_screen_reader_one_liner(self):
        from mjpilot.cli.solo import build_view
        from mjpilot.cli.screen_reader import speak_view
        g, _ = run_local(11)
        v = build_view(g, 0, '你')
        lines = speak_view(v)
        self.assertTrue(lines[0].startswith('['))
        self.assertIn('手牌', lines[0])

    def test_input_supports_miss_and_discard(self):
        from mjpilot.cli.input import parse
        self.assertEqual(parse('t', 14, ['miss']), {'kind': 'miss', 'suit': 0})
        self.assertEqual(parse('3', 14, ['discard'])['index'], 2)


class TestA3Online(unittest.TestCase):
    """A3：联网可玩；一人 + 三电脑能打完并结算；结算和为 0。"""

    def test_one_human_three_ai(self):
        from mjpilot.tests.test_net_fill import _run
        r = asyncio.run(_run())
        self.assertIsNotNone(r['settle'])
        self.assertEqual(sum(r['settle']['delta'].values()), 0)
        self.assertFalse(r['exceptions'])

    def test_four_clients_progress(self):
        from mjpilot.tests.test_net_game import _play
        r = asyncio.run(_play())
        self.assertGreaterEqual(r['ok'], 40)
        self.assertFalse(r['exceptions'])


class TestA4Persistence(unittest.TestCase):
    """A4：对局落库、可回放、可导出 JSONL、可按保留期清理。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.environ['MJPILOT_DB'] = os.path.join(self.tmp, 'acc.db')

    def test_save_replay_export(self):
        from mjpilot.store import db
        from mjpilot.cli.replay import run_replay
        g, _ = run_local(12)
        gid = db.save_game({'seed': 12, 'reason': 'acc'}, g.events)
        meta, evs = db.load_game(gid)
        self.assertEqual(len(evs), len(g.events))
        out = io.StringIO()
        with redirect_stdout(out):
            run_replay(gid, speed=0, limit=10)
        self.assertIn('deal', out.getvalue())
        path = os.path.join(self.tmp, 'g.jsonl')
        n = db.export_jsonl(gid, path)
        self.assertEqual(n, len(evs) + 1)
        self.assertGreater(os.path.getsize(path), 0)

    def test_prune_keeps_recent(self):
        import sqlite3, time
        from mjpilot.store import db
        g, _ = run_local(13)
        gid = db.save_game({'seed': 13}, g.events)
        self.assertEqual(db.prune(days=30), 0)          # 刚存的不删
        old = int(time.time()) - 40 * 86400
        conn = sqlite3.connect(os.environ['MJPILOT_DB'])
        conn.execute('UPDATE game SET started_at=?, ended_at=? WHERE game_id=?',
                     (old, old, gid))
        conn.commit()
        conn.close()
        self.assertEqual(db.prune(days=30), 1)          # 超 30 天的删掉
        with self.assertRaises(Exception):
            db.load_game(gid)


class TestA5Packaging(unittest.TestCase):
    """A5：部署物齐全且语法/结构可校验。"""

    def test_deploy_files(self):
        base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        for name in ('deploy/Dockerfile', 'deploy/docker-compose.yml', 'deploy/install.sh'):
            self.assertTrue(os.path.exists(os.path.join(base, name)), name)
        sh = open(os.path.join(base, 'deploy/install.sh')).read()
        self.assertIn('PYTHONPATH', sh)
        docker = open(os.path.join(base, 'deploy/Dockerfile')).read()
        self.assertIn('USER mjpilot', docker)

    def test_cli_entry(self):
        from mjpilot.cli.app import build_parser
        p = build_parser()
        ns = p.parse_args(['solo'])
        self.assertEqual(ns.cmd, 'solo')
        ns = p.parse_args(['serve', '--fill-ai'])
        self.assertTrue(ns.fill_ai)


if __name__ == '__main__':
    unittest.main()
