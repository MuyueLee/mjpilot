"""特效牌：杠上开花 / 海底捞月 / 海底炮 / 抢杠胡 / 杠上炮。

这些都不是独立牌型，而是「某个时点发生」才成立的加番或杠分转移，
必须验证**触发路径**，光测番数表不够。
"""
import sys, unittest
sys.path.insert(0, '.')
from mjpilot.core.state import Game, Meld
from mjpilot.core.tiles import tid
from mjpilot.core.hu import analyze_hu


def H(*grp):
    h = [0] * 27
    for suit, ranks in grp:
        for rk in ranks:
            h[tid(suit, rk)] += 1
    return h


def fresh(void=0):
    """全部缺条，方便用筒/万组牌。"""
    g = Game(seed=1)
    for s in range(4):
        g.apply(s, {'kind': 'miss', 'suit': void})
    return g


class TestKongBloom(unittest.TestCase):
    """杠上开花：杠后补到的那张直接成胡。"""

    def test_bloom_fires_on_supplement(self):
        g = fresh(0)                      # 缺条
        g.players[0].hand = H((1, range(1, 10)), (2, [1, 1, 1, 1]), (2, [5]))
        g.turn, g.drawn = 0, tid(2, 1)
        g.wall = [tid(0, 9)] * 3 + [tid(2, 5)]     # 补牌 = 5万
        g.apply(0, {'kind': 'kong_an', 'tile': tid(2, 1)})
        self.assertTrue(g.players[0].kong_draw)
        self.assertIn('win', g.actions(0))
        g.apply(0, {'kind': 'win'})
        rec = g.win_log[-1]
        self.assertIn('杠上开花', rec['types'])
        self.assertGreaterEqual(rec['capped'], 1)

    def test_normal_draw_is_not_bloom(self):
        g = fresh(0)
        g.players[0].hand = H((1, range(1, 10)), (2, [1, 1]))
        g.turn = 0
        g.wall = [tid(2, 9)]
        g._draw_for(0)
        self.assertFalse(g.players[0].kong_draw)


class TestSeaBottom(unittest.TestCase):
    """海底捞月（自摸最后一张）/ 海底炮（最后一张打出被胡）。"""

    def test_haidilaoyue(self):
        g = fresh(0)
        g.players[0].hand = H((1, range(1, 10)), (2, [1, 1]), (2, [2, 3]))
        g.turn, g.drawn = 0, None
        g.wall = [tid(2, 4)]                       # 最后一张 4万 → 234万
        g._draw_for(0)
        self.assertTrue(g.players[0].last_draw_was_end)
        self.assertIn('win', g.actions(0))
        g.apply(0, {'kind': 'win'})
        self.assertIn('海底捞月', g.win_log[-1]['types'])

    def test_haidipao(self):
        g = fresh(0)
        g.players[1].hand = H((1, range(1, 10)), (2, [1, 1]), (2, [2, 3]))   # 南听 1/4 万
        g.players[0].hand = H((1, range(1, 10)), (2, [5, 6, 7]), (2, [4]))
        g.turn, g.drawn = 0, None
        g.wall = [tid(2, 4)]
        g._draw_for(0)
        g.apply(0, {'kind': 'discard', 'tile': tid(2, 4)})
        self.assertIn('win', g.actions(1))
        for s in list(g.pending):
            g.apply(s, {'kind': 'win'} if s == 1 else {'kind': 'pass'})
        self.assertIn('海底炮', g.win_log[-1]['types'])
        # 平胡底番 0 + 海底炮 1 番 = 1 番（2 分），结算必须按 1 番计。
        self.assertEqual(g.win_log[-1]['fan'], 1)
        g.settle()
        win_items = [it for it in g.settle_ledger if it.get('kind') == 'win']
        self.assertEqual(len(win_items), 1)
        self.assertEqual(win_items[0]['points'], 2)
        self.assertIn('海底炮 1番', win_items[0]['reason'])

    def test_haidipao_adds_fan_to_da_dui_zi(self):
        g = fresh(0)
        # 南家：111筒 222筒 333万 444万 5万，听 5万；大对子 1 番。
        g.players[1].hand = H((1, [1, 1, 1, 2, 2, 2]), (2, [3, 3, 3, 4, 4, 4, 5]))
        g.players[0].hand = H((1, [1, 1, 2, 2, 3, 3]), (2, [5, 5, 6, 6, 7, 7, 8]))
        g.turn, g.drawn = 0, None
        g.wall = [tid(2, 5)]
        g._draw_for(0)
        g.apply(0, {'kind': 'discard', 'tile': tid(2, 5)})
        for s in list(g.pending):
            g.apply(s, {'kind': 'win'} if s == 1 else {'kind': 'pass'})
        self.assertEqual(g.win_log[-1]['types'], ['大对子', '海底炮'])
        self.assertEqual(g.win_log[-1]['fan'], 2)
        g.settle()
        win_items = [it for it in g.settle_ledger if it.get('kind') == 'win']
        self.assertEqual(win_items[0]['points'], 4)
        self.assertIn('大对子 海底炮 2番', win_items[0]['reason'])

    def test_not_sea_bottom_when_wall_remains(self):
        g = fresh(0)
        g.players[0].hand = H((1, range(1, 10)), (2, [1, 1]), (2, [2, 3]))
        g.wall = [tid(2, 4), tid(0, 1)]
        g.turn = 0
        g._draw_for(0)
        self.assertFalse(g.players[0].last_draw_was_end)


