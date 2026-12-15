#!/usr/bin/env python3
"""tools/calibrate_ev.py — 标定理性型（EV）的常数。

口径：`design/16-电脑玩家策略规则.md` §6.2。目标不是「让理性型好看」，而是
**让 EV 估计值能和真实得分对上**，具体用对局结果做代理指标：

- 主场：2 席理性型 vs 2 席效率型，**按种子奇偶交换座位**，抵消庄家/座位顺序偏差；
- 目标函数：`理性型每局平均净分 − 2.0 × max(0, 流局率 − 0.45)`，
  净分高说明「少输多赢」成立，流局率超线说明 AI 把牌打死了，要重罚；
- 搜索：坐标下降（每个参数试一组候选值，只留一个，其余固定），跑 `--rounds` 轮。

```bash
python3 tools/calibrate_ev.py --games 50 --rounds 2            # 搜索（约 7 分钟）
python3 tools/calibrate_ev.py --games 200 --final-only         # 用当前常数验证 200 局
python3 tools/calibrate_ev.py --games 50 --json out.json       # 结果落盘，便于对比
```

注意：本脚本只输出建议值，**不自动改代码**。定稿后由人把数字抄进
`mjpilot/agents/rule_ai.py` 的 `EV_DEFAULTS`（那里是唯一真源）。
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mjpilot.core.state import Game                       # noqa: E402
from mjpilot.agents.rule_ai import EV_DEFAULTS, RuleAI     # noqa: E402

#: 风格权重不参与「EV 常数」覆盖：它们属于档案（`StyleSpec.ranges`），
#: 要固定就用 `--home-params w_g=..,w_l=..`。否则 `ev_params` 会把风格采样结果冲掉
#: （v0.3.1 第一次跑就踩了：steady 臂与 rational 臂数字完全一致）。
STYLE_KEYS = ('w_g', 'w_l', 'nerve', 'tol')

#: 坐标下降的候选值（每项只影响对应常数，其余保持当前值）。
GRID: dict[str, list[float]] = {
    'kappa_g': [0.8, 1.0, 1.3],
    'kappa_w': [1.0, 1.2, 1.5],
    'kappa_u': [0.6, 0.8, 1.1],
    'p_meld': [0.03, 0.05, 0.08],
    'f_base': [0.8, 0.9, 1.1],
    'pung_value': [0.4, 0.6, 0.9],
    'sacrifice': [0.6, 0.8, 1.2],
    'kappa_d': [0.2, 0.5, 0.9],
    'kappa_loose': [0.0, 0.3, 0.6],
    'early_k': [0.0, 0.4, 0.8, 1.2],
    'early_rounds': [4.0, 8.0, 12.0],
}

#: 默认对阵：偶数局「主队」坐 0/1，奇数局坐 2/3，抵消庄家/座位偏差。
#: `--home/--away` 可换（比如把主队换成 steady 看稳健型的净分）。
HOME_DEFAULT = 'rational'
AWAY_DEFAULT = 'efficiency'


def style_map(seed: int, home: str, away: str) -> dict[int, str]:
    if seed % 2 == 0:
        return {0: home, 1: home, 2: away, 3: away}
    return {0: away, 1: away, 2: home, 3: home}


def ev_params_for(ev: dict, home_params: dict | None = None) -> dict:
    """把「EV 常数」与「风格权重」分开：风格权重属于档案，不能被常数覆盖。

    v0.3.1 第一次跑标定时就踩了这个坑——`ev_params` 里带着 `w_g/w_l`，把档案采样出来的
    权重整个冲掉，于是 steady 臂与 rational 臂的数字**一模一样**（240/273、63.0 步）。
    要固定权重请显式走 `--home-params`。
    """
    params = {k: v for k, v in ev.items() if k not in STYLE_KEYS}
    if home_params:
        params.update(home_params)
    return params


def play(seed: int, ev: dict, level: str = 'normal', budget: float | None = None,
         home: str = HOME_DEFAULT, away: str = AWAY_DEFAULT,
         home_params: dict | None = None) -> dict | None:
    """打一局，返回该局统计；未正常结束返回 None。"""
    styles = style_map(seed, home, away)
    params = ev_params_for(ev, home_params)
    game = Game(seed=seed)
    agents = {
        seat: RuleAI(level, rng=random.Random(seed * 31 + seat), style=style,
                     budget=budget, ev_params=params if style == home else None)
        for seat, style in styles.items()
    }
    steps = 0
    while not game.over and steps < 5000:
        seat = next((s for s in range(4) if game.actions(s)), None)
        if seat is None:
            return None
        game.apply(seat, agents[seat].decide(game.view(seat)))
        steps += 1
    if not game.over:
        return None
    game.settle()
    delta = game.delta or {}
    home_seats = [s for s in range(4) if styles[s] == home]
    wins = {m: 0 for m in (home, away)}
    for rec in game.win_log:
        wins[styles[rec['seat']]] += 1
    return {
        'net': sum(delta.get(s, 0) for s in home_seats),
        'liuju': bool(game.is_liuju()),
        'wins_home': wins[home],
        'wins_away': wins[away],
        'steps': steps,
        'errors': sum(a.stats['errors'] + a.stats['over_budget'] for a in agents.values()),
    }


def evaluate(ev: dict, games: int, seed0: int, level: str, budget: float | None,
             home: str = HOME_DEFAULT, away: str = AWAY_DEFAULT,
             home_params: dict | None = None) -> dict:
    """跑 `games` 局，返回聚合指标与目标函数值。"""
    nets, steps, errs = [], [], 0
    liuju = wins_home = wins_away = played = 0
    t0 = time.perf_counter()
    for i in range(games):
        rec = play(seed0 + i, ev, level=level, budget=budget,
                   home=home, away=away, home_params=home_params)
        if rec is None:
            continue
        played += 1
        nets.append(rec['net'])
        steps.append(rec['steps'])
        liuju += 1 if rec['liuju'] else 0
        wins_home += rec['wins_home']
        wins_away += rec['wins_away']
        errs += rec['errors']
    if not played:
        return {'ok': False, 'games': 0}
    liuju_rate = liuju / played
    net_mean = sum(nets) / played
    net_sd = (sum((x - net_mean) ** 2 for x in nets) / (played - 1)) ** 0.5 if played > 1 else 0.0
    net_se = net_sd / (played ** 0.5) if played else 0.0
    objective = net_mean - 2.0 * max(0.0, liuju_rate - 0.45)
    return {
        'ok': True, 'games': played, 'net_mean': round(net_mean, 2),
        'net_sd': round(net_sd, 2), 'net_se': round(net_se, 3),
        'liuju_rate': round(liuju_rate, 3),
        'wins_home': wins_home, 'wins_away': wins_away,
        'steps_mean': round(sum(steps) / played, 1),
        'errors': errs,
        'objective': round(objective, 3),
        'seconds': round(time.perf_counter() - t0, 1),
    }


def _fmt(ev: dict, res: dict) -> str:
    return (f"净分/局 {res['net_mean']:+6.2f} | 流局 {res['liuju_rate']:.0%} | "
            f"胡 {res['wins_home']}/{res['wins_away']} | 步 {res['steps_mean']:5.1f} | "
            f"目标 {res['objective']:+6.3f} | {res['seconds']:5.1f}s")


def paired(seed: int, ev: dict, home_a: str, home_b: str, away: str,
           level: str = 'normal', budget: float | None = None,
           home_params: dict | None = None,
           b_params: dict | None = None) -> tuple | None:
    """同一副牌（同 seed → 同一发牌与牌墙）分别交给 A、B 两套风格打，返回 (net_a, net_b)。

    这是消掉「抓牌运气」的唯一干净办法：两局摸到的牌**逐张相同**，差别只来自决策。
    对手风格与它的个体种子也相同（`rng(seed*31+seat)`），所以差异可以全部归给风格。

    ⚠️ 预算必须给足（默认这里用 5 秒而不是档位预算）：预算紧时 `decide()` 会因
    `time.perf_counter()` 超时而回落到 `_fallback`，同一副牌两次跑就可能不一样，
    配对差值里混进计时噪声。宁可慢，也不要不可复现。
    """
    budget = 5.0 if budget is None else budget
    a = play(seed, ev, level=level, budget=budget, home=home_a, away=away,
             home_params=home_params)
    b = play(seed, ev, level=level, budget=budget, home=home_b, away=away,
             home_params=b_params)
    if a is None or b is None:
        return None
    return a['net'], b['net']


def paired_evaluate(ev: dict, games: int, seed0: int, home_a: str, home_b: str,
                    away: str, level: str = 'normal', budget: float | None = None,
                    home_params: dict | None = None,
                    b_params: dict | None = None) -> dict:
    """配对比较 A vs B（同一副牌），报告均值差、标准误、胜/负/平局数。"""
    diffs, only_a, only_b = [], 0, 0
    wins = {'a': 0, 'b': 0, 'tie': 0}
    for i in range(games):
        got = paired(seed0 + i, ev, home_a, home_b, away, level=level, budget=budget,
                     home_params=home_params, b_params=b_params)
        if got is None:
            continue
        na, nb = got
        diffs.append(na - nb)
        if na > nb:
            wins['a'] += 1
        elif nb > na:
            wins['b'] += 1
        else:
            wins['tie'] += 1
    n = len(diffs)
    if not n:
        return {'ok': False, 'games': 0}
    mean = sum(diffs) / n
    sd = (sum((x - mean) ** 2 for x in diffs) / (n - 1)) ** 0.5 if n > 1 else 0.0
    se = sd / n ** 0.5
    return {'ok': True, 'games': n, 'pairs': n,
            'diff_mean': round(mean, 3), 'diff_sd': round(sd, 2),
            'diff_se': round(se, 3),
            't': round(mean / se, 2) if se else 0.0,
            'wins_a': wins['a'], 'wins_b': wins['b'], 'ties': wins['tie']}


def calibrate(games: int, rounds: int, seed0: int, level: str,
              budget: float | None, base_ev: dict, log=print,
              home: str = HOME_DEFAULT, away: str = AWAY_DEFAULT,
              home_params: dict | None = None) -> tuple[dict, dict]:
    """坐标下降：逐个参数在候选值里挑目标函数最高的那个。"""
    ev = dict(base_ev)
    kw = dict(home=home, away=away, home_params=home_params)
    res = evaluate(ev, games, seed0, level, budget, **kw)
    log(f'基线 EV            {_fmt(ev, res)}')
    for rnd in range(1, rounds + 1):
        log(f'--- 第 {rnd} 轮 ---')
        for key, values in GRID.items():
            best_val, best_res = ev.get(key), res
            trials = []
            for val in values:
                if val == ev.get(key):
                    trials.append((val, res))
                    continue
                trial = dict(ev)
                trial[key] = val
                r = evaluate(trial, games, seed0, level, budget, **kw)
                trials.append((val, r))
                log(f'  {key}={val:<6} {_fmt(trial, r)}')
            for val, r in trials:
                if r['ok'] and r['objective'] > best_res['objective']:
                    best_val, best_res = val, r
            if best_val != ev.get(key):
                log(f'  -> {key}: {ev.get(key)} => {best_val}')
            ev[key] = best_val
            res = best_res
        log(f'第 {rnd} 轮结束 {_fmt(ev, res)}')
    return ev, res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description='标定理性型 EV 常数（只输出建议值，不改代码）')
    ap.add_argument('--games', type=int, default=50, help='每个候选参数的局数（默认 50）')
    ap.add_argument('--rounds', type=int, default=2, help='坐标下降轮数（默认 2）')
    ap.add_argument('--seed', type=int, default=1000, help='起始种子（固定可用结果可复现）')
    ap.add_argument('--level', default='normal', choices=['easy', 'normal', 'hard'])
    ap.add_argument('--budget', type=float, default=None, help='覆盖决策预算（秒）')
    ap.add_argument('--final-only', action='store_true', help='只按当前常数跑一遍验证')
    ap.add_argument('--home', default=HOME_DEFAULT, help='主队风格（默认 rational）')
    ap.add_argument('--paired-with', default=None, metavar='STYLE_B',
                    help='与主队做「同一副牌」配对比较（例：--home rational --paired-with steady）')
    ap.add_argument('--away', default=AWAY_DEFAULT, help='客队风格（默认 efficiency）')
    ap.add_argument('--paired-params', default='', metavar='K=V,...',
                    help='配对模式下给「B 方」固定参数（A 方用 --home-params）')
    ap.add_argument('--home-params', default='', metavar='K=V,...',
                    help='给主队固定几个 EV 参数（如 w_g=0.62,w_l=0.62），用于比较风格区间')
    ap.add_argument('--only', default='', metavar='KEYS',
                    help='只调这几个参数（逗号分隔，如 kappa_g,w_l），其余保持不动')
    ap.add_argument('--json', default=None, metavar='FILE', help='结果写 JSON')
    args = ap.parse_args(argv)

    ev = dict(EV_DEFAULTS)
    home_params = {}
    for part in (args.home_params or '').split(','):
        if '=' in part:
            k, v = part.split('=', 1)
            home_params[k.strip()] = float(v)
    kw = dict(home=args.home, away=args.away, home_params=home_params or None)
    b_params = {}
    for part in (args.paired_params or '').split(','):
        if '=' in part:
            k, v = part.split('=', 1)
            b_params[k.strip()] = float(v)
    if args.paired_with:
        res = paired_evaluate(ev, args.games, args.seed, args.home, args.paired_with,
                              args.away, level=args.level, budget=args.budget,
                              home_params=kw['home_params'],
                              b_params=b_params or None)
        if not res.get('ok'):
            print('配对比较没有有效对局')
            return 1
        print(f"配对比较（同副牌，{res['pairs']} 对）：{args.home} vs {args.paired_with}")
        print(f"  均值差 {res['diff_mean']:+.3f} 分/局 | 标准差 {res['diff_sd']} "
              f"| 标准误 {res['diff_se']} | t≈{res['t']}")
        print(f"  逐局胜负：A 赢 {res['wins_a']} / B 赢 {res['wins_b']} / 平 {res['ties']}")
        if args.json:
            with open(args.json, 'w', encoding='utf-8') as fh:
                json.dump({'mode': 'paired', 'result': res, 'ev': ev}, fh,
                          ensure_ascii=False, indent=1)
            print(f'[写盘] {args.json}')
        return 0
    if args.final_only:
        res = evaluate(ev, args.games, args.seed, args.level, args.budget, **kw)
        print(f'当前 EV_DEFAULTS ({args.games} 局, {args.home} vs {args.away}) {_fmt(ev, res)}')
        print(f"  波动：每局标准差 {res.get('net_sd')} 分，均值标准误 ±{res.get('net_se')}")
        out = {'ev': ev, 'result': res, 'mode': 'final-only'}
    else:
        global GRID
        if args.only:
            keep = [k.strip() for k in args.only.split(',') if k.strip()]
            unknown = [k for k in keep if k not in GRID]
            if unknown:
                print(f'[错误] 未知参数: {", ".join(unknown)}（可选 {", ".join(GRID)}）')
                return 2
            GRID = {k: GRID[k] for k in keep}
        ev, res = calibrate(args.games, args.rounds, args.seed, args.level,
                            args.budget, ev, **kw)
        print('\n建议 EV_DEFAULTS：')
        for key in sorted(ev):
            flag = '' if ev[key] == EV_DEFAULTS.get(key) else '   # 改过'
            print(f"    '{key}': {ev[key]},{flag}")
        print(f'\n最终 {_fmt(ev, res)}')
        out = {'ev': ev, 'result': res, 'grid': GRID, 'games': args.games,
               'rounds': args.rounds, 'seed': args.seed, 'level': args.level}
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as fh:
            json.dump(out, fh, ensure_ascii=False, indent=1)
        print(f'[写盘] {args.json}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
