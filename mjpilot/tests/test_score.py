"""core.score 单测：对齐 design/12 的杠分与结算、流局、诈胡条目。"""
import unittest

from mjpilot.core.errors import Err
from mjpilot.core.rules import DEFAULT_RULES, Rules
from mjpilot.core.score import (
    pay_kong,
    pay_win,
    refund_kong,
    settle,
    settle_check_call,
    settle_pig,
    transfer_kong,
    validate_zero_sum,
)


def assert_zero(test: unittest.TestCase, delta: dict[int, int]) -> None:
    test.assertEqual(sum(delta.values()), 0, delta)
    test.assertTrue(validate_zero_sum(delta), delta)


class PayWinTest(unittest.TestCase):
    def test_point_win_is_capped_3(self):
        self.assertEqual(pay_win(0, 9, False, [3], DEFAULT_RULES), {0: 8, 3: -8})

    def test_selfdraw_adds_1_not_multiplied(self):
        # 1 番自摸：2^1 + 1 = 3/家，而不是 (2+1) 再乘家数
        self.assertEqual(pay_win(0, 1, True, [1, 2], DEFAULT_RULES), {0: 6, 1: -3, 2: -3})

    def test_selfdraw_capped_still_adds_1(self):
        self.assertEqual(pay_win(0, 9, True, [1, 2, 3], DEFAULT_RULES),
                         {0: 27, 1: -9, 2: -9, 3: -9})

    def test_selfdraw_bonus_not_capped(self):
        rules = Rules(cap_fan=0, selfdraw_bonus=1)
        self.assertEqual(pay_win(0, 0, True, [1], rules), {0: 2, 1: -2})

    def test_negative_fan_is_zero(self):
        self.assertEqual(pay_win(0, -2, False, [1], DEFAULT_RULES), {0: 1, 1: -1})

    def test_duplicate_and_winner_payers_deduped(self):
        self.assertEqual(pay_win(0, 0, False, [1, 1, 0], DEFAULT_RULES), {0: 1, 1: -1})

    def test_no_payer(self):
        self.assertEqual(pay_win(0, 5, True, [], DEFAULT_RULES), {})

    def test_pay_win_zero_sum(self):
        for fan in range(0, 7):
            for selfdraw in (False, True):
                assert_zero(self, pay_win(2, fan, selfdraw, [0, 1, 3], DEFAULT_RULES))


class PayKongTest(unittest.TestCase):
    def test_kong_an_two_each(self):
        self.assertEqual(pay_kong('kong_an', 0, [0, 1, 2, 3], DEFAULT_RULES),
                         {0: 6, 1: -2, 2: -2, 3: -2})

    def test_kong_add_one_each(self):
        self.assertEqual(pay_kong('kong_add', 1, [0, 1, 2, 3], DEFAULT_RULES),
                         {1: 3, 0: -1, 2: -1, 3: -1})

    def test_kong_direct_two_from_discarder(self):
        self.assertEqual(pay_kong('kong_direct', 1, [2], DEFAULT_RULES), {1: 2, 2: -2})

    def test_kong_direct_actor_first_in_alive(self):
        self.assertEqual(pay_kong('kong_direct', 1, [1, 2, 3], DEFAULT_RULES), {1: 2, 2: -2})

    def test_kong_actor_not_charged(self):
        self.assertEqual(pay_kong('kong_an', 3, [3], DEFAULT_RULES), {})

    def test_kong_duplicate_seats(self):
        self.assertEqual(pay_kong('kong_an', 0, [1, 1, 2], DEFAULT_RULES), {0: 4, 1: -2, 2: -2})

    def test_kong_unknown_kind(self):
        with self.assertRaises(Err):
            pay_kong('kong_fake', 0, [1], DEFAULT_RULES)

    def test_kong_zero_sum(self):
        for kind in ('kong_an', 'kong_add', 'kong_direct'):
            assert_zero(self, pay_kong(kind, 2, [0, 1, 3], DEFAULT_RULES))


