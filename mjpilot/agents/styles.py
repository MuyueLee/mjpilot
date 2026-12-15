"""agents.styles — 电脑玩家的「风格模板」注册表。

口径：`design/16-电脑玩家策略规则.md` §3。风格有两个层次：

- **模板（template）**：决策算子的种类，决定「怎么算」。目前两个：
  - `rational` 理性型：把动作换算成本局期望分数，`score = w_g·(Gain+Bold) − w_l·(Loss+Penalty)`；
  - `efficiency` 效率型：v0.2.x 的牌效率排序键（向听 → 进张 → 好牌度 → 危险度 → 保留价值）。
- **参数（params）**：同一模板内每个电脑玩家的个体差异（`w_g` / `w_l` / `nerve` / `tol`）。
  参数由档案里的**个体种子**派生，所以「风格和档案挂钩不变」。

新增风格只要 `register_style(StyleSpec(...))`，不必改 `rule_ai`：

```python
from mjpilot.agents.styles import register_style, StyleSpec, resolve
register_style(StyleSpec(key='blitz', name='闪电型', kind='ev', desc='…',
                         params={'w_g': 1.4, 'w_l': 0.7, 'nerve': 0.9, 'tol': 1}))
agent = make_agent('normal', style='blitz')
```

`kind` 目前只有 `ev` / `rank` 两种算子；新算子要同时在 `rule_ai.RuleAI` 里加对应分派。
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

#: 参数默认值与合法区间（区间用于「同一模板内的个体抖动」）。
_WG = (0.45, 1.70)
_WL = (0.45, 1.70)
_NERVE = (0.10, 1.00)


@dataclass(frozen=True)
class StyleSpec:
    """一种风格模板。`params` 是默认参数，`ranges` 是个体抖动区间。"""

    key: str
    name: str
    kind: str                    # 'ev' | 'rank'
    desc: str = ''
    params: dict = field(default_factory=dict)
    ranges: dict = field(default_factory=dict)
    aliases: tuple = ()

    def sample(self, rng: random.Random | None = None) -> dict:
        """按 `ranges` 抖动出一份个体参数；无区间则返回默认值副本。

        `rng` 允许是任何只实现 `random()` 的对象（测试里的 FakeRng 就是），
        这时用 `lo + (hi−lo)·random()` 代替 `uniform()`。
        """
        out = dict(self.params)
        if rng is None or not self.ranges:
            return out
        for key, (lo, hi) in self.ranges.items():
            out[key] = round(_rand_between(rng, lo, hi), 3)
        return out


def _rand_between(rng, lo: float, hi: float) -> float:
    uniform = getattr(rng, 'uniform', None)
    if callable(uniform):
        return float(uniform(lo, hi))
    return lo + (hi - lo) * float(rng.random())


# --------------------------------------------------------------------- 注册表
STYLES: dict[str, StyleSpec] = {}
_ALIAS: dict[str, str] = {}


def register_style(spec: StyleSpec, *, override: bool = False) -> StyleSpec:
    """登记一种风格模板。同名重复登记默认报错，`override=True` 可替换。"""
    if not spec.key or not isinstance(spec.kind, str):
        raise ValueError(f'风格定义不完整: {spec!r}')
    if spec.kind not in ('ev', 'rank'):
        raise ValueError(f'未知风格算子: {spec.kind!r}（可选 ev / rank）')
    if spec.key in STYLES and not override:
        raise ValueError(f'风格已存在: {spec.key}')
    STYLES[spec.key] = spec
    _ALIAS[spec.key] = spec.key
    _ALIAS[spec.name] = spec.key
    for alias in spec.aliases:
        _ALIAS[str(alias)] = spec.key
    return spec


def resolve(name) -> StyleSpec:
    """风格名/别名/模板对象 -> StyleSpec。未知名字抛 ValueError。"""
    if isinstance(name, StyleSpec):
        return name
    key = str(name if name is not None else '').strip()
    if key in STYLES:
        return STYLES[key]
    hit = _ALIAS.get(key) or _ALIAS.get(key.lower())
    if hit:
        return STYLES[hit]
    raise ValueError(f'未知风格: {name!r}（可选 {" / ".join(STYLES)}）')


def names() -> list[str]:
    """全部风格 key（注册顺序）。"""
    return list(STYLES)


def describe() -> list[tuple[str, str, str]]:
    """(key, 中文名, 一句话说明)，给 CLI 帮助与文档用。"""
    return [(s.key, s.name, s.desc) for s in STYLES.values()]


# ----------------------------------------------------------------- 内置风格
register_style(StyleSpec(
    key='rational',
    name='理性型',
    kind='ev',
    desc='少输多赢：把动作换算成本局期望分，按权重决定进攻与防守',
    # 少输权重默认略高于多赢，相当于「先别输，再想办法赢」的中性偏保守
    params={'w_g': 1.00, 'w_l': 1.10, 'nerve': 0.50, 'tol': 1},
    ranges={'w_g': _WG, 'w_l': _WL, 'nerve': _NERVE},
    aliases=('理性', 'ev', 'rational-type'),
))

register_style(StyleSpec(
    key='steady',
    name='稳健型',
    kind='ev',
    desc='多赢与少输都不冒进：权重都在 0.6 附近，靠牌效率吃饭、只在明确占优时出手',
    # 与理性型的区别不是「更保守」，而是「两个权重同时偏低」：EV 项整体缩小，
    # 决策更贴牌效率本身；极端局面（大牌/必点炮）才明显偏离效率打法。
    params={'w_g': 0.62, 'w_l': 0.62, 'nerve': 0.52, 'tol': 1},
    ranges={'w_g': (0.55, 0.70), 'w_l': (0.55, 0.70), 'nerve': (0.45, 0.60)},
    aliases=('稳手', '稳健', 'steady-type'),
))

register_style(StyleSpec(
    key='efficiency',
    name='效率型',
    kind='rank',
    desc='牌效率贪心：向听 → 进张 → 好牌度 → 危险度 → 保留价值（v0.2.x 的老策略）',
    params={},
    ranges={},
    aliases=('效率', 'rank', 'v1'),
))

__all__ = [
    'StyleSpec', 'STYLES', 'register_style', 'resolve', 'names', 'describe',
]