class TestRobKong(unittest.TestCase):
    """抢杠胡：只能抢贴杠；抢了之后原杠不成立、不产生杠分。"""

    def _setup(self):
        g = fresh(0)
        g.players[0].melds = [Meld('pung', tid(2, 5))]        # 东碰了 5万
        g.players[0].hand = H((1, [1, 2, 3, 4, 5, 6, 7, 8]), (2, [5, 1, 2]))
        g.players[1].hand = H((1, range(1, 10)), (2, [3, 4]), (2, [1, 1]))  # 南 34万 听 2/5万
        g.turn, g.drawn = 0, tid(2, 5)                        # 东摸到第 4 张 5万
        return g

    def test_robbers_detected(self):
        g = self._setup()
        self.assertEqual(g._robbers(0, tid(2, 5)), [1])

    def test_rob_resolves_as_win(self):
        g = self._setup()
        self.assertIn('kong_add', g.actions(0))
        g.apply(0, {'kind': 'kong_add', 'tile': tid(2, 5)})
        self.assertTrue(g.players[1].won)
        rec = g.win_log[-1]
        self.assertEqual(rec['seat'], 1)
        self.assertEqual(rec['from'], 0)
        self.assertIn('抢杠胡', rec['types'])
        self.assertEqual(rec['capped'], 1, '平胡 0 + 抢杠 1')

    def test_kong_not_established(self):
        g = self._setup()
        g.apply(0, {'kind': 'kong_add', 'tile': tid(2, 5)})
        self.assertEqual([m.kind for m in g.players[0].melds], ['pung'],
                         '被抢后原杠不成立')
        self.assertEqual(g.kong_log, [], '被抢的杠不产生杠分')

    def test_no_rob_when_nobody_waits(self):
        g = self._setup()
        g.players[1].hand = H((1, range(1, 10)), (2, [7, 8, 9]), (2, [1, 1]))  # 不听
        self.assertEqual(g._robbers(0, tid(2, 5)), [])
        g.apply(0, {'kind': 'kong_add', 'tile': tid(2, 5)})
        self.assertEqual([m.kind for m in g.players[0].melds], ['kong_add'])
        self.assertEqual(len(g.kong_log), 1)

    def test_rob_only_on_added_kong(self):
        """打杠 / 暗杠不走抢杠路径（源码里只有 kong_add 分支调用 _robbers）。"""
        import inspect
        src = inspect.getsource(Game._do_turn)
        self.assertEqual(src.count('_robbers('), 1)
        idx = src.index('_robbers(')
        self.assertIn("kind == 'kong_add'", src[:src.index("kind == 'kong_add'") + 40])


