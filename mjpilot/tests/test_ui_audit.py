"""界面一致性审计：凡是提示里出现的键，都必须真能执行。"""
import sys, unittest
sys.path.insert(0, '.')
from mjpilot.core.state import Game
from mjpilot.core.tiles import parse as parse_hand, tid
from mjpilot.core.errors import Err
from mjpilot.agents.rule_ai import make_agent
from mjpilot.cli.input import parse as key_parse, prompt
from mjpilot.cli.render import render, MIN_WIDTH
from mjpilot.cli.width import dwidth

KEY_POOL = ['p', 'k', 'h', ' ', 'v', 'q', 't', 'g', 'w'] + [str(i) for i in range(1, 15)]


def play_states(seeds=12, limit=600):
    """产出 (game, seat, options, hand_len) 真实状态。"""
    for seed in range(seeds):
        g = Game(seed=seed)
        a = {s: make_agent('normal') for s in range(4)}
        for _ in range(limit):
            seat = next((s for s in range(4) if g.actions(s)), None)
            if seat is None or g.over:
                break
            yield g, seat, g.actions(seat), g.players[seat].hand_count
            g.apply(seat, a[seat].decide(g.view(seat)))


class TestEveryActionReachable(unittest.TestCase):
    def test_all_options_have_a_key(self):
        missing = {}
        for g, seat, opts, hand in play_states():
            reach = set()
            for k in KEY_POOL:
                try:
                    act = key_parse(k, hand, opts)
                    if act.get('kind') != '__ui':
                        reach.add(act['kind'])
                except Err:
                    pass
            for o in opts:
                if o == 'discard':
                    if hand and 'discard' not in reach:
                        missing.setdefault('discard', (seat, opts))
                elif o not in reach:
                    missing.setdefault(o, (seat, opts))
        self.assertFalse(missing, f'这些动作没有任何按键能触发: {missing}')

    def test_no_key_maps_to_illegal_action(self):
        for g, seat, opts, hand in play_states(seeds=6):
            for k in KEY_POOL:
                try:
                    act = key_parse(k, hand, opts)
                except Err:
                    continue
                kind = act.get('kind')
                if kind == '__ui':
                    continue
                self.assertIn(kind, opts, f'按 {k!r} 得到 {kind}，但合法动作是 {opts}')


class TestPromptKeysWork(unittest.TestCase):
    def test_prompt_only_advertises_working_keys(self):
        for g, seat, opts, hand in play_states(seeds=6):
            text = prompt(opts, hand)
            pairs = {'p 碰': 'p', 'k 杠': 'k', 'h 胡': 'h', '空格 过': ' '}
            for label, key in pairs.items():
                if label in text:
                    act = key_parse(key, hand, opts)
                    self.assertIn(act['kind'], opts)


class TestRenderWidthAnyWidth(unittest.TestCase):
    def _view(self):
        g = Game(seed=3)
        g.players[0].won = True
        g.players[0].win_tile = tid(1, 9)
        g.players[0].win_from = 2
        from mjpilot.cli.solo import build_view
        return build_view(g, 1, '你')

    def test_all_widths_aligned(self):
        v = self._view()
        for w in (12, 20, 30, 46, 60, 80, 100, 120, 132):
            expect = max(MIN_WIDTH, w)
            for line in render(v, w):
                self.assertEqual(dwidth(line), expect, f'w={w} 行={line!r}')

    def test_settle_lines_aligned(self):
        v = self._view()
        for w in (46, 120):
            for line in render(v, w, settle_summary='本局: 东 +14',
                               settle_lines=['南 胡 平胡 0番 自摸 ← 东 付 2']):
                self.assertEqual(dwidth(line), max(MIN_WIDTH, w), line)


class TestReplayListing(unittest.TestCase):
    def test_missing_id_lists_alternatives(self):
        import io, os, tempfile
        from contextlib import redirect_stdout
        os.environ['MJPILOT_DB'] = os.path.join(tempfile.mkdtemp(), 'a.db')
        from mjpilot.cli.replay import run_replay
        out = io.StringIO()
        with redirect_stdout(out):
            rc = run_replay('definitely-not-a-game', speed=0)
        self.assertEqual(rc, 2)
        self.assertIn('找不到对局', out.getvalue())
        self.assertIn('库里还没有对局记录', out.getvalue())


class TestRulesFileErrors(unittest.TestCase):
    def test_missing_file_is_clear(self):
        from mjpilot.cli.app import load_rules
        with self.assertRaises(SystemExit) as ctx:
            load_rules('/no/such/rules.yaml')
        self.assertIn('打不开规则文件', str(ctx.exception))
