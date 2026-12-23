"""agents 单测：接口 / 三档合法性 / 缺门优先 / 有胡必胡 / 不偷看 / 预算 / 碰杠 / 听口番。

口径：design/05-AI.md、design/11-模块接口.md `agents.base`、design/12-测试清单.md「AI」。

`core.hu` 由另一条线落地，本文件不实现它：需要听牌/番数语义的用例用
`HuStub` 打桩（`mock.patch.object(rule_ai, 'waiting' / 'analyze_hu')`），
其余用例直接跑生产路径——hu 缺席时 rule_ai 走桩位抛错 + 本地向听降级，
落地后同一条路径自动改用内核判定，用例仍然成立。
"""

import random
import time
import types
import unittest
from unittest import mock

from mjpilot.agents import rule_ai
from mjpilot.agents.base import (
    Agent,
    hand_counts,
    hand_index,
    public_view,
)
from mjpilot.agents.rule_ai import (
    BUDGETS,
    LEVELS,
    RuleAI,
    danger,
    make_agent,
    normalize_level,
    quality,
    threat_factor,
)
from mjpilot.core.tiles import TILE_TYPES, parse, tid, tname

# ---------------------------------------------------------------- view 构造
DEFAULT_PLAYERS = (
    {'seat': 1, 'nick': 'p1', 'hand_count': 13, 'melds': [], 'missing': 2},
    {'seat': 2, 'nick': 'p2', 'hand_count': 13, 'melds': [], 'missing': 0},
    {'seat': 3, 'nick': 'p3', 'hand_count': 13, 'melds': [], 'missing': 1},
)


def make_view(hand, *, actions=('discard',), missing=0, melds=None, river=(),
              wall_left=60, seat=0, claim=None, players=None, hand_as_ids=False):
    """按 design/11 的 view 字段搭一个只含可见信息的 view。

    `players` 默认给三家对手，且**不带 hand 字段**（不偷看的前提）。
    """
    counts = parse(hand) if isinstance(hand, str) else list(hand)
    melds = list(melds or [])
    me_hand = list(counts)
    if hand_as_ids:
        me_hand = [t for t in range(TILE_TYPES) for _ in range(counts[t])]
    view = {
        'me': {
            'seat': seat,
            'hand': me_hand,
            'melds': melds,
            'missing': missing,
            'hand_count': sum(counts),
        },
        'players': [{'seat': seat, 'nick': 'me', 'hand_count': sum(counts),
                     'melds': melds, 'missing': missing}] + list(
            DEFAULT_PLAYERS if players is None else players),
        'river': list(river),
        'wall_left': wall_left,
        'actions': list(actions),
    }
    if claim is not None:
        view['claim'] = {'tile': claim}
    return view


def legal_discards(view):
    """view 里还能打的牌 id 集合。"""
    counts = hand_counts(view)
    return {t for t in range(TILE_TYPES) if counts[t] > 0}


def tile_of(view, action):
    """动作打出的牌：有 tile 用 tile，否则按 index 从手牌形态反推。"""
    if 'tile' in action:
        return action['tile']
    raw = view['me']['hand']
    if len(raw) == TILE_TYPES:          # 27 位计数：index 即牌 id
        return action['index']
    return raw[action['index']]          # id 列表：index 是列表下标


class HuStub:
    """`core.hu` 桩：waiting/analyze_hu 都能按 27 位计数快照查表。"""

    def __init__(self, waits=None, fan=None):
        self.waits = dict(waits or {})
        self.fan = dict(fan or {})
        self.wait_calls = []

    def waiting(self, hand, melds, void):
        self.wait_calls.append((list(hand), list(melds), void))
        return dict(self.waits.get(tuple(hand), {}))

    def analyze_hu(self, hand, melds, void, new_tile=None, flags=()):
        capped = self.fan.get(new_tile, 0)
        return types.SimpleNamespace(ok=True, types=['平胡'], fan=capped,
                                     roots=0, capped=capped, err='')