class TestKongRon(unittest.TestCase):
    """杠上炮：开杠后打出的那张被胡 → 该杠收入转给胡牌者。"""

    def _setup(self):
        g = fresh(0)                                # 缺条
        # 东：筒123456789 + 万9×4 → 暗杠 9万，补 8万后打 8万
        g.players[0].hand = H((1, range(1, 10)), (2, [9, 9, 9, 9]), (2, [8]))
        g.players[1].hand = H((1, range(1, 10)), (2, [6, 7]), (2, [1, 1]))  # 南听 8万
        g.turn, g.drawn = 0, tid(2, 9)
        g.wall = [tid(0, 1)] * 3 + [tid(2, 8)]
        return g

    def test_transfer_marked(self):
        g = self._setup()
        g.apply(0, {'kind': 'kong_an', 'tile': tid(2, 9)})
        self.assertEqual(g.kong_log[0]['transfer'], False)
        g.apply(0, {'kind': 'discard', 'tile': tid(2, 8)})
        self.assertIn('win', g.actions(1), '南应能胡 8万')
        for s in list(g.pending):
            g.apply(s, {'kind': 'win'} if s == 1 else {'kind': 'pass'})
        self.assertTrue(g.players[1].won)
        self.assertTrue(g.kong_log[0]['transfer'], '杠上炮应把该杠收入转给胡牌者')

    def test_no_transfer_without_ron(self):
        g = self._setup()
        g.players[1].hand = H((1, range(1, 10)), (2, [1, 1, 3, 4]))   # 不听 8万
        g.apply(0, {'kind': 'kong_an', 'tile': tid(2, 9)})
        g.apply(0, {'kind': 'discard', 'tile': tid(2, 8)})
        for s in list(g.pending):
            g.apply(s, {'kind': 'pass'})
        self.assertFalse(g.kong_log[0]['transfer'])

    def test_transfer_records_only_ron_winner(self):
        """杠上炮只属于这张弃牌的胡牌者，不能把后来自摸的人也列为收款人。"""
        g = fresh(0)
        g.players[0].hand = H((1, range(1, 10)), (2, [9, 9, 9, 9]), (2, [8]))
        g.players[1].hand = H((1, range(1, 10)), (2, [6, 7]), (2, [1, 1]))
        g.players[2].hand = H((1, range(1, 10)), (2, [6, 7]), (2, [1, 1]))
        g.turn, g.drawn = 0, tid(2, 9)
        # 暗杠补牌从尾取 1 条，之后轮到座位 2 从头摸 8 万（自摸）
        g.wall = [tid(2, 8), tid(0, 1), tid(0, 1), tid(0, 1)]
        g.apply(0, {'kind': 'kong_an', 'tile': tid(2, 9)})
        g.apply(0, {'kind': 'discard', 'tile': tid(2, 8)})
        for s in list(g.pending):
            g.apply(s, {'kind': 'win'} if s == 1 else {'kind': 'pass'})
        self.assertEqual(g.kong_log[0]['transfer'], True)
        self.assertEqual(g.kong_log[0]['to'], [1])
        self.assertIn('win', g.actions(2), '座位 2 应能自摸')
        g.apply(2, {'kind': 'win'})
        delta = g.settle()
        trans = [it for it in g.settle_ledger if it['kind'] == 'kong_transfer']
        self.assertEqual({it['to'] for it in trans}, {1})
        self.assertEqual(sum(it['points'] for it in trans), 6)
        self.assertNotIn(2, {it['to'] for it in trans} | {it['from'] for it in trans})
        self.assertEqual(sum(delta.values()), 0)

    def test_transfer_multi_ron_records_both_winners(self):
        """一炮双响（杠上炮）时该杠收入只在两位胡家之间平分。"""
        g = fresh(0)
        g.players[0].hand = H((1, range(1, 10)), (2, [9, 9, 9, 9]), (2, [8]))
        g.players[1].hand = H((1, range(1, 10)), (2, [6, 7]), (2, [1, 1]))
        g.players[2].hand = H((1, range(1, 10)), (2, [6, 7]), (2, [1, 1]))
        g.turn, g.drawn = 0, tid(2, 9)
        g.wall = [tid(0, 1)] * 4
        g.apply(0, {'kind': 'kong_an', 'tile': tid(2, 9)})
        g.apply(0, {'kind': 'discard', 'tile': tid(2, 8)})
        self.assertEqual(sorted(g.pending), [1, 2])
        for s in list(g.pending):
            g.apply(s, {'kind': 'win'})
        self.assertEqual(g.kong_log[0]['to'], [1, 2])
        g.settle()
        trans = [it for it in g.settle_ledger if it['kind'] == 'kong_transfer']
        self.assertEqual(sorted(it['to'] for it in trans), [1, 2])
        self.assertEqual(sum(it['points'] for it in trans), 6)

    def test_pung_on_kong_discard_closes_transfer_window(self):
        """杠后弃牌被碰走，这张的杠上炮窗口关闭；该家下一次普通弃牌被胡不再转移。"""
        g = fresh(0)
        g.players[0].hand = H((1, range(1, 10)), (2, [9, 9, 9, 9]), (2, [8]))
        g.players[1].hand = H((1, [1, 2, 3, 4, 5, 6, 7]), (2, [8, 8]))
        g.turn, g.drawn = 0, tid(2, 9)
        g.wall = [tid(2, 8), tid(0, 1), tid(0, 1), tid(0, 1)]
        g.apply(0, {'kind': 'kong_an', 'tile': tid(2, 9)})
        g.apply(0, {'kind': 'discard', 'tile': tid(2, 8)})
        g.apply(1, {'kind': 'pung'})
        self.assertNotIn(0, g._pending_kong)
        g.players[2].hand = H((1, range(1, 10)), (2, [6, 7]), (2, [1, 1]))
        g.players[0].hand[tid(2, 5)] += 1
        g.turn, g.drawn = 0, tid(2, 5)
        g.apply(0, {'kind': 'discard', 'tile': tid(2, 5)})
        self.assertIn('win', g.actions(2))
        g.apply(2, {'kind': 'win'})
        self.assertFalse(g.kong_log[0]['transfer'])
        self.assertNotIn('to', g.kong_log[0])


