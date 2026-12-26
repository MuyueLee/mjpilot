"""流局退杠分：口径是「没胡牌**且**没上听」，不是「没胡牌」（v0.6.1）。"""
import unittest

from mjpilot.core.score import refund_kong, settle
from dataclasses import replace
from mjpilot.core.state import Game as _Game
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.core.tiles import tid


def Game(*args, **kwargs):
    kwargs.setdefault('rules', replace(DEFAULT_RULES, allow_pinghu=True))
    return _Game(*args, **kwargs)


def _one_kong(actor=0, payers=None, kind='kong_add'):
    unit = 1 if kind == 'kong_add' else 2
    payers = payers if payers is not None else {1: unit, 2: unit, 3: unit}
    return [{'kind': kind, 'actor': actor, 'payers': dict(payers)}]


class TestRefundOnlyForNoCall(unittest.TestCase):
    def test_listener_keeps_kong_income(self):
        """听牌但没胡（荒庄）：杠分保留。"""
        d = settle(winners=[], players=[0, 1, 2, 3], kong_log=_one_kong(),
                   callers={0: 1}, no_call=[1, 2, 3])
        self.assertGreater(d.get(0, 0), 0, '听牌者不该被退杠')

    def test_no_call_player_refunds_kong(self):
        """没胡且没上听：杠分原路退回（净额为 0，不是 +3）。"""
        d = settle(winners=[], players=[0, 1, 2, 3], kong_log=_one_kong(),
                   callers={1: 1}, no_call=[0, 2, 3])
        # 0 = 收 3 退 3（杠净额 0）再付查叫 2^1=2 → -2
        self.assertEqual(d.get(0, 0), -2, '无叫者：杠分退回后还要付查叫')
        # 1 = 付杠 1 + 退杠 1 + 三家无叫 × 2 的查叫赔付
        self.assertEqual(d.get(1, 0), 6)

    def test_all_silent_still_refunds(self):
        """全场都没听（callers 为空）时也必须退杠分：开杠者净额回到 0。"""
        d = settle(winners=[], players=[0, 1, 2, 3], kong_log=_one_kong(),
                   callers={}, no_call=[0, 1, 2, 3])
        for seat in (0, 1, 2, 3):
            self.assertEqual(d.get(seat, 0), 0, f'座位 {seat} 应回到零和')

    def test_all_silent_without_refund_would_be_wrong(self):
        """反证：若把 no_call 当空（没人无叫），开杠者就会白拿 3 分。"""
        d = settle(winners=[], players=[0, 1, 2, 3], kong_log=_one_kong(),
                   callers={}, no_call=[])
        self.assertEqual(d.get(0, 0), 3)

    def test_no_refund_when_check_call_off(self):
        from mjpilot.core.rules import DEFAULT_RULES
        from dataclasses import replace
        rules = replace(DEFAULT_RULES, check_call=0)
        d = settle(winners=[], players=[0, 1, 2, 3], kong_log=_one_kong(),
                   callers={}, no_call=[0, 1, 2, 3], rules=rules)
        self.assertEqual(d.get(0, 0), 3, '查叫规则关闭时不退税')


