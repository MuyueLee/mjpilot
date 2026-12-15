# 对齐 v7 规则的最小改造路线

目标: 把"辅助计算器"改成 v7 的三模块引擎（选叫 / 牌局状态 / 结算），保留可复用的递归框架与前端外壳。

## 0. 复用与丢弃

- 复用: `engine/tiles.py` 的计数容器思路、`shanten.py` 的递归拆解骨架、`analyzer.py` 的危险度/缺门猜测（作为 v7 二期"放炮风险"）。
- 替换: 34 位→27 位编码与花色序；"shanten==-1 即胡"→ 独立 `analyze_hu`。
- 新增: `FixedMeld`、`GameState`、`settle`。

## 1. 第 0 步: 数据层对齐（v7 §6.3）

```
engine/ids.py     # 27 位编码: suit=id//9 (0条 1筒 2万), rank=id%9+1
engine/meld.py    # FixedMeld{type: 碰|打杠|贴杠|暗杠, tile_id, source_player}
engine/hand.py    # Hand27 = 手牌部分 + FixedMeld[]; total = 14 + 杠数
```

- 兼容层: 保留 `123m` 记谱解析，另加 `1ti 2to 1w` 解析器（v7 §2.1）。检测模型的 27 类顺序（万筒条）在 `detection/model.py:34-46` 做一次 id 重映射。
- 验收: 1条=0、1万=18；`Hand27("11p") + 1 碰` 的 `hand_count=11`。

## 2. 第 1 步: 胡牌检测器（v7 §6.1）

`engine/hu.py: analyze_hu(hand_counts, fixed_melds, void_suit) -> HuResult`

调用顺序写死：定缺校验 → 张数 `14-3f` 校验 → 标准型 → 七对/龙七对 → 金钩钓 → 十八罗汉 → 返回牌型集合。
必须修的三处老算法问题：

1. `shanten.py:167-179` 的 `total_sets + total_partial > target + 1` 钳制改成"面子满 4 后搭子位只留 0，除非有将"；或直接按 `8-2m-t-p` 标准式重写。
2. `shanten.py:335-345` 四张记两对、去掉 `has_tiles<7` 早退。
3. `target_mentsu = 4` 改为 `4 - 碰数 - 杠数`（`shanten.py:116`）。

- 验收: 附件 §2.6 三个示例 + 龙七对/双龙七对/金钩钓/十八罗汉 fixture 全绿。

## 3. 第 2 步: 选叫模块（v7 §6.2）

- 听口口径: `remaining = 4 - (visible)`，`visible` 只含 明牌+牌河+已出牌，手牌单独一份（修 `shanten.py:397` 与 `analyzer.py:238`）。
- 排序键: `(total_remaining, kinds, middle_bonus, -void_count)`；去掉 `danger*50` 或挪到二期开关。
- `warnings`: "手牌含定缺花色 x 张，优先打缺"。
- 进听数: 只输出 0/1/≥2；2+ 不搜具体数。

## 4. 第 3 步: 牌局状态（v7 §2.3-2.5, §6.3.3-6.3.5）

`engine/state.py`: `牌河[27]`、`已出牌`、`杠分记录[][]`、`已胡[4]`、`动作/动作牌` 解析。
动作优先级: 胡 > 碰/杠（碰杠互斥）> 下家摸牌；一炮多响按胡者列表并行结算。

## 5. 第 4 步: 结算（v7 §3）

`engine/settle.py`: 胡牌分 `2^min(fan,3) + 自摸1`、杠分三档、退税、杠上炮转移平分、花猪 8 分、查叫（理论最大番封顶3）、诈胡/相公赔在场各家。
顺序固定: 按胡牌顺序 → 花猪 → 查叫(+退税)。

## 6. 第 5 步: 输出与前端

- API 返回改为 v7 §6.5.1 契约：分列张数、`hu_analysis`、`warnings`；前端加"新牌""已碰""已杠""动作"四块，结果区加胡牌分析与听口口径行。
- 文本模板按 §6.5.2。

## 7. 第 6 步: 测试

- 把 `tests/test_engine.py` 的形状断言换成等式断言；新增 fixture 集: 一炮多响、抢贴杠、杠上炮、花猪、查叫、流局最后一张、海底。
- 回归门槛: `analysis/repro_rules_diff.py` 30 项全 PASS。

## 工时粗估

| 阶段 | 内容 | 人日 |
|---|---|---|
| 0 | 27 位编码 + FixedMeld + 双记谱解析 | 1.5 |
| 1 | analyze_hu + 三处算法修复 + 牌型/番/根/封顶 | 3 |
| 2 | 选叫口径与排序 + warnings | 1 |
| 3 | GameState + 动作协议 | 2 |
| 4 | 结算全模块 | 3 |
| 5 | API/前端改造 | 2 |
| 6 | fixture 与回归 | 2 |
