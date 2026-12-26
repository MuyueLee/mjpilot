"""回归：AI 在真实 view 下必须会碰/杠（claim_tile 认 window_tile）。"""
import sys, unittest
sys.path.insert(0, '.')
from dataclasses import replace
from mjpilot.core.state import Game as _Game
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.core.tiles import tid
from mjpilot.agents.rule_ai import make_agent
from mjpilot.agents.base import claim_tile


def Game(*args, **kwargs):
    kwargs.setdefault('rules', replace(DEFAULT_RULES, allow_pinghu=True))
    return _Game(*args, **kwargs)


def H(*grp):
    h = [0] * 27
    for suit, ranks in grp:
        for rk in ranks:
            h[tid(suit, rk)] += 1
    return h


class TestClaimTileReadsWindow(unittest.TestCase):
    def test_window_tile_is_read(self):
        """内核 view 用的是 window_tile，claim_tile 必须认它。"""
        view = {'window_tile': tid(1, 5), 'me': {'seat': 0}, 'players': []}
        self.assertEqual(claim_tile(view), tid(1, 5))

    def test_missing_fields_return_none(self):
        self.assertIsNone(claim_tile({'me': {'seat': 0}, 'players': []}))

    def test_legacy_keys_still_work(self):
        for key in ('claim', 'last_discard', 'last', 'discard'):
            self.assertEqual(claim_tile({key: tid(0, 3), 'me': {'seat': 0}}), tid(0, 3), key)


class TestAiActuallyClaims(unittest.TestCase):
    def _play(self, seed, level='normal'):
        g = Game(seed=seed)
        a = {s: make_agent(level) for s in range(4)}
        chances = 0
        taken = 0
        for _ in range(5000):
            seat = next((s for s in range(4) if g.actions(s)), None)
            if seat is None or g.over:
                break
            opts = g.actions(seat)
            if g.phase == 'window' and ('pung' in opts or 'kong_direct' in opts):
                chances += 1
            act = a[seat].decide(g.view(seat))
            if act['kind'] in ('pung', 'kong_direct'):
                taken += 1
            g.apply(seat, act)
        return g, chances, taken

    def test_ai_pongs_when_able(self):
        chances = taken = 0
        for seed in range(12):
            g, c, t = self._play(seed)
            self.assertTrue(g.over)
            chances += c
            taken += t
        self.assertGreater(chances, 0, '应出现可碰机会')
        self.assertGreater(taken, 0, 'AI 必须真的碰牌（修复前恒为 0）')

    def test_all_kong_kinds_occur(self):
        """四种副露都要在随机对局里出现过，否则相关计分路径没被覆盖。"""
        kinds = set()
        for seed in range(40):
            g, _, _ = self._play(seed)
            for p in g.players:
                for m in p.melds:
                    kinds.add(m.kind)
        self.assertIn('pung', kinds)
        self.assertIn('kong_direct', kinds)
        self.assertIn('kong_an', kinds)
        self.assertIn('kong_add', kinds)

    def test_liuju_rate_reasonable(self):
        """修好碰牌后流局率应明显低于 50%（修复前 53.5%）。"""
        liuju = 0
        n = 40
        for seed in range(n):
            g, _, _ = self._play(seed, 'normal')
            liuju += 1 if g.is_liuju() else 0
        self.assertLess(liuju / n, 0.5, f'流局率 {liuju}/{n} 偏高')


if __name__ == '__main__':
    unittest.main()
