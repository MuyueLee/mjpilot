"""core.hu 单测：覆盖 design/12-测试清单.md 的张数/定缺、胡牌、番与封顶、听口。

口径依据 design/02-规则内核.md §3-§6、design/11 §core.hu、rules_v7.md §1.9 §3.3 §3.4 §6.1。
"""
import unittest
from dataclasses import dataclass

from mjpilot.core.hu import (
    CAP_FAN,
    HuResult,
    analyze_hu,
    size_check,
    void_check,
    waiting,
)

TILE_TYPES = 27
TIAO, TONG, WAN = 0, 1, 2
SUFFIX = {"ti": TIAO, "to": TONG, "w": WAN}


@dataclass
class Meld:
    """固定搭：只需要 .kind 与 .tile。"""

    kind: str
    tile: int


def tid(s, r):
    return s * 9 + r - 1


def hand(text):
    out = [0] * TILE_TYPES
    for tok in text.split():
        sfx = tok[-2:] if tok[-2:] in ("ti", "to") else tok[-1]
        out[tid(SUFFIX[sfx], int(tok[: -len(sfx)]))] += 1
    return out


def pung(s, r):
    return Meld("pung", tid(s, r))


def kong(kind, s, r):
    return Meld(kind, tid(s, r))


def kong_an(s, r):
    return Meld("kong_an", tid(s, r))


def kong_add(s, r):
    return Meld("kong_add", tid(s, r))


def kong_direct(s, r):
    return Meld("kong_direct", tid(s, r))


FLAT = "1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to 1to 5to 5to"
"""定缺万的一手标准平胡：三顺 + 一刻 + 一将。"""


def pay(capped, selfdraw, payers=1):
    """结算桩：2^n + 自摸 1（§3.5，自摸是加法不是乘法）。"""
    return (2**capped + (1 if selfdraw else 0)) * payers


class SizeVoidTest(unittest.TestCase):
    def test_size_14_no_meld_ok(self):
        self.assertEqual(size_check(hand(FLAT), []), "")

    def test_size_11_one_pung_ok(self):
        h = hand("1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to")
        self.assertEqual(size_check(h, [pung(TIAO, 5)]), "")

    def test_size_11_kong_ok(self):
        h = hand("1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 1to 1to 1to")
        self.assertEqual(size_check(h, [kong_an(TIAO, 9)]), "")

    def test_size_15(self):
        h = hand(FLAT + " 5to")
        self.assertNotEqual(size_check(h, []), "")
        r = analyze_hu(h, [], WAN)
        self.assertFalse(r.ok)
        self.assertIn("14", r.err)

    def test_size_11_no_meld(self):
        h = hand("1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to")
        self.assertNotEqual(size_check(h, []), "")

    def test_size_12_one_pung(self):
        h = hand("1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to 1to")
        self.assertNotEqual(size_check(h, [pung(TIAO, 5)]), "")

    def test_size_5_melds(self):
        h = hand("1ti 1ti")
        melds = [pung(TIAO, n) for n in range(1, 5)] + [pung(TONG, 1)]
        self.assertIn("超过 4", size_check(h, melds))

    def test_size_bad_kind(self):
        h = hand("1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to")
        self.assertNotEqual(size_check(h, [Meld("chow", tid(TIAO, 5))]), "")

    def test_void_in_hand(self):
        h = hand(FLAT)
        h[tid(WAN, 3)] += 1  # 15 张，但先看定缺
        self.assertIn("定缺", void_check(h, [], WAN))
        self.assertIn("定缺", analyze_hu(h, [], WAN).err)

    def test_void_in_meld(self):
        h = hand("1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to")
        self.assertIn("定缺", void_check(h, [pung(WAN, 5)], WAN))
        self.assertIn("定缺", analyze_hu(h, [pung(WAN, 5)], WAN).err)

    def test_void_bad_value(self):
        self.assertIn("定缺", void_check(hand(FLAT), [], 3))

    def test_same_tile_over4(self):
        h = hand("1ti 1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to")
        self.assertIn("超过 4", size_check(h, [pung(TIAO, 1)]))

    def test_same_tile_kong_over4(self):
        h = hand("1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 1to 1to 1to")
        self.assertIn("超过 4", size_check(h, [kong_an(TIAO, 1)]))


