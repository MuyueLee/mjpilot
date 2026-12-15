# 电脑玩家说明（风格 · 档案 · 选人）

> 面向玩家与维护者：单机里那三家电脑是谁、怎么决定打法、档案存在哪、怎么加新风格、怎么自测。
> 策略口径见 [design/16-电脑玩家策略规则.md](../design/16-电脑玩家策略规则.md)；参数真源是代码常量。

---

## 1 一句话

**每台电脑是一个固定的人**：有名字、有风格、有档位、有战绩，档案落盘后长期不变；
单机开局从档案池里随机抽三个人坐在你对面。**名牌上只有昵称，看不到风格。**

---

## 2 十二个预置对手

默认池（首次运行自动生成，随机抽人，一局三人互不重复）：

| # | 昵称 | 风格 | 档位 | 大致打法 |
|---|---|---|---|---|
| p01 | 老李 | 理性型 | normal | 算期望分，该守就守 |
| p02 | 小陈 | 效率型 | normal | 只管牌效率，能快就快 |
| p03 | 阿强 | 理性型 | hard | 算得细、也算得稳 |
| p04 | 王婶 | 效率型 | normal | 标准效率打法 |
| p05 | 大刘 | 理性型 | easy | 期望分但算得粗（快） |
| p06 | 二娃 | 效率型 | normal | 标准效率打法 |
| p07 | 张姐 | 理性型 | normal | 算期望分 |
| p08 | 老周 | 效率型 | hard | 效率 + 听口番 |
| p09 | 小马 | 理性型 | normal | 算期望分 |
| p10 | 何叔 | 效率型 | easy | 只看向听 |
| p11 | 三妹 | 理性型 | normal | 算期望分 |
| p12 | 幺鸡 | 效率型 | normal | 标准效率打法 |

同一风格的两台电脑也不完全一样：**档案里的个体种子**会在参数区间里给它们各抖一套权重
（比如理性型的「多赢/少输」权重、胆量），所以老李和张姐不是同一个对手。

---

## 3 两种风格（模板）

风格是**决策算子**，是可注册扩展的模板，目前两个：

| | 理性型 `rational` | 效率型 `efficiency` |
|---|---|---|
| 一句话 | 少输多赢：把每个动作换算成本局期望分 | 牌效率贪心：按牌效率排序挑牌 |
| 打分 | `score = w_g·(Gain + Bold) − w_l·(Loss + Penalty)` | 元组键 `(向听, 进张, 好牌度, 危险, 保留价值)` |
| 缺门牌 | 由 EV 自然推出先打（Gain=0 + 花猪代价） | 硬优先级：缺门牌一律先走 |
| 危险牌 | 真的进分：`danger × Σ 对手听牌概率 × 2^番` | 只做排序里的一个位次 |
| 听口 | 张数已扣牌河 + 平均胡分的期望 | 听口张数 + 好牌度 |
| 碰/杠 | 算「摸牌机会」的价格（碰花一次摸牌、杠补一张）+ 杠分 − 抢杠风险 | 向听不变差就碰/杠 |
| 为番牺牲向听 | 允许，但要过「退向听闸」（避炮足够划算才退） | 不允许（向听第一） |
| 来历 | 本轮新增（v0.3） | 即 v0.2.x 的老策略，原样保留，兼回归基线 |

**有胡必胡**是两边共同遵守的硬规则，任何风格、任何档位都不会「等大番」。

---

## 4 档案（profile）

字段与含义：

| 字段 | 例 | 含义 |
|---|---|---|
| `id` | `p07` | 稳定标识 |
| `nick` | `张姐` | 显示名，名牌上只有它 |
| `style` | `rational` | 风格模板 key |
| `level` | `normal` | 档位＝算力（easy 5ms / normal 30ms / hard 120ms） |
| `seed` | `1335697171` | 个体种子，决定模板内的具体权重，**永不改** |
| `games` / `wins` / `score` | `12 / 7 / +18` | 战绩：局数 / 净分为正的局数 / 累计净分 |

存放位置：

| 系统 | 路径 |
|---|---|
| Linux / macOS | `$XDG_STATE_HOME/mjpilot/ai_profiles.json`（缺省 `~/.local/state/mjpilot/`） |
| Windows | `%LOCALAPPDATA%\mjpilot\ai_profiles.json` |

