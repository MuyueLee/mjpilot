"""v7 第 3 章（算分方法）逐小节用例。"""
import sys, unittest
sys.path.insert(0, '.')
from mjpilot.core.state import Game, Meld
from mjpilot.core.tiles import tid, parse
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.core.hu import analyze_hu, PATTERN_FAN
from mjpilot.core.score import (pay_win, pay_kong, settle_pig, settle_check_call,
                                refund_kong, transfer_kong, settle, validate_zero_sum)


def H(*grp):
    h = [0] * 27
    for suit, ranks in grp:
        for rk in ranks:
            h[tid(suit, rk)] += 1
    return h


def fresh(void=2):
    g = Game(seed=1)
    for s in range(4):
        g.apply(s, {'kind': 'miss', 'suit': void})
    return g


class Test31Principles(unittest.TestCase):
    """3.1 算分总原则。"""

    def test_fan_capped_score_not(self):
        """番封顶 3，但分数按 2^番 算：4 番与 5 番都是 8 分。"""
        for fan in (3, 4, 5):
            self.assertEqual(pay_win(0, fan, False, [1], DEFAULT_RULES)[0], 8,
                             f'{fan} 番封顶后 2^3 = 8')

    def test_selfdraw_bonus_not_a_fan(self):
        """自摸是 +1 分而不是 +1 番：3 番自摸每家 8+1=9。"""
        d = pay_win(0, 3, True, [1, 2], DEFAULT_RULES)
        self.assertEqual(d[1], -9)
        self.assertEqual(d[0], 18)

    def test_settle_by_win_order(self):
        """按胡牌顺序结算：先胡者向当时在桌者收。"""
        g = fresh()
        g.players[0].won = True
        g.players[1].won = True
        g.win_log = [
            {'seat': 0, 'tile': tid(1, 1), 'from': None, 'selfdraw': True,
             'types': ['平胡'], 'capped': 0, 'payers': [1, 2, 3]},
            {'seat': 1, 'tile': tid(1, 2), 'from': None, 'selfdraw': True,
             'types': ['平胡'], 'capped': 0, 'payers': [2, 3]},
        ]
        d = settle(winners=g.win_log, players=[{'seat': s, 'won': s < 2,
                                                'missing': 2, 'residue': 0}
                                              for s in range(4)], rules=DEFAULT_RULES)
        self.assertTrue(validate_zero_sum(d))
        self.assertGreater(d[0], 0)
        self.assertGreater(d[1], d[2], '后胡者少收一家')


class Test32Steps(unittest.TestCase):
    """3.2 计算步骤。"""

    def test_root_definition(self):
        """根 = 胡牌时凑齐四张相同牌，含「已碰三张 + 胡牌一张」。"""
        # 已碰 1筒三张，手里再有 1张 1筒（组成 123筒），四张齐 → 一根
        hand = parse('1to 2to 3to 4ti 5ti 6ti 7ti 8ti 9ti 9to')
        melds = [Meld('pung', tid(1, 1))]
        self.assertEqual(sum(hand), 10)
        r = analyze_hu(hand, melds, 2, new_tile=tid(1, 9))
        self.assertTrue(r.ok, r.err)
        self.assertEqual(r.roots, 1, '碰三张 + 手里一张 = 一根')

    def test_kong_counts_as_root_not_extra_fan(self):
        """杠折算为根，不额外加番。"""
        hand11 = parse('1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 5to')
        r = analyze_hu(hand11, [Meld('kong_an', tid(1, 1))], 2, new_tile=tid(1, 5))
        self.assertTrue(r.ok, r.err)
        self.assertEqual(r.roots, 1, '一个杠折算一根')
        self.assertEqual(r.fan, PATTERN_FAN['平胡'] + r.roots,
                         '杠只折算根，不额外加番')

    def test_fan_capped_after_roots(self):
        """总番超过 3 一律按 3 算。"""
        hand = H((0, [1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4]), (1, [5, 5]))
        r = analyze_hu(hand, [], 2, new_tile=tid(0, 4))
        if r.ok:
            self.assertLessEqual(r.capped, 3)


