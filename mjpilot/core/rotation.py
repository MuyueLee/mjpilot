"""core.rotation — 持续游戏的「下一局庄家」判定（v0.6）。

规则（用户口径）：

- 上一局有人**一炮多响**（同一张弃牌点炮给 2 家或 3 家）→ **点炮者**做庄；
- 否则 → **最先胡牌者**做庄（赢家顺序即胡牌声明顺序）；
- 流局（无人胡）→ 原庄家连庄（口径待确认，先按连庄）。

一炮多响的权威来源是 `Game.multi_ron_log`（在 `_resolve_window` 里追加）。
"""
from __future__ import annotations


def next_dealer(game) -> int:
    """返回下一局庄家的座位号。"""
    seats = len(getattr(game, 'players', []) or []) or 4
    for rec in getattr(game, 'multi_ron_log', []) or []:
        src = rec.get('from')
        if isinstance(src, int) and 0 <= src < seats:
            return src
    wins = getattr(game, 'win_log', []) or []
    if wins:
        seat = wins[0].get('seat')
        if isinstance(seat, int) and 0 <= seat < seats:
            return seat
    return int(getattr(game, 'dealer', 0)) % seats


__all__ = ['next_dealer']
