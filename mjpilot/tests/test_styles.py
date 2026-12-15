"""tests.test_styles — 风格模板、电脑档案、理性型算子的契约。

口径：`design/16-电脑玩家策略规则.md` §3（风格）、§6（EV 常数）、§8（空档）。
本文件只钉住「可复现 / 合法 / 档案不变 / 不显示在名牌」这几条硬要求，
不钉具体打法强弱（那是 `tools/calibrate_ev.py` 的事）。
"""

from __future__ import annotations

import os
import random
import tempfile
import unittest

from mjpilot.agents import profiles, styles
from mjpilot.agents.profiles import Profile, ensure_profiles, pick_profiles, record_result
from mjpilot.agents.rule_ai import EV_DEFAULTS, LEVELS, RuleAI, make_agent
from mjpilot.agents.styles import STYLES, StyleSpec, register_style, resolve
from mjpilot.core.state import Game


def _play(seed=7, seats=4):
    """把一局打到「可以出牌」的状态，返回 (game, views)。"""
    game = Game(seed=seed)
    for s in range(seats):
        game.apply(s, {'kind': 'miss', 'suit': 2})
    return game, {s: game.view(s) for s in range(seats)}


class TestStyleRegistry(unittest.TestCase):
    def test_builtin_styles_present(self):
        self.assertIn('rational', STYLES)
        self.assertIn('efficiency', STYLES)
        self.assertEqual(STYLES['rational'].kind, 'ev')
        self.assertEqual(STYLES['efficiency'].kind, 'rank')

    def test_resolve_aliases_and_names(self):
        self.assertEqual(resolve('理性型').key, 'rational')
        self.assertEqual(resolve('理性').key, 'rational')
        self.assertEqual(resolve('效率型').key, 'efficiency')
        self.assertEqual(resolve('v1').key, 'efficiency')
        self.assertEqual(resolve(STYLES['rational']).key, 'rational')

    def test_unknown_style_raises(self):
        with self.assertRaises(ValueError):
            resolve('不存在的风格')

    def test_register_custom_style(self):
        spec = StyleSpec(key='test_blitz', name='测试型', kind='ev',
                         params={'w_g': 1.4, 'w_l': 0.7, 'nerve': 0.9, 'tol': 1})
        try:
            register_style(spec, override=True)
            ai = RuleAI('normal', style='test_blitz')
            self.assertEqual(ai.style, 'test_blitz')
            self.assertAlmostEqual(ai.ev('w_g'), 1.4)
        finally:
            STYLES.pop('test_blitz', None)
            styles._ALIAS.pop('test_blitz', None)
            styles._ALIAS.pop('测试型', None)

    def test_duplicate_register_rejected(self):
        with self.assertRaises(ValueError):
            register_style(STYLES['rational'])
        register_style(STYLES['rational'], override=True)   # 覆盖是允许的

    def test_unknown_kind_rejected(self):
        with self.assertRaises(ValueError):
            register_style(StyleSpec(key='bad_kind', name='坏', kind='量子'))

    def test_sample_works_with_minimal_rng(self):
        """FakeRng 只有 random()：参数抖动也要能跑（测试里大量这么用）。"""
        class OnlyRandom:
            n = 0.0

            def random(self):
                return self.n

        spec = StyleSpec(key='x', name='x', kind='ev',
                         params={'w_g': 1.0}, ranges={'w_g': (0.5, 1.5)})
        OnlyRandom.n = 0.0
        self.assertEqual(spec.sample(OnlyRandom()), {'w_g': 0.5})
        OnlyRandom.n = 0.5
        self.assertEqual(spec.sample(OnlyRandom()), {'w_g': 1.0})


class TestProfiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, 'ai_profiles.json')

    def tearDown(self):
        self.tmp.cleanup()

    def test_default_pool_shape(self):
        pool = profiles.default_profiles(12)
        self.assertEqual(len(pool), 12)
        self.assertEqual(len({p.id for p in pool}), 12)
        self.assertTrue(all(p.style in STYLES for p in pool))
        self.assertTrue(all(p.level in LEVELS for p in pool))
        self.assertTrue(any(p.style == 'rational' for p in pool))
        self.assertTrue(any(p.style == 'efficiency' for p in pool))

    def test_ensure_writes_and_reloads(self):
        pool = ensure_profiles(self.path, minimum=6)
        self.assertEqual(len(pool), 6)
        self.assertTrue(os.path.exists(self.path))
        again = ensure_profiles(self.path, minimum=6)
        self.assertEqual([p.to_dict() for p in pool], [p.to_dict() for p in again])

    def test_broken_file_falls_back_to_defaults(self):
        with open(self.path, 'w', encoding='utf-8') as fh:
            fh.write('{ not json')
        pool = ensure_profiles(self.path, minimum=4)
        self.assertEqual(len(pool), 4)
        self.assertTrue(os.path.exists(self.path + '.bak'))

    def test_pick_is_distinct_and_reproducible(self):
        pool = ensure_profiles(self.path, minimum=12)
        a = pick_profiles(random.Random(42), 3, profiles=pool)
        b = pick_profiles(random.Random(42), 3, profiles=pool)
        self.assertEqual([p.id for p in a], [p.id for p in b])
        self.assertEqual(len({p.id for p in a}), 3)

    def test_pick_by_style(self):
        pool = ensure_profiles(self.path, minimum=12)
        picked = pick_profiles(random.Random(1), 3, profiles=pool, style='rational')
        self.assertTrue(picked)
        self.assertTrue(all(p.style == 'rational' for p in picked))

    def test_profile_agent_is_stable(self):
        prof = Profile(id='p01', nick='老李', style='rational', level='hard', seed=99)
        a, b = prof.make_agent(), prof.make_agent()
        self.assertEqual(a.style, 'rational')
        self.assertEqual(a.style_params, b.style_params)      # 个体参数不变
        self.assertEqual(a.level, b.level)
        self.assertEqual(prof.tag(), '老李/理性型/hard')       # 标签只进日志

    def test_record_result_updates_counters(self):
        pool = ensure_profiles(self.path, minimum=3)
        seats = {1: pool[0].id, 2: pool[1].id}
        out = record_result(pool, {1: 6, 2: -3}, seats=seats, path=self.path)
        by_id = {p.id: p for p in out}
        self.assertEqual(by_id[pool[0].id].games, 1)
        self.assertEqual(by_id[pool[0].id].wins, 1)
        self.assertEqual(by_id[pool[0].id].score, 6)
        self.assertEqual(by_id[pool[1].id].score, -3)
        self.assertEqual(by_id[pool[1].id].wins, 0)


class TestRationalAgent(unittest.TestCase):
    def test_default_style_is_efficiency(self):
        """不传风格时保持 v0.2.x 行为，既有测试与回归基线都靠这条。"""
        self.assertEqual(RuleAI('normal').style, 'efficiency')
        self.assertEqual(make_agent('hard').style, 'efficiency')

    def test_rational_returns_legal_action(self):
        game, views = _play()
        for seed in range(12):
            ai = RuleAI('normal', rng=random.Random(seed), style='rational')
            seat = random.Random(seed).choice([0, 1, 2, 3])
            act = ai.decide(game.view(seat))
            legal = game.actions(seat)
            if legal:                       # 只有轮到该座位时才谈合法性
                self.assertIn(act['kind'], legal)
            self.assertEqual(ai.stats['errors'], 0)

    def test_rational_from_report_is_legal(self):
        """窗口里（碰/杠/胡/过）也不能给出非法动作。"""
        game, _ = _play()
        seat = 0
        tile = None
        for t in range(27):
            if game.players[0].hand[t]:
                tile = t
                break
        game.turn = 0
        game.apply(0, {'kind': 'discard', 'tile': tile})
        for s in range(4):
            ai = RuleAI('normal', rng=random.Random(s), style='rational')
            act = ai.decide(game.view(s))
            legal = game.actions(s)
            if legal:
                self.assertIn(act['kind'], legal)

    def test_rational_is_reproducible(self):
        game, _ = _play()
        a, b = [], []
        ai1 = RuleAI('normal', rng=random.Random(5), style='rational')
        ai2 = RuleAI('normal', rng=random.Random(5), style='rational')
        self.assertEqual(ai1.style_params, ai2.style_params)
        for seat in range(4):
            a.append(ai1.decide(game.view(seat)))
            b.append(ai2.decide(game.view(seat)))
        self.assertEqual(a, b)

    def test_ev_params_override_wins(self):
        ai = RuleAI('normal', style='rational', ev_params={'kappa_g': 9.9})
        self.assertAlmostEqual(ai.ev('kappa_g'), 9.9)

    def test_ev_defaults_have_all_keys_used(self):
        for key in ('w_g', 'w_l', 'nerve', 'tol', 'kappa_g', 'kappa_w', 'kappa_u',
                    'p_rob', 'selfdraw', 'p_base', 'p_meld', 'p_hand', 'p_round',
                    'f_base', 'f_meld', 'f_suit', 'pung_value', 'p_base_cap',
                    'sacrifice'):
            self.assertIn(key, EV_DEFAULTS)

    def test_tol_zero_never_regresses_shanten(self):
        """tol=0 时出的一定是「最优向听」里的牌；tol=1 才可能牺牲。"""
        game, _ = _play(seed=11)
        ai = RuleAI('normal', rng=random.Random(3), style='rational',
                    ev_params={'tol': 0})
        view = game.view(0)
        act = ai.decide(view)
        hand = view['me']['hand']
        f = len(view['me']['melds'])
        void = view['me']['missing']
        best = min(ai._shanten([c - (1 if i == t else 0) for i, c in enumerate(hand)], f, void)
                   for t in range(27) if hand[t])
        chosen = ai._shanten([c - (1 if i == act['tile'] else 0) for i, c in enumerate(hand)],
                             f, void)
        self.assertEqual(chosen, best)

    def test_rational_full_hand_self_play(self):
        """4 家理性型能打完并零和（不卡局、不掀桌）。"""
        game = Game(seed=99)
        agents = {s: RuleAI('normal', rng=random.Random(s), style='rational') for s in range(4)}
        steps = 0
        while not game.over and steps < 4000:
            seat = next((s for s in range(4) if game.actions(s)), None)
            if seat is None:
                break
            game.apply(seat, agents[seat].decide(game.view(seat)))
            steps += 1
        self.assertTrue(game.over, '理性型自对弈打不完')
        game.settle()
        self.assertEqual(sum((game.delta or {}).values()), 0)
        self.assertEqual(sum(a.stats['errors'] for a in agents.values()), 0)


