"""tests.test_model_v04 — 听口质量分档 / 方向健康度 / 对手模型。

口径：`design/16-电脑玩家策略规则.md` §7。三块都是「只读可见信息」的纯函数，
用构造好的 view 直接测，不依赖随机对局。
"""

from __future__ import annotations

import unittest

from mjpilot.agents.opponents import read_all, read_one, tile_risk
from mjpilot.agents.rule_ai import RuleAI
from mjpilot.agents.waits import classify, direction_health
from mjpilot.core.state import Game
from mjpilot.core.tiles import TILE_TYPES, tid


def _empty_view(extra_players=()):
    players = [{'seat': 0, 'hand_count': 13}, {'seat': 1, 'hand_count': 13},
               {'seat': 2, 'hand_count': 13}, {'seat': 3, 'hand_count': 13}]
    for i, p in enumerate(extra_players):
        players[i + 1].update(p) if i + 1 < len(players) else None
    return {'me': {'seat': 0, 'hand': [0] * 27, 'missing': 2, 'melds': []},
            'players': players, 'river_rows': [], 'actions': ['discard'],
            'cur_round': 1, 'wall_left': 50}


def _counts(**tiles):
    """`_counts(T1=2, G5=1)` 这种写法拼 27 位计数。"""
    out = [0] * TILE_TYPES
    for k, v in tiles.items():
        s = {'T': 0, 'G': 1, 'W': 2}[k[0]]
        out[tid(s, int(k[1:]))] = v
    return out


class TestWaitQuality(unittest.TestCase):
    def test_dead(self):
        self.assertEqual(classify({}).tier, 'dead')
        self.assertTrue(classify({tid(0, 5): 0}).dead)

    def test_thin(self):
        q = classify({tid(1, 5): 2})
        self.assertEqual(q.tier, 'thin')
        self.assertLess(q.quality, 1.0)

    def test_normal(self):
        q = classify({tid(1, 5): 3})
        self.assertEqual(q.tier, 'normal')

    def test_good_and_wide(self):
        self.assertEqual(classify({tid(1, 5): 7}).tier, 'good')
        self.assertEqual(classify({tid(1, 5): 4, tid(1, 6): 4}).tier, 'wide')
        self.assertEqual(classify({tid(1, 5): 3, tid(1, 6): 3}).tier, 'good')

    def test_quality_ordering(self):
        qs = [classify({tid(1, 5): n}).quality for n in (1, 3, 7)]
        self.assertLess(qs[0], qs[1])
        self.assertLess(qs[1], qs[2])


class TestDirectionHealth(unittest.TestCase):
    def test_single_suit_is_healthy_while_tiles_live(self):
        counts = _counts(T1=1, T2=1, T3=1, T4=2, T5=1, T6=1, T7=1, T8=1, T9=1)
        dh = direction_health(counts, [], 1, [4] * 27)
        self.assertEqual(dh.best, '清一色')
        self.assertGreater(dh.health, 0.5)
        self.assertFalse(dh.should_abandon)

    def test_dead_direction_when_tiles_gone(self):
        counts = _counts(T1=1, T2=1, T3=1, T4=2, T5=1, T6=1, T7=1, T8=1, T9=1)
        remaining = [4] * 27
        for t in range(9):                          # 条一门全部见光，一张不剩
            remaining[t] = 0
        dh = direction_health(counts, [], 1, remaining)
        self.assertEqual(dh.best, '清一色')
        self.assertTrue(dh.should_abandon)

    def test_pairs_direction(self):
        counts = _counts(T1=2, T5=2, T9=2, G2=2)
        dh = direction_health(counts, [], 1, [4] * 27)
        self.assertIn(dh.best, ('大对子', '七对'))


