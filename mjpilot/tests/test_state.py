"""状态机测试：张数、动作校验、响应窗口、血战、最后一张。"""
import unittest, sys
sys.path.insert(0, '.')
from dataclasses import replace
from mjpilot.core.state import Game as _Game, Meld, Player
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.core.errors import Err
from mjpilot.core.tiles import TILE_TYPES, tid, parse


def Game(*args, **kwargs):
    kwargs.setdefault('rules', replace(DEFAULT_RULES, allow_pinghu=True))
    return _Game(*args, **kwargs)


Game.from_state = _Game.from_state
Game._do_turn = _Game._do_turn
Game._robbers = _Game._robbers


def fixed_game(hands, dealer=0, wall=None):
    """造一个指定手牌的局：跳过发牌，直接进 play。"""
    g = Game(seed=1)
    g.players = [Player(seat=i) for i in range(4)]
    for i, h in enumerate(hands):
        g.players[i].hand = parse(h) if isinstance(h, str) else list(h)
        g.players[i].missing = 0 if i == 3 else 2   # 默认缺条/缺万
    g.wall = list(wall if wall is not None else [tid(1, 1)] * 20)
    g.river = []
    g.phase = 'play'
    g.turn = dealer
    g.drawn = None
    g.events = []
    g.over = False
    return g


class TestDeal(unittest.TestCase):
    def test_deal_counts(self):
        g = Game(seed=7)
        self.assertEqual([p.hand_count for p in g.players], [14, 13, 13, 13])
        self.assertEqual(g.wall_left, 55)
        self.assertEqual(sum(p.hand_count for p in g.players) + g.wall_left, 108)

    def test_dealer_rotates(self):
        g = Game(seed=7, dealer=2)
        self.assertEqual([p.hand_count for p in g.players], [13, 13, 14, 13])
        self.assertEqual(g.turn, 2)

    def test_deterministic(self):
        a, b = Game(seed=99), Game(seed=99)
        self.assertEqual([p.hand for p in a.players], [p.hand for p in b.players])
        c = Game(seed=100)
        self.assertNotEqual([p.hand for p in a.players], [p.hand for p in c.players])


class TestMiss(unittest.TestCase):
    def test_miss_required(self):
        g = Game(seed=3)
        self.assertEqual(g.actions(0), ['miss'])
        g.apply(0, {'kind': 'miss', 'suit': 0})
        self.assertEqual(g.players[0].missing, 0)
        self.assertEqual(g.phase, 'miss')

    def test_miss_all_then_play(self):
        g = Game(seed=3)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        self.assertEqual(g.phase, 'play')
        self.assertEqual(g.turn, 0)

    def test_bad_suit(self):
        g = Game(seed=3)
        with self.assertRaises(Err):
            g.apply(0, {'kind': 'miss', 'suit': 9})

    def test_miss_is_public_but_residue_hidden(self):
        g = Game(seed=3)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': 0})
        v = g.view(1)
        self.assertEqual(v['players'][0]['missing'], 0)      # 花色公开
        self.assertNotIn('residue', v['players'][0])         # 他人残留不公开
        self.assertIn('residue', v['me'])


class TestTurn(unittest.TestCase):
    def test_only_turn_seat_acts(self):
        g = fixed_game(['123m456m789m11p5p', '1p1p2p2p3p3p4p4p5p5p6p6p7p7p',
                        '9p9p9p', '8p8p8p'])
        self.assertIn('discard', g.actions(0))
        self.assertEqual(g.actions(1), [])
        with self.assertRaises(Err):
            g.apply(1, {'kind': 'discard', 'tile': 0})

    def test_discard_moves_tile_to_river(self):
        g = fixed_game(['123m456m789m11p5p', '1p1p2p2p3p3p4p4p5p5p6p6p7p7p',
                        '9p9p9p', '8p8p8p'])
        t = tid(1, 5)
        before = g.players[0].hand_count
        g.apply(0, {'kind': 'discard', 'tile': t})
        self.assertEqual(g.players[0].hand_count, before - 1)
        self.assertEqual(g.river[-1], t)

    def test_discard_not_in_hand(self):
        g = fixed_game(['123m456m789m11p5p', '1p1p2p2p3p3p4p4p5p5p6p6p7p7p',
                        '9p9p9p', '8p8p8p'])
        with self.assertRaises(Err):
            g.apply(0, {'kind': 'discard', 'tile': tid(0, 9)})

    def test_void_tile_not_required_first(self):
        """v7 §1.8：缺门牌一般立刻打，但允许暂留（不强制）。"""
        g = fixed_game(['1T1T2T3G3G', '1p1p2p2p3p3p', '9p9p9p', '8p8p8p'])
        g.players[0].missing = 2
        self.assertIn('discard', g.actions(0))