class PigTest(unittest.TestCase):
    def test_pig_pays_8_each(self):
        self.assertEqual(settle_pig(3, [0, 1, 2, 3], DEFAULT_RULES),
                         {3: -24, 0: 8, 1: 8, 2: 8})

    def test_pig_pays_won_players_too(self):
        self.assertEqual(settle_pig(3, [0, 1], DEFAULT_RULES), {3: -16, 0: 8, 1: 8})

    def test_pig_not_charged_twice(self):
        self.assertEqual(settle_pig(1, [0, 1, 2], DEFAULT_RULES), {1: -16, 0: 8, 2: 8})

    def test_pig_points_configurable(self):
        self.assertEqual(settle_pig(0, [1], Rules(pig_points=5)), {0: -5, 1: 5})

    def test_pig_zero_sum(self):
        assert_zero(self, settle_pig(0, [0, 1, 2, 3], DEFAULT_RULES))


class CheckCallTest(unittest.TestCase):
    def test_check_call_theory_max_capped(self):
        self.assertEqual(settle_check_call({0: 5}, [2, 3], DEFAULT_RULES),
                         {0: 16, 2: -8, 3: -8})

    def test_check_call_each_listener_paid(self):
        self.assertEqual(settle_check_call({0: 1, 1: 2}, [3], DEFAULT_RULES),
                         {0: 2, 1: 4, 3: -6})

    def test_check_call_zero_fan_is_one(self):
        self.assertEqual(settle_check_call({0: 0}, [1], DEFAULT_RULES), {0: 1, 1: -1})

    def test_check_call_no_payers(self):
        self.assertEqual(settle_check_call({0: 2}, [], DEFAULT_RULES), {})

    def test_check_call_zero_sum(self):
        assert_zero(self, settle_check_call({0: 0, 1: 2, 2: 9}, [3], DEFAULT_RULES))


class KongRefundTest(unittest.TestCase):
    def test_kong_refund_when_not_ready(self):
        log = [{'kind': 'kong_an', 'actor': 0, 'payers': {1: 2, 2: 2, 3: 2}}]
        self.assertEqual(refund_kong(log, [0], DEFAULT_RULES), {0: -6, 1: 2, 2: 2, 3: 2})

    def test_kong_refund_only_listed_player(self):
        log = [{'kind': 'kong_add', 'actor': 0, 'payers': {1: 1}},
               {'kind': 'kong_add', 'actor': 2, 'payers': {1: 1}}]
        self.assertEqual(refund_kong(log, [2], DEFAULT_RULES), {2: -1, 1: 1})

    def test_transferred_kong_not_refunded(self):
        log = [{'kind': 'kong_an', 'actor': 0, 'payers': {1: 2}, 'transfer': True}]
        self.assertEqual(refund_kong(log, [0], DEFAULT_RULES), {})

    def test_kong_refund_zero_sum(self):
        log = [{'kind': 'kong_an', 'actor': 0, 'payers': {1: 2, 2: 2}}]
        assert_zero(self, refund_kong(log, [0], DEFAULT_RULES))


class KongTransferTest(unittest.TestCase):
    def test_kong_transfer_on_kong_ron(self):
        log = [{'kind': 'kong_an', 'actor': 1, 'payers': {0: 2, 2: 2}, 'transfer': True}]
        self.assertEqual(transfer_kong(log, 3, [3], DEFAULT_RULES), {1: -4, 3: 4})

    def test_multi_ron_kong_split(self):
        log = [{'kind': 'kong_an', 'actor': 1, 'payers': {0: 3, 2: 3, 3: 3}, 'transfer': True}]
        delta = transfer_kong(log, 2, [2, 3], DEFAULT_RULES)
        self.assertEqual(delta, {1: -9, 2: 5, 3: 4})
        assert_zero(self, delta)

    def test_transfer_without_flag_uses_records(self):
        log = [{'kind': 'kong_direct', 'actor': 1, 'payers': {2: 2}}]
        self.assertEqual(transfer_kong(log, 3, [3], DEFAULT_RULES), {1: -2, 3: 2})

    def test_transfer_winner_fallback(self):
        log = [{'kind': 'kong_add', 'actor': 0, 'payers': {1: 1}}]
        self.assertEqual(transfer_kong(log, 2, [], DEFAULT_RULES), {0: -1, 2: 1})

    def test_explicit_recipients_only(self):
        """整局有多家胡牌时，杠上炮只转给这张弃牌的胡牌者。"""
        log = [{'kind': 'kong_direct', 'actor': 0, 'payers': {2: 2},
                'transfer': True, 'to': [2]}]
        delta = transfer_kong(log, 1, [1, 2, 3], DEFAULT_RULES)
        self.assertEqual(delta, {0: -2, 2: 2})
        assert_zero(self, delta)