class Test33PatternTable(unittest.TestCase):
    """3.3 牌型番数表。"""

    def test_basic_pattern_fans(self):
        """平胡 0 / 大对子 1 / 清一色 2。"""
        plain = H((0, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [1, 1, 2, 2]))
        self.assertEqual(analyze_hu(plain, [], 2, new_tile=tid(1, 1)).capped, 0)
        triplet = H((0, [1, 1, 1, 2, 2, 2, 3, 3, 3]), (1, [7, 7, 7, 8]))
        r = analyze_hu(triplet, [], 2, new_tile=tid(1, 8))
        self.assertIn('大对子', r.types)
        self.assertEqual(r.capped, 1)
        # 清一色但无根：123 234 456 789 + 55，最大同牌 3 张
        clear = H((0, [1, 2, 3, 2, 3, 4, 4, 5, 6, 7, 8, 9, 5]))
        rc = analyze_hu(clear, [], 2, new_tile=tid(0, 5))
        self.assertIn('清一色', rc.types)
        self.assertEqual(rc.capped, 2)

    def test_qingdadui_is_three_not_five(self):
        """清大对直接 3 番，不叠加清一色变成 2+1=3 之外的算法。"""
        hand = H((0, [1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5]))
        r = analyze_hu(hand, [], 2, new_tile=tid(0, 5))
        self.assertIn('清大对', r.types)
        self.assertEqual(r.capped, 3, '清大对按 3 番，不是 5 番')

    def test_seven_pairs_family_fans(self):
        """七对 2 / 清七对 3 / 龙七对 3。"""
        sp = H((0, [1, 1, 2, 2, 3, 3, 4, 4]), (1, [1, 1, 2, 2, 3]))
        self.assertEqual(analyze_hu(sp, [], 2, new_tile=tid(1, 3)).capped, 2)
        qp = H((0, [1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7]))
        self.assertEqual(analyze_hu(qp, [], 2, new_tile=tid(0, 7)).capped, 3)
        dragon = H((0, [1, 1, 1, 1, 2, 2, 3, 3]), (1, [1, 1, 2, 2, 3]))
        rd = analyze_hu(dragon, [], 2, new_tile=tid(1, 3))
        self.assertIn('龙七对', rd.types)
        self.assertEqual(rd.capped, 3)


class Test34Addons(unittest.TestCase):
    """3.4 加番表。"""

    def test_robbing_kong_adds_one(self):
        """抢杠胡 +1 番，且只在贴杠时成立。"""
        from mjpilot.core.hu import ROB_KONG
        hand = H((0, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [5]))
        base = analyze_hu(hand, [Meld('kong_add', tid(1, 1))], 2, new_tile=tid(1, 5))
        rob = analyze_hu(hand, [Meld('kong_add', tid(1, 1))], 2,
                         new_tile=tid(1, 5), flags=(ROB_KONG,))
        self.assertEqual(rob.fan, base.fan + 1)

    def test_kong_bloom_adds_one(self):
        """杠上开花 +1 番。"""
        hand = H((0, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [5]))
        melds = [Meld('kong_an', tid(1, 1))]
        base = analyze_hu(hand, melds, 2, new_tile=tid(1, 5))
        bloom = analyze_hu(hand, melds, 2, new_tile=tid(1, 5), flags=('杠上开花',))
        self.assertEqual(bloom.fan, base.fan + 1)

    def test_golden_hook_adds_one(self):
        """金钩钓 +1 番。"""
        g = fresh()
        melds = [Meld('pung', tid(0, i)) for i in (1, 2, 3, 4)]
        hand = H((1, [9]))
        r = analyze_hu(hand, melds, 2, new_tile=tid(1, 9))
        self.assertTrue(r.ok, r.err)
        self.assertIn('金钩钓', r.types)
        self.assertGreaterEqual(r.fan, 1)


class Test35AddonAndKongTable(unittest.TestCase):
    """3.5 附加分与杠分表。"""

    def test_selfdraw_point_to_not_won(self):
        """自摸 1 分由和牌时未胡者各付一份。"""
        d = pay_win(0, 0, True, [1, 2], DEFAULT_RULES)
        self.assertEqual(d[1], -2, '0 番自摸：2^0 + 1')
        self.assertEqual(d[2], -2)

    def test_kong_transfer_only_that_kong(self):
        """杠上炮只转移该杠收入，不额外加 2 分。"""
        log = [{'kind': 'kong_an', 'actor': 0, 'payers': {1: 2, 2: 2, 3: 2}}]
        d = transfer_kong(log, 3, [3], DEFAULT_RULES)
        self.assertEqual(d[0], -6)
        self.assertEqual(d[3], 6)

    def test_multi_ron_splits_kong(self):
        """一炮多响时转移的杠分由胡牌者平分。"""
        log = [{'kind': 'kong_an', 'actor': 0, 'payers': {1: 2, 2: 2, 3: 2}}]
        d = transfer_kong(log, 1, [1, 2], DEFAULT_RULES)
        self.assertEqual(d[0], -6)
        self.assertEqual(d[1] + d[2], 6)
        self.assertEqual(abs(d[1] - d[2]), 0, '6 分两家平分')

    def test_kong_points_not_capped(self):
        """杠分不参与番封顶，暗杠还是每家 2。"""
        self.assertEqual(pay_kong('kong_an', 0, [0, 1, 2, 3], DEFAULT_RULES)[1], -2)


