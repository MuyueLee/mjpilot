"""换三张：发牌后定缺前的三方同花色交换。"""
import json
import os
import tempfile
import unittest
from dataclasses import replace

from mjpilot.agents.base import hand_counts
from mjpilot.agents.rule_ai import make_agent
from mjpilot.core.errors import Err
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.core.state import Game
from mjpilot.core.tiles import tname


def _pick_same_suit(hand_counts_map):
    """从某花色 >=3 张的一门取前三张。"""
    for suit in range(3):
        tiles = [t for t in range(suit * 9, suit * 9 + 9)
                 for _ in range(hand_counts_map[t])]
        if len(tiles) >= 3:
            return tiles[:3]
    raise AssertionError('手牌中没有任何一门 >=3 张')


class TestExchangeThree(unittest.TestCase):
    def setUp(self):
        self.rules = replace(DEFAULT_RULES, exchange_three=True)

    def test_disabled_starts_at_miss(self):
        g = Game(seed=1)
        self.assertEqual(g.phase, 'miss')
        self.assertEqual(g.actions(0), ['miss'])

    def test_enabled_starts_at_exchange_with_dealer_14(self):
        g = Game(seed=1, rules=self.rules)
        self.assertEqual(g.phase, 'exchange')
        self.assertEqual(g.wall_left, 55)
        self.assertEqual([p.hand_count for p in g.players], [14, 13, 13, 13])
        for seat in range(4):
            self.assertEqual(g.actions(seat), ['exchange'])

    def test_exchange_rejects_wrong_count_and_mixed_suit(self):
        g = Game(seed=1, rules=self.rules)
        h = g.players[0].hand
        tiles = [t for t in range(27) for _ in range(h[t])]
        suit0 = [t for t in tiles if t // 9 == 0]
        suit1 = [t for t in tiles if t // 9 == 1]
        if not suit0 or not suit1:
            self.skipTest('该种子未同时持有条/筒')
        with self.assertRaises(Err) as cm:
            g.apply(0, {'kind': 'exchange', 'tiles': suit0[:2]})
        self.assertEqual(cm.exception.code, 'E_BAD_EXCHANGE')
        with self.assertRaises(Err) as cm:
            g.apply(0, {'kind': 'exchange', 'tiles': suit0[:2] + suit1[:1]})
        self.assertEqual(cm.exception.code, 'E_BAD_EXCHANGE')
        with self.assertRaises(Err):
            g.apply(0, {'kind': 'exchange', 'tiles': [99, 99, 99]})
        self.assertEqual(g.phase, 'exchange')
        self.assertIsNone(g.players[0].exchange_tiles)

    def test_selection_not_revealed_and_no_change_until_all_four(self):
        g = Game(seed=1, rules=self.rules)
        before = [list(p.hand) for p in g.players]
        offers = []
        for seat in range(4):
            pick = _pick_same_suit(before[seat])
            offers.append(pick)
            g.apply(seat, {'kind': 'exchange', 'tiles': pick})
            if seat < 3:
                self.assertEqual(g.phase, 'exchange')
                self.assertEqual([g.players[s].hand for s in range(4)], before)
                other_view = g.view((seat + 1) % 4)
                self.assertNotIn('exchange_selected', other_view['players'][seat])
                self.assertEqual(g.events[-1]['e'], 'exchange_set')
                self.assertNotIn('tiles', g.events[-1])
        self.assertEqual(g.phase, 'miss')
        for seat in range(4):
            expected = list(before[seat])
            for t in offers[seat]:
                expected[t] -= 1
            for t in offers[(seat - 1) % 4]:
                expected[t] += 1
            self.assertEqual(g.players[seat].hand, expected,
                             f'座位 {seat} 应收到上家的换牌')
        done = [e for e in g.events if e.get('e') == 'exchange_done'][0]
        self.assertEqual(done['direction'], 'next')
        self.assertNotIn('tiles', done)
        for seat in range(4):
            self.assertEqual(g.actions(seat), ['miss'])

    def test_exchange_then_dingque_and_play(self):
        g = Game(seed=7, rules=self.rules)
        for seat in range(4):
            pick = _pick_same_suit(g.players[seat].hand)
            g.apply(seat, {'kind': 'exchange', 'tiles': pick})
        self.assertEqual(g.phase, 'miss')
        # 换到的牌进入手牌，可在定缺时重新评估
        for seat in range(4):
            g.apply(seat, {'kind': 'miss', 'suit': seat % 3})
        self.assertEqual(g.phase, 'play')
        self.assertIn('discard', g.actions(g.dealer))

    def test_repeated_exchange_rejected(self):
        g = Game(seed=1, rules=self.rules)
        pick = _pick_same_suit(g.players[0].hand)
        g.apply(0, {'kind': 'exchange', 'tiles': pick})
        self.assertEqual(g.actions(0), [])
        with self.assertRaises(Err) as cm:
            g.apply(0, {'kind': 'exchange', 'tiles': pick})
        self.assertEqual(cm.exception.code, 'E_NOT_YOUR_TURN')

    def test_all_levels_and_styles_pick_valid_exchange(self):
        for level in ('easy', 'normal', 'hard'):
            for style in ('efficiency', 'rational'):
                g = Game(seed=5, rules=self.rules)
                agent_for_seat = {}
                for seat in range(4):
                    agent_for_seat[seat] = make_agent(level, style=style)
                    action = agent_for_seat[seat].decide(g.view(seat))
                    self.assertEqual(action['kind'], 'exchange')
                    tiles = action['tiles']
                    self.assertEqual(len(tiles), 3)
                    self.assertEqual(len({t // 9 for t in tiles}), 1)
                    hc = hand_counts(g.view(seat))
                    for t in tiles:
                        hc[t] -= 1
                    self.assertTrue(all(x >= 0 for x in hc))
                    g.apply(seat, action)
                self.assertEqual(g.phase, 'miss')

    def test_bridge_option_and_preview(self):
        from mjpilot.android_bridge import Table, create_table, debug_preview

        s = json.loads(debug_preview('exchange'))
        self.assertEqual(s['phase'], 'exchange')
        self.assertEqual(s['actions'], ['exchange'])
        self.assertEqual(len(s['hand']), 13)

        d = tempfile.mkdtemp()
        try:
            t = Table(d, level='easy', seed=20261222, exchange_three=True)
            state = json.loads(t.state())
            self.assertEqual(state['phase'], 'exchange')
            state2 = json.loads(t.auto_step())
            self.assertEqual(state2['phase'], 'miss')
            self.assertEqual(state2['actions'], ['miss'])
            self.assertEqual(len(state2['hand']) >= 13, True)
            # create_table 的开关同样生效
            state3 = json.loads(create_table(d, level='easy', seed=1, exchange_three=True))
            self.assertEqual(state3['phase'], 'exchange')
        finally:
            try:
                os.remove(os.path.join(d, 'ai_profiles.json'))
            except OSError:
                pass

    def test_server_room_exchange_flag(self):
        from mjpilot.net.server import Server

        srv = Server(DEFAULT_RULES)
        room_id = srv.create_room('owner', exchange_three=True)
        room = srv.rooms[room_id]
        self.assertTrue(room.rules.exchange_three)
        game = srv._make_game(1, room)
        self.assertEqual(game.phase, 'exchange')

    def test_cli_parse_exchange(self):
        from mjpilot.cli.input import parse_exchange, prompt

        hand = [0, 0, 1, 9, 10]
        act = parse_exchange('1,2,3', hand)
        self.assertEqual(act['tiles'], [0, 0, 1])
        self.assertIn('换三张', prompt(['exchange'], len(hand)))
        with self.assertRaises(Err):
            parse_exchange('3,4,5', hand)
        with self.assertRaises(Err):
            parse_exchange('1,1,2', hand)


if __name__ == '__main__':
    unittest.main()
