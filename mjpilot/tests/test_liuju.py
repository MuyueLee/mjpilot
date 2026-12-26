"""流局结算：先查花猪，再查叫；花猪之间不互赔。"""
import sys, unittest
sys.path.insert(0, '.')
from dataclasses import replace
from mjpilot.core.state import Game as _Game
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.core.tiles import parse, tid
from mjpilot.core.score import settle_pig


def Game(*args, **kwargs):
    """旧用例按 v7 口径允许平胡；平胡开关由 test_pinghu_switch 专门覆盖。"""
    kwargs.setdefault('rules', replace(DEFAULT_RULES, allow_pinghu=True))
    return _Game(*args, **kwargs)


def liuju_game(*, south_hand='123m456m789m11p99p', west_hand='1m2m4m5m7m8m1p2p4p5p7p8p9p',
               north_hand='111m222m333m444m55p'):
    g = Game(seed=1)
    for s in range(4):
        g.apply(s, {'kind': 'miss', 'suit': s % 3})
    g.players[0].won = True
    g.players[0].missing = 0
    g.players[0].win_tile = tid(0, 1)
    g.win_log = [{'seat': 0, 'tile': tid(0, 1), 'from': None, 'selfdraw': True,
                  'types': ['平胡'], 'capped': 0, 'payers': []}]
    g.players[1].hand = parse(south_hand)
    g.players[1].missing = 0
    g.players[2].hand = parse(west_hand)
    g.players[2].missing = 0
    g.players[3].hand = parse(north_hand)     # 缺筒却留筒 → 花猪
    g.players[3].missing = 1
    g.wall = []
    g.over = True
    return g


class TestLiujuDetection(unittest.TestCase):
    def test_is_liuju_when_wall_empty_and_under_3_winners(self):
        g = liuju_game()
        self.assertTrue(g.is_liuju())

    def test_not_liuju_when_3_winners(self):
        g = liuju_game()
        g.win_log = [{'seat': i, 'tile': tid(0, 1), 'from': None, 'selfdraw': True,
                      'types': ['平胡'], 'capped': 0, 'payers': []} for i in range(3)]
        g.players[1].won = g.players[2].won = True
        self.assertFalse(g.is_liuju())

    def test_pig_detected(self):
        g = liuju_game()
        self.assertEqual(g.pigs(), [3])

    def test_no_pig_when_no_void_tiles(self):
        g = liuju_game(north_hand='111m222m333m444m55s')   # 缺筒且无筒
        self.assertEqual(g.pigs(), [])


class TestCheckCall(unittest.TestCase):
    def test_caller_and_no_call(self):
        g = liuju_game()
        callers, no_call = g.check_call()
        self.assertIn(1, callers, '南应听牌')
        self.assertIn(2, no_call, '西应无叫')
        self.assertNotIn(1, no_call)

    def test_pig_excluded_from_check_call(self):
        g = liuju_game()
        callers, no_call = g.check_call()
        self.assertNotIn(3, callers)
        self.assertNotIn(3, no_call)

    def test_max_fan_returns_none_when_not_waiting(self):
        g = liuju_game()
        self.assertIsNone(g.max_theory_fan(2))
        self.assertIsNotNone(g.max_theory_fan(1))


class TestPigPayment(unittest.TestCase):
    def test_pigs_do_not_pay_each_other(self):
        d = settle_pig(2, [0, 1, 2, 3], None, pigs=[2, 3])
        self.assertEqual(d[2], -16, '只赔给两个非花猪')
        self.assertEqual(d[0], 8)
        self.assertEqual(d[1], 8)
        self.assertNotIn(3, d)

    def test_single_pig_pays_everyone(self):
        d = settle_pig(2, [0, 1, 2, 3], None, pigs=[2])
        self.assertEqual(d[2], -24)
        self.assertEqual(d[0], 8)
        self.assertIn(3, d)


class TestLiujuSettlement(unittest.TestCase):
    def test_zero_sum(self):
        g = liuju_game()
        d = g.settle()
        self.assertEqual(sum(d.values()), 0, d)

    def test_pig_loses_eight_to_each_non_pig(self):
        """本 fixture 只有北一家花猪，要赔给其余三家各 8（外加自摸那 2 分）。"""
        g = liuju_game()
        d = g.settle()
        self.assertEqual(d[3], -2 - 8 * 3, f'北(花猪): {d}')

    def test_two_pigs_do_not_pay_each_other(self):
        g = liuju_game(west_hand='1m2m4m5m7m8m1p2p4p5p7p8p2s')   # 西也留条 → 双花猪
        self.assertEqual(sorted(g.pigs()), [2, 3])
        d = g.settle()
        self.assertEqual(sum(d.values()), 0, d)
        # 每个花猪只赔给两家非花猪
        self.assertEqual(d[2], d[3])
        # 东 +6（自摸三家各 2）、南 -2，两者差 8，正是自摸那一进一出
        self.assertEqual(d[0] - d[1], 8, f'自摸进出自摸 6 + 付出 2: {d}')

    def test_winner_profits(self):
        g = liuju_game()
        d = g.settle()
        self.assertGreater(d[0], 0)

    def test_no_lost_seat(self):
        """每家在结算里都要有数字，不能有座位凭空消失。"""
        g = liuju_game()
        d = g.settle()
        self.assertEqual(set(d), {0, 1, 2, 3})


