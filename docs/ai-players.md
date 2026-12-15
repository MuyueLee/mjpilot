# 电脑玩家说明（风格 · 档案 · 选人）

> 面向玩家与维护者：单机里那三家电脑是谁、怎么决定打法、档案存在哪、怎么加新风格、怎么自测。
> 策略口径见 [design/16-电脑玩家策略规则.md](../design/16-电脑玩家策略规则.md)；参数真源是代码常量。

---

## 1 一句话

**每台电脑是一个固定的人**：有名字、有风格、有档位、有战绩，档案落盘后长期不变；
单机开局从档案池里随机抽三个人坐在你对面。**名牌上只有昵称，看不到风格。**

---

## 2 十二个预置对手

默认池（首次运行自动生成；单机随机抽三人，一局内不重复）：

| # | 昵称 | 风格 | 档位 | 大致打法 |
|---|---|---|---|---|
| p01 | 老李 | 理性型 | normal | 算期望分；权重偏低时更贴牌效率 |
| p02 | 小陈 | 效率型 | normal | 只管牌效率，能快就快 |
| p03 | 阿强 | 稳健型 | hard | 两个权重都不冒进，但算得细 |
| p04 | 王婶 | 理性型 | normal | 算期望分 |
| p05 | 大刘 | 效率型 | easy | 只看向听（算得最粗） |
| p06 | 二娃 | 稳健型 | normal | 中规中矩，几乎不冒险 |
| p07 | 张姐 | 理性型 | normal | 算期望分（个体权重常偏进攻） |
| p08 | 老周 | 效率型 | hard | 效率 + 听口番 |
| p09 | 小马 | 稳健型 | normal | 中规中矩 |
| p10 | 何叔 | 理性型 | easy | 期望分但算得粗 |
| p11 | 三妹 | 效率型 | normal | 标准效率打法 |
| p12 | 幺鸡 | 稳健型 | normal | 中规中矩 |

同一风格的两台电脑也不完全一样：**档案里的个体种子**会在参数区间里各抖一套权重，
所以老李和张姐不是同一个对手。**老池**（只有理性/效率）会被自动补齐稳健型成员，
已有档案的风格与档位不会改。

---

## 3 三种风格（模板）

风格是**决策算子**，可注册扩展。新池 12 人 = 4 理性 / 4 稳健 / 4 效率：

| 项 | 理性型 `rational` | 稳健型 `steady` | 效率型 `efficiency` |
|---|---|---|---|
| 一句话 | 少输多赢：动作换算成本局期望分 | 两个权重都不冒进（≈0.62），靠牌效率吃饭 | 牌效率贪心：按排序键挑牌 |
| 打分 | `score = w_g·(Gain+Bold) − w_l·(Loss+Penalty)` | 同左，但 `w_g`/`w_l` 锁在 0.55–0.70 | 元组键 `(向听, 进张, 好牌度, 危险, 保留价值)` |
| 个体权重 | `w_g`/`w_l` 0.45–1.70、`nerve` 0.10–1.00 | `w_g`/`w_l` 0.55–0.70、`nerve` 0.45–0.60 | 无参数 |
| 缺门牌 | 由 EV 推出先打（Gain=0 + 花猪代价） | 同左 | 硬优先级：缺门一律先走 |
| 危险牌 | 真进分：`danger × Σ 对手听牌概率 × 2^番 × 早巡系数` | 同左（权重小 → 影响温和） | 只做排序里的一个位次 |
| 听口 | 张数已扣牌河 + 平均胡分期望 | 同左 | 听口张数 + 好牌度 |
| 碰/杠 | 摸牌机会定价 + 杠分 − 抢杠风险 | 同左 | 向听不变差就碰/杠 |
| 为番牺牲向听 | 允许，但要过「退向听闸」 | 允许（权重小，很少真的退） | 不允许（向听第一） |
| 来历 | v0.3 新增 | v0.3.1 新增（复盘中「两项都低、最中庸」那类正式命名） | v0.2.x 老策略，原样保留，兼回归基线 |

**有胡必胡**是三者共同遵守的硬规则，任何风格、任何档位都不会「等大番」。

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
- 老档案池（只有理性/效率两种）会被自动补齐稳健型成员（追加 `p13`…，**已有档案的风格不改**）。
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

## 7 每局自动复盘

单机每局结束后会自动生成一份 Markdown 复盘，放在日志同目录：

```bash
python3 -m mjpilot --log /tmp/game.log solo     # 结束时打印 [复盘] /tmp/game-复盘.md
python3 -m mjpilot --no-replay-report solo      # 关掉自动复盘
```

复盘内容：座位与角色（含档案权重）、逐巡时间线（碰/杠/胡都标出来）、逐人统计、
结算拆解与零和校验、起手/终局手牌与牌河。

也可以对任意旧日志单独生成：

```bash
python3 tools/replay_report.py ~/.local/state/mjpilot/logs/latest.log
python3 tools/replay_report.py game.log --profiles ai_profiles.json -o 复盘.md
```

## 8 自测与标定

```bash
# 风格/档案/合法性/可复现（33 例）
python3 -m unittest mjpilot.tests.test_styles -v

# 复盘生成器（20 例，夹具是 129 上那局的真实日志）
python3 -m unittest mjpilot.tests.test_replay_report -v

# 全量回归
python3 -m mjpilot.tests.run_all

# 200 局自对弈：看理性型相对效率型强多少（每分钟约 450 局）
python3 tools/calibrate_ev.py --games 200 --final-only

# 坐标下降扫参（只输出建议值，不自动改代码）
python3 tools/calibrate_ev.py --games 200 --rounds 1 --only kappa_d,kappa_u
```

标定脚本的判据：`净分/局 − 2·max(0, 流局率−45%)`；座位按种子奇偶交换，抵消庄家偏差。

---

## 9 已知限制（别当成已实现）

- **效率型不吃 EV**：它是刻意保留的老策略与回归基线，没有防守计价。
- **联网托管**：`serve --fill-ai` 补进来的电脑仍是「固定档位 + 效率型」，没接档案池。
- **战绩很简单**：只有局数/胜/净分，没有分段统计、没有衰减、没有持久名次。
- **杠的风险仍粗**：杠分与抢杠风险进了 Bold，但流局退税、杠上炮转移还是粗估。
- **v0.4 起 EV 系与效率型打平**：听口质量分档 + 方向健康度 + 对手模型之后，配对 300 对
  稳健型 vs 效率型 +0.04 ± 0.25、理性型 −0.06 ± 0.25（旧模型是 −0.66 ± 0.24）。单局净分标准差
  4.73 分，600 局均值标准误 ±0.19（design/16 §7）。
  配对比较（同一副牌、足量预算）下，**稳健型 vs 效率型 −0.66 ± 0.24（t≈−2.8，显著）**；
  而理性型 vs 稳健型 −0.08 ± 0.085、且 **85% 的局完全一样**——两种 EV 风格之间几乎没有差别。
- **别用 200 局下结论**：200 局的标准误 ±0.33，之前「稳健型最优 0.12」属于噪声。判优劣请用
  `--paired-with` 配对模式，差距 < 0.3 分/局不要当结论。
- **早巡惩罚的强度不要调大**：`early_k=1.2` 在首块 200 局上看很赚，换种子就退回去（§6.4），
  典型的过拟合。
