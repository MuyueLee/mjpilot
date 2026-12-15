import unittest, sys
sys.path.insert(0, '.')
from mjpilot.cli.render import render, river_lines, tile_art, row
from mjpilot.cli.width import dwidth

V = {'room': '3F2A', 'round': 2, 'wall_left': 54, 'your_turn': True,
     'players': [{'seat_cn': '东', 'nick': 'a', 'hand_count': 13, 'meld_count': 0, 'total': 13,
                  'missing_cn': 'G', 'missing_residue': None, 'melds': [], 'hosted': False}],
     'river': [i % 27 for i in range(20)],
     'me': {'seat_cn': '南', 'nick': 'me', 'hand_count': 10, 'meld_count': 3, 'total': 14,
            'missing_cn': 'W', 'missing_residue': 0, 'melds': [{'kind_cn': '碰', 'tile': 10}],
            'hand': [i % 27 for i in range(14)]}}

class TestRender(unittest.TestCase):
    def test_all_lines_width(self):
        for line in render(V, 120):
            self.assertEqual(dwidth(line), 120, line)

    def test_compact_fits(self):
        lines = render({**V, 'me': {**V['me'], 'hand': [i % 27 for i in range(14)]}}, 120)
        self.assertTrue(all(dwidth(l) <= 120 for l in lines))

    def test_river_wrap_39(self):
        lines = river_lines([i % 27 for i in range(45)], 116)
        self.assertEqual(len(lines), 2)
        self.assertTrue(all(dwidth(l) <= 116 for l in lines))

    def test_river_shows_all_tiles(self):
        river = [i % 27 for i in range(130)]
        lines = river_lines(river, 116)
        joined = ''.join(lines)
        self.assertEqual(joined.count('T') + joined.count('G') + joined.count('W'), 130,
                         '牌河应全量显示，不再折叠')

    def test_river_wraps_by_width(self):
        river = [i % 27 for i in range(60)]
        narrow = river_lines(river, 30)
        wide = river_lines(river, 120)
        self.assertGreater(len(narrow), len(wide))

    def test_tile_art_height(self):
        self.assertEqual(len(tile_art(0)), 6)
        self.assertTrue(all(dwidth(l) == 11 for l in tile_art(0)))

    def test_row_width(self):
        self.assertEqual(dwidth(row('牌河', 120)), 120)

    def test_settle_fold_and_lines(self):
        lines = render(V, 120, settle_summary='本局: 东 +14', settle_lines=[])
        self.assertIn('本局: 东 +14', '\n'.join(lines))
        lines2 = render(V, 120, settle_summary='本局: 东 +14', settle_lines=['花猪 西 赔 8'])
        self.assertIn('花猪 西 赔 8', '\n'.join(lines2))
        self.assertTrue(all(dwidth(l) == 120 for l in lines2))

if __name__ == '__main__':
    unittest.main()


class TestConsole(unittest.TestCase):
    def test_init_console_idempotent(self):
        from mjpilot.cli.tty import init_console, describe
        a = init_console()
        b = init_console()
        self.assertEqual(set(a), set(b))
        self.assertIn('UTF-8', describe())

    def test_utf8_enabled(self):
        from mjpilot.cli.tty import init_console, ENABLED
        init_console()
        self.assertTrue(ENABLED['utf8'])

    def test_is_windows_false_on_posix(self):
        import os
        from mjpilot.cli.tty import is_windows
        self.assertEqual(is_windows(), os.name == 'nt')
