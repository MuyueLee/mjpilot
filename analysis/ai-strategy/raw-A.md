# raw-A：电脑玩家（AI）策略文档的「硬约束层」事实清单

> 仓库：`/home/life/mjpilot`，HEAD `2bea6f7`（v0.2.2，2026-12-15）。
> 只做代码盘点，未改动任何源文件。所有结论带 `file:line` 锚点；标「实测」的条目已在本地用一次性脚本跑过内核验证（脚本未落盘）。
> 本文只覆盖**内核/接口层的硬约束**（合法性、裁决顺序、可见信息、番分公式、测试契约）。AI 的具体策略条目（向听/进张/危险度权重等）见 `raw-B.md`，本文不重复罗列，仅在需要对照时点明落点。
> 行号均为当前 HEAD 值；`state.py` = `mjpilot/core/state.py`，`hu.py` = `mjpilot/core/hu.py`，`score.py` = `mjpilot/core/score.py`，`base.py` = `mjpilot/agents/base.py`，`rule_ai.py` = `mjpilot/agents/rule_ai.py`。

---

## 1. 合法动作枚举表

统一入口与门槛（对所有动作生效）：

- `Game.actions(seat)`（state.py:167-181）是按阶段分派的唯一真源；`apply()` 先取 `actions()`，空 → `E_NOT_YOUR_TURN`，`kind` 不在选项里 → `E_ILLEGAL`（state.py:217-221），`over` 后 → `E_OVER`（state.py:215-216）。
- 已胡 / 已出局座位的 `actions()` 恒为 `[]`（state.py:171-172）。
- `apply()` 返回本次产生的事件切片（state.py:222-229）。

| 动作名 `kind` | 触发条件（内核实际判定） | 参数要求 | 内核校验 / 裁决落点（file:line） |
|---|---|---|---|
| `miss`（定缺） | `phase=='miss'` 且本人 `missing is None` | 必带花色：`suit` 或 `missing`，取值 `0/1/2`，或字符串 `'条/筒/万'`、`'T/G/W'`（取首字母，大小写不敏感） | `actions` state.py:173-174；`_do_miss` state.py:232-245；非法花色 → `E_BAD_SUIT` state.py:238-239；全部定完才切 `phase='play'`、`turn=dealer` state.py:242-245 |
| `discard` | `phase=='play'` 且 `seat==turn` 且手牌非空 | `tile`（牌 id 0..26）或 `index`（按 `hand` 计数口径的地址）；两者都缺 → `E_BAD_TILE` | 选项 state.py:185；执行 `_do_turn` 尾部 state.py:293-321；缺 tile/index → state.py:299；index 越界 → state.py:302；牌不在手 → state.py:305 |
| `kong_an`（暗杠） | 自家回合；`hand[t]==4` 且该牌非本人缺门（`_can_touch`） | `tile` 可省（默认取第一张「4 张且可碰」的牌） | 选项 state.py:188-192；墙空时被剔除 state.py:198-199；执行 state.py:256-266；扣 4 张 + 记杠分 state.py:261-263 + 补牌 state.py:265 |
| `kong_add`（贴杠） | 自家回合；有 `pung` 副露且 `hand[m.tile]>=1` 且非缺门 | `tile` 可省（默认取第一张「有碰且有第 4 张」的牌） | 选项 state.py:193-197；墙空剔除 state.py:198-199；执行 state.py:267-292；**抢杠分支在此前置**：state.py:272-283 |
| `win`（自摸） | 自家回合；`drawn is not None`（刚摸牌/杠后补牌）**或**「庄家起手 14 张、牌河空、无副露」；且 `analyze_hu` 成立 | 无参数（内核用 `self.drawn` 当胡张；带 `tile` 也会被忽略） | 选项 state.py:200-209；执行 state.py:251-255；`_declare_win` state.py:540-593；不成立 → `E_NOT_WIN` state.py:560-561 |
| `win`（点炮） | `phase=='window'` 且本人在 `pending` 中；`analyze_hu(hand, melds, missing, new_tile=tile).ok` | 无参数（可带 `tile`；内核用 `window_tile`） | `_responses` state.py:342-349；`_resolve_window` state.py:386-400 |
| `pung` | 同上窗口；`hand[tile]>=2` 且非缺门 | 无参数 | `_responses` state.py:350-351；`_resolve_window` state.py:401-410（扣 2 张 state.py:407） |
| `kong_direct`（打杠/明杠） | 同上窗口；`hand[tile]>=3` 且**牌墙非空**（`wall_left>0`） | 无参数 | `_responses` state.py:352-353；`_resolve_window` state.py:401-418（扣 3 张 state.py:407；杠分 state.py:412；补牌 state.py:413） |
| `pass` | 响应窗口内 `pending` 的任何座位，选项尾部固定追加 | 无参数 | `_open_window` state.py:367（`o + ['pass']`）；`_do_respond` state.py:373-380 |
| （系统）`expire` | 不是玩家动作：窗口超时后由驱动方消费 | 无 | `expire_window` state.py:509-520（未响应者统一记 `pass`，事件带 `timeout:True`） |

补充口径：

- `actions()` 的自回合选项**顺序**是 `discard` → `kong_an` → `kong_add` → `win`（state.py:185/191/196/208），顺序只影响渲染与 `_first_legal` 兜底，**不构成优先级**；真正的动作优劣全在 AI 侧。
- 缺门不影响「能否打出」，只影响「能否碰/杠/胡」（见 §4）。内核没有「必须先打缺门牌」的强制（state.py:293-307 无缺门校验；测试 test_state.py:99-103 明确钉死）。
- `kong_add` 进入时先算抢杠（state.py:272）；抢杠成立则**本次杠不成立**：不落 `kong_log`、不补牌、副露仍是 `pung`（实测：`melds` 保持 `[('pung', 11)]`、`kong_log == []`）。