class TestSoloRoster(unittest.TestCase):
    """单机开局的对手：来自档案、名字不带风格、可用 --ai-show-style 临时显示。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, 'ai_profiles.json')

    def tearDown(self):
        self.tmp.cleanup()

    def _args(self, **kw):
        class A:
            pass
        a = A()
        a.seed = 42
        a.ai_level = 'auto'
        a.ai_style = 'mixed'
        a.ai_profiles = self.path
        a.ai_show_style = False
        for k, v in kw.items():
            setattr(a, k, v)
        return a

    def test_names_have_no_style_suffix(self):
        from mjpilot.cli.solo import _solo_opponents
        nicks, agents, seats_pid = _solo_opponents(self._args(), 42)
        self.assertEqual(len(nicks), 3)
        self.assertEqual(len(agents), 3)
        for nick in nicks:
            for name in ('理性型', '效率型'):
                self.assertNotIn(name, nick)
        self.assertEqual(sorted(seats_pid), [1, 2, 3])

    def test_show_style_flag(self):
        from mjpilot.cli.solo import _solo_opponents
        nicks, _, _ = _solo_opponents(self._args(ai_show_style=True), 42)
        self.assertTrue(any('型' in n for n in nicks))

    def test_same_seed_same_opponents(self):
        from mjpilot.cli.solo import _solo_opponents
        a = _solo_opponents(self._args(), 42)
        b = _solo_opponents(self._args(), 42)
        self.assertEqual(a[0], b[0])
        self.assertEqual(a[2], b[2])

    def test_style_override(self):
        from mjpilot.cli.solo import _solo_opponents
        _, agents, _ = _solo_opponents(self._args(ai_style='rational'), 7)
        self.assertTrue(all(a.style == 'rational' for a in agents.values()))

    def test_level_override(self):
        from mjpilot.cli.solo import _solo_opponents
        _, agents, _ = _solo_opponents(self._args(ai_level='hard'), 7)
        self.assertTrue(all(a.level == 'hard' for a in agents.values()))

    def test_random_style_picks_registered_templates(self):
        from mjpilot.cli.solo import _solo_opponents
        _, agents, _ = _solo_opponents(self._args(ai_style='random'), 7)
        self.assertTrue(all(a.style in STYLES for a in agents.values()))


if __name__ == '__main__':
    unittest.main()


class TestEVModelPieces(unittest.TestCase):
    """v3 三项模型改动的单测：听口扣河 / 摸牌机会价值 / 对手放铳倾向。"""

    def _game_with_river(self, seed=21):
        """打到一个有牌河、有明牌可见的中盘局面。"""
        game = Game(seed=seed)
        for s in range(4):
            game.apply(s, {'kind': 'miss', 'suit': 2})
        for _ in range(8):
            seat = next((s for s in range(4) if game.actions(s)), None)
            if seat is None:
                break
            opts = game.actions(seat)
            if 'discard' in opts:
                hand = game.players[seat].hand
                tile = next(t for t in range(27) if hand[t])
                game.apply(seat, {'kind': 'discard', 'tile': tile})
            elif 'pass' in opts:
                game.apply(seat, {'kind': 'pass'})
            else:
                break
        return game

    def test_waits_river_counts_more_than_waiting(self):
        """同一手牌：扣河后的剩余张数必须 ≤ 只扣手牌的剩余张数。"""
        from mjpilot.core.hu import TILE_TYPES
        tid = lambda s, r: s * 9 + r - 1
        hand = [0] * TILE_TYPES
        for r in range(1, 10):
            hand[tid(0, r)] += 1
        for _ in range(3):
            hand[tid(1, 1)] += 1
        hand[tid(1, 5)] += 1                     # 听 5 筒（13 张）
        ai = RuleAI('normal', rng=random.Random(1), style='rational')
        plain = ai._waits(list(hand), [], 0, 2)
        self.assertTrue(plain)
        view = {'me': {'seat': 0, 'hand': list(hand), 'missing': 2, 'melds': []},
                'players': [{'seat': 0, 'hand_count': 13}, {'seat': 1, 'hand_count': 13}],
                'river_rows': [[(1, tid(1, 5), ''), (2, tid(1, 5), '')]],
                'actions': ['discard']}
        river = ai._waits_river(list(hand), [], 0, 2, view)
        self.assertLessEqual(sum(river.values()), sum(plain.values()))
        self.assertEqual(river.get(tid(1, 5), 0), max(0, plain[tid(1, 5)] - 2))

    def test_looseness_prefers_middle_discards(self):
        ai = RuleAI('normal', rng=random.Random(2), style='rational')
        mid = {'me': {'seat': 0, 'hand': [0] * 27, 'missing': 2, 'melds': []},
               'players': [{'seat': 0, 'hand_count': 13},
                           {'seat': 1, 'hand_count': 13, 'missing': 2}],
               'river_rows': [[(1, t, '') for t in (4, 5, 6, 14, 15, 16)]],
               'actions': ['discard']}
        tight = dict(mid, river_rows=[[(1, t, '') for t in (0, 8, 9, 17, 18, 26)]])
        loose_mid = ai._looseness(mid)[0]
        loose_tight = ai._looseness(tight)[0]
        self.assertGreater(loose_mid, loose_tight)
        self.assertTrue(0.0 <= loose_tight <= 1.0)

    def test_loose_opponent_is_less_threatening(self):
        ai = RuleAI('normal', rng=random.Random(3), style='rational')
        base = {'me': {'seat': 0, 'hand': [0] * 27, 'missing': 2, 'melds': []},
                'players': [{'seat': 0, 'hand_count': 13},
                            {'seat': 1, 'hand_count': 13, 'missing': 2}],
                'actions': ['discard'], 'cur_round': 6, 'wall_left': 30}
        loose = dict(base, river_rows=[[(1, t, '') for t in (4, 5, 6, 13, 14, 15)]])
        tight = dict(base, river_rows=[[(1, t, '') for t in (0, 8, 9, 17, 26, 26)]])
        self.assertLess(ai._opp_pressure(loose)[0][0], ai._opp_pressure(tight)[0][0])

    def test_draw_value_makes_pung_costlier(self):
        """摸牌机会定价越高，同向听的碰越难过关。"""
        game = Game(seed=8)
        for s in range(4):
            game.apply(s, {'kind': 'miss', 'suit': 2})
        seat = 0
        tile = next(t for t in range(27) if game.players[0].hand[t])
        game.turn = 0
        game.apply(0, {'kind': 'discard', 'tile': tile})
        target = next(s for s in range(4) if game.actions(s) and 'pung' in game.actions(s))
        view = game.view(target)
        cheap = RuleAI('normal', rng=random.Random(4), style='rational',
                       ev_params={'kappa_d': 0.0})
        pricey = RuleAI('normal', rng=random.Random(4), style='rational',
                        ev_params={'kappa_d': 9.0})
        self.assertEqual(cheap.decide(view)['kind'], 'pung')
        self.assertEqual(pricey.decide(view)['kind'], 'pass')


class TestProfileRounds(unittest.TestCase):
    """多轮：用档案池连打若干局，检查零和、无异常、两种风格都出现过。"""

    def test_profile_pool_multi_round(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, 'ai_profiles.json')
        pool = ensure_profiles(path, minimum=12)
        seen_styles, games = set(), 0
        for seed in range(6):
            picked = pick_profiles(random.Random(seed), 3, profiles=pool)
            self.assertEqual(len(picked), 3)
            agents = {seat: p.make_agent() for seat, p in zip((1, 2, 3), picked)}
            for p in picked:
                seen_styles.add(p.style)
            agents[0] = RuleAI('normal', rng=random.Random(seed), style='efficiency')
            game = Game(seed=100 + seed)
            steps = 0
            while not game.over and steps < 5000:
                seat = next((s for s in range(4) if game.actions(s)), None)
                if seat is None:
                    break
                game.apply(seat, agents[seat].decide(game.view(seat)))
                steps += 1
            self.assertTrue(game.over, f'seed={seed} 打不完')
            game.settle()
            self.assertEqual(sum((game.delta or {}).values()), 0)
            self.assertEqual(sum(a.stats['errors'] for a in agents.values()), 0)
            games += 1
        self.assertEqual(games, 6)
        self.assertIn('rational', seen_styles)
        self.assertIn('efficiency', seen_styles)


class TestCalibrationHarness(unittest.TestCase):
    """标定工具的两个坑：常数不能覆盖风格权重；等权重时排序不变（数学事实）。"""

    def test_ev_params_do_not_clobber_style_weights(self):
        from tools.calibrate_ev import STYLE_KEYS, ev_params_for
        from mjpilot.agents.rule_ai import EV_DEFAULTS

        params = ev_params_for(dict(EV_DEFAULTS))
        for key in STYLE_KEYS:
            self.assertNotIn(key, params, f'{key} 属档案权重，不该出现在常数覆盖里')
        self.assertIn('kappa_g', params)

    def test_explicit_home_params_win(self):
        from tools.calibrate_ev import ev_params_for
        from mjpilot.agents.rule_ai import EV_DEFAULTS

        params = ev_params_for(dict(EV_DEFAULTS), {'w_g': 0.62, 'w_l': 0.62})
        self.assertEqual(params['w_g'], 0.62)
        self.assertEqual(params['w_l'], 0.62)

    def test_equal_weights_do_not_change_ranking(self):
        """w_g == w_l 时整体缩放不改变决策：C(0.62) 与 D(0.68) 必须逐手一致。"""
        game, _ = _play(seed=31)
        view = game.view(0)
        a = RuleAI('normal', rng=random.Random(9), style='rational',
                   ev_params={'w_g': 0.62, 'w_l': 0.62})
        b = RuleAI('normal', rng=random.Random(9), style='rational',
                   ev_params={'w_g': 0.68, 'w_l': 0.68})
        self.assertEqual(a.decide(view), b.decide(view))


class TestPairedStatistics(unittest.TestCase):
    """衡量口径：单局噪声大，必须报标准误；配对比较用同一副牌消掉发牌运气。"""

    def test_evaluate_reports_noise(self):
        from tools.calibrate_ev import evaluate
        from mjpilot.agents.rule_ai import EV_DEFAULTS

        res = evaluate(dict(EV_DEFAULTS), 4, 1000, 'normal', 0.005)
        self.assertTrue(res['ok'])
        self.assertIn('net_sd', res)
        self.assertIn('net_se', res)
        self.assertGreaterEqual(res['net_sd'], 0.0)
        self.assertGreaterEqual(res['net_se'], 0.0)

    def test_paired_same_policy_is_identical(self):
        """同一策略自配对：同一副牌必然打出同一局 → 差值 0、全部平局。"""
        from tools.calibrate_ev import paired_evaluate
        from mjpilot.agents.rule_ai import EV_DEFAULTS

        res = paired_evaluate(dict(EV_DEFAULTS), 3, 1000, 'rational', 'rational',
                              'efficiency')          # 不给 budget：配对模式内部用足量预算
        self.assertTrue(res['ok'])
        self.assertEqual(res['diff_mean'], 0.0)
        self.assertEqual(res['ties'], res['pairs'])

    def test_paired_params_are_per_arm(self):
        """A 方与 B 方可以各自钉死权重（`--home-params` / `--paired-params`）。"""
        from tools.calibrate_ev import paired_evaluate
        from mjpilot.agents.rule_ai import EV_DEFAULTS

        res = paired_evaluate(dict(EV_DEFAULTS), 3, 1000, 'rational', 'rational',
                              'efficiency',
                              home_params={'w_g': 1.5, 'w_l': 0.5},
                              b_params={'w_g': 0.6, 'w_l': 1.5})
        self.assertTrue(res['ok'])
        self.assertIn('diff_se', res)