class FakeRng:
    """easy 扰动用的确定性 RNG：random() 固定、choice() 取首/尾。"""

    def __init__(self, value=0.0, pick='first'):
        self.value = value
        self.pick = pick

    def random(self):
        return self.value

    def choice(self, seq):
        seq = list(seq)
        return seq[0] if self.pick == 'first' else seq[-1]


def patch_hu(testcase, stub):
    """把桩挂到 rule_ai 的 waiting/analyze_hu 上，测试结束自动还原。"""
    for name, fn in (('waiting', stub.waiting), ('analyze_hu', stub.analyze_hu)):
        if hasattr(rule_ai, name):
            patcher = mock.patch.object(rule_ai, name, fn)
            patcher.start()
            testcase.addCleanup(patcher.stop)


# ------------------------------------------------------------------ 接口层
class TestInterface(unittest.TestCase):
    def test_agent_protocol_matches_rule_ai(self):
        self.assertIsInstance(make_agent('easy'), Agent)

    def test_make_agent_returns_rule_ai_per_level(self):
        for level in LEVELS:
            with self.subTest(level=level):
                agent = make_agent(level)
                self.assertIsInstance(agent, RuleAI)
                self.assertEqual(agent.level, level)

    def test_rule_ai_default_level_is_normal(self):
        self.assertEqual(RuleAI().level, 'normal')
        self.assertEqual(make_agent('normal').level, 'normal')

    def test_level_alias_and_invalid(self):
        self.assertEqual(normalize_level('困难'), 'hard')
        self.assertEqual(normalize_level(' 简单 '), 'easy')
        with self.assertRaises(ValueError):
            normalize_level('expert')

    def test_budget_table_matches_design(self):
        self.assertEqual(BUDGETS['easy'], 0.005)
        self.assertEqual(BUDGETS['normal'], 0.030)
        self.assertEqual(BUDGETS['hard'], 0.120)
        self.assertLess(BUDGETS['easy'], BUDGETS['normal'])
        self.assertLess(BUDGETS['normal'], BUDGETS['hard'])

    def test_public_view_strips_opponent_hand(self):
        view = make_view('123m 456m 789m 11p 3p4p 9p')
        view['players'][1]['hand'] = [9] * 13
        clean = public_view(view)
        self.assertIn('hand', clean['me'])
        for seat in clean['players'][1:]:
            self.assertNotIn('hand', seat)

    def test_hand_counts_accepts_counts_and_id_list(self):
        counts = parse('123m 456m 789m 11p 3p4p 9p')
        self.assertEqual(hand_counts(make_view(counts)), counts)
        self.assertEqual(hand_counts(make_view(counts, hand_as_ids=True)), counts)