- 目录不可写时只提示、不影响开局（内存里造一份池子）。
- 文件损坏会自动备份成 `ai_profiles.json.bak` 并重建。
- 战绩在每局结算后回写；`wins` 的口径是**本局净分为正**（不是「胡过」）。

---

## 5 开局怎么选人

- 默认：从档案池随机抽 3 个**不同**档案，坐南/西/北三家。
- 随机是**按 `--seed` 派生**的：同种子同对手、同决策序列，复盘能对齐。
- 换一局就换人（不同局不同组合），但**抽到谁，谁的打法就不会变**。

```bash
python3 -m mjpilot solo                        # 随机抽三人
python3 -m mjpilot --seed 42 solo              # 固定这一组对手
python3 -m mjpilot --ai-roster solo            # 先看看池子里都有谁（含战绩）
python3 -m mjpilot --ai-show-style solo        # 临时把风格显示在名字后面
python3 -m mjpilot --ai-style rational solo    # 全场只用理性型
python3 -m mjpilot --ai-style random solo      # 每一局现抽模板（不跟档案）
python3 -m mjpilot --ai-level hard solo        # 临时把三家的档位都提到 hard
python3 -m mjpilot --ai-profiles /tmp/p.json solo   # 换一份档案文件
```

日志里能看到具体是谁（风格只进日志，不进名牌）：

```
[单机] 种子 42 · 对手 三妹/小马/大刘 · 风格 mixed · 你是东家 · q 退出
[AI] 座位 1 档案 p11
[AI] 座位 2 档案 p09
[AI] 座位 3 档案 p05
```

---

## 6 加一种新风格

```python
# mjpilot/agents/styles.py 里追加，或在任何初始化代码里调用
from mjpilot.agents.styles import StyleSpec, register_style

register_style(StyleSpec(
    key='blitz', name='闪电型', kind='ev',
    desc='一味求快：多赢权重拉满，几乎不设防',
    params={'w_g': 1.5, 'w_l': 0.5, 'nerve': 0.9, 'tol': 1},
    ranges={'w_g': (1.3, 1.7), 'w_l': (0.4, 0.7), 'nerve': (0.8, 1.0)},
))
```

然后：

1. `profiles.STYLE_CYCLE` 里加上 `'blitz'`（新档案会用到它），或直接
   `python3 -m mjpilot --ai-style blitz solo` 试打；
2. 想让它在档案池里长期存在，把 `STYLE_CYCLE` 改成按轮换；
3. `tests/test_styles.py` 补一条「能造出来 + 动作合法」；
4. `python3 tools/changelog.py add --kind added --area agents ...` 留痕。

`kind='ev'` / `kind='rank'` 是两种现成算子；要加第三种算子（比如 MCTS），在
`RuleAI._dispatch` 里加一条分派，再注册一个新 `kind`。

---

## 7 自测与标定

```bash
# 风格/档案/合法性/可复现（33 例）
python3 -m unittest mjpilot.tests.test_styles -v

# 全量回归
python3 -m mjpilot.tests.run_all

# 200 局自对弈：看理性型相对效率型强多少（每分钟约 450 局）
python3 tools/calibrate_ev.py --games 200 --final-only

# 坐标下降扫参（只输出建议值，不自动改代码）
python3 tools/calibrate_ev.py --games 200 --rounds 1 --only kappa_d,kappa_u
```

标定脚本的判据：`净分/局 − 2·max(0, 流局率−45%)`；座位按种子奇偶交换，抵消庄家偏差。

---

## 8 已知限制（别当成已实现）

- **效率型不吃 EV**：它是刻意保留的老策略与回归基线，没有防守计价。
- **联网托管**：`serve --fill-ai` 补进来的电脑仍是「固定档位 + 效率型」，没接档案池。
- **战绩很简单**：只有局数/胜/净分，没有分段统计、没有衰减、没有持久名次。
- **杠的风险仍粗**：杠分与抢杠风险进了 Bold，但流局退税、杠上炮转移还是粗估。
- **理性型还没赢过效率型**：600 局口径差约 0.57 分/局（三块 200 局分别为 −0.34 / −0.82 / −0.55，
  波动很大，见 design/16 §6.3）；胡牌数约为效率型的 90%，差距在自摸与番的质量。
  下一步该动模型（例如对手番型建模、听口质量的分档），而不是继续扫常数。