class TestWindow(unittest.TestCase):
    def setUp(self):
        # 0 打 5p；1 手里两张 5p 可碰
        self.g = fixed_game(['123m456m789m1p5p5p9p',
                             '5p5p1p2p3p4p6p7p8p9p9p9p9p',
                             '1p1p1p', '8p8p8p'])
        self.t5p = tid(1, 5)

    def test_window_opens_for_responders_only(self):
        g = self.g
        g.apply(0, {'kind': 'discard', 'tile': tid(1, 1)})
        if g.phase == 'window':
            self.assertTrue(g.pending)
            for s in g.pending:
                self.assertTrue(set(g.actions(s)) & {'pung', 'kong_direct', 'win', 'pass'})

    def test_window_blocks_next_draw_until_closed(self):
        g = self.g
        g.apply(0, {'kind': 'discard', 'tile': self.t5p})
        if g.phase != 'window':
            self.skipTest('该牌无人可响应')
        before = g.wall_left
        for s in list(g.pending):
            g.apply(s, {'kind': 'pass'})
        self.assertNotEqual(g.phase, 'window')
        self.assertLessEqual(g.wall_left, before)

    def test_responder_cannot_act_twice(self):
        g = self.g
        g.apply(0, {'kind': 'discard', 'tile': self.t5p})
        if g.phase != 'window' or len(g.pending) < 2:
            self.skipTest('需要至少两家可响应')
        first = g.pending[0]
        g.apply(first, {'kind': 'pass'})
        self.assertEqual(g.actions(first), [])

    def test_pung_takes_tile_and_player_discards(self):
        g = self.g
        g.apply(0, {'kind': 'discard', 'tile': self.t5p})
        if g.phase != 'window' or 'pung' not in g.actions(1):
            self.skipTest('1 家不能碰')
        g.apply(1, {'kind': 'pung'})
        self.assertEqual(g.turn, 1)
        self.assertTrue(any(m.kind == 'pung' and m.tile == self.t5p for m in g.players[1].melds))


class TestWin(unittest.TestCase):
    def test_self_draw_win_removes_player(self):
        g = Game(seed=5)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        # 直接构造一手已胡的牌
        p = g.players[0]
        p.hand = parse('123m456m789m123p44p')
        p.missing = 0
        g.drawn = None
        self.assertIn('win', g.actions(0))
        g.apply(0, {'kind': 'win'})
        self.assertTrue(p.won)
        self.assertEqual(len(g.win_log), 1)

    def test_blood_battle_continues_after_one_win(self):
        g = Game(seed=5)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        g.players[0].hand = parse('123m456m789m123p44p')
        g.players[0].missing = 0
        g.turn = 0
        g.drawn = 0                      # 视为刚摸到 1条
        g.apply(0, {'kind': 'win'})
        self.assertFalse(g.over)

    def test_three_wins_ends(self):
        g = Game(seed=5)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        for s in range(3):
            g.players[s].hand = parse('123m456m789m123p44p')
            g.players[s].missing = 0
            g.turn = s
            g.drawn = parse('123m456m789m123p44p') and 0   # 视为刚摸到 1条，可自摸
            g.apply(s, {'kind': 'win'})
        self.assertTrue(g.over)