---

## 2. 动作优先级 / 冲突裁决

### 2.1 单座位自回合
无优先级竞争：`opts` 里所有项都合法，选哪个由驱动方决定（人类输入 / AI `decide`）；胡、杠都不抢占打牌权（`win` 由 state.py:251-255 处理，`kong_an/kong_add` 由 256-292 处理，`discard` 是默认分支 293-321）。

### 2.2 响应窗口的裁决顺序（state.py:382-420）

1. `_responses` 生成候选：**`win` → `pung` → `kong_direct`**，再统一追加 `pass`（state.py:346-354, 367）。这是「选项生成序」，也是刷给客户端的 `claim_req.options` 顺序（state.py:369-371）。
2. `_open_window` 只把**有合法响应**的座位放进 `pending`（`sorted(cands)`，state.py:357-367）；无人可响应则直接 `_next_turn(from_seat)`（state.py:359-361）。
3. 结算顺序（`_resolve_window`）：
   - **胡优先于一切**：先收 `winners = [s for s,a in acts.items() if a=='win']`（state.py:386）；
   - 一炮多响：`multi_ron` 为假时截断成 `winners[:1]`（state.py:392-393）；为真时每个赢家各记一次 `_declare_win`（state.py:394-395）；
   - 胡后摸牌权给**最后一个胡牌者的逆时针下家**（state.py:397-399，注释指 v7 §2.3.4「不是放炮者的下家」）；
   - 无胡时才看副露：`for kind in ('kong_direct', 'pung')`（state.py:401）——**打杠无条件压过碰**，与响应先后无关（实测：碰家先响应、杠家后响应，最终仍是杠家得牌）；
   - 同一种 kind 有多家时取 `who[0]`（state.py:405-407），即**先响应者得**（`acts` 是 `self.responded` 的插入序，state.py:373-378），**不按座位距离、不按座位号排序**（实测：座位 2 先 `pung`，座位 1 后 `pung`，牌归座位 2）；
   - 都过 → `_next_turn(from_seat)`（state.py:419-420）。

### 2.3 一炮多响的记分与牌河
- 每个赢家各自向放炮者收一份（`_declare_win` 的 `payers=[from_seat]`，state.py:566-567；`score.pay_win` 按人逐一扣分 score.py:96-100）。实测：两家平胡胡同一张 4 筒 → `delta = {放炮者: -2, 赢家1: +1, 赢家2: +1}`。
- 实体牌只从扁平牌河摘一张：`_take_from_river` 首见打标记并删除，后续同张只把赢家并进同一标记（state.py:429-463，注释 435-437）；巡行里留下 `(seat, tile, '胡', [赢家…])` 四元组（state.py:447-453）。

### 2.4 抢杠（`_robbers` state.py:324-340）
- **只有 `kong_add` 会开抢**（state.py:272-273）；`kong_an`、`kong_direct` 路径没有抢杠分支（对照 rules_v7.md:431「仅贴杠」）。
- 候选：所有 `alive()`（即非 out）且非本人、未胡、非缺门（`_can_touch`，state.py:331）、`analyze_hu(..., new_tile=tile).ok`（state.py:333-337）。
- 多家可抢时：`multi_ron` 关 → 取最小座位（state.py:340）；开 → 全抢（同一张牌按一炮多响处理）。
- 成立后：抢杠胡 +1 番由 `_rob_kong_seat` 标记注入（state.py:555-557 + hu.py:299-300），原杠收入不存在（没记 `kong_log`）；摸牌权给最后一个抢胡者的下家（state.py:280-283）。实测：座位 0 贴杠 3 筒被座位 1 抢，`kong_log==[]`、`melds[0]` 仍 `pung`、赢家 `types=['平胡','抢杠胡']`、`fan=1`、`payers=[0]`。

### 2.5 血战到底：已胡者停手但仍参与收付
- 停手：`actions()` 返回 `[]`（state.py:171-172）；`_next_turn` 跳过已胡座位（state.py:473-476）；`_responses` / `_robbers` 排除已胡（state.py:328, 344）；`_open_window` 的候选也不含已胡（经 `_responses`）。
- 自摸收钱只向「此刻尚未胡」的座位（state.py:563-565）；杠分只向未胡者收（state.py:607-608）。
- **但花猪赔付对象含已胡者**：`Game.settle` 把 4 个座位全传给 `score.settle` 的 `players`（state.py:731-733），`settle_pig` 的收款方是「所有非花猪座位」（score.py:133-148，注释 135）。
- 结束条件 `_check_end`（state.py:595-604）：`len(won) >= seat_count-1`（三家胡）或 `force` 或牌墙空 → `over`；`reason` 只在「未胡或不足三家」时记 `'liuju'`，否则 `'san_jia'`（state.py:602）。

---

## 3. `Game.view()` 字段清单（AI 实际能读到的）

`view(seat, reveal=False)` 的返回值（state.py:628-677），实测 17 个顶层键：