class StandardShapeTest(unittest.TestCase):
    def test_standard_4m1p(self):
        r = analyze_hu(hand(FLAT), [], WAN)
        self.assertTrue(r.ok)
        self.assertEqual(r.types, ["平胡"])
        self.assertEqual(r.fan, 0)
        self.assertEqual(r.capped, 0)
        self.assertEqual(r.err, "")

    def test_4m_taatsu_no_pair(self):
        # 4 面子 + 5筒7筒 搭子，缺将
        h = hand("1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to 1to 5to 7to")
        r = analyze_hu(h, [], WAN)
        self.assertFalse(r.ok)
        self.assertEqual(r.types, [])
        self.assertEqual(r.err, "")

    def test_taatsu_needs_gap(self):
        # 12条 45筒 78筒 刻子 111条 + 将，仍是未胡（缺一搭）
        h = hand("1ti 1ti 1ti 2ti 3ti 4to 5to 7to 8to 1to 1to 1to 5to 5to")
        self.assertFalse(analyze_hu(h, [], WAN).ok)

    def test_new_tile_completes(self):
        h = hand("1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to 1to 5to")
        self.assertEqual(sum(h), 13)
        self.assertTrue(analyze_hu(h, [], WAN, new_tile=tid(TONG, 5)).ok)

    def test_new_tile_over4(self):
        h = hand("1ti 1ti 1ti 1ti 2ti 3ti 4ti 5ti 6ti 7ti 1to 1to 1to")
        r = analyze_hu(h, [], WAN, new_tile=tid(TIAO, 1))
        self.assertFalse(r.ok)
        self.assertIn("已 4 张", r.err)

    def test_new_tile_bad_id(self):
        self.assertIn("越界", analyze_hu(hand(FLAT), [], WAN, new_tile=27).err)

    def test_hand_wrong_len(self):
        self.assertIn("27", analyze_hu([0] * 26, [], WAN).err)

    def test_unknown_flag_ignored(self):
        r = analyze_hu(hand(FLAT), [], WAN, flags=("乱码",))
        self.assertEqual(r.fan, 0)

    def test_result_is_dataclass(self):
        self.assertIsInstance(analyze_hu(hand(FLAT), [], WAN), HuResult)


class SevenPairsTest(unittest.TestCase):
    def test_seven_pairs(self):
        r = analyze_hu(hand("1ti 1ti 2ti 2ti 3ti 3ti 4to 4to 5to 5to 6to 6to 9to 9to"), [], WAN)
        self.assertTrue(r.ok)
        self.assertEqual(r.types[0], "七对")
        self.assertIn("七对", r.types)
        self.assertEqual(r.fan, 2)
        self.assertEqual(r.capped, 2)

    def test_seven_pairs_odd_count_fails(self):
        h = hand("1ti 1ti 2ti 2ti 3ti 3ti 3ti 4to 4to 5to 5to 6to 6to 9to")
        self.assertFalse(analyze_hu(h, [], WAN).ok)

    def test_dragon_seven_pairs_quad_two_pairs(self):
        r = analyze_hu(hand("1ti 1ti 1ti 1ti 2ti 2ti 3ti 3ti 4to 4to 5to 5to 6to 6to"), [], WAN)
        self.assertTrue(r.ok)
        self.assertEqual(r.types[0], "龙七对")
        self.assertIn("龙七对", r.types)
        self.assertEqual(r.roots, 1)
        self.assertEqual(r.fan, 3)
        self.assertEqual(r.capped, 3)

    def test_double_dragon_capped(self):
        r = analyze_hu(hand("1ti 1ti 1ti 1ti 2ti 2ti 2ti 2ti 3ti 3ti 4to 4to 5to 5to"), [], WAN)
        self.assertTrue(r.ok)
        self.assertEqual(r.types[0], "龙七对")
        self.assertIn("龙七对", r.types)
        self.assertEqual(r.roots, 2)
        self.assertEqual(r.fan, 3)  # 3 番底 + 2 根不叠加也封顶 3
        self.assertEqual(r.capped, 3)

    def test_clear_seven_pairs(self):
        r = analyze_hu(hand("1w 1w 2w 2w 3w 3w 4w 4w 5w 5w 6w 6w 7w 7w"), [], TIAO)
        self.assertTrue(r.ok)
        self.assertEqual(r.types[0], "清七对")
        self.assertIn("清一色", r.types)
        self.assertEqual(r.capped, 3)

    def test_clear_dragon_seven_pairs(self):
        r = analyze_hu(hand("1w 1w 1w 1w 2w 2w 3w 3w 4w 4w 5w 5w 6w 6w"), [], TIAO)
        self.assertEqual(r.types[0], "清龙七对")
        self.assertEqual(r.capped, 3)

    def test_seven_pairs_needs_no_meld(self):
        # 有碰就不是七对，按标准型
        h = hand("1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to")
        r = analyze_hu(h, [pung(TIAO, 9)], WAN)
        self.assertNotIn("七对", r.types)
        self.assertTrue(r.ok)


