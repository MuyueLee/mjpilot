"""平胡开关：默认不允许平胡；开启后恢复 v7 的平胡牌型。"""
import json
import unittest

from mjpilot.bridge.session import Table, create_table
from mjpilot.core.hu import analyze_hu, waiting
from mjpilot.core.rules import DEFAULT_RULES, Rules
from mjpilot.core.state import Game
from mjpilot.net.server import Server


TIAO, TONG, WAN = 0, 1, 2
FLAT = "1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to 1to 5to 5to"


def hand(text):
    sfx_suit = {"ti": TIAO, "to": TONG, "w": WAN}
    out = [0] * 27
    for tok in text.split():
        sfx = tok[-2:] if tok[-2:] in ("ti", "to") else tok[-1]
        out[sfx_suit[sfx] * 9 + int(tok[: -len(sfx)]) - 1] += 1
    return out


class TestPinghuSwitch(unittest.TestCase):
    def test_default_is_off(self):
        self.assertFalse(DEFAULT_RULES.allow_pinghu)

    def test_plain_hand_can_be_toggled(self):
        h = hand(FLAT)
        off = analyze_hu(h, [], WAN, allow_pinghu=False)
        self.assertFalse(off.ok)
        self.assertIn("平胡", off.err)
        on = analyze_hu(h, [], WAN, allow_pinghu=True)
        self.assertTrue(on.ok)
        self.assertEqual(on.types, ["平胡"])
        self.assertEqual(on.capped, 0)

    def test_special_hand_still_wins_when_pinghu_off(self):
        clear = hand("1w 2w 3w 4w 5w 6w 7w 8w 9w 2w 3w 4w 5w 5w")
        r = analyze_hu(clear, [], TIAO, allow_pinghu=False)
        self.assertTrue(r.ok)
        self.assertNotIn("平胡", r.types)

    def test_waiting_honors_flag(self):
        thirteen = hand("1ti 2ti 3ti 4ti 5ti 6ti 7ti 8ti 9ti 1to 1to 1to 5to")
        five_tong = 9 + 5 - 1
        self.assertIn(five_tong, waiting(thirteen, [], WAN))
        self.assertNotIn(five_tong, waiting(thirteen, [], WAN, allow_pinghu=False))

    def test_game_default_rejects_pinghu_and_allows_with_rule(self):
        def opening(rules):
            g = Game(seed=5, rules=rules)
            g.phase = "play"
            g.players[0].missing = WAN
            g.players[0].hand = hand(FLAT)
            g.drawn = None
            return g.actions(0)

        self.assertNotIn("win", opening(DEFAULT_RULES))
        self.assertIn("win", opening(Rules(allow_pinghu=True)))

    def test_table_roundtrips_setting(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            t = Table(d, level="easy", seed=5, allow_pinghu=True)
            self.assertTrue(t.save_state()["allow_pinghu"])
            restored = Table.from_state(t.save_state(), data_dir=d)
            self.assertTrue(restored.game.rules.allow_pinghu)
            s = json.loads(create_table(d, level="easy", seed=5, allow_pinghu=True))
            self.assertIn("actions", s)

    def test_server_room_flag(self):
        srv = Server(DEFAULT_RULES)
        room_off = srv.create_room("owner")
        room_on = srv.create_room("owner2", allow_pinghu=True)
        self.assertFalse(srv.rooms[room_off].rules.allow_pinghu)
        self.assertTrue(srv.rooms[room_on].rules.allow_pinghu)


if __name__ == "__main__":
    unittest.main()
