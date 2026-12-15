"""v8：紧凑手牌两行对齐 + 颜色（Linux/Windows 兼容）。"""
import os, sys, unittest
sys.path.insert(0, '.')
from mjpilot.cli import color
from mjpilot.cli.render import hand_block, render, tile_colored
from mjpilot.cli.width import dwidth, strip_ansi


class _Tty:
    def isatty(self):
        return True


class _NoTty:
    def isatty(self):
        return False


def with_env(**env):
    import contextlib

    @contextlib.contextmanager
    def ctx():
        old = {k: os.environ.get(k) for k in env}
        try:
            for k, v in env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            yield
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    return ctx()


class TestHandBlock(unittest.TestCase):
    def setUp(self):
        color.disable()

    def tearDown(self):
        color.disable()

    def test_two_rows(self):
        lines = hand_block([0, 1, 10], 60)
        self.assertEqual(len(lines), 2)
        self.assertEqual(strip_ansi(lines[0]).split(), ['1', '2', '3'])
        self.assertEqual(strip_ansi(lines[1]).split(), ['1T', '2T', '2G'])

    def test_alignment(self):
        lines = hand_block(list(range(14)), 120)
        idx, tiles = strip_ansi(lines[0]), strip_ansi(lines[1])
        self.assertEqual(len(idx), len(tiles))
        for i in range(0, len(tiles), 3):
            col = tiles[i:i + 3]
            self.assertTrue(col.strip())

    def test_wrap_when_narrow(self):
        lines = hand_block(list(range(14)), 24)
        self.assertGreater(len(lines), 2, '窄屏应分块')

    def test_all_equal_width_per_block(self):
        for width in (30, 60, 120):
            lines = hand_block(list(range(14)), width)
            for i in range(0, len(lines), 2):
                self.assertEqual(dwidth(lines[i]), dwidth(lines[i + 1]) if i + 1 < len(lines) else dwidth(lines[i]))

    def test_empty(self):
        self.assertEqual(hand_block([], 60), ['（无手牌）'])

    def test_void_suit_dimmed(self):
        color.enable()
        try:
            plain = hand_block([0], 60, void=None)[1]
            dimmed = hand_block([0], 60, void=0)[1]
            self.assertNotEqual(plain, dimmed)
            self.assertIn('\033[2m', dimmed)
        finally:
            color.disable()


class TestColorDetection(unittest.TestCase):
    def tearDown(self):
        color.disable()

    def test_no_color_env_wins(self):
        with with_env(NO_COLOR='1', TERM='xterm'):
            self.assertFalse(color.detect(stream=_Tty()))

    def test_dumb_term_disables(self):
        with with_env(NO_COLOR=None, TERM='dumb'):
            self.assertFalse(color.detect(stream=_Tty()))

    def test_not_a_tty_disables(self):
        with with_env(NO_COLOR=None, TERM='xterm-256color'):
            self.assertFalse(color.detect(stream=_NoTty()))

    def test_flag_disables(self):
        with with_env(NO_COLOR=None, TERM='xterm-256color'):
            self.assertFalse(color.detect(no_color_flag=True, stream=_Tty()))

    def test_enables_when_clean(self):
        with with_env(NO_COLOR=None, TERM='xterm-256color'):
            if os.name == 'nt':
                self.skipTest('Windows 需真实 VT 控制台')
            self.assertTrue(color.detect(stream=_Tty()))

    def test_paint_noop_when_disabled(self):
        color.disable()
        self.assertEqual(color.paint('x', 'red'), 'x')

    def test_paint_wraps_when_enabled(self):
        color.enable()
        try:
            self.assertEqual(color.paint('x', 'red'), '\033[31mx\033[0m')
        finally:
            color.disable()


class TestWidthIgnoresAnsi(unittest.TestCase):
    def test_dwidth_strips(self):
        color.enable()
        try:
            s = color.paint('东2G', 'green')
            self.assertEqual(dwidth(s), 4)
        finally:
            color.disable()

    def test_fit_keeps_reset(self):
        from mjpilot.cli.width import fit
        color.enable()
        try:
            s = color.paint('东2G南4T', 'green')
            out = fit(s, 6)
            self.assertTrue(out.endswith('\033[0m'))
            self.assertLessEqual(dwidth(out), 6)
        finally:
            color.disable()

    def test_render_width_holds_with_color(self):
        color.enable()
        try:
            v = {'room': 'L', 'round': 1, 'wall_left': 8, 'your_turn': True,
                 'players': [{'seat_cn': '东', 'nick': '你', 'hand_count': 3,
                              'meld_count': 0, 'total': 3, 'missing_cn': '条',
                              'missing_residue': 1, 'melds': [], 'won': False,
                              'hosted': False, 'rel': '你'}],
                 'river': [0, 10], 'river_rows': [[(0, 0, ''), (1, 10, '碰', 0)]],
                 'me': {'seat_cn': '东', 'nick': '你', 'hand_count': 3,
                        'meld_count': 0, 'total': 3, 'missing_cn': '条',
                        'missing_residue': 1, 'melds': [], 'hand': [0, 10, 20]}}
            for line in render(v, 120):
                self.assertEqual(dwidth(line), 120, repr(line[:60]))
        finally:
            color.disable()


if __name__ == '__main__':
    unittest.main()