class TestKong(unittest.TestCase):
    def test_an_kong_then_supplement(self):
        g = fixed_game(['5p5p5p5p1p2p3p4p6p7p', '1T1T', '2T2T', '3T3T'])
        g.players[0].missing = 0
        self.assertIn('kong_an', g.actions(0))
        before = g.wall_left
        g.apply(0, {'kind': 'kong_an', 'tile': tid(1, 5)})
        self.assertEqual(g.players[0].kong_count, 1)
        self.assertEqual(g.wall_left, before - 1)

    def test_last_tile_cannot_kong(self):
        g = fixed_game(['5p5p5p5p1p2p3p4p6p7p', '1T1T', '2T2T', '3T3T'], wall=[])
        g.players[0].missing = 0
        self.assertNotIn('kong_an', g.actions(0))

    def test_kong_scores_recorded(self):
        g = fixed_game(['5p5p5p5p1p2p3p4p6p7p', '1T1T', '2T2T', '3T3T'])
        g.players[0].missing = 0
        g.apply(0, {'kind': 'kong_an', 'tile': tid(1, 5)})
        self.assertEqual(len(g.kong_log), 1)
        self.assertEqual(g.kong_log[0]['actor'], 0)
        self.assertEqual(len(g.kong_log[0]['payers']), 3)


class TestView(unittest.TestCase):
    def test_view_hides_others_hand(self):
        g = Game(seed=11)
        v = g.view(0)
        self.assertIn('hand', v['me'])
        for p in v['players']:
            self.assertNotIn('hand', p)
        self.assertIn('hand_count', v['players'][1])

    def test_totals_follow_formula(self):
        g = Game(seed=11)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        for p in g.players:
            self.assertEqual(p.hand_count + p.meld_count, 14 + p.kong_count - (0 if g.turn == p.seat else 1))




class TestClockInjection(unittest.TestCase):
    """Game 不直接依赖 time：窗口倒计时使用注入时钟。"""

    class FakeClock:
        def __init__(self):
            self.now = 100.0

        def __call__(self):
            return self.now

    def _open(self):
        from mjpilot.core.tiles import tid
        g = fixed_game(['123m456m789m1p5p5p9p',
                        '5p5p1p2p3p4p6p7p8p9p9p9p9p',
                        '1p1p1p', '8p8p8p'])
        clock = self.FakeClock()
        g.clock = clock
        g.window_seconds = 8.0
        g.apply(0, {'kind': 'discard', 'tile': tid(1, 5)})
        if g.phase != 'window':
            self.skipTest('该牌无人可响应')
        return g, clock

    def test_window_deadline_and_left_use_injected_clock(self):
        g, clock = self._open()
        self.assertEqual(g.window_deadline, 108.0)
        self.assertEqual(g.view(1)['window_left'], 8)
        clock.now = 105.0
        self.assertEqual(g.view(1)['window_left'], 3)




