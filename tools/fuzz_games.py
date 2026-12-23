#!/usr/bin/env python3
"""Fuzz/不变量检查：随机驱动规则 AI，验证完整牌局不崩溃、结算零和。

用法：
    python3 tools/fuzz_games.py --count 1000 --seed 9000
"""
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mjpilot.agents.rule_ai import RuleAI
from mjpilot.core.rules import Rules
from mjpilot.core.state import Game


def choose_seat(g):
    if g.phase in ('exchange', 'miss', 'window'):
        seats = [s for s in range(4) if g.actions(s)]
    else:
        seats = [g.turn]
    if not seats:
        seats = [s for s in range(4) if g.actions(s)]
    if not seats:
        raise AssertionError(f'no legal seat at phase={g.phase} turn={g.turn}')
    return seats[0]


def run_one(seed: int, exchange: bool = False) -> None:
    g = Game(seed, Rules(exchange_three=exchange))
    agents = {s: RuleAI('normal', rng=random.Random(seed * 31 + s), budget=2.0) for s in range(4)}
    for _ in range(4000):
        if g.over:
            break
        # 基本状态不变量
        for p in g.players:
            assert all(c >= 0 for c in p.hand), f'negative hand seed={seed} seat={p.seat}'
            assert len(g.wall) >= 0
            assert p.hand_count <= 14, f'hand too large seed={seed} seat={p.seat}'
        seat = choose_seat(g)
        action = agents[seat].decide(g.view(seat))
        g.apply(seat, action)
    assert g.over, f'game not finished seed={seed}'
    delta = g.settle()
    assert sum(delta.values()) == 0, f'not zero-sum seed={seed}: {delta}'
    assert set(delta) == {0, 1, 2, 3}, f'bad delta seats seed={seed}: {delta}'
    assert g.settle_ledger is not None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--count', type=int, default=1000)
    ap.add_argument('--seed', type=int, default=9000)
    args = ap.parse_args(argv)
    for i in range(args.count):
        run_one(args.seed + i, exchange=((args.seed + i) % 5 == 0))
        if (i + 1) % 100 == 0:
            print(f'fuzz: {i + 1}/{args.count}', flush=True)
    print(f'fuzz ok: {args.count} games')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
