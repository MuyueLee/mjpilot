"""禁平胡只限制零番接炮，自摸和有番的胡牌仍然有效。"""
import tempfile
import unittest

from mjpilot.bridge.session import Table
from mjpilot.core.rules import Rules
from mjpilot.core.score import settle
from mjpilot.core.tiles import tid
from mjpilot.tests.test_special_hands import H, fresh


class NoPingHuTests(unittest.TestCase):
    def setUp(self):
        self.g = fresh()
        self.p = self.g.players[0]
        self.p.hand = H((0, range(1, 10)), (1, [1, 1, 1, 5, 5]))
        self.p.draws = 2
        self.tile = tid(1, 5)
        self.g.drawn = self.tile

    def test_plain_selfdraw(self):
        g = self.g
        self.assertIn('win', g.actions(0))
        g.rules = Rules(no_ping_hu=True)
        self.assertIn('win', g.actions(0))
        g.apply(0, 'win')
        self.assertTrue(g.win_log[0]['selfdraw'])
        self.assertEqual(g.win_log[0]['fan'], 0)
        delta = settle(winners=g.win_log, players=[0, 1, 2, 3], rules=g.rules)
        self.assertEqual(delta, {0: 6, 1: -2, 2: -2, 3: -2})

    def test_kong_draw(self):
        g = self.g
        g.rules = Rules(no_ping_hu=True)
        self.p.kong_draw = True
        self.assertIn('win', g.actions(0))
        g.apply(0, 'win')
        self.assertTrue(self.p.won)
        self.assertGreater(g.win_log[0]["fan"], 0)

    def test_root(self):
        self.g.rules = Rules(no_ping_hu=True)
        self.p.hand = H((0, [1, 1, 1, 1, 2, 3, 4, 5, 6]), (1, [1, 1, 1, 5, 5]))
        self.assertIn('win', self.g.actions(0))

    def test_first_turn_needs_valid_hand(self):
        self.g.rules = Rules(no_ping_hu=True)
        self.p.draws = 0
        self.assertIn('win', self.g.actions(0))
        self.p.hand[self.tile] -= 1
        self.p.hand[tid(1, 8)] += 1
        self.assertNotIn('win', self.g.actions(0))

    def test_discard_check_call_last_tile_and_rob_kong(self):
        g = self.g
        self.p.hand[self.tile] -= 1
        self.assertIn('win', g._responses(0, self.tile, 1))
        self.assertEqual(g.max_theory_fan(0), 0)
        g.rules = Rules(no_ping_hu=True)
        self.assertNotIn('win', g._responses(0, self.tile, 1))
        self.assertIsNone(g.max_theory_fan(0))
        self.assertIn(0, g._robbers(1, self.tile))
        g.players[1].last_draw_was_end = True
        self.assertIn('win', g._responses(0, self.tile, 1))

    def test_session(self):
        with tempfile.TemporaryDirectory() as d:
            data = Table(d, seed=42, no_ping_hu=True).save_state()
            restored = Table.from_state(data)
            self.assertTrue(restored.no_ping_hu and restored.game.rules.no_ping_hu)
            del data['no_ping_hu'], data['game']['rules']['no_ping_hu']
            legacy = Table.from_state(data)
            self.assertFalse(legacy.no_ping_hu or legacy.game.rules.no_ping_hu)
