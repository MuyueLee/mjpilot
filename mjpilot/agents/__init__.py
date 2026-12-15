"""agents — AI 代理与托管。

design/01-架构.md §3 的 `agents/`：`base.py` 定接口，`rule_ai.py` 三档规则。

对外只需要三个名字（都用同一个 `decide(view)` 接口，托管/人类同源，design/05 §4）：

```python
from mjpilot.agents import Agent, RuleAI, make_agent
agent = make_agent('hard')
action = agent.decide(game.view(seat))     # {'kind': 'discard', 'index': 3, 'tile': 4}
```

`view` 由 `core.state.Game.view(seat)` 按座位裁剪（design/11 core.state）；
AI 侧只读 `agents.base.public_view()` 允许的字段，**不读对手手牌**。
"""

from __future__ import annotations

from .base import (
    ACTION_KINDS,
    PUBLIC_PLAYER_KEYS,
    Action,
    Agent,
    View,
    actions_of,
    claim_tile,
    hand_counts,
    hand_index,
    hand_tiles,
    melds_of,
    missing_of,
    opponents,
    public_view,
    seat_of,
    visible_outside,
    wall_left,
)
from .rule_ai import BUDGETS, HU_BACKEND, LEVELS, RuleAI, danger, make_agent, normalize_level, quality, threat_factor

__all__ = [
    # 接口
    'Agent', 'View', 'Action',
    # 实现
    'RuleAI', 'make_agent', 'normalize_level',
    'BUDGETS', 'LEVELS', 'HU_BACKEND',
    # 共用只读辅助（渲染/AI 面板/测试都走这里，避免各写一套 view 解析）
    'public_view', 'hand_counts', 'hand_tiles', 'hand_index', 'missing_of',
    'melds_of', 'opponents', 'actions_of', 'wall_left', 'visible_outside',
    'claim_tile', 'seat_of', 'danger', 'threat_factor', 'quality',
    'PUBLIC_PLAYER_KEYS', 'ACTION_KINDS',
]