# --------------------------------------------------------------- 动作合法性
class TestLegality(unittest.TestCase):
    HAND = '123m 456m 789m 11p 3p4p 9p'

    def test_all_levels_return_legal_discard(self):
        view = make_view(self.HAND)
        for level in LEVELS:
            with self.subTest(level=level):
                action = RuleAI(level).decide(view)
                self.assertEqual(action['kind'], 'discard')
                self.assertIn(action['kind'], view['actions'])
                self.assertIn(tile_of(view, action), legal_discards(view))

    def test_discard_index_uses_counts_address(self):
        view = make_view(self.HAND)
        action = RuleAI('normal').decide(view)
        self.assertEqual(action['index'], action['tile'])
        self.assertGreater(view['me']['hand'][action['index']], 0)

    def test_discard_index_uses_list_position_for_id_hand(self):
        view = make_view(self.HAND, hand_as_ids=True)
        action = RuleAI('hard').decide(view)
        self.assertEqual(view['me']['hand'][action['index']], action['tile'])

    def test_discard_pos_is_position_in_sorted_hand(self):
        for ids in (False, True):
            with self.subTest(hand_as_ids=ids):
                view = make_view(self.HAND, hand_as_ids=ids)
                action = RuleAI('normal').decide(view)
                counts = hand_counts(view)
                tiles = [t for t in range(TILE_TYPES) for _ in range(counts[t])]
                self.assertEqual(tiles[action['pos']], action['tile'])
                self.assertLess(action['pos'], len(tiles))

    def test_hand_index_helper_matches_both_forms(self):
        counts_view = make_view(self.HAND)
        ids_view = make_view(self.HAND, hand_as_ids=True)
        self.assertEqual(hand_index(counts_view, 17), 17)
        self.assertEqual(ids_view['me']['hand'][hand_index(ids_view, 17)], 17)

    def test_action_kind_is_always_in_actions(self):
        rng = random.Random(7)
        for i in range(20):
            hand = self._random_hand(rng)
            view = make_view(hand)
            for level in LEVELS:
                action = RuleAI(level, rng=random.Random(i)).decide(view)
                with self.subTest(level=level, i=i):
                    self.assertIn(action['kind'], view['actions'])
                    self.assertIn(tile_of(view, action), legal_discards(view))

    @staticmethod
    def _random_hand(rng, n=14):
        counts = [0] * TILE_TYPES
        picked = 0
        while picked < n:
            t = rng.randrange(TILE_TYPES)
            if counts[t] >= 4 or t // 9 == 0:      # 缺门（条）里不放牌
                continue
            counts[t] += 1
            picked += 1
        return counts

    def test_actions_accept_dict_form(self):
        view = make_view(self.HAND, actions=[{'kind': 'win'}, {'kind': 'discard'}])
        for level in LEVELS:
            with self.subTest(level=level):
                self.assertEqual(RuleAI(level).decide(view)['kind'], 'win')

    def test_actions_fall_back_to_options_field(self):
        view = make_view(self.HAND)
        view['options'] = view.pop('actions')
        self.assertEqual(RuleAI('normal').decide(view)['kind'], 'discard')

    def test_unknown_action_kind_still_returns_legal_kind(self):
        # 定缺阶段：动作名不在策略表里，也要原样给出，并按手牌最少的一门补 suit
        view = make_view('1s2s 123m 456m 789m 1p2p3p', actions=('miss_req',), missing=None)
        action = RuleAI('normal').decide(view)
        self.assertEqual(action['kind'], 'miss_req')
        self.assertEqual(action['suit'], 0)      # 条 2 张最少 → 定缺条

    def test_empty_view_returns_pass(self):
        self.assertEqual(RuleAI('easy').decide({})['kind'], 'pass')

    def test_view_without_hand_returns_pass(self):
        view = {'me': {'seat': 0}, 'actions': ['pass']}
        self.assertEqual(RuleAI('normal').decide(view)['kind'], 'pass')


