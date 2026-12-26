"""胡牌之后，其余玩家的出牌记录必须完整保留（牌河/巡行/联网/存档）。"""
import sys, unittest
sys.path.insert(0, '.')
from dataclasses import replace
from mjpilot.core.state import Game as _Game
from mjpilot.core.rules import DEFAULT_RULES
from mjpilot.core.tiles import tid
from mjpilot.agents.rule_ai import make_agent
from mjpilot.cli.solo import build_view
from mjpilot.cli.render import render, river_round_lines


def Game(*args, **kwargs):
    kwargs.setdefault('rules', replace(DEFAULT_RULES, allow_pinghu=True))
    return _Game(*args, **kwargs)


def play(seed, limit=4000, stop_after_win_steps=None):
    """跑到结束；或首次有人胡后再走 N 步就停。"""
    g = Game(seed=seed)
    a = {s: make_agent('normal') for s in range(4)}
    seen_win_at = None
    for step in range(limit):
        seat = next((s for s in range(4) if g.actions(s)), None)
        if seat is None or g.over:
            break
        before = len(g.win_log)
        g.apply(seat, a[seat].decide(g.view(seat)))
        if len(g.win_log) > before and seen_win_at is None:
            seen_win_at = step
        if (stop_after_win_steps is not None and seen_win_at is not None
                and step >= seen_win_at + stop_after_win_steps):
            break
    return g


def discard_events(g):
    return [e for e in g.events if e.get('e') == 'discard']


def claimed_count(g):
    return sum(1 for row in g.river_rows for e in row if len(e) > 2 and e[2])


class TestConservation(unittest.TestCase):
    def test_every_discard_accounted_for(self):
        for seed in range(8):
            g = play(seed)
            self.assertEqual(len(discard_events(g)),
                             len(g.river) + claimed_count(g),
                             f'seed{seed}: 出牌事件应等于「牌河 + 被拿走」')

    def test_round_rows_hold_every_discard(self):
        for seed in range(8):
            g = play(seed)
            self.assertEqual(sum(len(r) for r in g.river_rows),
                             len(discard_events(g)),
                             f'seed{seed}: 巡行条目数应等于出牌次数')

    def test_round_row_order_matches_discards(self):
        g = play(3)
        flat = [(e['seat'], e['tile']) for e in discard_events(g)]
        rows = [(e[0], e[1]) for r in g.river_rows for e in r]
        self.assertEqual(rows, flat, '巡行顺序必须与出牌顺序一致')


class TestAfterWin(unittest.TestCase):
    def test_discards_continue_after_win(self):
        g = play(3, stop_after_win_steps=25)
        self.assertGreaterEqual(len(g.win_log), 1)
        win_seq = min(e['seq'] for e in g.events if e.get('e') == 'win')
        after = [e for e in discard_events(g) if e['seq'] > win_seq]
        self.assertGreater(len(after), 0, '有人胡之后还要继续记录出牌')
        # 胡后打出的牌必须出现在牌河或巡行里
        for e in after:
            self.assertTrue(
                e['tile'] in g.river
                or any(x[1] == e['tile'] and x[2] for r in g.river_rows for x in r),
                f"胡后的 {e['tile']} 丢了")

    def test_won_seat_no_longer_discards(self):
        g = play(3, stop_after_win_steps=40)
        won = {w['seat'] for w in g.win_log}
        win_seq = {w['seat']: max(e['seq'] for e in g.events
                                  if e.get('e') == 'win' and e['seat'] == w['seat'])
                   for w in g.win_log}
        for e in discard_events(g):
            for seat, seq in win_seq.items():
                if e['seat'] == seat:
                    self.assertLessEqual(e['seq'], seq, '已胡者不应再有出牌')

    def test_round_rows_shrink_but_keep_going(self):
        g = play(3, stop_after_win_steps=30)
        rows = g.river_rows
        self.assertGreater(len(rows), 2)
        sizes = [len(r) for r in rows[1:]]
        self.assertGreaterEqual(max(sizes), 1)
        # 四人各一张，每次碰/杠打断都会让该家在同一巡补打一张，
        # 所以上限是 4 + 该巡打断次数；这里只做一个宽松上界断言。
        self.assertLessEqual(max(sizes), 8, '一巡最多四人 + 多次打断后的补打')


class TestDisplayAfterWin(unittest.TestCase):
    def test_render_keeps_post_win_rows(self):
        g = play(3, stop_after_win_steps=20)
        v = build_view(g, 0, '你')
        lines = render(v, 120)
        text = '\n'.join(lines)
        self.assertIn('牌河', text)
        self.assertIn('巡 :', text)
        win_tiles = [3]  # 占位，实际检查下面
        self.assertTrue(any(p.get('won') for p in v['players']) or g.over)

    def test_all_discards_visible_in_river_text(self):
        """扁平牌河 + 巡行合起来，每张打出的牌都能在渲染里找到。"""
        from mjpilot.cli.render import river_lines
        g = play(3)
        w = 112
        flat = ''.join(river_lines(g.river, w))
        rounds = ''.join(river_round_lines(g.river_rows, w, max_rows=999))
        total = flat + rounds
        from mjpilot.core.tiles import tcode
        for e in discard_events(g):
            self.assertIn(tcode(e['tile']), total)


class TestMultiRonMark(unittest.TestCase):
    def test_two_winners_same_tile(self):
        """一炮多响时标记要把两个赢家都写出来。"""
        from mjpilot.core.state import Meld
        g = Game(seed=1)
        for s in range(4):
            g.apply(s, {'kind': 'miss', 'suit': s % 3})
        g.river_rows = [[(2, tid(1, 6), '', None)]]
        g.river = [tid(1, 6)]
        g._take_from_river(tid(1, 6), '胡', 0)
        g._take_from_river(tid(1, 6), '胡', 1)
        line = river_round_lines(g.river_rows, 120,
                                 names=['东', '南', '西', '北'])[0]
        self.assertIn('胡→东/南', line)
        self.assertNotIn(tid(1, 6), g.river, '被胡走的牌要离开扁平牌河')


class TestPersistedAfterWin(unittest.TestCase):
    def test_events_saved_complete(self):
        import os, tempfile
        os.environ['MJPILOT_DB'] = os.path.join(tempfile.mkdtemp(), 'a.db')
        from mjpilot.store import db
        g = play(3)
        gid = db.save_game({'seed': 3}, g.events)
        meta, events = db.load_game(gid)
        self.assertEqual(sum(1 for e in events if e.get('e') == 'discard'),
                         len(discard_events(g)), '存档要保留全部出牌事件')
