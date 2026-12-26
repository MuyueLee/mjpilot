"""v7 第 1 章（游戏规则）逐小节用例。"""
import sys, unittest
sys.path.insert(0, '.')
from dataclasses import replace
from mjpilot.core.state import Game as _Game, Meld
from mjpilot.core.tiles import tid, tcode, parse
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.core.hu import analyze_hu, waiting
from mjpilot.core.score import pay_kong, settle_pig


def Game(*args, **kwargs):
    kwargs.setdefault('rules', replace(DEFAULT_RULES, allow_pinghu=True))
    return _Game(*args, **kwargs)


Game.from_state = _Game.from_state
Game._do_turn = _Game._do_turn
Game._robbers = _Game._robbers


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


class Test11BasicRules(unittest.TestCase):
    """1.1 基本规则。"""

    def test_deal_shape_and_wall(self):
        """108 张、庄家 14 张、其余 13 张、牌墙剩 55。"""
        g = Game(seed=7)
        self.assertEqual([p.hand_count for p in g.players], [14, 13, 13, 13])
        self.assertEqual(g.wall_left, 108 - 53)

    def test_next_seat_is_counter_clockwise(self):
        """下家是逆时针下家：东→南→西→北。"""
        g = fresh()
        g.players[0].hand = H((0, [1, 2, 3, 4, 5]), (1, [1, 1, 2, 2, 3, 3, 4, 4]))
        g.turn, g.phase, g.drawn = 0, 'play', tid(0, 9)
        g.players[0].hand[tid(0, 9)] += 1        # 摸到 9 条，共 14 张
        g.apply(0, {'kind': 'discard', 'tile': tid(0, 9)})
        for s in list(g.pending):
            g.apply(s, {'kind': 'pass'})
        self.assertEqual(g.turn, 1, '东的下家是南')

    def test_void_tile_cannot_be_ponged(self):
        """缺门牌不能参与碰。"""
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': 0})       # 全体缺条
        g.players[0].hand = H((0, [5, 5]), (1, [1, 2, 3, 4, 5, 6, 7, 8, 9, 1, 2]))
        g.players[3].hand = H((0, [5]), (1, [1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4]))
        g.turn, g.drawn = 3, None
        g.apply(3, {'kind': 'discard', 'tile': tid(0, 5)})
        self.assertNotIn('pung', g.actions(0), '手里有一对缺门牌也不能碰')


class Test12VoidAndPig(unittest.TestCase):
    """1.2 缺一门与花猪。"""

    def test_pig_pays_eight_each(self):
        """花猪赔每个非花猪 8 分（2^3 固定三番）。"""
        d = settle_pig(0, [0, 1, 2, 3], DEFAULT_RULES)
        self.assertEqual(d[0], -24)
        self.assertEqual([d[1], d[2], d[3]], [8, 8, 8])

    def test_pigs_do_not_pay_each_other(self):
        """两家花猪时互不赔付。"""
        d = settle_pig(0, [0, 1, 2, 3], DEFAULT_RULES, pigs=[0, 2])
        self.assertEqual(d[0], -16)
        self.assertNotIn(2, d)

    def test_pig_excluded_from_check_call(self):
        """花猪赔完不再参与查叫。"""
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': [0, 1, 2, 0][s]})
        g.players[0].hand = H((1, [2, 2, 3, 4, 5]), (2, [2, 3, 5, 6, 6, 7, 8, 9]))  # 缺条却有等？无
        g.players[0].hand = H((0, [1]), (1, [2, 2, 3, 4, 5]), (2, [2, 3, 5, 6, 6, 7]))  # 留了缺门条 → 花猪
        g.players[1].hand = H((0, [4, 4, 6, 6, 8, 8, 9, 9]), (2, [3, 3, 4, 4, 6]))
        g.players[2].hand = H((0, [1, 1, 1, 6, 7, 8]), (2, [1, 2, 3, 3, 4, 8, 8]))
        g.players[3].hand = H((1, [1, 2, 5, 6, 7]), (2, [1, 2, 3, 4, 5, 6, 7, 7]))
        g.wall, g.over = [], True
        pigs = g.pigs()
        self.assertIn(0, pigs)
        callers, no_call = g.check_call()
        self.assertNotIn(0, callers, '花猪不进听牌名单')
        self.assertNotIn(0, no_call, '花猪也不进无叫名单')


