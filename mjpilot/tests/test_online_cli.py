"""联网 CLI 纯函数：snap -> view 的字段与隐私边界。"""
import sys, unittest
sys.path.insert(0, '.')
from mjpilot.cli.online import view_from_snap
from mjpilot.cli.render import render
from mjpilot.cli.width import dwidth

SNAP = {
    'room': '3F2A', 'seat': 1, 'you': 1, 'status': 'playing',
    'game': {
        'round': 2, 'wall_left': 54, 'turn': 1, 'phase': 'play',
        'river': [0, 9, 18],
        'actions': ['discard'],
        'players': [
            {'seat': 0, 'nick': 'A', 'hand_count': 13, 'meld_count': 0, 'missing': 1, 'won': False},
            {'seat': 1, 'nick': 'B', 'hand_count': 11, 'meld_count': 3, 'missing': 2, 'won': False},
            {'seat': 2, 'nick': 'C', 'hand_count': 10, 'meld_count': 4, 'missing': 2, 'won': False},
            {'seat': 3, 'nick': 'D', 'hand_count': 13, 'meld_count': 0, 'missing': 0, 'won': False},
        ],
        'me': {'seat': 1, 'hand': [1, 1, 0, 0, 0, 0, 0, 0, 0] + [0] * 18,
               'hand_count': 11, 'meld_count': 3, 'missing': 2, 'residue': 0,
               'melds': [{'kind': 'pung', 'tile': 1}]},
    },
}


class TestSnapToView(unittest.TestCase):
    def test_totals(self):
        v = view_from_snap(SNAP)
        p = v['players'][1]
        self.assertEqual(p['hand_count'] + p['meld_count'], 14)
        self.assertEqual(v['players'][2]['hand_count'] + v['players'][2]['meld_count'], 14)

    def test_others_have_no_residue(self):
        v = view_from_snap(SNAP)
        self.assertIsNone(v['players'][0]['missing_residue'])
        self.assertIsNotNone(v['me']['missing_residue'])

    def test_melds_spelled_out(self):
        v = view_from_snap(SNAP)
        self.assertEqual(v['me']['melds'][0]['kind_cn'], '碰')

    def test_hand_is_ids(self):
        v = view_from_snap(SNAP)
        self.assertEqual(v['me']['hand'], [0, 1])

    def test_render_width(self):
        v = view_from_snap(SNAP)
        for line in render(v, 120):
            self.assertEqual(dwidth(line), 120)


if __name__ == '__main__':
    unittest.main()


class TestAnnounce(unittest.TestCase):
    def test_announce_lines(self):
        import io
        from contextlib import redirect_stdout
        from mjpilot.cli.online import _announce
        cases = [
            ({'e': 'discard', 'seat': 1, 'tile': 3}, '打'),
            ({'e': 'win', 'seat': 2, 'types': ['平胡'], 'capped': 0}, '胡了'),
            ({'e': 'trust', 'seat': 3, 'on': True}, '托管'),
            ({'e': 'claim_req', 'seat': 0, 'tile': 5, 'options': ['pung', 'pass']}, '碰'),
            ({'e': 'miss_set', 'seat': 1, 'suit': 2}, '定缺'),
        ]
        for ev, word in cases:
            out = io.StringIO()
            with redirect_stdout(out):
                _announce(ev, False)
            self.assertIn(word, out.getvalue(), ev)

    def test_unknown_event_silent(self):
        import io
        from contextlib import redirect_stdout
        from mjpilot.cli.online import _announce
        out = io.StringIO()
        with redirect_stdout(out):
            _announce({'e': 'deal'}, False)
        self.assertEqual(out.getvalue(), '')


class TestCountdown(unittest.TestCase):
    def test_window_left_passthrough(self):
        snap = {**SNAP, 'game': {**SNAP['game'], 'window_left': 5}}
        v = view_from_snap(snap)
        self.assertEqual(v['window_left'], 5)

    def test_render_note_in_hint(self):
        from mjpilot.cli.render import render
        v = view_from_snap(SNAP)
        lines = render(v, 120, note='倒计时 5s')
        self.assertIn('倒计时 5s', '\n'.join(lines))
        for line in lines:
            self.assertEqual(dwidth(line), 120)