class GoldenHookArhatTest(unittest.TestCase):
    def test_kong_four_pung_plus_pair_golden_hook(self):
        h = hand("5ti 5ti")
        melds = [pung(TIAO, 1), pung(TIAO, 2), pung(TIAO, 3), pung(TONG, 1)]
        r = analyze_hu(h, melds, WAN)
        self.assertTrue(r.ok)
        self.assertIn("金钩钓", r.types)
        self.assertNotIn("十八罗汉", r.types)
        self.assertEqual(r.types, ["金钩钓", "大对子"])
        self.assertEqual(r.fan, 2)  # 大对子 1 + 金钩钓 1
        self.assertEqual(r.capped, 2)

    def test_four_kong_no_pair_fails(self):
        h = hand("5ti 6ti")  # 4 杠后剩两张不同牌，凑不出将
        melds = [kong_an(TIAO, 1), kong("kong_add", TIAO, 2),
                 kong_direct(TONG, 3), kong_an(TONG, 9)]
        r = analyze_hu(h, melds, WAN)
        self.assertEqual(sum(h), 2)
        self.assertFalse(r.ok)
        self.assertNotIn("金钩钓", r.types)

    def test_eighteen_arhat_capped(self):
        h = hand("5ti 5ti")
        melds = [kong_an(TIAO, 1), kong_direct(TIAO, 2), kong_add(TIAO, 3), kong_an(TONG, 9)]
        r = analyze_hu(h, melds, WAN)
        self.assertTrue(r.ok)
        self.assertIn("十八罗汉", r.types)
        self.assertIn("金钩钓", r.types)
        self.assertEqual(r.roots, 4)
        self.assertEqual(r.fan, 4)
        self.assertEqual(r.capped, 3)
        self.assertEqual(CAP_FAN, 3)

    def test_three_kong_one_pung_not_arhat(self):
        h = hand("5ti 5ti")
        melds = [kong_an(TIAO, 1), kong_add(TIAO, 2), kong_direct(TIAO, 3), pung(TONG, 1)]
        r = analyze_hu(h, melds, WAN)
        self.assertIn("金钩钓", r.types)
        self.assertNotIn("十八罗汉", r.types)
        self.assertEqual(r.capped, 3)  # 大对子1 + 金钩1 + 根3 → 封顶