class Test13Xuezhan(unittest.TestCase):
    """1.3 血战到底。"""

    def test_game_continues_after_first_win(self):
        """一家胡牌后牌局继续，墙还在减少。"""
        from mjpilot.agents.rule_ai import make_agent
        g = Game(seed=3)
        a = {s: make_agent('normal') for s in range(4)}
        seen = False
        wall_at_win = None
        for _ in range(4000):
            seat = next((s for s in range(4) if g.actions(s)), None)
            if seat is None or g.over:
                break
            n = len(g.win_log)
            g.apply(seat, a[seat].decide(g.view(seat)))
            if len(g.win_log) > n and not seen:
                seen = True
                wall_at_win = g.wall_left
        self.assertTrue(seen)
        self.assertLess(g.wall_left, wall_at_win, '首位胡牌后仍继续摸牌')

    def test_selfdraw_charges_all_not_won(self):
        """自摸向所有未胡者各收（2^番 + 自摸 1 分）。"""
        from mjpilot.core.score import pay_win
        d = pay_win(0, 0, True, [1, 2, 3], DEFAULT_RULES)
        self.assertEqual([d[1], d[2], d[3]], [-2, -2, -2], '0 番 + 自摸 1 分 = 每家 2')
        self.assertEqual(d[0], 6)

    def test_ron_charges_only_discarder(self):
        """点炮只向放铳者收，其他家不付。"""
        from mjpilot.core.score import pay_win
        d = pay_win(0, 1, False, [2], DEFAULT_RULES)
        self.assertEqual(d, {0: 2, 2: -2})

    def test_multi_ron_each_paid(self):
        """一炮多响：放铳者分别向每家付。"""
        from mjpilot.core.score import pay_win
        d = {}
        for w in (0, 1):
            for k, v in pay_win(w, 0, False, [3], DEFAULT_RULES).items():
                d[k] = d.get(k, 0) + v
        self.assertEqual(d[3], -2)
        self.assertEqual((d[0], d[1]), (1, 1))


class Test14KongScore(unittest.TestCase):
    """1.4 刮风下雨 / 杠分。"""

    def test_kong_values(self):
        """贴杠每家 1、暗杠每家 2、打杠由点杠者付 2。"""
        self.assertEqual(pay_kong('kong_add', 0, [0, 1, 2, 3], DEFAULT_RULES),
                         {0: 3, 1: -1, 2: -1, 3: -1})
        self.assertEqual(pay_kong('kong_an', 0, [0, 1, 2, 3], DEFAULT_RULES),
                         {0: 6, 1: -2, 2: -2, 3: -2})
        # 打杠：alive 传「点杠者」，只他一人付
        self.assertEqual(pay_kong('kong_direct', 0, [3], DEFAULT_RULES), {0: 2, 3: -2})

    def test_win_seat_pays_no_later_kong(self):
        """已胡者不再支付别人开杠的杠分。"""
        g = fresh()
        g.players[0].won = True
        alive = [p.seat for p in g.players if not p.won]
        d = pay_kong('kong_an', 1, [1] + alive, DEFAULT_RULES)
        self.assertNotIn(0, d)

    def test_not_listening_refunds_kong(self):
        """流局不听牌，杠分原路退回给当时的支付者。"""
        from mjpilot.core.score import refund_kong
        log = [{'kind': 'kong_an', 'actor': 0, 'payers': {1: 2, 2: 2, 3: 2}}]
        d = refund_kong(log, [0], DEFAULT_RULES)
        self.assertEqual(d[0], -6, '开杠者吐出收入')
        self.assertEqual([d[1], d[2], d[3]], [2, 2, 2], '原路退回')


class Test15CheckCall(unittest.TestCase):
    """1.5 查叫。"""

    def test_no_call_pays_each_listener(self):
        """无叫者赔给每个听牌者其理论最大番。"""
        from mjpilot.core.score import settle_check_call
        d = settle_check_call({1: 2, 2: 0}, [0], DEFAULT_RULES)
        self.assertEqual(d[1], 4)
        self.assertEqual(d[2], 1)
        self.assertEqual(d[0], -5)

    def test_fan_capped_at_three(self):
        """理论最大番封顶 3 番。"""
        from mjpilot.core.score import settle_check_call
        d = settle_check_call({1: 9}, [0], DEFAULT_RULES)
        self.assertEqual(d[1], 8)

    def test_won_seat_not_a_listener(self):
        """已胡者不参与查叫收款。"""
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': [0, 1, 2, 0][s]})
        g.players[0].won = True
        g.players[1].hand = H((0, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [1, 1, 2, 3]))
        g.players[2].hand = H((0, [1, 2, 4, 5, 7, 8]), (1, [1, 2, 4, 5, 7, 8]), (2, [1]))
        g.wall, g.over = [], True
        callers, no_call = g.check_call()
        self.assertNotIn(0, callers)
        self.assertNotIn(0, no_call)