| 键 | 含义 | 来源 | 公开性 |
|---|---|---|---|
| `room` | 房间号，缺省 `'LOCAL'` | state.py:650 | 公开 |
| `round` | 局数。**恒为 1**（`self.round=1` 后从未自增，state.py:82） | state.py:651 | 公开（但无语义） |
| `turn` | 当前行牌座位 | state.py:652 | 公开 |
| `phase` | `deal/miss/play/window/over/settled` | state.py:653 | 公开 |
| `wall_left` | 牌墙剩余张数（只给数量，不给内容） | state.py:654 | 公开 |
| `your_turn` | `turn==seat and not over` | state.py:655 | 视角相关 |
| `river` | 扁平牌河（**只含仍留在场上的牌**，被碰/杠/胡摘走的不在内） | state.py:656 | 公开（丢失归属） |
| `river_rows` | 每巡一行：`[(seat, tile, tag[, by])]`，`tag ∈ {'', '碰', '杠', '胡'}`，`by` 为碰杠者座位/胡牌赢家（int 或 list） | state.py:657, 459, 452 | 公开，且**带回归属**，是 AI 唯一可用的「谁打过什么」 |
| `cur_round` | `max(1, len(river_rows))`（最后一个巡行号） | state.py:658 | 公开 |
| `cur_row` | 最后一个巡行（0/1 行的 list） | state.py:659 | 公开 |
| `players[]` | 四家公开面板（见下） | state.py:632-648 | 公开 |
| `actions` | `actions(seat)`，本座位当前合法动作名 | state.py:661 | 视角相关 |
| `me` | 自己面板（见下） | state.py:662-671 | 私有 |
| `pending` | 尚未响应的座位列表 | state.py:672 | **半公开泄漏**：直接暴露「谁还有碰/杠/胡可打」 |
| `window_tile` | 窗口里待响应的那张弃牌；无窗口为 `None` | state.py:673 | 公开 |
| `window_left` | 倒计时整秒（由 `window_deadline` 换算，state.py:674-675） | state.py:674-675 | 公开；无窗口为 `None` |
| `drawn` | **当前行牌者刚摸到的那张牌 id** | state.py:676 | **隐藏信息泄漏**：真实麻将该牌在打出前不可见 |

`players[i]` 的键（state.py:633-648）：`seat`、`nick`、`hand_count`、`meld_count`、`kong_count`、`missing`、`won`、`win_tile`、`win_from`、`hosted`、`melds[{kind,kind_cn,tile,from}]`，**外加 `hand`（牌 id 列表）仅在 `reveal=True` 或本局 `over` 时出现**（state.py:646-647）。

`me` 的键（state.py:662-671）：`seat`、`hand`（27 位计数数组，**不是 id 列表**——`base.hand_counts()` 两种形态都吃，见 base.py:129-140）、`hand_count`、`meld_count`、`missing`、`residue`（自己缺门残留张数，state.py:66-70）、`melds[{kind,kind_cn,tile}]`。

被剥离 / 根本不产出的：

- 对手手牌：`players[*]['hand']` 键不存在（除非 `reveal`/`over`）；`base.public_view()` 再删一次做二次保险（base.py:77-95）。
- 对手缺门残留：`residue` 只在 `me` 下（测试钉死：test_state.py:65-72）。
- 牌墙内容（`wall`）与洗牌序：完全不出现，只有 `wall_left`。
- **`window_from`**：待响应弃牌的来源座位**不在 view 里**（内核有 `self.window_from`，state.py:98/364，但没导出）——AI 只能靠 `river_rows` 末项的 `seat` 反推。
- `discard_counts`、`kong_log`、`win_log`、`events`、各家 `draws`、`kong_draw`、`last_draw_was_end`、`out`：均不导出。
- 自有额外接口 `snapshot(seat)` 只在 view 上补 `hand`（state.py:679-682）；在线服务端 `_view/_send_snap` 也走 `view()`，再叠一层协议层 `trim()`（server.py:89-120, 883-896）——`trim` 的 `SECRET_KEYS` 只含 `seed/rng/wall/wall_order/deck/void_left/shuffle`（server.py:43-44），**`drawn` 不在其中，所以联网快照同样把当前摸牌者的牌面发给所有人**。

---

## 4. 定缺：动作下发与缺门限制的代码落点

### 4.1 下发
1. 构造即 `phase='miss'`（state.py:110-111），`actions()` 对每个 `missing is None` 的座位返回 `['miss']`（state.py:173-174），随后 `view['actions']` 带出去（state.py:661）。
2. **定缺顺序自由**：任意未定缺座位都能先定，不校验座位顺序；四家都定完才 `phase='play'`、`turn=dealer`（state.py:242-245）。
3. 参数校验在 `_do_miss`（state.py:232-240）：`suit` 优先、回落 `missing` 键；字符串取首字母映射（state.py:236-237）；非 `0/1/2` → `E_BAD_SUIT`。
4. 驱动侧三种落法：
   - 人类 CLI：`solo.py:255-271` 单独拦 `phase=='miss'`，接受 `t/g/w` 或中文，直接 `apply`；
   - AI：`decide → _first_legal`，因为 `ACTION_KINDS` 里没有 `miss`（base.py:42-44），走 `kinds[0]` 分支补 `suit`，取**手牌张数最少的一门**（rule_ai.py:371-387）。实测：`suit = min(range(3), key=花色张数)`，平票取花色索引小者；
   - 服务端托管：同上，`_drive_hosted` 用 `game.actions()` 非空即 `decide`（server.py:542-556）。