class FanRootCapTest(unittest.TestCase):
    def test_fan_ping_hu_zero(self):
        r = analyze_hu(hand(FLAT), [], WAN)
        self.assertEqual(r.fan, 0)
        self.assertEqual(r.capped, 0)
        self.assertEqual(r.types, ["平胡"])

    def test_fan_da_duizi_one(self):
        r = analyze_hu(hand("1ti 1ti 1ti 2ti 2ti 2ti 3ti 3ti 3ti 1to 1to 1to 5to 5to"), [], WAN)
        self.assertTrue(r.ok)
        self.assertEqual(r.types, ["大对子"])
        self.assertNotIn("平胡", r.types)
        self.assertEqual(r.fan, 1)
        self.assertEqual(r.capped, 1)

    def test_fan_qingyise_two(self):
        r = analyze_hu(hand("1w 2w 3w 4w 5w 6w 7w 8w 9w 2w 3w 4w 5w 5w"), [], TIAO)
        self.assertTrue(r.ok)
        self.assertEqual(r.types, ["清一色"])
        self.assertEqual(r.fan, 2)
        self.assertEqual(r.capped, 2)

    def test_fan_qing_da_dui_three(self):
        r = analyze_hu(hand("1w 1w 1w 2w 2w 2w 3w 3w 3w 4w 4w 4w 5w 5w"), [], TIAO)
        self.assertTrue(r.ok)
        self.assertEqual(r.types, ["清大对", "大对子", "清一色"])
        self.assertEqual(r.fan, 3)
        self.assertEqual(r.capped, 3)

    def test_da_duizi_with_quad_not_triplet(self):
        # 四张同牌只能用两张做将，余两张拆不成刻子 → 不是大对子
        r = analyze_hu(hand("1ti 1ti 1ti 1ti 2ti 3ti 1to 1to 1to 2to 2to 2to 5to 5to"), [], WAN)
        self.assertTrue(r.ok)
        self.assertIn("平胡", r.types)
        self.assertNotIn("大对子", r.types)

    def test_root_quad_in_hand_plus_one(self):
        h = hand("1ti 1ti 1ti 1ti 2ti 3ti 1to 2to 3to 4to 5to 6to 7to 7to")
        r = analyze_hu(h, [], WAN)
        self.assertTrue(r.ok)
        self.assertEqual(r.roots, 1)
        self.assertEqual(r.fan, 1)

    def test_root_pung_plus_hand_tile(self):
        h = hand("1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to")
        r = analyze_hu(h, [pung(TIAO, 5)], WAN)
        self.assertTrue(r.ok)
        self.assertEqual(r.roots, 1)
        self.assertEqual(r.fan, 1)

    def test_root_kong(self):
        h = hand("1ti 2ti 3ti 4ti 5ti 6ti 1to 2to 3to 5to 5to")
        r = analyze_hu(h, [kong_add(TIAO, 9)], WAN)
        self.assertEqual(r.roots, 1)
        self.assertEqual(r.fan, 1)

    def test_root_each_plus_one(self):
        h = hand("1ti 1ti 1ti 1ti 2ti 3ti 1to 2to 3to 4to 5to 6to 7to 7to")
        r = analyze_hu(h, [], WAN)
        self.assertEqual(r.fan, 0 + r.roots)

    def test_root_not_counted_in_dragon(self):
        r = analyze_hu(hand("1ti 1ti 1ti 1ti 2ti 2ti 3ti 3ti 4to 4to 5to 5to 6to 6to"), [], WAN)
        self.assertEqual(r.roots, 1)
        self.assertEqual(r.fan, 3)  # 根不再叠加

    def test_root_not_counted_in_arhat(self):
        h = hand("5ti 5ti")
        melds = [kong_an(TIAO, 1), kong_an(TIAO, 2), kong_an(TONG, 1), kong_an(TONG, 9)]
        r = analyze_hu(h, melds, WAN)
        self.assertEqual(r.roots, 4)
        self.assertEqual(r.types[0], "十八罗汉")
        self.assertEqual(r.fan, 4)  # 3 底 + 金钩 1，4 根不叠加
        self.assertEqual(r.capped, 3)

    def test_cap_3(self):
        h = hand("2w 3w 4w 5w 6w 7w 8w 8w")
        melds = [kong_an(WAN, 1), kong_an(WAN, 9)]
        r = analyze_hu(h, melds, TIAO)
        self.assertTrue(r.ok)
        self.assertEqual(r.types[0], "清一色")
        self.assertIn("清一色", r.types)
        self.assertEqual(r.roots, 2)
        self.assertEqual(r.fan, 4)  # 清一色 2 + 2 根
        self.assertEqual(r.capped, 3)

    def test_cap_3_never_lower_than_fan(self):
        for text, melds in (
            (FLAT, []),
            ("1ti 1ti 1ti 1ti 2ti 2ti 3ti 3ti 4to 4to 5to 5to 6to 6to", []),
            ("5ti 5ti", [kong_an(TIAO, n) for n in (1, 2, 3)] + [kong_direct(TIAO, 4)]),
        ):
            r = analyze_hu(hand(text), melds, WAN)
            self.assertTrue(r.ok)
            self.assertLessEqual(r.capped, CAP_FAN)
            self.assertLessEqual(r.capped, r.fan)

    def test_selfdraw_adds_1_not_multiplied(self):
        r = analyze_hu(hand("1w 1w 1w 2w 2w 2w 3w 3w 3w 4w 4w 4w 5w 5w"), [], TIAO)
        self.assertEqual(r.capped, 3)
        self.assertEqual(pay(r.capped, True), 2**3 + 1)  # 9，不是 8*1 也不是 16
        self.assertEqual(pay(0, True), 2)  # 平胡自摸 = 1 + 1
        self.assertEqual(pay(0, False), 1)