class TestFlagSurfaced(unittest.TestCase):
    """加番项必须出现在 types 里，否则结算屏看不到。"""

    def test_addons_in_types(self):
        hand = H((1, range(1, 10)), (2, [1, 1, 3, 4]))
        for flag in ('杠上开花', '海底捞月', '海底炮', '抢杠胡'):
            r = analyze_hu(hand, [], 0, new_tile=tid(2, 5), flags=(flag,))
            self.assertTrue(r.ok, r.err)
            self.assertIn(flag, r.types, f'{flag} 应出现在牌型里')

    def test_addon_adds_one_fan(self):
        hand = H((1, range(1, 10)), (2, [1, 1, 3, 4]))
        base = analyze_hu(hand, [], 0, new_tile=tid(2, 5))
        for flag in ('杠上开花', '海底捞月', '海底炮', '抢杠胡'):
            r = analyze_hu(hand, [], 0, new_tile=tid(2, 5), flags=(flag,))
            self.assertEqual(r.fan, base.fan + 1, flag)


if __name__ == '__main__':
    unittest.main()


class TestSpecialWinsOccurNaturally(unittest.TestCase):
    """指定种子必须稳定复现这五类特效（回归护栏）。

    这些路径修好之前全是死代码：600 局随机对局里五类都出现 0 次。
    直接跑随机样本会偶发为 0，所以钉死「能触发的那几个种子」，失效时立刻红。
    """

    # 这些种子在「牌局种子 + 按座位派生 AI 种子」下是完全可复现的。
    # 若哪天 AI 或规则改动导致不再复现，说明该特效在随机对局里可能又变回
    # 「不可达」，应重新扫描并查明原因，而不是删掉测试。
    SEEDS = {
        'bloom': (80, 106),
        'haidi_lao': (73, 141),
        'haidi_pao': (25, 38),
        'rob': (59, 74),
        'transfer': (4, 16),
    }

    @classmethod
    def setUpClass(cls):
        from mjpilot.agents.rule_ai import make_agent
        cls.cache = {}

        def play(seed):
            if seed in cls.cache:
                return cls.cache[seed]
            import random as _r
            g = Game(seed=seed)
            lv = ('easy', 'normal', 'hard')[seed % 3]
            a = {s: make_agent(lv, rng=_r.Random(seed * 31 + s)) for s in range(4)}
            for _ in range(5000):
                seat = next((s for s in range(4) if g.actions(s)), None)
                if seat is None or g.over:
                    break
                g.apply(seat, a[seat].decide(g.view(seat)))
            cls.cache[seed] = g
            return g

        cls.play = staticmethod(play)

    def _types(self, seed):
        g = self.play(seed)
        out = set()
        for w in g.win_log:
            out |= set(w['types'])
        return out, g

    def test_bloom(self):
        for seed in self.SEEDS['bloom']:
            types, _ = self._types(seed)
            self.assertIn('杠上开花', types, f'seed {seed}')

    def test_haidi_lao(self):
        for seed in self.SEEDS['haidi_lao']:
            types, _ = self._types(seed)
            self.assertIn('海底捞月', types, f'seed {seed}')

    def test_haidi_pao(self):
        for seed in self.SEEDS['haidi_pao']:
            types, _ = self._types(seed)
            self.assertIn('海底炮', types, f'seed {seed}')

    def test_rob_kong(self):
        for seed in self.SEEDS['rob']:
            types, _ = self._types(seed)
            self.assertIn('抢杠胡', types, f'seed {seed}')

    def test_kong_ron_transfer(self):
        for seed in self.SEEDS['transfer']:
            _, g = self._types(seed)
            self.assertTrue(any(k.get('transfer') for k in g.kong_log), f'seed {seed}')

    def test_ai_kongs_and_selfdraws(self):
        kinds, selfdraw = set(), 0
        for seed in range(30):
            g = self.play(seed)
            for p in g.players:
                kinds |= {m.kind for m in p.melds}
            selfdraw += sum(1 for w in g.win_log if w['selfdraw'])
        self.assertTrue({'pung', 'kong_direct', 'kong_an', 'kong_add'} <= kinds, kinds)
        self.assertGreater(selfdraw, 0)
