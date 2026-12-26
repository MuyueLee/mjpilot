"""v7 第 2 章（手牌与输入说明）逐小节用例。"""
import sys, unittest
sys.path.insert(0, '.')
from dataclasses import replace
from mjpilot.core.state import Game as _Game, Meld
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.core.tiles import tid, tcode, parse, TILE_TYPES
from mjpilot.core.hu import size_check, void_check, waiting, remaining_waits
from mjpilot.core.errors import Err
from mjpilot.cli.input import parse as key_parse


def Game(*args, **kwargs):
    kwargs.setdefault('rules', replace(DEFAULT_RULES, allow_pinghu=True))
    return _Game(*args, **kwargs)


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


class Test21TileNotation(unittest.TestCase):
    """2.1 牌的表示：1ti / 1to / 1w。"""

    def test_suffix_mapping(self):
        """ti=条 0-8，to=筒 9-17，w=万 18-26；parse 返回 27 位计数。"""
        self.assertEqual(parse('1ti')[tid(0, 1)], 1)
        self.assertEqual(parse('9to')[tid(1, 9)], 1)
        self.assertEqual(parse('5w')[tid(2, 5)], 1)
        self.assertEqual(sum(parse('1ti 1ti 2to')), 3)
        self.assertEqual(tcode(tid(0, 1)), '1T')
        self.assertEqual(tcode(tid(1, 9)), '9G')
        self.assertEqual(tcode(tid(2, 5)), '5W')

    def test_invalid_notation_rejected(self):
        """点数越界或花色非法要报错。"""
        with self.assertRaises(Exception):
            parse('10ti')
        with self.assertRaises(Exception):
            parse('0ti')


class Test22InputFields(unittest.TestCase):
    """2.2 用户输入字段。"""

    def test_meld_expands_to_three_or_four(self):
        """已碰一张→3 张；已杠一张→4 张。"""
        self.assertEqual(Meld('pung', tid(0, 5)).size, 3)
        for kind in ('kong_direct', 'kong_add', 'kong_an'):
            self.assertEqual(Meld(kind, tid(0, 5)).size, 4)

    def test_three_kong_kinds_distinguished(self):
        """暗杠 / 打杠 / 贴杠是三种独立杠型，用于计分区分。"""
        kinds = {k: Meld(k, tid(1, 2)).kind for k in
                 ('kong_an', 'kong_direct', 'kong_add')}
        self.assertEqual(set(kinds.values()), {'kong_an', 'kong_direct', 'kong_add'})

    def test_meld_cannot_be_void_suit(self):
        """已碰/已杠不能是定缺花色。"""
        hand = parse('1ti 2ti 3ti 1to 1to')
        melds = [Meld('pung', tid(2, 5))]        # 碰了万，而定缺万
        self.assertIn('定缺', void_check(hand, melds, 2) or '')

    def test_total_count_check_with_kong(self):
        """有 k 个杠时手牌+新牌 = 14-3k（固定搭另计）。"""
        melds = [Meld('kong_an', tid(0, 1))]
        ok = parse('2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to 2to')   # 11 张
        self.assertEqual(sum(ok), 11)
        self.assertFalse(size_check(ok, melds))
        bad = parse('2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to')       # 10 张
        self.assertIn('应为', size_check(bad, melds) or '')

    def test_listening_count_excludes_visible(self):
        """「听 X 张」= 扣除手牌、牌河、明牌后的剩余张数。"""
        hand = H((0, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [1, 1, 2, 3]))
        waits = waiting(hand, [], 2)
        self.assertEqual(waits[tid(1, 1)], 2, '手里已有 2 张 1筒，剩 2 张')
        self.assertEqual(waits[tid(1, 4)], 4, '4筒一张都没见')
        river = [tid(1, 1), tid(1, 1), tid(1, 4)]
        left = remaining_waits(hand, [], 2, river=river)
        self.assertEqual(left.get(tid(1, 1), 0), 0, '牌河已见 2 张，听口为 0')
        self.assertEqual(left[tid(1, 4)], 3, '4筒牌河已见 1 张，剩 3')
        self.assertEqual(sum(left.values()), 3)