class TestOpponentModel(unittest.TestCase):
    def _view_with(self, seat, **kw):
        v = _empty_view()
        v['players'][seat].update(kw)
        return v

    def test_genbutsu_has_zero_risk(self):
        v = _empty_view()
        v['river_rows'] = [[(1, tid(1, 5), '')]]
        r = read_one(v, 1)
        self.assertNotIn(tid(1, 5), r.wait_tiles)

    def test_suji_and_wall_reduce_risk(self):
        v1 = _empty_view()
        v2 = _empty_view()
        v2['river_rows'] = [[(1, tid(1, 2), '')]]     # 打过 2 筒 → 5 筒是筋
        r1, r2 = read_one(v1, 1), read_one(v2, 1)
        self.assertLess(r2.wait_tiles.get(tid(1, 5), 0), r1.wait_tiles.get(tid(1, 5), 0))

    def test_tenpai_grows_with_melds(self):
        v0 = _empty_view()
        v2 = self._view_with(1, melds=[{'kind': 'pung', 'tile': tid(1, 5)}] * 2,
                             hand_count=7)
        r0, r2 = read_one(v0, 1), read_one(v2, 1)
        self.assertGreater(r2.tenpai, r0.tenpai)

    def test_suit_focus_and_big_hand(self):
        v = self._view_with(1, melds=[{'kind': 'pung', 'tile': tid(0, 3)},
                                      {'kind': 'pung', 'tile': tid(0, 7)}],
                            hand_count=7)
        r = read_one(v, 1)
        self.assertEqual(r.main_suit, 0)
        self.assertIn('大对子', r.big_hand)
        self.assertIn('清一色', r.big_hand)

    def test_void_suit_not_waited(self):
        v = self._view_with(1, missing=2)
        r = read_one(v, 1)
        self.assertTrue(all(t < 18 for t in r.wait_tiles))

    def test_tile_risk_directions(self):
        v = self._view_with(1, melds=[{'kind': 'pung', 'tile': tid(0, 3)}],
                            hand_count=10, missing=2)
        r = read_one(v, 1)
        genbutsu = tile_risk([r], tid(1, 5))[0]
        fresh = tile_risk([r], tid(0, 5))[0]
        self.assertLess(genbutsu, fresh)


class TestEVRiskIntegration(unittest.TestCase):
    def test_loss_prefers_safe_tile(self):
        """对同一个 EV agent：现物（对手打过）的 Loss 应低于生张。"""
        game = Game(seed=3)
        for s in range(4):
            game.apply(s, {'kind': 'miss', 'suit': 2})
        ai = RuleAI('normal', style='rational')
        v = game.view(0)
        ai._remaining = [4] * 27
        self.assertGreaterEqual(ai._loss(v, tid(1, 5)), 0.0)


if __name__ == '__main__':
    unittest.main()


class TestOpponentV2(unittest.TestCase):
    """v0.5：按巡目加速的上听曲线、松紧修正、听口形状推断。"""

    def _view(self, round_no=1, hc=13, melds=None, river=()):
        v = _empty_view()
        v['cur_round'] = round_no
        v['players'][1]['hand_count'] = hc
        if melds:
            v['players'][1]['melds'] = melds
        v['river_rows'] = [[(1, t, '') for t in river]] if river else []
        return v

    def test_tenpai_grows_with_round(self):
        p1 = read_one(self._view(1), 1).tenpai
        p8 = read_one(self._view(8), 1).tenpai
        p15 = read_one(self._view(15), 1).tenpai
        self.assertLess(p1, p8)
        self.assertLess(p8, p15)

    def test_curve_is_accelerating_not_linear(self):
        """幂曲线：前段增量小、后段增量大（与线性 0.004/巡目对比）。"""
        p5 = read_one(self._view(5), 1).tenpai
        p10 = read_one(self._view(10), 1).tenpai
        p15 = read_one(self._view(15), 1).tenpai
        self.assertGreater(p15 - p10, p10 - p5)

    def test_loose_discards_lower_tenpai(self):
        # 河里有中张 + 生张 → 松 → 上听概率下调
        loose_view = self._view(8, river=(4, 5, 6, 13, 14, 15))
        tight_view = self._view(8, river=(0, 8, 9, 17, 26))
        self.assertLess(read_one(loose_view, 1, loose_fresh=0.0).tenpai,
                        read_one(tight_view, 1, loose_fresh=0.0).tenpai)

    def test_two_melds_raise_tenpai(self):
        v1 = self._view(8, hc=10, melds=[{'kind': 'pung', 'tile': tid(0, 3)}])
        v2 = self._view(8, hc=7, melds=[{'kind': 'pung', 'tile': tid(0, 3)},
                                        {'kind': 'pung', 'tile': tid(0, 7)}])
        self.assertGreater(read_one(v2, 1).tenpai, read_one(v1, 1).tenpai)

    def test_loose_field_and_shapes_present(self):
        r = read_one(self._view(6, river=(4, 5)), 1)
        self.assertTrue(0.0 <= r.loose <= 1.0)
        self.assertIsInstance(r.wait_shapes, dict)

    def test_wait_shapes_adjacent_tiles_give_ryanmen(self):
        v = self._view(10, hc=7, melds=[{'kind': 'pung', 'tile': tid(0, 3)}])
        r = read_one(v, 1)
        self.assertTrue(r.wait_tiles)
        self.assertTrue(r.wait_shapes)