class TestSettlementUi(unittest.TestCase):
    def test_board_shows_pig_and_no_call(self):
        from mjpilot.cli.solo import build_view, settle_rows
        from mjpilot.cli.render import settle_board
        g = liuju_game()
        g.settle()
        names = {p.seat: g.nicks[p.seat] for p in g.players}
        summary, detail = settle_rows(g, names)
        v = build_view(g, 0, '你')
        text = '\n'.join(settle_board(v, g.delta, g.win_log, 114))
        self.assertIn('花猪', text)
        self.assertIn('无叫', text)
        self.assertIn('花猪', '\n'.join(detail))

    def test_detail_mentions_check_order(self):
        from mjpilot.cli.solo import settle_rows
        g = liuju_game()
        g.settle()
        names = {p.seat: g.nicks[p.seat] for p in g.players}
        _, detail = settle_rows(g, names)
        joined = '\n'.join(detail)
        self.assertIn('花猪', joined)
        self.assertIn('查叫', joined)


class TestPureLiujuNoWin(unittest.TestCase):
    """回归：一胡都没开、也没杠的纯流局，也必须结算查叫。"""

    def _game(self):
        from mjpilot.core.tiles import tid

        def H(s):
            h = [0] * 27
            for tok in s.split():
                h[tid('TGW'.index(tok[1]), int(tok[0]))] += 1
            return h
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': [0, 1, 2, 0][s]})
        g.players[0].hand = H('2G 2G 3G 4G 5G 2W 3W 5W 6W 6W 7W 8W 9W')
        g.players[1].hand = H('4T 4T 6T 6T 8T 8T 9T 9T 3W 3W 4W 4W 6W')
        g.players[2].hand = H('1T 1T 1T 6T 7T 8T 1G 2G 3G 3G 4G 8G 8G')
        g.players[3].hand = H('1G 2G 5G 6G 7G 1W 2W 3W 4W 5W 6W 7W 7W')
        g.wall = []
        g.over = True
        return g

    def test_no_win_no_kong_still_settles(self):
        g = self._game()
        self.assertEqual(g.win_log, [])
        self.assertEqual(g.kong_log, [])
        d = g.settle()
        self.assertNotEqual(set(d.values()), {0}, '纯流局也要算查叫')
        self.assertEqual(sum(d.values()), 0, d)

    def test_no_call_pays_each_listener(self):
        g = self._game()
        d = g.settle()
        callers, no_call = g.check_call()
        self.assertEqual(no_call, [0])
        self.assertEqual(d[0], -sum(2 ** min(f, g.rules.cap_fan) for f in callers.values()))
        self.assertEqual(d[1], 2 ** min(callers[1], g.rules.cap_fan))

    def test_detail_lists_amounts(self):
        from mjpilot.cli.solo import settle_rows
        g = self._game()
        g.settle()
        names = {p.seat: g.nicks[p.seat] for p in g.players}
        summary, detail = settle_rows(g, names)
        text = '\n'.join(detail)
        self.assertIn('无叫', text)
        self.assertIn('分（', text, '明细要写出赔给每人多少分')
        self.assertNotIn('本局结束', summary)

    def test_summary_not_empty(self):
        from mjpilot.cli.solo import settle_rows
        g = self._game()
        g.settle()
        names = {p.seat: g.nicks[p.seat] for p in g.players}
        summary, _ = settle_rows(g, names)
        self.assertTrue(summary.startswith('本局:'), summary)
        self.assertIn('-6', summary)


class TestAbortedGame(unittest.TestCase):
    def test_quit_midgame_does_not_settle(self):
        import subprocess
        import sys as _sys
        r = subprocess.run([_sys.executable, '-m', 'mjpilot', '--no-log',
                            '--seed', '5', 'solo'],
                           input=b't\n14\nq\n', capture_output=True, timeout=40, cwd='.')
        out = (r.stdout + r.stderr).decode('utf-8', 'replace')
        self.assertEqual(r.returncode, 0, out[-300:])
        self.assertIn('本局中止', out)
        self.assertNotIn('本局:', out, '中途退出不应出现结算')


class TestOnlineLiujuEvent(unittest.TestCase):
    """联网结算事件要带上花猪/听牌/无叫，客户端才画得出标记。"""

    def test_settle_event_includes_fields(self):
        import inspect
        src = inspect.getsource(__import__('mjpilot.net.server',
                                           fromlist=['Server']))
        idx = src.index("'e': 'settle'")
        chunk = src[idx:idx + 800]
        for key in ('pigs', 'callers', 'no_call'):
            self.assertIn(key, chunk, f'settle 事件缺 {key}')

    def test_settle_always_called(self):
        """服务端结算不看有没有人胡：纯流局也要算。"""
        import inspect
        src = inspect.getsource(__import__('mjpilot.net.server',
                                           fromlist=['Server']))
        idx = src.index('async def _settle_room')
        chunk = src[idx:idx + 700]
        self.assertIn('game.settle()', chunk)
        self.assertNotIn('win_log and', chunk)