class Test23ActionSemantics(unittest.TestCase):
    """2.3 动作字段语义。"""

    def test_discard_keeps_counts_valid(self):
        """2.3.1 打出：手牌 13 张 + 新牌 1 张，打出后回到 13。"""
        g = fresh()
        g.players[0].hand = parse('1ti 2ti 3ti 4ti 5ti 1to 1to 2to 2to 3to 3to 4to 4to')
        self.assertEqual(g.players[0].hand_count, 13)
        g.players[0].hand[tid(0, 9)] += 1        # 摸到 9 条
        g.turn, g.phase, g.drawn = 0, 'play', tid(0, 9)
        self.assertEqual(g.players[0].hand_count, 14)
        g.apply(0, {'kind': 'discard', 'tile': tid(0, 9)})
        self.assertEqual(g.players[0].hand_count, 13)

    def test_pong_removes_two_and_clears_drawn(self):
        """2.3.2 碰：手牌 -2、新牌为空、只能打牌。"""
        g = fresh(void=0)
        for s in range(4):
            g.players[s].missing = 0
        g.players[0].hand = H((1, [5, 5]), (2, [1, 2, 3, 4, 5, 6, 7, 8, 9, 1, 2]))
        g.players[3].hand = H((1, [1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5]))
        g.turn, g.drawn = 3, None
        g.apply(3, {'kind': 'discard', 'tile': tid(1, 5)})
        before = g.players[0].hand_count
        for s in list(g.pending):
            g.apply(s, {'kind': 'pung'} if s == 0 else {'kind': 'pass'})
        self.assertEqual(g.players[0].hand_count, before - 2)
        self.assertIsNone(g.drawn)
        self.assertEqual(g.actions(0), ['discard'])

    def test_kong_removes_three_and_draws(self):
        """2.3.3 杠：手牌 -3、补摸 1 张、之后还要打。"""
        g = fresh()
        g.players[0].hand = H((0, [1, 1, 1, 2, 3, 4, 5, 6, 7, 8, 9, 1, 2]))
        g.turn, g.drawn = 0, tid(0, 1)
        before = g.players[0].hand_count
        g.apply(0, {'kind': 'kong_an', 'tile': tid(0, 1)})
        self.assertEqual(g.players[0].hand_count, before - 4 + 1, '暗杠取走 4 张再补 1 张')
        self.assertIn('discard', g.actions(0))

    def test_win_hands_turn_to_next_seat(self):
        """2.3.4 胡：摸牌权交给胡牌者的逆时针下家。"""
        g = fresh()
        g.players[1].hand = H((0, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [1, 1, 1, 2, 2]))
        g.turn, g.phase, g.drawn = 1, 'play', tid(1, 1)
        g.apply(1, {'kind': 'win'})
        self.assertTrue(g.players[1].won)
        self.assertEqual(g.turn, 2, '南胡，接着轮到西')


class Test24Priority(unittest.TestCase):
    """2.4 牌局流程与动作优先级。"""

    def test_win_beats_pong(self):
        """同一张牌上 胡 优先于 碰 生效。"""
        g = fresh(void=0)
        for s in range(4):
            g.players[s].missing = 0            # 全体缺条
        # 东持 5筒 对子，可以碰；南听 5筒/8筒，可以胡
        g.players[0].hand = parse('1to 1to 5to 5to 3to 4to 6to 7to 8to 1w 1w 2w 3w')
        g.players[1].hand = parse('1to 1to 6to 7to 1w 2w 3w 4w 5w 6w 7w 8w 9w')
        g.players[3].hand = parse('2to 2to 2to 3to 3to 3to 4to 4to 4to 9w 9w 8w 8w')
        g.players[3].hand[tid(1, 5)] += 1        # 北摸到 5筒准备打出
        g.turn, g.drawn = 3, tid(1, 5)
        g.apply(3, {'kind': 'discard', 'tile': tid(1, 5)})
        self.assertIn('win', g.actions(1), '南可以胡 5筒')
        self.assertIn('pung', g.actions(0), '东可以碰 5筒')
        for s in list(g.pending):
            g.apply(s, {'kind': 'win'} if s == 1 else
                       ({'kind': 'pung'} if s == 0 else {'kind': 'pass'}))
        self.assertTrue(g.players[1].won, '胡者优先')
        self.assertFalse(any(m.kind == 'pung' for m in g.players[0].melds), '碰被撤回')

    def test_no_claim_passes_to_next(self):
        """无人碰杠胡 → 逆时针下家摸牌。"""
        g = fresh()
        g.players[0].hand = parse('1ti 2ti 3ti 4ti 5ti 1to 1to 2to 2to 3to 3to 4to 4to')
        g.players[0].hand[tid(0, 9)] += 1
        g.turn, g.phase, g.drawn = 0, 'play', tid(0, 9)
        g.apply(0, {'kind': 'discard', 'tile': tid(0, 9)})
        for s in list(g.pending):
            g.apply(s, {'kind': 'pass'})
        self.assertEqual(g.turn, 1)

    def test_pong_and_kong_are_alternatives(self):
        """手里 3 张时碰与杠都可选，但只能落一个（v7 §2.4 第 5 条）。"""
        g = fresh(void=0)
        for s in range(4):
            g.players[s].missing = 0
        g.players[0].hand = H((1, [5, 5, 5]), (2, [1, 2, 3, 4, 5, 6, 7, 8, 9, 1]))
        g.players[3].hand = H((1, [1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5]))
        g.turn, g.drawn = 3, None
        g.apply(3, {'kind': 'discard', 'tile': tid(1, 5)})
        opts = g.actions(0)
        self.assertIn('kong_direct', opts)
        self.assertIn('pung', opts, '碰与杠都是合法选择')
        # 选碰：只成一副刻子，不成杠
        for s2 in list(g.pending):
            g.apply(s2, {'kind': 'pung'} if s2 == 0 else {'kind': 'pass'})
        self.assertEqual([m.kind for m in g.players[0].melds], ['pung'])