class TestTenpaiWithExtraTile(unittest.TestCase):
    """流局时手里挂着刚摸的那张，也必须判得出「已上听」。"""

    def _game(self, hand_tiles, melds=()):
        g = Game(seed=1)
        p = g.players[0]
        p.missing = 2                     # 缺万
        p.hand = [0] * 27
        for t in hand_tiles:
            p.hand[t] += 1
        p.melds = list(melds)
        return g

    def test_fourteen_tile_hand_is_tenpai(self):
        h = [tid(1, r) for r in range(1, 10)]      # 筒 123456789
        h += [tid(0, 5), tid(0, 5), tid(0, 6), tid(0, 7), tid(0, 8)]
        self.assertEqual(len(h), 14)
        g = self._game(h)
        self.assertIsNotNone(g.max_theory_fan(0), '打掉一张后能听，就应算上听')

    def test_thirteen_tile_hand_is_tenpai(self):
        h = [tid(1, r) for r in range(1, 10)]
        h += [tid(0, 5), tid(0, 5), tid(0, 6), tid(0, 7)]
        g = self._game(h)
        self.assertIsNotNone(g.max_theory_fan(0))

    def test_not_tenpai_still_none(self):
        h = [tid(1, 1), tid(1, 4), tid(1, 7), tid(1, 2), tid(1, 5),
             tid(0, 1), tid(0, 4), tid(0, 9), tid(0, 2), tid(0, 6)]
        g = self._game(h)
        self.assertIsNone(g.max_theory_fan(0))

    def test_kong_supplement_hand_is_tenpai(self):
        """杠后补牌后手里多一张（基准 13-4=9 张）也要判出来。"""
        from mjpilot.core.state import Meld
        melds = [Meld('kong_add', tid(1, 9), None)]
        h = [tid(1, r) for r in range(1, 9)]          # 筒 12345678 = 8 张
        h += [tid(0, 5), tid(0, 5)]                   # 条 55
        self.assertEqual(len(h) + 4, 14)
        g = self._game(h, melds)
        self.assertIsNotNone(g.max_theory_fan(0))

    def test_check_call_classifies_listener_as_caller(self):
        h = [tid(1, r) for r in range(1, 10)]
        h += [tid(0, 5), tid(0, 5), tid(0, 6), tid(0, 7)]
        g = self._game(h)
        g.over = True
        g.win_log = []
        callers, no_call = g.check_call()
        self.assertIn(0, callers)
        self.assertNotIn(0, no_call)


class TestGameLevelFlow(unittest.TestCase):
    """Game 级：流局时「听牌者」与「无叫者」的杠分处理必须分开。"""

    def _liuju_game(self, listener_hand):
        g = Game(seed=3)
        for seat in range(4):
            p = g.players[seat]
            p.missing = seat % 3
            p.hand = [0] * 27
        # 座位 0：开杠且（听/不听由 listener_hand 决定）
        p0 = g.players[0]
        p0.missing = 2                                    # 缺万
        for t in listener_hand:
            p0.hand[t] += 1
        g.kong_log = [{'kind': 'kong_add', 'actor': 0, 'tile': tid(1, 9),
                       'payers': {1: 1, 2: 1, 3: 1}}]
        # 座位 1 听牌（保证 callers 非空）
        p1 = g.players[1]
        p1.missing = 2
        for t in [tid(1, r) for r in range(1, 10)] + [tid(0, 5)] * 2 \
                + [tid(0, 6), tid(0, 7)]:
            p1.hand[t] += 1
        # 座位 2、3 不听
        for seat in (2, 3):
            g.players[seat].missing = 2
            for t in (tid(1, 1), tid(1, 5)):
                g.players[seat].hand[t] += 1
        g.win_log = []
        g.over = True
        return g

    def test_listener_kong_not_refunded(self):
        h = [tid(1, r) for r in range(1, 10)] + [tid(0, 5), tid(0, 5)] \
            + [tid(0, 6), tid(0, 7), tid(0, 8)]        # 14 张：挂着刚摸的 8T
        g = self._liuju_game(h)
        self.assertTrue(g.is_liuju())
        callers, no_call = g.check_call()
        self.assertIn(0, callers, '打掉一张就能听的，必须算上听')
        self.assertNotIn(0, no_call)
        delta = g.settle()
        self.assertGreaterEqual(delta[0], 3, '听牌的杠分不该退（3 家各付 1），另加查叫收入')

    def test_deaf_kong_refunded(self):
        h = [tid(1, 1), tid(1, 4), tid(1, 7), tid(0, 1), tid(0, 4),
             tid(0, 9), tid(1, 2), tid(1, 5)]
        g = self._liuju_game(h)
        callers, no_call = g.check_call()
        self.assertIn(0, no_call, '真不听的人仍要判为无叫')
        delta = g.settle()
        self.assertEqual(delta[0], -1, '无叫：杠分退回后只付 1 番查叫')


class TestSettleUsesListeners(unittest.TestCase):
    def test_full_game_flow_only_refunds_no_call(self):
        """端到端：听牌者与无叫者的杠分处理不同。"""
        kong = _one_kong(actor=0)
        heard = settle(winners=[], players=[0, 1, 2, 3], kong_log=kong,
                       callers={0: 2}, no_call=[1, 2, 3])
        deaf = settle(winners=[], players=[0, 1, 2, 3], kong_log=kong,
                      callers={1: 2}, no_call=[0, 2, 3])
        self.assertGreater(heard[0], deaf[0])


if __name__ == '__main__':
    unittest.main()