class Test36KongRules(unittest.TestCase):
    """3.6 杠分规则。"""

    def test_three_kong_values(self):
        """暗杠 2 / 贴杠 1 / 打杠 2。"""
        self.assertEqual(pay_kong('kong_an', 1, [1, 2, 3], DEFAULT_RULES)[1], 4)
        self.assertEqual(pay_kong('kong_add', 1, [1, 2, 3], DEFAULT_RULES)[1], 2)
        self.assertEqual(pay_kong('kong_direct', 1, [3], DEFAULT_RULES), {1: 2, 3: -2})

    def test_refund_when_not_listening(self):
        """流局不听，杠分原路退回。"""
        log = [{'kind': 'kong_add', 'actor': 0, 'payers': {1: 1, 2: 1, 3: 1}}]
        d = refund_kong(log, [0], DEFAULT_RULES)
        self.assertEqual(d[0], -3)
        self.assertEqual([d[1], d[2], d[3]], [1, 1, 1])

    def test_transferred_kong_not_refunded(self):
        """杠上炮已转移的杠分不退回。"""
        log = [{'kind': 'kong_an', 'actor': 0, 'payers': {1: 2}, 'transfer': True}]
        d = refund_kong(log, [0], DEFAULT_RULES)
        self.assertEqual(d.get(0, 0), 0)


class Test37Liuju(unittest.TestCase):
    """3.7 流局与特殊情况。"""

    def test_liuju_when_wall_empty_under_three_wins(self):
        """牌墙摸完且不足三家胡即流局。"""
        g = fresh()
        g.wall, g.over = [], True
        self.assertTrue(g.is_liuju())
        g2 = fresh()
        g2.wall, g2.over = [], True
        g2.players[0].won = g2.players[1].won = g2.players[2].won = True
        g2.win_log = [{'seat': s, 'tile': tid(0, 1), 'from': None, 'selfdraw': True,
                       'types': ['平胡'], 'capped': 0, 'payers': []} for s in range(3)]
        self.assertFalse(g2.is_liuju())

    def test_pig_pays_fixed_eight_and_no_check_call(self):
        """花猪固定 8 分封顶，赔完不参与查叫。"""
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': [0, 1, 2, 0][s]})
        g.players[0].hand = parse('1ti 2to 2to 3to 4to 5to 2w 3w 5w 6w 6w 7w 8w')
        g.players[1].hand = parse('4ti 4ti 6ti 6ti 8ti 8ti 9ti 9ti 3w 3w 4w 4w 6w')
        g.players[2].hand = parse('1ti 1ti 1ti 6ti 7ti 8ti 1to 2to 3to 3to 4to 8to 8to')
        g.players[3].hand = parse('1to 2to 5to 6to 7to 1w 2w 3w 4w 5w 6w 7w 7w')
        g.wall, g.over = [], True
        pigs = g.pigs()
        self.assertIn(0, pigs)
        d = g.settle()
        self.assertTrue(validate_zero_sum(d))
        callers, no_call = g.check_call()
        self.assertNotIn(0, callers)
        self.assertNotIn(0, no_call)

    def test_false_win_and_wrong_count(self):
        """诈胡 / 相公：按各收款者最大听牌番赔付，封顶 3 番。"""
        d = settle(players=[{'seat': s, 'won': False, 'missing': 2, 'residue': 0}
                            for s in range(4)],
                   false_win=[{'seat': 0, 'fans': {1: 3, 2: 1}}],
                   rules=DEFAULT_RULES)
        # 座位 3 没给番，按封顶 3 番(8) 计；总计 -(8+2+8)
        self.assertEqual(d[0], -(8 + 2 + 8), '按各收款者自身番赔付')
        self.assertEqual(d[1], 8)
        self.assertEqual(d[2], 2)
        self.assertTrue(validate_zero_sum(d))


class Test38Settlement(unittest.TestCase):
    """3.8 分数结算。"""

    def test_win_score_formula(self):
        """胡牌分 = 2^番 + 自摸 1 分。"""
        self.assertEqual(pay_win(0, 2, False, [1], DEFAULT_RULES)[0], 4)
        self.assertEqual(pay_win(0, 2, True, [1], DEFAULT_RULES)[0], 5)

    def test_kong_and_win_independent(self):
        """杠分与胡牌分各自结算，最后合并。"""
        g = fresh()
        g.kong_log = [{'kind': 'kong_an', 'actor': 0, 'payers': {1: 2, 2: 2, 3: 2}}]
        g.win_log = [{'seat': 0, 'tile': tid(1, 1), 'from': None, 'selfdraw': True,
                      'types': ['平胡'], 'capped': 0, 'payers': [1, 2, 3]}]
        d = settle(winners=g.win_log, kong_log=g.kong_log,
                   players=[{'seat': s, 'won': s == 0, 'missing': 2, 'residue': 0}
                            for s in range(4)], rules=DEFAULT_RULES)
        self.assertTrue(validate_zero_sum(d))
        # 胡 2 分 + 杠 2 分 = 每家 4 分
        self.assertEqual(d[0], 12)
        self.assertEqual(d[1], -4)

    def test_zero_sum_always(self):
        """任何组合都要零和。"""
        g = fresh()
        g.wall, g.over = [], True
        self.assertTrue(validate_zero_sum(g.settle()))


if __name__ == '__main__':
    unittest.main()