### 4.2 缺门限制（三层）
1. **能不能碰/杠**：`_can_touch(seat, tile)`（state.py:162-164，`tile//9 != missing`）——被 `_self_options` 的 `kong_an`（state.py:190）、`kong_add`（state.py:195）、`_responses` 的 `pung/kong_direct/win`（state.py:344）、`_robbers`（state.py:331）共同调用。因此缺门牌**拿不到任何副露/胡选项**（不是靠 AI 自觉）。
2. **能不能胡**：`hu.void_check`（hu.py:139-147）同时校验「手牌无缺门花色」和「固定搭无缺门花色」，在 `analyze_hu` 入口第一时间执行（hu.py:283，顺序：定缺 → 张数）；`waiting()` 也先 `suit(t)==void` 过滤听口（hu.py:486-488）。
3. **花猪判罚**：`Game.pigs()` 只在流局成立时产出「未胡且 `residue()>0`」的座位（state.py:690-694，`residue` 见 state.py:66-70）；`settle()` 把 `pigs` 传下去（state.py:727-728），`settle_pig` 按 `pig_points`（默认 8）向每个非花猪座位收（score.py:133-148），并原路退还该家杠分（score.py:313-315）。

旁注（口径，不是判罚）：出牌层**不强制**先打缺门牌（state.py:293-307 无缺门校验；test_state.py:99-103 钉死「缺门牌允许暂留」）；若外部构造出含缺门的副露，只会在胡牌时被 `void_check` 以「固定搭含定缺花色」拒绝（hu.py:145-146）。

---

## 5. 番 / 根 / 封顶 / 杠分 / 流局结算

### 5.1 规则参数（`rules.yaml` 默认值 = `Rules` dataclass 默认值，rules.yaml:1-12 / rules.py:5-16）

| 键 | 默认 | 用途锚点 |
|---|---|---|
| `cap_fan` | 3 | `score.pay_win` score.py:93；`settle_check_call` score.py:153；`settle` score.py:247 |
| `pig_points` | 8 | `settle_pig` score.py:140 |
| `multi_ron` | true | 一炮多响 state.py:392；抢杠多家 state.py:340 |
| `check_call` | true | 流局查叫开关 score.py:317 |
| `rob_kong` | true | **仅存参数，内核抢杠路径不读它**（state.py:272 无条件开抢） |
| `kong_add` | 1 | 贴杠每家分 score.py:124；state.py:614 |
| `kong_an` | 2 | 暗杠每家分 score.py:122；state.py:616 |
| `kong_direct` | 2 | 打杠者分数 score.py:120；state.py:611 |
| `selfdraw_bonus` | 1 | 自摸加分 score.py:94 |
| `exchange_three` | false | **无任何实现代码**（仅 rules.py:15 / rules.yaml:12 定义） |
| `seat_count` | 4 | 发牌/座位循环 state.py:126-136, 473 |

另有硬编码常量：`hu.CAP_FAN = 3`（hu.py:37）、`Game.window_seconds = 8.0`（state.py:100）。

### 5.2 番与根（hu.py）
- 牌型底番 `PATTERN_FAN`（hu.py:43-55）：平胡 0、大对子 1、清一色 2、清大对 3、七对 2、清七对 3、龙七对 3、清龙七对 3、十八罗汉 3、天胡 3、地胡 3。
- 加番：金钩钓 `GOLD_HOOK_FAN=1`（hu.py:58，命中条件 `f==4 且 total==2 且有一对`，hu.py:216-221）；`ADDON_FLAGS = {杠上开花, 海底捞月, 海底炮}` 各 +1（hu.py:80-83, 298）；`抢杠胡` +1（hu.py:299-300）。
- 根：`_roots = 杠数 + 手牌中未杠四张 + 「已碰且手里还有第 4 张」`（hu.py:253-258）；`NO_ROOT = {七对, 清七对, 龙七对, 清龙七对, 十八罗汉}` 不吃根（hu.py:77-78, 302-306）。
- 总番：`fan = 底番 + 加番项 + (金钩钓?1:0) + (非 NO_ROOT ? 根数 : 0)`（hu.py:302-306）。
- 选型：只比**底番 + 金钩**，不看根；同底番按 `ORDER`（hu.py:61-74, 308-319）。
- 封顶：`capped = min(fan, hu.CAP_FAN)`（hu.py:331）——**注意它读的是模块常量 3，不读 `rules.cap_fan`**（见 §7）。
- 番数分：`2 ** min(fan, rules.cap_fan) + (自摸 ? rules.selfdraw_bonus : 0)`（score.py:93-94）。
- 天胡/地胡判定：`_first_turn_bonus`（state.py:523-538），要求自摸、全桌无任何副露，天胡 `draws==0 且牌河空`，地胡 `draws==1 且 len(river)<=1`。
- 海底/杠上开花：`last_draw_was_end`（state.py:491/506）→ 自摸加 `海底捞月`（549-550）；`kong_draw`（state.py:505）→ `杠上开花`（547-548）；点炮时看**放炮者**的 `last_draw_was_end` → `海底炮`（552-554）。

### 5.3 杠分（即时记账 + 终局汇总）
- 记录点：`_kong_score`（state.py:607-625）——`kong_direct` 只向点杠者收 `kong_direct` 分（609-611），`kong_add`/`kong_an` 向「alive 且未胡」的每家收（608, 612-617）；同时把座位记入 `_pending_kong`（623）供「杠上炮」识别。
- 汇总：`score._normalize_kong/_record_delta`（score.py:348-389）按记录回放；`pay_kong` 是纯函数版本（score.py:104-130）。
- 杠上炮转移：`_declare_win` 里若「这张是杠后打的且放炮者在 `_pending_kong`」→ 把该条 `kong_log` 标记 `transfer=True`（state.py:580-586）；`score.transfer_kong` 把该杠收入从开杠者转给胡牌者，多赢家平分、余数给前面的（score.py:188-216）。
- 退杠：`refund_kong` 对「花猪 / 无叫者」原路退还其自开杠收入，**已转移的不退**（score.py:166-185, 171）。

