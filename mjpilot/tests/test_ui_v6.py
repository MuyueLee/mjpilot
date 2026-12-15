"""v6：日志参数、每巡清屏、出牌合并一行、结算明细补全、胡后即时重绘。"""
import io, os, subprocess, sys, tempfile, unittest
from contextlib import redirect_stdout
sys.path.insert(0, '.')
from mjpilot.core.state import Game
from mjpilot.agents.rule_ai import make_agent


def play(seed=8, limit=4000):
    g = Game(seed=seed)
    a = {s: make_agent('normal') for s in range(4)}
    for _ in range(limit):
        seat = next((s for s in range(4) if g.actions(s)), None)
        if seat is None or g.over:
            break
        g.apply(seat, a[seat].decide(g.view(seat)))
    return g


class TestDescribeEvents(unittest.TestCase):
    def test_discards_merged_in_one_line(self):
        from mjpilot.cli.solo import describe_events
        evs = [{'e': 'discard', 'seat': s, 'tile': t} for s, t in
               [(0, 0), (1, 10), (2, 20), (3, 3)]]
        line = describe_events(0, evs)
        self.assertEqual(line.count('打'), 4)
        self.assertNotIn('\n', line)
        self.assertIn('东 打 1T', line)
        self.assertIn('北 打 4T', line)

    def test_win_line_has_source(self):
        from mjpilot.cli.solo import describe_events
        ev = {'e': 'win', 'seat': 1, 'tile': 17, 'selfdraw': True,
              'types': ['平胡'], 'capped': 0}
        self.assertIn('南 胡！9G 自摸 平胡 0 番', describe_events(1, [ev]))

    def test_empty_events(self):
        from mjpilot.cli.solo import describe_events
        self.assertEqual(describe_events(0, []), '')


class TestSettleDetailComplete(unittest.TestCase):
    def test_self_draw_lists_every_payer(self):
        from mjpilot.cli.solo import settle_rows
        g = play(seed=0)
        g.settle()
        names = {p.seat: g.nicks[p.seat] for p in g.players}
        _, rows = settle_rows(g, names)
        for w in g.win_log:
            got = [r for r in rows if r.startswith(f"{names[w['seat']]} 胡")]
            self.assertEqual(len(got), len(w['payers']),
                             f"自摸/点炮付款方应有 {len(w['payers'])} 条: {got}")

    def test_detail_lines_are_self_consistent(self):
        """明细行自身要配平：每条「X ← Y 付 N」在两边都记一笔，总计为 0。"""
        import re
        from mjpilot.cli.solo import settle_rows
        g = play(seed=0)
        g.settle()
        names = {p.seat: g.nicks[p.seat] for p in g.players}
        _, rows = settle_rows(g, names)
        per = {}
        for r in rows:
            m = re.search(r'← (.+?) 付 (\d+)', r)
            if not m:
                continue
            payee = r.split(' ')[0]
            payer, amt = m.group(1), int(m.group(2))
            per[payee] = per.get(payee, 0) + amt
            per[payer] = per.get(payer, 0) - amt
        self.assertTrue(per, '至少应有一笔明细')
        self.assertEqual(sum(per.values()), 0, f'明细自身不配平：{per}')

    def test_self_draw_lists_all_three_payers(self):
        """构造一次自摸：明细必须列出全部付款方（原 bug 是漏记）。"""
        from mjpilot.core.state import Game
        from mjpilot.core.tiles import tid
        from mjpilot.cli.solo import settle_rows
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': 2})
        g.players[0].won = True
        g.players[0].missing = 2
        g.win_log = [{'seat': 0, 'tile': tid(0, 1), 'from': None, 'selfdraw': True,
                      'types': ['平胡'], 'capped': 0, 'payers': [1, 2, 3]}]
        g.delta = {0: 6, 1: -2, 2: -2, 3: -2}
        names = {p.seat: g.nicks[p.seat] for p in g.players}
        _, rows = settle_rows(g, names)
        got = [r for r in rows if r.startswith(names[0] + ' 胡')]
        self.assertEqual(len(got), 3, f'自摸应列 3 条付款明细：{rows}')


class TestLogFlag(unittest.TestCase):
    def test_log_file_written(self):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, 'g.log')
        r = subprocess.run([sys.executable, '-m', 'mjpilot', '--no-log', '--seed', '5',
                            '--compact', '--no-clear', '--log', path, 'solo'],
                           input=b't\n14\nq\n', capture_output=True, timeout=60, cwd='.')
        self.assertEqual(r.returncode, 0, r.stderr.decode()[-300:])
        self.assertTrue(os.path.exists(path))
        with open(path, encoding='utf-8') as fh:
            text = fh.read()
        self.assertIn('对局开始', text)
        self.assertIn('对局结束', text)
        self.assertIn('牌河', text)

    def test_no_log_by_default(self):
        r = subprocess.run([sys.executable, '-m', 'mjpilot', '--no-log', '--seed', '5',
                            '--compact', 'solo'], input=b't\nq\n',
                           capture_output=True, timeout=40, cwd='.')
        self.assertEqual(r.returncode, 0)


class TestNoClearFlag(unittest.TestCase):
    def test_pipe_never_emits_clear(self):
        r = subprocess.run([sys.executable, '-m', 'mjpilot', '--no-log', '--seed', '5',
                            '--compact', 'solo'], input=b't\n14\nq\n',
                           capture_output=True, timeout=40, cwd='.')
        self.assertNotIn(b'\x1b[2J', r.stdout, '非 tty 不应清屏')

    def test_no_clear_flag_accepted(self):
        r = subprocess.run([sys.executable, '-m', 'mjpilot', '--no-clear',
                            '--seed', '5', '--compact', 'solo'], input=b't\nq\n',
                           capture_output=True, timeout=40, cwd='.')
        self.assertEqual(r.returncode, 0)


class TestScreenHelper(unittest.TestCase):
    def test_screen_writes_log(self):
        from mjpilot.cli.solo import Screen
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, 'x.log')
        buf = io.StringIO()
        with redirect_stdout(buf):
            sc = Screen(path, clear=False)
            sc.write('hello')
            sc.close()
        self.assertIn('hello', buf.getvalue())
        with open(path, encoding='utf-8') as fh:
            self.assertIn('hello', fh.read())

    def test_clear_only_when_enabled(self):
        from mjpilot.cli.solo import Screen
        buf = io.StringIO()
        with redirect_stdout(buf):
            Screen(None, clear=False).clear()
        self.assertEqual(buf.getvalue(), '')
        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            Screen(None, clear=True).clear()
        self.assertIn('\x1b[2J', buf2.getvalue())


if __name__ == '__main__':
    unittest.main()
