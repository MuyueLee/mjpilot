"""core.score.settle_detail 单测：逐笔得分明细（分-原因-谁给谁）与汇总同源一致。"""
import json
import random
import unittest

from mjpilot.core.score import settle, settle_detail


def ledger_delta(items):
    d = {}
    for it in items:
        d[it['to']] = d.get(it['to'], 0) + it['points']
        d[it['from']] = d.get(it['from'], 0) - it['points']
    return {k: v for k, v in d.items() if v}


class SettleDetailTest(unittest.TestCase):
    def test_liuju_after_selfdraw_check_call_and_refund(self):
        # 南家自摸清大对 3 番（9 分/家）；北家暗杠（2 分/家）；随后流局查叫：
        # 西家听清一色 3 番，东、北未听各赔 8 分；北家未听退回暗杠分；无人花猪。
        winners = [{'seat': 1, 'fan': 3, 'selfdraw': True,
                    'types': ['清大对', '大对子', '清一色'], 'payers': [0, 2, 3]}]
        kong_log = [{'kind': 'kong_an', 'actor': 3,
                     'payers': {0: 2, 1: 2, 2: 2}, 'transfer': False}]
        kw = dict(winners=winners, kong_log=kong_log, pig=None, callers={2: 3},
                  no_call=[0, 3],
                  players=[{'seat': s, 'won': s == 1, 'missing': 0, 'residue': 0}
                           for s in range(4)])
        res = settle_detail(**kw)
        self.assertEqual(res['delta'], {0: -17, 1: 27, 2: 7, 3: -17})
        self.assertEqual(ledger_delta(res['items']), res['delta'])
        self.assertEqual(settle(**kw), res['delta'])
        kinds = [it['kind'] for it in res['items']]
        self.assertEqual(kinds.count('win'), 3)
        self.assertEqual(kinds.count('kong'), 3)
        self.assertEqual(kinds.count('call'), 2)
        self.assertEqual(kinds.count('kong_refund'), 3)
        win = [it for it in res['items'] if it['kind'] == 'win'][0]
        self.assertEqual(win['points'], 9)
        self.assertEqual(win['to'], 1)
        self.assertIn('清大对', win['reason'])
        self.assertIn('自摸', win['reason'])
        call = [it for it in res['items'] if it['kind'] == 'call'][0]
        self.assertEqual(call['points'], 8)
        self.assertEqual({it['from'] for it in res['items'] if it['kind'] == 'call'},
                         {0, 3})
        refund = [it for it in res['items'] if it['kind'] == 'kong_refund']
        self.assertEqual({it['from'] for it in refund}, {3})
        self.assertEqual(sorted(it['to'] for it in refund), [0, 1, 2])

    def test_multi_ron_and_discard_payers(self):
        # 一炮双响：东家点炮，南、西同时胡（1 番、2 番）→ 各自只向东收。
        winners = [{'seat': 1, 'fan': 1, 'selfdraw': False, 'payers': [0], 'types': ['平胡']},
                   {'seat': 2, 'fan': 2, 'selfdraw': False, 'payers': [0], 'types': ['碰碰胡']}]
        kw = dict(winners=winners, players=[{'seat': s, 'won': s in (1, 2),
                                             'missing': 0, 'residue': 0} for s in range(4)])
        res = settle_detail(**kw)
        self.assertEqual(res['delta'], {0: -6, 1: 2, 2: 4})
        self.assertEqual(ledger_delta(res['items']), res['delta'])
        self.assertEqual(settle(**kw), res['delta'])
        self.assertEqual({it['from'] for it in res['items']}, {0})

    def test_kong_transfer_and_refund_kind(self):
        # 杠上炮：暗杠收入转给胡家；明细需能同时解释"付款人→开杠者"和"开杠者→胡家"。
        winners = [{'seat': 1, 'fan': 1, 'selfdraw': True, 'payers': [0, 2, 3]}]
        kong_log = [{'kind': 'kong_an', 'actor': 3,
                     'payers': {0: 2, 1: 2, 2: 2}, 'transfer': True}]
        kw = dict(winners=winners, kong_log=kong_log,
                  players=[{'seat': s, 'won': s == 1, 'missing': 0, 'residue': 0}
                           for s in range(4)])
        res = settle_detail(**kw)
        self.assertEqual(ledger_delta(res['items']), res['delta'])
        self.assertEqual(settle(**kw), res['delta'])
        self.assertEqual({it['kind'] for it in res['items']},
                         {'kong', 'kong_transfer', 'win'})
        trans = [it for it in res['items'] if it['kind'] == 'kong_transfer']
        self.assertEqual(sum(it['points'] for it in trans), 6)
        self.assertEqual({it['from'] for it in trans}, {3})
        self.assertEqual({it['to'] for it in trans}, {1})

    def test_kong_transfer_respects_explicit_ron_winners(self):
        """杠上炮明细只列该弃牌的胡牌者，不把其他自摸胡家算进来。"""
        winners = [{'seat': 1, 'fan': 0, 'selfdraw': True, 'types': ['平胡']},
                   {'seat': 2, 'fan': 1, 'selfdraw': False, 'payers': [0], 'types': ['平胡']},
                   {'seat': 3, 'fan': 0, 'selfdraw': True, 'types': ['平胡']}]
        kong_log = [{'kind': 'kong_direct', 'actor': 0, 'payers': {2: 2},
                     'transfer': True, 'to': [2]}]
        kw = dict(winners=winners, kong_log=kong_log,
                  players=[{'seat': s, 'won': s in (1, 2, 3), 'missing': 0, 'residue': 0}
                           for s in range(4)])
        res = settle_detail(**kw)
        self.assertEqual(ledger_delta(res['items']), res['delta'])
        self.assertEqual(settle(**kw), res['delta'])
        trans = [it for it in res['items'] if it['kind'] == 'kong_transfer']
        self.assertEqual({it['to'] for it in trans}, {2})
        self.assertEqual(sum(it['points'] for it in trans), 2)

    def test_pig_penalty_and_refund(self):
        # 花猪（北）赔给三家各 8；花猪退回暗杠分；查叫：东、南未听各赔西 2 分（听 1 番）。
        kong_log = [{'kind': 'kong_an', 'actor': 3,
                     'payers': {0: 2, 1: 2, 2: 2}, 'transfer': False}]
        kw = dict(kong_log=kong_log, pig=[3], callers={2: 1}, no_call=[0, 1],
                  players=[{'seat': s, 'won': False,
                            'missing': 0, 'residue': 1 if s == 3 else 0}
                           for s in range(4)])
        res = settle_detail(**kw)
        self.assertEqual(ledger_delta(res['items']), res['delta'])
        self.assertEqual(settle(**kw), res['delta'])
        kinds = [it['kind'] for it in res['items']]
        self.assertEqual(kinds.count('pig'), 3)
        self.assertEqual(kinds.count('kong_refund'), 3)
        self.assertEqual(kinds.count('call'), 2)
        self.assertEqual({it['from'] for it in res['items'] if it['kind'] == 'pig'}, {3})

    def test_random_scenarios_match_settle(self):
        rng = random.Random(20261218)
        for _ in range(200):
            seats = list(range(4))
            n_win = rng.randint(0, 2)
            winners = []
            used = set()
            for _k in range(n_win):
                seat = rng.choice([s for s in seats if s not in used])
                used.add(seat)
                selfdraw = rng.random() < 0.5
                payers = [s for s in seats if s != seat] if selfdraw else [rng.choice(
                    [s for s in seats if s != seat])]
                winners.append({'seat': seat, 'fan': rng.randint(0, 4),
                                'selfdraw': selfdraw, 'payers': payers,
                                'types': ['平胡']})
            kong_log = []
            for _k in range(rng.randint(0, 2)):
                actor = rng.choice(seats)
                payers = [s for s in seats if s != actor]
                kong_log.append({'kind': rng.choice(['kong_an', 'kong_add', 'kong_direct']),
                                 'actor': actor, 'payers': {s: rng.randint(1, 2) for s in payers},
                                 'transfer': rng.random() < 0.25})
            callers = {s: rng.randint(0, 3) for s in seats if rng.random() < 0.3}
            no_call = [s for s in seats if rng.random() < 0.3 and s not in callers]
            pig = [s for s in seats if rng.random() < 0.15]
            kw = dict(winners=winners, kong_log=kong_log, pig=pig or None,
                      callers=callers or None, no_call=no_call,
                      players=[{'seat': s, 'won': s in used,
                                'missing': 0, 'residue': 0} for s in seats])
            a = settle(**kw)
            b = settle_detail(**kw)
            self.assertEqual(a, b['delta'])
            self.assertEqual(ledger_delta(b['items']), b['delta'])

    def test_preview_scenario_hands_and_ledger(self):
        from mjpilot.android_bridge import debug_preview
        st = json.loads(debug_preview('settle'))
        s = st['settle']
        self.assertTrue(s['liuju'])
        self.assertEqual(s['delta'], {'0': -17, '1': 27, '2': 7, '3': -17})
        self.assertEqual(ledger_delta(s['ledger']),
                         {int(k): int(v) for k, v in s['delta'].items()})
        rows = {r['seat']: r for r in s['rows']}
        wins = {w['seat']: w for w in s['wins']}
        for seat, r in rows.items():
            meld_tiles = sum(3 if m['kind'] == 'pung' else 4 for m in r['melds'])
            win_tile = 1 if seat in wins else 0
            physical = len(r['hand']) + meld_tiles + win_tile
            if seat in wins:
                self.assertEqual(physical, 14, (seat, r))
            elif any(m['kind'].startswith('kong') for m in r['melds']):
                self.assertEqual(physical, 14, (seat, r))
            else:
                self.assertEqual(physical, 13, (seat, r))
        self.assertEqual(len(rows[0]['hand']), 13)
        self.assertEqual(len(rows[1]['hand']), 13)
        self.assertEqual(len(rows[2]['hand']), 10)
        self.assertEqual(len(rows[3]['hand']), 10)
        self.assertFalse(any(m['kind'].startswith('kong') for m in rows[0]['melds']))
        self.assertFalse(any(m['kind'].startswith('kong') for m in rows[2]['melds']))


if __name__ == '__main__':
    unittest.main()