### 5.4 流局、花猪、查叫
- 流局判定：`is_liuju = over and len(win_log) < seat_count-1`（state.py:686-688）。
- 牌墙枯竭即结束：`_draw_for` 在墙空时 `_check_end(force=True)`（state.py:481-483）；`_supplement` 同理（state.py:496-498）；`_next_turn` 先 `_check_end` 再摸牌（state.py:470-471）。因此**最后一张牌可以碰/胡、不能再杠**（`_responses` 要 `wall_left>0`，state.py:352；`_self_options` 墙空剔除杠，state.py:198-199）。
- 花猪：`pigs()`（state.py:690-694）→ `settle_pig` 每人固定 `pig_points=8`（score.py:133-148）+ 退杠分（score.py:313-315）。**只在流局时判**。
- 查叫：`max_theory_fan`（state.py:696-708）用 `waiting()` 枚举听口、再 `analyze_hu` 取最大 `capped`；`check_call` 返回 `(听牌者→理论最大番, 无叫者)`，排除已胡与花猪（state.py:710-723）；`settle_check_call` 让每个无叫者向每个听牌者赔 `2 ** min(fan, cap_fan)`（score.py:151-163），并退无叫者的杠分（score.py:323）。
- 汇总顺序（`score.settle`，score.py:231-332）：杠分入账 → 杠上炮转移 → 按胡牌顺序收胡牌分（自摸只向「此刻未胡」收，score.py:299-311）→ 花猪赔付+退杠 → 查叫赔付+退杠 → 诈胡/相公。返回值恒零和（`validate_zero_sum` score.py:411-418；test_state.py:233-247 自对弈校验）。

### 5.5 策略算期望分需要的口径
- 一次胡牌收益（对单个付款人）：`2 ** min(实际番, cap_fan) + 自摸?1:0`；自摸收 3 份（血战后期更少，取决于已胡数），点炮收 1 份（放炮者）。实测天胡：`2^3 + 1 = 9`/家 → `{胡者:+27, 其余各 -9}`。
- 杠的即时收益：暗杠 `2×未胡家数`、贴杠 `1×未胡家数`、打杠 `2×1`；杠上炮会整笔转移。
- 流局风险：无叫者可能向**每个**听牌者赔 `2^min(番,3)`（若三家听牌，就是三笔）；花猪额外 8×非花猪数 + 退杠。

---

## 6. 已被测试钉死的 AI 行为断言

> 三个文件共 93 个用例全绿（`python3 -m unittest mjpilot.tests.test_agents mjpilot.tests.test_ai_claims mjpilot.tests.test_state` → `Ran 93 tests, OK (skipped=1)`）。下表只列**与 AI 策略直接相关**的断言。

### 6.1 `mjpilot/tests/test_agents.py`

