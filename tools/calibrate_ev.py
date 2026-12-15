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

#: 坐标下降的候选值（每项只影响对应常数，其余保持当前值）。
GRID: dict[str, list[float]] = {
    'kappa_g': [0.8, 1.0, 1.3],
    'kappa_w': [1.0, 1.2, 1.5],
    'kappa_u': [0.6, 0.8, 1.1],
    'w_l': [0.8, 1.0, 1.2],
    'p_meld': [0.03, 0.05, 0.08],
    'f_base': [0.8, 0.9, 1.1],
    'pung_value': [0.4, 0.6, 0.9],
    'sacrifice': [0.6, 0.8, 1.2],
    'kappa_d': [0.2, 0.5, 0.9],
    'kappa_loose': [0.0, 0.3, 0.6],
}

#: 座位映射：偶数局理性型坐 0/1，奇数局坐 2/3，抵消座位偏差。
HOME = {0: {0: 'rational', 1: 'rational', 2: 'efficiency', 3: 'efficiency'},
        1: {0: 'efficiency', 1: 'efficiency', 2: 'rational', 3: 'rational'}}


def play(seed: int, ev: dict, level: str = 'normal', budget: float | None = None) -> dict | None:
    """打一局，返回该局统计；未正常结束返回 None。"""
    styles = HOME[seed % 2]
    game = Game(seed=seed)
    agents = {
        seat: RuleAI(level, rng=random.Random(seed * 31 + seat), style=style,
                     budget=budget, ev_params=ev if style == 'rational' else None)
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
    home = [s for s in range(4) if styles[s] == 'rational']
    wins = {m: 0 for m in ('rational', 'efficiency')}
    for rec in game.win_log:
        wins[styles[rec['seat']]] += 1
    return {
        'net': sum(delta.get(s, 0) for s in home),
        'liuju': bool(game.is_liuju()),
        'wins_home': wins['rational'],
        'wins_away': wins['efficiency'],
        'steps': steps,
        'errors': sum(a.stats['errors'] + a.stats['over_budget'] for a in agents.values()),
    }


def evaluate(ev: dict, games: int, seed0: int, level: str, budget: float | None) -> dict:
    """跑 `games` 局，返回聚合指标与目标函数值。"""
    nets, steps, errs = [], [], 0
    liuju = wins_home = wins_away = played = 0
    t0 = time.perf_counter()
    for i in range(games):
        rec = play(seed0 + i, ev, level=level, budget=budget)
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
    objective = net_mean - 2.0 * max(0.0, liuju_rate - 0.45)
    return {
        'ok': True, 'games': played, 'net_mean': round(net_mean, 2),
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


def calibrate(games: int, rounds: int, seed0: int, level: str,
              budget: float | None, base_ev: dict, log=print) -> tuple[dict, dict]:
    """坐标下降：逐个参数在候选值里挑目标函数最高的那个。"""
    ev = dict(base_ev)
    res = evaluate(ev, games, seed0, level, budget)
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
                r = evaluate(trial, games, seed0, level, budget)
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
    ap.add_argument('--only', default='', metavar='KEYS',
                    help='只调这几个参数（逗号分隔，如 kappa_g,w_l），其余保持不动')
    ap.add_argument('--json', default=None, metavar='FILE', help='结果写 JSON')
    args = ap.parse_args(argv)

    ev = dict(EV_DEFAULTS)
    if args.final_only:
        res = evaluate(ev, args.games, args.seed, args.level, args.budget)
        print(f'当前 EV_DEFAULTS ({args.games} 局) {_fmt(ev, res)}')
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
                            args.budget, ev)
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