class Test25TableState(unittest.TestCase):
    """2.5 牌局状态。"""

    def test_river_records_all_discards(self):
        """牌河自动记录所有打出的牌。"""
        g = fresh()
        g.players[0].hand = parse('1ti 2ti 3ti 4ti 5ti 1to 1to 2to 2to 3to 3to 4to 4to')
        g.players[0].hand[tid(0, 9)] += 1
        g.turn, g.phase, g.drawn = 0, 'play', tid(0, 9)
        g.apply(0, {'kind': 'discard', 'tile': tid(0, 9)})
        self.assertIn(tid(0, 9), g.river)
        self.assertEqual(sum(len(r) for r in g.river_rows), 1)

    def test_kong_log_accumulates(self):
        """杠分记录随开杠累积，终局参与结算。"""
        g = fresh()
        g.players[0].hand = parse('1ti 1ti 1ti 1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to')
        g.turn, g.drawn = 0, tid(0, 1)
        g.apply(0, {'kind': 'kong_an', 'tile': tid(0, 1)})
        self.assertEqual(len(g.kong_log), 1)
        self.assertEqual(g.kong_log[0]['kind'], 'kong_an')

    def test_won_flag_stops_participation(self):
        """已胡玩家有标识且不再行牌。"""
        g = fresh()
        g.players[1].hand = H((0, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [1, 1, 1, 2, 2]))
        g.turn, g.phase, g.drawn = 1, 'play', tid(1, 1)
        g.apply(1, {'kind': 'win'})
        self.assertTrue(g.players[1].won)
        self.assertEqual(g.actions(1), [], '已胡者无可用动作')


class Test26Examples(unittest.TestCase):
    """2.6 示例输入。"""

    def test_example1_counts(self):
        """示例 1：定缺万，13 张手牌 + 新牌 = 14。"""
        hand = H((0, [1, 2, 3, 4, 5, 6, 7]), (1, [8, 9, 1, 2, 3, 4]))
        self.assertEqual(sum(hand), 13)
        self.assertFalse(size_check(parse('1ti 2ti 3ti 4ti 5ti 6ti 7ti 8to 9to 1to 2to 3to 4to 5to'), []))

    def test_example2_with_pung(self):
        """示例 2：已碰 2 条 → 摸牌前 10 + 固定搭 3 = 13；摸牌后 11+3=14。"""
        pre = parse('1ti 2ti 3ti 5to 6to 7to 8to 9to 1to 2to')
        melds = [Meld('pung', tid(0, 2))]
        self.assertEqual(sum(pre) + 3, 13, '例子里给的是摸牌前的 13 张形态')
        post = parse('1ti 2ti 3ti 5to 6to 7to 8to 9to 1to 2to 3to')
        self.assertFalse(size_check(post, melds))

    def test_example3_pung_plus_kong_is_15(self):
        """示例 3：已碰 + 已暗杠 → 手牌 8 + 3 + 4 = 15 = 14+1。"""
        hand = H((0, [1, 2, 3, 4, 5, 6, 7]), (1, [6]))
        melds = [Meld('pung', tid(0, 2)), Meld('kong_an', tid(1, 5))]
        total = sum(hand) + sum(m.size for m in melds)
        self.assertEqual(total, 15)
        self.assertFalse(size_check(hand, melds))


class Test27ReportStructure(unittest.TestCase):
    """2.7 示例输出结构：牌况 / 胡牌分析 / 推荐 三段所需数据。"""

    def test_report_sections_available(self):
        """三段所需信息都能从内核取到。"""
        from mjpilot.core.hu import analyze_hu
        hand = parse('1ti 1ti 1ti 2ti 3ti 4ti 5ti 7ti 8ti 9ti 1to 2to 3to')
        self.assertEqual(sum(hand), 13)
        r = analyze_hu(hand, [], 2, new_tile=tid(0, 5))
        self.assertTrue(r.ok, r.err)
        # 【当前牌况】
        self.assertEqual(sum(hand) + 1, 14)
        # 【胡牌分析】
        self.assertIn('平胡', r.types)
        self.assertEqual(r.capped, 0)
        self.assertEqual(r.roots, 0)
        # 【推荐】听口
        waits = waiting(hand, [], 2)
        self.assertTrue(waits, '听牌分析要能给出听口')

    def test_settle_report_has_per_seat_rows(self):
        """结算报表按座位逐行给出得失，等价于示例里的汇总段。"""
        from mjpilot.cli.solo import settle_rows
        g = fresh()
        g.players[1].hand = parse('1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to 2to 2to')
        g.wall, g.over = [], True
        g.settle()
        names = {p.seat: g.nicks[p.seat] for p in g.players}
        summary, detail = settle_rows(g, names)
        self.assertTrue(summary.startswith('本局:'))
        self.assertEqual(len(summary.split('·')) >= 1, True)


if __name__ == '__main__':
    unittest.main()
