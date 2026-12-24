#!/usr/bin/env python3
"""capture_fixtures.py — 用真实 mjpilot.bridge 驱动对局，生成 iOS 开发用的状态样例。

用法（推荐 Python 3.12，交接包根目录或任意目录均可）：

    /Users/lixiaobai/AIWork/.venv-mjpilot/bin/python ios/scripts/capture_fixtures.py
    /Users/lixiaobai/AIWork/.venv-mjpilot/bin/python ios/scripts/capture_fixtures.py --check
    ... --out /tmp/other-dir

产物（默认写入 <交接包根目录>/ios/Fixtures/）：
  * <name>.json              每个文件都是 `mjpilot.bridge.Table` 返回的 **原始 state 对象**
                             （字段一个不删、一个不造；pretty-print 只为方便阅读）。
  * traces/*.json            实测轨迹/核对报告：外层是我们加的包装字段，内层 `state`
                             仍是 bridge 原始返回；`traces/settlement_checks.json`
                             与 `traces/session_roundtrip.json` 是自动核对结论。
  * index.json               清单：每个样例的 seed / 策略 / 场景 / 标签 / 说明。

重要约定（详见 docs/ios/state-matrix.md）：
  * 本脚本 **不使用 `auto_step`** 驱动对局：`auto_step` 的托管代理用未播种 rng 采风格参数，
    同一 seed 的托管结局不保证可复现（实测 seed 3/4/7/15/191 多次运行不同）。
    `auto_step` 只由 iOS 在「托管」开启时调用；样例里的「人」由下方确定性策略代打。
  * AI 对手：level=normal，档案来自临时 data_dir 自动生成的默认 12 人池；normal 档决策
    不使用 rng（风格参数由档案 seed 固定），因此「同一 seed + 同一策略」逐字节可复现。
  * 所有对局都在临时目录里进行，对手是本地虚拟档案（老李/小陈/…），无任何真实玩家数据。
    `data_dir` 的绝对临时路径不会写进 fixture；只有 save_session 原始串才带路径（不入库）。
  * `--check` 会在内存里重新生成全部产物并与磁盘逐 JSON 对比（退出码 0/1）；
    仅 `traces/window_resume_observed.json` 是墙钟观测（含真实等待秒数），不参与严格对比。
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import shutil
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mjpilot.bridge import Table  # noqa: E402

FIXTURES_SCHEMA = 'mjpilot.ios.fixtures/v1'
TRACE_SCHEMA = 'mjpilot.ios.trace/v1'
CHECKS_SCHEMA = 'mjpilot.ios.checks/v1'
LEVEL = 'normal'

# ---------------------------------------------------------------------------
# 确定性「人」策略（替代玩家点击；不调用 auto_step / 不依赖未播种 rng）
# ---------------------------------------------------------------------------
PASSIVE = {
    'name': 'passive',
    'desc': '定缺选张数最少一门；响应窗口只胡不碰不杠（否则过）；有自摸必胡；不主动杠。',
    'miss_mode': 'min', 'claim': 'pass', 'take_win': True, 'self_kong': False, 'keep_missing': False,
}
AGGRESSIVE = {
    'name': 'aggressive',
    'desc': '定缺选张数最少一门；响应窗口有胡必胡、否则优先杠/碰（能杠就杠）；有自摸必胡；'
            '自家回合有可杠选项就杠（按 kongs[] 顺序取第一个）。',
    'miss_mode': 'min', 'claim': 'best', 'take_win': True, 'self_kong': True, 'keep_missing': False,
}
PIG = {
    'name': 'pig',
    'desc': '故意保留定缺花色牌、不胡不碰不杠，用于构造花猪/查叫流局（定缺仍选最少一门）。',
    'miss_mode': 'min', 'claim': 'pass', 'take_win': False, 'self_kong': False, 'keep_missing': True,
}
PIG_CLAIM = {
    'name': 'pig_claim',
    'desc': '同 pig，但响应窗口优先杠/碰、自家回合有可杠选项就杠；仍不胡且保留缺门牌。',
    'miss_mode': 'min', 'claim': 'best', 'take_win': False, 'self_kong': True, 'keep_missing': True,
}


def full_hand(st):
    """当前完整手牌 = hand（排序、已去掉刚摸的 drawn）+ drawn 单牌。"""
    h = list(st['hand'])
    if st.get('drawn', -1) >= 0:
        h.append(st['drawn'])
    return sorted(h)


def choose_exchange(st, cfg):
    """换三张：从「张数 ≥ 3 且张数最少」的花色里取最小的三张 id（可重复）。"""
    hand = full_hand(st)
    counts = [sum(1 for t in hand if t // 9 == s) for s in range(3)]
    suits = [s for s in range(3) if counts[s] >= 3]
    if not suits:
        raise RuntimeError('换三张：手里没有任何一门 ≥ 3 张')
    s = min(suits, key=lambda x: (counts[x], x))
    return sorted(t for t in hand if t // 9 == s)[:3]


def choose_miss(st, cfg):
    hand = full_hand(st)
    counts = [sum(1 for t in hand if t // 9 == s) for s in range(3)]
    return min(range(3), key=lambda s: (counts[s], s))


def choose_discard(st, cfg):
    hand = full_hand(st)
    missing = st['me']['missing']
    keep_missing = cfg.get('keep_missing', False)
    pool = [t for t in hand if t // 9 != missing]
    if not pool:
        pool = hand
    if not keep_missing:
        miss_pool = [t for t in hand if t // 9 == missing]
        if miss_pool:
            pool = miss_pool
    counts = {t: hand.count(t) for t in set(hand)}
    # 优先打孤张、再打小 id，完全确定。
    return min(pool, key=lambda t: (counts[t], t))


def choose_kong(st, cfg):
    allow = cfg.get('kong_kinds', ('kong_an', 'kong_add'))
    for k in st.get('kongs') or []:
        if k['kind'] in allow:
            return k
    return None


def choose_action(st, cfg):
    """返回 (kind, kwargs) 或 None（此时应走 ai_step / 已结束）。"""
    acts = st['actions']
    if not acts:
        return None
    if 'exchange' in acts:
        return ('exchange', {'tiles': ','.join(str(t) for t in choose_exchange(st, cfg))})
    if 'miss' in acts:
        return ('miss', {'suit': choose_miss(st, cfg)})
    window = st.get('window')
    if window is not None and 'pass' in acts:
        if 'win' in acts and cfg.get('take_win', True):
            return ('win', {})
        claim = cfg.get('claim', 'pass')
        if claim == 'best':
            for k in ('kong_direct', 'pung'):
                if k in acts and k in cfg.get('allow_claims', ('kong_direct', 'pung')):
                    return (k, {})
        return ('pass', {})
    if 'discard' in acts:
        if 'win' in acts and cfg.get('take_win', True):
            return ('win', {})
        if cfg.get('self_kong', False):
            k = choose_kong(st, cfg)
            if k is not None:
                return (k['kind'], {'tile': k['tile']})
        return ('discard', {'tile': choose_discard(st, cfg)})
    raise RuntimeError(f'策略无法处理 actions={acts}')


# ---------------------------------------------------------------------------
# 会话封装：记录每一步的原始返回与调用参数（用于生成 action_log）
# ---------------------------------------------------------------------------
class Session:
    def __init__(self, label, seed, policy, exchange_three=False, level=LEVEL):
        self.label = label
        self.seed = seed
        self.policy = policy
        self.exchange_three = exchange_three
        self.level = level
        self.dir = tempfile.mkdtemp(prefix='mjpilot-fixture-')
        self.table = Table(self.dir, level=level, seed=seed, exchange_three=exchange_three)
        self.state = json.loads(self.table.state())
        self.log = [{'method': 'create_table',
                     'args': {'seed': seed, 'level': level, 'exchange_three': exchange_three},
                     'message': self.state['message']}]

    # -- 原始调用 ---------------------------------------------------------
    def _record(self, method, args, state):
        self.state = state
        self.log.append({'method': method, 'args': args, 'message': state['message']})
        return state

    def act(self, kind, **kw):
        raw = self.table.act(kind, **kw)
        return self._record('act', {'kind': kind, **kw}, json.loads(raw))

    def ai_step(self):
        return self._record('ai_step', {}, json.loads(self.table.ai_step()))

    def next_round(self):
        return self._record('next_round', {}, json.loads(self.table.next_round()))

    # -- 策略驱动 ---------------------------------------------------------
    def step_policy(self, cfg=None):
        cfg = self.policy if cfg is None else cfg
        if self.state['ai_only']:
            return self.ai_step()
        action = choose_action(self.state, cfg)
        if action is None:
            raise RuntimeError(f'[{self.label}] 无人工动作但未结束/未 ai_only：{summarize(self.state)}')
        kind, kw = action
        return self.act(kind, **kw)

    def run_until(self, pred, max_steps=800):
        for _ in range(max_steps):
            if pred(self.state):
                return self.state
            self.step_policy()
        raise RuntimeError(f'[{self.label}] run_until 超步数：{summarize(self.state)}')

    def run_to_end(self, max_steps=800):
        return self.run_until(lambda s: s['settled'], max_steps)

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)


def summarize(st):
    return {k: st.get(k) for k in ('phase', 'turn', 'actions', 'ai_only', 'settled', 'window', 'kongs', 'drawn', 'wall_left', 'message')}


# ---------------------------------------------------------------------------
# 自动核对（结算/回看/ledger/轮庄）
# ---------------------------------------------------------------------------
KONG_KINDS = {'kong_direct', 'kong_add', 'kong_an'}
LEDGER_KINDS = {'kong', 'kong_transfer', 'win', 'pig', 'call', 'kong_refund', 'fault'}


def check_settlement(name, st):
    """核对一份 settled state：账面一致性、花猪/查叫描述、终局回看是否够还原四家牌面。"""
    s = st['settle']
    rows = s['rows']
    wins = s['wins']
    delta = {int(k): int(v) for k, v in s['delta'].items()}
    win_by = {w['seat']: w for w in wins}
    issues = []

    # 1) 逐笔 ledger 汇总 == delta == rows[].delta；零和。
    from_ledger = {seat: 0 for seat in range(4)}
    for it in s['ledger']:
        if it['kind'] not in LEDGER_KINDS or it['points'] <= 0 or it['from'] == it['to']:
            issues.append(f'ledger 非法项 {it}')
        from_ledger[it['to']] += it['points']
        from_ledger[it['from']] -= it['points']
    zero_sum = sum(delta.values()) == 0 and sum(r['delta'] for r in rows) == 0
    if not zero_sum:
        issues.append('delta 非零和')
    ledger_ok = all(from_ledger[seat] == delta.get(seat, 0) for seat in range(4))
    if not ledger_ok:
        issues.append(f'ledger 汇总 {from_ledger} != delta {delta}')
    rows_delta_ok = all(int(r['delta']) == delta.get(r['seat'], 0) for r in rows) and len(rows) == 4
    if not rows_delta_ok:
        issues.append('rows[].delta 与 settle.delta 不一致')
    if s['totals'] != st['totals'] or [p['score'] for p in st['players']] != st['totals']:
        issues.append('settle.totals / players[].score / state.totals 不一致')

    # 2) 回看：hand + melds + 胡牌张 == 该家完整牌面。
    #    未胡者终局手牌 13-3f，已胡者（自摸/点炮/抢杠胡）胡牌张均不在 hand 里，需按 wins[] 追加；
    #    每有一杠，实体牌总数 +1（杠 4 张 + 补牌），故期望 13+kongs（未胡）或 14+kongs（已胡）。
    review = []
    for row in rows:
        seat = row['seat']
        melds = row['melds']
        kong_count = sum(1 for m in melds if m['kind'] in KONG_KINDS)
        meld_tiles = sum(4 if m['kind'] in KONG_KINDS else 3 for m in melds)
        win = win_by.get(seat)
        has_win = bool(row['won']) and win is not None
        if bool(row['won']) != (win is not None):
            issues.append(f'seat {seat}: rows[].won 与 wins[] 不一致')
        expected = (14 if has_win else 13) + kong_count
        total = len(row['hand']) + meld_tiles + (1 if has_win else 0)
        ok = total == expected and row['hand_count'] == len(row['hand'])
        if not ok:
            issues.append(f'seat {seat}: 回看牌数 {total} != {expected} 或 hand_count 不一致')
        review.append({
            'seat': seat, 'won': has_win, 'hand_len': len(row['hand']),
            'meld_tiles': meld_tiles, 'kong_count': kong_count,
            'win_tile': win['tile'] if has_win else None,
            'review_total': total, 'expected': expected, 'ok': ok,
        })
    # 已胡者的 win_tile 必须等于 players[].win_tile（settle 与顶层 players 一致）
    for p in st['players']:
        w = win_by.get(p['seat'])
        if w is not None:
            if p['win_tile'] != w['tile'] or p['won'] is not True:
                issues.append(f'seat {p["seat"]}: players[].win_tile 与 settle.wins 不一致')

    # 3) 描述文案：花猪/未听/听 N 番/胡牌/未胡。
    pigs = set(s['pigs'])
    callers = {int(k): int(v) for k, v in s['callers'].items()}
    no_call = set(s['no_call'])
    won_seats = {w['seat'] for w in wins}
    partition = pigs | set(callers) | no_call | won_seats
    overlap = (pigs & set(callers)) | (pigs & no_call) | (callers.keys() & no_call) | (won_seats & (pigs | set(callers) | no_call))
    if s['liuju']:
        # 流局才查花猪/查叫：未胡者必须被 pigs/callers/no_call 恰好划分。
        partition_ok = not overlap and partition == {0, 1, 2, 3}
    else:
        # 非流局（三家胡）：pigs/callers/no_call 恒为空，未胡者 rows[].desc 为「未胡」。
        partition_ok = not overlap and not pigs and not callers and not no_call
    if not partition_ok:
        issues.append(f'pigs/callers/no_call/wins 划分非法：{pigs} {callers} {no_call} {won_seats}')
    desc_ok = True
    for row in rows:
        seat = row['seat']
        desc = row['desc']
        if seat in won_seats:
            w = win_by[seat]
            want = (f"{' '.join(w['types'])} {w['fan']}番 " + ('自摸' if w['selfdraw'] else '点炮')).strip()
            if desc != want:
                desc_ok = False
                issues.append(f'seat {seat}: desc {desc!r} != {want!r}')
        elif seat in pigs:
            res = sum(1 for t in row['hand'] if t // 9 == row['missing'])
            if desc != f'花猪（缺门残留 {res}）':
                desc_ok = False
                issues.append(f'seat {seat}: 花猪 desc {desc!r}（按 hand 算残留 {res}）')
        elif seat in no_call:
            if desc != '未胡·未听':
                desc_ok = False
                issues.append(f'seat {seat}: 未听 desc {desc!r}')
        elif seat in callers:
            if desc != f'未胡·听{callers[seat]}番':
                desc_ok = False
                issues.append(f'seat {seat}: 听牌 desc {desc!r} != 听{callers[seat]}番')
        elif desc != '未胡':
            desc_ok = False
            issues.append(f'seat {seat}: 未胡 desc {desc!r}')

    # 4) 流局/胡牌与 next_dealer 规则（core.rotation：一炮多响→点炮者；否则最先胡牌者；无胡→原庄）。
    liuju_ok = s['liuju'] == (len(wins) < 3)
    if not liuju_ok:
        issues.append(f"liuju={s['liuju']} 与 wins={len(wins)} 不一致")
    ron = [w for w in wins if not w['selfdraw']]
    multi_ron = len(ron) >= 2 and len({(w['from'], w['tile']) for w in ron}) == 1
    if multi_ron:
        want_dealer = ron[0]['from']
    elif wins:
        want_dealer = wins[0]['seat']
    else:
        want_dealer = st['dealer']
    dealer_ok = s['next_dealer'] == want_dealer
    if not dealer_ok:
        issues.append(f"next_dealer={s['next_dealer']} != {want_dealer}")

    return {
        'fixture': name,
        'liuju': s['liuju'],
        'wins': len(wins),
        'multi_ron': multi_ron,
        'zero_sum': zero_sum,
        'ledger_matches_delta': ledger_ok,
        'rows_match_delta': rows_delta_ok,
        'partition_ok': partition_ok,
        'desc_rules_ok': desc_ok,
        'next_dealer_rule_ok': dealer_ok,
        'next_dealer': s['next_dealer'],
        'review_rule': 'hand_len + meld_tiles + (1 if won else 0) == (14 if won else 13) + kong_count',
        'review': review,
        'all_review_ok': all(r['ok'] for r in review),
        'issues': issues,
    }


# ---------------------------------------------------------------------------
# 构建全部产物
# ---------------------------------------------------------------------------
def build():
    """返回 {相对 ios/Fixtures 的路径: JSON 对象}。"""
    files = {}
    fixtures = []          # 内存里的原始 state
    traces = {}            # 文件名 -> 对象（写入 traces/）
    logs = {}              # 会话 label -> action log
    sessions = []

    def new_session(label, seed, policy, exchange_three=False):
        s = Session(label, seed, policy, exchange_three=exchange_three)
        sessions.append(s)
        return s

    def capture(name, state, *, seed, policy, exchange_three=False, scenario, note):
        fixtures.append({
            'name': name, 'seed': seed, 'level': LEVEL, 'exchange_three': bool(exchange_three),
            'policy': policy['name'], 'scenario': scenario, 'note': note,
            '_state': copy.deepcopy(state),
        })

    # =====================================================================
    # 1) seed=143, passive：完整「定缺→出牌→全选项响应窗→点炮胡→ai_only→结算」
    # =====================================================================
    s = new_session('hujia_143', 143, PASSIVE)
    capture('initial_miss', s.state, seed=143, policy=PASSIVE, scenario='hujia_143',
            note='create_table(seed=143, exchange_three=False) 的返回值：定缺阶段。'
                 'phase=miss，actions=["miss"]，missing 全为 -1，drawn=-1，手牌 14 张（庄家=你）。')
    opening = s.step_policy()      # act('miss', suit=1)
    assert opening['actions'] == ['discard'] and opening['drawn'] == -1 and len(opening['hand']) == 14
    capture('discard_turn_opening', opening, seed=143, policy=PASSIVE, scenario='hujia_143',
            note="定缺后 return 的状态：庄家（你）起手 14 张直接打，drawn=-1、hand=14 张全在 hand 数组里；"
                 "此时 last_discard=null、river 为空。")
    turn = s.step_policy()         # act('discard', tile=9) -> 摸到 4筒
    assert turn['actions'] == ['discard'] and turn['drawn'] >= 0 and len(turn['hand']) == 13
    capture('discard_turn', turn, seed=143, policy=PASSIVE, scenario='hujia_143',
            note='普通自己回合：自己刚摸到 4筒（drawn=12），hand 数组 13 张（已去掉这张）；'
                 'last_discard={"seat":3,"tile":18} 是上家最后打出的仍在牌河里的牌，river 按座位分列。'
                 'actions=["discard"]；完整手牌=hand+[drawn]。')
    # 打完整局，途中抓「四种选项齐全」的响应窗口。
    full_window_pred = lambda st: (st.get('window') is not None
                                   and {'win', 'pung', 'kong_direct', 'pass'} <= set(st['actions']))
    s.run_until(full_window_pred)
    win_state = copy.deepcopy(s.state)
    assert win_state['window'] == {'tile': 1, 'from': 2, 'left': 8}, win_state['window']
    assert win_state['actions'] == ['win', 'pung', 'kong_direct', 'pass']
    capture('window', win_state, seed=143, policy=PASSIVE, scenario='hujia_143',
            note='响应窗口（最全形态）：老李(2)打出 2条(tile=1)，你同时可 win/pung/kong_direct/pass；'
                 'window.tile=1、from=2、left=8；turn=2 是打牌者(老李)而非「轮到你」；drawn=-1；'
                 'last_discard={"seat":2,"tile":1} 指向这张 2条，river[2] 末尾也是 1。'
                 'UI 必须用 window!=null 判定浮层，不要只看 phase=="window"（见 traces/ai_only_phase_window.json 的反例）。')
    s.act('win')
    hujia_entries = [{'step': 0, 'method': 'act:win', 'state': copy.deepcopy(s.state)}]
    assert s.state['ai_only'] is True and s.state['settled'] is False and 'settle' not in s.state
    capture('ai_only', s.state, seed=143, policy=PASSIVE, scenario='hujia_143',
            note='你点炮胡（龙七对 3番）后：ai_only=true、settled=false、actions=[]、window=null、over=false，'
                 '没有 settle 字段；只有你 won（[0]）；你胡的 2条 从牌河取走 → last_discard=null；'
                 'players[].hand_count=[13,8,7,10]（小马刚摸牌 8 张 = 14-3×2 副露，turn=1）。'
                 '此时 iOS 应以约 200ms 节奏循环调用 ai_step()，直到 settled=true。')
    while not s.state['settled']:
        s.ai_step()
        hujia_entries.append({'step': len(hujia_entries), 'method': 'ai_step', 'state': copy.deepcopy(s.state)})
    assert len(hujia_entries) == 7, len(hujia_entries)
    hujia_final = s.state
    capture('settled_hujia', hujia_final, seed=143, policy=PASSIVE, scenario='hujia_143',
            note='胡牌局终局（3 家胡）：你点炮胡龙七对 3番（老李放炮，+8）；小马自摸平胡；老李点炮胡海底炮 2番（王婶放炮）；王婶未胡。'
                 'settled=true、over=true、ai_only=false；settle.ledger 含 kong(贴杠 3 笔)+win(4 笔) 逐笔；'
                 '已胡者的 rows[].hand 不含胡牌张（你 hand 13 张含三张 1条，wins[].tile=1 是第 4 张），回看需按 seat 追加 wins[].tile；'
                 '王婶未胡但带 1 个贴杠：hand 10 + meld 4 = 14。totals=[7,3,-7,-3]。')
    traces['ai_only_hujia.json'] = {
        'schema': TRACE_SCHEMA, 'kind': 'trace', 'trace': 'ai_only_hujia',
        'description': 'seed=143 passive：你胡牌后从 ai_only 到 settled 的每一步原始返回。'
                       'states[0] 是 act("win") 的返回（ai_only=true）；之后每个元素是一次 ai_step() 的返回；'
                       '最后一项 settled=true。实测 6 次 ai_step 收尾，其中 steps 1..5 各只出现一次可见动作'
                       '（自摸/出牌/出牌/出牌/出牌），step 6 在 AI 补牌/胡牌后直接结算。',
        'seed': 143, 'level': LEVEL, 'exchange_three': False, 'policy': PASSIVE['name'],
        'trigger': {'method': 'act', 'args': {'kind': 'win'}},
        'states': hujia_entries,
    }
    logs[s.label] = s.log
    s.close()

    # =====================================================================
    # 2) seed=95, passive：kongs 多选（两个暗杠）→ 自摸 → 流局查叫（2 胡）
    # =====================================================================
    s = new_session('selfdraw_95', 95, PASSIVE)
    s.run_until(lambda st: len(st.get('kongs') or []) == 2)
    kongs_state = copy.deepcopy(s.state)
    assert kongs_state['actions'] == ['discard', 'kong_an', 'win']
    assert kongs_state['kongs'] == [{'kind': 'kong_an', 'tile': 10}, {'kind': 'kong_an', 'tile': 16}]
    assert kongs_state['drawn'] == 16 and kongs_state['hand'].count(16) == 3
    capture('kongs_multi_an', kongs_state, seed=95, policy=PASSIVE, scenario='selfdraw_95',
            note='自家回合同时有两个暗杠可选：actions 只含一个 "kong_an"，kongs=[{kong_an,10},{kong_an,16}]。'
                 'kongs 按「完整手牌（hand+drawn）」计数：16 在你的 hand 数组里只出现 3 次，加上 drawn=16 才成 4 张，'
                 '所以第二个选项 tile=16 正是刚摸到的那张。actions 还含 win（自摸）——UI 的「杠」按钮应打开多选面板，'
                 '不能把 win 当杠；点选后 act("kong_an", tile=<kongs[].tile>)。')
    s.act('win')      # 自摸龙七对；此时小马已点炮胡过，2 家胡 → 未结束 → ai_only
    s.run_to_end()
    final95 = s.state
    capture('settled_selfdraw', final95, seed=95, policy=PASSIVE, scenario='selfdraw_95',
            note='自摸胡 + 流局（2 家胡后牌墙摸完）：你自摸龙七对 3番（+9×2=18，付方为小陈、老李）；'
                 '此前二娃(2)点炮胡平胡（老李放炮，+1）；小陈(1)有两个贴杠（4条、9万，各收 3×1=3 分）但未胡。'
                 'settled=true、settle.liuju=true（wins=2<3）、wins 顺序=[二娃点炮, 你自摸]；callers={1:2, 3:0}（小陈听2番、老李听0番）。'
                 '你的 hand 13 张=[10×4,16×3,18×2,19×2,24×2]：手里已有三张 8筒(tile=16)，自摸胡的那一张 8筒单列在 wins[].tile=16（不在 hand 数组里）→ 回看追加后 16×4 才成龙七对；'
                 '小陈 non-won 带 2 杠：hand 7 + 副露 8 = 15 = 13+2。next_dealer=2。totals=[16,-3,-1,-12]。')
    logs[s.label] = s.log
    s.close()

    # =====================================================================
    # 3) seed=11, aggressive：补杠(kong_add) → 补牌 → 杠上炮转移 → 三家胡
    # =====================================================================
    s = new_session('kong_transfer_11', 11, AGGRESSIVE)
    s.run_until(lambda st: bool(st.get('kongs')))
    add_state = copy.deepcopy(s.state)
    assert add_state['kongs'] == [{'kind': 'kong_add', 'tile': 7}]
    assert add_state['actions'] == ['discard', 'kong_add'] and add_state['drawn'] == 7
    capture('kongs_kong_add', add_state, seed=11, policy=AGGRESSIVE, scenario='kong_transfer_11',
            note='自家回合可补杠（贴杠）：你已碰过 8条(tile=7)，刚摸到第 4 张 8条 → drawn=7；'
                 'hand 数组只剩另外 7 张（里面没有 7，因为第 4 张就是 drawn 本身）+ 副露 pung(7)。'
                 'actions=["discard","kong_add"]，kongs=[{"kind":"kong_add","tile":7}]。'
                 'kongs[].tile 是待杠的牌 id（此处 7=8条，即已碰的 pung）；补杠后从牌墙尾补一张。')
    after_add = s.step_policy()   # act('kong_add', tile=7)
    assert after_add['drawn'] == 15 and after_add['actions'] == ['discard']
    assert any(m['kind'] == 'kong_add' and m['tile'] == 7 for m in after_add['me']['melds'])
    capture('after_kong_add', after_add, seed=11, policy=AGGRESSIVE, scenario='kong_transfer_11',
            note='act("kong_add", tile=7) 的返回：melds 里 pung(7) 变为 kong_add(7)，从牌墙尾补到 7筒(drawn=15)，'
                 'hand=7 张 + drawn=1 张（共 8 张 = 14-3×2 副露）；kongs=[]；actions=["discard"]；'
                 'message="你摸到 7筒"（杠后补牌没有单独字段/文案，只能从动作上下文或 melds 变化得知）。')
    s.run_to_end()
    final11 = s.state
    capture('settled_kong_transfer', final11, seed=11, policy=AGGRESSIVE, scenario='kong_transfer_11',
            note='杠上炮转移实例：老周(3)贴杠 1条后打出 3筒，小陈(2)点炮胡；该贴杠收入 3 分（从你/王婶/小陈各收 1）'
                 '由老周转给胡家小陈 → ledger 有 kind="kong_transfer"（from=3,to=2,points=3,reason="杠上炮 · 转给胡家"），'
                 '同时保留原始 kong 逐笔（老周的三笔收入仍各记 +1，再由 transfer 记 -3）。'
                 '终局 3 家胡：小陈点炮胡老周、老周自摸平胡、王婶点炮胡你的 7筒；你未胡且有 1 个贴杠+1 个碰 → hand 7+副露 7=14=13+1 杠；'
                 '老周已胡且 1 贴杠 → 10+4+1(胡牌张)=15=14+1 杠。totals=[-2,-4,2,4]。')
    logs[s.label] = s.log
    s.close()

    # =====================================================================
    # 3b) seed=79, aggressive：窗口含 kong_direct（直杠/点杠）→ act("kong_direct") → 补牌
    # =====================================================================
    s = new_session('kong_direct_79', 79, AGGRESSIVE)
    s.run_until(lambda st: st.get('window') is not None and 'kong_direct' in st['actions'])
    wkd = copy.deepcopy(s.state)
    assert wkd['window'] == {'tile': 19, 'from': 1, 'left': 8} and wkd['actions'] == ['pung', 'kong_direct', 'pass']
    assert wkd['turn'] == 1 and wkd['hand'].count(19) == 3
    capture('window_kong_direct', wkd, seed=79, policy=AGGRESSIVE, scenario='kong_direct_79',
            note='响应窗口含直杠选项：老周(1)打出 2万(tile=19)，你手里有 3 张 2万 → actions=["pung","kong_direct","pass"]；'
                 'window={tile:19,from:1,left:8}、turn=1（打牌者）。直杠（点杠）只在窗口里出现，不在自家回合的 kongs/actions 里；'
                 '牌墙空时不提供 kong_direct。')
    akd = s.act('kong_direct')
    assert akd['phase'] == 'play' and akd['actions'] == ['discard'] and akd['drawn'] == 23
    assert akd['me']['hand_count'] == 11 and len(akd['hand']) == 10
    assert akd['me']['melds'] == [{'kind': 'kong_direct', 'kind_cn': '杠', 'tile': 19, 'from': 1}]
    assert akd['messages'][-2:] == ['你 杠 2万', '你摸到 6万'], akd['messages']
    capture('after_kong_direct', akd, seed=79, policy=AGGRESSIVE, scenario='kong_direct_79',
            note='act("kong_direct") 的返回：扣手里 3 张 2万 + 取走老周的弃牌 → melds=[{kind:"kong_direct",kind_cn:"杠",tile:19,from:1}]；'
                 '收点杠分（老周付 2，终局 ledger 可见）；从牌墙尾补到 6万(drawn=23)；hand 10 张 + drawn 1 张，me.hand_count=11 = 14-3×1；'
                 'kongs=[]、actions=["discard"]。messages 末尾 ["你 杠 2万","你摸到 6万"]；message 只显示最后一条「你摸到 6万」。'
                 '未胡/未结束；此状态也是「带 1 个直杠副露」的进行中样例（players[].hand_count=[11,13,13,10]）。')
    logs[s.label] = s.log
    s.close()

    # =====================================================================
    # 4) seed=71, aggressive：抢杠胡（AI 补杠被另一 AI 抢）→ 金钩钓 → 对局可见性
    # =====================================================================
    s = new_session('rob_kong_71', 71, AGGRESSIVE)
    rob_trace = []
    for _ in range(400):
        before = copy.deepcopy(s.state)
        after = s.step_policy()
        if (not after['settled']) and any('抢杠胡' in m for m in after['messages']):
            rob_trace = [before, after]
            break
    assert len(rob_trace) == 2, '未找到抢杠胡时刻'
    hit = rob_trace[1]
    assert any('抢杠胡' in m for m in hit['messages'])
    winner = next(p for p in hit['players'] if p['won'] and p['win_from'] == 1)
    assert winner['win_tile'] == 11 and winner['seat'] == 3
    s.run_to_end()
    final71 = s.state
    assert any('抢杠胡' in w['types'] for w in final71['settle']['wins'])
    capture('settled_rob_kong', final71, seed=71, policy=AGGRESSIVE, scenario='rob_kong_71',
            note='抢杠胡终局：大刘(3)抢三妹(1)的贴杠 3筒(tile=11) 点炮胡 1番；三妹金钩钓+大对子自摸 3番；'
                 '小马自摸平胡。settle.wins[0]={"seat":3,"tile":11,"types":["平胡","抢杠胡"],"fan":1,"selfdraw":false,"from":1}；'
                 'ledger 的 win 行 reason="点炮 · 平胡 抢杠胡 1番"；被抢的三妹 meld 仍是 pung，没有变成 kong_add，也没有 kong 计分。'
                 '另：你(0)有 2 碰 + 1 暗杠，终局未胡，是「非胡玩家带杠」的回看样例（hand 4 张 + 副露 10 张 = 14）。')
    traces['rob_kong_visibility.json'] = {
        'schema': TRACE_SCHEMA, 'kind': 'trace', 'trace': 'rob_kong_visibility',
        'description': 'seed=71 aggressive：抢杠胡发生在一次 act("discard") 返回前的 AI 连打中（_advance）。'
                       'states[0]=你打出 2筒前；states[1]=同一次 act 返回后：大刘已 won、win_tile=11、win_from=1，'
                       '消息列表出现「大刘 胡 3筒 点炮 平胡 抢杠胡」；但 message 已被后续「你摸到 6筒」覆盖，'
                       '抢杠胡的 types 只有到 settle.wins[].types 才完整。UI 实时提示应扫描 messages 或对比 players[].won/win_from。',
        'seed': 71, 'level': LEVEL, 'exchange_three': False, 'policy': AGGRESSIVE['name'],
        'states': [{'step': 0, 'method': 'act:discard(上一手)', 'state': rob_trace[0]},
                   {'step': 1, 'method': 'act:discard(触发抢杠胡后返回)', 'state': rob_trace[1]}],
    }
    logs[s.label] = s.log
    s.close()

    # =====================================================================
    # 5) seed=193, passive：一炮双响（你和阿强同胡幺鸡的 8筒）→ 海底捞月 → 轮庄给点炮者
    # =====================================================================
    s = new_session('multi_ron_193', 193, PASSIVE)
    s.run_until(lambda st: st.get('window') is not None and 'win' in st['actions'])
    mr_before = copy.deepcopy(s.state)
    assert mr_before['window'] == {'tile': 16, 'from': 2, 'left': 8} and mr_before['actions'] == ['win', 'pass']
    s.act('win')
    mr_after = copy.deepcopy(s.state)
    assert sorted(p['seat'] for p in mr_after['players'] if p['won']) == [0, 1], '未形成一炮双响'
    s.run_to_end()
    final193 = s.state
    s193 = final193['settle']
    ron = [w for w in s193['wins'] if not w['selfdraw']]
    assert len(ron) == 2 and ron[0]['from'] == ron[1]['from'] == 2 and ron[0]['tile'] == ron[1]['tile'] == 16
    assert s193['next_dealer'] == 2
    capture('settled_multi_ron', final193, seed=193, policy=PASSIVE, scenario='multi_ron_193',
            note='一炮双响终局：幺鸡(2)打出 8筒(tile=16)，你和阿强(1)同时点炮胡（同 tile=16、from=2、selfdraw=false 各一条）；'
                 '之后张姐(3)海底捞月自摸 → 3 家胡。settle.wins 按声明顺序 [你, 阿强, 张姐]；'
                 'next_dealer=2（一炮多响 → 点炮者做庄，不是最先胡的你）。ledger 含阿强点杠 2 分 + 三条 win 逐笔；'
                 'totals=[-1,4,-6,3]。')
    traces['multi_ron_visibility.json'] = {
        'schema': TRACE_SCHEMA, 'kind': 'trace', 'trace': 'multi_ron_visibility',
        'description': 'seed=193 passive：一炮双响在 act("win") 的一次返回里完成。states[0]=响应窗口'
                       '（你胡 8筒；window={tile:16,from:2,left:8}）；states[1]=你点胡后的返回：'
                       '你与阿强都已 won、win_tile=16、win_from=2，messages 依次出现两条「胡 8筒 点炮 平胡」，'
                       'last_discard=null（8筒被胡走），ai_only=true、settled=false。'
                       '注意此时 turn=2（放炮的幺鸡）且其 hand_count=11=14-3（轮到其摸牌，因摸牌权交给胡牌者下家）。',
        'seed': 193, 'level': LEVEL, 'exchange_three': False, 'policy': PASSIVE['name'],
        'states': [{'step': 0, 'method': '响应窗口状态（before act:win）', 'state': mr_before},
                   {'step': 1, 'method': 'act:win 的返回（一炮双响后）', 'state': mr_after}],
    }
    logs[s.label] = s.log
    s.close()

    # =====================================================================
    # 6) seed=27, pig：花猪 + 查叫 + 退杠分 + 有一家点炮胡的流局（settle_detail 最丰富）
    # =====================================================================
    s = new_session('settle_detail_27', 27, PIG)
    s.run_to_end()
    final27 = s.state
    s27 = final27['settle']
    assert s27['liuju'] is True and s27['pigs'] == [0] and s27['callers'] == {'2': 2} and s27['no_call'] == [1]
    assert {it['kind'] for it in s27['ledger']} >= {'kong', 'win', 'pig', 'call', 'kong_refund'}
    capture('settle_detail', final27, seed=27, policy=PIG, scenario='settle_detail_27',
            note='结算明细最全的流局：你是花猪（缺门=万，终局仍留 9 张万；-29）；老周(3)点炮胡大对子 2番（你是放炮者）；'
                 '张姐(1)未听、三妹(2)听 2 番；牌墙摸完时只有 1 家胡 → settle.liuju=true。'
                 'ledger 同时含 kong(点杠/贴杠)、win、pig(花猪赔付 8×3)、call(查叫 听2番)、kong_refund(未听退杠分) 共 6 类；'
                 'rows[].desc 四种形态齐全（花猪/未胡·未听/未胡·听2番/大对子 2番 点炮）。'
                 '回看牌数：你 13 张(无副露)；张姐 7+点杠4+碰3=14=13+1 杠；三妹 1+4 个碰(12)=13；'
                 '老周(已胡) 4 张 hand + 碰3+贴杠4+碰3=10 + 胡牌张 5万=1 → 15=14+1 杠。')
    logs[s.label] = s.log
    s.close()

    # =====================================================================
    # 7) seed=95, pig_claim：无人胡的纯流局；花猪+暗杠+退杠分；查叫
    # =====================================================================
    s = new_session('liuju_95', 95, PIG_CLAIM)
    s.run_to_end()
    final95b = s.state
    s95 = final95b['settle']
    assert s95['liuju'] is True and s95['wins'] == [] and s95['pigs'] == [0]
    assert s95['callers'] == {'1': 1, '2': 0} and s95['no_call'] == [3]
    assert {it['kind'] for it in s95['ledger']} == {'kong', 'pig', 'call', 'kong_refund'}
    capture('settled_liuju', final95b, seed=95, policy=PIG_CLAIM, scenario='liuju_95',
            note='纯流局（无人胡，牌墙摸完，settle.wins=[]）：你是花猪（缺门=条，残留 8 张）且中途暗杠了 8筒(tile=16)；'
                 '小陈(1)听 1 番、二娃(2)听 0 番、老李(3)未听。ledger：你暗杠收 2×3=6，因花猪全退（kong_refund 3 笔各 2）；'
                 '小陈一个贴杠（4条）收 3×1=3、未退（小陈听牌）；花猪赔付 8×3=24；老李向小陈/二娃付查叫 2/1 分。'
                 'totals=[-25,13,8,4]；无胡 → next_dealer=0 原庄连庄。rows[].hand 为完整手牌：你 10 张 hand + kong_an(4) = 14 = 13+1 杠。')
    logs[s.label] = s.log
    s.close()

    # =====================================================================
    # 8) seed=3, passive：流局（1 胡 + 查叫）→ next_round 轮庄(1)、累计分保留 → 第 2 局结算累计
    # =====================================================================
    s = new_session('next_round_3', 3, PASSIVE)
    r1 = s.run_to_end()
    s1 = r1['settle']
    assert s1['next_dealer'] == 1 and r1['totals'] == [5, 33, -19, -19]
    nr = s.next_round()
    assert nr['round'] == 2 and nr['dealer'] == 1 and nr['totals'] == [5, 33, -19, -19]
    assert nr['phase'] == 'miss' and nr['actions'] == ['miss'] and nr['turn'] == 1
    assert len(nr['hand']) == 13 and nr['drawn'] == -1 and nr['me']['hand_count'] == 13
    assert nr['players'][1]['hand_count'] == 14
    capture('next_round', nr, seed=3, policy=PASSIVE, scenario='next_round_3',
            note='第 1 局流局（只有小马(1)自摸杠上开花 1 家胡；有胡时按「最先胡牌者做庄」→ 下一局庄家=1 小马；无胡才连庄），'
                 'totals [5,33,-19,-19] 保留。next_round() 的返回：round=2、dealer=1、round 从 1 重新计；'
                 '你不再是庄：hand 只有 13 张、drawn=-1、me.hand_count=13；players[1]（小马）hand_count=14。'
                 '★ 此时 turn=1 但 actions=["miss"]：定缺阶段不看 turn，四家各自有 miss 动作；'
                 '你仍必须先 act("miss", suit=…)，之后桥才会让 AI 定缺并轮到庄家出牌。'
                 'last_discard=null、river 四列全空、kongs=[]。')
    r2 = s.run_to_end()
    final3 = r2
    assert final3['round'] == 2 and final3['settled'] is True
    s2 = final3['settle']
    assert s2['totals'] == [5 + s2['delta']['0'], 33 + s2['delta']['1'], -19 + s2['delta']['2'], -19 + s2['delta']['3']]
    capture('round2_settled', final3, seed=3, policy=PASSIVE, scenario='next_round_3',
            note='同一桌第 2 局终局（流局：张姐(3)自摸平胡 + 小马(1)自摸杠上开花 2 番；两家胡，牌墙摸完）。'
                 '查叫：二娃(2)听 0 番（callers={"2":0}），你(0)未听（no_call=[0]）→ 你付二娃 1 分；张姐与二娃不付/不收查叫。'
                 'settle.totals 是累计分：round1 [5,33,-19,-19] + round2 delta [-10,10,-6,6] = [-5,43,-25,-13]；'
                 'settle.delta 只是本局；next_dealer=3（张姐最先胡）。用于验证「累计分/单局分」不要混。')
    logs[s.label] = s.log
    s.close()

    # =====================================================================
    # 9) seed=7, passive, exchange_three=True：换三张开 → 换三张完成进入定缺
    # =====================================================================
    s = new_session('exchange_7', 7, PASSIVE, exchange_three=True)
    ex_open = copy.deepcopy(s.state)
    assert ex_open['phase'] == 'exchange' and ex_open['actions'] == ['exchange']
    assert ex_open['hand'] == [1, 2, 4, 7, 10, 12, 13, 20, 20, 23, 24, 25, 25, 26]
    assert ex_open['drawn'] == -1 and ex_open['me']['missing'] == -1 and ex_open['wall_left'] == 55
    capture('exchange_open', ex_open, seed=7, policy=PASSIVE, exchange_three=True, scenario='exchange_7',
            note='换三张局（exchange_three=True）create_table 的返回值：phase="exchange"、actions=["exchange"]、'
                 '四家 missing=-1、drawn=-1、wall_left=55；首局庄家=你 → hand 14 张全在 hand 数组；'
                 'me.suit_counts=[4,3,7]（条/筒/万）。注意：非庄家（如 next_round 后换三张局）此处 hand 只有 13 张。'
                 'AI 的换牌选择在此时尚未发生；你 act("exchange") 后桥会替三家选牌并一次性结算交换。')
    ex_done = s.step_policy()   # act('exchange', tiles='10,12,13')
    assert s.log[-1]['args'] == {'kind': 'exchange', 'tiles': '10,12,13'}, s.log[-1]
    assert ex_done['phase'] == 'miss' and ex_done['actions'] == ['miss']
    assert ex_done['message'] == '换三张完成，进入定缺'
    before_c = Counter(ex_open['hand'])
    after_c = Counter(ex_done['hand'])
    gave = sorted((before_c - after_c).elements())
    got = sorted((after_c - before_c).elements())
    assert gave == [10, 12, 13] and got == [1, 3, 6], (gave, got)
    assert all(t // 9 == 0 for t in got) and all(t // 9 == 1 for t in gave)
    assert ex_done['me']['suit_counts'] == [7, 0, 7], ex_done['me']['suit_counts']
    capture('exchange_done_miss', ex_done, seed=7, policy=PASSIVE, exchange_three=True, scenario='exchange_7',
            note="act('exchange', tiles='10,12,13') 的返回（三张都是筒 10/12/13，同 tile//9=1）："
                 '你换出 10,12,13（筒），收到上家小陈(3)换出的 1,3,6（条）；手牌变为 '
                 f'{ex_done["hand"]}，me.suit_counts={ex_done["me"]["suit_counts"]}（换出整门筒后筒=0）。'
                 '四家选完后才一起交换（seat→seat+1，东→南→西→北→东）；返回时 phase="miss"、actions=["miss"]、'
                 'missing 仍全 -1、hand 仍 14 张 → 还需 act("miss", suit=…) 才进 play。'
                 'message/messages 出现「换三张完成，进入定缺」。')
    after_miss = s.step_policy()   # act('miss', suit=0)
    assert after_miss['phase'] == 'play' and after_miss['actions'] == ['discard']
    logs[s.label] = s.log
    s.close()

    # =====================================================================
    # 10) seed=20, passive：ai_only 时出现 phase="window" 但 window=null、actions=[]
    # =====================================================================
    s = new_session('ai_only_window_20', 20, PASSIVE)
    s.run_until(lambda st: st['ai_only'])
    a20 = [{'step': 0, 'method': 'act:win(你点炮胡 2万)', 'state': copy.deepcopy(s.state)}]
    assert s.state['ai_only'] is True and s.state['settled'] is False
    assert [p['seat'] for p in s.state['players'] if p['won']] == [0, 1]   # 阿强(1) 在此前已点炮胡
    while not s.state['settled']:
        s.ai_step()
        a20.append({'step': len(a20), 'method': 'ai_step', 'state': copy.deepcopy(s.state)})
    assert len(a20) == 3 and a20[1]['state']['phase'] == 'window' and a20[1]['state']['window'] is None
    assert a20[1]['state']['ai_only'] is True and a20[1]['state']['actions'] == []
    traces['ai_only_phase_window.json'] = {
        'schema': TRACE_SCHEMA, 'kind': 'trace', 'trace': 'ai_only_phase_window',
        'description': 'seed=20 passive：你点炮胡后 ai_only=true，但后面 AI 之间还有响应窗口。'
                       'states[0]=你胡后（ai_only=true, phase="play", actions=[]）；states[1]=一次 ai_step 后：'
                       'phase="window" 但 window=null、actions=[]、ai_only=true —— 这是 AI 家待响应/刚过手的中间态，'
                       '不是要你操作！iOS 必须用 state.window != null（且 actions 含 win/pung/kong_direct/pass）判定响应浮层，'
                       '绝不能只看 phase=="window"。states[2]=下一次 ai_step 直接 settled（老李点炮胡）。',
        'seed': 20, 'level': LEVEL, 'exchange_three': False, 'policy': PASSIVE['name'],
        'states': a20,
    }
    logs[s.label] = s.log
    s.close()

    # =====================================================================
    # 11) 响应窗口超时：真实等待，轮询 state()（无副作用）直到 left==0，再 act('pass')
    # =====================================================================
    s = new_session('window_timeout_143', 143, PASSIVE)
    s.run_until(lambda st: st.get('window') is not None)
    fresh = copy.deepcopy(s.state)
    assert fresh['window']['left'] == 8 and fresh['actions'] == ['pung', 'pass']
    expired = None
    t0 = time.monotonic()
    while time.monotonic() - t0 < 20.0:
        cur = json.loads(s.table.state())      # state() 纯读取：不推进对局、不改消息
        if cur['window'] is not None and cur['window']['left'] == 0:
            expired = cur
            break
        time.sleep(0.02)
    assert expired is not None, '等待 window.left 归零超时'
    assert expired['window'] == {'tile': 23, 'from': 2, 'left': 0}
    assert expired['phase'] == 'window' and expired['actions'] == ['pung', 'pass']
    assert expired['settled'] is False and expired['over'] is False
    # 超时后桥仍不推进：state() 仍是同一窗口；ai_step 无操作；直到 UI 发 pass。
    again = json.loads(s.table.state())
    assert again == expired
    assert json.loads(s.table.ai_step()) == expired
    after_pass = s.act('pass')
    assert after_pass['window'] is not None and after_pass['window']['left'] == 8
    traces['window_timeout.json'] = {
        'schema': TRACE_SCHEMA, 'kind': 'trace', 'trace': 'window_timeout',
        'description': 'seed=143 passive 的第一个响应窗口（老李打出 6万，你可碰/过）：真实等待 8 秒的实测。'
                       '脚本只反复调用 state()（纯读取）轮询 window.left；期间不发送任何动作。'
                       'states[0]=窗口刚打开（left=8）；states[1]=left 归零后（left=0，phase/actions/window.tile/from 原样保留，'
                       'settled=false、over=false，超时后再次 state() 与 ai_step() 返回完全相同）——bridge 不会自动 pass；'
                       'states[2]=此时由 UI 发送 act("pass") 的返回（进入下一个响应窗口：王婶打出 2万，left=8）。'
                       '结论：非托管时 8 秒倒计时必须由 UI 自己计时并在归零时发 act("pass")；托管(auto_step)由代理直接行动。',
        'seed': 143, 'level': LEVEL, 'exchange_three': False, 'policy': PASSIVE['name'],
        'notes': [
            'state() 只读；轮询不推进对局，也不会刷新 window_deadline。',
            'left = max(0, round(window_deadline - clock.now()))，deadline 在窗口打开时设为 now+8.0；'
            'Android 以收到状态时的 left 为锚点用本地时钟倒计时，iOS 建议相同。',
            '超时后不发送 pass：桥会永远停在该 window；auto_step 在窗口内是「托管代打」（可能胡/碰/杠/过），不是超时 pass。',
        ],
        'states': [
            {'step': 0, 'method': 'act:discard 返回（窗口刚打开）', 'state': fresh},
            {'step': 1, 'method': '仅 state() 轮询至 window.left==0', 'state': expired},
            {'step': 2, 'method': 'act("pass") 的返回', 'state': after_pass},
        ],
    }
    logs[s.label] = s.log
    s.close()

    # =====================================================================
    # 12) save_session / load_session 往返核对（确定性部分）
    # =====================================================================
    rt, volatile = build_roundtrip(new_session)
    traces['session_roundtrip.json'] = rt
    traces['window_resume_observed.json'] = volatile

    # =====================================================================
    # 13) 自动核对所有 settled fixtures
    # =====================================================================
    settled_checks = []
    for f in fixtures:
        if f['name'] in ('settled_hujia', 'settled_selfdraw', 'settled_kong_transfer', 'settled_rob_kong',
                         'settled_multi_ron', 'settle_detail', 'settled_liuju', 'round2_settled'):
            rep = check_settlement(f['name'], f['_state'])
            if rep['issues']:
                raise AssertionError(f"{f['name']} 结算核对失败：{rep['issues']}")
            assert rep['all_review_ok'] and rep['ledger_matches_delta'] and rep['zero_sum']
            assert rep['partition_ok'] and rep['desc_rules_ok'] and rep['next_dealer_rule_ok'] and rep['rows_match_delta']
            settled_checks.append(rep)
    traces['settlement_checks.json'] = {
        'schema': CHECKS_SCHEMA, 'kind': 'checks', 'check': 'settlement_and_review',
        'description': '对每个 settled fixture 自动核对：① ledger 逐笔按座位汇总 == settle.delta == rows[].delta，零和；'
                       '② 终局回看牌数：hand_len + meld_tiles + (1 if won else 0) == (14 if won else 13) + kong_count'
                       '（自摸/点炮/抢杠胡的胡牌张都不在 rows[].hand 里，必须用 wins[].tile 追加；非胡者无胡牌张；每杠 +1 张实体牌）；'
                       '③ pigs/callers/no_call/wins 四划分互斥且并集={0,1,2,3}；④ rows[].desc 与 wins/pigs/callers/no_call 规则一致；'
                       '⑤ liuju == (wins<3)；⑥ next_dealer 规则（一炮多响→点炮者；否则最先胡牌者；无胡→原庄）。'
                       '全部断言通过（issues 均为空）才会写出本文件。',
        'passed': True,
        'settled_fixtures': settled_checks,
    }

    # =====================================================================
    # 写 index + 序列化
    # =====================================================================
    order = [
        'initial_miss', 'exchange_open', 'exchange_done_miss', 'discard_turn_opening', 'discard_turn',
        'window', 'window_kong_direct', 'after_kong_direct', 'kongs_multi_an', 'kongs_kong_add',
        'after_kong_add', 'ai_only', 'settled_hujia', 'settled_selfdraw', 'settled_liuju', 'settle_detail',
        'settled_multi_ron',
        'settled_rob_kong', 'settled_kong_transfer', 'next_round', 'round2_settled',
    ]
    by_name = {f['name']: f for f in fixtures}
    assert set(by_name) == set(order), (set(by_name) ^ set(order))
    fixture_index = []
    for name in order:
        f = by_name[name]
        st = f['_state']
        fixture_index.append({
            'name': name, 'file': f'{name}.json',
            'seed': f['seed'], 'level': f['level'], 'exchange_three': f['exchange_three'],
            'policy': f['policy'], 'scenario': f['scenario'],
            'round': st['round'], 'phase': st['phase'], 'actions': st['actions'],
            'tags': classify(st), 'note': f['note'],
        })
        files[f'{name}.json'] = st
    traces['action_log.json'] = {
        'schema': TRACE_SCHEMA, 'kind': 'trace', 'trace': 'action_log',
        'description': '每个会话的完整调用序列（method/args/返回 state 的 message），用于人工复现或排查：'
                       '从 create_table(seed, level="normal", exchange_three) 起，对每一步按 args 调用 Table.act / ai_step / next_round。'
                       '策略驱动的简化写法见本脚本 choose_action()。',
        'sessions': logs,
    }
    for fname, obj in traces.items():
        files[f'traces/{fname}'] = obj

    index = {
        'schema': FIXTURES_SCHEMA,
        'contract_version': 'mobile-view/v1',
        'core_version': '0.7.0',
        'generator': 'ios/scripts/capture_fixtures.py',
        'how_to_regenerate': '/Users/lixiaobai/AIWork/.venv-mjpilot/bin/python ios/scripts/capture_fixtures.py  # --check 只校验',
        'notes': [
            '每个顶层 <name>.json 都是 mjpilot.bridge.Table 返回的原始 state 对象（字段零增删零改写，仅 pretty-print）。',
            'traces/*.json 外层是本脚本的包装（schema/description/states…）；其中 state 字段仍是 bridge 原始返回。',
            'traces/settlement_checks.json 与 traces/session_roundtrip.json 是自动核对结论；traces/window_resume_observed.json 含墙钟观测，不参与 --check 严格对比。',
            '全部对局在临时 data_dir 中运行，对手是默认本地虚拟档案（老李/小陈/阿强…），不含真实玩家数据；fixture 不含临时绝对路径。',
            '未使用 auto_step 生成样例（托管代理未播种、结局不可复现）；auto_step 的行为见 docs/ios/state-matrix.md。',
            '状态字段语义、动作参数、边界与 UI 规则见 docs/ios/state-matrix.md；样例场景与证据见该文档。',
        ],
        'policy': {
            'note': '样例里的「人」由确定性策略代打（非 bridge 功能）；AI 对手均为 level=normal 的本地档案代理。',
            'passive': PASSIVE,
            'aggressive': AGGRESSIVE,
            'pig': PIG,
            'pig_claim': PIG_CLAIM,
        },
        'fixtures': fixture_index,
        'traces': [
            {'file': 'traces/ai_only_hujia.json', 'volatile': False,
             'desc': 'ai_only → ai_step×6 → settled 的逐拍原始状态（seed 143）。'},
            {'file': 'traces/ai_only_phase_window.json', 'volatile': False,
             'desc': 'ai_only 期间 phase=="window" 但 window=null/actions=[] 的边界（seed 20）。'},
            {'file': 'traces/window_timeout.json', 'volatile': False,
             'desc': '真实等待 8s：state() 轮询 left 8→0 不推进；act("pass") 才前进（seed 143）。'},
            {'file': 'traces/rob_kong_visibility.json', 'volatile': False,
             'desc': '抢杠胡在 AI 连打中发生时的 bridge 可见字段（seed 71）。'},
            {'file': 'traces/multi_ron_visibility.json', 'volatile': False,
             'desc': '一炮双响后 players[].won/win_tile/win_from、last_discard=null、ai_only 的即时形态（seed 193）。'},
            {'file': 'traces/session_roundtrip.json', 'volatile': False,
             'desc': 'save/load 确定性核对：中盘、ai_only、settled、next_round、profile_path 重绑。'},
            {'file': 'traces/window_resume_observed.json', 'volatile': True,
             'desc': '读档后窗口倒计时从剩余秒数续走（含真实等待；墙钟观测，--check 跳过）。'},
            {'file': 'traces/settlement_checks.json', 'volatile': False,
             'desc': '所有 settled 样例的 ledger/delta/回看牌数/描述/轮庄自动核对。'},
            {'file': 'traces/action_log.json', 'volatile': False,
             'desc': '每个会话的调用序列，可用于复现。'},
        ],
    }
    files['index.json'] = index

    for s_ in sessions:
        s_.close()
    return files


def classify(st):
    """给 state 打检索标签（只用于 index.json，不属于 bridge 字段）。"""
    tags = []
    phase = st['phase']
    acts = st['actions']
    if phase == 'exchange' and 'exchange' in acts:
        tags.append('exchange')
    if phase == 'miss' and 'miss' in acts:
        tags.append('miss')
    if 'discard' in acts and not st['ai_only'] and not st['over']:
        tags.append('discard_turn')
        tags.append('drawn=-1' if st['drawn'] == -1 else 'drawn>=0')
    if st.get('window') is not None:
        tags.append('window')
        tags += [f'window:{a}' for a in acts]
    if st.get('kongs'):
        tags.append('kongs')
        tags += [f"kongs:{k['kind']}:{k['tile']}" for k in st['kongs']]
    if st['ai_only']:
        tags.append('ai_only')
        tags.append('no_settle')
    if st['over']:
        tags.append('over')
    if st['settled'] and st.get('settle') is not None:
        s = st['settle']
        tags.append('settled')
        tags.append('liuju' if s['liuju'] else 'hujia')
        tags += [f"win:{w['seat']}:{'selfdraw' if w['selfdraw'] else 'ron'}" for w in s['wins']]
        if s['pigs']:
            tags.append('pigs:' + ','.join(map(str, s['pigs'])))
        if s['callers']:
            tags.append('callers:' + ','.join(f'{k}={v}' for k, v in sorted(s['callers'].items())))
        if s['no_call']:
            tags.append('no_call:' + ','.join(map(str, s['no_call'])))
        kinds = sorted({it['kind'] for it in s['ledger']})
        tags += [f'ledger:{k}' for k in kinds]
    return tags


# ---------------------------------------------------------------------------
# save_session / load_session 往返
# ---------------------------------------------------------------------------
def build_roundtrip(new_session):
    """确定性核对 → session_roundtrip.json；墙钟观测 → window_resume_observed.json。"""
    rt = {
        'schema': CHECKS_SCHEMA, 'kind': 'checks', 'check': 'save_session_load_session',
        'description': '用 Table 对象接口实测 save_state()/Table.from_state()（与模块级 save_session()/load_session() 等价；'
                       '另在下方 module_level 中直接验证模块级入口）。所有 *_equal 均为 JSON 对象深度相等。',
        'raw_contains_hidden_data': True,
        'notes': [
            'save_session 返回的 JSON 字符串（或 Table.save_state() 的 dict）含：全部四家手牌、牌墙 wall、AI 的 rng_state、'
            'profile 池/战绩、data_dir/profile_path 绝对路径、整局 events。它是受信存档，只能写 App 沙盒，禁止进日志/普通 UI/网络。',
            'load_session(raw) / Table.from_state(data) 后 state() 的 actions/ai_only/settled/settle 都由恢复后的 Game 重新计算，'
            '与存档前 state() 完全一致；settle 无需持久化即可回看。',
            '窗口剩余时间：save_state 存 window_remaining（秒），恢复时 deadline = now + remaining → 倒计时从存档时的剩余继续，'
            '不因 App 被杀而流逝；实测见 traces/window_resume_observed.json。',
            'profile_path 重绑：raw 里保存的是旧绝对路径；Table.from_state(raw, data_dir=new) 只改 data_dir，'
            'profile_path 仍指向旧路径（实测 override_keeps_old_profile_path=true）。iOS 应在受信侧改写 raw 的 '
            'data_dir 与 profile_path 为当前沙盒目录后再 load_session，否则战绩回写会写到旧容器路径（写失败则被 try_save 静默吞掉）。',
        ],
        'checks': {},
    }
    vol = {
        'schema': CHECKS_SCHEMA, 'kind': 'checks', 'check': 'window_resume_observed', 'volatile': True,
        'description': '真实等待观测（墙钟敏感，不参与 --check 严格比较）：响应窗口存档 → 原会话等 2.3s → 读档 → 立即读 left → 再等 1.2s 读 left → '
                       '两边各发 act("pass") 继续。证明读到的是「剩余秒数续走」，不是重新给 8 秒、也不是归零。',
        'observations': {},
    }

    # ---- A. 中盘（普通自己回合）存档 → 读档 → 状态相等；继续打完逐步相等 ----
    s = new_session('rt_mid', 143, PASSIVE)
    s.step_policy()                 # miss
    s.step_policy()                 # 第一次打出 + AI 回合 + 你摸牌 → 普通自己回合 drawn=12
    mid_state = copy.deepcopy(s.state)
    raw = s.table.save_state()
    raw_text = json.dumps(raw, ensure_ascii=False, separators=(',', ':'))
    mid_raw_for_size = copy.deepcopy(raw)
    h = Table.from_state(copy.deepcopy(raw))
    loaded_mid = json.loads(h.state())
    assert loaded_mid == mid_state, '中盘读档 state 不一致'
    rt['checks']['mid_play'] = {
        'state_equal': True,
        'mid_state_summary': {k: mid_state[k] for k in ('phase', 'turn', 'actions', 'drawn', 'wall_left')},
        'hand_len': len(mid_state['hand']),
        'raw_top_level_keys': list(raw.keys()),
        'raw_json_is_nonempty_string': isinstance(raw_text, str) and len(raw_text) > 1000,
        'raw_has_wall': len(raw['game']['wall']) == 52,
        'raw_wall_len': len(raw['game']['wall']),
        'raw_player_hand_counts': [sum(p['hand']) for p in raw['game']['players']],
        'raw_has_agent_rng_state': bool(raw['agents']['1'].get('rng_state')),
        'raw_has_auto_agent': raw.get('auto_agent') is not None,
        'raw_has_data_dir': isinstance(raw.get('data_dir'), str),
        'raw_profile_path_is_absolute': os.path.isabs(raw.get('profile_path', '')),
    }
    a, b = mid_state, loaded_mid
    steps = 0
    every = True
    while not a['settled'] and steps < 400:
        # 两边用同一策略各走一步，比较返回。
        def one(tb, cur):
            if cur['ai_only']:
                return json.loads(tb.ai_step())
            k, kw = choose_action(cur, PASSIVE)
            return json.loads(tb.act(k, **kw))
        na = one(s.table, a)
        nb = one(h, b)
        steps += 1
        if na != nb:
            every = False
            break
        a, b = na, nb
    assert every and a == b and a['settled']
    rt['checks']['mid_play'].update({'continue_steps': steps, 'every_step_equal': every,
                                     'final_totals': a['totals'], 'final_settled': a['settled']})
    settled_state = a
    settled_raw = s.table.save_state()
    settled_raw_for_size = copy.deepcopy(settled_raw)
    settled_loaded = Table.from_state(copy.deepcopy(settled_raw))
    rt['checks']['mid_play']['final_state_reload_equal'] = json.loads(settled_loaded.state()) == settled_state
    assert rt['checks']['mid_play']['final_state_reload_equal']
    # 用读档副本继续打完，确认与原始桌面同结局（AI RNG 状态已恢复）
    h2 = Table.from_state(copy.deepcopy(raw))
    x = loaded_mid
    y_steps = 0
    while not x['settled'] and y_steps < 400:
        if x['ai_only']:
            x = json.loads(h2.ai_step())
        else:
            k, kw = choose_action(x, PASSIVE)
            x = json.loads(h2.act(k, **kw))
        y_steps += 1
    assert x == settled_state, '读档副本续打与原始结局不一致'
    rt['checks']['mid_play']['loaded_copy_finish_equals_original'] = True
    rt['checks']['mid_play']['loaded_copy_steps'] = y_steps

    # ---- B. ai_only 存档 → 读档 → 逐次 ai_step 输出与原始完全一致 ----
    s = new_session('rt_aionly', 143, PASSIVE)
    s.run_until(lambda st: st['ai_only'])
    ai_snap = copy.deepcopy(s.state)
    ai_raw = s.table.save_state()
    h = Table.from_state(copy.deepcopy(ai_raw))
    loaded_ai = json.loads(h.state())
    assert loaded_ai == ai_snap and loaded_ai['ai_only'] is True and 'settle' not in loaded_ai
    seq_o, seq_l = [ai_snap], [loaded_ai]
    while not seq_o[-1]['settled']:
        seq_o.append(s.ai_step())                       # s.ai_step 同时更新 s.state
        seq_l.append(json.loads(h.ai_step()))
    assert seq_o == seq_l and seq_o[-1]['settled']
    rt['checks']['ai_only'] = {
        'state_equal': True,
        'ai_step_calls': len(seq_o) - 1,
        'every_output_equal': True,
        'final_totals': seq_o[-1]['totals'],
        'loaded_actions_during_ai_only': loaded_ai['actions'],
        'loaded_settled_false': loaded_ai['settled'] is False,
        'loaded_has_settle': 'settle' in loaded_ai,
        'final_settle_derive_equal': seq_o[-1].get('settle') == seq_l[-1].get('settle'),
    }
    # settled 存档：读档后 state 相等、settle 可回看、next_round 结果与原始一致。
    settled_raw2 = s.table.save_state()
    snap2 = copy.deepcopy(s.state)
    h2 = Table.from_state(copy.deepcopy(settled_raw2))
    loaded_settled = json.loads(h2.state())
    assert loaded_settled == snap2 and loaded_settled['settled'] is True and 'settle' in loaded_settled
    nr_orig = json.loads(s.table.next_round())
    nr_load = json.loads(h2.next_round())
    assert nr_orig == nr_load
    rt['checks']['settled'] = {
        'state_equal': True,
        'settled': loaded_settled['settled'],
        'over': loaded_settled['over'],
        'actions': loaded_settled['actions'],
        'has_settle': 'settle' in loaded_settled,
        'settle_rows_equal': loaded_settled['settle']['rows'] == snap2['settle']['rows'],
        'settle_ledger_equal': loaded_settled['settle']['ledger'] == snap2['settle']['ledger'],
        'next_round_equal': nr_orig == nr_load,
        'next_round': {'round': nr_orig['round'], 'dealer': nr_orig['dealer'], 'totals': nr_orig['totals'],
                       'phase': nr_orig['phase'], 'actions': nr_orig['actions']},
    }

    # ---- C. profile_path 重绑 ----
    old_dir = s.dir
    raw_old = copy.deepcopy(settled_raw2)
    new_dir = tempfile.mkdtemp(prefix='mjpilot-fixture-newdir-')
    h_over = Table.from_state(copy.deepcopy(raw_old), data_dir=new_dir)
    over_keeps_old = (h_over.profile_path == raw_old['profile_path'])
    assert over_keeps_old
    nr = json.loads(h_over.next_round())
    y = nr
    while not y['settled']:
        if y['ai_only']:
            y = json.loads(h_over.ai_step())
        else:
            k, kw = choose_action(y, PASSIVE)
            y = json.loads(h_over.act(k, **kw))
    new_dir_has_file_after_override = os.path.exists(os.path.join(new_dir, 'ai_profiles.json'))
    assert new_dir_has_file_after_override is False
    rebased_dir = tempfile.mkdtemp(prefix='mjpilot-fixture-rebased-')
    raw_rebased = copy.deepcopy(raw_old)
    raw_rebased['data_dir'] = rebased_dir
    raw_rebased['profile_path'] = os.path.join(rebased_dir, 'ai_profiles.json')
    h_rebased = Table.from_state(raw_rebased)
    y = json.loads(h_rebased.next_round())
    while not y['settled']:
        if y['ai_only']:
            y = json.loads(h_rebased.ai_step())
        else:
            k, kw = choose_action(y, PASSIVE)
            y = json.loads(h_rebased.act(k, **kw))
    rebased_has_file = os.path.exists(os.path.join(rebased_dir, 'ai_profiles.json'))
    assert rebased_has_file is True
    rt['checks']['profile_rebase'] = {
        'override_keeps_old_profile_path': over_keeps_old,
        'new_dir_profile_written_after_override': new_dir_has_file_after_override,
        'rebased_raw_new_dir_profile_written': rebased_has_file,
        'rebased_round2_totals': y['totals'],
        'recommendation': 'iOS 恢复时在受信侧把 raw["data_dir"]、raw["profile_path"] 改写为当前沙盒目录，再 bridge.load_session(raw)；'
                          '或接受旧容器路径写失败（try_save 静默返回 False、内存战绩仍更新）。',
    }
    for d in (new_dir, rebased_dir, old_dir):
        shutil.rmtree(d, ignore_errors=True)
    s.close()

    # ---- D. 模块级入口（iOS 若直接走 bridge.create_table/save_session/load_session 的路径） ----
    d = tempfile.mkdtemp(prefix='mjpilot-fixture-module-')
    try:
        from mjpilot import bridge as _bridge
        st = json.loads(_bridge.create_table(d, LEVEL, 143, False))
        assert st['phase'] == 'miss'
        k, kw = choose_action(st, PASSIVE)
        st = json.loads(_bridge.act(k, **kw))
        raw_s = _bridge.save_session()
        assert isinstance(raw_s, str) and raw_s.startswith('{')
        assert json.loads(_bridge.state()) == st
        loaded_s = json.loads(_bridge.load_session(raw_s))
        assert loaded_s == st
        # 模块级 load_session 不接受 data_dir 覆盖；raw 的 data_dir/profile_path 原样生效。
        ignored = None
        try:
            _bridge.load_session(raw_s, data_dir=new_dir)  # type: ignore[call-arg]
        except TypeError as exc:
            ignored = str(exc)
        rt['checks']['module_level'] = {
            'create_table_phase': 'miss',
            'act_returns_same_as_state': True,
            'save_session_returns_json_string': True,
            'load_session_state_equal': True,
            'load_session_accepts_data_dir': ignored is None,
            'load_session_signature': 'bridge.load_session(raw) -> str（无 data_dir 参数；重绑走 Table.from_state(raw, data_dir=...) 或改写 raw）',
            'raw_string_contains_absolute_data_dir': d in raw_s,
        }
    finally:
        shutil.rmtree(d, ignore_errors=True)

    # ---- E. 窗口倒计时续走（墙钟观测，volatile） ----
    s = new_session('rt_window', 143, PASSIVE)
    s.run_until(lambda st: st.get('window') is not None)
    win_saved_state = copy.deepcopy(s.state)
    win_raw = s.table.save_state()
    saved_left = win_saved_state['window']['left']
    remaining_saved = float(win_raw['game']['window_remaining'])
    time.sleep(2.3)
    orig_after = json.loads(s.table.state())['window']
    hw = Table.from_state(copy.deepcopy(win_raw))
    loaded_now = json.loads(hw.state())['window']
    time.sleep(1.2)
    loaded_later = json.loads(hw.state())['window']
    p_loaded = json.loads(hw.act('pass'))
    p_orig = json.loads(s.table.act('pass'))
    vol['observations'] = {
        'save_raw_observed': {
            'mid_play_raw_json_bytes': len(json.dumps(mid_raw_for_size, ensure_ascii=False, separators=(',', ':')).encode('utf-8')),
            'settled_raw_json_bytes': len(json.dumps(settled_raw_for_size, ensure_ascii=False, separators=(',', ':')).encode('utf-8')),
            'note': '含 data_dir/profile_path 绝对路径，字节数随本机临时目录长度略有差异；仅作「约 25–33KB、含隐藏手牌/牌墙/RNG」的量级证据。',
        },
        'saved_window': win_saved_state['window'],
        'saved_window_remaining_seconds': round(remaining_saved, 3),
        'original_after_2_3s': orig_after,
        'loaded_immediately': loaded_now,
        'loaded_after_1_2s': loaded_later,
        'loaded_after_pass_next_window': p_loaded['window'],
        'original_after_pass_next_window': p_orig['window'],
        'pass_results_equal': p_loaded == p_orig,
        'interpretation': (
            '存档时 left=%.0f 且 window_remaining≈%.2fs；原会话等 2.3s 后 left=%d；读档后立即读 left=%d（从剩余秒数续走、未归零），'
            '再等 1.2s 后 left=%d；两边发 pass 后进入的下一个窗口完全一致=%s。'
            % (saved_left, remaining_saved, orig_after['left'], loaded_now['left'], loaded_later['left'], p_loaded == p_orig)
        ),
    }
    assert loaded_now['left'] in (7, 8) and loaded_later['left'] in (6, 7)
    assert p_loaded == p_orig
    s.close()
    shutil.rmtree(hw.data_dir, ignore_errors=True)

    return rt, vol


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def dump_json(obj):
    return json.dumps(obj, ensure_ascii=False, indent=1) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description='用真实 bridge 生成 iOS fixtures（确定性、可复现）。')
    ap.add_argument('--out', default=str(ROOT / 'ios' / 'Fixtures'), help='输出目录（默认 ios/Fixtures）')
    ap.add_argument('--check', action='store_true', help='不写文件；在内存重新生成并与磁盘逐 JSON 对比')
    ap.add_argument('--no-volatile', action='store_true', help='不生成/不检查墙钟观测文件（window_resume_observed.json）')
    args = ap.parse_args(argv)
    out = Path(args.out)
    files = build()
    if args.no_volatile:
        files.pop('traces/window_resume_observed.json', None)

    if args.check:
        bad = []
        checked = 0
        skipped = 0
        for rel, obj in sorted(files.items()):
            path = out / rel
            if rel == 'traces/window_resume_observed.json':
                skipped += 1
                continue
            if not path.is_file():
                bad.append(f'缺少 {rel}')
                continue
            try:
                disk = json.loads(path.read_text(encoding='utf-8'))
            except Exception as exc:  # noqa: BLE001
                bad.append(f'{rel}: 读取失败 {exc}')
                continue
            checked += 1
            if disk != obj:
                bad.append(f'{rel}: 内容与重新生成不一致')
        print(f'check: compared={checked} skipped_volatile={skipped} bad={len(bad)}')
        for b in bad:
            print('  -', b)
        return 1 if bad else 0

    out.mkdir(parents=True, exist_ok=True)
    (out / 'traces').mkdir(parents=True, exist_ok=True)
    for rel, obj in sorted(files.items()):
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dump_json(obj), encoding='utf-8')
    n_fix = sum(1 for k in files if k.endswith('.json') and '/' not in k and k != 'index.json')
    n_tr = sum(1 for k in files if k.startswith('traces/'))
    total = sum(len(dump_json(o).encode('utf-8')) for o in files.values())
    print(f'wrote {n_fix} fixtures + {n_tr} traces + index.json -> {out}  ({total / 1024:.1f} KiB)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
