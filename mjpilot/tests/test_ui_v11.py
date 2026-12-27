"""v11：结算牌面按算番成搭展示 —— 手牌/碰/杠/已胡分开，胡牌单独列出。"""
import sys, unittest
sys.path.insert(0, '.')
from mjpilot.core.state import Game
from mjpilot.core.tiles import tid, parse as parse_hand
from mjpilot.core.hu import decompose
from mjpilot.agents.rule_ai import make_agent
from mjpilot.cli import color
from mjpilot.cli.render import _tile_report, render, settle_board, MIN_WIDTH
from mjpilot.cli.solo import build_view
from mjpilot.cli.width import dwidth


def play(seed, limit=4000):
    g = Game(seed=seed)
    a = {s: make_agent('normal') for s in range(4)}
    for _ in range(limit):
        seat = next((s for s in range(4) if g.actions(s)), None)
        if seat is None or g.over:
            break
        g.apply(seat, a[seat].decide(g.view(seat)))
    return g


class TestDecompose(unittest.TestCase):
    def test_counts_preserved(self):
        """拆出来的张数 = 手牌张数（胡牌张已单列，不再参与）。"""
        for seed in range(6):
            g = play(seed)
            for w in g.win_log:
                p = g.players[w['seat']]
                groups = decompose(p.hand, p.melds, p.missing, win_tile=w['tile'])
                if not groups:
                    continue
                self.assertEqual(sum(len(x) for x in groups), p.hand_count,
                                 f'seed{seed} seat{w["seat"]} {groups}')

    def test_only_one_copy_of_win_tile_removed(self):
        """胡牌张只取走一张；手里原本还有同款牌时应当保留。"""
        for seed in range(6):
            g = play(seed)
            for w in g.win_log:
                p = g.players[w['seat']]
                groups = decompose(p.hand, p.melds, p.missing, win_tile=w['tile'])
                flat = [t for grp in groups for t in grp]
                self.assertEqual(flat.count(w['tile']), p.hand[w['tile']],
                                 f'seed{seed} 胡张 {w["tile"]} 的剩余张数应与手牌一致')

    def test_groups_sorted_by_suit_rank(self):
        for seed in range(6):
            g = play(seed)
            for w in g.win_log:
                p = g.players[w['seat']]
                groups = decompose(p.hand, p.melds, p.missing, win_tile=w['tile'])
                keys = [(grp[0] // 9, (grp[0] % 9) + 1) for grp in groups]
                self.assertEqual(keys, sorted(keys), groups)

    def test_contains_melds(self):
        """真胡牌里至少有一组成 3 张（顺子或刻子）。"""
        hit = False
        for seed in range(12):
            g = play(seed)
            for w in g.win_log:
                p = g.players[w['seat']]
                groups = decompose(p.hand, p.melds, p.missing, win_tile=w['tile'])
                if any(len(grp) == 3 for grp in groups):
                    hit = True
        self.assertTrue(hit, '成搭里应出现 3 张一组的面子')


class TestTileReport(unittest.TestCase):
    def _p(self, **kw):
        base = {'seat': 0, 'seat_cn': '东', 'nick': '你', 'missing': 2,
                'melds': []}
        base.update(kw)
        return base

    def test_sections_present(self):
        hand = [tid(2, 4), tid(2, 5), tid(2, 6), tid(1, 7), tid(1, 8),
                tid(1, 9), tid(0, 1), tid(0, 1)]
        p = self._p(hand=hand, melds=[
            {'kind': 'pung', 'tile': tid(1, 4), 'kind_cn': '碰'},
            {'kind': 'kong_direct', 'tile': tid(0, 1), 'kind_cn': '杠'}])
        wins = {0: {'seat': 0, 'tile': tid(0, 6), 'selfdraw': False, 'from_cn': '北家'}}
        text = ' '.join(_tile_report(p, wins, 200))
        self.assertIn('手牌：', text)
        self.assertIn('碰: ', text)
        self.assertIn('杠: ', text)
        self.assertIn('已胡 6T 北家点炮', text)

    def test_self_draw_wording(self):
        p = self._p(hand=[tid(2, 1), tid(2, 2), tid(2, 3)])
        wins = {0: {'seat': 0, 'tile': tid(2, 9), 'selfdraw': True}}
        self.assertIn('已胡 9W 自摸', ' '.join(_tile_report(p, wins, 200)))

    def test_loser_grouped_by_suit(self):
        p = self._p(hand=[tid(0, 3), tid(0, 1), tid(2, 5), tid(2, 4)])
        text = ' '.join(_tile_report(p, {}, 200))
        self.assertIn('手牌：1T 3T    4W 5W', text, '未胡按花色分段且升序')

    def test_no_overflow_any_width(self):
        hand = list(range(27))[:14]
        p = self._p(hand=hand)
        for w in (8, 12, 20, 40, 63, 120):
            for line in _tile_report(p, {}, w):
                self.assertLessEqual(dwidth(line), max(w, 8), f'{w}: {line!r}')


class TestBoardIntegration(unittest.TestCase):
    def test_highlight_tracks_seat_not_rank_or_name(self):
        players = [{'seat': s, 'seat_cn': '东南西北'[s], 'nick': '同名'} for s in range(4)]
        view = {'me': players[2], 'players': players}
        self.addCleanup(color.enable if color.enabled() else color.disable)
        for mode in (color.disable, color.enable):
            mode()
            for score, rank in ((9, 1), (0, 3), (-9, 4)):
                rows = settle_board(view, {0: 3, 1: 0, 2: score, 3: -3}, [], 46)
                marked = [line for line in rows if ' 我 ' in line]
                self.assertEqual(len(marked), 1)
                self.assertIn(f'{rank} 我 西 同名', marked[0])
                self.assertIn(f'{score:+d}', marked[0])
                self.assertEqual('\033[93m' in marked[0], color.enabled())
                self.assertLessEqual(dwidth(marked[0]), 46)

    def _board(self, seed=6, width=114):
        g = play(seed)
        g.settle()
        v = build_view(g, 0, '你')
        return g, v, settle_board(v, g.delta, g.win_log, width)

    def test_winner_rows_show_win_tile(self):
        g, v, board = self._board()
        text = '\n'.join(board)
        for w in g.win_log:
            self.assertIn('已胡', text)

    def test_loser_rows_present(self):
        g, v, board = self._board()
        losers = [p for p in g.players if not p.won]
        self.assertEqual(sum(1 for l in board if '未胡' in l), len(losers))

    def test_screen_width_holds(self):
        g, v, board = self._board()
        for w in (46, 60, 120):
            for line in render(v, w, settle_summary='本局: x', board=board):
                self.assertEqual(dwidth(line), max(MIN_WIDTH, w), line)


class TestMeldKindKept(unittest.TestCase):
    """回归：碰不能被显示成杠（build_view 曾丢掉 meld.kind）。"""

    def test_kind_survives_build_view(self):
        import importlib
        from mjpilot.core.state import Meld
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        g.players[0].melds = [Meld('pung', tid(2, 8)),
                              Meld('kong_an', tid(0, 2))]
        v = build_view(g, 0, '你')
        kinds = [m['kind'] for m in v['me']['melds']]
        self.assertEqual(kinds, ['pung', 'kong_an'])

    def test_report_labels_pung_and_kong(self):
        from mjpilot.core.tiles import tcode
        p = {'seat': 0, 'seat_cn': '东', 'nick': '你', 'missing': 2,
             'hand': [tid(1, 9), tid(1, 9)],
             'melds': [{'kind': 'pung', 'tile': tid(2, 8), 'kind_cn': '碰'},
                       {'kind': 'kong_an', 'tile': tid(0, 2), 'kind_cn': '暗杠'}]}
        wins = {0: {'seat': 0, 'tile': tid(2, 9), 'selfdraw': False, 'from_cn': '西家'}}
        text = ' '.join(_tile_report(p, wins, 300))
        self.assertIn('碰: 8W', text)
        self.assertIn('杠: 2T', text)
        self.assertNotIn('杠: 8W', text)


class TestSettleColors(unittest.TestCase):
    def setUp(self):
        color.enable()

    def tearDown(self):
        color.disable()

    def test_report_uses_suit_colors(self):
        p = {'seat': 0, 'seat_cn': '东', 'nick': '你', 'missing': 2,
             'hand': [tid(0, 1), tid(1, 1), tid(2, 1)],
             'melds': []}
        text = ' '.join(_tile_report(p, {}, 300))
        self.assertIn('\033[32m', text)   # 条
        self.assertIn('\033[36m', text)   # 筒
        self.assertIn('\033[31m', text)   # 万

    def test_win_mark_highlighted(self):
        p = {'seat': 0, 'seat_cn': '东', 'nick': '你', 'missing': 2,
             'hand': [tid(1, 9), tid(1, 9)], 'melds': []}
        wins = {0: {'seat': 0, 'tile': tid(2, 9), 'selfdraw': False, 'from_cn': '西家'}}
        text = ' '.join(_tile_report(p, wins, 300))
        self.assertIn('\033[93m', text, '点炮来源应高亮')


class TestDefaultLogging(unittest.TestCase):
    def test_default_writes_log(self):
        import os, subprocess, sys, tempfile
        d = tempfile.mkdtemp()
        env = dict(os.environ, XDG_STATE_HOME=d, LOCALAPPDATA=d)
        r = subprocess.run([sys.executable, '-m', 'mjpilot', '--seed', '1',
                            'solo'],
                           input=b't\nq\n', capture_output=True, env=env, timeout=40, cwd='.')
        self.assertEqual(r.returncode, 0, r.stderr.decode()[-300:])
        logs = os.path.join(d, 'mjpilot', 'logs')
        self.assertTrue(os.path.isdir(logs), '默认应写日志')
        self.assertTrue(os.listdir(logs))

    def test_no_log_flag_suppresses(self):
        import os, subprocess, sys, tempfile
        d = tempfile.mkdtemp()
        env = dict(os.environ, XDG_STATE_HOME=d, LOCALAPPDATA=d)
        r = subprocess.run([sys.executable, '-m', 'mjpilot', '--no-log', '--seed', '1',
                            'solo'],
                           input=b't\nq\n', capture_output=True, env=env, timeout=40, cwd='.')
        self.assertEqual(r.returncode, 0)
        logs = os.path.join(d, 'mjpilot', 'logs')
        self.assertFalse(os.path.isdir(logs) and os.listdir(logs), '--no-log 不应写文件')


class TestLogFileVisible(unittest.TestCase):
    """日志路径要能找得到：写进文件头 + 生成 latest.log 副本。"""

    def test_latest_copy_created(self):
        import io, os, tempfile
        from contextlib import redirect_stdout
        from mjpilot.cli.solo import Screen
        d = tempfile.mkdtemp()
        p = os.path.join(d, 'mjpilot-20260101-000000-1.log')
        with redirect_stdout(io.StringIO()):
            sc = Screen(p, clear=False)
            sc.write('hello')
            sc.close()
        latest = os.path.join(d, 'latest.log')
        self.assertTrue(os.path.exists(latest), 'latest.log 必须存在，方便找日志')
        with open(latest, encoding='utf-8') as fh:
            self.assertIn('hello', fh.read())

    def test_path_written_into_header(self):
        import io, os, tempfile
        from contextlib import redirect_stdout
        from mjpilot.cli.solo import Screen
        d = tempfile.mkdtemp()
        p = os.path.join(d, 'x.log')
        with redirect_stdout(io.StringIO()):
            Screen(p, clear=False).close()
        with open(p, encoding='utf-8') as fh:
            self.assertIn('日志文件: ' + p, fh.read())

    def test_bad_dir_does_not_crash(self):
        import io
        from contextlib import redirect_stdout
        from mjpilot.cli.solo import Screen
        out = io.StringIO()
        with redirect_stdout(out):
            sc = Screen('/proc/nope/x.log', clear=False)
            sc.write('ok')
            sc.close()
        self.assertIn('无法写入日志', out.getvalue())


class TestLiujuInBoard(unittest.TestCase):
    def test_pig_row_marked(self):
        from mjpilot.core.state import Game
        from mjpilot.core.tiles import parse, tid
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        g.players[0].won = True
        g.players[0].missing = 0
        g.win_log = [{'seat': 0, 'tile': tid(0, 1), 'from': None, 'selfdraw': True,
                      'types': ['平胡'], 'capped': 0, 'payers': []}]
        g.players[1].hand = parse('123m456m789m11p99p')
        g.players[1].missing = 0
        g.players[2].hand = parse('1m2m4m5m7m8m1p2p4p5p7p8p9p')
        g.players[2].missing = 0
        g.players[3].hand = parse('111m222m333m444m55p')
        g.players[3].missing = 1
        g.wall = []
        g.over = True
        g.settle()
        v = build_view(g, 0, '你')
        board = settle_board(v, g.delta, g.win_log, 114)
        text = '\n'.join(board)
        self.assertIn('花猪', text)
        self.assertIn('无叫', text)


class TestWindowsLogDir(unittest.TestCase):
    def test_uses_localappdata_on_windows(self):
        import os
        from unittest import mock
        import mjpilot.cli.app as app
        with mock.patch.object(app.os, 'name', 'nt'), \
             mock.patch.dict(os.environ, {'LOCALAPPDATA': r'C:\Users\me\AppData\Local'}):
            d = app.default_log_dir()
        self.assertIn('AppData', d)
        self.assertIn('mjpilot', d)

    def test_falls_back_when_localappdata_missing(self):
        import os
        from unittest import mock
        import mjpilot.cli.app as app
        with mock.patch.object(app.os, 'name', 'nt'), \
             mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('LOCALAPPDATA', None)
            d = app.default_log_dir()
        self.assertIn('AppData', d)

    def test_uses_xdg_on_posix(self):
        import os
        from unittest import mock
        import mjpilot.cli.app as app
        with mock.patch.dict(os.environ, {'XDG_STATE_HOME': '/x/state'}):
            with mock.patch.object(app.os, 'name', 'posix'):
                self.assertEqual(app.default_log_dir(), os.path.join('/x/state', 'mjpilot', 'logs'))