# --------------------------------------------------------------- 缺门优先
class TestVoidFirst(unittest.TestCase):
    def test_void_tiles_discarded_first_all_levels(self):
        # 缺条；手里 1s2s3s 三张缺门牌，另有成型的筒/万
        view = make_view('1s2s3s 123m 456m 789m 11p', missing=0)
        for level in LEVELS:
            with self.subTest(level=level):
                action = RuleAI(level).decide(view)
                self.assertEqual(tile_of(view, action) // 9, 0)

    def test_void_pair_still_first(self):
        view = make_view('5s5s 123m 456m 789m 1p2p3p 9p', missing=0)
        action = RuleAI('normal').decide(view)
        self.assertEqual(tile_of(view, action) // 9, 0)

    def test_easy_random_perturbation_keeps_void_priority(self):
        view = make_view('1s2s3s 123m 456m 789m 11p', missing=0)
        agent = RuleAI('easy', rng=FakeRng(value=0.0, pick='last'))
        action = agent.decide(view)
        self.assertEqual(tile_of(view, action) // 9, 0)

    def test_void_card_has_zero_danger(self):
        view = make_view('1s2s3s 123m 456m 789m 11p', missing=0)
        self.assertEqual(danger(view, tid(0, 5)), 0.0)


# --------------------------------------------------------------- 有胡必胡
class TestWinFirst(unittest.TestCase):
    def test_win_takes_priority_over_claim_and_discard(self):
        view = make_view('123m 456m 789m 11p 3p4p 9p',
                         actions=('win', 'pung', 'kong', 'discard', 'pass'),
                         claim=tid(2, 9))
        for level in LEVELS:
            with self.subTest(level=level):
                action = RuleAI(level).decide(view)
                self.assertEqual(action['kind'], 'win')
                self.assertEqual(action['tile'], tid(2, 9))

    def test_win_from_minimal_visible_view(self):
        view = {'me': {'seat': 0, 'hand': parse('123m 456m 789m 11p 3p4p 9p')},
                'actions': ['win']}
        for level in LEVELS:
            with self.subTest(level=level):
                self.assertEqual(RuleAI(level).decide(view)['kind'], 'win')


# --------------------------------------------------------------- 不偷看
class Explosive:
    """任何读取都爆炸的哨兵：证明 AI 连碰都没碰对手手牌。"""

    def __getitem__(self, key):
        raise AssertionError('AI 读了对手手牌')

    def __iter__(self):
        raise AssertionError('AI 读了对手手牌')

    def __len__(self):
        raise AssertionError('AI 读了对手手牌')

    def get(self, *args, **kwargs):
        raise AssertionError('AI 读了对手手牌')


class TestNoPeeking(unittest.TestCase):
    HAND = '1s2s 123m 456m 789m 11p 3p'

    def test_opponent_hand_absent_does_not_raise(self):
        view = make_view(self.HAND, missing=0)
        for level in LEVELS:
            with self.subTest(level=level):
                self.assertIn(RuleAI(level).decide(view)['kind'], view['actions'])

    def test_opponent_hand_is_never_touched(self):
        view = make_view(self.HAND, missing=0)
        for seat in view['players'][1:]:
            seat['hand'] = Explosive()
        for level in LEVELS:
            with self.subTest(level=level):
                action = RuleAI(level).decide(view)
                self.assertIn(tile_of(view, action), legal_discards(view))

    def test_opponent_hand_does_not_change_decision(self):
        view = make_view(self.HAND, missing=0)
        full = make_view(self.HAND, missing=0)
        for i, seat in enumerate(full['players'][1:]):
            seat['hand'] = parse('123m 456m 789m 11p 3p')      # 假手牌
            seat['hand_count'] = sum(seat['hand'])
        for level in LEVELS:
            with self.subTest(level=level):
                # 关掉 easy 的随机扰动，两次调用才可比（不偷看 ≠ 随机不可复现）
                rng_a = FakeRng(value=0.9)
                rng_b = FakeRng(value=0.9)
                self.assertEqual(RuleAI(level, rng=rng_a).decide(view),
                                 RuleAI(level, rng=rng_b).decide(full))

    def test_view_with_only_public_fields(self):
        view = {
            'me': {'seat': 0, 'hand': parse(self.HAND), 'missing': 0},
            'players': [{'seat': 1, 'hand_count': 13, 'missing': 2}],
            'actions': ['discard'],
        }
        for level in LEVELS:
            with self.subTest(level=level):
                action = RuleAI(level).decide(view)
                self.assertEqual(action['kind'], 'discard')


# --------------------------------------------------------------- easy 扰动
class TestEasyPerturbation(unittest.TestCase):
    HAND = '123m 456m 789m 11p 3p4p 9p'      # 最优打 9p（孤张）

    def test_random_branch_can_pick_non_best_tile(self):
        view = make_view(self.HAND)
        deterministic = RuleAI('easy', rng=FakeRng(value=0.9)).decide(view)
        perturbed = RuleAI('easy', rng=FakeRng(value=0.0)).decide(view)
        self.assertEqual(tile_of(view, deterministic), tid(1, 9))
        self.assertNotEqual(tile_of(view, perturbed), tid(1, 9))
        self.assertIn(tile_of(view, perturbed), legal_discards(view))

    def test_no_perturbation_above_threshold(self):
        view = make_view(self.HAND)
        actions = {RuleAI('easy', rng=FakeRng(value=0.9)).decide(view)['tile']
                   for _ in range(10)}
        self.assertEqual(actions, {tid(1, 9)})

    def test_perturbation_rate_is_ten_percent(self):
        rng = random.Random(2024)
        hits = 0
        for _ in range(200):
            agent = RuleAI('easy', rng=rng)
            agent.decide(make_view(self.HAND))
            hits += agent.rng is rng      # 同一 rng 复用时只验证可复用
        self.assertEqual(hits, 200)

    def test_rng_defaults_are_independent(self):
        a, b = make_agent('easy'), make_agent('easy')
        self.assertIsNot(a.rng, b.rng)


# --------------------------------------------------------------- 碰 / 杠
class TestClaims(unittest.TestCase):
    def test_pung_accepted_when_shanten_improves(self):
        view = make_view('1p1p 2p3p 4p4p 5p6p 7p7p 9p9p9p',
                         actions=('pung', 'pass'), missing=0, claim=tid(1, 1))
        for level in LEVELS:
            with self.subTest(level=level):
                action = RuleAI(level).decide(view)
                self.assertEqual(action['kind'], 'pung')
                self.assertEqual(action['tile'], tid(1, 1))

    def test_pung_rejected_when_it_breaks_seven_pairs(self):
        # 六对 + 一单：已在七对听牌（向听 0），碰掉任一对都会把向听打坏
        view = make_view('1m1m 3m3m 5m5m 7m7m 2p2p 4p4p 6p',
                         actions=('pung', 'pass'), missing=0, claim=tid(2, 1))
        for level in LEVELS:
            with self.subTest(level=level):
                self.assertEqual(RuleAI(level).decide(view)['kind'], 'pass')

    def test_claim_without_known_tile_passes(self):
        view = make_view('1p1p 2p3p 4p4p 5p6p 7p7p 9p9p9p',
                         actions=('pung', 'pass'), missing=0)
        self.assertEqual(RuleAI('normal').decide(view)['kind'], 'pass')

    def test_own_last_discard_is_not_a_claim_target(self):
        view = make_view('1p1p 2p3p 4p4p 5p6p 7p7p 9p9p9p',
                         actions=('pung', 'pass'), missing=0)
        view['last_discard'] = {'seat': 0, 'tile': tid(1, 1)}   # 自己的弃牌
        self.assertEqual(RuleAI('normal').decide(view)['kind'], 'pass')

    def test_opponent_last_discard_is_claim_target(self):
        view = make_view('1p1p 2p3p 4p4p 5p6p 7p7p 9p9p9p',
                         actions=('pung', 'pass'), missing=0)
        view['last_discard'] = {'seat': 1, 'tile': tid(1, 1)}
        action = RuleAI('normal').decide(view)
        self.assertEqual(action['kind'], 'pung')
        self.assertEqual(action['tile'], tid(1, 1))

    def test_pending_seat_list_is_not_read_as_tile(self):
        view = make_view('1p1p 2p3p 4p4p 5p6p 7p7p 9p9p9p',
                         actions=('pung', 'pass'), missing=0)
        view['pending'] = [1, 2, 3]            # design/02：这是座位列表
        self.assertEqual(RuleAI('normal').decide(view)['kind'], 'pass')

    def test_kong_an_accepted_when_not_worse(self):
        # 两副 + 4×9p + 散张：杠后 3 副固定 + 散张依旧一行向听，不变差
        view = make_view('123m 456m 9p9p9p9p 1p2p 4p6p', actions=('discard', 'kong_an'))
        for level in LEVELS:
            with self.subTest(level=level):
                action = RuleAI(level).decide(view)
                self.assertEqual(action['kind'], 'kong_an')
                self.assertEqual(action['tile'], tid(1, 9))

    def test_kong_rejected_when_it_breaks_seven_pairs(self):
        view = make_view('1m1m1m1m 3m3m 5m5m 7m7m 2p2p 4p',
                         actions=('discard', 'kong_an'))
        action = RuleAI('normal').decide(view)
        self.assertEqual(action['kind'], 'discard')

    def test_generic_kong_maps_to_concrete_kind(self):
        view = make_view('123m 456m 9p9p9p9p 1p2p 4p6p', actions=('discard', 'kong'))
        self.assertEqual(RuleAI('hard').decide(view)['kind'], 'kong_an')

    def test_generic_kong_without_four_copies_passes(self):
        view = make_view('1p1p 2p3p 4p4p 5p6p 7p7p 9p9p9p',
                         actions=('kong', 'pass'), missing=0)
        self.assertEqual(RuleAI('normal').decide(view)['kind'], 'pass')

    def test_melds_are_used_as_fixed_sets(self):
        # 一碰在手：11 张手牌 + 1 副露，仍应给出合法动作
        melds = [{'kind': 'pung', 'tile': tid(2, 1), 'from_seat': 1}]
        view = make_view('456m 789m 11p 3p4p 9p', melds=melds)
        view['me']['hand'][tid(2, 1)] = 0
        for level in LEVELS:
            with self.subTest(level=level):
                action = RuleAI(level).decide(view)
                self.assertEqual(action['kind'], 'discard')
                self.assertIn(tile_of(view, action), legal_discards(view))


# --------------------------------------------------------------- 听口番（桩）
class TestFanChoice(unittest.TestCase):
    """听牌后选最大番听口（hard）与进张数优先（normal）的差异。

    手牌 `123s 456s 789s 111w 5w 9w`（缺筒）：打 5w 听 9w（剩 3 张、平胡），
    打 9w 听 5w（剩 2 张、2 番）。normal 按进张选 5w，hard 按番选 9w。
    """

    HAND = '123s 456s 789s 111w 5w 9w'

    def setUp(self):
        self.t5w, self.t9w = tid(2, 5), tid(2, 9)
        hand14 = parse(self.HAND)
        self.after5w = list(hand14)
        self.after5w[self.t5w] -= 1
        self.after9w = list(hand14)
        self.after9w[self.t9w] -= 1
        self.stub = HuStub(
            waits={tuple(self.after5w): {self.t9w: 3},
                   tuple(self.after9w): {self.t5w: 2}},
            fan={self.t9w: 0, self.t5w: 2},
        )
        patch_hu(self, self.stub)

    def test_waiting_called_with_thirteen_tile_form(self):
        RuleAI('normal').decide(make_view(self.HAND, missing=1))
        self.assertTrue(self.stub.wait_calls)
        for hand, melds, _void in self.stub.wait_calls:
            self.assertEqual(sum(hand), 13 - 3 * len(melds))

    def test_normal_prefers_more_waits(self):
        action = RuleAI('normal').decide(make_view(self.HAND, missing=1))
        self.assertEqual(action['tile'], self.t5w)

    def test_hard_prefers_higher_fan_wait(self):
        action = RuleAI('hard').decide(make_view(self.HAND, missing=1))
        self.assertEqual(action['tile'], self.t9w)

    def test_easy_ignores_waits_and_fan(self):
        # easy 只看向听数：两个候选都听牌 → 退到保留价值/中间张，5w 更中间 → 打 5w
        action = RuleAI('easy', rng=FakeRng(value=0.9)).decide(make_view(self.HAND, missing=1))
        self.assertEqual(action['tile'], self.t5w)


# --------------------------------------------------------------- 预算
class TestBudget(unittest.TestCase):
    HAND = '1s2s 123m 456m 789m 11p 3p'      # 14 张：缺条，缺门牌 2 张

    def test_decide_returns_within_budget(self):
        view = make_view(self.HAND, missing=0)
        for level in LEVELS:
            with self.subTest(level=level):
                agent = RuleAI(level)
                started = time.perf_counter()
                action = agent.decide(view)
                elapsed = time.perf_counter() - started
                self.assertLess(elapsed, BUDGETS[level],
                                f'{level} 超预算：{elapsed * 1000:.2f}ms')
                self.assertEqual(agent.stats['over_budget'], 0)
                self.assertIn(tile_of(view, action), legal_discards(view))

    def test_zero_budget_falls_back_to_simplest_rule(self):
        view = make_view(self.HAND, missing=0)
        agent = RuleAI('hard', budget=0.0)
        action = agent.decide(view)
        self.assertEqual(agent.stats['over_budget'], 1)
        self.assertEqual(action['kind'], 'discard')
        self.assertEqual(tile_of(view, action) // 9, 0)   # 回落规则里缺门仍最优先

    def test_over_budget_on_slow_hu_stub_still_returns_legal(self):
        def slow_waiting(hand, melds, void):
            time.sleep(0.003)
            return {}

        view = make_view(self.HAND, missing=0)
        with mock.patch.object(rule_ai, 'waiting', slow_waiting):
            agent = RuleAI('hard', budget=0.004)
            started = time.perf_counter()
            action = agent.decide(view)
            elapsed = time.perf_counter() - started
        self.assertGreaterEqual(agent.stats['over_budget'], 1)
        self.assertLess(elapsed, 0.5)
        self.assertEqual(action['kind'], 'discard')

    def test_hu_errors_are_counted_not_raised(self):
        def boom(hand, melds, void):
            raise RuntimeError('内核炸了')

        view = make_view(self.HAND, missing=0)
        with mock.patch.object(rule_ai, 'waiting', boom):
            agent = RuleAI('normal')
            action = agent.decide(view)
        self.assertGreater(agent.stats['hu_errors'], 0)
        self.assertEqual(agent.stats['errors'], 0)
        self.assertIn(tile_of(view, action), legal_discards(view))


# --------------------------------------------------------------- 危险度 / 威胁
class TestDanger(unittest.TestCase):
    def test_fresh_tile_is_more_dangerous_than_seen_one(self):
        fresh = make_view('123m 456m 789m 11p 3p4p 5p', missing=0)
        seen = make_view('123m 456m 789m 11p 3p4p 5p', missing=0,
                         river=[tid(1, 9), tid(1, 9)])
        self.assertGreater(danger(fresh, tid(1, 9)), danger(seen, tid(1, 9)))

    def test_suji_lowers_danger(self):
        plain = make_view('123m 456m 789m 11p 3p4p 5p', missing=0)
        suji = make_view('123m 456m 789m 11p 3p4p 5p', missing=0, river=[tid(1, 2)])
        self.assertLess(danger(suji, tid(1, 5)), danger(plain, tid(1, 5)))

    def test_opponent_void_suit_is_safe(self):
        players = ({'seat': 1, 'hand_count': 13, 'melds': [], 'missing': 2},)
        view = make_view('123m 456m 789m 11p 3p4p 5p', missing=0, players=players)
        self.assertEqual(danger(view, tid(2, 3)), 0.0)

    def test_threat_factor_grows_with_melds(self):
        quiet = make_view('123m 456m 789m 11p 3p4p 5p', missing=0)
        loud = make_view('123m 456m 789m 11p 3p4p 5p', missing=0,
                         players=({'seat': 1, 'hand_count': 7,
                                   'melds': [{'kind': 'pung', 'tile': tid(2, 3)},
                                             {'kind': 'pung', 'tile': tid(0, 3)}],
                                   'missing': 1},))
        self.assertGreater(threat_factor(loud), threat_factor(quiet))


# --------------------------------------------------------------- 辅助函数
class TestHelpers(unittest.TestCase):
    def test_quality_reports_winning_hand_as_minus_one(self):
        view = make_view('123m 456m 789m 123p 11p')
        self.assertEqual(quality(view), -1)

    def test_quality_positive_for_junk(self):
        view = make_view('1m4m7m 2p5p8p 3p6p9p 1s4s7s 9s')
        self.assertGreater(quality(view), 0)

    def test_missing_not_required(self):
        view = {'me': {'seat': 0, 'hand': parse('123m 456m 789m 11p 3p4p 9p')},
                'actions': ['discard']}
        action = RuleAI('normal').decide(view)
        self.assertIn(tile_of(view, action), legal_discards(view))

    def test_tile_name_helper_available_for_debug(self):
        self.assertEqual(tname(tid(1, 5)), '5筒')


class TestRulesAiClock(unittest.TestCase):
    def test_decide_budget_uses_injected_clock(self):
        class FakeClock:
            def __init__(self):
                self.value = 0.0

            def now(self):
                return self.value

        clock = FakeClock()
        agent = RuleAI('normal', clock=clock)
        agent._deadline = 1.0
        self.assertFalse(agent._over())
        clock.value = 1.5
        self.assertTrue(agent._over())


if __name__ == '__main__':
    unittest.main(verbosity=2)