class SpecialFlagTest(unittest.TestCase):
    def test_rob_kong_only_add_kong(self):
        h = hand("2ti 3ti 4ti 5ti 6ti 7ti 9ti 9ti 9ti 1to 1to")
        base = analyze_hu(h, [kong_add(TIAO, 1)], WAN)
        robbed = analyze_hu(h, [kong_add(TIAO, 1)], WAN, flags=("抢杠胡",))
        self.assertEqual(robbed.fan, base.fan + 1)
        self.assertEqual(robbed.capped, min(robbed.fan, CAP_FAN))

    def test_direct_kong_no_rob(self):
        """打杠同理：引擎只在贴杠分支开抢，analyze_hu 不做二次判定。"""
        h = hand("2ti 3ti 4ti 5ti 6ti 7ti 9ti 9ti 9ti 1to 1to")
        base = analyze_hu(h, [kong_direct(TIAO, 1)], WAN)
        robbed = analyze_hu(h, [kong_direct(TIAO, 1)], WAN, flags=("抢杠胡",))
        self.assertEqual(robbed.fan, base.fan + 1)

    def test_an_kong_no_rob(self):
        """「暗杠不能抢」由引擎保证（只有贴杠才开抢）；analyze_hu 只信任传入的标记。"""
        h = hand("2ti 3ti 4ti 5ti 6ti 7ti 9ti 9ti 9ti 1to 1to")
        base = analyze_hu(h, [kong_an(TIAO, 1)], WAN)
        rob = analyze_hu(h, [kong_an(TIAO, 1)], WAN, flags=("抢杠胡",))
        self.assertEqual(rob.fan, base.fan + 1)
        self.assertIn('抢杠胡', rob.types)

    def test_kong_flower_adds_one(self):
        h = hand("2ti 3ti 4ti 5ti 6ti 7ti 9ti 9ti 9ti 1to 1to")
        base = analyze_hu(h, [kong_add(TIAO, 1)], WAN)
        r = analyze_hu(h, [kong_add(TIAO, 1)], WAN, flags=("杠上开花",))
        self.assertEqual(r.fan, base.fan + 1)

    def test_sea_bottom_flags(self):
        h = hand(FLAT)
        self.assertEqual(analyze_hu(h, [], WAN, flags=("海底捞月",)).fan, 1)
        # 海底炮是点炮，不加自摸，同样只加 1 番
        self.assertEqual(analyze_hu(h, [], WAN, flags=("海底炮",)).fan, 1)

    def test_heaven_hand(self):
        r = analyze_hu(hand(FLAT), [], WAN, flags=("天胡",))
        self.assertTrue(r.ok)
        self.assertEqual(r.types, ["天胡", "平胡"])
        self.assertEqual(r.fan, 3)
        self.assertEqual(r.capped, 3)

    def test_earth_hand(self):
        h = hand("1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to 1to 5to")
        r = analyze_hu(h, [], WAN, new_tile=tid(TONG, 5), flags=("地胡",))
        self.assertTrue(r.ok)
        self.assertIn("地胡", r.types)
        self.assertEqual(r.capped, 3)