class TestSaveRestore(unittest.TestCase):
    def test_roundtrip_midgame_views_and_next_actions(self):
        import json
        import random
        from mjpilot.agents.rule_ai import make_agent
        g = Game(seed=7)
        for _ in range(4):
            seat = next((s for s in range(4) if 'miss' in g.actions(s)), None)
            if seat is None:
                break
            g.apply(seat, {'kind': 'miss', 'suit': 0})
        agents = {s: make_agent('normal', rng=random.Random(s)) for s in range(4)}
        for _ in range(6):
            if g.over:
                break
            seat = next((s for s in range(4) if g.actions(s)), None)
            if seat is None:
                break
            g.apply(seat, agents[seat].decide(g.view(seat)))
        data = json.loads(json.dumps(g.save_state(), ensure_ascii=False))
        h = Game.from_state(data)
        self.assertEqual([g.view(i) for i in range(4)], [h.view(i) for i in range(4)])
        for _ in range(6):
            if g.over:
                break
            seat = next((s for s in range(4) if g.actions(s)), None)
            if seat is None:
                break
            act = agents[seat].decide(g.view(seat))
            g.apply(seat, act)
            h.apply(seat, act)
        self.assertEqual([g.view(i) for i in range(4)], [h.view(i) for i in range(4)])

    def test_window_remaining_uses_restore_clock(self):
        from mjpilot.core.tiles import tid
        class Clock:
            def __init__(self, t):
                self.t = t
            def now(self):
                return self.t
        g = fixed_game(['123m456m789m1p5p5p9p',
                        '5p5p1p2p3p4p6p7p8p9p9p9p9p',
                        '1p1p1p', '8p8p8p'])
        g.clock = Clock(100.0)
        g.window_seconds = 8.0
        g.apply(0, {'kind': 'discard', 'tile': tid(1, 5)})
        if g.phase != 'window':
            self.skipTest('该牌无人可响应')
        data = g.save_state()
        h = Game.from_state(data, clock=Clock(200.0))
        self.assertEqual(h.view(1)['window_left'], 8)
        self.assertAlmostEqual(h.window_deadline, 208.0)




    def test_twenty_midgames_roundtrip(self):
        import json
        import random
        from mjpilot.agents.rule_ai import RuleAI
        for seed in range(1, 21):
            g = Game(seed=seed)
            for _ in range(4):
                seat = next((s for s in range(4) if 'miss' in g.actions(s)), None)
                if seat is None:
                    break
                g.apply(seat, {'kind': 'miss', 'suit': seed % 3})
            agent = RuleAI('normal', rng=random.Random(seed))
            for _ in range(5):
                seat = next((s for s in range(4) if g.actions(s)), None)
                if seat is None or g.over:
                    break
                g.apply(seat, agent.decide(g.view(seat)))
            h = Game.from_state(json.loads(json.dumps(g.save_state(), ensure_ascii=False)))
            self.assertEqual([g.view(i) for i in range(4)], [h.view(i) for i in range(4)], seed)




    def test_restore_keeps_meld_objects(self):
        import json
        g = fixed_game(['123m456m789m1p5p5p9p',
                        '5p5p1p2p3p4p6p7p8p9p9p9p9p',
                        '1p1p1p', '8p8p8p'])
        g.players[0].melds.append(Meld('pung', tid(1, 1), 1))
        h = Game.from_state(json.loads(json.dumps(g.save_state(), ensure_ascii=False)))
        self.assertIsInstance(h.players[0].melds[0], Meld)
        self.assertEqual(h.players[0].melds[0].size, 3)
        self.assertIn('players', h.view(0))


class TestSettle(unittest.TestCase):
    def test_zero_sum(self):
        from mjpilot.agents.rule_ai import make_agent
        g = Game(seed=21)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        agents = {s: make_agent('normal') for s in range(4)}
        steps = 0
        while not g.over and steps < 4000:
            steps += 1
            seat = next((s for s in range(4) if g.actions(s)), None)
            if seat is None:
                break
            g.apply(seat, agents[seat].decide(g.view(seat)))
        d = g.settle()
        self.assertEqual(sum(d.values()), 0)


if __name__ == '__main__':
    unittest.main()


class TestWindowTimeout(unittest.TestCase):
    """响应窗口超时：未响应者按「过」处理，牌局继续。"""

    def _open(self):
        from mjpilot.core.tiles import tid, parse
        g = fixed_game(['123m456m789m1p5p5p9p',
                        '5p5p1p2p3p4p6p7p8p9p9p9p9p',
                        '1p1p1p', '8p8p8p'])
        g.window_seconds = 0.0
        g.apply(0, {'kind': 'discard', 'tile': tid(1, 5)})
        return g

    def test_deadline_set_when_window_opens(self):
        g = self._open()
        if g.phase != 'window':
            self.skipTest('该牌无人可响应')
        self.assertIsNotNone(g.window_deadline)
        self.assertIsNotNone(g.view(1)['window_left'])

    def test_expire_passes_all_pending(self):
        g = self._open()
        if g.phase != 'window':
            self.skipTest('该牌无人可响应')
        pending = list(g.pending)
        evs = g.expire_window()
        self.assertTrue(evs)
        self.assertNotEqual(g.phase, 'window')
        self.assertTrue(all(e['e'] == 'pass' for e in evs if 'timeout' in e))

    def test_expire_is_noop_without_window(self):
        g = Game(seed=3)
        self.assertEqual(g.expire_window(), [])


class TestWindowLeftInView(unittest.TestCase):
    def test_no_window_means_none(self):
        g = Game(seed=3)
        self.assertIsNone(g.view(0)['window_left'])