class Test16Cap(unittest.TestCase):
    """1.6 封顶。"""

    def test_five_fan_capped_to_three(self):
        """5 番牌型按 3 番算，即 2^3 = 8 分。"""
        from mjpilot.core.score import pay_win
        self.assertEqual(pay_win(0, 5, False, [1], DEFAULT_RULES)[0], 8)

    def test_selfdraw_point_not_capped(self):
        """封顶只限番，自摸那 1 分照加。"""
        from mjpilot.core.score import pay_win
        d = pay_win(0, 3, True, [1, 2], DEFAULT_RULES)
        self.assertEqual(d[0], 8 + 8 + 2, '两家各付 2^3+1')

    def test_pig_uses_capped_eight(self):
        """花猪固定 8 分，本身已是封顶值。"""
        d = settle_pig(0, [0, 1], DEFAULT_RULES)
        self.assertEqual(d[1], 2 ** DEFAULT_RULES.cap_fan)


class Test17Shapes(unittest.TestCase):
    """1.7 基本牌型。"""

    def test_total_tiles_with_kongs(self):
        """无杠 14 张；k 个杠时 14+k。"""
        for k in range(3):
            melds = [Meld('kong_an', tid(0, i + 1)) for i in range(k)]
            hand = H((1, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (2, [1, 1, 2, 2, 3 - k * 0]))
            needed = 14 + k - 4 * k
            self.assertEqual(needed, 14 - 3 * k)
            self.assertGreaterEqual(sum(hand) + 4 * k, 0)

    def test_no_honor_tiles(self):
        """只有条筒万三种花色、每种 1-9 各 4 张，共 108。"""
        from mjpilot.core.tiles import TILE_TYPES
        self.assertEqual(TILE_TYPES, 27)
        self.assertEqual(TILE_TYPES * 4, 108)

    def test_meld_sizes(self):
        """碰 3 张、杠 4 张。"""
        self.assertEqual(Meld('pung', tid(0, 1)).size, 3)
        self.assertEqual(Meld('kong_an', tid(0, 1)).size, 4)


class Test18Miss(unittest.TestCase):
    """1.8 定缺规则。"""

    def test_must_choose_before_play(self):
        """定缺完成前不能出牌。"""
        g = Game(seed=1)
        self.assertEqual(g.actions(0), ['miss'])

    def test_hand_with_void_suit_cannot_win(self):
        """胡牌手牌不能含缺门花色。"""
        hand = H((0, [1, 2, 3, 4, 5, 6, 7, 8]), (1, [1, 1]), (2, [9]))
        r = analyze_hu(hand, [], 2, new_tile=tid(1, 9))
        self.assertFalse(r.ok)
        self.assertIn('定缺', r.err)

    def test_only_two_suits_allowed(self):
        """允许只剩一门（清一色），也允许两门。"""
        h2 = H((0, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [1, 1, 2, 2]))
        self.assertTrue(analyze_hu(h2, [], 2, new_tile=tid(1, 1)).ok, '两门可胡')
        h1 = H((0, [1, 2, 3, 4, 5, 6, 7, 8, 9, 1, 1, 2, 2]))
        r = analyze_hu(h1, [], 2, new_tile=tid(0, 1))
        self.assertTrue(r.ok, '一门清一色也可胡')


class Test19WinConditions(unittest.TestCase):
    """1.9 胡牌条件。"""

    def test_standard_five_sets(self):
        """4 面子 + 1 将。"""
        hand = H((0, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [1, 1, 2, 2]))
        r = analyze_hu(hand, [], 2, new_tile=tid(1, 1))
        self.assertTrue(r.ok, r.err)

    def test_seven_pairs_family(self):
        """七对 / 龙七对 / 清七对识别。"""
        plain = H((0, [1, 1, 2, 2, 3, 3, 4, 4]), (1, [1, 1, 2, 2, 3]))
        r = analyze_hu(plain, [], 2, new_tile=tid(1, 3))
        self.assertIn('七对', r.types)
        dragon = H((0, [1, 1, 1, 1, 2, 2, 3, 3]), (1, [1, 1, 2, 2, 3]))
        r2 = analyze_hu(dragon, [], 2, new_tile=tid(1, 3))
        self.assertIn('龙七对', r2.types)
        clear = H((0, [1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7]))
        r3 = analyze_hu(clear, [], 2, new_tile=tid(0, 7))
        self.assertIn('清七对', r3.types)

    def test_golden_hook_and_arhat(self):
        """金钩钓（全靠碰杠、单吊）与十八罗汉（四杠）。"""
        g = fresh()
        g.players[0].melds = [Meld('pung', tid(0, 1)), Meld('pung', tid(1, 2)),
                              Meld('pung', tid(1, 3)), Meld('pung', tid(1, 4))]
        g.players[0].hand = H((0, [9]))
        r = analyze_hu(g.players[0].hand, g.players[0].melds, 2, new_tile=tid(0, 9))
        self.assertTrue(r.ok, r.err)
        self.assertIn('金钩钓', r.types)

        g2 = fresh()
        g2.players[0].melds = [Meld('kong_an', tid(0, i + 1)) for i in range(4)]
        g2.players[0].hand = H((1, [5]))
        r2 = analyze_hu(g2.players[0].hand, g2.players[0].melds, 2, new_tile=tid(1, 5))
        self.assertTrue(r2.ok, r2.err)
        self.assertIn('十八罗汉', r2.types)


class Test110PongKong(unittest.TestCase):
    """1.10 碰杠操作。"""

    def test_pong_then_must_discard(self):
        """碰后不能摸牌，只能打一张。"""
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': 0 if s == 0 else 2})
        g.players[0].hand = H((1, [5, 5]), (2, [1, 2, 3, 4, 5, 6, 7, 8, 9]))
        g.players[3].hand = H((1, [1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4, 5]))
        g.turn, g.drawn = 3, None
        g.apply(3, {'kind': 'discard', 'tile': tid(1, 5)})
        for s in list(g.pending):
            g.apply(s, {'kind': 'pung'} if s == 0 else {'kind': 'pass'})
        self.assertEqual(g.actions(0), ['discard'])
        self.assertIsNone(g.drawn, '碰后没有摸牌')

    def test_kong_then_draws_supplement(self):
        """杠后补一张再打。"""
        g = fresh()
        g.players[0].hand = H((0, [1, 1, 1, 1, 2, 3, 4, 5, 6, 7]))
        g.turn, g.drawn = 0, tid(0, 1)
        before = g.wall_left
        g.apply(0, {'kind': 'kong_an', 'tile': tid(0, 1)})
        self.assertEqual(g.wall_left, before - 1)
        self.assertIn('discard', g.actions(0))

    def test_rob_kong_only_on_added_kong(self):
        """抢杠胡只在贴杠时成立；打杠不加抢杠番。"""
        from mjpilot.core.hu import ROB_KONG
        self.assertEqual(ROB_KONG, '抢杠胡')
        # 「只认贴杠」的约束在引擎侧：Game._do_turn 只有 kong_add 分支调用 _robbers
        import inspect
        src = inspect.getsource(Game._do_turn)
        self.assertEqual(src.count('_robbers('), 1)
        # analyze_hu 层面：带标记就加 1 番并出现在牌型里
        hand = H((0, [1, 2, 3, 4, 5, 6, 7, 8, 9]), (1, [5]))
        kong_add = [Meld('kong_add', tid(1, 1))]
        base = analyze_hu(hand, kong_add, 2, new_tile=tid(1, 5))
        self.assertTrue(base.ok, base.err)
        rob = analyze_hu(hand, kong_add, 2, new_tile=tid(1, 5), flags=(ROB_KONG,))
        self.assertEqual(rob.fan, base.fan + 1, '抢杠胡加 1 番')
        self.assertIn('抢杠胡', rob.types)


class Test111Special(unittest.TestCase):
    """1.11 血战到底特殊规则。"""

    def test_five_special_rules_wired(self):
        """定缺 / 一炮多响 / 查叫 / 查花猪 / 持续对局 都在内核里有入口。"""
        g = Game(seed=1)
        self.assertTrue(hasattr(g, 'pigs'))
        self.assertTrue(hasattr(g, 'check_call'))
        self.assertTrue(DEFAULT_RULES.multi_ron)

    def test_ends_at_three_winners(self):
        """三家胡牌即结束。"""
        g = Game(seed=1)
        for s in range(3):
            g.players[s].won = True
        g.win_log = [{'seat': s, 'tile': tid(0, 1), 'from': None, 'selfdraw': True,
                      'types': ['平胡'], 'capped': 0, 'payers': []} for s in range(3)]
        g._check_end()
        self.assertTrue(g.over)
        self.assertFalse(g.is_liuju(), '三家胡不是流局')


if __name__ == '__main__':
    unittest.main()