class SettleTest(unittest.TestCase):
    def test_settle_zero_sum(self):
        delta = settle(
            winners=[{'seat': 0, 'fan': 1, 'selfdraw': False}],
            payers=[3],
            players=[0, 1, 2, 3],
            kong_log=[
                {'kind': 'kong_an', 'actor': 1, 'payers': {0: 2, 2: 2, 3: 2}},
                {'kind': 'kong_add', 'actor': 2, 'payers': {0: 1}},
            ],
            pig=2,
            callers={0: 1},
            no_call=[1],
            false_win=[{'seat': 1, 'fans': {3: 0}}],
        )
        assert_zero(self, delta)

    def test_settle_cap_only_fan_not_bonus(self):
        delta = settle(winners=[{'seat': 0, 'fan': 99, 'selfdraw': True}],
                       players=[0, 1, 2, 3])
        self.assertEqual(delta, {0: 27, 1: -9, 2: -9, 3: -9})

    def test_multi_ron_all_paid(self):
        delta = settle(winners=[{'seat': 0, 'fan': 2}, {'seat': 1, 'fan': 1}],
                       payers=[3], players=[0, 1, 2, 3])
        self.assertEqual(delta, {0: 4, 1: 2, 3: -6})

    def test_settle_multi_ron_each_paid(self):
        delta = settle(winners=[{'seat': 0, 'fan': 1}, {'seat': 2, 'fan': 1}],
                       payers=[3], players=[0, 1, 2, 3])
        self.assertEqual(delta, {0: 2, 2: 2, 3: -4})

    def test_settle_no_winners_all_zero(self):
        self.assertEqual(settle(winners=[], players=[0, 1, 2, 3]), {})

    def test_won_player_not_charged_later_selfdraw(self):
        # 0 先自摸胡，1 再自摸：1 只向 2、3 收，0 不再付
        delta = settle(winners=[{'seat': 0, 'fan': 0, 'selfdraw': True},
                                {'seat': 1, 'fan': 0, 'selfdraw': True}],
                       players=[0, 1, 2, 3])
        # 0 先自摸收 2×3；1 先付 0 两分，再由 2、3 各付两分，净收 2
        self.assertEqual(delta, {0: 6, 1: 2, 2: -4, 3: -4})
        self.assertEqual(delta.get(0), 6)

    def test_won_player_not_charged_later_kong(self):
        delta = settle(winners=[{'seat': 0, 'fan': 1}], payers=[3],
                       players=[0, 1, 2, 3],
                       kong_log=[{'kind': 'kong_an', 'actor': 1}])
        self.assertEqual(delta.get(0), 2)  # 只有胡牌分，没有后续杠分
        self.assertEqual(delta, {0: 2, 1: 4, 2: -2, 3: -4})

    def test_pig_excluded_from_check_and_refunds_kong(self):
        delta = settle(
            winners=[{'seat': 0, 'fan': 1}], payers=[2],
            players=[0, 1, 2, 3], pig=3,
            kong_log=[{'kind': 'kong_an', 'actor': 3, 'payers': {0: 2, 1: 2, 2: 2}}],
            callers={0: 1}, no_call=[2, 3],
        )
        # 花猪 3：赔 24；杠收入 6 到账后退回；不参与查叫
        self.assertEqual(delta[3], -24)
        assert_zero(self, delta)

    def test_pig_excluded_from_check(self):
        delta = settle(players=[0, 1, 2, 3], pig=3, callers={0: 1}, no_call=[1, 3])
        # 3 只赔 8×3，不因无叫再赔查叫
        self.assertEqual(delta[3], -24)
        self.assertEqual(delta[1], 6)  # 1 赔查叫 2
        assert_zero(self, delta)

    def test_check_order_pig_then_call(self):
        delta = settle(players=[0, 1, 2, 3], pig=3, callers={0: 1}, no_call=[1, 3])
        # 花猪 3 赔 8×3；1 是无叫者，赔查叫 2 给 0；3 是花猪，不赔查叫
        self.assertEqual(delta, {3: -24, 0: 10, 1: 6, 2: 8})
        assert_zero(self, delta)

    def test_false_win_pays_alive_only(self):
        delta = settle(winners=[{'seat': 0, 'fan': 1}], payers=[2],
                       players=[0, 1, 2, 3],
                       false_win=[{'seat': 3, 'fans': {1: 0}}])
        self.assertEqual(delta[3], -9)  # 1 番 0 -> 1 分，2 按默认封顶 8 分
        self.assertEqual(delta[0], 2)  # 已胡者 0 不收诈胡
        self.assertEqual(delta[1], 1)
        assert_zero(self, delta)

    def test_false_win_pays_alive(self):
        delta = settle(winners=[], players=[0, 1, 2], false_win=[1])
        self.assertEqual(delta, {1: -16, 0: 8, 2: 8})

    def test_false_win_default_is_capped(self):
        delta = settle(winners=[], players=[0, 1, 2], false_win=[1])
        self.assertEqual(delta, {1: -16, 0: 8, 2: 8})

    def test_false_win_single_dict(self):
        delta = settle(players=[0, 1, 2], false_win={'seat': 1, 'fans': {0: 1}})
        self.assertEqual(delta, {1: -10, 0: 2, 2: 8})
        assert_zero(self, delta)

    def test_false_win_uniform_fan(self):
        delta = settle(players=[0, 1, 2], false_win={'seat': 1, 'fans': 2})
        self.assertEqual(delta, {1: -8, 0: 4, 2: 4})
        assert_zero(self, delta)

    def test_pig_seat_str_direct(self):
        self.assertEqual(settle_pig('3', [0, 3], DEFAULT_RULES), {3: -8, 0: 8})

    def test_wrong_count_pays_alive(self):
        delta = settle(winners=[], players=[0, 1, 2, 3], wrong_count=[2])
        self.assertEqual(delta[2], -24)
        assert_zero(self, delta)

    def test_settle_transfer_kong_on_ron(self):
        delta = settle(winners=[{'seat': 3, 'fan': 1}], payers=[0],
                       players=[0, 1, 2, 3],
                       kong_log=[{'kind': 'kong_an', 'actor': 1,
                                  'payers': {0: 2, 2: 2}, 'transfer': True}])
        self.assertEqual(delta.get(1, 0), 0)  # 该杠收入 4 到账后全额转出
        self.assertEqual(delta[3], 6)  # 胡牌 2 + 转移 4
        assert_zero(self, delta)

    def test_settle_selfdraw_bonus_uncapped(self):
        delta = settle(winners=[{'seat': 0, 'fan': 0, 'selfdraw': True}],
                       players=[0, 1, 2, 3], rules=Rules(cap_fan=0))
        self.assertEqual(delta, {0: 6, 1: -2, 2: -2, 3: -2})

    def test_pig_seat_as_string(self):
        self.assertEqual(settle(players=[0, 1, 2, 3], pig='3'),
                         settle(players=[0, 1, 2, 3], pig=3))

    def test_kong_record_payers_include_actor(self):
        delta = settle(players=[0, 1, 2, 3],
                       kong_log=[{'kind': 'kong_add', 'actor': 1, 'payers': {1: 1}}])
        self.assertEqual(delta, {})

    def test_settle_players_from_dicts(self):
        players = [{'seat': 0}, {'seat': 1}, {'seat': 2}, {'seat': 3}]
        delta = settle(winners=[{'seat': 0, 'fan': 1}], payers=[1], players=players)
        self.assertEqual(delta, {0: 2, 1: -2})


class ZeroSumTest(unittest.TestCase):
    def test_validate_zero_sum(self):
        self.assertTrue(validate_zero_sum({}))
        self.assertTrue(validate_zero_sum({0: 8, 1: -8}))
        self.assertFalse(validate_zero_sum({0: 8, 1: -7}))
        self.assertFalse(validate_zero_sum({0: 1, 1: 'x'}))


if __name__ == '__main__':
    unittest.main()