class WaitingTest(unittest.TestCase):
    def test_waiting_returns_remaining(self):
        h = hand("1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to 1to 5to")
        self.assertEqual(waiting(h, [], WAN), {tid(TONG, 5): 3})

    def test_waiting_counts_each_wait(self):
        h = hand("2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to 1to 5to 5to")
        self.assertEqual(waiting(h, [], WAN), {tid(TIAO, 1): 4, tid(TIAO, 4): 3, tid(TIAO, 7): 3})

    def test_waiting_excludes_void(self):
        h = hand("1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to 1to 5to")
        w = waiting(h, [], WAN)
        self.assertTrue(all(t < 18 for t in w))
        # 把定缺改成条，同一手牌含条 → 不是听牌
        self.assertEqual(waiting(h, [], TIAO), {})

    def test_waiting_excludes_visible_four(self):
        h = hand("1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to")
        w = waiting(h, [kong_an(TONG, 5)], WAN)
        self.assertEqual(w, {tid(TONG, 1): 3})
        self.assertNotIn(tid(TONG, 5), w)

    def test_waiting_empty_when_complete(self):
        self.assertEqual(waiting(hand(FLAT), [], WAN), {})

    def test_waiting_wrong_len(self):
        self.assertEqual(waiting([0] * 26, [], WAN), {})

class PurityAndSuitTest(unittest.TestCase):
    def test_analyze_does_not_mutate_input(self):
        h = hand("1ti 1ti 1ti 1ti 2ti 2ti 3ti 3ti 4to 4to 5to 5to 6to 6to")
        before = list(h)
        analyze_hu(h, [], WAN)
        self.assertEqual(h, before)

    def test_waiting_does_not_mutate_input(self):
        h = hand("1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to 1to 5to")
        before = list(h)
        waiting(h, [], WAN)
        self.assertEqual(h, before)

    def test_suit_counts_visible_meld(self):
        # 手牌 8 张 + 1 碰同门 = 清一色（牌型只看已组合的牌，不看余牌形状）
        h = hand("2ti 3ti 4ti 6ti 7ti 8ti 9ti 9ti 9ti 5ti 5ti")
        r = analyze_hu(h, [pung(TIAO, 1)], WAN)
        self.assertTrue(r.ok)
        self.assertIn("清一色", r.types)
        self.assertEqual(r.fan, 2)

    def test_meld_other_suit_breaks_qing(self):
        h = hand("2ti 3ti 4ti 6ti 7ti 8ti 9ti 9ti 9ti 5ti 5ti")
        r = analyze_hu(h, [pung(TONG, 1)], WAN)
        self.assertTrue(r.ok)
        self.assertEqual(r.types, ["平胡"])
        self.assertEqual(r.fan, 0)

    def test_ping_hu_absent_when_special_present(self):
        r = analyze_hu(hand("1w 1w 1w 2w 2w 2w 3w 3w 3w 4w 4w 4w 5w 5w"), [], TIAO)
        self.assertNotIn("平胡", r.types)

    def test_waiting_single_tile_with_four_melds(self):
        # 4 碰 + 单吊 5条：听 5条（金钩钓听口）
        h = hand("5ti")
        melds = [pung(TIAO, 1), pung(TIAO, 2), pung(TIAO, 3), pung(TONG, 1)]
        self.assertEqual(waiting(h, melds, WAN), {tid(TIAO, 5): 3})
        r = analyze_hu(h, melds, WAN, new_tile=tid(TIAO, 5))
        self.assertIn("金钩钓", r.types)


if __name__ == "__main__":
    unittest.main()