| 测试 | 断言内容 | 锚点 |
|---|---|---|
| `test_agent_protocol_matches_rule_ai` | `make_agent('easy')` 满足 `Agent` 协议 | 135-137 |
| `test_make_agent_returns_rule_ai_per_level` | 三档都返回 `RuleAI` 且 `.level` 一致 | 138-143 |
| `test_rule_ai_default_level_is_normal` | 默认档 `normal` | 145-147 |
| `test_level_alias_and_invalid` | `困难→hard`、` 简单 →easy`、未知档 `ValueError` | 149-153 |
| `test_budget_table_matches_design` | 预算表 0.005 / 0.030 / 0.120 且递增 | 155-160 |
| `test_public_view_strips_opponent_hand` | `public_view` 保留 `me.hand`、删掉对手 `hand` | 162-168 |
| `test_hand_counts_accepts_counts_and_id_list` | counts 与 id list 两种 `me.hand` 都归一 | 170-173 |
| `test_all_levels_return_legal_discard` | 三档都返回 `discard` 且牌在手 | 180-187 |
| `test_discard_index_uses_counts_address` | counts 形态下 `index == tile` | 189-193 |
| `test_discard_index_uses_list_position_for_id_hand` | id list 形态下 `index` 是列表下标 | 195-198 |
| `test_discard_pos_is_position_in_sorted_hand` | `pos` = 升序手牌里的第几张 | 200-208 |
| `test_hand_index_helper_matches_both_forms` | `hand_index` 两形态正确 | 210-214 |
| `test_action_kind_is_always_in_actions`（20 手随机牌×3 档） | 返回 kind 必在 `view['actions']`，牌必在手 | 216-225 |
| `test_actions_accept_dict_form` / `test_actions_fall_back_to_options_field` | `actions` 支持 dict 形式与 `options` 别名 | 239-248 |
| `test_unknown_action_kind_still_returns_legal_kind` | 定缺类动作原样返回并补 `suit`＝最少的一门（用例写 `miss_req`，实际内核发 `miss`） | 250-255 |
| `test_empty_view_returns_pass` / `test_view_without_hand_returns_pass` | 空 view / 无手牌 → `pass` | 257-262 |
| `test_void_tiles_discarded_first_all_levels` | **三档都把缺门牌排在最前** | 267-273 |
| `test_void_pair_still_first` | 缺门对子也先打 | 275-278 |
| `test_easy_random_perturbation_keeps_void_priority` | easy 10% 扰动不能破坏缺门优先 | 280-284 |
| `test_void_card_has_zero_danger` | `danger(缺门牌)==0.0` | 286-288 |
| `test_win_takes_priority_over_claim_and_discard` | `actions` 含 `win` 就必胡，且带 `tile` | 293-301 |
| `test_win_from_minimal_visible_view` | 最小 view（只有 `me.hand`+`actions`）也要胡 | 303-308 |
| `test_opponent_hand_is_never_touched` | 对手 `hand` 换成「一读就炸」的哨兵，仍能决策 | 337-344 |
| `test_opponent_hand_does_not_change_decision` | 假造对手手牌不改变决策 | 346-358 |
| `test_random_branch_can_pick_non_best_tile` / `test_no_perturbation_above_threshold` | easy：`rng<0.1` 时可能不选最优（用例：非 9 筒）；`rng≥0.1` 恒选 9 筒 | 376-388 |
| `test_perturbation_rate_is_ten_percent` | **只断言「同一 rng 对象被复用 200 次」**，没有验证 10% 比例 | 390-397 |
| `test_rng_defaults_are_independent` | 两个 easy agent 默认 rng 互不相同 | 399-401 |
| `test_pung_accepted_when_shanten_improves` | 碰后向听不变差 → 碰，且 `tile` 带上 | 406-413 |
| `test_pung_rejected_when_it_breaks_seven_pairs` | 破坏七对听牌 → `pass` | 415-421 |
| `test_claim_without_known_tile_passes` / `test_pending_seat_list_is_not_read_as_tile` | 拿不到待响应牌（或只有 `pending` 座位表）→ `pass`，不猜牌 | 423-426, 442-446 |
| `test_own_last_discard_is_not_a_claim_target` / `test_opponent_last_discard_is_claim_target` | `last_discard.seat==自己` → 过；对手 → 可碰 | 428-440 |
| `test_kong_an_accepted_when_not_worse` / `test_kong_rejected_when_it_breaks_seven_pairs` | 暗杠按向听「不变差」裁决；破坏七对则不杠 | 448-461 |
| `test_generic_kong_maps_to_concrete_kind` / `test_generic_kong_without_four_copies_passes` | `kong` 合并写法映射成具体杠种；凑不出 4 张 → `pass` | 463-470 |
| `test_normal_prefers_more_waits` / `test_hard_prefers_higher_fan_wait` / `test_easy_ignores_waits_and_fan` | normal 选听口多的 5 万；hard 选番高的 9 万；easy 不看听口/番 | 514-525 |
| `test_waiting_called_with_thirteen_tile_form` | 调 `waiting()` 时手牌必须是 `13-3f` 张 | 508-512 |
| `test_decide_returns_within_budget` | 三档都不超自身预算且 `over_budget==0` | 532-543 |
| `test_zero_budget_falls_back_to_simplest_rule` | 预算 0 → 回落，缺门仍最优先 | 545-551 |
| `test_over_budget_on_slow_hu_stub_still_returns_legal` / `test_hu_errors_are_counted_not_raised` | 内核慢/抛错只计数不掀桌，仍给合法动作 | 553-578 |
| `test_fresh_tile_is_more_dangerous_than_seen_one` / `test_suji_lowers_danger` / `test_opponent_void_suit_is_safe` / `test_threat_factor_grows_with_melds` | 生张 > 已见牌；筋牌降权；对手缺门花色危险度 0；威胁随副露增长 | 583-606 |
| `test_quality_reports_winning_hand_as_minus_one` / `test_quality_positive_for_junk` | 向听辅助函数口径 | 611-617 |

### 6.2 `mjpilot/tests/test_ai_claims.py`（真实内核联调，非桩）

| 测试 | 断言内容 | 锚点 |
|---|---|---|
| `test_window_tile_is_read` | `claim_tile` 必须认 `window_tile` | 19-22 |
| `test_missing_fields_return_none` / `test_legacy_keys_still_work` | 缺字段返回 `None`；仍兼容 `claim/last_discard/last/discard` | 24-29 |
| `test_ai_pongs_when_able` | 12 个种子实跑：可碰机会 > 0 且**真的碰过**（防回归「永远碰不到牌」） | 51-59 |
| `test_all_kong_kinds_occur` | 40 局内 `pung/kong_direct/kong_an/kong_add` 四种副露都要出现 | 61-72 |
| `test_liuju_rate_reasonable` | 40 局 normal 自对弈流局率 < 50% | 74-81 |

### 6.3 `mjpilot/tests/test_state.py`（内核契约，AI 必须遵守的那些）

| 测试 | 断言内容 | 锚点 |
|---|---|---|
| `test_deal_counts` / `test_dealer_rotates` / `test_deterministic` | 发牌 14/13/13/13、牌墙 55、总 108；庄家轮转；同种子可复现 | 27-42 |
| `test_miss_required` / `test_miss_all_then_play` / `test_bad_suit` | 未定缺时 `actions==['miss']`；四家定完才进 play 且 `turn=0`；`suit=9` 报 `Err` | 46-63 |
| `test_miss_is_public_but_residue_hidden` | `missing` 对他人公开，`residue` 只有自己（对应 §3） | 65-72 |
| `test_only_turn_seat_acts` / `test_discard_moves_tile_to_river` / `test_discard_not_in_hand` | 非本人回合 `actions==[]`；出牌进牌河；打不在手里的牌报错 | 76-97 |
| `test_void_tile_not_required_first` | **缺门牌允许暂留**，不强制先打 | 99-103 |
| `test_window_opens_for_responders_only` | `pending` 里每家的选项必含 `pung/kong_direct/win/pass` 之一 | 114-120 |
| `test_window_blocks_next_draw_until_closed` | 窗口未关不摸牌 | 122-131 |
| `test_responder_cannot_act_twice` | 同一家响应后 `actions==[]` | 133-140 |
| `test_pung_takes_tile_and_player_discards` | 碰后行牌权归碰家 | 142-149 |
| `test_self_draw_win_removes_player` / `test_blood_battle_continues_after_one_win` / `test_three_wins_ends` | 自摸入 `win_log`；一家胡不结束；三家胡才结束 | 153-188 |
| `test_an_kong_then_supplement` / `test_last_tile_cannot_kong` / `test_kong_scores_recorded` | 暗杠扣 4 张并从墙尾补 1；墙空不能杠；杠分记录 3 家付款 | 192-212 |
| `test_view_hides_others_hand` / `test_totals_follow_formula` | 他人无 `hand`；`手牌+副露 == 14+kong-(非当前)1` | 216-229 |
| `test_zero_sum` | 4 个 normal AI 自对弈到终局，`settle()` 求和为 0 | 233-247 |
| `test_deadline_set_when_window_opens` / `test_expire_passes_all_pending` / `test_expire_is_noop_without_window` | 开窗即设 deadline 且 view 有 `window_left`；超时全按过；无窗口时 noop | 266-285 |
| `test_no_window_means_none` | 无窗口 `view['window_left'] is None` | 289-291 |

相邻但不属于上述三文件的 AI 契约（只列位置，供交叉引用）：`test_net_fill.py:55-60`（一人 + 三家补位 AI 必须跑完并零和结算）、`test_after_win.py:69-83`（已胡者不再出牌且牌局继续）。

---

## 7. 盘点发现的「代码 vs 文档」不一致与空档

### 7.1 计分口径不一致（会直接影响策略期望分）

1. **天胡被多收 1 分自摸**。`_declare_win(..., selfdraw=True)`（state.py:252）→ `pay_win` 加 `selfdraw_bonus`（score.py:94）。`rules_v7.md:420` 明确「天胡按自摸支付方式收取番数分，**但不加自摸 1 分**」。实测：天胡 `delta = {胡者:+27, 三家各 -9}`（9 = 2³+1）。地胡（rules_v7.md:421「可收自摸 1 分」）则与代码一致。
2. **封顶值三处实现，`rules.cap_fan` 传不进内核**。`hu.CAP_FAN = 3` 是模块常量（hu.py:37），`analyze_hu` 用它算 `r.capped`（hu.py:331），`analyze_hu` 的签名里没有 rules；`rules.cap_fan` 只在结算侧生效（score.py:93/153/247）。`rule_ai._fan_ev` 又把番硬夹到 `min(3, …)`（rule_ai.py:615）。→ 改 `rules.yaml` 的 `cap_fan`，AI 的番估计与 `win_log['fan']`（state.py:588 存的是 `r.capped`）都不会跟着变。
3. **花猪分与封顶无联动**。`pig_points=8` 是独立绝对值（rules.yaml:3 / score.py:140），注释写「2³=8 固定三番封顶」（rules_v7.md:45）；若 `cap_fan` 改 4，花猪仍赔 8。
4. **`rules.rob_kong` 未被读取**。抢杠路径无条件开抢（state.py:272-283），开关只存在于 rules.py:10 / rules.yaml:8。
5. **牌型说明冗余**：`analyze_hu` 在加牌型标记时，`平胡` 的剔除（hu.py:247-249）发生在 flag 牌型（天胡/地胡，hu.py:291-293）**之前**，所以天胡/地胡会同时输出 `['天胡','平胡']`（实测确认）。结算屏会显示两个牌型。

### 7.2 已实测确认的逻辑缺陷

6. **「杠上炮」状态泄漏 → 杠分被错误转移**。`_pending_kong[seat]` 只在 `_next_turn(from_seat)` 里弹出（state.py:467），而**碰/杠分支（state.py:414-418）不清理它**；`_discard_from_kong` 也只在 `_next_turn` 置空（state.py:468）。因此：甲暗杠 → 甲打出 X 被乙碰 → 甲下一轮再打出的 Y 被丙胡时，`_discard_from_kong == 甲` 且 `甲 in _pending_kong` 仍成立（state.py:311, 581），`transfer=True` 被错标，旧杠收入转给丙。实测复现：`kong_log = [{'kind':'kong_an','actor':0,'payers':{1:2,2:2,3:2},'transfer':True}]`，而 Y 并非杠后打出的牌。这与 rules_v7.md:439「杠上炮＝杠后补牌随后打出的那张」不符。
7. **响应窗口的同级竞争不按座位序**。同 kind 多家竞争取「先响应者」（state.py:405-407），一炮多响的 `winners` 顺序同样是响应顺序（state.py:386），而 `pending` 是按座位排序（state.py:365）。用户体验上会出现「谁点得快谁得」；rules_v7.md 未定义此裁决 → 属规范空档。
8. **抢杠多家共用 `multi_ron`**（state.py:340），没有独立开关；一炮多响关掉时抢杠也只认最小座位。

### 7.3 可见性 / 信息口径问题

9. **`view['drawn']` 泄漏当前行牌者的摸牌**（state.py:676）。真实麻将该牌在打出前不可见；`rule_ai` 当前没有读它（grep 确认），但接口层没剥。联网侧同样漏：协议层 `trim` 的 `SECRET_KEYS` 不含 `drawn`（server.py:43-44, 89-120），`snap['game']['drawn']` 会发给所有客户端。
10. **`view['pending']` 泄漏「谁还有碰/杠/胡」**（state.py:672）。这等价于告知 AI 其他家的手牌主张，`base.claim_tile` 刻意不读 `pending`（base.py:339-341，测试 test_agents.py:442-446 钉死），但字段本身在内核 view 里。
11. **`window_from` 没有导出**（内核有 state.py:98/364，view 无）。AI 想知道「这张是谁打的」只能从 `river_rows` 末项反推；`base.player_river/river_attributed` 都是围绕这个缺口写的兜底（base.py:262-297）。
12. **`base.PUBLIC_PLAYER_KEYS` 是死常量**（base.py:36-39）：定义了「只允许 AI 读的对手公开字段」，但没有任何读取函数或断言使用它；实际保护只靠 `public_view` 删 `hand`（base.py:77-95）。
13. **`base.ACTION_KINDS` 缺 `miss`**（base.py:42-44），而定缺是内核真实动作名（state.py:21, 173-174）。`_first_legal` 靠 `kinds[0]` 分支兜住（rule_ai.py:380-387），测试却用设计文档里的 `miss_req` 名字（test_agents.py:252）→ 测试名与内核动作名不同源。

### 7.4 文档写了、代码没实现的空档（design 与代码脱节）

14. `design/05-AI.md:27-29`「可选 MCTS，`--mcts-budget 300`」——全仓无 mcts 代码、无该参数（app.py:31-66 的参数表里没有）。
15. `design/05-AI.md:37-39`「LLM 嘴替，`--llm`」——无实现、无参数。
16. `design/05-AI.md:43-45`「hard 放 executor」「4 个 AI 同局限制并发 2」「`--headless` 自对弈」——都未实现：单机在 `while` 循环里同步 `decide`（solo.py:285-286），服务端在事件循环里同步 `decide`（server.py:552-553），无 executor、无并发闸、无 headless 参数。
17. `design/05-AI.md:31-34`「人类回来按任意键收回托管」——未实现；联网用一次性 token 续座（server.py:412-435，`RESUME_TTL=60`，server.py:35），无 `/托管` 命令。
18. `design/13-双模式驱动.md`：`Driver/LocalDriver/ServerDriver`（:8-14）、`await driver.ask(...)`（:24）、`ReplayDriver`（:41）、本地预测（:35）——仓内无对应类（只有 base.py:49 的注释提到名字）；`replay.py` 是事件流打印，`--speed` 参数未接进 CLI（app.py:65-66 只注册 `game_id`）。
19. `design/13-双模式驱动.md:31`「AI 抖动的随机来自 `game.rng`（种子 + 步号）」——未实现：`RuleAI.__init__` 默认 `random.Random()` 无种子（rule_ai.py:316），单机/服务端建 agent 都不传 rng（solo.py:234, server.py:574）；test_agents.py:399-401 反而钉死了「两个 easy agent 的 rng 各自独立」。→ easy 档不可复现，与「同种子可复现」冲突。
20. `rules.py:15` / `rules.yaml:12` 的 `exchange_three`（换三张）——无任何实现代码，`raw-B.md` 里「换三张」条目在 `rule_ai` 也无入口。
21. **诈胡 / 相公**：`score.settle` 支持 `false_win`/`wrong_count` 参数并已实现赔付（score.py:231-256, 325-330），但 `Game.settle` 从不传（state.py:729-734），内核也没有任何「诈胡/相公」的判定或动作入口 → 参数是死代码。rules_v7.md:467-470 写明「仅线下实体游戏发生」，算设计取舍，但 score 侧能力目前无法触达。
22. **`Player.out` 从不置 `True`**（state.py:45；全仓无赋值），`alive()`/`current_round()`/`_check_end` 里的 `out` 分支都是死分支；`Player.hosted` 也不由 `Game` 维护（state.py:44，view 里恒 `False`，state.py:643），单机靠 `solo.build_view` 用「非自己即托管」覆盖（solo.py:97），服务端快照则是 `False`。
23. **`Game.round` 恒为 1**（state.py:82, 651）；多局复用同一 `Game` 的场景（`again`）在服务端是重建 `Game`（server.py:448-462），所以字段没有真实语义。
24. **`Game.window_seconds = 8.0` 硬编码**（state.py:100），不在 `Rules` 里，`rules.yaml` 无法配置响应窗口时限；单机模式从不消费 `expire_window`（solo.py 主循环没有超时分支，state.py:509 的超时只被服务端 `_window_timeout` server.py:577-600 和测试调用）。

### 7.5 测试自身的空档

25. `test_perturbation_rate_is_ten_percent`（test_agents.py:390-397）**名不符实**：循环里只断言 `agent.rng is rng` 200 次，完全没有统计扰动频率；「10% 扰动」目前没有任何测试真正锁定。
26. `test_state.py` 的 `TestWindowTimeout`（:254-285）与 `TestWindowLeftInView`（:288-291）定义在 `if __name__ == '__main__'` 块（:250-251）**之后**：直接 `python3 mjpilot/tests/test_state.py` 只跑 24 个用例（实测），用 `-m unittest`/`run_all.py` 才是 28 个。→ 超时与 `window_left` 的契约在「按文件直跑」的场景下不被覆盖。
27. `test_ai_claims.py` 的流局率断言（:74-81）用 40 局阈值 50%，而 `test_agents.py` 的预算是**真实墙钟**（:532-543）：机器慢时 `over_budget` 断言可能抖动（当前环境未复现）。

### 7.6 未确认项

- 「定缺必须按座位顺序」是否存在外部约束（服务端/客户端强制）：内核**不强制**（state.py:173-174, 242-245），其他层未找到相关校验 → 未确认。
- `doc/rules_v7.md` 与 `design/14-v7规则用例` 是否还列举了本文未覆盖的边界（如「杠上炮 + 一炮多响 + 查叫」的组合口径）：本轮只精读了三章摘要与 §1/§3 相关条目，组合口径**未确认**。
- 服务端 `trim` 对 `river_rows` 四元组（含 list）的裁剪行为细分：只确认 `river`/明牌原样保留（server.py:93-95），四元组在 `trim` 下的具体形态**未确认**。
