# 21 iOS 原生界面与交互规格（对齐 Android 0.7.0 与截图）

> **状态**：v1（2026-12-24，ui-spec）。可直接指导 SwiftUI/UIKit 实现；是 design/17（座位布局）、18（补杠叠放）、19（牌面素材）在 iOS 上的落地口径。
> **基准**：交接包 `mjpilot-ios-handoff-v0.7.0`；Android `0.7.0-android.1`（versionCode 19）；核心 `0.7.0`；契约 `mobile-view/v1`。
> **证据边界（全文用标记）**：
> - **[S]** 来自 Android 源码 / `mjpilot.bridge` 源码，确定事实；
> - **[B]** 本次用 `/Users/lixiaobai/AIWork/.venv-mjpilot/bin/python` 实跑 `mjpilot.bridge` 得到的状态（seed 见附录 C），确定事实；
> - **[M]** 从 `android/docs/screenshots/*.png`（720×1440）像素测量或目视确认；
> - **[D]** iOS 适配推导/建议（本机没有模拟器 runtime、没有真机、xcodebuild 许可未接受，**任何 iOS 实机效果均未验证**）；
> - **[?]** 未实测、需 iOS 真机/模拟器微调或需产品确认。
>
> **写作范围**：只新增本文件，不改既有源码、素材、截图与 SHA256SUMS 覆盖文件。
> **口径**：视觉与交互以 Android 实现和截图为准，但 **iOS 用原生 Swift 重写 UI，不逐行翻译 `GameView.java`**。规则/番型/计分/状态机/AI 一律留在 Python；Swift 只消费 `mobile-view/v1` JSON 并做展示与输入映射。
> **与 bridge-audit 对齐**：本规格成稿时已对照 `docs/ios/state-matrix.md` 与 `ios/Fixtures/`（21 个真实 state + traces）。字段/错误/恢复的权威实测以该文档为准；本规格负责“如何画、如何交互”。**一处口径差异请以本规格 + Android 源码/截图为准**：bridge-audit §9.3 把“回看时四家完整牌面”的算法（`rows[].hand` + `wins`）描述为 Android 终局牌桌；实际上 Android 的 `drawPlayerTiles` 只用于**结算摘要行**，终局牌桌回看（`drawSettleTableView → drawSeat/drawOwnArea`）中其他三家仍是**牌背 + 胡牌张**，见 `GameView.java` 1160–1202、2053–2062 与 `13-settle-review.png`。`rows[].hand + wins` 足以在“结算摘要”还原四家明牌；若回看要全明牌，需另外设计（§15、§16.4 G9）。详见 §15 注。

---

## 0. 一页速览（给实现者的 12 条结论）

1. **单页应用**：Android 只有一个 Activity + 一个自绘 `GameView`。iOS 建议一个根视图 + 路由枚举 `Route { home, table, lobby(phase2) }`，牌桌内再叠 `settlement` 子路由与 4 个浮层（换三张、定缺、多杠选择、响应/操作按钮）。没有系统导航栏、没有 TabBar、没有横屏。**[S]**
2. **不要照搬 Android 像素/dp**：Android 画布宽固定 **400 设计单位**，`u = 屏宽 pt/px ÷ 400`，高度 `DH = 可用高 ÷ u` 动态。720×1440 截图实测状态栏约 46.5 px，内容画布约 **400×774.2 设计单位**（`U=1.8`）。**[S][M]**
3. **iOS 参考坐标**：390×844（安全区上 47 / 下 34 pt）→ `u = 390/400 = 0.975 pt`，画布 390×763 pt，`DH = 782.56`。iPhone 13/14/15/16 的 390×844、393×852、430×932 算出的 DH 都在 780 左右，与 Android 实测 774 几乎一致；**唯一需要紧凑处理的常见 iPhone 是 375×667（SE2/3，DH≈690）**，等价于 Android 测过的 720×1280 短屏。**[D]**
4. **安全区**：背景渐变与桌面纹理铺满整屏（含刘海/灵动岛与 Home Indicator 区域）；**所有交互内容放在安全区画布内**。状态栏区域用 `#0A3324`（Android 的 statusBarColor）；Home Indicator 区域只留背景，不放按钮/文字。**[S][D]**
5. **视觉基调**：深绿毛毡 `#15553C→#0C3F2E→#06261B` + 径向光晕 `#1F8A60@20%` + 菱形金线暗纹 `#E8C477@7%` + 四角金线；强调金 `#E8C477`；正文象牙白 `#FFF4D8`、次要 `#B7D1BE`；结算/弹层底 `#0D3728@95–96%` + 1.8–2u 金边。**[S]**
6. **牌面**：`assets/tiles-v1/tiles.png`（1620×720，9×3，单格 180×240，3:4）+ `tile_back.png`（180×240）。id：`0..8` 条、`9..17` 筒、`18..26` 万；`id%9` 为点数-1，`id/9` 为花色。所有牌都是同一套图，旋转 0/90/-90/180°，**素材不烘入任何状态描边**。**[S]**
7. **牌张尺寸（设计单位）**：自己手牌/副露 **27.2×36.27**（单行，间距 0.8；摸牌前额外 +6.4；胡牌张前 +4）；其他三家手牌/副露与结算页约 **25×33.33**（间距 1.6、副露组距 3.5、行距 2、手牌→副露间距 4）；牌河按区域自适应 **22×29.33 起、步进 0.5 缩到 9.5×12.67**；当前弃牌大牌 **43.5×58**；响应大牌 30×40；定缺/换三张放大手牌 40×53.33。**[S]**
8. **四家方位**：座位 0 你（下，不旋转）、1 右家/南（右，-90°）、2 上家/西（上，180°）、3 左家/北（左，+90°）。其他三家只显示手牌张数（牌背）+ 已胡时在末端追加 1 张明牌胡牌张；副露四家都明牌；`river` 只含仍在牌河里的牌，被碰/杠/胡取走的会从数组消失并回流。**[S][B]**
9. **动作唯一入口**：`bridge.act(kind, tile=-1, suit=-1, tiles='')`。`discard` 传牌 id；`miss` 传 `suit∈{0,1,2}`；`exchange` 传 3 个同花色牌 id（CSV 或列表）；`pung/win/pass/kong_direct` 不传参数（窗口牌由状态决定）；`kong_an/kong_add` 传 `tile`（单杠直接点、多杠面板选）。**不要自己判断能不能碰/杠/胡/听牌**，只看 `actions` 与 `kongs`。**[S][B]**
10. **三个定时器**：响应窗口 `8s` 本地倒计时（`window.left` 锚定收到时刻），到 0 自动 `act('pass')`；`ai_only=true` 时每 **200ms** 调 `ai_step()`（约 2 倍速逐张回放，Android 文案“2 倍速”）；托管时 `auto_step()`（首次 260ms，之后 420ms）。三者都只在非 `busy` 时推进。**[S]**
11. **结算**：`settled && settle != null` 即显示结算摘要；`settle.rows` 按 `delta` 降序；`desc`、`ledger[].reason` 是 Python 已格式化的中文，**原样展示**；`ledger` 在详情页按「同对方 + 同方向 + 同 reason」合并；回看为终局牌桌静态快照，**期间禁一切牌桌操作**，只保留「返回结算」。**[S][B][M]**
12. **bridge 明确不支持/未覆盖**：联网大厅、房间、建房/加入/准备/开始/离开、联网再来一局、轮询与心跳（都在 Android 专属 `android_online.py`，不在 `mjpilot.bridge`）；当前弃牌/出牌/摸牌飞行动画的事件流（只有最新状态快照）；逐巡复盘/历史回放（只有终局快照，且 `next_round` 后旧局不保留——历史需 iOS 自存）；杠 `tile` 无白名单校验（UI 只发 `kongs[]`）。多杠 2 项与“胡+杠”并存已有真实 fixture `kongs_multi_an.json`，四按钮窗口有 `window.json`；扩展排布仍需合成。详见 §16.4。**[S][B]**

---

## 1. 证据基础与截图索引

### 1.1 本次实际核对过的材料

| 材料 | 用途 | 关键事实 |
|---|---|---|
| `android/app/src/main/java/com/mjpilot/android/GameView.java`（2663 行） | 全部布局、绘制、色值、命中、浮层、结算、回看 | 唯一视觉/交互真源；本规格 §4–§15 的坐标/色值默认为 [S] |
| `MainActivity.java`（529 行） | 启动/计时器/动作派发/对话框/生命周期/联网 | §2.5、§12、§17.4–17.7 |
| `android/docs/debug-game-log.md`、`DailyGameLog.java` | 调试日志 | §18 |
| `mjpilot/bridge/session.py`、`mjpilot/core/state.py`、`score.py`、`rotation.py` | 字段、动作、计分、轮庄、ledger | §2.5、§16；未改任何 Python 文件 |
| `mjpilot/bridge/debug_preview.py` | Android debug 预览夹具 | 仅 debug 工具，**不属于生产 bridge**；其 `settle` 样例是手工合成，与当前真实 ledger 格式略有差异；iOS 测试夹具应以真实 bridge 输出为准 |
| `docs/ios/state-matrix.md`、`ios/Fixtures/`（bridge-audit 产出） | 真实状态矩阵、21 个原始 state、traces（`ai_only_phase_window`、`window_timeout`、`window_resume_observed`、`settlement_checks` 等） | 与本规格实测互相印证；截图/回归请直接用这些 fixture（不要用 `auto_step` 生成结局）；字段级细节和错误表以该文档为准 |
| `design/17`、`18`、`19`；`assets/tiles-v1/README.md` | 座位/杠/牌面规格 | 与现行源码一致；17 中“固定 25×33.33”是其他三家与副露，自己手牌/副露后来在 0.6.2-android.16 放大为 27.2×36.27（见 17 顶部注记与 `OWN_TILE_W/OWN_TILE_H`）；18 的补杠叠放已在源码实现；19 素材已替换 |
| `android/docs/screenshots/*.png`（720×1440） | 视觉验收基准 | 见 §1.2 |
| 真实 bridge 对局（本机 venv Python 3.12.14） | 验证字段语义与样例 | 见 §1.3、附录 C |

### 1.2 截图索引（iOS 视觉验收对照）

| 文件 | 画面/状态 | iOS 对应 | 备注 |
|---|---|---|---|
| `01-home.png` | 首页（换三张：开；难度普通） | §6 | 实际状态栏为 Android 3G/9:56 等，iOS 用系统状态栏 |
| `02-exchange.png` | 换三张面板 + 底部两行放大手牌（14 张 7+7） | §9 | 选牌 0/3、按钮禁用态 |
| `02-miss.png` | 定缺面板（条 5 / 筒 4 / 万 4） | §8 | 三张花色卡；底部两行手牌 7+7 |
| `03-table.png` | 对局中：你回合、有副露（三万碰）、上家已胡、右家缺万+庄+刚出牌金晕、当前弃牌 8条放大 | §7 | 用于牌桌布局主基准 |
| `04-window.png` | 响应窗口：胡/碰/过 + “剩 0s” + 进度条 + 左下方 8条响应大牌 | §10 | 同盘面换成窗口态；无“杠”按钮（该状态 actions 无 `kong_direct`） |
| `05-settle.png` | 结算摘要（流局·查叫·累计记分；4 行；下一局庄家；4 个按钮） | §13 | 行内含副露金框、胡牌张金框+胡角标 |
| `11-settle-detail.png` | 结算详情（分-原因-谁给谁；可滚动） | §14 | 截图为旧版合成样例，版式仍以源码为准；真实理由文本见 §14.2 |
| `06-round2.png` | 第 2 局定缺（第 2 局、庄家张姐、累计分保留 -2/+4 等；手牌 13 张） | §8、§13.5 | 注意此图是旧版紧凑手牌（两行 40×53.33 放大手牌只应在定缺/换三张出现；图中底部手牌被压暗且很小，是老截图；**以 02-miss 的放大手牌为准**） |
| `12-kongs.png` | 杠型：上家暗杠（三背一明）、右家补杠（第四张叠在二三张接缝）、自己打杠（横放一张在最右）、左家打杠 | §7.4 | 自己的暗杠/补杠在本图未出现，按同一算法绘制 |
| `13-settle-review.png` | 终局牌桌回看：牌墙 0、各家胡牌张金框、底部“返回结算”、无放大当前弃牌（该局 `last_discard` 为空） | §15 | 回看期间不做命中；状态栏/托管按钮变暗且不可点 |
| `07–10-online-*.png` | 联网大厅/房间/牌桌/结算 | 阶段 2（本规格不展开） | 见 §16.4 |

### 1.3 本次实跑 bridge 的样本（可复现）

> 生成方式见附录 C；全部写到系统临时目录，未改交接包。大厅/联网未涉及。
> **注意（与 bridge-audit 对齐）**：本表多数样本用 `auto_step`（托管代理）驱动，仅用于本规格核对字段语义；**托管代理未固定随机种子，部分 seed 的结局不可复现**，因此不能拿 `auto_step` 的结局做回归/截图基准。bridge-audit 已用脚本内确定性策略产出 21 个真实 state 与 traces 放在 `ios/Fixtures/`（见 `ios/Fixtures/README.md`、`docs/ios/state-matrix.md`）；**iOS 回归/截图请优先用这些原始 fixtures**。本规格点名的 `seed=2` 在 bridge-audit 的 4 次复跑中一致，但仅作示例；回归样例以 `ios/Fixtures/settled_*.json` 为准。

| 样本 | 关键观察 |
|---|---|
| `create_table(seed=7, exchange_three=True)` | `phase="exchange"`、`actions=["exchange"]`、`hand` 14 张（庄家起手）、`drawn=-1`、`window=null`、`last_discard=null`、`river=[[],[],[],[]]`、`me.suit_counts=[4,3,7]`；`players[].missing=-1`、`score=0` |
| `act('exchange', tiles='1,2,4')` | `phase="miss"`、`actions=["miss"]`、手牌已按交换结果排序、`message="换三张完成，进入定缺"` |
| `act('miss', suit=0)` | `phase="play"`、`turn=0`、`actions=["discard"]`、`drawn=-1`（庄家起手 14 张视为已摸） |
| 窗口（seed 7 等） | `phase="window"`、`window={"tile":7,"from":1,"left":8}`、`actions=["pung","pass"]` 或 `["pung","kong_direct","pass"]` 或 `["win","pass"]`；`last_discard={"seat":1,"tile":7}`；`turn` 可能仍是上一位打牌者（例：`turn=3` 而 `from=3`）→ **窗口高亮看 `window.from`/`last_discard`，不要看 `turn`** |
| 自己回合可杠（seed 12） | `actions=["discard","kong_an"]`、`kongs=[{"kind":"kong_an","tile":16}]`、`drawn=16`；`kong_add` 例：`actions=["discard","kong_add"]`、`kongs=[{"kind":"kong_add","tile":18}]`、`hand` 中已不含 `drawn`（摸到的牌单列） |
| 自摸（easy 种子 100–499 中 1 例） | 窗口前：`actions=["discard","win"]`、`drawn=25`、`hand=[20,20,20,25]`（不含 drawn）。胡后：`players[0].won=true`、`win_tile=25`、`win_from=-1`、`ai_only=true`、`hand` 仍为该 4 张（胡牌张由 `win_tile` 单独给）、`drawn=-1`、`actions=[]`、`turn=1`（下家）、`message="你 胡 8万 自摸 大对子"` |
| 点炮窗口 `actions=["win","pass"]` | 例：`window={"tile":13,"from":3,"left":8}`；自己已有 `kong_add`、`pung` 副露；`last_discard` 与 `window` 一致 |
| 流局结算（seed=2，含花猪/查叫/贴杠） | `over=true`、`settled=true`、`phase="settled"`、`actions=[]`、`ai_only=false`、`wall_left=0`；**`last_discard` 仍可为 `{"seat":2,"tile":9}`**；`turn=2` 是残留值；`settle` 10 个字段齐全；`ledger` 10 笔；`next_dealer=1`；见 §13、§14、附录 C |
| `next_round()` | `round=2`、`dealer=1`、`wall_left=55`、`phase="miss"`（换三张关时）或 `"exchange"`（开时）、`actions=["miss"]`、`hand` 13 张、`totals` 保留、`players[].score` 保留、`settle` 键不存在、`last_discard=null`、`message="第 2 局开始"` |
| 360 局自动对局扫描（本规格） | 出现过的动作组合：`("exchange",)`、`("miss",)`、`("play", ["discard"])`、`("play", ["discard","kong_an"])`、`("play", ["discard","kong_add"])`、`("window", ["pung","pass"])`、`("window", ["pung","kong_direct","pass"])`、`("window", ["win","pass"])`、`("play", ["discard","win"])`、`("play", [])`（交给 `ai_only`）。**未出现** 多杠 `len(kongs)>1`、也未见自摸与杠同时可选的 `win + kong_*`。 |
| bridge-audit 的真实 fixtures（`ios/Fixtures/`，[B]） | **已覆盖**本规格自动对局没碰到的形态：`window.json`：`actions=["win","pung","kong_direct","pass"]`（**四按钮全出现**，`window={tile:1,from:2,left:8}`）；`window_kong_direct.json`：`["pung","kong_direct","pass"]`；`kongs_multi_an.json`：`actions=["discard","kong_an","win"]`、`kongs=[{kong_an,10},{kong_an,16}]`、`drawn=16`（**多杠 + 自摸并存、且一项杠牌正是刚摸的 drawn**）；`kongs_kong_add.json`：`kongs=[{kong_add,7}]`；`settled_hujia/selfdraw/liuju/multi_ron/rob_kong/kong_transfer`、`settle_detail`（6 类 ledger）、`round2_settled`、`ai_only.json`、`next_round.json`、`exchange_open.json`、`exchange_done_miss.json`、`initial_miss.json`、`discard_turn*.json`、`after_kong_*.json` 等。**多杠面板与「胡+杠」并存的布局不再是纯合成场景**：请直接使用 `kongs_multi_an.json` 验证 2 项面板与双按钮；仅「kong_add 与 kong_an 混合多项」「3/4/5 项」等扩展布局用合成 fixture 补。 |

---

## 2. 屏幕、浮层与状态机

### 2.1 路由与视图清单

```text
RootView
├─ Route.home            首页 (§6)
├─ Route.table           牌桌 (§7) —— 唯一对局画布；下列内容在同一画布上叠加
│   ├─ Overlay.exchange      换三张选牌面板（phase == "exchange" && actions ∋ "exchange" 且未结算）§9
│   ├─ Overlay.miss          定缺面板（phase == "miss" && actions ∋ "miss" 且未结算）§8
│   ├─ Overlay.kongChooser   多杠选择面板（本地状态；由操作栏“杠”触发）§11.3
│   ├─ Overlay.actionBar     响应窗口按钮 或 自己回合自摸/杠按钮
│   └─ Overlay.settlement    结算子路由（settled && settle != null）
│       ├─ .summary          本局结算摘要 §13
│       ├─ .detail           结算详情（得分明细）§14
│       └─ .review           终局牌桌回看 §15
├─ Route.lobby (阶段2)   联网大厅/房间 —— Android 有，bridge 无；iOS 一阶段不做，见 §16.4
└─ Global: BusyPill（“正在发牌…/思考中…/托管中…”）、FlashToast（3.2s）——画在所有内容最上层
```

Android 的 `screen` 只有 `SCR_HOME / SCR_GAME / SCR_LOBBY`；`settleDetail / settleTableView / kongChooser / missOverlay / exchangeOverlay` 都是 `GameView` 内布尔量。[S]

### 2.2 边界状态推导（每次渲染/每次收到新 state 时计算）

```swift
let settled       = state.settled && state.settle != nil
let actions       = Set(state.actions)
let win           = settled ? nil : state.window            // 注意：settled 时忽略 window
let exchangeOverlay = !settled && state.phase == "exchange" && actions.contains("exchange")
let missOverlay     = !settled && state.phase == "miss"     && actions.contains("miss")
let windowActive    = !settled && win != nil                 // 仅当自己是待响应者时 bridge 才给 window
let aiOnly          = state.aiOnly                           // bridge 已计算：!settled && players[0].won && !over
```

要点 [S][B]：

- **`window` 只对“人类是待响应者”出现**：`_state()` 仅在 `g.phase == 'window' and actions` 时填 `window`；自己没参与响应时 `window=null`，此时等待电脑行牌（通常同一次 `act/auto_step` 同步返回后就直接轮到你或到你的窗口）。
- `ai_only` 的真实条件是 `not settled and players[0].won and not over`；此时 `actions=[]`、`window=null`、`phase` 通常为 `"play"`、`turn` 是下一位电脑。**不要用 `turn != 0` 判断 AI 回放**，用 `ai_only`。
- 结算态：`over=true`、`settled=true`、`phase="settled"`、`actions=[]`、`ai_only=false`；bridge 返回中 `settled == over` 恒同真同假（settle 只在 over 后出现）。`settle` 仅在 `settled` 时存在；`next_round()` 后旧局 `settle` 消失。[S][B]
- `phase` 取值：`exchange / miss / play / window / settled`（`"over"` 是 `Game._check_end` 的瞬时值，bridge 在返回前已 `settle()`；`ai_only` 期间也可能出现 `phase="window"` 但 `window=null, actions=[]`，见下条与 `ios/Fixtures/traces/ai_only_phase_window.json`）。[S][B]
- **不要用 `phase=="window"` 判断响应浮层**：`ai_only` 期间（你已胡、其他家仍在响应/行牌）可能出现 `phase="window"` 但 `window=null`、`actions=[]`；此时既不能弹响应窗也不能发 `pass`，只能继续 `ai_step()`。浮层条件恒为 `!settled && window != nil`；按钮只读 `actions`。本规格 §17.4 已按此处理。[S][B：`traces/ai_only_phase_window.json`]

### 2.3 状态机（UI 视角）

```mermaid
stateDiagram-v2
    [*] --> Home
    Home --> Table: 点「单机对战」→ create_table(dataDir, level, seed=-1, exchangeThree)
    Home --> Home: 难度 / 换三张开关 / 玩法说明
    state Table {
        [*] --> Exchange: phase=="exchange" && actions∋exchange
        [*] --> Miss: phase=="miss" && actions∋miss
        Exchange --> Miss: act("exchange", tiles=3个同花id)
        Miss --> MyTurn: act("miss", suit=0/1/2)
        Miss --> Miss: 托管 auto_step（自动选张数最少一门）
        state MyTurn {
            [*] --> Idle
            Idle --> Selected: 点手牌（仅 actions∋discard）
            Selected --> Selected: 点另一张（改选）
            Selected --> Idle: 再点同一张取消
            Selected --> Discarding: 再点同一张 → act("discard", tile=id)
            Idle --> KongChooser: 点「杠」且 kongs.count>1
            KongChooser --> Konging: 点某张 → act(kind, tile)
            Idle --> Konging: 点「杠」且 kongs.count==1 → act(kongs[0].kind, kongs[0].tile)
            Idle --> Winning: 点「胡」→ act("win")
        }
        MyTurn --> Resolving: act(...) 返回中可能已含电脑连续行牌
        Resolving --> Exchange: 下一局开始（仅 next_round 后）
        Resolving --> Miss: 下一局开始
        Resolving --> MyTurn: 轮到你出牌（actions∋discard，可能同时有 win/kong_*）
        Resolving --> Window: 电脑打出你可响应的牌 → phase=="window" && window!=nil
        Resolving --> AiOnly: 你已胡且未结束 → ai_only==true
        Resolving --> Settled: 本局结束 → settled==true
        Window --> Window: 点按钮 → act(win|kong_direct|pung|pass)；倒计时重绘
        Window --> Resolving: 到 0s 自动 act("pass")（若 !busy）
        AiOnly --> AiOnly: 每 200ms ai_step() 直到 settled
        Settled --> Summary: 进入结算子路由
        Summary --> Detail: 「结算详情 ›」或点任意结算行
        Summary --> Review: 「终局牌桌 ›」
        Detail --> Summary: 「‹ 返回」
        Detail --> Review: 「终局牌桌」
        Review --> Summary: 「返回结算」
        Summary --> Exchange: 「再来一局」→ next_round()（若 exchangeThree 开）
        Summary --> Miss: 「再来一局」→ next_round()（若关）
    }
    Table --> Home: 结算摘要「返回大厅」/ 牌桌「大厅」→ 确认离开
```

> 说明：Android 的 `next_round()` 由 `settle.next_dealer` 决定新庄，保留同一批对手、`totals`、难度、换三张设置；`round+1`。`next_round` 只能在 `settled==true` 时调用，否则 bridge 抛 `ValueError('本局还没结束')`。[S][B]

### 2.4 本地 UI 状态（不来自 bridge）

| 状态 | 类型 | 初值/重置规则 | Android 证据 |
|---|---|---|---|
| `route` | `home/table/lobby` | 启动→`home`；`create_table` 成功→`table`；`goHome`→`home` | `screen` |
| `selectedIndex` | `Int?` | 新 `state` 到达即清空（单机）；点击选中/取消；`managed` 开启时清空；窗口/浮层/结算态不允许选择 | `selected`，`setState` 中 `keep=false` 时 `selected=-1` |
| `exchangePicks` | `[Int]`（手牌显示下标） | 进入/离开 `exchange` phase 清空；单机每次 state 更新清空；换三张选择期间无中间 state 推送，故安全；提交成功后新 state 已非 exchange → 清空 | `exchangePicks.clear()` |
| `kongChooser` | `Bool` | 新 state 到达清空；多杠点“杠”置 true；选牌/取消清零 | `kongChooser` |
| `settleSubroute` | `summary/detail/review` | `settled` 首次出现或 `settleKey` 变化→`summary`；点按钮切换；非结算→`summary` | `settleDetail/settleTableView`；`settleKey = round + "|" + settle.toString()` |
| `managed` | `Bool` | 默认 false；不持久化；结算出现时强制 false；回首页 false；开→关由 header 右侧胶囊切换 | `managed` |
| `busy` + `busyText` | `Bool, String?` | 每次 bridge 调用前置 true；成功/失败后置 false；busy 时屏蔽一切牌桌/首页点击（Android `onTouchEvent` 在 `busy` 时直接 return；结算详情滚动也被拦截，概率极低） | `busy/busyText` |
| `flash` | `(text, deadline)` | 新消息覆盖旧消息；3.2s 后消失；绘于最上层，不拦截点击 | `flashMsg/flashUntil` |
| `windowAnchor` | `(leftSeconds: Int, receivedAt: ContinuousClock.Instant)` | 每次收到 `window != nil` 的新 state 时重置；`window == nil` 时清除；用于计算剩余与进度 | `windowLeft/windowStamp` |
| `passInFlight/passSent` | `Bool` | 新窗口置 false；发出 pass 或成功提交任一响应后置 true，避免重复自动过 | `passSent` |
| `settleKey` | `String` | 相同结算轮询不重置子页（Android 为联网轮询保留）；单机可忽略轮询但建议保留该守卫 | `settleKey` |
| `aiTick`/`autoTick` 任务 | 定时任务句柄 | 每次 `done/failed` 后重排；离桌/进入结算/`ai_only` 切换时取消对应任务 | `scheduleAi/scheduleAuto/aiTick/autoTick` |

> **iOS 建议**：用 `@Observable`/`ObservableObject` 的 `GameSession` 统一持有以上状态；`route` 与 `selected` 等 UI 状态不要写回 Python。所有 bridge 调用走**单线程串行执行器**（Android `BridgeClient` 是单线程 `ExecutorService`），结果回主线程；`busy` 在调用期间为 true。[S][D]

### 2.5 bridge 命令与 UI 映射

入口：`from mjpilot.bridge import create_table, act, auto_step, ai_step, next_round, state, new_session, save_session, load_session, version`。返回均为 JSON 字符串（`mobile-view/v1`），Swift 侧解码为 `GameState`。异常（`ValueError/Err`）→ 错误字符串。**[S]**

| UI 事件 | bridge 调用 | 参数（经 `act` 转发） | 成功后的 UI 预期 |
|---|---|---|---|
| 首页「单机对战」 | `create_table(data_dir, level, seed=-1, exchange_three)` | `data_dir`=沙盒 Application Support 下应用私有目录；`level`=`"easy"|"normal"|"hard"`；`seed=-1` 随机（仅 debug 可固定）；`exchange_three`=Bool | 新 `state`；`phase` 为 `"exchange"` 或 `"miss"`；显示牌桌+对应浮层；`round=1`、`totals=[0,0,0,0]`、`dealer=0`（人类恒坐座位 0=东，首局庄） |
| 出牌 | `act('discard', tile=id)` | `tile` 0..26＝用户实际点的那张槽位的牌 id；`-1` 表示不传 | 新 state；通常已包含电脑连续行牌；可能直接进入窗口、`ai_only` 或结算 |
| 定缺 | `act('miss', suit=s)` | `suit∈{0条,1筒,2万}`；`tile=-1` | 新 state；若电脑还有未定缺则同一调用内推进到 `play` 或你的窗口/回合 |
| 换三张 | `act('exchange', tiles=[id1,id2,id3])`（或 CSV `"a,b,c"`） | 3 个同花色牌 id，允许重复（如 `"20,20,23"`）；顺序为点选顺序；`tile=-1,suit=-1` | 新 state；`phase="miss"`，手牌重新排序并已含换来的牌；`message="换三张完成，进入定缺"` |
| 响应按钮（胡/杠/碰/过） | `act(kind)` | `kind∈{"win","kong_direct","pung","pass"}`，`tile=-1` | 新 state；窗口解除；按规则可能立刻胡/碰/杠、轮到你出牌、或继续电脑行牌直至下个你的事件 |
| 自摸胡 | `act('win')` | 无参 | 新 state；若未结束→`ai_only=true`；否则直接结算；`players[0].win_tile` 为胡牌张 |
| 自己回合杠（单选项） | `act(kind, tile=tile)` | `kind`=`kongs[0].kind`；`tile`=`kongs[0].tile` | 新 state；杠成立后自动补牌，一般仍是你的回合并带 `drawn`、`discard`；也可能触发抢杠胡等（规则在 core，UI 只需按新 state 渲染）；若杠后直接结算则进入结算 |
| 自己回合杠（多选项） | 先开多杠面板；选中后同上一行 | 同上 | 同上 |
| 托管每一步 | `auto_step()` | 无参 | 新 state；电脑照常行牌；可能到你的下一回合/窗口/`ai_only`/结算；若 `phase=="window"` 则由内置代理决定响应（可能碰/杠/胡/过）；`exchange`/`miss` 也会自动选 |
| 已胡后回放 | `ai_step()` | 无参 | 每次只推进到下一个可见事件（出牌/碰杠/胡/杠转移/结束）；直到 `settled=true`；若 `!ai_only` 或被调用过结束状态，返回当前 state 不变（需防死循环） |
| 结算「再来一局」 | `next_round()` | 无参 | 新 state：`round+1`、`dealer=settle.next_dealer`、`totals` 保留、`settle` 消失、`message="第 N 局开始"`；`phase` 为 `"exchange"` 或 `"miss"` |
| 回首页 | 无 bridge 调用（清本地会话）；可选 `new_session(...)` 下次再开 | — | 清 `state`、`managed`、选中、浮层、结算子路由；如做持久化则删除存档 |
| 启动恢复 | `load_session(raw)` | `raw` 为沙盒内 `save_session()` 的原始 JSON 字符串 | 新 state 即恢复后的牌桌；后续 `act/ai_step/auto_step` 正常继续 |
| 断点保存 | `save_session()` | 无参；返回完整会话 JSON（**含未公开手牌与 AI RNG；只写沙盒，不进日志/UI/剪贴板**） | 后台/每次状态更新后落盘 |
| 主动刷新 | `state()` | 无参 | 前台恢复时重新取当前状态（重新计算 `window.left`） |
| 版本/契约 | `version()` / state 的 `contract_version`,`core_version`,`version` | — | 启动时校验 `contract_version == "mobile-view/v1"`；首页/调试日志可显示版本；不匹配时提示而非硬崩 |

**错误处理**（Android `failed(msg)`）：结束 busy → 记录 `ERROR` 日志 → `flash("出错了：" + msg)`。不改变当前画面与 `selected`（出牌失败时手牌仍在，可重试/改选）。iOS 建议：同时恢复对应定时器（托管/`ai_only` 需重新排程；Android 的 `aiTick.onError` 未重排，是已知缺陷，见 §20）。[S][D]

---

## 3. 设计单位、画布与 iOS 安全区适配

### 3.1 Android 原坐标系（仅供换算，不要写进 Swift 常量）

- 画布宽恒为 **400 设计单位**；`U = viewWidthPx / 400`；`DH = viewHeightPx / U`。所有 `px(v)=v*U`。`onSizeChanged` 里重建背景渐变/光晕。[S]
- 720×1440 截图实测：状态栏 0..约 46.5 px 为 `#0A3324`；内容视图从 y≈46.5 px 开始，高≈1393.5 px → `U=1.8`、**DH≈774.2**。验证点：招牌手牌顶 y=1228 px ↔ `handTop=DH-118=656.2u`；头像中心 y≈1036 px ↔ `statusY=DH-224.27=549.9u`（有 1 行副露）；牌河毛毡上沿 y≈478.5 px ↔ `matTop=240u`；下沿 y≈988 px ↔ `matBottom=523.1u`；响应“胡”按钮填充 y=1070..1135 px ↔ `actionTop=567.6u`、高 38u=68.4 px。[M]
- 文档 17 的 400×800 是设计基准示意；文档中“手牌 25×33.33”仅适用于其他三家、副露与结算页；**自己手牌/副露的现行值是 27.2×36.27**。[S]

### 3.2 iOS 画布（[D]，建议作为唯一布局口径）

```swift
struct TableCanvas {
    let screen: CGSize              // 全屏 pt（竖屏）
    let safeTop: CGFloat            // 47 / 59 / 44 / 20 等
    let safeBottom: CGFloat         // 34 / 0
    var width: CGFloat { screen.width }                 // 竖屏左右安全区为 0
    var unit: CGFloat { screen.width / 400 }            // u，pt / 设计单位
    var canvasTop: CGFloat { safeTop }
    var canvasHeight: CGFloat { screen.height - safeTop - safeBottom }
    var DH: CGFloat { canvasHeight / unit }              // 设计单位
    func x(_ v: CGFloat) -> CGFloat { v * unit }                  // 全屏 x
    func y(_ v: CGFloat) -> CGFloat { safeTop + v * unit }        // 画布 y（内容）
}
```

- **背景**：`LinearGradient` + 径向光晕 + 暗纹 + 四角金线都按**全屏**坐标绘制（`W=safe width`，`H=screen.height`；设计单位下全屏高 `Htot = screen.height/unit`），即 `drawTableBg` 的 `DH` 换成 `Htot`；这样刘海、状态栏、Home Indicator 区域都自然被渐变覆盖。状态栏区域（`y < safeTop`）用 `#0A3324` 纯色垫底或直接把渐变顶端压到该色；Android 截图里状态栏是独立纯色 `#0A3324`，与内容首行 `#15573E` 有可见分界，可保留这一观感。[S][M][D]
- **内容**：Header 从 `y=0`（画布坐标）开始，即全屏 `safeTop` 处；其余全部使用 §7 的 `DH`（=画布高/unit）。底部 `DH-24` 的提示距安全区底 24u（约 23.4 pt），位于 Home Indicator 上方，不会被遮挡。[D]
- **横屏**：不支持，锁定竖屏（Android `screenOrientation="portrait"`）。iPad 若允许运行，按居中限宽 430 pt 的竖屏画布处理或直接仅 iPhone 设备族；未验证 **?**
- **状态栏样式**：`preferredStatusBarStyle = .lightContent`；状态栏背景由根视图绘制（`ignoresSafeArea` 的渐变/纯色），SwiftUI 用 `.preferredColorScheme(.dark)` + `.statusBarHidden(false)`。[D]

### 3.3 常见 iPhone 竖屏参考值（由 §3.2 公式算出，[D]）

| 机型（逻辑分辨率） | 安全区上/下 (pt) | 画布高 (pt) | `u` (pt/单位) | `DH`（单位） | 备注 |
|---|---:|---:|---:|---:|---|
| iPhone 12/13/14、15/16 基础款 **390×844（主参考）** | 47 / 34 | 763 | 0.9750 | **782.56** | 与 Android 实测 774.2 最接近；本文所有参考值用此档 |
| iPhone 14 Pro/15/15 Pro/16 Pro 393×852 | 59 / 34 | 759 | 0.9825 | 772.52 | 顶部多 12 pt，DH 略小 10 单位 |
| iPhone 14 Plus/15 Plus/16 Plus 430×932、Pro Max 440×956 | 59 / 34 或 62 / 34 | 839 / 860 | 1.075 / 1.10 | 780.5 / 781.8 | 等比放大；字号同步放大（50u→53.75pt） |
| iPhone 12/13 mini 375×812 | 44 / 34 | 734 | 0.9375 | 782.93 | 与 390 档几乎同 DH |
| **iPhone SE 2/3 375×667（紧凑档）** | 20 / 0 | 647 | 0.9375 | **690.13** | 等价 Android 720×1280（DH≈685）；毛毡明显变矮、当前弃牌自动缩到 24–32u（见 §7.6.4）；需单独截图验收 |
| 320×568（SE 1） | 20 / 0 | 548 | 0.80 | 685.0 | iOS 16+ 不支持的旧机；**不建议作为验收目标**；若必须支持，按钮/文字按 0.8 缩放后偏小，需另行评审 **?** |

> **DPR 无关**：iOS 用 pt，u≈0.94–1.10 pt；Android 720 px 截图的 1.8 px/单位、2.0 密度都只是设备参数。**验收截图应使用 pt 坐标或按 @3x 像素（390×844 → 1170×2532）对比，不要求与 720×1440 逐像素相同。**

### 3.4 字号换算与最小可读性（[D]）

- 公式：`pt = 设计字号 × u`。390×844 时约 ×0.975：50u→48.75 pt、22u→21.45 pt、17u→16.58 pt、14u→13.65 pt、12.5u→12.19 pt、11.5u→11.21 pt、10.5u→10.24 pt、10u→9.75 pt、9.5u→9.26 pt、9u→8.78 pt、8.6u→8.39 pt、8.5u→8.29 pt。
- **HIG 参考**：正文 ≥11 pt、次要 ≥11 pt（caption2 11pt）；Android 有不少 8.5–9.5u 的小字（`张`、版本号、结算 meta/原因、滚动提示），在 390 上只有 8.3–9.3 pt。实现建议：
  - 结构性/可读关键小字用 `max(设计字号×u, 9.5)` 或直接抬到 10–10.5 pt：如 `张` 8.5u→10 pt、`上下滑动查看` 8.6u→10 pt、结算明细原因 9.2u→10 pt、meta 9.6u→10 pt；并保证对应容器留白（这几处都是居中/左对齐的辅助文字，抬 1–2 pt 不会撞版）。
  - 纯装饰/法律性 footer（首页版本行、`v0.7.0-ios.1 · 牌面素材 v1 / 界面自绘`）可保持 9u（8.78 pt）或抬到 10 pt。
  - 其余主层级按公式走；不要整体放大，否则 390 pt 宽的牌桌会溢出。**最终以真机截图评审为准。**
- 字体不随 Dynamic Type 缩放（牌桌是固定画布游戏 HUD）；可提供系统辅助功能中的按钮 VoiceOver 标签，但不改变几何。[D]

### 3.5 触控目标（[D]）

- 视觉尺寸沿用 Android，但 **点击热区不小于 44×44 pt**：
  - 操作按钮 62×38u（390→60.45×37.05 pt）：上下各扩 ~3.5 pt 到 44 pt；同一行按钮水平间距 10u≈9.75 pt，只扩垂直不扩水平即可，不重叠；滚动/相邻浮层保持命中限制。
  - 首页胶囊 140×36u→136.5×35.1 pt：垂直各扩 ~4.5 pt；按钮间距 44u=42.9 pt 足够，不会互撞。
  - Header 胶囊 54×24u→52.65×23.4 pt：垂直各扩 ~10 pt；左右胶囊与中间标题不重叠（标题不接收点击）。
  - 手牌、花色卡、选杠牌、结算按钮、详情胶囊均≥44 pt（结算胶囊 142×32u=138.5×31.2 pt → 垂直扩到 44；详情胶囊 58×23u=56.6×22.4 pt → 扩到 44×44 以上，左右各扩 ~4 pt，两个胶囊分列两侧不会撞）。
  - 相邻热区不得重叠；若有重叠，按 Android 命中顺序**后绘制者优先**（`hits` 倒序遍历）。
- 命中统一用「离屏设计单位矩形 × u」或等价 pt 矩形；不要用渲染后的可见牌面内缩区（素材自带 2–3 px 透明安全边）缩小热区。

---

## 4. 视觉 Token

> 实现建议：建 `enum Palette`，用 `Color(argb: 0xAARRGGBB)` 或 `Color(.sRGB, red:green:blue:opacity:)`；下方给出 ARGB 与常见 alpha 百分比。所有 hex 来自 `GameView.java` 字面量 [S]；截图取色仅用于核对观感 [M]。

### 4.1 色板（按用途分组）

#### A. 桌面与表面

| Token | ARGB | RGBA / 说明 | 用途 |
|---|---|---|---|
| `tableTop` | `0xFF15553C` | `#15553C` 不透明 | 背景渐变 0% |
| `tableMid` | `0xFF0C3F2E` | `#0C3F2E` | 背景渐变 50% |
| `tableBottom` | `0xFF06261B` | `#06261B` | 背景渐变 100% |
| `tableGlow` | `0x331F8A60` | `#1F8A60` @ 20% | 背景径向光晕 |
| `lattice` | `0x12E8C477` | `#E8C477` @ 7.1% | 菱形暗纹 0.6u 线 |
| `cornerGold` | `0x55D9B470` | `#D9B470` @ 33.3% | 四角金线 1.3u |
| `statusBar` | `0xFF0A3324` | `#0A3324` | 状态栏/导航栏/Home Indicator 底（Android `MainActivity` 设置）；`res/values/colors.xml` 的 `table_dark` 为 `#0C3A2A` 仅 windowBackground |
| `headerFill` | `0xDD061F17` | `#061F17` @ 86.7% | 牌桌/大厅 Header 0..34u |
| `headerLine` | `0x33E8C477` | `#E8C477` @ 20% | Header 底线 0.8u |
| `feltFill` | `0x990A2C21` | `#0A2C21` @ 60% | 中央毛毡底 |
| `feltBorder` | `0x55E8C477` | `#E8C477` @ 33.3% | 毛毡描边 1.3u |
| `panel` | `0xF20D3728` | `#0D3728` @ 94.9% | 换三张/定缺/多杠弹层底 |
| `panelSettle` | `0xF50D3728` | `#0D3728` @ 96.1% | 结算摘要/详情大面板底 |
| `panelTextShadow` | `0x99000000` | `#000000` @ 60% | 首页大标题投影 |

#### B. 金 / 文字 / 状态色

| Token | ARGB | Hex | 用途 |
|---|---|---|---|
| `gold` | `0xFFE8C477` | `#E8C477` | 主强调金：标题、金色描边、正分、按钮/胶囊文字、`托管中` 底、牌墙外环、补杠金线等（约 56 处） |
| `goldBright` | `0xFFFFE08A` | `#FFE08A` | 正分（结算 delta）、头像活跃外晕、摸牌描边基色（@67% 时 `0xAAFFE08A`） |
| `goldPale` | `0xFFFFE7A8` | `#FFE7A8` | `托管中` 胶囊边框、`再来一局` 金按钮边框 |
| `goldButtonTop` | `0xFFFFE08A` | `#FFE08A` | 首页「单机对战」渐变顶、结算「再来一局」内层 |
| `goldButtonBottom` | `0xFFC18A2E` | `#C18A2E` | 首页「单机对战」渐变底 |
| `goldButtonOuter` | `0xFFB8862E` | `#B8862E` | 结算「再来一局」外圈 |
| `goldButtonBorder` | `0xFFFFF0BE` | `#FFF0BE` | 首页「单机对战」边框 |
| `goldHalo` | `0xFFFFD76A` | `#FFD76A` | 选中描边、刚摸提示字、倒计时条、对局“刚出”金晕/金线、响应大牌金框 |
| `goldWinFrame` | `0xFFFFDD8C` | `#FFDD8C` | 胡牌张金框 |
| `winBadgeBg` | `0xE6B07A25` | `#B07A25` @ 90.2% | 「胡」角标底 |
| `winBadgeText` | `0xFFFFF6D8` | `#FFF6D8` | 「胡」角标字 |
| `dealerBadge` | `0xFFE8C477` | `#E8C477` | 庄家圆点底、`庄` 字深色前景 `#1C2C1C` |
| `textMain` | `0xFFFFF4D8` | `#FFF4D8` | 正文/昵称/手牌外文字 |
| `textWarm` | `0xFFFFE9B8` | `#FFE9B8` | Header 局数/牌墙数/状态提示/首页副标题 |
| `textMuted` | `0xFFB7D1BE` | `#B7D1BE` | 次要说明、未选中、0 分等 |
| `textHintDim` | `0x99D7E8DA` | `#D7E8DA` @ 60% | 牌桌底部默认提示、定缺提示、回看提示 |
| `textPositive` | `0xFFFFE08A` | `#FFE08A` | 结算正分（与 `goldBright` 同值）；点炮/自摸等结果强调 |
| `textNegative` | `0xFFFF9C8E` | `#FF9C8E` | 结算负分、负分文字 |
| `textGold` | `0xFFE8C477` | `#E8C477` | 金牌/金按钮文字/累计分等（同 `gold`） |
| `textOnGold` | `0xFF1D2A1C` | `#1D2A1C` | 首页金按钮字；结算「再来一局」用 `#1E2A1D`（几乎相同，可统一为 `#1D2A1C` 或各保留） |
| `textOnGoldManaged` | `0xFF173526` | `#173526` | `托管中` 胶囊字 |
| `textWhite` | `0xFFFFFFFF` | `#FFFFFF` | 操作按钮字、Toast 字、结算详情/摘要提示字 |

#### C. 头像、徽章、座位

| Token | ARGB | 说明 |
|---|---|---|
| 你（0）渐变 | `0xFFE2B35A → 0xFF94621A` | 左上→右下线性 |
| 右家（1）渐变 | `0xFF6D9BD8 → 0xFF2E5A92` | 蓝 |
| 上家（2）渐变 | `0xFFB56CC7 → 0xFF6D3B82` | 紫 |
| 左家（3）渐变 | `0xFF55AD83 → 0xFF1F6847` | 青绿 |
| `avatarSilhouette` | `0xE8FFF4DA` | `#FFF4DA` @ 91% 头/肩剪影 |
| `avatarBorderActive` | `0xFFF2CB78` | 当前行动者头像描边 2.4u |
| `avatarGlowActive` | `0x55FFE08A` | 活跃光晕描边 5.5u，半径 r+1.5 |
| `avatarBorderIdle` | `0xCCB48A4B` | 常态描边 1.6u |
| `discardHaloFill` | `0x30FFD76A` | 刚出牌者头像外光晕圆，半径 r+7（@18.8%） |
| `discardHaloStroke` | `0xFFFFD76A` | 刚出牌者头像外圈 2.6u，半径 r+3.6 |
| `badgeWonBg` | `0xCC1F6B46` | 已胡徽章底 `#1F6B46` @ 80% |
| `badgeWonText` | `0xFFFFE8A3` | 已胡徽章字 |
| `badgeMissBg` | `0xCC1D4265` | 缺门徽章底 `#1D4265` @ 80% |
| `badgeMissText` | `0xFFCBE6FF` | 缺门徽章字 |
| `badgeBorder` | `0xCCE8C477` | 四家徽章金边 1.2u（`size>=13` 时） |
| `scorePillBg` | `0x66000000` | 其他三家分数胶囊底（黑 @40%），高 16u、圆角 8u |

#### D. 牌河、牌墙、当前弃牌、杠

| Token | ARGB | 说明 |
|---|---|---|
| `plaqueCenter` | `0xFF4A3119` | 牌墙圆盘径向渐变中心（深棕金） |
| `plaqueEdge` | `0xFF1C1209` | 圆盘边缘（近黑棕） |
| `plaqueInnerRing` | `0x66E8C477` | 内环 1u（半径 r−5） |
| `tileShadow` | `0x44000000` | 牌下硬阴影，黑 @26.7%，偏移 (+1.2,+2.2)u，圆角 5u |
| `lastDiscardBacking` | `0xB80A2C21` | 当前弃牌大牌面板底 `#0A2C21` @ 72.2%，圆角 9u |
| `lastDiscardBorder` | `0x99E8C477` | 面板金边 1.2u（@60%） |
| `kongAddBacking`（牌桌） | `0xFF0E4733` | 补杠第四张不透明牌底（对局牌桌/自己副露） |
| `kongAddBackingSettle` | `0xFF0C3626` | 补杠第四张不透明牌底（结算/终局回看） |
| `kongAddOutlineDark` | `0xFF3A2716` | 补杠第四张深棕外描边，宽 0.8u（按 tw/25 缩放） |
| `settleMeldFrameFill` | `0x26E8C477` | 结算行副露金框填充 @14.9% |
| `settleMeldFrameStroke` | `0xA6E8C477` | 结算行副露金框描边 0.9u @65.1% |
| `settleMeldDivider` | `0x99E8C477` | 副露与手牌之间竖分隔线 @60% |

#### E. 操作按钮 / 首页 / 浮层

| Token | ARGB | 说明 |
|---|---|---|
| `btnWinTop / Bottom / Border` | `0xFFD75A4A / 0xFF9E2D24 / 0xFFFFD98A` | 「胡」红 |
| `btnPungTop / Bottom / Border` | `0xFF3EA36B / 0xFF1F6B47 / 0xFFB9EBC9` | 「碰」绿 |
| `btnKongTop / Bottom / Border` | `0xFF4B88C8 / 0xFF2A5B93 / 0xFFCBE6FF` | 「杠」（含 `kong_direct`/`__kong__`）蓝 |
| `btnPassTop / Bottom / Border` | `0xFF6C8173 / 0xFF42574A / 0xFFC9D8CD` | 「过」灰绿（默认分支） |
| `btnHighlight` | `0x22FFFFFF` | 所有 `drawButton` 顶部高光条（白 @13.3%） |
| `homeOnlineTop/Bottom/Border` | `0xFF2E8B62 / 0xFF15553C / 0xFFE8C477` | 首页「联网对战」 |
| `homePillBg` | `0x99204435` | 首页难度/玩法/换三张开 胶囊底 `#204435` @60% |
| `homePillBorder` | `0x66E8C477` | 胶囊边框（常规/关） `#E8C477` @40%；换三张“开”时边框为**全不透明** `#E8C477` |
| `homePillOffBg` | `0x8820332A` | 换三张关：`#20332A` @53.3% |
| `homePillOffText` | `0xFFB7D1BE` | 换三张关字色（同 muted） |
| `footerMuted` | `0x99CFE0D4` | 首页页脚 `#CFE0D4` @60% |
| `dim` | `0xB0000000` | 换三张/定缺/多杠遮罩：黑 @69% |
| `dimSettle` | `0xCC000000` | 结算/详情遮罩：黑 @80% |
| `sheetPillBg` | `0x99204435` | 牌桌/结算/详情顶部小胶囊底（同 `homePillBg`） |
| `sheetPillBorder` | `0x66E8C477` | 小胶囊边框（@40%） |
| `sheetPillBorderStrong` | `0x99E8C477` | 结算「结算详情/终局牌桌」胶囊边框 @60% |
| `scorePillBg` | `0x66000000` | 同上 |
| `toastBg` | `0xEE8A2921` | Flash 错误/提示 `#8A2921` @93.3%，边框全不透明 `#E8C477` |
| `busyBg` | `0xCC071F17` | Busy 胶囊 `#071F17` @80%，边框 `#88E8C477`（@53.3%） |
| `hintPillBg` | `0xEE0D3728` | 详情底部“上下滑动查看”胶囊底 @93.3%，边框 `#88E8C477` |
| `reviewReturnBg` | `0xCC123526` | 回看「返回结算」胶囊底 `#123526` @80%，边框 `#CCE8C477`（@80%） |
| `goldBtnText` | `0xFF1E2A1D` | 结算「再来一局」字（同 `textOnGold` 近似） |
| `backHallBg` | `0xFF184A36` | 结算「返回大厅」底 |
| `missCardBg` | `0xFF164C37` | 定缺花色卡底 |
| `suitTiao / Tong / Wan` | `0xFF3FA36B / 0xFF4E8FD0 / 0xFFD0574B` | 定缺花色边框、大字、分类色（`SUIT_COLORS`） |
| `exchangeReadyTop/Bottom/Border/Text` | `0xFF3EA36B / 0xFF1F6B47 / 0xFFE8C477 / 0xFFEFFFF2` | 换三张“确认换三张”可点态 |
| `exchangeOffTop/Bottom/Border/Text` | `0xFF4A6155 / 0xFF30453A / 0xFF6C8173 / 0xFFB7C9BD` | 换三张“选满3张同花色牌”禁用态 |
| `scrollBar` | `0xAAE8C477` | 详情滚动条 @66.7%，宽 3.5u |
| `entryPositive / entryNegative` | `0xFFFFE08A / 0xFFFF9C8E` | 详情每条“+N/−N” |
| `textShadowTitle` | `0x99000000` | 首页标题投影 |

> 未使用的旧常量（仅声明，`grep` 无引用）：`C_GOLD_D #AA7A28`、`C_GREEN #2F9D66`、`C_RED #C5433A`、`C_BLUE #3E76B8`。iOS 不必实现；也不要拿它们替代 `SUIT_COLORS`。[S]

### 4.2 渐变与阴影

| 位置 | 类型 | 定义 [S] |
|---|---|---|
| 整屏背景 | 垂直线性 | `(0,0)→(0,H)`，stops 0:`#15553C`、0.5:`#0C3F2E`、1:`#06261B`（Android `LinearGradient` 三色均分） |
| 整屏光晕 | 径向 | 中心 `(W*0.5, H*0.42)`，半径 `max(W,H)*0.62`，`#1F8A60@20% → 透明`，叠在渐变上、暗纹下 |
| 头像 | 对角线性 | `(cx−r,cy−r)→(cx+r,cy+r)`，各座位两色（§4.1 C） |
| 牌墙圆盘 | 径向 | 中心 `#4A3119` → 边缘 `#1C1209`，r=36u；再画 2u 金外环与 1u 半透明内环（r−5） |
| 操作按钮 | 垂直线性 | `(l,t)→(l,b)` 顶→底色（§4.1 E）；+顶部白 13% 高光条；+1.6u 边框 |
| 首页单机 | 垂直线性 | `#FFE08A → #C18A2E`；+白 13% 高光条；+2u `#FFF0BE` 边框 |
| 首页联网 | 垂直线性 | `#2E8B62 → #15553C`；+1.8u 金边 |
| 结算「再来一局」 | 实色叠层 | 外层 `#B8862E` 圆角 10u 填满；内缩 2u 填 `#E8C477` 圆角 8u；边框 `#FFE7A8` 1.4u |
| 换三张确认 | 垂直线性 | 可点 `#3EA36B→#1F6B47`；禁用 `#4A6155→#30453A` |
| 牌阴影 | 实色圆角 | 仅 `shadow=true` 的牌：`#000000@26.7%` 圆角 5u，矩形偏移 (+1.2,+2.2)u；用于自己手牌（含胡牌张）、响应大牌、当前弃牌大牌；**其他三家手牌/副露、牌河、结算页牌无阴影** |
| 其余 | — | 无模糊、无半透明投影补杠、无动画过渡（Android 直接重绘；iOS 可加 0.15s 按压反馈/选牌上浮动画，但不得改变布局与命中，见 §20） |

### 4.3 字体层次

Android：无衬线 = `sans-serif`（normal/bold，`Typeface.create("sans-serif", …)`）；衬线 = `serif` bold。iOS 映射建议 [D]：无衬线用系统字体 `.system(size:weight:)`（中文 PingFang SC；`bold`→`.bold`，普通→`.regular`）；衬线用 **`Songti SC`**（`Font.custom("Songti SC", size:)` + `.fontWeight(.bold)`；若设备无该字体回退 `STSongti-SC-Bold`/系统 serif）。下表「单位」为设计字号；`pt = 单位 × u`。

| 角色 | 单位 | 字体 | 颜色 | 位置/备注 |
|---|---:|---|---|---|
| 首页主标题「川麻血战」 | 50 | 衬线 bold | `#E8C477`（投影 `#000000@60%` 偏移 +2.5u） | 中心 (200, DH×0.355) |
| 首页副标题「血战到底 · 单机 / 联网对战」 | 13 | 衬线 regular | `#FFE9B8` | (200, +42u) |
| 首页说明「三家电脑 · 累计记分 · 12 位档案对手」 | 10 | 无衬线 regular | `#B7D1BE` | (200, +62u) |
| 首页主按钮「单机对战」 | 22 | 衬线 bold | `#1D2A1C` | 金按钮中心 |
| 首页次按钮「联网对战」 | 20 | 衬线 bold | `#E8C477` | 描边按钮中心 |
| 首页胶囊（难度/换三张/玩法） | 12.5 | 无衬线 bold | 开/常规 `#E8C477`；关 `#B7D1BE` | 胶囊中心 |
| 首页页脚两行 | 9 | 无衬线 regular | `#CFE0D4@60%` | (200, DH−18) 与 (200, DH−36) |
| Header 中间「第 R 局 · 剩 N 张」 | 12.5 | 无衬线 bold | `#FFE9B8` | (200, 17) |
| Header 胶囊「大厅 / 托管 / 托管中 / 房间 / 离开」 | 11 | 无衬线 bold | 常规 `#E8C477`；托管中 `#173526` | 胶囊中心 |
| 其他三家昵称 | 12 | 无衬线 bold | 常态 `#FFF4D8`；刚出牌者 `#E8C477` | 上家 (200,103)；左右 (44/356,161) |
| 其他三家分数胶囊 | 10.5 | 无衬线 bold | 正 `#E8C477`（带 `+`）；负 `#FF9C8E`；0 `#B7D1BE` | 胶囊中心 y=119（上）/177（左右） |
| 自己的「你」 | 12 | 无衬线 bold | `#FFF4D8`；刚出牌 `#E8C477` | 左对齐 x=92，中心 y=statusY−8 |
| 自己的「累计 ±N」 | 9.5 | 无衬线 regular | `#E8C477` | 左对齐 x=92，中心 y=statusY+8（始终带符号，0→`+0`） |
| 定缺/已胡徽章（四家统一） | 14 | 无衬线 bold | 缺 `#CBE6FF`；已胡 `#FFE8A3` | 胶囊中心；高 24.08u；金边 1.2u |
| 牌桌状态提示（中央） | 11.5 | 无衬线 bold | `#FFE9B8` | 中心 x=240（不是 200），y=statusY；单行 `fitText` 最大宽 170u |
| 底部手牌提示（高亮态） | 10.5 | 无衬线 bold | `#FFD76A` | 中心 (200, DH−24)：选牌后“再点一次打出 X”、换三张/定缺提示 |
| 底部手牌提示（默认/回看） | 10（回看 10） | 无衬线 regular | `#D7E8DA@60%` | 中心 (200, DH−24)：`点牌选择 · 再点一次打出` / `终局牌桌 · 点击下方返回结算` |
| 响应/自摸/杠按钮 | 17 | 无衬线 bold | `#FFFFFF` | 按钮中心 |
| 倒计时「剩 Ns」 | 9.5 | 无衬线 regular | `#E8C477` | 右对齐 x=168，中心 y=actionTop−6 |
| 浮层标题（换三张/定缺） | 21 | 衬线 bold | `#E8C477` | 面板中心 |
| 多杠面板标题 | 20 | 衬线 bold | `#E8C477` | 面板中心 |
| 浮层副标题/说明（10.5） | 10.5 | 无衬线 regular | `#B7D1BE` | 面板中心 |
| 换三张状态行 | 13 | 无衬线 bold | 满 3 同花 `#E8C477`；其余 `#FFF4D8` | 面板中心 |
| 换三张按钮文字 | 15 | 无衬线 bold | 可点 `#EFFFF2`；禁用 `#B7C9BD` | 按钮中心 |
| 换三张/定缺底部小注 | 9 / 9.5 | 无衬线 regular | `#B7D1BE`；定缺提示 `#D7E8DA@60%` | 面板内底部 |
| 定缺大字（条/筒/万） | 26 | 衬线 bold | `#3FA36B / #4E8FD0 / #D0574B` | 花色卡中心上方 |
| 定缺张数「N 张」 | 11 | 无衬线 regular | `#FFF4D8` | 花色卡内 |
| 多杠选项标签「暗杠/贴杠」 | 9 | 无衬线 regular | `#B7D1BE` | 牌下方居中；iOS 可抬到 10 pt |
| 牌墙「牌墙」/数字/「张」 | 9.5 / 20 / 8.5 | 无衬线 regular / 衬线 bold / 无衬线 regular | `#E8C477` / `#FFE9B8` / `#B7D1BE` | 圆盘内 y=cy−15 / cy+4 / cy+21 |
| 结算摘要标题「本局结算」 | 22 | 衬线 bold | `#E8C477` | (200, top+34) |
| 结算摘要副标题 | 10 | 无衬线 regular | `#B7D1BE` | (200, top+58) |
| 结算行名次+昵称 | 13.5 | 无衬线 bold | 第 1 名 `#E8C477`，其余 `#FFF4D8` | 左对齐 x=44，y=nameY |
| 结算行本局分 | 15 | 无衬线 bold | `+` 正 `#FFE08A`；负 `#FF9C8E`；0 `#B7D1BE`（显示 `+0`） | 右对齐 x=356，y=nameY |
| 结算行 desc | 10.5 | 无衬线 regular | `#B7D1BE` | 左对齐 x=44，`fitText` 最大宽 170u |
| 结算行累计 | 9.5 | 无衬线 regular | `#E8C477` | 右对齐 x=356，`累计 ±N` |
| 「下一局庄家：X」 | 10 | 无衬线 regular | `#B7D1BE` | (200, bottom−124) |
| 「结算详情 › / 终局牌桌 ›」 | 12.5 | 无衬线 bold | `#E8C477` | 胶囊中心 |
| 「再来一局」/「返回大厅」 | 16 / 15 | 无衬线 bold | `#1E2A1D` / `#E8C477` | 按钮中心 |
| 结算详情标题「结算详情」 | 19 | 衬线 bold | `#E8C477` | (200, top+27) |
| 结算详情副标题 | 9.5 | 无衬线 regular | `#B7D1BE` | (200, top+48)，最大宽 220u |
| 详情「‹ 返回」「终局牌桌」 | 11 | 无衬线 bold | `#E8C477` | 胶囊中心 |
| 详情行头（座次·昵称·你·庄） | 12.5 | 无衬线 bold | 第 1 名 `#E8C477`，其余 `#FFF4D8` | 左对齐 x=36，y=ct+20，最大宽 190u |
| 详情行 delta | 16 | 无衬线 bold | 同上正/负/零 | 右对齐 x=364，y=ct+20 |
| 详情行 desc | 9.6 | 无衬线 regular | `#B7D1BE` | 左对齐 x=36，y=ct+38，最大宽 185u |
| 详情行 meta「缺X · 累计 ±N」 | 9.6 | 无衬线 regular | `#E8C477` | 右对齐 x=364，y=ct+38 |
| 详情每条分值「+N / −N」 | 9.6 | 无衬线 bold | 收 `#FFE08A`；付 `#FF9C8E` | 左对齐 x=36，起始 y=ct+54，行距 14.5u |
| 详情每条说明「来自 X · reason / 给 X · reason」 | 9.2 | 无衬线 regular | `#B7D1BE` | 左对齐 x=78，最大宽 264u；iOS 建议 ≥10 pt |
| 详情空态「本局无得分往来」 | 9.4 | 无衬线 regular | `#B7D1BE` | x=36, ct+54 |
| 详情滚动提示「上下滑动查看」 | 8.6 | 无衬线 regular | `#E8C477` | (200, bottom−20) |
| Busy 胶囊文字 | 11 | 无衬线 bold | `#E8C477` | 胶囊中心 (200, 53) |
| Flash Toast | 11 | 无衬线 regular | `#FFFFFF` | 胶囊中心 (200, 84)，最大宽 320u |
| 回看「返回结算」 | 12 | 无衬线 bold | `#E8C477` | 胶囊中心 (200, DH−57)（y=DH−72, h=30） |
| 庄家角标「庄」 | 10.5 | 无衬线 bold | `#1C2C1C` | 金色圆 r=8.4u 中心 |
| 胡牌角标「胡」 | `clamp(w×0.30, 4.8, 9)`：牌宽25→7.5u；27.2→8.16u；结算约 22.5→6.75u | 无衬线 bold | `#FFF6D8` | 角标约 1.7ms×1.35ms；见 §7.4.4 |
| 结算隐藏手牌占位（真实单机不触发） | 8.8 | 无衬线 regular | `#B7D1BE` | `手牌 N 张未公开` / `无手牌信息` |

> `fitText(s, maxW)`：若 `measureText(s) > maxW*u`，从末尾逐字截断并追加 `…`，直到放得下；至少保留 `…`。iOS 用 `String` 截断 + `Text` 的 `lineLimit(1)`/`truncationMode(.tail)` 或按同逻辑预截断；**涉及布局宽度估算时按同逻辑处理**。[S]

### 4.4 牌面素材与绘制

- 资源：`assets/tiles-v1/tiles.png`（1620×720 RGBA，9 列 × 3 行，每格 180×240）、`assets/tiles-v1/tile_back.png`（180×240）。拷贝到 iOS App bundle/Asset Catalog，**不要重新编码/修改原始素材**（SHA256SUMS 保护）；`preview*.png`、`individual/` 仅参考/可选。[S]
- 切图：`src = CGRect(x: (id % 9) * 180, y: (id / 9) * 240, width: 180, height: 240)` → 目标矩形（设计单位×u），保持 3:4；默认插值 high（缩小 2.5–7×）；不要加圆角裁剪（牌体圆角在素材透明通道里，约 18px@180 ≈ 10% 宽）。[S]
- `id` → 名称：`tileName(id) = "\(id % 9 + 1)\(["条","筒","万"][id / 9])"`，例：`0→1条`、`7→8条`、`9→1筒`、`13→5筒`、`18→1万`、`25→8万`、`26→9万`。用于状态文案/提示，不画在牌上。[S]
- 牌背：`tile_back.png` 整图缩放；不要旋转纹理（四折对称，任意角度自然）。[S]
- **程序叠加的状态样式（素材里没有）**：
  1. 牌下硬阴影（仅自己手牌/胡牌张/响应大牌/当前弃牌大牌）：`#000000@26.7%` 圆角矩形，半径 5u，偏移 (+1.2,+2.2)u，画在牌图之前。[S]
  2. 选中金框：`#FFD76A` 2u 描边，矩形外扩 1.2u，圆角 5u；选中牌上浮 8u（自己手牌）/6u（换三张放大手牌）。[S]
  3. 刚摸牌浅金框：`#FFE08A@67%` 1.3u（自己手牌）/1.5u（定缺/换三张放大手牌），外扩 0.8u，圆角 5u。[S]
  4. 胡牌张：金框 `#FFDD8C` 2.1u，外扩 1.2u，圆角 4.5u；右上角「胡」角标（`#B07A25@90%` 圆角 3u 小底 + `#FFF6D8` 粗体字），角标随牌一起旋转/缩放到局部坐标；结算页按缩放后的牌宽重新算 `ms`。[S]
  5. 补杠第四张：见 §7.4.3。[S]
- 牌面绘制顺序（局部）：阴影 → 牌图 → 状态描边 → 胡角标。因为素材自带透明安全边，描边矩形按布局矩形外扩（不是按可见牌面），与 Android 一致。

### 4.5 常量和间距（设计单位）

| 常量 | 值 | 说明 |
|---|---:|---|
| `TILE_W / TILE_H` | 25 / 33.3333 | 其他三家手牌/副露、结算页基础牌；3:4 |
| `TILE_GAP` | 1.6 | 其他三家手牌间、副露组内间距 |
| `GROUP_GAP` | 3.5 | 副露组间 |
| `MELD_GAP` | 4 | 手牌行与副露行之间（四家统一；设计稿 17 曾写 3，源码实为 4） |
| `LINE_GAP` | 2 | 手牌/副露换行后的行距 |
| `DRAWN_GAP` | 6.4 | 仅自己手牌的刚摸牌：在 0.8 基础上再加 6.4（即与左牌间距 7.2） |
| `WIN_GAP` | 4 | 胡牌张与前一槽位额外间距（自己为 0.8+4；其他家为 1.6+4） |
| `OWN_TILE_W / OWN_TILE_H` | 27.2 / 36.2667 | 自己手牌、自己副露 |
| `OWN_HAND_GAP` | 0.8 | 自己手牌普通间距 |
| `OWN_SPAN` | 400 | 自己副露可用宽（整屏） |
| `TOP_SPAN / TOP_HAND_Y / SIDE_TOP` | 260 / 130 / 188 | 上家手牌沿边可用宽、手牌起始 y、左右家沿边起点 y |
| 其他三家头像 r | 22 | 位置 (200,74) / (44,132) / (356,132) |
| 自己头像 | r=13.5 | (24, statusY) |
| 徽章字号/hh | 14 / 12.04 | 宽 = 文字宽 + 15.4；圆角 = hh |
| 庄家圆点 r | 8.4 | 相对头像中心 `(-0.78r, -0.72r)` |
| 牌墙圆盘 r | 36 | 中心 (200, centerY) |
| 牌河起始牌 | 22×29.333 | gap 1.15；最小 9.5×12.667 |
| 当前弃牌大牌 | 高 24–58，宽=0.75h | 上限 43.5×58 |
| 响应大牌 / 杠选项牌 / 放大手牌 | 30×40 / 36×48 / 40×53.333 | 见 §10–§11、§8–§9 |
| 结算行牌 | 高≤30（默认 38 但被 maxH 截到 ≤30） | tw=0.75th，gap=1.0，组距=4.0；自适应缩放 |

---

## 5. 通用绘制组件

### 5.1 桌面背景 `drawTableBg`（首页、牌桌、联网大厅共用）

1. 用全屏矩形画垂直渐变 `#15553C → #0C3F2E → #06261B`（0/0.5/1）。[S]
2. 叠径向光晕：中心 `(W*0.5, H*0.42)`、半径 `max(W,H)*0.62`、`#1F8A60@20% → 0`。[S]
3. 菱形暗纹：`#E8C477@7%`，线宽 0.6u；`i=-8…25`，`x=i*44`，每条过 `(x,0)` 画到 `(x+H*0.7,H)` 与 `(x−H*0.7,H)` 两条斜线（H 为全屏高/unit）。iOS 若用 Canvas 可用 `Path` + `.stroke(lineWidth: 0.6*u)`；这些线会延伸到全屏，安全区外也保留。[S]
4. 四角金线：`#D9B470@33.3%`，1.3u；四角内缩 7u，水平/垂直各画 26u（L 形）。用全屏高 `H` 计算底角。[S]
5. 视觉核对：截图 `01-home/03-table` 左上角距屏幕 (7u,7u) 处有 L 金线；背景底部渐深近黑绿。[M]

### 5.2 Header（仅牌桌/大厅；首页无）

- 背景：`#061F17@86.7%` 从画布 `y=0` 到 `34u`（全宽），底部 `y=33.4..34.2u` 画 0.8u `#E8C477@20%` 线。若状态栏区域用 `#0A3324`，则 Header 紧接在 `safeTop` 下方开始，全屏坐标 `[safeTop, safeTop+34u]`。[S][D]
- 左胶囊：`x=8..62u, y=5..29u`（r=12u）；底 `#204435@60%`，边 `#E8C477@40%` 1.1u；字 11u bold `#E8C477` 居中 `(35,17)`。
  - 单机：文案「大厅」；`!settled` 时可点 → 离开牌桌确认框（§6.5）。结算态不注册命中（视觉仍在，被结算遮罩压暗）。[S]
  - 联网：文案「离开」；`!settled` 可点 → 离开房间确认框（阶段2）。[S]
- 右胶囊：`x=326..392u, y=5..29u`（r=12u）。
  - 单机：`托管`（关）：底 `#204435@60%`、边 `#E8C477@40%`、字金；`托管中`（开）：底 `#E8C477`、边 `#FFE7A8`、字 `#173526`。`!settled` 时可点切换；结算态不注册命中。[S]
  - 联网：显示 `房间 XXXX`（`state.room_code`，仅在线表有）；无托管按钮。[S]
- 中：`第 {round} 局 · 剩 {wall_left} 张`，12.5u bold `#FFE9B8`，中心 `(200,17)`；`round` 缺省 1，`wall_left` 缺省 0。`wall_left` 来自 `state.wall_left`（牌墙剩余张数，含杠后补牌消耗；结算流局时为 0）。[S][B]

### 5.3 Busy 胶囊与 Flash Toast

**Busy**（`busy==true` 时绘制，画在全部内容之上，包括结算/浮层；Android `drawBusy` 在牌桌/首页/大厅都会调用）：

- 文案：`busyText` 优先；否则 `managed ? "托管中…" : "思考中…"`。首页开始游戏 `busyText="正在发牌…"`；再来一局 `busyText="正在洗牌…"`；其他 `act`/`auto_step`/`ai_step` 无文案 → 默认；联网连接 `"正在连接…"`（阶段2）。
- 胶囊：中心 x=200，`y=42..64u`（高 22u），文字宽 + 28u 内边距，r=11u；底 `#071F17@80%`，边 `#E8C477@53%` 1.1u；字 11u bold `#E8C477`，中心 `(200,53)`。
- 行为：`busy` 期间不接受任何点击（Android `onTouchEvent` 顶部 `if (busy) return true`；结算详情滚动的 DOWN 在更前，但 MOVE 中无 busy 判断——可忽略此边界）。错误/成功返回后立即消失。[S]

**Flash Toast**（`flash` 未过期时绘制，画在 Busy 之后，即最上层）：

- 文案 `fitText(msg, 320u)`；字 11u regular `#FFFFFF`，居中 `(200,84)`；宽=文字宽+28u，高 24u（`y=72..96u`），r=12u；底 `#8A2921@93.3%`，边 `#E8C477` 1.1u。
- 持续 3200ms；每次新 `flash` 覆盖并重新计时；不拦截点击、不移动布局；iOS 用覆盖层 `allowsHitTesting(false)` + 自动消失；若做无障碍可用 `AccessibilityNotification.Announcement` 播报。[S][D]
- 触发文案：`出错了：{bridge 错误}`；`最多只能选3张`；`三张牌必须同一花色`；`请选择3张同花色牌`；`手牌状态已变化，请重新选择`；`连接失败：…`；`连接状态异常：…`；`地址、端口、昵称都要填`（阶段2）；`契约自检通过/失败…`（debug）；`联网对战将在后续版本开放`（iOS 阶段1 建议，[D]）。

---

## 6. 首页（Home）

### 6.1 布局（全屏画布；无 Header；内容随 DH 垂直分布）

| 元素 | 位置/尺寸（设计单位） | 证据 |
|---|---|---|
| 牌扇 | 5 张 `tile id=18..22`（一万..五万），尺寸 54×72u，中心 `rx=200+(i−2)×44`、`ry=DH×0.205−|i−2|×5`，旋转 `(i−2)×8°`（−16/−8/0/8/16°），围绕各自中心旋转；按 i=0→4 顺序画（五万在最上）。 | [S][M] |
| 主标题 | 「川麻血战」50u 衬线 bold 金 `#E8C477`，中心 `(200, DH×0.355)`；先画 `#000000@60%` 投影于 `(200, DH×0.355+2.5)`。 | [S][M] |
| 副标题 | 「血战到底 · 单机 / 联网对战」13u 衬线 regular `#FFE9B8`，中心 `(200, DH×0.355+42)`。 | [S][M] |
| 说明 | 「三家电脑 · 累计记分 · 12 位档案对手」10u 无衬线 regular `#B7D1BE`，中心 `(200, DH×0.355+62)`。 | [S][M] |
| 单机对战 | 矩形 `x=92..308, y=DH×0.50 .. +58`，r=16；渐变 `#FFE08A→#C18A2E`；边框 `#FFF0BE` 2u；高光白 13% `x+5..x−5, y+4..y+16` r=10；字 22u 衬线 bold `#1D2A1C`。 | [S][M] |
| 联网对战 | `x=92..308, y=by1+14 .. +50`（by1=DH×0.5+58），r=15；渐变 `#2E8B62→#15553C`；金边 1.8u；字 20u 衬线 bold 金。 | [S][M] |
| 难度胶囊 | `x=130..270, y=sy0 .. +36`，r=18；`sy0 = oy1+16`（oy1=联网按钮底）；底 `#204435@60%`，边 `#E8C477@40%` 1.1u；字 12.5u bold 金：`电脑难度：{简单|普通|困难}`。 | [S][M] |
| 换三张胶囊 | 同尺寸，`y=sy0+44`；文案 `换三张：开` 或 `换三张：关`。开：底 `#204435@60%`、边 `#E8C477`（100%）、字金；关：底 `#20332A@53%`、边 `#E8C477@40%`、字 `#B7D1BE`。 | [S][M] |
| 玩法说明胶囊 | 同尺寸，`y=sy0+88`；底/边同难度；字 `玩法说明` 金。 | [S][M] |
| 页脚 | 两行 9u regular `#CFE0D4@60%`，中心 `(200, DH−18)` 与 `(200, DH−36)`：上行版本/素材说明，下行「一桌三人不变 · 下一局按胡牌顺序轮庄」。 | [S][M] |

**390×844 参考值（pt，全屏坐标；u=0.975，safeTop=47，DH=782.56）** [D]：

- 牌扇中心 y≈203.4 pt（左右端 193.7/198.5/203.4），x≈109.2/152.1/195.0/237.9/280.8 pt；牌 52.65×70.2 pt。
- 主标题中心 y≈317.9 pt；副标题≈358.8 pt；说明≈378.3 pt。
- 单机按钮：x 89.7–300.3 pt，y 428.5–485.1 pt（h 56.55 pt）。
- 联网按钮：y 498.7–547.5 pt（h 48.75 pt）。
- 三胶囊：x 126.75–263.25 pt；y 563.1–598.2 / 606.0–641.1 / 648.9–684.0 pt（h 35.1 pt，间距 7.8 pt）。
- 页脚：y≈792.5 pt（版本行）与 775.0 pt（轮庄行）；安全区底 810 pt。

> **紧凑档 375×667**（DH=690.13，u=0.9375，safeTop=20）：牌扇中心 y≈152.6 pt；主标题中心≈249.7 pt；单机按钮 y 343.5–397.9 pt；联网按钮 y 411.0–457.9 pt；三胶囊 y 472.9–506.6 / 514.1–547.9 / 555.4–589.1 pt（每行 +41.25 pt）；页脚版本行 650.1 pt、轮庄行 633.3 pt。全部在 667 pt 内，无需滚动。[D]

### 6.2 控件、动作、禁用条件

| 控件 | 命中矩形（设计单位） | 动作 | 禁用/前置 | 状态/反馈 | 日志 |
|---|---|---|---|---|---|
| 单机对战 | 92..308, DH×0.5..+58 | `onStartGame`：`busy=true`、`busyText="正在发牌…"`；`create_table(dataDir, levelString, seed=-1, exchangeThree)`；成功后 `route=.table, state=新state, selected=nil, settleSubroute=.summary, managed=false`；失败 `flash("出错了："+msg)`、恢复首页 | `busy` 时忽略；无其他禁用 | 按下可加 0.97 缩放/亮度反馈 [D]；成功立即显示定缺/换三张浮层 | `START_GAME level=… exchange=… seed=-1` |
| 联网对战 | 92..308, oy0..+50 | 阶段2：打开连接对话框（地址/端口/昵称 → `online_connect` → 大厅）。**iOS 阶段1**：建议保留按钮外观，点击 `flash("联网对战将在后续版本开放")`；或由构建开关隐藏。**不得**调用不存在的 bridge 接口 | `busy`；阶段1 恒为“未开放”提示 | — | `ONLINE_BLOCKED`（[D]） |
| 难度胶囊 | 130..270, sy0..+36 | `onPickLevel` → 弹难度选择（§6.3）；选择后更新 `aiLevel`（0 简单/1 普通/2 困难）、持久化、刷新胶囊文字；不调用 bridge；取消不变 | `busy` 时忽略（Android 未显式判 busy；建议统一） | 当前项带选中标记；选择即刻生效（下一次「单机对战」才用新难度） | `PICK_LEVEL easy/normal/hard` |
| 换三张胶囊 | 130..270, sy0+44..+36 | `onToggleExchangeThree`：取反、持久化、刷新胶囊（开：金边/金字；关：暗底/灰字）；不调用 bridge，不影响已开局对局 | `busy` | 无 toast（Android）；可加轻微触感 [D] | `TOGGLE_EXCHANGE on=true/false` |
| 玩法说明胶囊 | 130..270, sy0+88..+36 | `onShowRules` → 弹玩法说明（§6.4） | `busy` | — | — |
| 返回键/系统返回 | — | 首页无操作（Android `handleBack` 返回 false → 交给系统退出 App）；iOS 无系统返回，上滑回主屏即退出；无需实现 | — | — | — |

**持久化**：`aiLevel` 默认 1（普通），`exchangeThree` 默认 false；对应 Android SharedPreferences `"mjpilot"` 的 `ai_level`（Int 0..2，非法回退 1）与 `exchange_three`（Bool）。iOS 用 `UserDefaults.standard` 同名/同语义键；启动读取并夹取 0..2；写入即生效。[S][D]

### 6.3 难度选择

- Android：`AlertDialog` 标题「电脑难度」，`setSingleChoiceItems(["简单","普通","困难"], aiLevel)`；点任一项 → 更新 `aiLevel`、写偏好、`view.setAiLevelName`、dismiss；`取消` 关闭。[S]
- iOS 建议 [D]：`confirmationDialog("电脑难度", isPresented:, titleVisibility: .visible)` + 三个按钮（当前项带 `checkmark` 或 `确认勾` 标识）；或自定义底部 sheet 保持金/绿视觉（推荐自定义，与游戏风格一致：圆角面板 `#0D3728`、金标题、三行选项）。点当前项也直接关闭即可。`取消` 按钮 `.cancel`。
- 文案：简单/普通/困难；传给 bridge 的 `level`：`easy/normal/hard`；仅影响 AI 算力与预算，风格跟档案；`default normal`。[S]

### 6.4 玩法说明（规范文案，原样使用）

标题：**玩法说明**；正文（`MainActivity.onShowRules`，[S]）：

```text
【血战到底】
· 四人各自为战，胡牌后继续打到三家胡牌或牌墙摸完。
· 开局先定缺：缺哪一门，缺门牌不能碰、杠；摸到缺门牌可暂留，但通常优先打出。
· 换三张（主页可开）：每局发牌后先各选3张同花色牌，四家按逆时针同时交换（交给下家），再进入定缺；换到的牌会影响定缺决策。
· 番型：平胡0番、大对子1番、清一色2番、七对2番、根+1番，封顶3番；自摸+1分。
· 杠：暗杠 2分/家，贴杠 1分/家，直杠 2分（点杠者付）；贴杠可被抢杠胡。
· 一炮多响：同一张弃牌可同时点炮给 2~3 家；点炮者分别赔付。
· 流局：先查花猪（缺门牌未打完，8分/家），再查叫（未听者按听牌者理论最大番赔付，并退回本局开杠所得）。
· 听牌但没胡（荒庄）的玩家保留杠分；没胡且没上听才退杠分。
· 持续游戏：上一局最先胡牌者做庄；若出现一炮双响/三响，则由点炮者做庄；流局连庄。
· 操作：点牌选中，再点一次打出；碰/杠/胡/过 用弹出按钮；不喜欢可点右上角「托管」。
```

- 按钮：`知道了`（关闭）。iOS 用 sheet/自定义弹层：标题衬线金 22u 左右、正文 `#FFF4D8` 14–15 pt、行距 1.35、可滚动；底部金色按钮「知道了」。不要逐字截断；窗口窄时自动换行。[D]
- 该文案是**产品文案**，不在 bridge 中；若规则改动（如封顶、杠分）需同步改这里（并考虑从规则/版本说明生成）。[S]

### 6.5 离开牌桌确认（牌桌左上「大厅」）

- Android：`AlertDialog` 标题「离开牌桌」；正文「当前牌局不会保留，确定返回大厅吗？」；按钮：`返回大厅`（点击 → `view.goHome()`，不调用 bridge）、`继续打牌`（取消）。[S]
- iOS：`.alert("离开牌桌", isPresented:)`；`返回大厅` 用 `.destructive`；`继续打牌` 用 `.cancel`。确认后：取消所有定时器、`managed=false`、清空 `state/选中/浮层/结算子路由`、删除本地存档快照（§17.6）、`route=.home`。**不调用 bridge 的“关闭”接口**（不存在）；内存里的 `_TABLE` 保持到下次 `create_table` 覆盖即可。[S][D]
- 若产品希望用 `save_session` 做“退出可续”，需把文案改为“当前牌局已保存，下次可继续”，并保留存档；与 Android 文案/行为不同，列为可选增强，默认按 Android 语义（放弃）。[D]

---

## 7. 对局牌桌（Table）

### 7.1 绘制顺序（z 序）与派生状态

`onDraw` 顺序 [S]（iOS 用 `ZStack` 或 `Canvas` 分层；下面的层序即 z 序）：

1. `drawTableBg`（全屏渐变/光晕/暗纹/四角金线）
2. `drawHeader(settled)`
3. 计算底部锚点（§7.2）
4. 其他三家：`for seat in [2, 3, 1] { drawSeat(seat, window) }`（上家、左家、右家；顺序无重叠影响）
5. `drawCenter(window)`：毛毡 → 牌墙圆盘 → 四家牌河 → 当前弃牌大牌
6. `drawOwnArea(actions, window, settled)`：自己头像/名字/累计/徽章/刚出金晕 → 状态提示 → 操作按钮（响应/自摸/杠）→ 自己副露 → 自己手牌（或定缺/换三张放大手牌）→ 底部提示
7. 若 `window != nil`：`drawWindowCountdown`（倒计时文字+进度条+左下方 30×40 响应大牌）
8. 浮层（按此互斥优先级）：`exchangeOverlay → drawExchangeOverlay`；否则 `missOverlay → drawMissOverlay`；否则 `kongChooser → drawKongChooser`；否则若 `settled`：`review → drawSettleTableView`；否则 `detail → drawSettleDetail`；否则 `drawSettle`。**结算浮层会盖住第 4–7 步画出的牌桌；回看态则把牌桌本体露出，不画结算面板。**
9. `drawBusy` → `drawFlash`（最上层）

派生标志（见 §2.2）：`settled`、`actions`、`win = settled ? nil : state.window`、`exchangeOverlay`、`missOverlay`、`aiOnly`、`over`、`dealer`、`turn`、`lastDiscard`（仅 `!settled` 时用于金晕/名字；见 §7.3.5）。[S]

### 7.2 底部锚点与毛毡（所有座位布局的基础）

单位：设计单位；按顺序计算 [S]：

```text
handTop      = DH - 118
ownMeldBlock = meldDepth(packMelds(players[0].melds, span=400, tw=27.2, th=36.2667, gap=1.6), th=36.2667)
             = 0（无副露）或 lines*36.2667 + (lines-1)*2      // 1 行=36.2667；2 行=74.5333
meldTop      = handTop - (ownMeldBlock > 0 ? 4 + ownMeldBlock : 0)
actionBottom = meldTop - 8
actionTop    = actionBottom - 40
statusY      = actionTop - 18
sideBottom   = statusY - 18
matBottom    = min(DH * 0.68, statusY - 26)
if matBottom < 360: matBottom = max(330, statusY - 20)       // 仅超短屏触发
matTop       = max(240, topBlockBottom() + 4)
centerY      = (matTop + matBottom) / 2
topBlockBottom = 130 + topHandDepth + (topMeldDepth > 0 ? 4 + topMeldDepth : 0)
                 // 上家（座位 2）手牌/副露按 §7.4 排出的实际高度；典型 2 行手牌+1 行副露=236 → matTop=240
```

- `topHandDepth = lines*33.333 + (lines-1)*2`；`topMeldDepth` 同理。上家手牌 ≤9 张为 1 行（33.33），10–14 张为 2 行（68.67）；上家副露通常 1 行（33.33），极端 2 行（68.67）。`topBlockBottom = 130 + 手牌高 + (副露高>0 ? 4+副露高 : 0)`：2 行手牌+1 行副露 = 236.0 → `matTop=240`；1 行手牌+2 行副露 = 236.0 → 240；**只有 2 行手牌+2 行副露 = 271.33 → `matTop=275.33`**（其余 ≤236 → 240）。**毛毡顶边不是写死的 240**，而是随上家副露下行，防止压住上家牌。[S]
- 自己副露 0 行 / 1 行 / 2 行的锚点差异见下表。自己副露行数由 `packMelds(players[0].melds, 400u, 27.2, 36.2667, 1.6)` 贪心换行决定（整组换行，不拆组；最多 2 行；4 个杠类可能到 2 行）。[S]

**390×844 参考（u=0.975，safeTop=47，DH=782.56；设计单位 / 全屏 pt）** [D]：

| 自己的副露 | handTop | meldTop | actionTop | actionBottom | statusY | sideBottom | 左右家 sideSpan | matBottom | centerY（matTop=240） | 当前弃牌大牌高 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 行 | 664.56 | 664.56 | 616.56 | 656.56 | 598.56 | 580.56 | 392.56 | 532.14 | 386.07 | 58.00 |
| 1 行（截图常见） | 664.56 | 624.30 | 576.30 | 616.30 | 558.30 | 540.30 | 352.30 | 532.14 | 386.07 | 58.00 |
| 2 行（4 个杠类） | 664.56 | 586.03 | 538.03 | 578.03 | 520.03 | 502.03 | 314.03 | 494.03 | 367.01 | 44.01 |

对应 pt：handTop 恒 694.95；1 行时 actionTop 608.89、statusY 591.34、matBottom 565.84、matTop（240）281.00、centerY 423.42；0 行时 actionTop 648.15、statusY 630.60；2 行时 actionTop 571.58、statusY 554.03、matBottom 528.68、centerY 404.83（matTop 仍 281.00）；底部提示中心 786.6 pt；自己头像中心 x=23.4 pt。**Swift 实现应直接用公式；上表只用于单测断言/截图复核。**

**紧凑档 375×667（DH=690.13，u=0.9375，safeTop=20）** [D]：0 行：statusY=506.13、matBottom=469.29、centerY=354.64、弃牌高 31.64；1 行：statusY=465.87、matBottom=439.87、centerY=339.94、弃牌高 24.00；2 行：statusY=427.60、matBottom=401.60、centerY=320.80、弃牌高 24.00。毛毡仅剩约 160–200u 高；见 §20 紧凑档专项风险。

### 7.3 四家座位、头像、名字、分数、徽章、金晕

#### 7.3.1 坐标/旋转总表（设计单位）

| 座位 | 方位/称谓 | 头像中心 / r | 旋转（牌局部→屏幕） | 手牌锚点 `(anchorX, anchorY)` | 沿边可用 `span` | 手牌/副露牌尺寸 |
|---|---|---|---|---|---|---|
| 0 | 下 / 你（东） | `(24, statusY)`，r=13.5 | 0° | 不作为“座位锚点”；手牌居中 `x=200`，顶 `handTop` | 手牌总宽 ≤397.6 居中；副露 span=400 | 手牌/副露 **27.2×36.2667**；普通间距 0.8 |
| 1 | 右 / 南（下家） | `(356, 132)`，r=22 | **−90°** | `(396, (188+sideBottom)/2)` | `sideSpan = max(60, sideBottom−188)` | 25×33.333；间距 1.6 |
| 2 | 上 / 西（对家） | `(200, 74)`，r=22 | **180°** | `(200, 130)` | `TOP_SPAN=260` | 25×33.333；间距 1.6 |
| 3 | 左 / 北（上家） | `(44, 132)`，r=22 | **+90°** | `(4, (188+sideBottom)/2)` | `sideSpan` | 25×33.333；间距 1.6 |

- `SEAT_CN = ["东","南","西","北"]` 仅用于结算详情标题（"南 · 何叔" 等）；牌桌上只显示昵称（你是「你」）。昵称来自 `players[seat].nick`（自己固定「你」）。[S][B]
- 旋转语义：Android `Canvas.rotate(deg)` 正角为屏幕顺时针；SwiftUI `.rotationEffect(.degrees(deg))` 同向；UIKit `CGAffineTransform(rotationAngle:)` 在 y 向下的坐标里也同向。**牌顶始终朝向桌心**：你 0°、右家 −90°、上家 180°、左家 +90°。[S][M]
- 旋转后屏幕位置（用于自测）：上家手牌在 y=130 起向下排，屏幕右→左为手牌正序；左家手牌在 x=4..37.33 列（靠边），屏幕自上而下为正序，副露在其右（靠桌心，x≈41.33..74.67）；右家手牌在 x=362.67..396 列，屏幕自下而上为正序，副露在其左（x≈325.33..358.67）。[S][M]
- 牌河、毛毡不旋转；牌河逻辑与旋转无关（§7.6.2）。

#### 7.3.2 头像

- 圆底：座位渐变（§4.1 C），线性对角；头/肩剪影 `#FFF4DA@91%`：头圆中心 `(cx, cy−0.22r)`，半径 `0.30r`；肩椭圆 `x=cx±0.72r, y=cy+0.18r .. cy+1.45r`，裁剪在头像圆内。[S]
- 边框：
  - `active`：外晕圆 `#FFE08A@33%` 描边 5.5u、半径 `r+1.5`；主描边 `#F2CB78` 2.4u、半径 r。
  - 非 active：`#B48A4B@80%` 1.6u、半径 r。
  - `active` 判定 [S]：其他三家 `!over && turn == seat`，或响应窗口 `window.from == seat`（刚打出被响应牌的人也算活跃）；自己 `!over && !settled && actions 非空`（定缺/换三张/窗口/你的回合都算；`ai_only`、等待中不算）。注意 `turn` 在窗口态可能仍等于 `from`（如 seed 7 的 `turn=3, from=3`）；不要用 `turn` 判断窗口高亮，用 `window.from`。
- 庄家角标：若 `dealer == seat`，在头像左上 `(cx − 0.78r, cy − 0.72r)` 画半径 8.4u 金圆 `#E8C477`，字「庄」10.5u bold `#1C2C1C`（中心微调 +0.3u）。自己的庄标同理：r=13.5 → 偏移 (−10.53,−9.72)u。（截图 03：右家何叔头像左上金圆“庄”；13-review：你的头像左上“庄”。）[S][M]

#### 7.3.3 名字与分数

- 其他三家：
  - 昵称：12u bold；`lastDiscarder ? #E8C477 : #FFF4D8`；居中于 `(ax, ayName)`：上家 `(200,103)`；左右 `(44|356,161)`。
  - 分数胶囊：文字 10.5u bold；`score>0 → "#E8C477"` 且前缀 `+`；`score<0 → "#FF9C8E"`（自带负号）；`score==0 → "#B7D1BE"`，显示 `"0"`（不加 +）。胶囊：宽 = 文字宽 + 12u，高 16u，圆角 8u，居中 `(ax, ayScore)`（上家 119；左右 177）；底 `#000000@40%`。`score = players[seat].score`（= 累计分 `totals[seat]`，跨局累加；首局为 0）。[S][B][M]
- 自己：
  - 昵称固定「你」：12u bold `#FFF4D8`（刚出牌 `#E8C477`），左对齐 `x=92`，垂直中心 `statusY−8`。
  - 累计：`"累计 " + (score>=0 ? "+" : "") + score`，9.5u regular 金 `#E8C477`，左对齐 `x=92`，垂直中心 `statusY+8`；始终带符号（0 → `累计 +0`；负 → `累计 -17`）。**注意自己用「累计 ±N」文案而非分数胶囊**；其他三家胶囊只有数字（如 `+27`、`-4`、`0`）。[S][M]
  - 自己刚出牌（`last_discard.seat==0`）时同样有金晕+金色名字；实际单机中自己的弃牌通常会被随后的电脑行牌覆盖，较难看到，但仍应实现。[S]

#### 7.3.4 定缺 / 已胡徽章（四家统一 14u）

- 内容与配色：
  - `won == true` → 文案「已胡」；底 `#1F6B46@80%`；字 `#FFE8A3`。
  - 否则 `missing ∈ {0,1,2}` → 文案 `缺条 / 缺筒 / 缺万`；底 `#1D4265@80%`；字 `#CBE6FF`。
  - 否则（`won=false` 且 `missing=-1`）不画。
- 形状：文字 14u bold；宽 `w = textWidth + 14×1.1`（+15.4u）；高 `2×hh`，`hh = 14×0.86 = 12.04u`；胶囊圆角 `hh`；金边 `#E8C477@80%` 1.2u（`size≥13` 才描边）。两字中文实测宽约 43.4u（78 px@720），即约 `43.4×24.1u`。[S][M]
- 锚点（`hw = w/2`，`hh = 12.04`）：
  - 上家（2）：`cx = 200 + 22 + 6 + hw = 228 + hw`，`cy = 74`（头像右侧、同一水平线；左缘固定在 x=228，宽自适应向右）。
  - 左家（3）：`cx = 44`，`cy = 132 − 22 − 4 − hh = 93.96`（头像正上方，水平居中于头像）。
  - 右家（1）：`cx = 356`，`cy = 93.96`。
  - 自己（0）：`cx = 24 + 13.5 + 6 + hw = 43.5 + hw`，`cy = statusY`（头像右侧同一水平线；左缘 43.5，右缘 43.5+w）。名字/累计从 x=92 起，至少留约 5u 间隙。
- 截图核对：03-table 中自己「缺条」蓝底金边约 x=80..156 px → 43.3u 宽，中心 ≈65.2u；上家「缺筒」中心 ≈249.4u；与公式一致。[M]
- 徽章只表达状态，不可点击。[S]

#### 7.3.5 刚出牌者高亮（弃牌金晕）

- 条件：`!settled && last_discard != null && 0 ≤ last_discard.tile < 27 && last_discard.seat == seat`。`last_discard` 是「仍在牌河里的最新一张弃牌」；被碰/杠/胡取走后 bridge 返回 `null` → 不亮。[S][B]
- 表现：在该玩家头像外画 `#FFD76A@18.8%` 圆（半径 r+7）与 `#FFD76A` 2.6u 描边圆（半径 r+3.6），再正常画头像；昵称改金色 `#E8C477`。其他不变。**毛毡里被响应的那张牌本身不描边**（`highlightLastRiver` 为空实现）。[S]
- 窗口态：金晕画在 `window.from` 的玩家上（因为 `last_discard` 即该弃牌）；同时左上大牌与操作栏左侧响应大牌显示 `window.tile`（§7.6.4、§10.2）。[S][M]
- 结算态：即使 `last_discard` 非空，也不画金晕/不变金名（`isLastDiscarder` 返回 false）；但 `drawLastDiscard` 大牌仍可能显示（取决于数据；见 §15）。[S][B]

### 7.4 手牌 / 副露的统一排布与绘制

#### 7.4.1 槽位（TileSlot）

```swift
struct TileSlot { let tile: Int; let index: Int; let face: Bool; let win: Bool; let drawn: Bool }
```

- **自己** `ownHandSlots` [S]：
  1. `state.hand`（升序手牌，已排除刚摸的 `drawn`）→ 每张 `(tile, index=i, face=true, win=false, drawn=false)`；
  2. 若 `drawn >= 0` → 追加 `(drawn, index=hand.count, face=true, win=false, drawn=true)`；
  3. 若 `players[0].won && 0 ≤ players[0].win_tile < 27` → 追加 `(win_tile, index=-1, face=true, win=true, drawn=false)`。
  - 自己手牌**永远单行**，不换行；x 居中 200；`y = handTop`；选中牌 `y −= 8`。
  - 间距：首张无间距；其后每张 `ownSlotGap(slot) = 0.8 + (slot.drawn ? 6.4 : 0) + (slot.win ? 4 : 0)`。所以：普通相邻 0.8；摸牌与其左邻 7.2；胡牌张与其左邻 4.8。
  - 宽度：`total = 27.2×n + Σ gaps`；`x0 = 200 − total/2`。典型值：庄家起手 14 张（无 drawn）391.2u；13 张+摸 1 张 397.6u；13 张+胡牌张 395.2u；胡牌时若含副露则槽位更少（如 hand 4 张 + 胡牌张 = 5 槽 → `5×27.2 + 3×0.8 + 4.8 = 143.2u`，即 `ai_only` 自摸样例 `hand=[20,20,20,25], win_tile=25` 的显示宽度）。**最大 397.6u，左右各余 1.2u**，必须按公式居中，不能加额外左右 padding，否则会溢出。
  - 绘制每槽：`win` → `drawTile(shadow=true)` + `markWinningTile`；否则 `drawTile(shadow=true)`；若 `sel`（`!settled && index ≥ 0 && index == selected`）→ 淡金 `#FFD76A` 2u 描边（外扩 1.2u、圆角 5u）——注意描边用的是 `0xFFFFD76A` 全不透明，虽名为“淡金”；若 `slot.drawn` → `#FFE08A@67%` 1.3u 描边（外扩 0.8u）。`win` 槽不与选中/摸牌描边叠加（drawn 与 win 不会同时存在）。
  - 命中：`sel` 之前用实际绘制矩形 `(tx, ty)`（选中时 y 已上浮 8u）注册 `index/tile`；仅当 `!settled && !missOverlay && !exchangeOverlay && !kongChooser && actions.contains("discard") && slot.index >= 0`。因此**胡牌张、胡后回放、响应窗口（无 discard）、托管/浮层/结算时都不能点手牌**。[S]
- **其他三家** `otherHandSlots(pl)` [S]：
  1. `hand_count` 张牌背（`max(0, hand_count)`；Android 上限 14）；`face=false, win=false`；
  2. 若 `pl.won && 0 ≤ win_tile < 27` → 追加 1 张明牌 `face=true, win=true, drawn=false`（参与行宽与换行计算）。
  - 只有胡牌张明牌；其余不公开。已胡玩家的 `hand_count` 是剩余手牌数（不含副露、不含已取出的胡牌张）；例：点炮胡 `hand_count=10`，显示 10 背 + 1 明胡牌张；自摸胡 seed 100 例 `hand_count=4`，显示 4 背 + 1 明胡牌张。[S][B]

#### 7.4.2 自动换行算法 `layoutSlots(slots, span)`（其他三家，自己不用）

```swift
func gapsBefore(_ s: TileSlot) -> CGFloat { 1.6 + (s.drawn ? 6.4 : 0) + (s.win ? 4 : 0) } // 其他家 drawn 恒 false
func slotsWidth(_ slots: [TileSlot], _ from: Int, _ to: Int) -> CGFloat {
    guard to > from else { return 0 }
    var w = 25.0
    for i in (from + 1)..<to { w += gapsBefore(slots[i]) + 25.0 }
    return w
}
func layoutSlots(_ slots: [TileSlot], span: CGFloat) -> [[TileSlot]] {
    let total = slots.count; if total == 0 { return [] }
    var per = total
    for nLines in 1...total {
        let candidate = (total + nLines - 1) / nLines          // ceil(total/nLines)
        var ok = true
        for li in 0..<nLines {
            let from = li * candidate, to = min(total, from + candidate)
            if from < to && slotsWidth(slots, from, to) > span + 0.001 { ok = false; break }
        }
        if ok { per = candidate; break }
    }
    return stride(from: 0, to: total, by: per).map { Array(slots[$0..<min(total, $0 + per)]) }
}
```

- 直观：**尽量少行、行内尽量均衡**；每行 `ceil(total/nLines)` 张。上家 `span=260` → ≤9 张 1 行，10–14 张 2 行均衡（13→7+6，14→7+7，10→5+5，11→6+5，12→6+6）。左右家 `span=sideSpan`：见下。若全部行都放不下（极端短屏），`per=total` 为单行溢出；正常 iPhone 不触发。[S]
- 左右家换行阈值（其他家标准牌）：`n` 个槽（含末尾可能的胡牌张槽）的单行宽 `W(n) = 26.6n − 1.6 + (含胡牌张 ? 4 : 0)`。常用值：8 槽 211.2（含胡 215.2）、9 槽 237.8（241.8）、10 槽 264.4（268.4）、11 槽 291.0（295.0）、12 槽 317.6（321.6）、13 槽 344.2（348.2）、14 槽 370.8（374.8）。`layoutSlots` 实际按“槽位序列逐行求和”判定；下表为按槽位数得到的容量结论（普通/含胡牌张两种边界已在备注）：
  - 390×844、自己 **0 行**副露：`span=392.56` → 14 槽也单行（374.8 ≤392.56）。
  - 自己 **1 行**副露：`span=352.30` → ≤13 槽单行（13 槽含胡=348.2 也单行）；**14 槽（13 张+胡牌张=374.8）→ 两行 7+7**。
  - 自己 **2 行**副露：`span=314.03` → **≤11 槽单行**（11 槽含胡=295.0）；**≥12 槽两行**（12 槽=317.6>314.03；12 槽含胡=321.6；13→7+6；14→7+7）。实际常驻的 10–11 槽（1–2 组副露）仍单行，只有 12+ 槽（无副露手牌 12+ 或胡牌张）才两行。
  - 紧凑 375×667：自己 0 行 `span=300.13` → ≤11 槽单行，≥12 槽两行；自己 1 行 `span=259.87` → ≤9 槽单行（9 槽含胡=241.8），≥10 槽两行；自己 2 行 `span=221.6` → ≤8 槽单行（8 槽含胡=215.2），≥9 槽两行。
  - **判定必须用算法，不要手写容量表**；`slotsWidth` 对含摸牌/胡牌张的额外间距逐槽求和，`drawn` 对别人恒 false。
- 其他家手牌绘制（局部坐标）：`for li`: `w=slotsWidth(line)`、`x=−w/2`、`y=−TH − li×(TH+2)`；`k>0` 时 `x += gapsBefore(slot)`；画牌背或胡牌明牌（金框+胡角标）；`x += 25`。局部 `−y` 朝桌心、`+y` 朝本家底边。[S]

#### 7.4.3 副露分组、宽度、换行

- 组内张数：`pung`=3；`kong_add`=4；`kong_direct`=4；`kong_an`=4；其他=4。[S]
- 组宽 `meldGroupWidth(kind, tw, th, gap)`：
  - `pung`：`3tw + 2gap`
  - `kong_add`：`3tw + 2gap`（第四张叠在内部，不增宽，见下）
  - `kong_direct`：`3tw + th + 3gap`（一张横放占 th）
  - 其他（含 `kong_an`）：`4tw + 3gap`
  - 标准（25/33.333/1.6）：碰 78.2、补杠 78.2、打杠 105.6、暗杠 103.2。自己（27.2/36.2667/1.6）：碰/补杠 84.8、打杠 122.667、暗杠 113.6。[S]
- 换行 `packMelds(melds, span, tw, th, gap)`：贪心按输入顺序整组入行；`cur` 非空且 `w + GROUP_GAP + gw > span + 0.001` → 开新行；否则 `w += cur.isEmpty ? gw : GROUP_GAP + gw`。不拆组；最多 2 行（极端短屏单组超 span 的 0.85× 兜底在现行源码中已不存在——现行 `packMelds` 只换行不缩放；若单组>span 会溢出，正常 iPhone 不触发）。[S]
- 行宽 `meldLinesWidth = Σ gw + 3.5×(n−1)`；行高 `th`；多行时后续行向桌心方向偏移 `th + 2`。
- 自己副露：`packMelds(players[0].melds, 400, 27.2, 36.2667, 1.6)`；居中 x=200；从 `meldTop` 起向**上**（桌心方向）排：第 li 行顶 y = `meldTop − li×(36.2667+2)`；组内 tile gap 仍 1.6；组间 3.5。**数据源用 `players[0].melds`**（含 `from`，打杠横放来源所需；现行 `me.melds` 也带 `from`，但以 `players[0]` 为准，与 Android 一致）。[S]
- 其他三家：`packMelds(pl.melds, span, 25, 33.333, 1.6)`；局部居中；局部 `y = −(handDepth + 4 + th) − li×(th+2)`，`handDepth = 手牌实际行高`；`x = −行宽/2`，逐组 `drawMeldGroup`，组间 +3.5。旋转/锚点见 §7.3.1。[S]
- 典型容量（标准牌、上家 span=260）：3 个碰（241.6）1 行；4 个碰（323.3）→ 2 行（贪心 3+1）；2 碰+1 暗杠（`78.2+3.5+78.2+3.5+103.2=263.1`）→ 2 行（2+1）；1 打杠+1 暗杠+1 碰（`105.6+3.5+103.2+3.5+78.2=294.0`）→ 2 行（2+1）；4 个暗杠（`4×103.2+3×3.5=423.3`）→ 2 行。左右家 span 352/314 时多数组合 1 行；4 个暗杠 423.3 >392 → 2 行。[S]

#### 7.4.4 各杠型的副露绘制（局部坐标；四家与结算共用，结算整体缩放）

**碰 `pung`**：三张正面同牌，`x + k×(tw+gap)`，`k=0..2`，同顶同底，无描边无阴影。[S]

**补杠 / 贴杠 `kong_add`**（design/18 已实现）[S]：

1. 先画前三张正面刻子：`x + k×(tw+gap)`，`k=0..2`。
2. 第四张正面牌：`ox = x + 1.5×tw + 1.5×gap`；`oy = y`，宽高 `tw×th`（与前三张同顶同底）。
3. 第四张完全不透明：先以 `rad = tw×0.10` 填圆角矩形 `(ox, y, tw, th)`，颜色 **牌桌 `#0E4733` / 结算 `#0C3626`**；不透明、不用 alpha/半透明遮罩；再画第四张牌面（无阴影）。
4. 深棕外描边：`darkW = 0.8×(tw/25)`；矩形 `(ox−darkW, y−darkW, tw+2darkW, th+2darkW)`，圆角 `rad+darkW`，色 `#3A2716`，线宽 `darkW`。
5. 金描边：`goldW = 1.4×(tw/25)`；矩形 `(ox−0.2goldW, y−0.2goldW, tw+0.4goldW, th+0.4goldW)`，圆角 `rad`，色 `#E8C477`，线宽 `goldW`。
- 标准 tw=25：第四张相对组右移 39.9u；左右各覆盖第二、三张 11.7u（约 46.8% 牌宽）；组宽仍 78.2u。自己 tw=27.2：`ox` 相对 +43.36u，`darkW=0.8704`，`goldW=1.5232`，`rad=2.72`。结算按缩放后的 tw 同公式。
- 不做投影/阴影/透底；`from` 字段对 `kong_add` 无视觉作用。[S]
- 截图核对：12-kongs 右家（何叔）的补杠列可见第四张带金框叠在第二、三张接缝，底下牌面不透出。[M]

**打杠 / 直杠 `kong_direct`**（四张正面，其中一张按来源横放 90°）[S]：

```text
from = m.from; sideways = -1
if from >= 0 && from != ownerSeat:
    rel = ((from - ownerSeat) % 4 + 4) % 4
    rel == 1 → sideways = 3   // 来自下家（owner+1）：横放最右（第 4 位）
    rel == 2 → sideways = 1   // 来自对家（owner+2）：横放第 2 位（中间）
    rel == 3 → sideways = 0   // 来自上家（owner−1/owner+3）：横放最左（第 1 位）
// from==-1 或 from==ownerSeat → 不横放，四张全正放
cx = x
for s in 0..<4:
    if s == sideways:
        // 以中心 (cx + th/2, y + th − tw/2) 旋转 +90° 绘制 tw×th；包围盒 x∈[cx,cx+th], y∈[y+th−tw, y+th]（底边对齐）
        cx += th + gap
    else:
        drawTile(tile, cx, y, tw, th); cx += tw + gap
```

- 竖牌与横牌顶/底对齐：横牌底边 = 竖牌底边 `y+th`，横牌高度占 `tw`（所以横牌顶部比竖牌顶低 `th−tw=8.33u`）；组宽 `3tw+th+3gap`。对座位 0（你）：来源 seat1 下家→最右、seat2 对家→中间、seat3 上家→最左。其他座位按同一 `rel` 规则在各自局部坐标中排列后整体旋转。结算页 `drawMeldsLeft` 传 `ownerSeat=seat`，规则相同。[S][M：12-kongs 自己（座位 0）的 3万打杠来自座位 1 → 最右一张横放；上家/左家打杠也符合]
- 自己回合打出的杠若是 `kong_direct`，必然是响应窗口里对别人弃牌开的杠，`from`=该弃牌者。

**暗杠 `kong_an`**：前三张牌背 + 第 4 张明牌：`k=0..2` 画 `tile_back` 于 `x+k×(tw+gap)`，明牌画在 `x+3×(tw+gap)`；无描边无阴影；组宽 `4tw+3gap`。上家（旋转 180°）屏幕上表现为「明牌在最左、三张牌背在右」；左右家随旋转。截图 12-kongs 上家即为暗杠（左明右三背）。[S][M]

**结算行**（`drawPlayerTiles` 内 `drawMeldsLeft`）：与牌桌相同的 `drawMeldGroup`，但 `backing = #0C3626`、`tw/th/gap/groupGap` 为缩放后的值；`kong_add` 的 `scale=tw/25` 自动缩线宽。`pung/kong_an/kong_direct` 同规则。截图 05-settle 第 4 行王婶的暗杠为「三背一明」并带结算金框；第 2 行三妹有碰的金框。[S][M]

#### 7.4.5 胡牌张标记 `markWinningTile(x, y, w, h)`（局部坐标，随牌旋转/缩放）

- 金框：`#FFDD8C` 2.1u 描边，矩形外扩 1.2u，圆角 4.5u。
- 角标：`ms = clamp(w × 0.30, 4.8, 9)`；`bw = ms×1.7, bh = ms×1.35`；`bx = x + w − bw − 1.6`，`by = y + 1.6`；底 `#B07A25@90%` 圆角 3u；字 `#FFF6D8` bold `ms`，居中 `(bx+bw/2, by+bh/2)`。
- 牌宽 25 → ms=7.5，角标 12.75×10.125u；27.2 → ms=8.16，角标 13.87×11.0u；结算约 22.5 → ms=6.75。角标位于牌面右上角（局部坐标），随整牌旋转，因此上家角标会出现在屏幕左下方等，属预期（设计 17 §3.1）。[S][M]
- 使用位置：①其他三家已胡手牌末端明牌；②自己已胡手牌末端 `players[0].win_tile`；③结算行每位胡牌者 `settle.wins[seat].tile`。桌面/结算都保留该牌与「已胡」徽章到本局结束。[S]

### 7.5 自己区域（Own Area）

#### 7.5.1 头像行 / 状态行

- 自己头像 `(24, statusY)` r=13.5；`active` 判定见 §7.3.2（`!over && !settled && actions 非空`）；庄标、金晕规则同 §7.3。截图 03：`你` 头像在左，金边+外晕（轮到你出牌）；缺条徽章在头像右侧；「你」在 x=92；「累计 +6」在下；状态「轮到你出牌」中心约 x=240。[M]
- 状态提示（单行，`fitText(maxW=170u)`，中心 `(240, statusY)`，11.5u bold `#FFE9B8`）优先级 [S]：

| 条件（自上而下第一个命中） | 文案 |
|---|---|
| `settled && subroute == .review` | `终局牌桌 · 可复盘` |
| `settled`（其他子路由，虽被面板遮盖） | `本局已结束` |
| `win != nil` | `{fromNick} 打出 {tileName(window.tile)} · 可以碰/杠/胡` |
| `actions ∋ "discard"` | `轮到你出牌` |
| `actions ∋ "miss"` | `请选择缺门` |
| `ai_only == true` | `你已胡牌 · 其他玩家出牌中…` |
| 其他（含 `exchange`、等待电脑、`window==nil` 且无动作） | `等待其他玩家…` |

- 说明：窗口态文案固定为“可以碰/杠/胡”，即使实际 `actions` 只有 `["pung","pass"]` 或 `["win","pass"]`（截图 04 与源码一致）。如需按 `actions` 动态生成“可以碰/胡”等，属可选优化，须与产品确认后统一，不在 P0 默认范围。[S][M][D]
- `fromNick`：`players[window.from].nick`；`window.from` 非法时 `?`。`tileName(window.tile)` 见 §4.4。
- 交换浮层期间处于 else 分支 → 屏幕上方被压暗的 `等待其他玩家…` 可见（截图 02-exchange 可见）；定缺时 `actions=["miss"]` → `请选择缺门`（截图 02-miss）。[M]

#### 7.5.2 底部提示（中心 `(200, DH−24)`，单行；`fitText` 不截断短句）

| 条件（自上而下） | 文案 | 样式 |
|---|---|---|
| `exchangeOverlay` | `点选手牌选3张同花色 · 再点确定` | 10.5u bold `#FFD76A` |
| `missOverlay` | `对照花色张数 · 选一门作缺门` | 10.5u bold `#FFD76A` |
| `selected != nil && !settled` | `再点一次打出 {tileName(选中牌id)}` | 10.5u bold `#FFD76A` |
| `settled && subroute == .review` | `终局牌桌 · 点击下方返回结算` | 10u regular `#D7E8DA@60%` |
| `settled`（摘要/详情被面板遮盖） | `""`（不画） | — |
| 其他（出牌回合未选、等待、ai_only、窗口、托管） | `点牌选择 · 再点一次打出` | 10u regular `#D7E8DA@60%` |

> Android 在窗口态、`ai_only`、`kongChooser` 下仍显示默认提示“点牌选择 · 再点一次打出”（即使此时不可点牌）；这是源码行为。iOS 建议保持默认提示一致，或仅在 `actions∋discard && !managed && !kongChooser` 时显示该提示、其他状态留空——属可选 UX 优化，列 §20 待定。[S][D]

#### 7.5.3 操作栏（响应窗口 / 自摸 / 杠）

- 操作栏占位固定：`actionTop = meldTop − 8 − 40`，按钮视觉高 38u、宽 62u、间距 10u、圆角 10u、底部距 `actionBottom` 2u？——准确：按钮矩形为 `y=actionTop .. actionTop+38`，`actionBottom = actionTop+40`（按钮下方留 2u）。按钮组整体在 x=200 居中。详细按钮样式、选项顺序、倒计时见 §10（响应窗口）与 §11（自摸/杠）。[S]
- 没有可显示按钮时（`win==nil` 且 `actions` 不含 `win/kong_an/kong_add`），操作栏为空，不占额外视觉；但锚点公式仍为按钮预留了 40u 高度（所以状态行/毛毡底边位置不受是否有按钮影响）。[S]

#### 7.5.4 自己副露与手牌

- 自己副露：§7.4.3，绘制在 `meldTop` 起（1 行时 y=624.30u@390×844；2 行时 y=586.03u 起，上行更靠近桌心）；x 居中 200。自己副露无金框（与结算页不同），无阴影；`kong_add` 用 `#0E4733` 牌底；打杠横放按 ownerSeat=0 规则。[S][M：12-kongs 自己的打杠]
- 自己手牌：§7.4.1；`y=handTop`（664.56u@390×844 → 全屏 694.95 pt）；居中；有阴影；摸牌浅金框+左侧留缝；选中上浮 8u+金框；胡牌张金框+胡角标+左侧 4.8u 间距；无副露时也只显示手牌行。
- 定缺/换三张时：不画正常手牌与命中；改为 `drawMissHand`（§8.4/§9.4），副露为空，锚点仍按 `meldTop=handTop` 计算（此时上方被压暗，看不见操作栏/状态），实际可见的是放大手牌与底部提示；当前弃牌/牌河等仍在上方被压暗显示。[S][M]

### 7.6 中央区域

#### 7.6.1 毛毡与牌墙圆盘

- 毛毡：圆角矩形 `x=80..320, y=matTop..matBottom, r=18`；填 `#0A2C21@60%`；描边 `#E8C477@33.3%` 1.3u。`matTop`、`matBottom`、`centerY` 见 §7.2。[S][M]
- 牌墙圆盘（在毛毡之后、牌河之前画）：中心 `(200, centerY)`，半径 36u；径向渐变中心 `#4A3119` → 边缘 `#1C1209`；外环 `#E8C477` 2u；内环 `#E8C477@40%` 1u（半径 r−5=31u）。文字（居中）：`牌墙` 9.5u regular `#E8C477` 于 `cy−15`；`{wall_left}` 20u 衬线 bold `#FFE9B8` 于 `cy+4`；`张` 8.5u regular `#B7D1BE` 于 `cy+21`。`wall_left` 直接取 `state.wall_left`（0..55，杠补牌从牌墙尾消耗也计入；画面中常见 31、0）。[S][M]

#### 7.6.2 四家牌河

- 数据：`state.river = [[seat0...], [seat1...], [seat2...], [seat3...]]`，仅含**仍在牌河里的牌**，按打出先后升序；被碰/杠/胡取走的牌由 bridge 过滤掉，因此数组会“缩短/回流”。一炮多响同一张只摘一次。UI 不做删除动画（Android 无动画），直接按新数组重排。[S][B]
- 区域（设计单位；`rowMajor=false` 横向逐行，`true` 纵向逐列）：

| 座位 | x0..x1 | y0..y1 | 排布 | 说明 |
|---|---|---|---|---|
| 2 上家 | 134..266 | `matTop+4 .. centerY−42` | `rowMajor=false`：每行从左到右，满 cols 换行 | 上区 |
| 0 你 | 134..266 | `centerY+42 .. matBottom−6` | `rowMajor=false` | 下区（你的弃牌在中央下方，**不是**手牌上方紧贴处） |
| 3 左家 | 84..130 | `centerY−70 .. centerY+80` | `rowMajor=true`：每列从上到下，满 rows 换右列 | 左区 |
| 1 右家 | 270..316 | `centerY−70 .. centerY+80` | `rowMajor=true` | 右区 |

- `drawRiverZone(tiles, x0, y0, x1, y1, rowMajor)` 算法（gap=1.15u；只显示最新的一批）[S]：

```text
n = tiles.count; if n == 0 or w<=2 or h<=2: return
tw = 22.0
repeat:
    th = tw*4/3
    cols = max(1, floor((w + gap) / (tw + gap)))
    rows = max(1, floor((h + gap) / (th + gap)))
    if cols*rows >= n: break
    tw -= 0.5
until tw < 9.5 或 break          // 若到 9.5 仍不够，则保留 tw=9.5 并截断
cap = cols*rows
start = max(0, n - cap); count = n - start
perRow = rowMajor ? rows : cols
lines = ceil(count / perRow)
usedW = rowMajor ? lines*(tw+gap) - gap : min(cols,count)*(tw+gap) - gap
usedH = rowMajor ? min(rows,count)*(th+gap) - gap : min(lines,rows)*(th+gap) - gap
ox = x0 + max(0, (w - usedW)/2); oy = y0 + max(0, (h - usedH)/2)
for k in 0..<count:
    idx = start + k
    if rowMajor { col = k / rows; row = k % rows } else { col = k % cols; row = k / cols }
    drawTile(tiles[idx], ox + col*(tw+gap), oy + row*(th+gap), tw, th, shadow=false)
```

- 典型容量（390×844，`matTop=240`，0/1 行副露）：上下区 `w=132,h≈100` → **5 列×3 行=15 张**（tw=22）；左右区 `w=46,h=150` → n≤8 时 tw=22（2 列×4 行）；9–10 张 tw=21.5（2×5）；11–12 张 tw=18（2×6）；13–14 张 tw=15（2×7）；15–21 张 tw=14.5（3×7）；更多时继续缩（tw=13→3×8、tw=10.5→4×9、tw=10→4×10 等），最小 tw=9.5 时 4 列×10 行=40 张，超过容量只显示最新 40 张。**具体尺寸由循环决定，不要写死；** 用 390×844、`matBottom=494.03`（2 行副露）时上下区变矮：13–18 张时 tw=19.5（6 列×3 行），≤10 张左右仍可 tw=22（5×2）；11–12 张 tw=21（6×2）。iOS 应把此纯函数写成可单测函数，并保证 `tw` 不会减到 9.5 以下。
- 牌河无阴影、无描边、无高亮；牌序按 `river[seat]` 升序；旧牌被挤出时只显示最新 `cap` 张（旧牌不再显示，不回绕、不省略号）。[S][M]

#### 7.6.3 当前弃牌（毛毡左上放大牌）

- 条件：`state.last_discard != null && 0 ≤ tile < 27`；**不看是否结算**（回看态若数据在仍会画，见 §15）。无标题文字（没有“刚出/当前弃牌”等字样，纯牌面+框）。[S][B][M]
- 几何：
  - `y = matTop + 4`；`h = min(58, max(24, (centerY − 74) − y − 5))`；`w = h × 0.75`；`x = 84`。
  - 外框：`(x−5, y−5, w+10, h+10)`，圆角 9u；填 `#0A2C21@72.2%`；描边 `#E8C477@60%` 1.2u。
  - 牌：`drawTile(tile, x, y, w, h, shadow=true)`（带硬阴影）。
  - 正常 `matTop=240`、`centerY≈386`：`h=58, w=43.5`；框 `x=79..132.5, y=239..307`。2 行副露 `centerY≈367`：`h=44.01, w=33.01`；框 `x=79..122, y=239..293`。紧凑档：见 §7.2（24–32u）。（与 design/17 §4.4 的 `x≈79..132, y≈238..305` 一致。）[S][M]
- 显示的是**仍在牌河里的最新弃牌**，不是自己刚摸的牌。摸牌后该面板仍显示上家/上上家最后打出的牌（直到被取走或下一张弃牌）；自己打出后它会更新为自己的弃牌（若没被取走且电脑尚未行动）。[S][B]
- 被响应窗口中：它显示 `window.tile`（与窗口牌一致）；同时 §10.2 在操作栏左侧再画一张 30×40 金框大牌；被响应的那张牌在牌河区域**不另加高亮**。[S][M]

### 7.7 对局期的命中与禁用总表

| 可点对象 | 注册条件 | 结果 | 命中细节 |
|---|---|---|---|
| Header 左「大厅」 | `!settled` | 离开确认弹窗（§6.5） | 仅单机；矩形 8..62 × 5..29（iOS 扩大热区） |
| Header 右「托管」 | `!settled` | 切换 `managed`；开时清空 `selected`；重排 autoTick（260ms） | 同上；结算/回看不可点；`miss/exchange/kongChooser` 浮层时被 `onHit` 守卫拦截（相当于禁用） |
| 手牌槽（自己） | `!settled && !missOverlay && !exchangeOverlay && !kongChooser && actions∋discard && slot.index≥0`；且 `managed==false` | 选中/取消/再点同一张出牌（§17.1） | 矩形用当前绘制矩形（选中上浮后）`tx,ty,27.2,36.27`；根据绘制顺序倒序命中（手牌先注册，后注册的操作按钮？实际顺序：手牌在 drawOwnHand 中注册，操作按钮在之前注册 → 手牌后注册，倒序优先手牌；两者区域不重叠） |
| 操作栏按钮 | `!settled && !kongChooser && !missOverlay`（`exchangeOverlay` 不出现按钮）；且 `managed==false` 才生效 | 见 §10.1 / §11 | 按钮矩形 `x..x+62, actionTop..+38` |
| 换三张手牌槽 | `exchangeOverlay` | 切换选中（§9.3） | 放大手牌矩形；命中优先于其他（浮层时 `onHit` 只放行 H_HAND 等） |
| 换三张确认按钮 | `ready`（已选 3 张且同花色）才注册 | 提交 `exchange`（§9.5） | 矩形 128..272 × top+112..top+154 |
| 定缺花色卡 | `missOverlay` | 立即提交 `miss`（§8.5） | 三卡各自矩形 |
| 多杠选项牌 | `kongChooser` | 提交 `kong_an/kong_add`（§11.3） | 仅牌矩形 36×48，不含下方标签 |
| 结算摘要各控件 | `settled && subroute == .summary` | §13.5 | 行卡整块可点→详情；4 个按钮 |
| 结算详情胶囊 | `settled && subroute == .detail` | `‹ 返回`→摘要；`终局牌桌`→回看；拖动滚动 | 仅这两个命中 + 滚动；其余全屏吞掉 |
| 回看「返回结算」 | `settled && subroute == .review` | →摘要（`.summary`） | 仅此一个命中；其余吞掉 |
| 浮层外区域 | `exchangeOverlay / missOverlay / kongChooser` | 前置守卫：除对应浮层命中与（联网）离开外一律无效；Android 无“点遮罩关闭” | iOS 可选：多杠面板允许点遮罩/取消按钮关闭；换三张/定缺不可关（必须选）；见 §11.3/§20 |

- **`busy==true` 时全屏吞掉点击**（Android 在命中前 `if (busy) return true`；结算详情滚动分支在其前，属细节）。iOS 用统一的 `isBusy` 门控所有业务按钮/手势（滚动可保留）。[S][D]
- **`managed==true` 时**：操作栏按钮、手牌槽均不生效（Android `H_ACTION` 首行 `if (managed) break;`；`H_HAND` `if (managed || …) break;`）。Android 未拦截定缺卡 `H_MISS` 与换三张 `H_HAND/H_EXCHANGE_OK`（见 §12 与 §20）；iOS 建议托管期间一律禁用所有手动牌桌输入，只保留「托管中」可点取消。[S][D]

---

## 8. 定缺面板（Miss Overlay）

### 8.1 显示条件与数据

- 条件：`!settled && state.phase == "miss" && actions.contains("miss")`（即你尚未定缺，`me.missing == -1`）。[S][B]
- 数据：`me.suit_counts = [条张数, 筒张数, 万张数]`（统计整手牌，含庄家起手 14 张 / 闲家 13 张 / 换三张后的牌；三项之和 = 手牌张数）。`hand` 为升序手牌，`drawn=-1`（正常定缺阶段无刚摸牌）。其他三家此时通常仍 `missing=-1`（`_advance` 在人类动作前不推进电脑），所以桌面上其他家无徽章。[S][B]
- 定缺是**立即提交**：点花色卡即 `act('miss', suit=s)`，没有“确认”按钮、没有二次确认、没有取消；不可跳过。`suit` 0=条、1=筒、2=万。[S]
- 定缺期间 `actions=["miss"]`，无敌方窗口、无手牌选择；`managed=true` 时建议禁用花色卡（Android 存在未拦截 H_MISS 的缺陷，会让手动与托管竞态，见 §20）。[S][D]

### 8.2 遮罩与面板几何（设计单位）

- 压暗层：`#000000@69%` 覆盖 `y=0 .. handCutY` 的整宽区域；**手牌区不压暗**。`handCutY = min(handTop − 6, missHandTopY(total) − 9)`（若 total=0 则 `handTop−6`）。正常无副露时 `handCutY = missHandTopY(total) − 9`；对 total=13/14：`missHandTopY = DH − 147.667` → `handCutY = DH − 156.667`。390×844 → 625.89u（全屏 657.24 pt）。[S]
- 面板：`x=34..366`（宽 332u，居中 200），`top = max(120, (DH − 250)/2)`，`bottom = top + 250`；圆角 18u；填 `#0D3728@94.9%`；描边 `#E8C477` 1.8u。390×844 → `top=266.28u`（306.6 pt），`bottom=516.28u`（550.4 pt）。[S][D]
- 标题「定缺」：21u 衬线 bold 金，中心 `(200, top+34)`。
- 副标题「选择一门作缺门：缺门牌不能碰、杠」：10.5u regular muted，中心 `(200, top+58)`。
- 花色卡：`bw=94, bh=98, gap=8`；三卡总宽 `94×3+8×2=298`；`x0 = 200 − 149 = 51`；`y = top+78`；于是三卡矩形：条 `51..145`、筒 `153..247`、万 `255..349`，`y..y+98`。每卡：圆角 12u；填 `#164C37`；描边 `SUIT_COLORS[s]`（条 `#3FA36B`、筒 `#4E8FD0`、万 `#D0574B`）1.8u 全不透明；大字 `条/筒/万` 26u 衬线 bold、同花色色，中心 `(x+47, y+34)`；张数 `"{count} 张"` 11u regular `#FFF4D8`，中心 `(x+47, y+68)`。[S][M：02-miss 三卡]
- 底部提示：`提示：一般选张数最少的那门`，9.5u regular `#D7E8DA@60%`，中心 `(200, bottom−18)`。
- 底部手牌提示（画在压暗层外、提示行）：`对照花色张数 · 选一门作缺门`，10.5u bold `#FFD76A`，中心 `(200, DH−24)`。[S][M]
- 面板内卡片在 `top+78..top+176`；提示在 `bottom−18`；垂直留白均衡。390×844 全屏：面板 y 306.6–550.4 pt；三卡 x 49.7–141.4 / 149.2–240.8 / 248.7–340.3 pt，y 382.6–478.2 pt；大字约 25.35 pt。[D]

### 8.3 底部放大手牌 `drawMissHand`（定缺与换三张共用）

- 目的：定缺/换三张时让“你”的手牌放大成两行且不被压暗，方便对照花色；正常行牌后恢复 27.2×36.27 单行。[S][M]
- 参数：`total = hand.count + (drawn>=0 ? 1 : 0)`；`rows = total ≤ 7 ? 1 : 2`；`perRow = ceil(total / rows)`；`gap=2`；`rowGap=3`；`tw = min(40, (380 − gap×(perRow−1)) / perRow)`；`th = tw×4/3`；`blockH = rows×th + (rows−1)×3`；`topY = DH − 38 − blockH`。[S]
- 常见：total=13/14 → rows=2、perRow=7、`tw=min(40,(380−12)/7=52.57)=40`、`th=53.333`、`blockH=109.667`、`topY=DH−147.667`。13 张排 7+6，14 张排 7+7。total=14 时两行行宽均 `7×40+6×2=292u`，x=54..346；13 张时第二行 `6×40+5×2=250u`，x=75..325；总块底 `DH−38`。390×844：`topY=634.89u`（666.0 pt），行 1 666.0–718.0 pt，行 2 721.0–773.0 pt；每张 39×52 pt；提示中心 786.6 pt。[D]
- 绘制：逐行居中；`y = topY + r×(th+3)`；槽 `i=0..total−1`；`isDrawn = drawn>=0 && i==total−1`；`id = isDrawn ? drawn : hand[i]`（注意 `hand` 不含 drawn；当 drawn=-1 时 i 始终 <hand.count）。`drawTile(id, x, ty, tw, th, shadow=true)`；若 `sel`（仅换三张）→ `ty = y − 6`，画 `#FFD76A` 2u 金框（外扩 1.2u）；否则若 `isDrawn` → `#FFE08A@67%` 1.5u 浅金框（外扩 0.8u）。定缺阶段不注册这些槽命中；换三张阶段全部注册命中（index=i, tile=id）。[S][M]

### 8.4 交互、动作与反馈

| 步骤 | 行为 |
|---|---|
| 点击任一花色卡 | `busy=true`（显示 Busy 胶囊，默认「思考中…」）；`onAction('miss', tile=-1, suit=s)` → `bridge.act('miss', suit=s)`；写日志 `ACTION name=miss tile=-1 suit=s` |
| 成功 | 新 state → `phase` 不再是 `"miss"`（通常 `"play"`，或若某电脑打出你立刻可响应的牌则可能 `"window"`）；定缺面板消失；`players[].missing` 已更新（含你的），牌桌头像旁显示缺条/缺筒/缺万徽章；若你定缺的是某花色，你的牌仍显示在手中，之后照常可打出（缺门牌可留可打，只是不能碰/杠该花色；规则由 core 约束）。 |
| 失败（如网络/子进程错误） | 恢复 `busy=false`；`flash("出错了："+msg)`；仍停留在定缺面板，可重新点选。 |
| 托管中 | 计划：禁用花色卡，只显示托管状态；若托管已在运行（理论上进入定缺时托管已复位），由 `auto_step` 自动选张数最少的一门（`suit=min(counts)`）。[D] |
| 无操作可跳过/取消 | 必须三选一；Android 返回键会触发“离开牌桌”确认（`handleBack` → `onExitDialog`），iOS 不提供返回手势；左上「大厅」被 `onHit` 守卫阻止（浮层期间不可点）。[S] |

- 张数提示与提示语“一般选张数最少的那门”仅是建议，bridge/core 不限制选哪门；任何 0/1/2 都合法（即使 0 张）。[S]
- 无障碍建议 [D]：每张卡为按钮，label `缺条，5 张`；点击即提交。避免误触：卡片 94×98u 足够大（≥88 pt）。

---

## 9. 换三张选牌面板（Exchange Overlay）

### 9.1 显示条件与状态

- 条件：`!settled && state.phase == "exchange" && actions.contains("exchange")`（仅当 `create_table(..., exchange_three=True)` 且本局处于换三张阶段）。[S][B]
- 状态：`hand` 为起手牌（庄家 14 张、闲家 13 张；`drawn=-1`）；`actions=["exchange"]`；`me.suit_counts` 有值但浮层**不显示**张数；其他三家无徽章（`missing=-1`）；`window=null`；`river` 全空；`last_discard=null`；`wall_left=55`（起手牌未动）→ 牌墙圆盘显示 55。[S][B]
- 流程：四家各自选 3 张**同花色**牌 → 同时按逆时针（交给下家：seat→seat+1）交换 → 再进入定缺。选牌期间不公开牌面；换到的牌会影响定缺决策。面板底部固定说明：`你的3张交给下家 · 收到上家的3张`。[S]
- 无倒计时；不自动提交；不可跳过、不可关闭（必须选够 3 张同花并确认）。Android 返回键 → 离开牌桌确认；浮层期间 Header「大厅/托管」被守卫拦截不可点。[S]

### 9.2 遮罩与面板几何（设计单位）

- 压暗层、`handCutY`、放大手牌、底部提示位置与 §8.2/§8.3 **完全相同**（`handCutY = DH − 156.667`；`topY = DH − 147.667`；提示 `点选手牌选3张同花色 · 再点确定` 10.5u bold `#FFD76A` 于 `(200, DH−24)`）。[S][M]
- 面板：`x=34..366`；`top = max(120, (DH − 206)/2)`；`bottom = top + 206`；圆角 18u；填 `#0D3728@94.9%`；描边金 1.8u。390×844 → top=288.28u（328.1 pt），bottom=494.28u（528.9 pt）。[S][D]
- 标题「换三张」：21u 衬线 bold 金，中心 `(200, top+32)`。
- 副标题「选3张同花色的牌，四家按逆时针同时交换」：10.5u regular muted，中心 `(200, top+58)`。
- 状态行：13u bold，中心 `(200, top+90)`；见 §9.3。
- 确认按钮：矩形 `x=128..272`（宽 144u）、`y=top+112 .. top+154`（高 42u）、圆角 12u；文字 15u bold 居中。
  - 可点（`ready`）：渐变 `#3EA36B → #1F6B47`；边框 `#E8C477` 1.6u；文字 `确认换三张` `#EFFFF2`；注册命中。
  - 禁用：渐变 `#4A6155 → #30453A`；边框 `#6C8173` 1.6u；文字 `选满3张同花色牌` `#B7C9BD`；**不注册命中**（点击无反应，无 toast）。
- 面板底部：`你的3张交给下家 · 收到上家的3张`，9u regular muted，中心 `(200, bottom−18)`。
- 390×844 全屏：面板 328.1–528.9 pt；标题中心≈359.3 pt；副标题≈384.6 pt；状态行≈415.8 pt；按钮 x 124.8–265.2 pt，y 437.3–478.2 pt；底部说明≈511.4 pt；放大手牌见 §8.3。[D]

### 9.3 选牌规则（本地状态机；必须逐条复刻）

- 选中集合 `exchangePicks: [Int]` 存的是**当前放大手牌显示下标**（0..total−1），不是牌 id；因为手牌里可能有多张相同牌（如 `20,20,23`），按索引选才能正确对应实体张数；同一显示槽只能选/取消一次。显示顺序 = `state.hand` 升序 + `drawn`（若 `drawn>=0`，放最后）；正常 exchange 阶段 `drawn=-1`。[S]
- `tileAt(i)`：`i == total−1 && drawn>=0` → `drawn`；否则 `hand[i]`。[S]
- 点击某槽 `i`（命中矩形为当前绘制矩形：选中上浮后 `ty=y−6`，宽高 40×53.333）→ `toggleExchangePick(i, tile)` [S]：
  1. 若 `i` 已在 `exchangePicks`：移除它（取消选中）；不校验；刷新（牌落回、金框消失、状态行数字减少、按钮若不足 3 张变禁用）。允许取消后重选任意花色（若清空）。
  2. 否则若 `exchangePicks.count >= 3`：**忽略本次点击**，`flash("最多只能选3张")`；不改变选中。
  3. 否则若 `exchangePicks` 非空：取 `first = tileAt(exchangePicks[0])`；若 `first/9 != tile/9`（花色不同，`id/9`：0 条、1 筒、2 万）：**忽略**，`flash("三张牌必须同一花色")`；不改变选中。
  4. 否则追加 `i`；刷新。
- 状态行（`picked = exchangePicks.count`；`suit = 第一张的花色`；`sameSuit` 逐张比较）：[S]
  - `picked == 0` → `已选 0/3 · 需同一花色`，色 `#FFF4D8`（非金）。
  - `!sameSuit`（正常交互不会出现，防御性分支）→ `花色不一致`，色 `#FFF4D8`。
  - 否则 → `已选 {picked}/3 · {条|筒|万}`；仅当 `picked == 3 && sameSuit` 时色为金 `#E8C477`，否则 `#FFF4D8`。
- 视觉：选中牌上浮 **6u** 并画 `#FFD76A` 2u 金框（外扩 1.2u，圆角 5u）；无序号/无角标/无勾选；取消即恢复；未选牌保持原位；`drawn` 槽若存在画浅金框（exchange 起手不会有 drawn）。[S][M：02-exchange 未选状态；选中态按源码]
- 例：手牌 `[1,2,4,7,10,12,13,20,20,23,24,25,25,26]`（seed 7 庄家 14 张，条 4 张：1条、2条、3条? 等）。选第一张条后，状态行 `已选 1/3 · 条`；再点筒牌 → 被忽略 + toast `三张牌必须同一花色`；选满 3 张条 → 状态行金色 `已选 3/3 · 条`、按钮变为可点「确认换三张」。[S][B]
- `ready = exchangePicks.count == 3 && sameSuit`（全部同花色）。按钮可点仅当 ready；点击触发 `submitExchange`。[S]

### 9.4 提交与动作参数

- `submitExchange` [S]：再次校验 picks 恰好 3 张；依次 `tileAt(index)`，任一下标失效 → `flash("手牌状态已变化，请重新选择")` 并中止；花色不同 → `flash("三张牌必须同一花色")` 并中止；否则 `tiles = [id1,id2,id3]`（按点选顺序，保留重复，如 `[20,20,23]`）。
- 动作：`busy=true`（Busy 胶囊「思考中…」）；日志 `ACTION name=exchange tiles=20,20,23 online=false`；`bridge.act('exchange', tiles='20,20,23')`（或 Swift 桥接层传 `[20,20,23]`；bridge `_parse_tiles` 两种都接受）。[S]
- 成功：新 state `phase="miss"`、`actions=["miss"]`、`hand` 已重排且含换来的牌、`message="换三张完成，进入定缺"`；`exchangeOverlay=false`、`missOverlay=true`、`exchangePicks=[]`、`selected=nil`。注意换三张后 `me.suit_counts` 会变化（含换到的牌），定缺按新牌计数。[S][B]
- 失败（bridge 抛错/传输错误）：恢复 busy；`flash("出错了："+msg)`；保持当前 `exchange` 状态与本地 `exchangePicks`（用户可继续调整后重试）。若错误是手牌状态变化（极少，如外部恢复），清空 picks 并提示重选。[S][D]
- 托管：`auto_step` 在 exchange 阶段会自动选牌并推进（实测可行）；但 Android 的托管在进入 exchange 前已复位且浮层期间 Header 不可点，所以实际 UI 不会走到“托管中换三张”。iOS 一阶段在 exchange/miss 浮层保持 Header 不可点（同 Android），不提供该路径；若未来允许，须禁用全部手动选牌并仅由 `auto_step` 驱动。[S][B][D]

---

## 10. 响应窗口（碰 / 杠 / 胡 / 过 + 8s 倒计时）

### 10.1 触发条件、数据与按钮顺序

- 触发：`!settled && state.window != nil`（bridge 等价于 `phase=="window"` 且你是待响应者、`actions` 非空）。`window = {tile: Int, from: Int, left: Int}`；`left` 为收到时刻的剩余整秒（`round(deadline−now)`，0..8；bridge 每次 `state()` 重新按时钟计算）。[S][B]
- 可能出现的 `actions`（窗口态）：本规格实测 `["pung","pass"]`、`["pung","kong_direct","pass"]`、`["win","pass"]`；bridge-audit 的真实 fixtures 另有 **`["win","pung","kong_direct","pass"]`**（`ios/Fixtures/window.json`）与 `["pung","kong_direct","pass"]`（`window_kong_direct.json`）。**永远包含 `pass`**；同花色可碰/杠/胡组合由 core 决定，UI 只按存在性显示。**`actions` 的数组顺序不是按钮顺序**：`window.json` 中 `win,pung,kong_direct,pass` 的顺序与 UI 固定顺序（胡→杠→碰→过）不同，必须按固定顺序渲染。[S][B]
- 按钮集合与显示顺序（固定，不按 actions 数组顺序）：[S]
  1. `win` → 「胡」红色（top `#D75A4A` / bottom `#9E2D24` / border `#FFD98A`）
  2. `kong_direct` → 「杠」蓝色（`#4B88C8 / #2A5B93 / #CBE6FF`）
  3. `pung` → 「碰」绿色（`#3EA36B / #1F6B47 / #B9EBC9`）
  4. `pass` → 「过」灰绿（`#6C8173 / #42574A / #C9D8CD`）
- 样例：`actions=["win","pass"]` → 两按钮「胡」「过」（centers 164 / 236）；`["pung","pass"]` → 「碰」「过」；`["pung","kong_direct","pass"]` → 「杠」「碰」「过」？**不！** 顺序固定为 杠在碰前：胡(若有)、杠、碰、过 → 三按钮「杠」「碰」「过」（centers 128/200/272）；四按钮全出现 → centers 92/164/236/308。[S]
  - 截图 04-window 为「胡」「碰」「过」三按钮（该状态无 `kong_direct`），对应 x=97/169/241u。 [M]
- 内部状态：`windowLeft`=收到时 `window.left`（夹取 ≥0，默认 8）；`windowStamp`=收到时刻（单调时钟）；`passSent=false`；每次收到非空 `window` 的新 state 都重置这三者（联网轮询每 420ms 刷新 `left` 与 stamp，相当于对时；单机仅在动作返回时收到新 state）。`window == nil` → `passSent=true, windowLeft=0`。[S]
- **不要**用 `phase=="window"` 单独判断：只有自己待响应时 bridge 才给 `window`；否则 `window=null`（即使全局 phase 仍是 window 且 AI 在处理，单机同步推进不会把这种中间态给 UI）。[S][B]

### 10.2 布局与按钮样式

- 按钮：`bw=62, bh=38, gap=10`；数量 n；`total = n×62 + (n−1)×10`；`x0 = 200 − total/2`；第 i 个矩形 `(x0+i×72, actionTop, +62, +38)`。垂直：`actionTop` 见 §7.2（390×844 有 1 行副露时 576.30u → 全屏 608.89 pt；高 38u=37.05 pt）。[S][D]
- `drawButton`：圆角 10u；垂直线性渐变顶→底（各 kind 色表见 §4.1 E）；描边 1.6u；顶部高光：`#FFFFFF@13.3%` 圆角 6u，矩形 `(l+3, t+2, w−6, 8)`；文字 17u bold 白居中。无阴影。iOS 可加按下态（亮度 0.92 / 缩放 0.97）。[S][D]
- **倒计时**（仅 `window != nil` 时画，画在操作栏上方）：[S]
  - `elapsed = now − receivedAt`（秒）；`remain = max(0, windowAnchor.left − elapsed)`；`frac = clamp(remain / 8, 0, 1)`。
  - 进度条轨道：矩形 `x=180..280u, y=actionTop−8 .. actionTop−4`（高 4u，圆角 2u），填 `#000000@33.3%`。
  - 进度填充：`x=180 .. 180+100×frac`，同 y/圆角，填 `#E8C477`。满 8s 时 100u；到 0 时 0。**从右向左缩短**（左端固定 180）。
  - 文案：`剩 {Int(round(remain))}s`，9.5u regular `#E8C477`，右对齐 `xRight=168`，中心 `y=actionTop−6`（即紧贴进度条左侧；`剩 0s` 为 0 时）。显示值用四舍五入：7.5→`8s`，7.4→`7s`，0.4→`0s`。
  - 重绘频率：Android `postInvalidateDelayed(200)`（5 Hz），iOS 建议 10 Hz（0.1s Timer/TimelineView）让进度条平滑、数字不跳；进度/触发以 `ContinuousClock`/`CACurrentMediaTime` 计算，不用 `Timer` 累加（防漂移）。[S][D]
- **响应大牌**（仅 `window != nil && window.tile ∈ 0..26`）：在操作栏左侧、自己头像行下方：`drawTile(window.tile, x=14, y=actionTop, w=30, h=40, shadow=true)`；再画金框：矩形 `(13, actionTop−1, 32, 42)`、圆角 5u、`#FFD76A` 1.6u。它**覆盖**在自己副露区域左侧的空位上（不与按钮/副露重叠：按钮组最小 x=61（4 按钮）或 97（3 按钮）；大牌 x=13..45）。截图 04-window：左下方 8条金框牌位于 x≈25..81 px、y≈1069..1141 px。[S][M]
- 状态提示：「{fromNick} 打出 {tileName} · 可以碰/杠/胡」居中 x=240、y=statusY（§7.5.1）。[M]

### 10.3 点击动作（`act(kind)`，`tile=-1`）

| 按钮 | 调用 | bridge 行为（规则在 core） | UI 后续（由新 state 决定） |
|---|---|---|---|
| 胡 | `act('win')` | 点炮胡：`_do_respond` → 窗口结算（一炮多响时按 core；人类是其中一家）；从牌河取走该牌；可能 `ai_only`（你已胡但未结束）或直接结算；若一炮多响/其他家也胡，窗口由 bridge 推进完再返回 | 新 state：`ai_only=true` → 200ms 回放；或 `settled=true` → 结算摘要；或仍继续（如你胡后朋友…不适用） |
| 杠（直杠） | `act('kong_direct')` | 从手中扣 3 张，加入 `kong_direct` 副露（`from=window.from`），取得该弃牌，立即结算直杠分（点杠者付），补牌 → 你的回合（`drawn` 为新补牌） | 新 state：通常 `actions` 含 `discard`、`drawn>=0`，`kongs` 可能更新；显示新副露（打杠横放按来源）、手牌少 3 张多 1 张；可继续出牌/自摸/再杠 |
| 碰 | `act('pung')` | 扣 2 张，加入 `pung`（`from=window.from`），取走弃牌；轮到你出牌（`drawn=-1`，不能直接胡） | 新 state：`actions=["discard"]`（若碰后又有可杠？碰后 `drawn=None`，`_self_options` 仍会计算 kong_an/kong_add 若有；不会给 win）；显示副露；出牌提示 |
| 过 | `act('pass')` | 记录 pass；若还有别的待响应者由 `_advance` 让他们决定；无人响应则下家摸牌，电脑继续行动直到你的事件 | 新 state：窗口消失；通常进入等待/新窗口/你的回合/结算 |

- 所有按钮 `busy` 时忽略；`managed` 时忽略（`H_ACTION` 首行）。点击后 `busy=true`，Busy 胶囊显示 `托管中…`（若 managed）或 `思考中…`；命中按钮保持原样直到新 state（无按压缩放要求）。[S]
- **不要本地自行预测结果**（例如点碰直接改 UI 副露）；一律等 bridge 返回 state 再重绘。若 bridge 报错（理论上 `actions` 与按钮一致时不应发生；除非状态过期）：恢复 busy、`flash("出错了："+msg)`；窗口仍在且未超时则保留倒计时续跑；已超时则尝试自动过（见下）。[S][D]

### 10.4 超时自动过（8 秒）

- 规则：`remaining = windowLeft×1000 − (now − windowStamp)`；当 `remaining ≤ 0 && !busy && !passSent && actions.contains("pass")` → `passSent = true`；`onAction("pass", -1, -1)` → `act('pass')`。[S]
- `act('pass')` 走与手点「过」完全相同的路径；不额外提示（Android 不 toast）；成功后窗口消失/推进；失败则 `flash("出错了："+msg)` 且 Android 因 `passSent=true` 不再自动重试（**缺陷**：只能手动点「过」或开托管解卡）。**iOS 要求**：失败时把进行中标志复位、`passSent` 复位并在 0.5–1s 后重试自动过（最多每 1s 重试，直到成功或窗口消失）；同时保留手动「过」按钮可用。[S][D]
- 计时锚点与校验：
  - 单机：`act` 返回后 `busy=false`、`window` 仍在 → 以该次 `window.left` 与收到时刻为锚点继续倒计时（bridge 返回的 `left` 是 act 发出时刻的剩余；误差 <100ms，可忽略）。
  - 联网/轮询（阶段2）：每 420ms 轮询新 state 会刷新锚点；本规格不展开。
  - **退后台**：iOS 挂起期间计时器不触发；回前台先 `state()` 刷新（`window.left` 由 bridge 重新按单调钟计算）：若 `window` 仍存在且 `left==0` → 立即走自动过（`!busy && !passSent`）；若 `left>0` → 重置锚点继续；若 `window==nil` → 清除倒计时/响应态。详见 §17.6。[D]
  - **冷启动恢复**：从存档恢复时若 `window != nil`，用 `savedAt` 到现在的墙钟耗时估算；`effectiveLeft = max(0, window.left − elapsedWall)`；`effectiveLeft==0` → 自动过；否则以 `effectiveLeft` 为锚点。因为 bridge 的 `window.left` 在存档里是保存时快照，load 后从“存档剩余”续走、不自动扣离线时间（bridge-audit `traces/window_resume_observed.json`：读档后立即 8 → +1.2s 后 7）；本规格的 `effectiveLeft` 是更严格的墙钟 8s 口径 [D]，若想完全按“冻结续走”可改用 `window.left` 原值。[S][B][D]
- **bridge 不替你过期**：`state()` 轮询只会让 `window.left` 8→0，`phase/actions/window` 原样保留；`ai_step()` 在未胡时无操作；`expire_window()` 只被联网服务端调用。所以单机必须由 UI 在归零后发 `act("pass")`（或托管走 `auto_step`），否则窗口永久停留。见 `ios/Fixtures/traces/window_timeout.json`。[S][B]
- 超时竞争：若你在倒计时归零的同一刻点了「胡」：以 `busy` 为准——点击后 `busy=true`，自动过检查要求 `!busy`，因此不会重复发送；若自动过先发出（`passSent=true`、`busy=true`），随后点击被 busy 吃掉。iOS 用一个串行 `responseInFlight` 标志同时承担两者。[S][D]
- 其他超时：换三张/定缺没有倒计时；多杠面板没有倒计时；结算没有；`ai_only`/托管无超时（只有每次调用的 busy）。[S]

---

## 11. 自摸 / 杠按钮 与 多杠选择面板

### 11.1 自己回合按钮的触发与顺序

- 条件：`!settled && window == nil && (actions.contains("win") || actions.contains("kong_an") || actions.contains("kong_add"))`。注意 `actions` 通常还含 `"discard"`（你仍可正常出牌）；按钮出现在操作栏，手牌照常可选。若 `actions` 为 `["discard"]` → 不显示按钮；若 `actions` 为空（`ai_only`/等待）→ 不显示。[S]
- 按钮集合与顺序（固定）：[S]
  1. `actions ∋ "win"` → 「胡」（红色样式同响应胡）
  2. `actions ∋ "kong_an" || actions ∋ "kong_add"` → 「杠」（蓝色；按钮 kind 内部记为 `"__kong__"`，样式同 `kong_direct` 的蓝色）
- 几何/样式同 §10.2 `drawButton`：`bw=62,bh=38,gap=10`，居中 200，`x0=200−total/2`，`y=actionTop`；两按钮时 centers 164 / 236；只有「胡」→ center 200；只有「杠」→ center 200。文字 17u bold 白；高光/边框/圆角同。截图未出现自摸/杠按钮的画面（03-table 是仅 `discard` 的状态），样式按源码与同族按钮推导。[S][?]
- 命中：注册 `kind="win"` 或 `"__kong__"`；`!kongChooser && !missOverlay` 时注册；点击时若 `managed` 忽略。[S]

### 11.2 「胡」与单杠直接提交

- 点「胡」→ `onAction('win', -1, -1)` → `act('win')`。这是自摸胡（自己回合）；`window==nil` 时不存在点炮胡按钮（点炮胡在响应窗口里）。成功后：`players[0].won=true`、`win_tile` 通常等于刚摸的 `drawn`（起手天胡等极端由 core 处理；UI 仅在 `win_tile ∈ 0..26` 时追加金框胡牌张，`-1` 不追加）、`hand` 已扣除胡牌张（同 id 其它副本仍留在 `hand`，不能按 id 去重）、`drawn=-1`；若 `!over` → `ai_only=true`（进入 §17.4 回放）；若 `over` → `settled=true` 直接结算。结果可能带「天胡/地胡/杠上开花/海底捞月/抢杠胡」等番型，仅体现在 `settle.wins[].types` / 结算 `desc`，按钮文案不变。[S][B：`settled_hujia`、`settled_selfdraw`、`settled_multi_ron`、`settled_rob_kong`]
- 点「杠」（`__kong__`）：
  - 读取 `state.kongs`（仅当 actions 含 `kong_an/kong_add` 时 bridge 给出；每项 `{kind:"kong_an"|"kong_add", tile:Int}`，顺序：先所有 `kong_an`（按点数升序），再所有 `kong_add`（按副露顺序）；`kongs` 可与 `win` 并存，如真实 fixture `kongs_multi_an.json`：`actions=["discard","kong_an","win"]`、`kongs=[{kong_an,10},{kong_an,16}]`）。**`kongs[].tile` 可以是 `drawn`**（暗杠时 `hand` 里只有 3 张，第 4 张是单独槽 `drawn`；`kongs_multi_an` 的 16 即如此）——选项只从 `kongs[]` 原样取，绝不能从 `hand` 猜。[S][B]
  - **安全约束（重要）**：`act("kong_an"/"kong_add", tile=…)` 在 bridge/core 侧**不校验 tile 合法性**（bridge-audit §14.1 实测：传错 tile 可导致 `state()` 持续报错、整桌卡死，或静默多收杠分/错补牌）。iOS 必须把 `kongs[]` 当白名单：只发送 `kongs` 中某项的 `{kind, tile}`；多杠面板用 `(kind, tile)` 绑定，不按数组下标重新推。任何情况下不要自行拼 `tile`。[S][B]
  - `kongs.count == 1` → 直接 `onAction(kongs[0].kind, kongs[0].tile, -1)` → `act(kind, tile=tile)`；**不弹面板**。日志 `ACTION name=kong_an tile=16 suit=-1`（或 kong_add）。[S]
  - `kongs.count > 1` → 仅设 `kongChooser=true`（不调 bridge）；显示 §11.3 面板；`busy=false`。[S]
  - `kongs.count == 0` → 防御：不动作（不应发生）；可 `flash("当前不能杠")` 或静默。[S][D]
- 单杠成功后：bridge 应用 `kong_an`/`kong_add` 并自动补牌（从牌墙尾，`drawn` 为新牌）；一般仍是你的回合，`actions` 可能含 `discard`、`win`（杠上开花）、`kong_*`（连锁杠）；若 `kong_add` 被抢杠胡，则不走补牌，直接由抢杠者胡（你可能进入 `window` 继续、`ai_only`（若你已胡过）、或结算）；若牌墙耗尽等极端，bridge 可能直接结算。**全部以返回 state 为准**；UI 只需清 `selected`（新 state 自带）并按新 state 渲染。[S][B]
- 多杠面板的 `kongs` 来自 bridge，不要本地枚举；`actions` 仅用于是否显示「杠」按钮与是否有 `win`，具体选哪张看 `kongs`。真实单杠样例：`kongs_kong_add.json`（`actions=["discard","kong_add"]`、`kongs=[{kong_add,7}]`、`drawn=7`）；`kongs_multi_an.json` 见上。[S][B]

### 11.3 多杠选择面板（`kongChooser`）

- 触发：自己回合 `kongs.count > 1` 时点「杠」。Android 无该面板的截图/预览；以下完全按源码 `drawKongChooser`；真实 bridge 状态已由 `ios/Fixtures/kongs_multi_an.json` 提供（2 项），可直接验证布局/命中/动作发送。[S][B][?：视觉需 iOS 截图确认]
- 遮罩：整屏 `#000000@69%`（覆盖 Header、牌桌、毛毡、状态行、手牌、底部提示；不压暗局部手牌）。[S]
- 面板：`n = kongs.count`；`cols = min(4, max(1, n))`；`rows = ceil(n/4)`；`top = max(100, (DH − (120 + rows×74)) / 2)`；`bottom = top + 100 + rows×74`；矩形 `x=40..360`（宽 320u）、`y=top..bottom`；圆角 18u；填 `#0D3728@94.9%`；描边金 1.8u。[S]
- 标题「选择要杠的牌」：20u 衬线 bold 金，中心 `(200, top+32)`。[S]
- 选项牌：`tw=36, th=48, gap=10`；第 i 项：`col=i % 4`，`row=i / 4`；`x = 200 − (cols×36 + (cols−1)×10)/2 + col×46`；`y = top + 64 + row×74`；`drawTile(kongs[i].tile, x, y, 36, 48, shadow=true)`；下方标签 9u regular muted 居中 `(x+18, y+48+12)`：`kind == "kong_an" ? "暗杠" : "贴杠"`；只注册牌矩形 `(x,y,36,48)` 命中（不含标签）。[S]
- 排布示例：2 项（1 行 2 列）`cols=2`，x0 = 200 − (72+10)/2 = 159；x=159、205；居中视觉中心 200。3 项 cols=3：x0=200−(108+20)/2=136；x=136、182、228。4 项 cols=4：x0=200−(144+30)/2=113；x=113、159、205、251。5 项：2 行，第一行 4 列 x=113…，第二行 1 列仍按 cols=4 计算位置 x=113（靠左），`rows=2`；面板高 120+148=268u。8 项：2 行×4 列。[S]
- 交互：点任一牌 → `kongChooser=false`；`onAction(kind, tile, -1)` → `act(kind, tile=tile)`；busy；与新 state 一样按 §11.2 渲染。**无取消控件**：点面板外无效（`onHit` 守卫只放行 H_KONG）；Header 也被守卫拦截；Android 返回键会走“离开牌桌”确认而不是关闭面板（`handleBack` 不检查 `kongChooser`）。[S]
- **iOS 适配要求 [D]**：保留上面板视觉与选项，但必须提供可取消路径（iOS 无硬件返回，用户不应被迫杠）：(a) 面板底部增加一个次级胶囊「取消」（例如 `x=160..240, y=bottom−12..bottom+22` 或把面板高度 +44u，按钮居中在 `bottom+8`，`#204435@60%` 底/金边/金字 12.5u）；或 (b) 点击遮罩空白处取消。建议两者都做；取消只清 `kongChooser`，不发任何 bridge 调用、不改变 `managed/selected`。若产品坚持与 Android 完全一致，可仅在 UI 测试中注明“用户只能选一项或离开牌桌”。另：`kongs.count == 1` 时绝不弹此面板。
- **真实样例已具备**：`ios/Fixtures/kongs_multi_an.json`（seed 95/passive）：`phase="play"`、`actions=["discard","kong_an","win"]`、`kongs=[{"kind":"kong_an","tile":10},{"kind":"kong_an","tile":16}]`、`drawn=16`、`hand` 含 4 张 10 与 3 张 16（完整手牌 = hand + [drawn]，即 16 的第 4 张正是刚摸的牌），`players[0]` 已有副露等。用它可以验证：自摸「胡」+「杠」双按钮（centers 164/236）、点「杠」弹出 2 项面板（x=159/205，标签均「暗杠」）、点 16 → `act("kong_an", tile=16)`；点 10 → `act("kong_an", tile=10)`。**`kongs[].tile` 可以等于 `drawn`，且 `hand` 数组不含 drawn**——所以绝不能自己从 hand 里找 4 张来推选项，只能原样用 bridge 的 `kongs[]`。
- **仍需合成扩展夹具**：`kong_add` 与 `kong_an` 混合多项（例如 `kongs=[{kong_an,16},{kong_add,18}]`）、3/4 项、5/8 项（只测布局与滚动/边界）；`actions` 与 `kongs` 保持自洽即可。其余真实对局未出现的多杠组合不能靠 `auto_step` 碰运气（本规格 360 局未出现；且 `auto_step` 不可复现）。[B][?]

---

## 12. 托管（Managed / Auto-play）

- 归属：**纯客户端本地状态**，不在 bridge JSON 中，不持久化。Android `managed` 布尔。[S]
- 入口：牌桌 Header 右胶囊 `托管` ↔ `托管中`（§5.2）。仅 `!settled` 且不在 `exchangeOverlay/missOverlay/kongChooser`（`onHit` 守卫）时可切换；窗口态/`ai_only` 态可切换（`ai_only` 时切换无实际作用，见下）。首页无托管。[S]
- 开启（`false→true`）：清空 `selected`；`onManagedChanged(true)`：取消已排程的 autoTick，260ms 后执行 autoTick；Header 变金底「托管中」；若正处响应窗口，倒计时仍走，但 autoTick 会先调用 `auto_step` 让内置代理代替你响应（可能碰/杠/胡/过），窗口可能提前消失。[S]
- autoTick 循环 [S]：
  ```text
  autoTick():
    若 busy → 返回（本轮不重排；done/failed 时会重新 scheduleAuto）
    若 !managed || settled || route==home || route==lobby || aiOnly → 返回
    onAutoStep(): busy=true; bridge.auto_step(); 日志 AUTO_STEP; 成功→done(st)；失败→failed(msg)
  done(st)/failed(msg):
    busy=false; scheduleAuto(); scheduleAi()
  scheduleAuto():
    取消旧 autoTick；
    若 managed && !settled && route==table && !aiOnly → 420ms 后 autoTick
  ```
  即：开启后 **260ms** 首次自动步；之后每步完成再等 **420ms** 下一步；每步一次 `auto_step()`（可能一次推进多张电脑牌，直到你的事件）。`busy` 期间 Busy 胶囊显示 `托管中…`（因为 managed=true 且无 busyText）。[S]
- 关闭（`true→false`）：取消 autoTick；不清 `selected`（开启时已清）；若正有一次 `auto_step` 在途，它仍会返回并以新 state 重绘；之后手动操作恢复。`managed` 关闭后不再自动推进；若此时处于 `ai_only`，仍由 aiTick 200ms 回放（与 managed 无关）。[S]
- 自动推进的内容：`auto_step()` 用内置代理 `make_agent(level, style='rational')`；普通回合/窗口由代理 `decide`；若 `actions` 含 `miss`（正常 UI 不会在托管中进入，除非未来允许）自动选张数最少的一门；`exchange` 由代理 decide（实测可自动完成）。[S][B]
- `ai_only` 与托管：若托管中你自摸胡（auto_step 替你选 win），返回 `ai_only=true` → `scheduleAuto` 跳过，`scheduleAi` 排 200ms aiTick；Header 仍显示「托管中」（直到结算）；下一个 `done` 里 `scheduleAuto` 仍跳过（aiOnly），`scheduleAi` 继续。结算到达时 `setState` 将 `managed=false`。期间用户再点「托管」只会翻转 `managed` 显示但不会启动 auto_step（autoTick 遇 `aiOnly` 返回）；建议 iOS 在 `aiOnly` 时禁用该胶囊或点击无效果，避免困惑（Android 视觉会变但无行为）。[S][D]
- 结算：`nowSettled` 时 `managed=false`；清 `autoTick`/`aiTick`；结算摘要/详情/回看均不自动进行；点「再来一局」后新局 `managed=false`，需重新开启。[S]
- 返回大厅：`goHome` 设 `managed=false`，`onManagedChanged(false)` 取消 autoTick。[S]
- 与手动输入：Android `managed=true` 时 `H_ACTION` 与 `H_HAND` 被忽略；`H_MISS`、换三张槽/确认未拦截（缺陷）。**iOS 规范**：`managed==true` 时禁用全部手动输入：手牌槽、操作栏按钮、定缺卡、换三张槽/确认、多杠面板均不响应；仅 Header「托管中」（关闭）与「大厅」可点。浮层显示期间 Header 仍按 Android 不可点（即若未来允许在定缺/换三张时开启托管，才需要放开）——默认不放开，则这些浮层里不存在 managed=true 的可操作情形。[S][D]
- 联网模式：Android **无托管按钮**（服务端无客户端主动托管指令；断线 15 秒后由服务端托管）。iOS 阶段2 按联网协议另定。[S]

---

## 13. 结算摘要（本局结算）

### 13.1 显示条件、子路由与数据

- 显示条件：`state.settled == true && state.settle != nil`；此时 `over=true`、`actions=[]`、`phase="settled"`。`settle` 字段（§16.2）：`delta{seat:分}`, `totals[4]`, `liuju`, `next_dealer`, `pigs[]`, `callers{seat:fan}`, `no_call[]`, `wins[]`, `rows[]`, `ledger[]`。[S][B]
- 进入时：`settleSubroute = .summary`；`selected=nil`；`exchangePicks=[]`；`kongChooser=false`；`managed=false`；取消 autoTick；不自动开始下一局。[S]
- 数据来源：`rows` 含四家 `{seat, nick, delta, desc, won, melds, hand[], hand_count, missing}`；`totals` 为截止本局的累计分；`next_dealer` 为下一局庄家座位；`wins` 用于定位每位赢家的胡牌张 `wins[seat].tile`。所有 `desc` 为 bridge 预格式化中文。`delta` 与 `totals`、`settle.delta`（字符串键）三处数值应一致；展示以 `settle.rows[].delta`、`settle.totals` 为准。[S][B]
- 排序：**按 `delta` 降序；相同 delta 保持 `rows` 原始顺序（即座位 0→3 顺序）**——Android `Collections.sort` 稳定排序；Swift `sorted` 不保证稳定，必须 `enumerated().sorted { $0.element.delta != $1.element.delta ? $0.element.delta > $1.element.delta : $0.offset < $1.offset }`。例：seed2 中 老周 +6（座位2）排在 大刘 +6（座位3）前；05-settle 中 你 -17 排在 王婶 -17 前。[S][B][M]

### 13.2 遮罩与面板几何（设计单位）

- 遮罩：整屏 `#000000@80%`（盖住 Header、牌桌、牌墙、手牌），但牌桌仍先被完整绘制一遍。[S]
- 面板：`x=20..380`（宽 360u），`top = max(24, DH×0.09)`，`bottom = min(DH−24, DH×0.93)`；圆角 20u；填 `#0D3728@96.1%`；描边 `#E8C477` 2u。390×844：top=70.43u→全屏 115.67 pt；bottom=727.78u→756.6 pt；面板 x 19.5–370.5 pt。[S][D]
- 标题「本局结算」：22u 衬线 bold 金，中心 `(200, top+34)`。
- 副标题：`"第 {round} 局 · " + (liuju ? "流局 · 查叫 · " : "") + "累计记分"`；10u regular muted；`fitText(maxW=300u)`；中心 `(200, top+58)`。例：05-settle「第 3 局 · 流局 · 查叫 · 累计记分」；非流局「第 2 局 · 累计记分」。[S][M]

### 13.3 四行排名卡（每行）

- 行区域：`rowsTop = top + 74`；`rowsBottom = bottom − 148`；`rowH = (rowsBottom − rowsTop) / max(1, rows.count)`（通常 4 行）；第 i 行（已按 delta 降序）：`rt = rowsTop + i×rowH`；`rb = rt + rowH − 6`。行卡：圆角 10u；填 `#000000@20%`；矩形 `(34, rt+2) .. (366, rb)`；**无描边**。整卡可点 → 进入结算详情。[S][M]
  - 390×844：`rowsTop=144.43u`，`rowsBottom=579.78u`，`rowH=108.84u`；行卡 1：`rt=144.43`，`y=146.43..247.27u`（≈189.8–288.1 pt）；行卡 4：`rt=470.96`，`y=472.96..573.78u`（≈508.2–606.5 pt）。[D]
- 名称行：`nameY = rt + min(22, rowH×0.24)`；左对齐 `x=44`：`"{i+1}  {nick}"`；13.5u bold；`i==0`（第一名）用金 `#E8C477`，其余 `#FFF4D8`。`nick` 直接用 `rows[].nick`（你是「你」，无「（你）」后缀）。[S][M：05-settle「1 何叔」「2 三妹」「3 你」「4 王婶」]
- 本局分：右对齐 `x=356`，同一 `nameY`；15u bold；`delta>0 → "+{d}" #FFE08A`；`delta<0 → "{d}" #FF9C8E`；`delta==0 → "+0" #B7D1BE`。例：`+27`、`-17`、`+7`。[S][M]
- 描述行：`descY = nameY + min(19, rowH×0.20)`；左对齐 `x=44`；`fitText(row.desc, 170u)`；10.5u regular muted `#B7D1BE`。`desc` 取值（bridge 生成，原样展示）[S][B]：
  - 赢家：`"{types.join(' ')} {capped}番 {自摸|点炮}"`，如 `平胡 0番 自摸`、`清大对 大对子 清一色 3番 自摸`（05-settle 旧样例）、`金钩钓 大对子 2番 点炮`。`capped` 为封顶后番数（0..3）。
  - 花猪：`花猪（缺门残留 {residue}）`，例 `花猪（缺门残留 3）`。
  - 未胡未听：`未胡·未听`。
  - 未胡听牌：`未胡·听{fan}番`，例 `未胡·听2番`、`未胡·听0番`（听 0 番也会显示为听）。
  - 其他未胡：`未胡`。
- 累计：右对齐 `x=356`，同一 `descY`；`"累计 " + (total>=0 ? "+" : "") + total`；9.5u regular 金 `#E8C477`；`total = settle.totals[seat]`；`0 → 累计 +0`。例：`累计 +27`、`累计 -17`。[S][M]
- 牌面行：`tileY = descY + 11`；`x0=44`；`maxW=316u`；`maxH = max(12, min(30, (rb − tileY) − 2))`；调用 `drawPlayerTiles(row, wins, x0=44, y0=tileY, maxW=316, maxH)`。通常 `maxH=30u` → 牌高约 30u（29.25 pt）、宽 22.5u（21.94 pt）。[S][D]

#### 13.3.1 `drawPlayerTiles` 规则（摘要行内；回看不用它）

- 若 `hand.count + nWin == 0 && 无副露`：画占位文本（`hand_count>0` → `手牌 N 张未公开`，否则 `无手牌信息`），8.8u muted，左对齐 x0、y0+min(10,maxH/2)；返回 `min(16,maxH)`。真实单机结算不会触发（`settle.rows[].hand` 总是完整给出）。[S][B]
- 基础尺寸：`th = max(12, min(maxH, 38))`（通常 `min(30,38)=30`）；`tw = th×0.75`；`gap=1.0`；`groupGap=4.0`。`nWin = (row.won || winTile>=0) && winTile>=0 ? 1 : 0`；`winTile = wins.first{ $0.seat == row.seat }?.tile ?? -1`。`hasMelds = !melds.isEmpty`；`nHand = hand.count`；`hidden = nHand==0 && row.hand_count>0`。[S]
- 需要宽度：`meldsW = settlementMeldsWidth(melds, tw, th, gap, groupGap)`（各副露组按 `meldGroupWidth` 累加 + 组间 4.0 缩放值）；`extra = (hasMelds ? 4 : 0) + (hasMelds && (nHand>0 || nWin>0) ? 10 : 0) + (nWin>0 ? 4 : 0)`；`handW = nHand×tw + max(0,nHand−1)×gap`；`need = meldsW + handW + nWin×tw + extra`。若 `need > maxW`：`k=maxW/need`；`th*=k; tw*=k; gap*=k; groupGap*=k`（`extra` 不缩放，小误差与 Android 一致）。[S]
- 绘制顺序（x 从 44 起）[S]：
  1. 若有副露：先画副露金框：圆角 3.5u，填 `#E8C477@14.9%`，描边 `#E8C477@65.1%` 0.9u；矩形 `(x−2, y0−2, mw+4, th+4)`；再 `drawMeldsLeft(melds, x, y0, tw, th, gap, groupGap, ownerSeat=row.seat)`（`kong_add` backing 用 `#0C3626`；打杠横放来源按 `ownerSeat` 计算；四张/三张均按缩放后的 tw/th/gap/groupGap）；`x += mw + 4`；若 `nHand>0 || nWin>0`：画竖分隔线：填 `#E8C477@60%` 圆角 0.6u，矩形 `(x+1, y0+1, 1.2, th−2)`；`x += 6`。
  2. 手牌：逐张正面 `drawTile(hand[k], x, y0, tw, th, shadow=false)`；`x += tw+gap`。**结算行所有四家的手牌都明牌**（这是与牌桌/回看最大的区别）。
  3. 若有胡牌张：`x += 3`；`drawTile(winTile, x, y0, tw, th, shadow=false)`；`markWinningTile(x, y0, tw, th)`（金框+胡角标，按缩放后的 tw 算 `ms`）；`x += tw`。
  4. 若 `hidden`：8.4u muted 文本 `手牌{hand_count}张`（真实单机不触发）。
- 核对截图 05-settle：第 1 行何叔无副露：13 张手牌 + 1 张金框胡牌张（8筒？依样例），共 14 张；第 2 行三妹有碰（金框内 3 张）+ 手牌 10 张（无胡牌张，因为未胡）；第 4 行王婶有暗杠金框（三背一明）+ 手牌 10 张；第 3 行你没有副露，13 张手牌。全部牌均明牌。第 1 行把胡牌张（金框+胡角标）放在末尾，与手牌 13 张一起。[M]

### 13.4 下一局庄家

- `nd = settle.next_dealer`（0..3）；`mySeat = me.seat`（0）；`ndName = seatLabel(nd, rows, mySeat)`：`nd == mySeat` → `"你"`；否则取 `rows` 中该座位 `nick`；找不到再 `players[nd].nick`；再退 `SEAT_CN[nd]`。[S]
- 文案 `下一局庄家：{ndName}`，10u regular muted `#B7D1BE`，中心 `(200, bottom−124)`。例：05-settle「下一局庄家：何叔」；seed2 `next_dealer=1` →「下一局庄家：三妹」；若轮到你 →「下一局庄家：你」。[S][B][M]
- 轮庄规则（由 core 计算，UI 不实现）：一炮多响（同一张弃牌点炮 2–3 家）→ 点炮者做庄；否则 → 最先胡牌者（`win_log[0]`，即胡牌声明顺序）做庄；流局（无人胡）→ 原庄家连庄。`next_round()` 把 `dealer` 设为 `next_dealer`，`round+1`，保留同一批对手、难度、换三张设置、`totals`；`players[].score` 继续累计；`settle` 消失；`last_discard=null`；`message="第 N 局开始"`。[S][B]
- 联网（阶段2）：每局由服务端新建对局，默认东家起手，不按单机轮庄；Android 联网结算不显示下一局庄家（`next_dealer` 缺失时 `nd<0` 不画该行）。[S]

### 13.5 按钮与交互（摘要）

| 控件 | 矩形（设计单位） | 动作 | 禁用/备注 |
|---|---|---|---|
| 任意结算行卡 | `(34, rt+2, 332, rowH−8)` | `settleSubroute = .detail`；`scroll=0` | busy 时无效；排名第一行同样可点 |
| 「结算详情 ›」胶囊 | `x=57..199`，`y=bottom−110..bottom−78`（高 32u，r=16u） | 同上：→ `.detail` | 底 `#204435@60%`；边 `#E8C477@60%` 1.3u；字 12.5u bold 金居中；中心 `(128, bottom−94)` |
| 「终局牌桌 ›」胶囊 | `x=213..355`，同 y（中心 `(284, bottom−94)`） | `settleSubroute = .review`；`scroll=0` | 同样式 |
| 「再来一局」 | `x=57..199`，`y=bottom−66..bottom−24`（高 42u，r=10u） | `busy=true`；`busyText="正在洗牌…"`；写日志 `NEXT_ROUND online=false`；`bridge.next_round()`；成功→新 state（非结算）→ 定缺/换三张；失败→`flash("出错了："+msg)`，留在摘要 | 金按钮：外 `#B8862E` r10 填满；内缩 2u `#E8C477` r8；边 `#FFE7A8` 1.4u；字 16u bold `#1E2A1D` 居中。`busy` 时无效。**仅单机调用 `next_round`**；联网走 `again`（阶段2） |
| 「返回大厅」 | `x=213..355`，同 y（高 42u，r=10u） | 单机：直接 `goHome()`（无二次确认）：清 state/定时器/托管/选中/浮层/结算、删存档、`route=.home`；**不调用 bridge**。日志可加 `LEAVE_TABLE`（Android 无）[D] | 底 `#184A36`；边 `#E8C477` 1.4u；字 15u bold 金居中。`busy` 时无效 |

- 390×844 参考：中间胶囊 y=617.78..649.78u → 全屏 649.3–680.5 pt；底部按钮 y=661.78..703.78u → 692.2–733.2 pt；面板底 756.6 pt；「下一局庄家」中心 y=603.78u → 635.6 pt。[D]
- 结算摘要期间：Header 胶囊、牌桌手牌、操作栏等**全部不可点**（不是靠遮罩拦截，而是根本不注册命中；`drawSettle` 只注册行卡+4 按钮）；`onDraw` 仍会先画一遍牌桌，但被 80% 黑遮罩+面板盖住。回看期间禁操作见 §15。[S]
- 30s 思考/自动下一局：无；结算后无限等待用户操作。Android 无音效/动画；iOS 可加淡入/数字滚动但不得延迟可点状态。[S][D]
- 边界：`settle.rows` 长度恒 4（单机）；`delta` 全 0 的情况（理论极端）依然显示 4 行、`+0`；`rows` 为空时按 `rows.size()=0 → max(1,0)` 除零保护：`rowH=(rowsBottom−rowsTop)` 但无行可画；下一局庄家仍显示。[S]
- 再次结算守卫：`settleKey = "\(round)|\(settle 原始 JSON)"`；仅当 `settled` 且 key 变化时把子路由重置为 `.summary`；相同 key 的重复轮询不会把用户从详情/回看踢回摘要（联网轮询用；单机状态不变时不会重复触发）。[S]

---

## 14. 结算详情（得分明细）

### 14.1 进入与整体结构

- 进入：摘要中点「结算详情 ›」或任意行卡 → `settleSubroute = .detail`；`scroll=0`（顶部）。[S]
- 展示的是 `settle.ledger`（逐笔：`from,to,points,kind,reason`）按**座位**汇总成「分 - 原因 - 谁给谁」；不展示牌面（牌面在摘要里）。[S][M：11-settle-detail]
- 四行顺序与摘要一致：按 `delta` 降序、稳定排序（§13.1）。[S]

### 14.2 ledger 聚合规则（必须精确复刻）

```swift
struct DetailEntry { let isIn: Bool; var points: Int; let otherSeat: Int; let reason: String }
func seatEntries(_ settle: Settle, seat: Int, rows: [SettleRow], mySeat: Int) -> [DetailEntry] {
    var out: [DetailEntry] = []; var index: [String: Int] = [:]   // 保持首次出现顺序
    for it in settle.ledger {
        if it.points == 0 { continue }
        let isIn: Bool; let other: Int
        if it.to == seat { isIn = true; other = it.from }
        else if it.from == seat { isIn = false; other = it.to }
        else { continue }
        let key = (isIn ? "I|" : "O|") + "\(other)|" + it.reason
        if let pos = index[key] { out[pos].points += it.points }
        else { index[key] = out.count; out.append(DetailEntry(isIn: isIn, points: it.points, otherSeat: other, reason: it.reason)) }
    }
    return out
}
```

- 合并键 = 方向（收/付）+ 对方座位 + `reason`（不含 `kind`）；`points` 为每笔正数累加。相同对方但不同 reason 分列（例：`给 三妹 · 自摸 · 平胡 0番` 与 `给 三妹 · 花猪赔付` 两行）；同一 reason 的多笔合并（如多次暗杠同一 reason 各 2 分 → +6）。[S]
- 对手名字 `otherName = seatLabel(other, rows, mySeat)`：`other == mySeat` → `"你"`；否则 `rows` 中 `nick`。显示：`isIn ? "来自 {otherName}" : "给 {otherName}"` + `" · " + reason`。[S]
- 每条分值：`signed = isIn ? points : -points`；文本 `(signed >= 0 ? "+" : "") + signed`（负数自带 `-`）；颜色 `signed >= 0 ? #FFE08A : #FF9C8E`；9.6u bold。[S]
- 排序：**不按理由排序**，按 `ledger` 中首次出现顺序（即 Python 计分顺序：杠分 → 杠上炮转移 → 胡牌 → 花猪 → 花猪退杠 → 查叫 → 未听退杠 → 犯规）。例：seed2 的 `你` 行顺序为：来自老周·贴杠、来自大刘·贴杠、给三妹·自摸…、给三妹·花猪赔付、给老周·花猪赔付、给大刘·花猪赔付、给老周·花猪·退杠分、给大刘·花猪·退杠分。[S][B]
- 可能的 `reason` / `kind` 全集（来自 `core/score.py` 与实测）[S][B]：

| kind | reason 取值（原样） | 说明 |
|---|---|---|
| `kong` | `暗杠` / `贴杠` / `点杠` | 杠分：暗杠 2 分/家、贴杠 1 分/家、点杠 2 分由点杠者付（`reason` 固定为杠型名；实际分值看 `points`） |
| `kong_transfer` | `杠上炮 · 转给胡家` | 杠上炮：开杠者把该杠收入转给该弃牌的胡牌者（多家胡按规则分） |
| `win` | `自摸 · {types} {fan}番` 或 `点炮 · {types} {fan}番`（无 types 时中间不出现多余分隔，如 `自摸 · 平胡 0番`；types 如 `清一色 2番`） | 胡牌赔付：每笔金额 = `2^fan + (自摸?1:0)`；自摸向此刻未胡者收，点炮向放炮者收；`fan` 为封顶后番数。实测例：`点炮 · 七对 2番`、`自摸 · 清一色 3番`、`自摸 · 金钩钓 大对子 3番`、`点炮 · 平胡 海底炮 1番` |
| `pig` | `花猪赔付` | 流局查花猪：花猪者赔每家 8 分（`points=8`/笔） |
| `call` | `查叫 · 听{N}番` | 流局查叫：未听者按每个听牌者的理论最大番赔付（`2^N`，封顶 3 番） |
| `kong_refund` | `花猪 · 退杠分` 或 `未听 · 退杠分` | 退杠分：花猪者/未听者退回本局所开杠所得（逐笔原路退回；杠上炮已转移的不退） |
| `fault` | `犯规赔付` | 仅在犯规处理路径出现；正常单机 0.7.0 实测未出现（保留映射） |

- 说明：结算明细分值之和按座位汇总必须等于 `delta`（core 保证）；UI 不重新计分、不重算番数、不翻译 `reason`。如需本地化/美化文案，仅做字符串展示层映射并保留原意，且不得改变 `points`/方向/合并键语义。[S]

### 14.3 面板几何与文字（设计单位）

- 遮罩：整屏 `#000000@80%`。[S]
- 面板：`x=14..386`（宽 372u）；`top = max(14, DH×0.03)`；`bottom = min(DH−14, DH×0.97)`；圆角 20u；填 `#0D3728@96.1%`；描边 `#E8C477` 2u。390×844：top=23.48u→全屏 69.9 pt；bottom=759.09u→787.1 pt；面板 x 13.65–376.35 pt。[S][D]
- 标题「结算详情」：19u 衬线 bold 金，中心 `(200, top+27)`。
- 副标题：`"第 {round} 局 · " + (liuju ? "流局 · 查叫" : "本局结算") + " · 得分明细"`；9.5u regular muted；`fitText(220u)`；中心 `(200, top+48)`。例：流局「第 3 局 · 流局 · 查叫 · 得分明细」；非流局「第 2 局 · 本局结算 · 得分明细」。[S]
- 左上胶囊「‹ 返回」：`x=22..80, y=top+9..top+32`（宽 58u、高 23u、r=11.5u）；底 `#204435@60%`；边 `#E8C477@40%` 1.1u；字 11u bold 金，中心 `(51, top+20.5)`；命中整个胶囊矩形（iOS 扩到 ≥44pt）。[S]
- 右上胶囊「终局牌桌」：`x=306..378, y=top+9..top+32`；同样式；字 11u bold 金，中心 `(342, top+20.5)`；命中整个胶囊矩形。[S]
- 标题中心 x=200，左右胶囊对称；截图 11 中左上「‹ 返回」、右上「终局牌桌」。[M]
- 可滚区域：`viewTop = top + 60`；`viewBottom = bottom − 12`；`viewH = viewBottom − viewTop`；内容从 `viewTop` 开始（`contentH = 4 + Σ 各行卡片高`）；`maxScroll = max(0, contentH − viewH)`；裁剪矩形 `x=14..386, y=viewTop..viewBottom`；内容整体上移 `scroll`（0..maxScroll）。390×844：`viewTop=83.48u→128.4pt`；`viewBottom=747.09u→775.4pt`；`viewH=663.61u→647.0pt`。[S][D]
- 行卡高度：`h_i = 54 + max(1, entries.count)×14.5 + 6`（单位 u）；`contentH = 4 + Σ h_i`。例：4 条明细 → 54+58+6=118u；8 条 → 54+116+6=176u；空（0 条）→ 54+14.5+6=74.5u（仍留一行空态高度）。[S][B：seed2 各行条数 4/5/5/8 → contentH=4+(54+58+6)+(54+72.5+6)+(54+72.5+6)+(54+116+6)=4+118+132.5+132.5+176=563u；390 viewH≈663.6 → 不滚动；长局可超。]
- 行卡绘制：`ct = viewTop + Σ_{j<i} h_j − scroll`；`cb = ct + h_i − 6`；圆角 12u；填 `#000000@20%`；描边 `#E8C477@20%` 0.8u；矩形 `(24, ct+2) .. (376, cb)`。[S]

### 14.4 每行内容（设计单位）

- 行头（`ct+20`）：左对齐 `x=36`；`"{SEAT_CN[seat]} · {nick}" + (seat==mySeat && nick != "你" ? "（你）" : "") + (dealer==seat ? " · 庄" : "")`；`fitText(190u)`；12.5u bold；`i==0` 金 `#E8C477`，其余 `#FFF4D8`。座位前缀用座位号映射东/南/西/北；`dealer = state.dealer`（本局庄家，不是下一局）。例：`南 · 三妹`、`东 · 你 · 庄`、`北 · 王婶`；若第二行是庄家则 `西 · 老周 · 庄` 且仍用非金（只有排名第 1 行金色）。[S][B][M：11-settle-detail]
- delta（`ct+20`）：右对齐 `x=364`；16u bold；颜色/符号同摘要（正 `#FFE08A` 带 `+`、负 `#FF9C8E`、0 `#B7D1BE` 显 `+0`）。[S][M]
- 描述（`ct+38`）：左对齐 `x=36`；`fitText(row.desc, 185u)`；9.6u regular muted；内容同 §13.3 的 `desc`（如 `平胡 0番 自摸`、`未胡·听2番`、`花猪（缺门残留 3）`）。[S][M]
- meta（`ct+38`）：右对齐 `x=364`；`(missing∈0..2 ? "缺{条|筒|万} · " : "") + "累计 " + (total>=0 ? "+" : "") + total`；9.6u regular 金 `#E8C477`。例：`缺条 · 累计 +14`、`缺万 · 累计 -26`。`missing=-1` 时仅 `累计 ±N`。[S][M]
- 明细列表：起始 `ey = ct + 54`；每条占 14.5u 行高：[S]
  - 分值：左对齐 `x=36`；9.6u bold；`signed` 与颜色同 §14.2。
  - 说明：左对齐 `x=78`；`fitText(who + " · " + reason, 264u)`；9.2u regular muted。`who = isIn ? "来自 {otherName}" : "给 {otherName}"`。例：`来自 你 · 自摸 · 平胡 0番`、`给 三妹 · 花猪赔付`。
  - 若 `entries.isEmpty`：在 `ey=ct+54` 画 `本局无得分往来`，9.4u regular muted，左对齐 x=36。（理论上每人至少有一笔，除非全 0 分；仍实现空态。）[S]
- 无图标、无分隔线；行卡之间 6u 间隙（`cb=ct+h−6`）。[S]

### 14.5 滚动、滚动条、提示与命中

- 滚动：Android 自绘：`ACTION_DOWN` 记录 `settleDownY`、`settleScrollStart`、`settleMoved=false`；`ACTION_MOVE`：`dy = y−downY`；`|dy| > 3u` 视为拖动；`want = settleScrollStart − dy/U`；`scroll = clamp(want, 0, maxScroll)`；重绘。`ACTION_UP` 重置 moved。`maxScroll ≤ 0.5` 时不可滚动。仅在 `.detail` 子路由生效。[S]
- iOS 建议 [D]：用 `ScrollView`（竖向、可惯性滚动）承载四行卡；`showsIndicators: false` + 自绘滚动条/提示，或直接用系统指示器并保留「上下滑动查看」提示。若要逐像素对齐 Android，可自绘滚动条：位置 `x=379..382.5u`（宽 3.5u，圆角 1.75u）；`frac = viewH/(viewH+maxScroll)`；`barH = max(18, viewH×frac)`；`barY = viewTop + (viewH−barH)×(scroll/maxScroll)`；填 `#E8C477@66.7%`。**仅当 `maxScroll > 0.5` 时**显示滚动条与底部提示胶囊。[S]
- 底部提示胶囊（可滚动时）：`x=156..244, y=bottom−28..bottom−12`（高 16u，r=8u）；底 `#0D3728@93.3%`；边 `#E8C477@53.3%` 1.1u；字 `上下滑动查看` 8.6u regular 金，中心 `(200, bottom−20)`；覆盖在内容之上（不占内容高度）。[S]
- 命中规则（`.detail` 激活时）[S]：
  - `ACTION_DOWN`：先检查 `H_SETTLE_BACK`（22..80 × top+9..top+32）→ 返回摘要（`scroll=0`）；再 `H_SETTLE_TABLE`（306..378 × top+9..top+32）→ 进入回看（`detail=false, review=true, scroll=0`）；其他位置只开始拖动跟踪，**不触发任何牌桌/摘要操作**。
  - `ACTION_MOVE`：滚动；`ACTION_UP/CANCEL`：结束。
  - 因此详情页是模态的：没有点击穿透；Header/牌桌完全不可达。iOS 用全屏 overlay + `allowsHitTesting` 隔离；两个胶囊 Button 放在 ScrollView 之外（固定顶部）。
- 滚动位置：每次进入详情重置 0；返回摘要再进入重新 0（Android `H_SETTLE_BACK` 设 scroll=0；`H_SETTLE_DETAIL` 也设 0）。[S]
- 390×844：四行卡若内容 563u < viewH 663.6u → 无滚动条、无提示；长明细（如 10+ 笔）才出现。截图 11 的 4 行内容超长是因为该合成样例每家有 4–8 条，且卡片高较大；真实同规模也可能出现滚动，需在 UI 测试中构造 8+ 条明细验证滚动与提示。[S][B][D]

### 14.6 完整示例（真实 seed=2 流局；供快照测试）

输入见附录 C 复现脚本；`settle.ledger` 见附录 C.3。渲染结果（摘要 + 详情）：

```text
摘要（按 delta 降序；并列 +6 保持 老周(2) 在 大刘(3) 前）：
1  三妹   +14   平胡 0番 自摸              累计 +14
2  老周   +6    未胡·听2番                 累计 +6
3  大刘   +6    未胡·听0番                 累计 +6
4  你     -26   花猪（缺门残留 3）         累计 -26
下一局庄家：三妹        （next_dealer=1；flow: 自摸胡者三妹最先胡 → 做庄）

详情：
南 · 三妹    +14   平胡 0番 自摸            缺条 · 累计 +14
    +2  来自 你 · 自摸 · 平胡 0番
    +2  来自 老周 · 自摸 · 平胡 0番
    +2  来自 大刘 · 自摸 · 平胡 0番
    +8  来自 你 · 花猪赔付

西 · 老周    +6    未胡·听2番               缺筒 · 累计 +6
    -1  给 你 · 贴杠
    -2  给 三妹 · 自摸 · 平胡 0番
    +8  来自 你 · 花猪赔付
    +1  来自 你 · 花猪 · 退杠分

北 · 大刘    +6    未胡·听0番               缺万 · 累计 +6
    -1  给 你 · 贴杠
    -2  给 三妹 · 自摸 · 平胡 0番
    +8  来自 你 · 花猪赔付
    +1  来自 你 · 花猪 · 退杠分

东 · 你 · 庄    -26   花猪（缺门残留 3）    缺万 · 累计 -26
    +1  来自 老周 · 贴杠
    +1  来自 大刘 · 贴杠
    -2  给 三妹 · 自摸 · 平胡 0番
    -8  给 三妹 · 花猪赔付
    -8  给 老周 · 花猪赔付
    -8  给 大刘 · 花猪赔付
    -1  给 老周 · 花猪 · 退杠分
    -1  给 大刘 · 花猪 · 退杠分
```

- 核对：`你`：+1+1−2−8−8−8−1−1 = −26 ✓；`老周`：−1−2+8+1=+6 ✓；总额 0 ✓。行卡条数 4/5/5/8，总高 563u。摘要行第 4 名「你」的 `desc` 为花猪而非未胡；`missing=2` → 缺万；`dealer=0` → 详情里「东 · 你 · 庄」。三妹 `missing=0` → 缺条。[B]

---

## 15. 终局牌桌回看（Review）

- 进入：摘要「终局牌桌 ›」或详情右上「终局牌桌」→ `settleSubroute = .review`；`scroll=0`。进入后**不调用 bridge**，不再取新状态；展示的是结算那一刻的 `state`（`settled=true`，含 `river`, `last_discard`, `players`, `hand`, `drawn=-1`, `wall_left` 等）。[S]
- 画面：**不压暗**；完整牌桌按 §7 绘制，但以结算态参数渲染：[S][M：13-settle-review]
  - Header：仍显示「第 3 局 · 剩 0 张」/「大厅」/「托管」；`settled=true` → 不注册命中（视觉正常，但点不动）。
  - 四家：头像 `active=false`（`over=true`）；头像上不再有活跃金边/光晕；`lastDiscard` 金晕被抑制（即使 `last_discard` 非空）；已胡者显示「已胡」徽章、未胡者仍显示缺门徽章；庄家圆点按 `state.dealer`（本局庄家；例 13-review 中你为庄）；昵称/累计分照常（累计=本局后 totals）；分数胶囊如 `+7`、`-17`、`+27`、`-17`。
  - 其他三家手牌：仍为**牌背**（张数=`hand_count`）+ 已胡者的 1 张金框胡牌明牌；非赢家手牌不翻明（与结算摘要不同）。副露四家明牌；补杠/暗杠/打杠按 §7.4.4（补杠牌底用 `#0E4733`，因为回看走牌桌绘制路径，不是结算行；例如 12-kongs 的牌桌态）。[S][M]
  - 自己：手牌明牌（正常 27.2×36.27 单行；若有 `win_tile` 则末尾金框胡牌张；若已胡 `drawn=-1`）；自己副露在 `meldTop`；不显示操作按钮（`actions=[]`、`win=nil`、`settled=true`）；状态提示为 `终局牌桌 · 可复盘`（11.5u bold `#FFE9B8` 中心 x=240,statusY）；底部提示为 `终局牌桌 · 点击下方返回结算`（10u regular `#D7E8DA@60%` 中心 (200, DH−24)）。
  - 中央：毛毡、牌墙圆盘（`wall_left`，流局/三家胡完通常 0，也可能非 0 如三家胡完剩牌）；四家牌河（最终仍在牌河的牌）；当前弃牌大牌：**只要 `last_discard != null` 就照常显示**（`drawLastDiscard` 不判断 settled）。因此：点炮胡收走最后一张弃牌时通常 `last_discard=null`（13-review 即此）；自摸结束或流局最后一张无人响应时 `last_discard` 可能非空（如 seed2 为 `{seat:2,tile:9}`），回看时左上角会显示该牌的大牌面板。这是数据相关行为，iOS 必须按 `last_discard` 有无渲染，不能写死“回看不显示”。[S][B][M]
  - 牌墙/牌河/最后弃牌等与结算瞬间一致；不展示结算面板；不展示任何结算行/得分明细（分数只在座位分数胶囊与累计分里）。[S][M]
- 底部按钮「返回结算」：`x=140..260`（宽 120u）、`y=DH−72..DH−42`（高 30u）、圆角 15u；底 `#123526@80%`；描边 `#E8C477@80%` 1.3u；字 12u bold 金，中心 `(200, DH−57)`。390×844 → 全屏 x 136.5–253.5 pt，y 739.8–769.1 pt；中心 y≈754.4 pt。**仅此按钮可点**，点击 → `subroute = .summary`（回摘要，不回到详情）。[S][M]
- **回看期间禁操作**：`onTouchEvent` 在 `settleShown && settleTableView` 分支中只处理 `ACTION_DOWN` 的 `H_SETTLE_RETURN`；其他坐标（手牌、Header、牌河）全部吞掉；不滚动、不选牌、不弹确认；`busy` 期间（理论上无）也无效。iOS 用覆盖层命中隔离 + 不注册任何牌桌手势；底部的返回按钮要高于手牌区并确保可点。[S]
- 返回/离开路径：[S]
  - 「返回结算」→ 摘要。
  - 若未来加系统侧滑返回：Android 硬件返回在回看的语义是“回到摘要”（`settleTableView=false`）；详情是“回到摘要”；摘要是“回首页（无确认）”。iOS 建议不提供交互式侧滑关闭整页；如实现边缘轻扫，仅作为“返回上一子页”的快捷键并遵循同一映射。[D]
  - 从详情进入回看后点「返回结算」→ 摘要（不是详情）。再点「终局牌桌」→ 回看；点「结算详情」/行卡 → 详情。
- 回看不是逐手复盘：只有终局快照；不提供上一步/下一步/牌谱；`messages` 最近 6 条不保证完整时序，不建议用于复盘 UI。[S][B]

> **注：与 bridge-audit §9.3 的口径差异（评审请留意）**。bridge-audit 文档称“Android 的终局牌桌就是 `rows[].hand/melds + wins`，回看即四家完整牌面”。经核对 Android 源码与本规格截图，**该说法只适用于结算摘要行**：
> - `drawPlayerTiles`（用 `rows[].hand/melds/wins` 明牌）只在 `drawSettle`（摘要）里调用；回看走 `drawSettleTableView` → `onDraw` 的 `drawSeat/drawOwnArea` → `otherHandSlots(pl)`，其他三家只画 `hand_count` 张牌背 + 已胡时 1 张明牌胡牌张。`13-settle-review.png` 可见三妹（未胡、有碰）手牌为牌背，王婶/何叔为牌背 + 金框胡牌张——没有把 `rows[].hand` 摊开。[S][M]
> - 因此 iOS P0 复刻 Android：**摘要四家全明牌；回看只亮自己的手牌与各家的副露/胡牌张，其他家手牌仍牌背**。若产品希望“回看=四家全明牌”，数据确实够（`settle.rows[].hand + melds + wins[].tile` 可还原；每杠多 1 张实体牌），可以另做开关/设计，但**不要误以为 Android 已这样做**；这也会影响 `13-settle-review` 的截图对照。[D][?]
> - 相关：`settled_liuju.json` 的 `last_discard={"seat":2,"tile":17}` 表明流局终局回看时左上大牌仍会出现（与 §15 的数据相关说明一致）。

---

## 16. bridge 字段 → UI 映射与数据规则

### 16.1 顶层字段（真实 `create_table/act/.../state` 输出的并集）

| 字段 | 类型 | 出现/空值 | UI 用途与规则 |
|---|---|---|---|
| `ok` | Bool | 恒 true | 可选断言 |
| `contract_version` | String | `"mobile-view/v1"` | 启动/首包校验；不匹配时显示错误/降级而非崩溃；写日志 |
| `core_version` / `version` | String | `"0.7.0"` | 版本显示/日志；不用于逻辑分支 |
| `round` | Int | ≥1 | Header「第 R 局」；结算副标题；`settleKey` |
| `dealer` | Int 0..3 | 本局庄家 | 庄家圆点（四家）；详情 `· 庄`；**不是下一局庄家**（看 `settle.next_dealer`） |
| `wall_left` | Int 0..55 | 牌墙剩余 | Header「剩 N 张」；牌墙圆盘数字 |
| `phase` | String | `exchange/miss/play/window/settled` | 浮层判定（配合 actions） |
| `turn` | Int -1..3 | 当前行动者（行牌/窗口期可能为打出者） | 仅用于其他三家头像 `active`：`!over && turn==seat`；`settled` 时是残留值（可能 2），**先判 `!over`**；窗口高亮用 `window.from`，不用 `turn` |
| `over` | Bool | 本局结束 | 头像 active 判定；`settled` 时 true |
| `settled` | Bool | 是否已结算 | 与 `settle != nil` 联合决定结算 UI |
| `ai_only` | Bool | 人类已胡、未结束、未结算 | §17.4 回放；`actions=[]` |
| `totals` | [Int×4] | 累计分（含已结算各局；**不含当前未结算局**） | 自己「累计 ±N」用 `players[0].score`（=totals[0]）；其他家分数胶囊用 `players[seat].score`；结算摘要累计用 `settle.totals`；注意：牌桌/回看里是**历史累计**，本局输赢只在结算面板显示 |
| `players` | [Player×4] | 见 §16.1.1 | 四家头像/昵称/分数/徽章/副露/胡牌张；**自己的一切状态（除手牌）也从 `players[0]` 取** |
| `me` | Object | `{seat:0, nick:"你", hand_count, missing, residue, melds, suit_counts}` | 定缺张数 `suit_counts`（**含 `drawn`**，即完整手牌；无 drawn 时即 hand 计数）；自己的副露可读 `players[0].melds`（含 from）；`me` 无 score/won/win_tile，不要从 `me` 取这些 |
| `hand` | [Int] | 已排序；**不含 `drawn`**；结算后仍为己方手牌（已扣胡牌张；同 id 其它副本可仍在） | 完整手牌 = `hand + [drawn]`（`drawn>=0` 时）；自己手牌槽（§7.4.1）；换三张/定缺索引映射；回看明牌；`me.hand_count`/`suit_counts` 按含 drawn 计，而 `hand.count` 不含 |
| `drawn` | Int -1..26 | 仅当未结束、`turn==0`、`drawn` 非空且 `actions∋discard`（含自摸/杠可选）时为刚摸牌 id；否则 -1；庄家起手 14 张时 -1；自摸后 -1 | 自己手牌最右独立槽（+6.4 间距、浅金框）；`hand.count + (drawn>=0)` 为手牌数 |
| `actions` | [String] | 合法动作全集（见 §16.1.2） | 决定按钮/浮层/可选状态；**唯一权限来源**；`settled`/`ai_only` 时 `[]` |
| `window` | Object/null | `{tile, from, left}`（仅自己待响应；`left` 0..8） | 响应窗口、倒计时、响应大牌、从家名字 |
| `kongs` | [Object] | `[{kind:"kong_an"|"kong_add", tile}]`；仅 actions 含 kong_* 时非空 | 单杠直发/多杠面板 |
| `river` | [[Int]×4] | 每家仍在牌河里的牌（升序）；初始 `[[],[],[],[]]` | 四区牌河；被取走即消失 |
| `last_discard` | Object/null | `{seat, tile}`；最新仍在牌河里的弃牌；被碰/杠/胡取走→null；**结算态也可能非空** | 当前弃牌大牌、刚出金晕/金名（仅 `!settled`）；回看数据相关显示 |
| `message` | String | 最近一条事件文案（如 `轮到你出牌`、`你 胡 8万 自摸 大对子`、`第 1 局开始`） | Android **未用于牌桌**（牌桌状态文案是本地按 actions 生成的，见 §7.5.1）；日志/调试可用；不建议直接显示，以免与本地状态文案不一致 |
| `messages` | [String] | 最近 6 条（`_msgs[-6:]`） | Android 不显示；顺序在结算样例中可能非严格时间序；仅调试日志/可选公告，不作 UI 数据源 |
| `settle` | Object（仅结算） | 见 §16.2 | 结算摘要/详情/回看；非结算无此键 |
| 联网字段 `online`, `room_code` 等 | — | 仅联网 table 有 | 阶段2；单机不存在 |

#### 16.1.1 `players[i]`

`{seat, nick, hand_count, missing, won, win_tile, win_from, melds:[{kind, kind_cn, tile, from}], score}` [B]

- `nick`：你固定 `"你"`；其他三家来自档案昵称（可能重复时 bridge 加后缀 `2` 等；可能 2–4 个汉字/其他字符；布局按居中自适应，不截断昵称；极端长昵称需测试或按宽度压缩）。
- `hand_count`：当前手牌张数（不含副露；自摸/点炮胡后不含被取出的胡牌张）；其他三家牌背数量 + 是否追加胡牌明牌。
- `missing`：-1 未定缺；0/1/2 条/筒/万。定缺后一直保留；胡牌后仍保留（但徽章显示「已胡」优先）。
- `won` / `win_tile` / `win_from`：已胡标志、胡牌张 id（-1 未胡/未知）、放炮者座位（自摸 -1）。其他三家手牌末端追加 `win_tile`；自己 `players[0].won` 时追加；结算行 `settle.wins` 另有同值。
- `melds[]`：`kind` 为 `pung / kong_an / kong_add / kong_direct`；`kind_cn` 为 `碰 / 暗杠 / 贴杠 / 杠`（仅文案参考；绘制按 `kind`）；`tile` 0..26；`from` 来源座位（-1 无；`pung/kong_an/kong_add` 通常为碰/杠来源，`kong_direct` 必为放杠者；`kong_add` 的 from 不参与画法）。自己 `players[0].melds` 与 `me.melds` 均带 `from`（源码注释“me.melds 没有”已过时；以 `players[0]` 为准）。[S][B]
- `score`：`totals[seat]` 的副本，累计分；**首局为 0**，结算后更新为含本局后的累计。牌桌中显示的是“上一局结束后的累计”，不是实时本局分。[S][B]

#### 16.1.2 `actions` 全集与 UI 对应

| 状态 | actions（实测/推导） | UI |
|---|---|---|
| 换三张 | `["exchange"]` | 换三张浮层（可提交 exchange） |
| 定缺 | `["miss"]` | 定缺浮层（三卡） |
| 自己回合仅出牌 | `["discard"]` | 手牌可选；无操作按钮；提示“点牌选择…” |
| 自己回合可暗杠 | `["discard","kong_an"]` | 手牌可选 + 蓝色「杠」；`kongs` 至少 1 项 `kong_an` |
| 自己回合可贴杠 | `["discard","kong_add"]` | 同上；`kongs` 含 `kong_add` |
| 自己回合可自摸 | `["discard","win"]` | 手牌可选 + 红色「胡」 |
| 自己回合多种兼有（推导） | `["discard", "kong_an"?, "kong_add"?, "win"?]` | 「胡」+「杠」（杠显示一项，点击按 kongs 数量决定直发/面板） |
| 响应窗口 | `["pung","pass"]` / `["pung","kong_direct","pass"]` / `["win","pass"]` / 其他含 `win/kong_direct/pung/pass` 的组合 | 按固定顺序显示 胡/杠/碰/过；倒计时 |
| 等待电脑/`ai_only` | `[]` | 无按钮；提示/状态按 §7.5.1 |
| 结算 | `[]` | 结算面板；牌桌不可操作 |
| 其他玩家已胡/出局 | `actions(seat)` 可能 `[]` | 与你无关；`players[].won` 控制徽章/胡牌张 |

> 注意 `actions` 中的 `"win"` 在窗口态表示点炮胡、在 `window==nil` 的自己回合表示自摸胡；按钮外观同为红色「胡」，但调用都是 `act('win')`，由 core 按相位处理。`"pung"` 只会出现在窗口；`"kong_direct"` 只会出现在窗口；`"kong_an"/"kong_add"` 只会出现在自己回合。`"pass"` 只会出现在窗口。[S][B]

### 16.2 `settle` 字段

`{delta:{seatStr:Int}, totals:[Int×4], liuju:Bool, next_dealer:Int, pigs:[Int], callers:{seatStr:Int}, no_call:[Int], wins:[{seat,tile,types:[String],fan:Int,selfdraw:Bool,from:Int}], rows:[{seat,nick,delta,desc,won,melds,hand:[Int],hand_count,missing}], ledger:[{from,to,points,kind,reason}]}` [B]

- `delta`：本局净分（字符串键）；`totals`：含本局后的累计分；`rows[].delta` 与 `delta[str(seat)]` 一致；`rows[].desc` 见 §13.3；`rows[].hand` 为结算时各家手牌（升序；已扣胡牌张；不含副露用牌），**用于摘要明牌**；`rows[].melds` 同 players；`rows[].missing` 用于详情 meta；`rows[].won` 用于是否追加胡牌张（与 `wins` 交叉验证）。
- `liuju`：是否流局（牌墙摸完/荒庄，即使已有人胡；此时才计算花猪/查叫）；结算副标题与详情副标题加「流局 · 查叫」。三家胡完提前结束（`wall_left>0`）时为 false。
- `next_dealer`：下一局庄家（§13.4）。
- `pigs`：花猪座位列表；`callers`：听牌者→理论最大番；`no_call`：无叫者。UI 默认不单独展示这些数组（已体现在 `rows[].desc` 与 ledger），可用于调试或增强标签；不要重复计算。
- `wins[]`：胡牌记录（胡牌顺序=声明顺序）；`tile` 胡牌张；`types` 番型名列表；`fan` 为封顶番数；`selfdraw`；`from` 点炮者/-1。摘要用 `wins` 定位每位赢家胡牌张；`types/fan` 可用于详情加粗/调试，但 `desc/reason` 已含。
- `ledger[]`：逐笔转账（分-原因-谁给谁）；详情唯一数据源（§14.2）；`points` 恒正；`kind/reason` 见 §14.2 表；零分项 bridge 已过滤（仍跳过 0 防御）。
- `delta`/`totals`/`ledger` 关系：对每座位，Σ(收) − Σ(付) = `delta[seat]`；`totals[seat]` = 上一局 totals + delta；全体 delta 之和 = 0。自动化测试可断言（不修改 bridge）。[S][B]

### 16.3 累计分、轮庄、状态文案的展示规则汇总

| 展示位置 | 数据 | 格式 | 说明 |
|---|---|---|---|
| 牌桌其他三家分数胶囊 | `players[seat].score` | 正 `+N` 金；负 `-N` 红；0 `0` 灰 | 累计分（历史已结算局），不含本局未结算输赢 |
| 牌桌自己累计 | `players[0].score`（或 totals[0]） | `累计 +N` / `累计 -N` / `累计 +0`，金 | 始终带符号；9.5u |
| 结算摘要每行「累计」 | `settle.totals[seat]` | `累计 +N` 金 | 含本局后的累计 |
| 给玩家回看/详情行 | 同上 | meta `缺X · 累计 ±N` | `missing` 来自 rows；缺门 -1 时不写前缀 |
| 下一局庄家 | `settle.next_dealer` | `下一局庄家：{seatLabel}` | 本轮庄家看 `state.dealer`（庄标/详情 · 庄），下一局看 `settle.next_dealer` |
| 再次开局 | `next_round()` | `round+1`、`dealer=next_dealer`、`totals` 保留、`players[].score` 同步 | 同一批对手、同一 level/exchange_three；`settle` 消失、`last_discard=null` |
| 结算条件文案 | `settle.liuju` | 摘要：`第 R 局 · {流局 · 查叫 · }累计记分`；详情：`第 R 局 · {流局 · 查叫|本局结算} · 得分明细` | 流局含有人胡但牌墙摸完；花猪/查叫只在流局结算 |

### 16.4 bridge 无法直接支持的 UI 需求与已知缺口（重要）

| # | UI 需求 | bridge 现状 | iOS 处理建议 |
|---|---|---|---|
| G1 | 首页「联网对战」、联网大厅/房间/牌桌/联网结算 | `mjpilot.bridge` **没有**任何联网函数；`mjpilot/android_online.py` 是 Android 专属兼容层（`online_connect/create/join/ready/start/rooms/leave/again/act/state/close` 等，未纳入 bridge） | 阶段1（本规格范围）：按钮保留外观但点击提示「联网对战将在后续版本开放」，或由构建开关隐藏；**不要**伪造联网 UI。阶段2 另行基于 `mjpilot/net` + 协议实现，并补 iOS 规格；见 `design/20` Phase 2/3 与 `docs/ios/state-matrix.md` |
| G2 | 联网「再来一局」/下一局庄家 | 联网每局由服务端新建对局、默认东家起手；`settle.next_dealer` 语义只对单机；Android 联网结算不显示下一局庄家 | 阶段2 单独处理；单机按 §13.4 |
| G3 | 多杠选择面板 | `kongs`/`actions` 支持；本规格 360 局 `auto_step` 未出现，但 **bridge-audit 的 `ios/Fixtures/kongs_multi_an.json` 已是真实 2 项多杠状态**（`kongs=[{kong_an,10},{kong_an,16}]`，`drawn=16`）；Android 无该面板的截图/预览，视觉仅源码 | 直接用 `kongs_multi_an.json` 做布局/命中/动作发送测试；仅混合 `kong_add`、3/4/5/8 项等扩展排布用合成 fixture；发送只取 `kongs[]` 的 `{kind,tile}`；不要改 bridge |
| G4 | 自摸与杠同时可选的按钮布局 | 本规格 360 局未出现；**`kongs_multi_an.json` 已给出真实 `actions=["discard","kong_an","win"]`**；响应四按钮全出现有 `window.json` 真实状态 | 用真实 fixture 验证「胡」+「杠」（centers 164/236）与四按钮「胡」「杠」「碰」「过」（centers 92/164/236/308）；按 §11.1/§10.1 固定顺序，不按 `actions` 数组顺序 |
| G5 | 逐事件动画/牌飞入/摸牌动画/被吃碰杠牌的高亮 | bridge 只给当前快照（`river` 已剔除被取走的牌、只有 `last_discard`）；无事件队列给 UI；`message` 仅最近一条；`messages` 仅最近 6 条且非完整时间线 | P0 **不做**逐事件动画（Android 也无动画，直接重绘）；可在 `state` 更新前后做 `river`/`last_discard`/`players[].melds` 的 diff 做轻量过渡，但不得改变状态语义/延迟可点。回看仅终局快照（无逐手复盘）；若产品要“上一局牌谱”，需 UI 侧自存每手 settle/state 或扩展 bridge（新契约版本），不属 P0 |
| G6 | 精确 8s 服务端超时/离线期间倒计时 | `window.left` 是收到/查询时刻的整秒剩余，非绝对 deadline；无 `expire_window` 远程调用；单机必须由客户端在 0 时 `act('pass')`；冷恢复时 `load_session` 按“恢复时刻 + 保存时剩余”重建 deadline，不扣离线时间 | 本地单调钟锚定 + 到 0 自动 `pass` + 失败重试（§10.4、§17.6）；冷恢复用 `savedAt` 墙钟差修正；把“若客户端不发 pass，单机窗口不会自己结束”视为 UI 必须保证的不变量并测试 |
| G7 | 断线恢复/服务端托管（联网） | 单机无网络；联网无 token 重连、服务端 15s 托管 | 阶段2；单机用 `save_session/load_session` 做进程恢复 |
| G8 | 结算摘要/详情想要结构化番型/原因 | `rows[].desc`、`ledger[].reason` 是预格式化中文；`rows` 仅 winner 有 `won` 布尔，没有逐行 structured types/fan（`settle.wins` 有 winners 的）；非赢家只有 desc | 原样显示 `desc/reason`；需要富文本/图标时可按已知前缀解析或向 bridge 提议添加字段（需升 `contract_version` 并更新向量，不在本任务范围）；**不要**在 Swift 里重算番型/分 |
| G9 | 回看中“隐藏手牌”的完整揭晓 | Android 回看复用牌桌：其他三家仍只显示牌背+胡牌张；完整手牌只在**结算摘要行** `drawPlayerTiles`（`settle.rows[].hand`）；`ai_only` 期间无对手手牌。bridge-audit §9.3 的“回看=四家全明牌”说法与 Android 源码/截图不符（见 §15 注） | P0 按 Android：回看其他家牌背；若产品要全明牌回看，可基于 `settle.rows[].hand + melds + wins[].tile` 另做（数据够；每杠多 1 张实体牌；同 id 不可去重），列待确认。`ai_only` 期间对手手牌不可得，不能提前揭晓 |
| G10 | 当前弃牌面板在回看/紧凑档的表现 | 回看时 `last_discard` 可能非空（`settled_liuju.json` 即 `{seat:2,tile:17}`；自摸/流局结束常见）；紧凑 375×667 + 2 行自己副露时：`centerY=320.8`、大牌面板 `y=244..273`（含外框），而左牌河顶行起点随张数约 y≈251.8（9–10 张）至 265.4（≤8 张）→ 可重叠约 2.6–21u（源码行为） | 回看按数据渲染；紧凑档建议加保护：当 `DH<720` 且自己副露 2 行（或 `centerY−70 < 244+24+5`）时，回看/牌桌隐藏大牌面板或改放毛毡内不压河的位置；需 iPhone SE 截图确认 **?** |
| G11 | 音效/语音/震动/横屏/平板 | Android 无音效语音、无动画、只竖屏；无这些资源 | 不纳入 P0；iOS 可选轻量触感（出牌/胡/碰），不影响规则与状态；iPad 需单独设计 |
| G12 | 调试预览（`debug_preview`） | Android debug 专属合成状态（`window/miss/exchange/settle/table/kongs`）；不在 `mjpilot.bridge` 生产接口；其 `settle` 样例基于旧 `_settle_detail` 形状，与现行真实 `settle` 字段略有差异（缺 `contract_version/core_version/ai_only` 等） | iOS 测试夹具以真实 bridge 输出为准（`ios/Fixtures/`，见 bridge-audit 的 `docs/ios/state-matrix.md`）；可另做 SwiftUI Preview 用的合成 fixture，但需与真实形状一致并明确标注 `isPreview`；不要在生产路径调用 `debug_preview` |
| G13 | 杠动作参数安全 | `act("kong_an"/"kong_add", tile=…)` 的 core/bridge **不校验** tile 是否属于合法 `kongs[]`；传错可让 `state()` 持续抛错卡死该桌，或静默多收杠分/错补牌（bridge-audit §14.1，实测） | UI 层把 `kongs[]` 当白名单，只发 `{kind,tile}`；多杠面板按 `(kind,tile)` 绑定；任何双击/过期状态重试前先刷新 state；不得自行从 hand/pung 推 tile；本任务不改 core（建议后续加校验向量） |
| G14 | 托管结果不可复现 | `auto_step()` 的 `_auto_agent` 未播种，同 seed 部分局面结局不同（bridge-audit §14.2 实测 seed 3/4/7/15/191）；`auto_step` 在 `ai_only` 时为 no-op | 产品上接受托管演示随机；**测试/截图/回归不要用 `auto_step` 生成结局**，用 `ios/Fixtures` 的确定性策略状态；iOS 的 `auto_step` 仅用于真实托管交互测试（断言流程与节奏，不断言具体结局）；`ai_only` 只走 `ai_step` |
| G15 | 冷恢复后的档案路径 | `save_session()` raw 含旧 `data_dir/profile_path` 绝对路径；`Table.from_state(raw, data_dir:)` 不会重绑 `profile_path`；iOS 容器路径可能变化 → 战绩静默不落盘（对局/结算仍正确） | 恢复前在受信侧解码 raw、把 `data_dir`/`profile_path` 改写为当前沙盒路径后重新编码再 `load_session`（仅路径字段；不改规则数据）；raw 原文不进日志/UI；见 §17.6 B 与 bridge-audit §11.4 |
| G16 | 历史对局/多局回看 | bridge 只保留当前局 `settle`；`next_round()` 后旧局不可取回；`save_session` 仅存当前桌+累计，无 `history` | 仅当前局回看足够；若要“历史战绩/多局回看/分享”，iOS 在每次 `settled` 时把 `settle`（或整个 state：含牌河/牌墙用于还原终局牌桌）追加写入沙盒历史；需定保留上限/隐私；这是 UI 侧增强，不改 bridge |

---

## 17. 交互细节与时序

### 17.1 点选出牌

**前置条件**（全部满足才可点手牌）：`route == .table`；`!settled`；`!busy`；`!managed`；`window == nil`；`actions.contains("discard")`；`!exchangeOverlay && !missOverlay && !kongChooser`；命中槽 `index >= 0`（胡牌张不可点）。[S]

**状态机**（`selected: Int?`）：

1. 空闲：`selected == nil`；所有牌在 `y=handTop`；提示 `点牌选择 · 再点一次打出`。
2. 点槽 `i`（`tile = hand[i]` 或 `drawn`）：`selected == nil` → `selected = i`；该槽上浮 8u（`y=handTop−8`）+ `#FFD76A` 2u 金框；不调用 bridge；提示变为 `再点一次打出 {tileName(tile)}`（如 `再点一次打出 8条`）。[S][M 逻辑]
3. 已选 A 时点另一槽 B：`selected = B`（A 落回、B 上浮金框）；不调用 bridge；提示更新为 B 的牌名。
4. 已选 A 时再点 A：**先** `selected = nil`（取消上浮/金框）→ `busy=true`（Busy 胶囊「思考中…」或托管不适用）→ 日志 `ACTION name=discard tile={A.tile} suit=-1 online=false` → `bridge.act('discard', tile=A.tile)`。注意 `tile` 传的是牌 id（0..26），不是下标；`-1` 不传。**不要传 index**（bridge `act` 只接受 `tile`）。[S]
5. 成功：新 state；`selected=nil`；`hand` 重排、`drawn` 可能并入；通常新 state 已是电脑行动后的结果（可能你的下个回合/窗口/`ai_only`/结算）；重绘。[S][B]
6. 失败：`busy=false`；`flash("出错了："+msg)`；`selected` 已是 nil（牌未打出）；可重新选牌；状态仍为你的回合。[S]
7. 已选 A 时点「胡」/「杠」：不取消选择直接提交该动作（`selected` 保持到新 state 到达后清空；若失败则仍选中 A）。[S]
8. 点击手牌以外区域（牌河/毛毡/空白）：无动作（不取消选择）。[S]
9. 新 state 到达（包括联网轮询、恢复、结算、窗口）：单机 `keep=false` → `selected=nil`；Android 仅当 `online && handSignature 相同` 才保留选择；iOS 单机每次更新都清空即可（但**当前本地状态更新不应在用户选牌时发生**：单机无轮询，所以不会莫名取消）。[S]
10. 重复牌：选中按槽位；出牌用牌 id；若手里有 3 张 3 万，选哪一张槽位打出的结果等价，选中高亮只在该槽；不要用 id 反查槽位。[S]
11. 刚摸牌：最右槽（与左邻 7.2u 间距、浅金框）；可选中/打出；打出后 `drawn=-1`、手牌并入排序；若打出其它牌，摸到的牌也并入排序。[S][B]
12. 无超时：自己回合不会自动出牌；唯一自动推进是管理（§12）与 `ai_only`（§17.4）。[S]

**禁用**：`busy`、`managed`、非 `discard` 的 actions、`settled`、窗口/定缺/换三张/多杠面板期间、回看/详情/摘要期间；以及 `selected` 指向的槽在新 state 中不存在时自动清空（我们每次新 state 都清空）。[S]

### 17.2 选三张同花

见 §9.3–§9.4 的完整规则。补充时序：

- 用户点选只改本地 `exchangePicks`，不调用 bridge；无 busy、无 toast（除非法点击）；无自动提交。
- 第 4 张（已满 3 张）→ `最多只能选3张`；跨花色 → `三张牌必须同一花色`；两者均为瞬时 toast（覆盖层，不改变选中、不阻塞继续操作）。[S]
- 点已选牌取消：不校验、不 toast；可反复取消/重选；取消到 0 后任意花色可选。第 1 张选定后，花色即锁定为它的花色（直到取消到空）。[S]
- 满 3 张同花：状态行金色 `已选 3/3 · X`；按钮变 `确认换三张` 并可点（绿渐变+金边）；此时仍可取消/更换任意已选牌；不会自动提交。[S]
- 点「确认换三张」：`busy=true` → `act('exchange', tiles=[id1,id2,id3])`；成功 → 新 state `phase="miss"`，直接切到定缺面板（放大手牌已含换来的牌；`suit_counts` 更新）；失败 → toast，保留 picks 可重试。[S][B]
- 换三张完成后的手牌：`hand` 已排序、不含刚摸牌；不展示“收到哪些牌”的提示（Android 不展示；`message` 仅“换三张完成，进入定缺”）；用户可直接在定缺里按新 `suit_counts` 决策。[S][B]

### 17.3 响应超时（8s）时序

```text
T0  收到 state：window={tile,from,left}，actions 含 win/kong_direct/pung + pass
    → 设 anchor=(left, now)；passSent=false；inFlight=false；窗口/倒计时/响应大牌/金晕显示
T0..T0+8s  每 0.1s：remain=max(0,left−(now−T0))；条宽=100×remain/8；文字=round(remain)
    用户点任一按钮 → inFlight=true；busy=true；act(kind)；按钮点击被门控
    act 返回 → busy=false；inFlight=false；新 state 渲染（窗口可能消失/变为其他）
    若 act 失败 → busy=false；inFlight=false；flash；窗口仍在时继续计时
remain ≤ 0 且 !busy 且 !passSent 且 actions∋pass → passSent=true；act('pass')
    成功 → 新 state（窗口消失或推进）
    失败 → flash；passSent=false；inFlight=false；0.5–1s 后重试（iOS 加固；Android 不重试）
```

- 只有自动过需要 `passSent`；手动点其它按钮成功即由新 state 接管；手动点「过」也走 `act('pass')`。[S][D]
- 8s 是 `Game.window_seconds=8.0`；`window.left` 由 bridge round 到整秒；UI 进度按 `remain/8`，所以初始条可能略短于满格（若 left=8 则满格）。[S][B]
- 超时后结果不定：可能你过 → 电脑继续 → 新窗口/你的回合/结算；不要假设“超时一定轮到我”。[S][B]
- 异常：若 `window != nil` 但 `actions` 不含 `pass`（理论上不可能）：不自动过；仅显示已有按钮；记录警告日志。[D]
- 若 `window.left` 收到即为 0：立即进入自动过路径（已显示 0s/空条）；如果同时 `actions` 含 `win` 等，先给用户极短机会？Android：同一帧 `remaining = 0 − elapsed ≤0` 且 `!passSent` → 发 pass；用户几乎无法点。iOS 保持同样：收到 left=0 立即自动过（在下一个 runloop tick，避免与按钮点击竞争）；若用户已在极短时间内点了按钮，`inFlight` 优先。[S][D]

### 17.4 已胡后 `ai_only` 2 倍速回放

- 触发：`state.ai_only == true`（`!settled && players[0].won && !over`）。典型来源：自己 `act('win')`（自摸或点炮胡）后返回的 state；也可能由 `auto_step` 替你胡后/`ai_step` 期间？`ai_step` 只在已 `ai_only` 时调用；若你点炮胡且一炮多响中还有其他家，bridge 在 `act('win')` 的 `_advance` 中会先让其他待响应者决定（`_advance` 在 `players[0].won` 时 break!）——注意：`_advance` 开头 `if self.game.players[0].won: break`；若窗口仍有其他 pending（如另一家也可胡/碰），bridge 返回时 phase 可能仍是 `"window"`，但 `window` 仅当 `g.phase=='window' and actions`（你的 actions 为空）→ `window=null`，而 `ai_only = not settled and players[0].won and not over` → **true**！此时 `actions=[]`；`ai_step()` 内部循环处理其它座位（`seat=next(s for s in range(4) if g.actions(s))`，可能处理其他响应者），逐步推进。所以 `ai_only` 不保证 `phase=="play"`，只保证你可以统一按回放处理。[S][B]
- 驱动（Android `MainActivity`）：`done` → `scheduleAi()`：若 `!online && view.isAiOnly() && !view.isSettled()` → 200ms 后 `aiTick`；`aiTick`：`!busy && aiOnly && !settled && !home && !lobby` → `busy=true`；`bridge.ai_step()`；成功 → `done`（再次 `scheduleAi`）；失败 → `busy=false; setBusy(false); flash("出错了："+msg)`（**不重排 aiTick**）。首次延迟 200ms；之后每个事件间隔 200ms；`ai_step` 每次推进到下一个可见事件（`discard/claim/kong/kong_transfer/win`）即返回；一次调用内可能连续处理多个不可见事件（如多个 pass、draw）。[S]
- 视觉表现：无倒计时、无按钮、无手牌命中；状态文案 `你已胡牌 · 其他玩家出牌中…`；你已胡头像/徽章「已胡」；你的手牌仍显示（`hand`+`win_tile` 金框胡牌张）；电脑依次摸打，`river`/`last_discard`/`players[].melds`/`wall_left` 随每步更新；其他家胡牌时其徽章变「已胡」并追加胡牌张；最后 `settled=true` → 弹出结算摘要（`ai_only=false`、`managed=false`）。[S][B]
- 时长：取决于剩余牌局；约 5 事件/秒。Android 无“跳过”按钮；iOS 可选“跳过回放”（快速连续 `ai_step` 直到 `settled` 或非 `ai_only`），默认不做以对齐。[D]
- 失败处理（iOS 加固）：`ai_step` 失败 → `busy=false`；`flash("出错了："+msg)`；显示/保留当前牌桌；1s 后重试 `ai_step`（最多连续 3 次），仍失败则显示非阻塞提示条「回放中断 · 点此继续」并允许手动重试；不得静默停住。[S][D]
- 防死循环：仅当 `state.ai_only && !state.settled && !busy` 才排下一次 `ai_step`；若调用返回的 state 仍是 `ai_only` 且 `ai_step` 返回与上次完全相同（无进展）连续 3 次 → 报错/提示，避免空转。`act/auto_step` 返回 `ai_only=true` 时同样启动该循环（如你自摸）。[S][D]
- 与托管：若回放中 `managed` 仍为 true（如托管中自摸），`autoTick` 因 `aiOnly` 跳过，仅 `aiTick` 运行；结算时 `managed=false`。iOS 可在 `aiOnly` 时把 Header 托管胶囊置灰/禁用点击。[S][D]

### 17.5 结算回看期间禁操作

| 阶段 | 可点 | 不可点 | 证据 |
|---|---|---|---|
| 结算摘要 `.summary` | 行卡（→详情）、结算详情›、终局牌桌›、再来一局、返回大厅 | Header、手牌、操作栏、牌河、空白区 | §13.5 |
| 结算详情 `.detail` | 左上「‹ 返回」、右上「终局牌桌」、上下拖动（仅当内容溢出） | Header、牌桌、摘要按钮（即使该区域在遮罩下可见）、空白区 | §14.5 |
| 终局回看 `.review` | 仅底部「返回结算」 | Header、手牌、牌桌全部、牌河、空白区 | §15 |
| 回放 `ai_only` | Header 大厅、托管（切换仅视觉/或禁用）；其余无 | 手牌、操作栏、牌桌 | §7.7、§12、§17.4 |
| busy 任意态 | 无（详情滚动可选保留） | 全部 | §5.3 |

- 结算子路由之间切换不调用 bridge；回看/详情只读 `state`；`next_round` 只能在摘要点「再来一局」且 `settled` 时调用；`返回大厅` 直接回首页并清会话。[S]
- iOS 实现建议：根视图按 `route` + `settleSubroute` 切换为独立视图树（而非在牌桌按钮上叠手势）；回看为只读牌桌组件 `GameTableView(state:, interactive: false, showLastDiscard: ...)`；这样天然不会误触。摘要/详情用全屏 overlay + 自身命中范围；背景牌桌设 `allowsHitTesting(false)`。[D]

### 17.6 App 退后台 / 恢复 / 进程被回收（iOS 适配）

> Android 现状：无持久化；Activity 存活时 Handler 计时器继续；进程被杀则牌局丢失。bridge 提供 `save_session/load_session`（完整会话，含隐藏手牌与 AI RNG），iOS 按 README 要求做恢复。以下 [D] 为建议规范。

**A. 内存会话（进程存活）**

1. 进入 `.background`（或 `.inactive` 持续 >1s）：
   - 立即停掉 UI 计时任务：`aiTick`、`autoTick`、窗口重绘 Timer；取消待执行的延迟任务；不发起新的 `auto_step/ai_step/act`。已在途的 bridge 调用串行完成即可（结果回来时若仍 background，只更新内存 state 与存档，不做动画）。
   - 立即 `save_session()` → 原子写存档（含 `savedAt`=当前 Unix 时间、`route`、`settleSubroute`、`exchangeThree/level`、`managed` 不存）；若已结算也保存终局状态与子路由。
   - 锁屏/来电/控制中心短暂 `.inactive` 不必立刻落盘，但计时以单调钟为准；回到 `.active` 时按下面重新对时。
2. 回到 `.active`（进程存活）：
   - 若 `route == .home`：无需刷新；按首页正常。
   - 若 `route == .table`：调用 `bridge.state()` 取最新（busy 门控）；用返回值更新 state（不重建 Python 会话）。重新计算派生：
     - `window != nil`：`remain = max(0, window.left − (now − stateReceivedAt))`（收到即算，elapsed≈0）；若 `window.left == 0` → 自动过（若 `actions∋pass`、未在途）；否则继续倒计时；若原本 `passSent` 已 true 且窗口仍在 → 视为在途/失败恢复：若不在途则重试自动过。
     - `window == nil`：清倒计时/响应态。
     - `ai_only`：若之前暂停，则 200ms 后重新启动 `ai_step` 循环；若已 `settled` → 结算摘要。
     - `exchange/miss`：本地 `exchangePicks`（若进程存活）保留；屏幕仍显示浮层；无计时。若在后台期间原本处于 `managed=true`：保留托管标志，回到前台后 260ms 重新启动 `autoTick`（若 `!settled && !aiOnly`）；若 `aiOnly` 由 `aiTick` 接管；如不希望后台后自动继续，可在进入 background 时把 `managed` 置 false（产品取舍，默认保留并恢复）。
     - 若 `state()` 调用失败：保留当前画面并显示非阻塞错误提示，可点重试；不要清空牌局。成功回来后按上面的规则续跑。
   - 注：`window.left` 来自 bridge 的单调钟 `time.monotonic`；iOS 挂起期间单调钟通常继续走，因此刷新后一般直接归零 → 自动过。若设备深度休眠导致单调钟暂停，`left` 可能仍 >0，则按剩余继续；如需严格墙钟 8s 需改 bridge 时钟（不在本任务范围）。[S][?]
3. 在 `.background` 期间：不发送动作；不触发自动过（iOS 不允许）；若系统挂起，一切冻结；若允许后台音频等能力则不申请；Python 线程随进程挂起。[D]
4. 回前台后如果发现 `route == .table` 且 `state.settled` 但此前未显示结算（例如后台前刚点出牌，回前台后已结算）：直接进入结算摘要（`subroute=.summary`，`settleKey` 变化触发重置）；`managed=false`。

**B. 进程被回收后冷启动恢复**

1. 启动 `AppDelegate/Scene`：初始化 Python/`mjpilot`（Gate 已由 python-embed 任务验证）；校验 `contract_version`（若已有 state 则解码后校验）。
2. 读取 `Application Support/mjpilot/session.json`（不存在/损坏/版本不符 → 删除并进首页，记 `ERROR` 日志；不要崩溃）。文件结构建议：
   ```json
   { "savedAt": 1790000000.0, "route": "table", "subroute": "summary", "level": "normal", "exchangeThree": true, "session": "<save_session() 原样字符串>" }
   ```
   `session` 为 `save_session()` 返回的完整 JSON（含隐藏手牌、AI RNG）；文件放应用私有目录并设 `.completeFileProtection`、`isExcludedFromBackup = true`；**不写日志、不上传、不放入剪贴板/分享**。
   > **路径重绑（必须做或明确接受战绩不落盘）**：`save_session()` 的 raw 里 `data_dir`/`profile_path` 是旧容器绝对路径；`Table.from_state(raw, data_dir:)` 只覆盖 `data_dir`，`profile_path` 仍用旧值；模块级 `load_session(raw)` 也没有 `data_dir` 参数（传了会 `TypeError`）。bridge-audit §11.4 实测：不改写则新目录不写 `ai_profiles.json`（旧路径不可写时 `record_result` 捕获 `OSError` 静默；对局/结算/回看仍正确，只是档案不落盘）。**推荐**：在受信侧把 `session` 解码为可变 JSON，改写 `data_dir = 当前沙盒目录`、`profile_path = 当前沙盒目录 + "/ai_profiles.json"`，重新编码后再 `load_session`；只改这两个路径字段，不碰规则数据。[S][B]
3. 调用 `load_session(session)`（已重绑路径）；成功返回 state：
   - `route = .table`；`managed=false`；`selected=nil`；`exchangePicks=[]`；`kongChooser=false`；`busy=false`；`settleKey` 按新 state 初始化。
   - 若 `settled`：`settleSubroute = 保存的 subroute`（summary/detail/review；非法或非 settled 时用 summary）；`review` 下数据与结算时一致（`last_discard` 等已存）。
   - 若未结算：`subroute=.summary`；按 phase/actions 显示浮层/窗口/牌桌；若 `window != nil`：`elapsedWall = max(0, now − savedAt)`；`remain = max(0, Double(window.left) − elapsedWall)`；若 `remain <= 0`（或 `actions∋pass` 且 `window.left==0`）→ 自动过（通过串行队列发 `act('pass')`）；否则以 `remain` 为锚点继续倒计时；若 `ai_only` → 200ms 后开始 `ai_step` 循环。
   - `exchange` 恢复：显示换三张，选中为空（保存时未提交的本地选牌不持久化；AI 的已选牌存于 game 内部，不影响）；`miss` 同理。`drawn` 等由 state 决定。
   - 恢复后若 `state.window != nil` 且自动过失败：重试策略同 §10.4；仍失败则显示错误并给「重试」；窗口可能停在 0s（bridge 不会自行过期）。
4. `load_session` 失败（JSON 损坏/不兼容）：记录 `ERROR`；删除快照；显示首页；可提示「上次牌局无法恢复」。
5. 用户主动「返回大厅」/确认「离开牌桌」/结算摘要「返回大厅」：**删除快照**后回首页；下次冷启动进首页。若产品希望“主动退出也可续”，需改文案与行为（§6.5 可选增强）。[D]
6. 写入时机：每次成功的新 state 后（`create_table/act/auto_step/ai_step/next_round` 返回、前台 `state()` 刷新后）都调用 `save_session()` 并原子落盘（`.atomic`）；`ai_only` 回放期间每 200ms 一步也会写——频率约 5 次/秒的小 JSON，可接受；若担心 I/O，可节流到每 500ms 或仅在 background/结算时写，但进程随时可能被杀，建议每步写或至少每次可见事件写。写操作与 bridge 调用共用串行队列或独立 I/O 队列；不要在 main thread 做文件 I/O。[D]
7. 冷启动恢复耗时取决于 CPython 初始化 + 解码 + 读档；期间显示启动占位（背景+标题/加载指示），不要在 state 就绪前显示空牌桌；目标 <1s，需真机测量 **?**。

**C. 回前台界面一致性检查清单**：牌桌画面与 bridge 最新 state 一致（手牌/牌河/副露/牌墙/分数）；无残留倒计时/按钮可点状态与 state 不符；`busy` 已复位；`ai_only`/托管循环已恢复且不重复排程；结算/回看子路由不变；无重复 `pass`/`ai_step` 并发；错误提示可恢复。

### 17.7 错误处理、串行化与防重入

- **串行执行器**：所有 `create_table/act/auto_step/ai_step/next_round/state/save_session/load_session` 必须经同一串行队列（Android `BridgeClient` 单线程 Executor + 主线程回调）；Swift 可用 actor `BridgeActor`（所有调用 `await`），结果回 `@MainActor` 更新 UI。**禁止**在 `busy` 时并发发送 `act` 与 `auto_step`（切托管瞬间的竞态：Android `H_TRUST` 不检查 busy，因为 onTouch 顶层 `if (busy) return true` 已挡；iOS 同样用 busy 门控切换）。[S][D]
- **busy 生命周期**：每个用户动作/自动步：`busy=true` → 调用 → 成功 `busy=false` 更新 state → 排程；失败 `busy=false` → `flash` → 按动作恢复/重试。所有按钮/手牌/浮层命中在 `busy` 时忽略；Header 也忽略。Busy 文本：开始「正在发牌…」；下一局「正在洗牌…」；其余按 managed 与否显示「托管中…」/「思考中…」。[S]
- **未知/过期动作**：若用户操作与 `actions` 不符（例如旧 UI 残留），bridge 抛 `ValueError(当前不能做…)`；UI 捕获 → flash；随后可调用 `state()` 刷新校正（Android 未刷新；iOS 建议失败后自动 `state()` 一次，确保按钮与新状态一致）。[D]
- **Python 未就绪/崩溃**：`create_table` 失败 → 留在首页 + flash（可重试）；牌桌调用失败 → 保留画面 + flash + 重试/刷新；若 bridge 完全不可用，显示可读错误而不是空白；写 `ERROR` 日志。不要尝试用 Swift 规则兜底。[D]
- **错误文案**：保持「出错了：{msg}」前缀（Android）；`msg` 直接取 bridge 异常消息（可能含中文）；Toast 最大宽 320u 自动截断 `…`；完整消息写日志。[S]
- **重复快速点击**：`busy` 在调用前置 true（同步在主线程），第二次点击被忽略。定缺卡、结算按钮、再来一局同样。iOS 用 `guard !busy else { return }` 在发起异步调用前同步置 true。[S][D]

### 17.8 无障碍与触感（可选，[D]）

- VoiceOver：手牌槽 label `"8条"` / `"8条，已选中，再点一次打出"` / `"刚摸到 8条"`；操作按钮 label 即文案（胡/杠/碰/过）；花色卡 `"缺条，5 张"`；杠选项 `"暗杠 8筒"`；结算行 `"第 1 名，三妹，+14 分，平胡 0 番 自摸"`；回看返回按钮 `"返回结算"`。装饰性牌扇/牌墙圆盘可合并为 `"牌墙剩余 31 张"` 元素。
- 触感（可选，不影响 P0 验收）：选牌 `.selection`; 出牌/碰杠胡 `.impact(medium)`; 结算 `.success`/`.warning`; 超时自动过 `.warning`；托管切换 `.selection`。Android 无触感，属增强。
- 减少动态效果：`accessibilityReduceMotion` 时取消任何淡入/上浮动画（直接切状态）；选牌逻辑不受影响。

---

## 18. 调试日志（无界面入口）

### 18.1 Android 现状（[S]）

- **位置**：优先应用专属外部目录 `Android/data/com.mjpilot.android/files/logs/mjpilot-game.log`（手机通常 `/sdcard/Android/data/com.mjpilot.android/files/logs/mjpilot-game.log`）；外部目录不可用时回退内部 `files/logs/mjpilot-game.log`。固定一个文件，不按天分文件。[S]
- **保留/覆盖**：当天首次打开/恢复或跨天后第一条日志时，读取文件头；若第一行不是 `# date=<今天>`，整体覆盖并写入新头；同一天再次打开继续追加。文件里永远只有“当前日期”的日志，约保留 1 天。[S]
- **头三行**：`# date=YYYY-MM-DD`、`# mjpilot android game log (debug only, no UI)`、`# 每天首次打开/恢复或跨天后第一条日志时覆盖`。[S]
- **行格式**：`HH:mm:ss.SSS TAG 内容`（UTF-8；时间本地时区；`SimpleDateFormat` 默认时区/Locale.US 数字；毫秒 3 位）。[S]
- **写入方式**：单线程 `ExecutorService` 异步追加、每行 flush；`logState` 连续相同 JSON 去重（`lastState`；跨天重置）；`STATE` 只在 state 变化时写。[S]
- **TAG 清单**（`DailyGameLog` / `MainActivity`）：[S]

| TAG | 写入时机 | 内容示例/字段 |
|---|---|---|
| `APP_START` | `onCreate` | `version=0.7.0-android.1 level=普通 exchange=false path=<日志绝对路径>` |
| `APP_STOP` | `onDestroy` | 空 |
| `START_GAME` | 点单机对战 | `level=normal exchange=true seed=-1`（debug 可固定 seed） |
| `NEXT_ROUND` | 点再来一局 | `online=false` |
| `ACTION` | 每个用户动作 | `name=discard tile=7 suit=-1 online=false`；`name=miss tile=-1 suit=0 online=false`；`name=exchange tiles=20,20,23 online=false`；`name=pass/win/pung/kong_an/kong_add/kong_direct ...` |
| `TOGGLE_EXCHANGE` | 首页换三张开关 | `on=true` |
| `PICK_LEVEL` | 难度选择 | `easy` / `normal` / `hard` |
| `AUTO_STEP` | 托管每步 | 空 |
| `ERROR` | 任意 bridge/联网错误 | `出错了` 的 msg 原文（不含前缀） |
| `STATE` | 单机/预览每次成功更新（去重） | 完整 state JSON（紧凑、UTF-8、不转义中文） |
| `SELFTEST` / `SELFTEST_ERROR` | debug selftest | 结果 JSON / `dir=… msg` |
| `ONLINE` / `ONLINE_CALL` / `ONLINE_CONNECT` / `ONLINE_DISCONNECT` | 联网（阶段2） | 状态 JSON / 方法名 / `host:port nick=…` / 空 |

- **无界面入口**：Android 不显示任何“日志/调试”按钮或菜单；用户看不到入口；文件只在应用专属外部目录或内部目录。[S] 注意 Android release 也写日志文件（代码未以 DEBUG 开关包裹）；文件头自称 “debug only, no UI”，文档定位为调试用途、不提供界面入口。[S]

### 18.2 iOS 平台适配（[D]）

- **路径**：`Application Support/mjpilot/logs/mjpilot-game.log`（或 `Library/Logs/mjpilot-game.log`；应用沙盒私有）。不放进 Documents（避免被 iCloud/Files 暴露），`isExcludedFromBackup = true`；不申请任何权限。
- **保留与格式**：与 Android 相同——固定文件；每次 `ensureToday()` 读首行判断 `# date=yyyy-MM-dd`；不同则整体重写头（日期用设备本地时区）；同日追加。行格式 `HH:mm:ss.SSS TAG 内容`；UTF-8；单写队列异步 append + flush；`logState` 连续相同 JSON 去重、跨天重置 `lastState`。头两行可写 `# mjpilot ios game log (debug only, no UI)` / `# 每天首次打开/恢复或跨天后第一条日志时覆盖`。
- **写入时机**：`APP_START`（`version` 取 `CFBundleShortVersionString`+build，`level`、`exchange`、`path`）；`ensureToday()` 在启动与每次 `scenePhase == .active`（对应 Android onResume）；`APP_STOP` 在进入 background/终止前（iOS 可能不保证 termination 回调，进入 background 时写即可，用 `beginBackgroundTask` 保证 flush）；`START_GAME/NEXT_ROUND/ACTION/TOGGLE_EXCHANGE/PICK_LEVEL/AUTO_STEP/ERROR/STATE` 同 Android。可增加 `SCENE_BACKGROUND/SCENE_ACTIVE/RESTORE_SESSION/SAVE_SESSION`（iOS 特有，内容写摘要，不写 raw）。`RESTORE_SESSION` 只记 `ok/round/phase` 摘要，**绝不写 `save_session()` 原文**（含隐藏手牌与 AI RNG）。`STATE` 写的是 UI state（其本身在结算时含明牌；Android 同样写）；如产品认为过敏感，可把 `STATE` 限制在 debug 构建。
- **开关**：建议 release 也保留（与 Android 一致，便于现场排障）；或 `#if DEBUG` 只读构建；无论哪种都**无 UI 入口**。可在 Console.app 用 `os_log` 同步一条简短摘要（可选）。
- **拉取**：Xcode → Window → Devices and Simulators → 选择设备 → 应用容器 Download Container，或 `xcrun devicectl device copy from ...`（具体参数以本机 Xcode 版本为准）；模拟器可直接从 `~/Library/Developer/CoreSimulator/Devices/<UDID>/data/Containers/Data/Application/<APP>/Library/Application Support/mjpilot/logs/mjpilot-game.log` 读取。**需真机/模拟器验证具体路径与命令 [?]**。
- **隐私**：日志含完整手牌、牌河、结算（本地虚拟档案，无真实玩家数据）；仍应限定沙盒、不进备份、不进日志分享；`save_session` 原文永不出现在日志/崩溃报告/分享面板。上线前如需更严格，可只在 DEBUG 启用 STATE 行。

---

## 19. 验收清单（可截图 / 可自动化验证）

> 标记：**[U]** 纯逻辑/单元测试（macOS 可跑，不需要模拟器）；**[S]** 快照/视觉（模拟器或真机截图）；**[I]** 交互自动化（XCUITest/手动）；**[R]** 真机人工。状态：`☐` 待验；本机无 runtime/真机，全部 iOS 项尚未执行 **[?]**。

### 19.1 逻辑与数据（U，建议先写；可直接在 macOS 测试目标跑）

- ☐ **U1 状态解码**：对 `ios/Fixtures/` 的全部真实 state（exchange/miss/play/window/ai_only/settled/next_round；含 `drawn=-1`、`window=null`、`last_discard=null`、`kongs=[]`）解码成功；字段缺失时给安全默认；`contract_version != "mobile-view/v1"` 走降级分支。
- ☐ **U2 边界状态**：`settled = state.settled && settle != nil`；`settled` 时忽略 `window`；`ai_only` 时 `actions=[]`；`window!=nil` 时 `actions` 含 `pass`；`kongs` 仅在 actions 含 kong_* 时非空。
- ☐ **U3 稳定排序**：对 seed2 `settle.rows`（delta 14,6,6,-26；原序 seat1,2,3,0）排序结果 seat 顺序 `[1,2,3,0]`；构造 tie 用例验证 `(delta desc, originalIndex asc)`（Swift `sorted` 不稳定，必须显式 tie-break）。
- ☐ **U4 ledger 聚合**：seed2 ledger 10 笔 → 各行条数 `[4,5,5,8]`（按 seat 1,2,3,0 即排序后行序），逐条 `signed/who/reason` 与 §14.6 完全一致；每 seat `Σ signed == delta`；合计 0。
- ☐ **U5 手牌槽位**：对给定 `hand/drawn/players[0]` 计算槽位与 x 坐标：13 手+摸=14 槽总宽 397.6u、居中起点 1.2u；起手 14 张总宽 391.2u；13+胡=14 槽总宽 395.2u；摸牌槽与其左邻间距 7.2u；胡牌张左侧 4.8u；选中上浮 8u。
- ☐ **U6 其他家换行**：`layoutSlots` 对 13/14/10/9/8/12 槽在 span=260 → 行分布 `[7,6] [7,7] [5,5] [9] [8] [6,6]`；在 span=392.56（390×844 0 行副露）14 槽（含胡牌张）单行；span=352.30 时 13 槽（含胡 348.2）单行、14 槽（374.8）两行 7+7；span=314.03 时 11 槽（含胡 295.0）单行、12 槽（317.6/含胡 321.6）两行；紧凑 span=300.13 时 11 槽单行、12 槽两行；span=259.87 时 9 槽（含胡 241.8）单行、10 槽两行；span=221.6 时 8 槽（含胡 215.2）单行、9 槽两行。
- ☐ **U7 副露宽度/换行**：标准 25/1.6：pung=78.2、kong_add=78.2、kong_direct=105.6、kong_an=103.2；自己 27.2：84.8/84.8/122.667/113.6；上家 4 pung→2 行；上家 2 pung+kong_an→2 行；自己 4 kong_an→2 行；`kong_add` 第四张 `ox−x = 1.5tw+1.5gap`（25→39.9；27.2→43.36），覆盖 11.7u（25 时）；`kong_direct` 横放索引：from=owner+1→3、+2→1、+3→0、-1/owner→无；横放中心 `(cx+th/2, y+th−tw/2)`。
- ☐ **U8 底部锚点**：DH=782.564 时 0/1/2 行副露的 handTop/meldTop/actionTop/actionBottom/statusY/sideBottom/matBottom/centerY 与 §7.2 表一致（±0.01u）；DH=690.13 紧凑档与 §7.2 一致；`matTop`：上家 2 行手+1 行副露→240；1 行手+2 行副露→240；0 行手+2 行副露→240；2 行手+2 行副露→275.33。
- ☐ **U9 牌河算法**：对固定区域/牌数快照验证 `tw/th/cols/rows/ox/oy/start`；例 390×844 0/1 行副露上下区 `tw=22, cols=5, rows=3, cap=15`；左右区 n=8→tw=22；n=9→tw=21.5；n=12→tw=18；n=13→tw=14.5；n>cap 时只显示最新 cap 张且顺序正确（rowMajor: col=k/rows,row=k%rows）。
- ☐ **U10 当前弃牌尺寸**：DH=782.56、matTop=240、centerY=386.07→h=58,w=43.5,frame(79,239,53.5,68)；DH=690.13 1 行副露→h=24,w=18；2 行副露 DH=782.56→h=44.01,w=33.01；并断言紧凑 2 行副露的重叠保护分支生效（若采用 §20 建议）。
- ☐ **U11 徽章定位**：给定两字文本宽 w（默认按实测 43.4u 或由字体测量）→ 自己 cx=43.5+hw、上家 cx=228+hw、左右 cx=44/356、左右 cy=93.96；金色圆环/庄标坐标；得分颜色/符号规则（正 +、负 −、0 灰/自己 `+0`）。
- ☐ **U12 窗口计时状态机**（FakeClock，可注入）：收到 left=8 → 7.49s 显示 8s、条 0.936；7.5→7s? 按 round 规则断言 `round(remain)`（7.5→8，7.49→7）；remain≤0 → 仅发一次 pass；busy 时不发；失败后复位并重试；新 state 清窗口后不重排；点其它按钮后不自动过。
- ☐ **U13 ai_only 排程**（FakeScheduler）：`ai_only=true` → 200ms 后调 `ai_step`；返回仍 ai_only → 再 200ms；返回 settled → 停；`ai_only=false` 立即不排；失败 → 1s 重试/提示；不因 `managed=true` 调用 `auto_step`。
- ☐ **U14 托管排程**：开启→260ms 首步；每步返回后 420ms；到 `ai_only` 停 auto；结算/回首页取消；关闭取消；`busy` 时忽略；回前台重启。
- ☐ **U15 冷恢复**：`savedAt` 与 `window.left` 组合：elapsed 3s/left 8→remain 5；elapsed 9s→自动过；无 window→不 pas；`settle` 恢复 subroute；`load_session` 抛错→删档回首页；主动回大厅后快照删除、冷启动首页。
- ☐ **U16 首页设置**：默认普通/换三张关；读写 UserDefaults；非法 aiLevel 夹取到普通；`create_table` 参数映射 `easy/normal/hard` 与 Bool；`exchange` 参数顺序/重复 id/3 个同花校验（`submitExchange` 失败分支）。
- ☐ **U17 JSON 日志**：日期头覆盖/同日追加；`STATE` 连续相同去重；跨天重置；行正则 `^\d\d:\d\d:\d\d\.\d{3} [A-Z_]+ `；`save_session` 原文不出现在日志。
- ☐ **U18 结算口径**：摘要 `desc` 原样展示（不本地生成）；`next_dealer` 名称映射（0→你、其他→rows nick）；`liuju` 副标题两套；`total` 符号；`delta==0` 显示 `+0`。
- ☐ **U19 杠白名单（防守）**：对 `kongs_multi_an.json`、`kongs_kong_add.json`，测试“只允许发送 `kongs[]` 中存在的 `(kind,tile)`”；面板回调传出 `(kind,tile)` 二元组而非仅下标；模拟过期状态（tile 不在当前 kongs）时拒绝发送并提示刷新；任何路径不得发送 `kongs` 之外/手牌推演的 tile（bridge 不校验，G13）。
- ☐ **U20 回放与托管不混用**：`ai_only=true` 时 `scheduleAuto/autoTick` 不调用 `auto_step`；仅 `ai_step`；`ai_only` 期间若 `phase=="window"` 且 `window==nil/actions==[]` 不弹窗、不发 pass、不排自动过；`auto_step` 仅用于 `managed==true && !ai_only`；回归/截图不依赖 `auto_step` 的结局（G14）。

### 19.2 视觉快照（S；主基准 390×844，@3x 1170×2532 像素或 pt 标注；iOS 模拟器/真机）

> 每个状态用真实 bridge fixture 或 `ios/Fixtures` 重放；与 Android 对应截图并排评审（不要求像素相同，要求结构/层级/颜色/相对比例一致）。

- ☐ **S1 首页默认**（难度普通、换三张关）：标题/副标题位置、牌扇五张 54×72u 旋转 −16..+16°、单机金按钮、联网描边按钮、三胶囊（换三张关为暗底灰字）、页脚两行；状态栏 #0A3324；无内容贴边/被 Home Indicator 遮挡。
- ☐ **S2 首页换三张开**（对应 `01-home.png`）：换三张胶囊金边全不透明、金字；其余同上。
- ☐ **S3 换三张 0/3**（对应 `02-exchange.png`）：面板 34..366 × top..top+206（390×844: 328.1–528.9 pt）；标题/副标题/状态行 `已选 0/3 · 需同一花色`；禁用按钮暗绿 `#4A6155→#30453A`；放大手牌 7+7 在底部不压暗；提示金色；遮罩下牌桌/Header 仍可辨（69% 黑）。
- ☐ **S4 换三张 1 张/2 张/3 张（同花）**：选中牌上浮 6u+金框；状态行 `已选 1/3 · 条`（白）→ `已选 3/3 · 条`（金）；按钮变 `确认换三张` 绿渐变金边；取消一张回落并回白字/禁用。
- ☐ **S5 定缺**（对应 `02-miss.png`）：三卡 94×98、条绿/筒蓝/万红边框与大字；张数 `5 张/4 张/4 张`；副标题/提示；底部放大手牌 14 张 7+7；提示 `对照花色张数 · 选一门作缺门`。
- ☐ **S6 牌桌基准（1 行自己副露，对应 `03-table.png`）**：上家已胡+缺筒、左家已胡、右家缺万+庄+刚出金晕、自己缺条+金边活跃+累计 +6；上家两行牌背 5+5 + 一行副露；左右单列牌背；你的三万碰在 meldTop、手牌 14 张单行；毛毡 x 80..320、牌墙圆盘 31；当前弃牌 43.5×58 在左上（79..132.5, 239..307）；四区牌河 22×29.33；底部提示 dim。
- ☐ **S7 牌桌 0 副露 / 2 行副露**：锚点切换（§7.2 表）；2 行时当前弃牌缩为 44.01u 高、毛毡底到 494.03u、无重叠。
- ☐ **S8 牌桌状态矩阵**：`actions=["discard"]`（仅手牌提示）；`["discard","win"]`（胡按钮居中 200）；`["discard","kong_an"]`（蓝杠居中 200）；`["discard","win","kong_add"]`（胡 164 / 杠 236）；选中态（上浮 8u+金框+提示 `再点一次打出 8条`）；摸牌态（最右槽留缝 7.2u+浅金框）；已胡但 `ai_only`（无按钮、状态 `你已胡牌 · 其他玩家出牌中…`、手牌含金框胡牌张）；三家胡完/流局。
- ☐ **S9 响应窗口**（对应 `04-window.png`；真实 fixture `window.json`、`window_kong_direct.json`）：胡/碰/过 三按钮 x=97/169/241u、高 38u；倒计时 `剩 8s` 起始/`剩 0s` 结束、条 100u→0；左下 30×40 金框响应牌；右家头像金晕+名字金；状态 `{nick} 打出 {牌名} · 可以碰/杠/胡`；`window.json` 四按钮固定顺序「胡」「杠」「碰」「过」x=61/133/205/277u（注意 `actions` 数组顺序是 win,pung,kong_direct,pass，**不得照数组顺序画**）；`window_kong_direct.json` 三按钮为「杠」「碰」「过」x=97/169/241u。
- ☐ **S10 多杠面板**（真实 `kongs_multi_an.json` 2 项 + 合成 5 项）：整屏 69% 遮罩；面板 x 40..360、高 120+rows×74；标题 `选择要杠的牌`；牌 36×48 + 标签 `暗杠`/`贴杠`；2 项 x=159/205；3/4 项居中；5 项 2 行且第二行靠左；iOS 取消按钮/点遮罩关闭的视觉与交互；同时验证 `kongs_multi_an` 下自己回合操作栏为「胡」「杠」双按钮（centers 164/236）。
- ☐ **S11 结算摘要**（对应 `05-settle.png`，另用 seed2 真实流局）：标题/副标题（流局 vs 非流局）；4 行按 delta 稳定降序；首行金名；正/负/零色；desc/累计；每行牌面明牌、副露金框、胡牌张金框+胡角标；下一局庄家；4 按钮位置与金按钮；面板 20..380 × 70.43..727.78u。
- ☐ **S12 结算详情**（版式对齐 `11-settle-detail.png`，内容用 seed2）：面板 14..386 × top..bottom；标题/副标题；两胶囊；4 行卡高度 118/132.5/132.5/176u；行头 `东 · 你 · 庄`、`南 · 三妹`；delta 色；meta `缺万 · 累计 -26`；明细符号/颜色/两列对齐；空态；滚动条与 `上下滑动查看`（构造 10+ 条明细）。
- ☐ **S13 终局牌桌回看**（对应 `13-settle-review.png`；另用 seed2 验证有 `last_discard` 时左上大牌显示）：无压暗；无活跃头像金边/无刚出金晕；已胡者金框胡牌张；其他家牌背、自己明牌；牌墙 0；状态 `终局牌桌 · 可复盘`；提示 `终局牌桌 · 点击下方返回结算`；返回胶囊 140..260 × DH−72..DH−42。
- ☐ **S14 浮层/提示**：Busy 胶囊（正在发牌/思考中/托管中/正在洗牌）；Flash 红色 toast 3.2s（最多只能选3张、出错了…）；Header `托管` vs `托管中`；Header `大厅/托管` 在结算/回看/浮层时不可点（视觉正常或按设计压暗）。
- ☐ **S15 紧凑档 375×667**：首页全部内容无裁切；牌桌 1 行副露（手牌 14 槽 397.6u=372.75pt 仍在屏内）；2 行副露极端态；定缺/换三张面板与放大手牌在 667pt 内（提示中心 y≈644.5pt）；结算摘要 4 行（面板 y≈78.2–621.7 pt）不溢出；详情可滚动；回看返回胶囊 y≈599.5–627.6 pt（中心≈614.4 pt）、提示中心≈644.5 pt，均位于 667 pt 内（SE 无底部安全区，下缘即 667 pt；距底约 22.5 pt）。
- ☐ **S16 灵动岛/刘海档 393×852 与 Pro Max 430×932**：安全区上 59 / 下 34；Header 从 safeTop 开始；无内容被灵动岛/圆角遮住；比例不糊。
- ☐ **S17 颜色采样**：截图中背景顶/底、Header、金、毛毡、按钮渐变上/下、面板、正/负分、徽章、牌墙圆盘等采样与 §4.1 偏差在抗锯齿/色彩管理容差内（建议 ΔE 或 RGB ±3–5 内；P3 屏需按 sRGB 转换比对）。
- ☐ **S18 牌面素材**：27 张 id 与点数/花色映射正确（尤其 7条/8条、5筒、9万）；牌背无方向性；补杠第四张不透底、金/棕双描边清晰；暗杠三背一明位置随座位旋转正确；打杠横放位置按来源正确（上家最左/对家中间/下家最右）；胡牌张金框+胡角标四家旋转/结算缩放正确。
- ☐ **S19 文本截断**：长昵称（≥6 字）在座位/详情行头/结算行不溢出；`fitText` 生效（加 `…`）；规则说明长文可滚动；结算 desc 长文本截断（如 `清大对 大对子 清一色 3番 自摸` 在摘要 170u 内）；多行/换行无重叠。

### 19.3 交互流程（I；XCUITest 或录屏人工）

- ☐ **I1 首页→单机**：默认普通/换三张关 → 点单机 → Busy「正在发牌…」→ 进入定缺（首局庄家你，手牌 14）；返回首页重新进入后设置保留（难度/换三张）。
- ☐ **I2 难度与规则**：点难度 → 选困难 → 胶囊更新 `电脑难度：困难`；重开 App 仍困难；点玩法说明 → 正文与 §6.4 完全一致、可滚动、知道了关闭；取消不改变。
- ☐ **I3 换三张**：开换三张 → 单机 → 浮层；点 3 张不同花色 → 第 2 张被拒 + toast `三张牌必须同一花色`、仍选 1 张；再选 2 张同花 → 可确认；点已选取消 → 状态回退；选满 3 张后再点第 4 张 → toast `最多只能选3张`；确认 → 定缺面板按新花色计数；取消选择后重选另一花色成功。
- ☐ **I4 定缺**：点条 → Busy → 定缺浮层消失；三家 + 自己出现缺门徽章；轮到你出牌 / 电脑行动；点错门也能开局（0/1/2 均合法）。
- ☐ **I5 点选出牌**：点 A → 上浮金框+提示 `再点一次打出 X`；点 B → 改选 B；再点 B → 打出；手牌重排、牌河/牌墙更新、提示回默认；点空白不取消；双击不会重复出牌。
- ☐ **I6 摸牌**：轮到你摸牌时最右槽留缝+浅金框；打出摸牌 → 并入/移除正确；打出其它牌 → 摸牌并入排序。
- ☐ **I7 窗口手动响应**：触发窗口（固定 seed/AUTO）→ 倒计时与 3 种按钮组合显示正确；分别点 过/碰/杠/胡，验证副露/分数/轮次/再窗口/结算结果符合 bridge；点击后 busy 门控期间重复点击无效。
- ☐ **I8 窗口超时**：等待 8s 不点 → 8→0 进度/文字正确；0 时自动 `pass` 一次（日志 ACTION name=pass）；结果与新 state 一致；不重复 pass；无控制台错误。
- ☐ **I9 自摸**：构造/实跑至 `actions=["discard","win"]`：点胡 → （若未结束）进入 200ms 逐事件回放，约 5 事件/秒；自己手牌显示金框胡牌张+已胡；状态文案；回放结束自动结算；若一次胡完直接结算。
- ☐ **I10 杠**：`kongs` 1 项（`kongs_kong_add.json`/实跑暗杠）点杠 → 直接生效、补牌、副露正确（暗杠三背一明；贴杠第四张叠缝；打杠横放按来源）；`kongs` >1（先用真实 `kongs_multi_an.json` 2 项，再用合成混合/5 项）→ 弹多杠面板 → 选一项生效（分别验证 tile=10 与 tile=16，`kongs[].tile==drawn` 的 16 必须可用）；取消/点遮罩关闭不调用 bridge；断言发送的 `(kind,tile)` 必在 `kongs[]` 白名单内。
- ☐ **I11 托管**：牌桌点托管 → 「托管中」金胶囊；约 260ms 后自动出牌，之后约 420ms 一步；Busy「托管中…」；手动点手牌/按钮无效；点「托管中」→ 停止并恢复手动；结算自动结束托管；再来一局后为手动；后台再回前台恢复托管（若采用默认策略）。
- ☐ **I12 结算摘要→详情→回看**：摘要点行卡/「结算详情 ›」→ 详情；滚动（溢出时）出现滚动条/提示，内容可滚到底；`‹ 返回` 回摘要且滚动回顶；`终局牌桌` → 回看；回看只能点「返回结算」→ 回摘要；摘要「终局牌桌 ›」→ 回看；全程不触发 bridge 动作；回看时点头像/手牌/Header/牌河无反应；详情时点摘要按钮位置无反应。
- ☐ **I13 下一局**：摘要点「再来一局」→ Busy「正在洗牌…」→ 第 N+1 局定缺/换三张；`totals`/座位分数保留；庄家=上局 `next_dealer`（含流局连庄、一炮多响点炮者做庄的样例）；`round+1`；`settle` 不再显示。
- ☐ **I14 返回大厅/离开**：牌桌点大厅 → 确认弹窗；取消继续；确认回首页（牌局丢失、快照删除）；摘要点返回大厅直接回首页（无确认）；下次进入是新桌（分数清零、重新抽对手）。
- ☐ **I15 异常**：注入 bridge 错误（例如动作非法/模拟失败）：busy 复位、红色 toast `出错了：…`、画面保留可重试；`ai_only` 失败会自动重试/提示；窗口自动过失败会重试；`next_round` 失败停留摘要。
- ☐ **I16 前后台/锁屏**：牌桌中切后台 3s 再回：状态刷新、无重复动作、倒计时按剩余继续或已自动过；窗口剩 2s 时后台 5s 回：立即自动过并推进；`ai_only` 回放中后台再回：从当前事件继续；定缺/换三张切后台再回：选牌保留（若进程存活）；托管中后台再回：继续自动。
- ☐ **I17 杀进程恢复**：牌桌/响应窗口/已结算/回看中强杀 App 再启动：恢复到对应画面；窗口按 `savedAt` 超时自动过；结算/回看数据一致；主动返回大厅后强杀再启动 → 首页；损坏存档 → 首页 + 错误日志。
- ☐ **I18 调试日志**：运行 I1–I17 后检查日志：TAG 顺序、行格式、`STATE` 去重、无 raw `save_session`、跨天/重启覆盖逻辑；路径存在且可拉取。

### 19.4 真机/环境人工项（R；本机无法执行，需 Xcode+模拟器/真机）

- ☐ Songti SC 在各 iOS 版本可用；衬线标题/定缺大字观感接近 Android；无缺字/回退异常。
- ☐ 真实安全区（刘海 47、灵动岛 59、底部 34、SE 20/0）与圆角；横屏不支持（锁定竖屏）。
- ☐ 字体测量（徽章 hw、fitText、结算行昵称/desc、详情头）在 PingFang/Songti 下与布局自洽，无溢出/误截断。
- ☐ 触控热区 ≥44pt（尤其 Header 胶囊、详情胶囊、操作按钮）；无误触相邻按钮；44pt 扩张后不重叠。
- ☐ Canvas/SwiftUI 性能：牌桌首次渲染与每 200ms 事件更新帧率；倒计时 10Hz 重绘不卡顿；低端机（SE2/3）可接受；内存无持续增长（反复 20 局）。
- ☐ 冷启动 Time to Interactive；CPython 初始化 + `load_session` 时间；强杀恢复 < 目标。
- ☐ 来电/锁屏/录屏/控制中心打断；音频/触感（若启用）不干扰；后台挂起与恢复的单调钟行为验证（§17.6）。
- ☐ 低电量模式/省电策略下 Timer 漂移；`ContinuousClock` 锚点仍准确；自动过不延迟。
- ☐ VoiceOver 关键路径可操作；减少动态效果下无动画依赖；深色状态栏文字/图标可见。
- ☐ 真实设备色彩：sRGB 配置下与 Android 截图并排观感一致；P3 不偏色。
- ☐ 网络关闭/飞行模式对单机无影响（纯本地；不需要网络权限；Android manifest 有 INTERNET 供联网；iOS 单机不弹权限）。

### 19.5 建议自动化落点

- 纯函数放 `ios/.../GameLayout.swift`、`SettlementModel.swift`、`RoundTiming.swift`；用 XCTest 覆盖 U5–U11、U12–U14、U3–U4。
- 快照：`XCTAttachment`/`swift-snapshot-testing`（若允许）或 XCUITest `XCUIScreen.main.screenshot()` 存 `ios/Tests/Snapshots/`；每个 S 项固定 fixture + 固定状态栏（模拟器 `xcrun simctl status_bar override`；本机当前不可用，需 Xcode 环境）。
- 交互：XCUITest 以 accessibilityIdentifier 定位（建议 id 规范：`home.start`、`home.level`、`home.exchange`、`home.rules`、`table.trust`、`table.lobby`、`hand.tile.<index>`、`action.win`、`action.kong`、`action.pung`、`action.pass`、`miss.suit.<0|1|2>`、`exchange.tile.<index>`、`exchange.confirm`、`kong.option.<index>`、`kong.cancel`、`settle.row.<seat>`、`settle.detail`、`settle.table`、`settle.next`、`settle.home`、`detail.back`、`detail.table`、`review.return`）。
- 固定随机：生产 `seed=-1`；自动化测试通过测试专用 `create_table(seed=N)`（debug 构建/测试 target 可传 seed；正式包恒随机，与 Android 一致：Android 仅 debug 接受 intent `seed`）。iOS 不要在 release 暴露固定 seed 入口。[S][D]

---

## 20. 风险、不确定项与待确认

### 20.1 需要在 iOS 真机/模拟器微调的点（[?]）

1. **字体度量**：徽章宽 `hw`（Android 两字≈43.4u）与 `fitText` 的截断位置依赖实际字体（PingFang/Songti vs Roboto/Noto Serif）；请用真实测量实现，不写死 43.4u；在 390/393/430/375 宽度下截图检查是否与相邻名字/胶囊相撞。
2. **衬线字体**：Android `serif` bold 在中文回退到 Noto Serif CJK；iOS `Songti SC` 观感更“宋体”，与 Noto Serif 可能略有差异；若视觉评审认为差异大，可换 `STSongti-SC-Bold`/系统 serif 并记录；数字（牌墙 20u、标题 50u）可能更接近 Android 用 Songti 的效果。需对比截图。
3. **小字可读性**：8.5–9.6u 的小字在 390 上 8.3–9.4 pt，低于 HIG 11pt；本规格建议对关键小字抬到 10–10.5pt（§3.4），但会改变行高/截断；需视觉评审确认。
4. **安全区/IDE 尺寸**：390×844 以 47/34 计；不同 iOS 版本/机型（尤其灵动岛 59、Pro Max 430×932、iPhone 16 系列新分辨率）真实 inset 以 `GeometryReader.safeAreaInsets` 为准；不要写死 47/34/59，只用于参考/单测。若把状态栏区域做成 `#0A3324`，需确认真机观感与截图一致（Android 是独立纯色状态栏 + 下方 Header）。
5. **紧凑档 375×667**：见 §20.2 R1；毛毡仅约 160–200u 高、当前弃牌 24–32u、牌河缩到 9.5–14.5u 小牌；Android 720×1280 曾验证“可用”，但 iOS 需实机看是否可接受；考虑为紧凑档设专门分支（如缩小底部留白/隐藏大牌/允许牌河更多行），并记录偏离。
6. **性能**：牌桌若整屏 SwiftUI 重绘，10Hz 倒计时可能带动整桌重算；建议把倒计时/进度做成独立 layer/TimelineView，或使用 UIKit/CALayer 合成；测 120Hz ProMotion 与 60Hz 设备。SwiftUI `Canvas` 直接绘制牌图（`context.draw(Image, in:)`）可行；需验证 27 张图缩放清晰度与内存。
7. **触控热区**：iOS 44pt 扩展后与相邻控件/牌的间距；手牌 14 张每张宽 26.52pt（390），高度 35.36pt（<44pt）→ **手牌本身也小于 44pt 高**！Android 手牌命中即牌面 27.2×36.27u；iOS 若要严格 44pt 触控，只能向上扩展热区（与上方副露/按钮有 4–8u 空隙，约 4–8pt；上扩 4pt 到 44 可与 meldTop 相邻但仍不重叠？手牌顶 694.95pt，44pt 热区上沿 690.72pt，副露底 691.3pt（1 行时 meldTop 624.3+36.27=660.57u→691.3pt）→ 几乎相接；可能轻微重叠。建议手牌热区：垂直扩到 44pt 但以相邻槽中心线为界/或保持 36pt 高并接受 HIG 例外（横向 26.5pt 也无法 44pt 宽，整行连续手牌只能按槽位切分）。**结论**：手牌采用牌面矩形为热区（相邻槽连续切分，宽=槽宽含间距，高=44pt 并向上下略扩，选中牌用上浮后矩形），不与副露/按钮重叠；这是 iOS 适配取舍，需评审与 UI 测试确认。**
8. **冷恢复与路径重绑**：`load_session` 后 `window` 从存档剩余续走（bridge-audit 实测 8→立即 8→+1.2s 7；本规格用 `savedAt` 做更严格的墙钟过期 [D]）、存档大小/写频、CPython 运行时恢复耗时、文件保护/备份属性均需真机验证。**已知缺口（[S][B]）**：`save_session()` 的 `data_dir`/`profile_path` 是旧容器绝对路径；`Table.from_state(raw, data_dir:)` 不重绑 `profile_path`，模块级 `load_session(raw)` 不接受 `data_dir` → iOS 重装/升级后容器 UUID 变化时，战绩回写静默失败（`record_result` 捕获 OSError；对局/结算/回看仍正确）或旧路径不可用。**iOS 必须**在 `load_session` 前于受信侧改写 raw 的 `data_dir` 与 `profile_path` 为当前沙盒路径（仅改路径字段；raw 原文不进日志；详见 §17.6 B 与 bridge-audit §11.4）。若产品接受战绩不落盘，也可原样 `load_session`，但须记录为已知限制。**本任务不改 Python。**
9. **多杠/自摸+杠/一炮多响**：真实 fixtures 已覆盖 2 项多杠 + 自摸（`kongs_multi_an.json`）、四按钮窗口（`window.json`）、一炮双响（`settled_multi_ron.json`）、抢杠胡（`settled_rob_kong.json`）、杠上炮（`settled_kong_transfer.json`）；这些盘面的**视觉**无 Android 截图对照（按源码推导，需 iOS 截图评审）。混合 `kong_add` 多项等扩展布局用合成 fixture；真实对局中始终以 bridge 返回为准。
10. **重启/升级后的 `contract_version`**：未来 core 改字段会升版本；iOS 应拒绝/降级并提示更新，不要按旧 schema 强解。
11. **`auto_step` 随机性**：托管代理未播种，部分 seed 结果不可复现（bridge-audit §14.2）。截图/回归/自动断言用 `ios/Fixtures` 的确定性状态；不要用 `auto_step` 生成“固定 seed 的完整对局”作为视觉基准；`ai_only` 期间 `auto_step` 是 no-op（只走 `ai_step`）。[S][B]
12. **杠参数无校验**：只发 `kongs[]` 的 `{kind,tile}`；详见 §11.2 与 §16.4 G13。传错可能导致整桌不可恢复；iOS 必须在发送前断言 `(kind,tile)` 属于当前 state 的 `kongs` 集合（防御性，不依赖 bridge 校验）。[S][B][D]

### 20.2 Android 行为中的已知怪点/缺陷（iOS 建议修正或明确取舍）

| 编号 | Android 现状（源码证据） | 影响 | iOS 建议（默认） |
|---|---|---|---|
| R1 | 紧凑屏 + 自己 2 行副露：`centerY=320.8`、大牌面板（含外框）`y=244..273`，左牌河顶行起点随张数约 `y≈251.8`（9–10 张）至 `265.4`（≤8 张）→ 可重叠约 2.6–21u（DH=690.13；DH=782.56 无此问题） | 375×667 极端盘面视觉压叠 | 加保护：`if DH < 720 && ownMeldLines >= 2 { 不显示大牌面板 }`（或缩到 ≤20u 且 y 调整；隐藏最简单）；左河/其余照常；回看同理。记入已知偏离。 |
| R2 | `aiTick` 出错只 `flash`，不重排 aiTick → 已胡回放可能永久卡住 | 网络/内核偶错后界面冻结 | 自动重试（1s×3）+ 非阻塞“重试回放”提示；见 §17.4 |
| R3 | 自动过 `pass` 失败后 `passSent=true` 不重试 → 窗口停在 0s | 只能手点过/开托管 | 失败复位并每 0.5–1s 重试自动过；见 §10.4 |
| R4 | `managed=true` 时未拦截定缺卡 `H_MISS` 与换三张 `H_HAND/H_EXCHANGE_OK`（`onHit` 仅 H_ACTION/H_HAND 普通分支判 managed；exchangeOverlay 分支在 managed 前；H_MISS 无判断）；与 autoTick 竞态 | 托管中手点可能抢先提交，行为不确定 | 托管时禁用全部手动输入（含浮层/Header 仅保留关闭托管）；因正常路径浮层期间无法开启托管，实际仅防御。 |
| R5 | 多杠面板无取消、点外无效；硬件返回会弹“离开牌桌” | 误点杠按钮后只能选一个或离桌 | 面板加「取消」按钮 + 点遮罩关闭（§11.3）；不调用 bridge |
| R6 | 窗口态状态文案固定“可以碰/杠/胡”，即使无杠/无胡；托管/窗口/ai_only 时底部仍显示“点牌选择 · 再点一次打出” | 文案与实际可选项略不符 | P0 保持与 Android 一致（验收对照）；可选 P2 按 actions 动态生成 + 非出牌态隐藏/改文案，需产品确认统一后改（会与 Android 截图不同） |
| R7 | `turn` 在窗口/结算态是残留值（结算 seed2 turn=2；窗口 seed7 turn=3）；`last_discard` 在结算态可能非空；`messages` 顺序异常 | 误用会高亮错人/回看漏牌 | 严格按本规格：窗口高亮用 `window.from`；回看按 `last_discard` 数据渲染；`messages` 不进 UI |
| R8 | `drawHeader`/托管在 `ai_only` 时可点但 autoTick 直接 return；`managed` 视觉会变但无作用 | 用户困惑 | `ai_only` 时禁用/忽略托管胶囊（或视觉置灰）；`settled` 强制 false（同 Android） |
| R9 | 结算摘要把 `desc` 截到 170u；详情 `desc` 185u；长番型可能截断；`fitText` 用 `…` | 信息不完整（可点详情看完整？详情 desc 也只 185u！） | 详情 `desc` 可用更宽/两行显示（例如与 delta 同行右对齐会挤；建议 iOS 允许详情 desc 占满行宽至 300u 或最多 2 行），列为视觉偏离候选；摘要保持 Android 截断。 |
| R10 | 结算详情 `entries` 空时卡片仍保留一行高度；通常无空 | 无 | 按规格实现（空态文案） |
| R11 | 首页页脚版本字符串硬编码为 `v0.6.2-android`（与包版本不一致） | 版本显示过期 | iOS 用真实 `CFBundleShortVersionString`（如 `v0.7.0-ios.1`）与素材说明拼接；Android 侧如需修复另行处理（不在范围）。 |
| R12 | Android `H_LOBBY`/`H_TRUST` 在窗口倒计时期间仍可点；点大厅弹离开框时倒计时仍继续，可能在对话框后自动 pass | 边角竞态 | iOS：弹离开确认框时暂停自动过派发（计时锚点保留）；取消后若已过期立即自动过；返回大厅则丢弃。 |

### 20.3 需要产品/Lead 确认的开放问题

1. **一阶段首页「联网对战」按钮**：保留外观+提示未开放 / 置灰 / 隐藏？本规格默认保留外观+点击 toast「联网对战将在后续版本开放」。
2. **多杠面板取消**：是否接受 iOS 增加「取消」/点遮罩关闭（Android 无）？建议接受。
3. **窗口状态文案**：保持 Android 固定“可以碰/杠/胡”还是按 actions 动态？P0 默认保持；动态方案会与 Android 截图不同。
4. **回看是否隐藏 `last_discard` 大牌**：Android 数据相关（自摸/流局结束会显示）；本规格默认按数据渲染。若希望回看统一隐藏，需确认（会偏离 Android 自摸/流局终局）。
5. **回看是否揭晓四家手牌**：Android 不揭晓；默认保持。若希望“复盘全明牌”，另行设计。
6. **退出即弃 vs 退出可续**：本规格默认「返回大厅/离开牌桌」丢弃并删存档（Android 文案）；仅异常杀进程恢复。若希望主动退出也保留，改文案/行为。
7. **小字字号**：是否接受把 8.5–9.6u 的关键小字抬到 ≥10pt（可读性优先，轻微偏离 Android 比例）。
8. **触控热区**：手牌是否按上述 44pt 高/槽宽连续热区处理（必然的 iOS 取舍）。
9. **紧凑档 375×667 的生命周期**：是否作为必须验收设备；若接受“可用但拥挤”，R1 仅在 2 行副露时隐藏大牌；若要求精致，需要一轮紧凑档专项设计。
10. **日志开关/路径**：release 是否保留文件日志；是否允许 `STATE` 行；建议保留、无 UI 入口。
11. **音效/触感/动画**：默认不做（Android 无）；可选 P2 触感/淡入，不影响状态时序。
12. **终局回看是否四家全明牌**：Android 现状是其他三家牌背+胡牌张（§15 注，与 bridge-audit §9.3 表述不同）；若产品希望回看可直接复盘四家手牌，数据足够（`rows[].hand + melds + wins`）但属新设计，需确认后做“明牌回看”开关/版本，并同步改验收基准 S13。
13. **缺门牌是否在手中加角标/置灰**：Android 只在头像旁显示「缺X」徽章，不在手牌上标记缺门牌（缺门牌仍可打出）；bridge-audit §15 提到“可加角标/置灰”属 UI 增强。默认不做；如要做，建议只做轻量角标且不改变命中/排序，需产品确认。
14. **历史战绩**：是否需要在 iOS 保存每局结算/回放（bridge 不保留旧局）；默认只做当前局摘要/详情/回看 + 当前桌断点恢复；若要历史列表另立项（§16.4 G16）。

---

## 附录 A：颜色字面量 → Token 对照（便于逐行核对）

| GameView 字面量 | Token | 出现场景 |
|---|---|---|
| `0xFFE8C477` | gold | 标题/边框/胶囊文字/正分/托管中底/牌墙外环等 |
| `0x66E8C477` / `0x99E8C477` / `0xCCE8C477` / `0xAAE8C477` / `0x88E8C477` / `0x33E8C477` / `0x12E8C477` / `0x55E8C477` / `0x26E8C477` / `0xA6E8C477` | 同色不同 alpha | 边框/分隔/暗纹/滚动条/结算金框 |
| `0xFFFFE08A`, `0xAAFFE08A`, `0x55FFE08A`, `0x30FFD76A`, `0xFFFFD76A` | goldBright/halo/goldHalo | 正分、摸牌框、活跃光晕、刚出金晕、选中框、提示字 |
| `0xFFFFE9B8` | textWarm | Header 中、牌墙数字、状态提示、首页副标题 |
| `0xFFFFF4D8` | textMain | 正文/昵称/牌桌文字 |
| `0xFFB7D1BE` | textMuted | 次要说明/0 分/牌墙“张” |
| `0x99D7E8DA` | textHintDim | 底部默认提示/定缺 tip/回看提示 |
| `0xFFFF9C8E` | textNegative | 负分 |
| `0xFFFFE8A3` / `0xCC1F6B46` | 已胡字/底 | 已胡徽章 |
| `0xFFCBE6FF` / `0xCC1D4265` | 缺门字/底 | 缺门徽章 |
| `0xFF3FA36B / 0xFF4E8FD0 / 0xFFD0574B` | 条/筒/万 | 定缺边框/大字 |
| `0xFFD75A4A/0xFF9E2D24/0xFFFFD98A` | 胡按钮 | 窗口/自摸胡 |
| `0xFF3EA36B/0xFF1F6B47/0xFFB9EBC9` | 碰按钮 | 窗口碰；`0xFF3EA36B/0xFF1F6B47` 也用于换三张确认可点态 |
| `0xFF4B88C8/0xFF2A5B93/0xFFCBE6FF` | 杠按钮 | 窗口杠/自摸杠 |
| `0xFF6C8173/0xFF42574A/0xFFC9D8CD` | 过按钮 | 窗口过 |
| `0xFF4A6155/0xFF30453A/0xFF6C8173/0xFFB7C9BD` | 换三张禁用按钮 | 禁用态 |
| `0xFFEFFFF2` | 换三张确认字 | 可点态 |
| `0xFFFFE7A8` | goldPale | 托管中边框、再来一局边框 |
| `0xFFB8862E/0xFFC18A2E/0xFFFFF0BE/0xFFFFE08A` | 金按钮系 | 首页单机/结算再来一局 |
| `0xFF1D2A1C/0xFF1E2A1D/0xFF173526/0xFF1C2C1C` | 深色字 | 金按钮字/托管中字/庄字 |
| `0xFF184A36` | backHallBg | 返回大厅底 |
| `0xFF164C37` | missCardBg | 定缺卡底 |
| `0xFF0E4733/0xFF0C3626/0xFF3A2716` | 补杠 backing/outline | 补杠第四张 |
| `0xFFFFDD8C/0xE6B07A25/0xFFFFF6D8` | 胡牌金框/角标底/字 | markWinningTile |
| `0xFF2E8B62` | homeOnlineTop | 首页联网按钮顶 |
| `0xFFE2B35A/0xFF94621A` 等 | 头像渐变 | 四家 |
| `0xFFF2CB78`, `0xCCB48A4B` | 头像描边 | 活跃/常态 |
| `0xE8FFF4DA` | 剪影 | 头像内 |
| `0xFF0A3324`（MainActivity） | statusBar | 状态栏/导航栏 |
| `0xFF15553C/0xFF0C3F2E/0xFF06261B` | 背景渐变 | 全屏 |
| `0x331F8A60` | glow | 径向光晕 |
| `0xDD061F17/0x33E8C477` | headerFill/headerLine | Header |
| `0x990A2C21/0x55E8C477` | feltFill/feltBorder | 毛毡 |
| `0xB80A2C21/0x99E8C477` | lastDiscardBacking/Border | 当前弃牌面板 |
| `0xF20D3728/0xF50D3728/0xEE0D3728` | panel/panelSettle/hintPillBg | 弹层/面板/提示底 |
| `0xCC000000` / `0xB0000000` / `0x66000000` / `0x55000000` / `0x33000000` / `0x44000000` / `0x99000000`；白：`0x22FFFFFF` | 各透明黑/白 | 结算遮罩/浮层遮罩/分数胶囊底/倒计时轨道/行卡底/牌阴影/首页标题影；白高光 |
| `0xEE8A2921` | toastBg | Flash |
| `0xCC071F17/0x88E8C477` | busyBg/stroke | Busy |
| `0xCC123526/0xCCE8C477` | reviewReturnBg/stroke | 回看返回 |
| `0xAAE8C477` | scrollBar | 详情滚动条 |
| `0x99CFE0D4` | footerMuted | 首页页脚 |
| `0x99204435`, `0x8820332A` | 胶囊底 | 首页/结算/Header；换三张关 |
| `0x99D7E8DA`（`0x77D7E8DA` 仅旧联网占位） | 提示/占位 | 见 §4.1 |
| `0xFFFFD9CE` | 联网错误文字（阶段2） | 不实现 |
| `0x88123422` | 联网房间行底（阶段2） | 不实现 |
| `0xFF3A4C42` 等 | 联网大厅/房间按钮（阶段2） | 不实现 |

> 未列出的均为联网大厅/房间专属或旧常量；单机 iOS P0 不需要。

---

## 附录 B：用户可见文案总表（直接抄写；全部来自源码/S）

**首页**
- `川麻血战`；`血战到底 · 单机 / 联网对战`；`三家电脑 · 累计记分 · 12 位档案对手`
- `单机对战`；`联网对战`；`电脑难度：简单` / `电脑难度：普通` / `电脑难度：困难`；`换三张：开` / `换三张：关`；`玩法说明`
- `一桌三人不变 · 下一局按胡牌顺序轮庄`；版本行：Android 硬编码 `v0.6.2-android · 牌面素材 v1 / 界面自绘` → iOS 建议 `v{CFBundleShortVersionString} · 牌面素材 v1 / 界面自绘`（如 `v0.7.0-ios.1 · 牌面素材 v1 / 界面自绘`）

**弹窗**
- 难度：`电脑难度`；`简单`、`普通`、`困难`；`取消`
- 规则：`玩法说明`；正文见 §6.4；`知道了`
- 离开牌桌：`离开牌桌`；`当前牌局不会保留，确定返回大厅吗？`；`返回大厅`；`继续打牌`
- （阶段2）`联网对战`、`服务器地址`、`端口`、`昵称`、`连接`、`取消`；`加入房间`、`房间号`、`加入`；`离开房间`、`确定离开当前房间？`、`离开`、`取消`；`连接失败：…`、`地址、端口、昵称都要填`

**Header/通用**
- `大厅`、`托管`、`托管中`；`第 {round} 局 · 剩 {wall_left} 张`
- Busy：`正在发牌…`、`正在洗牌…`、`思考中…`、`托管中…`（阶段2 `正在连接…`）
- 错误：`出错了：{msg}`、`连接失败：{msg}`、`连接状态异常：{msg}`、`契约自检通过：{n}`、`契约自检失败：{n}`、`契约自检异常：{msg}`
- Toast：`最多只能选3张`、`三张牌必须同一花色`、`请选择3张同花色牌`、`手牌状态已变化，请重新选择`、`联网对战将在后续版本开放`（iOS [D]）

**牌桌**
- `你`；`累计 {+/-}{N}`；`缺条`、`缺筒`、`缺万`、`已胡`；`庄`
- `牌墙`、`张`
- 状态：`轮到你出牌`、`请选择缺门`、`等待其他玩家…`、`你已胡牌 · 其他玩家出牌中…`、`{nick} 打出 {tileName} · 可以碰/杠/胡`、`本局已结束`、`终局牌桌 · 可复盘`
- 按钮：`胡`、`杠`、`碰`、`过`
- 倒计时：`剩 {N}s`
- 提示：`点牌选择 · 再点一次打出`、`再点一次打出 {tileName}`、`点选手牌选3张同花色 · 再点确定`、`对照花色张数 · 选一门作缺门`、`终局牌桌 · 点击下方返回结算`
- 定缺：`定缺`、`选择一门作缺门：缺门牌不能碰、杠`、`条`、`筒`、`万`、`{N} 张`、`提示：一般选张数最少的那门`
- 换三张：`换三张`、`选3张同花色的牌，四家按逆时针同时交换`、`已选 0/3 · 需同一花色`、`花色不一致`、`已选 {picked}/3 · {条|筒|万}`、`选满3张同花色牌`、`确认换三张`、`你的3张交给下家 · 收到上家的3张`
- 多杠：`选择要杠的牌`、`暗杠`、`贴杠`、（iOS 新增）`取消`

**结算/详情/回看**
- `本局结算`；`第 {R} 局 · 累计记分` / `第 {R} 局 · 流局 · 查叫 · 累计记分`；`下一局庄家：{name}`；`结算详情 ›`；`终局牌桌 ›`；`再来一局`；`返回大厅`
- `结算详情`；`第 {R} 局 · 流局 · 查叫 · 得分明细` / `第 {R} 局 · 本局结算 · 得分明细`；`‹ 返回`；`终局牌桌`；`本局无得分往来`；`上下滑动查看`；`返回结算`
- 结算行 desc：见 §13.3；详情 reason：见 §14.2；`来自 {name} · {reason}`、`给 {name} · {reason}`
- 占位：`手牌 {N} 张未公开`、`无手牌信息`、`手牌{N}张`
- 牌名：`{1..9}{条|筒|万}`（`tileName`）

---

## 附录 C：复现脚本与真实状态样例

### C.1 环境与命令

```bash
cd /Users/lixiaobai/AIWork/mjpilot/mjpilot-ios-handoff-v0.7.0
PYTHONPATH=. /Users/lixiaobai/AIWork/.venv-mjpilot/bin/python - <<'PY'
# 示例：seed=7 换三张开，走到首个响应窗口并打印关键字段
import json, tempfile
from mjpilot import bridge
d = tempfile.mkdtemp(prefix='mjp-spec-')          # 全新空目录→默认档案池，保证可复现
st = json.loads(bridge.create_table(d, level='normal', seed=7, exchange_three=True))
print(st['phase'], st['actions'], st['hand'], st['me']['suit_counts'])
tiao = [t for t in st['hand'] if t < 9][:3]
st = json.loads(bridge.act('exchange', tiles=','.join(map(str, tiao))))
print(st['phase'], st['actions'], st['hand'], st['me']['suit_counts'], st['message'])
st = json.loads(bridge.act('miss', suit=0))
print(st['phase'], st['turn'], st['actions'], st['drawn'])
for _ in range(500):
    if st['window'] is not None or st['settled']: break
    acts = st['actions']
    if 'discard' in acts and len(acts) == 1:
        tile = st['drawn'] if st['drawn'] >= 0 else st['hand'][0]
        st = json.loads(bridge.act('discard', tile=tile))
    else:
        st = json.loads(bridge.auto_step())
print(json.dumps({k: st[k] for k in ['round','phase','turn','actions','window','last_discard','message','wall_left','hand','drawn','kongs']}, ensure_ascii=False, indent=1))
PY
```

> 说明：`exchange` 需要选手里实际存在的 3 张同花牌；seed=7 首手 `[1,2,4,7,10,12,13,20,20,23,24,25,25,26]` 的条为 `1,2,4,7`，上面取 `[1,2,4]` 即 `tiles='1,2,4'`。`act('exchange', tiles='1,2,4')` 与 `tiles=[1,2,4]` 等价。真实对局中 `window` 首次出现位置随动作序列不同；上循环在 seed=7 全自动样本中不一定命中原窗口（可多试几个 seed 或见 bridge-audit 的 Fixtures）。**严格复现某状态请固定完整动作序列（见 `ios/Fixtures` / `docs/ios/state-matrix.md`）；同一 seed 下人类出牌不同，后续窗口/结算都会不同。**

### C.2 本规格引用的样本来源（摘要）

| 样本 | 获得方式 | 关键字段 |
|---|---|---|
| exchange/miss 初态 | `create_table(seed=7, exchange_three=True)` → `act('exchange', tiles='1,2,4')` → `act('miss', suit=0)` | 见 §1.3、§8、§9 |
| 窗口 `["pung","pass"]` / `["pung","kong_direct","pass"]` | 40 局自动对局（人类 `auto_step` / 简单出牌）中出现 42 / 2 次；详见 §1.3 | `window={"tile","from","left":8}` |
| 窗口 `["win","pass"]` | easy 种子 100–499 中 1 例（`left=8`，`window.tile=13`） | `players[0].melds` 含 `kong_add`,`pung` |
| 自己回合 `["discard","kong_an"]`（seed=12） | 自动对局；`kongs=[{"kind":"kong_an","tile":16}]`、`drawn=16` | §1.3 |
| 自己回合 `["discard","kong_add"]`（多例） | `kongs=[{"kind":"kong_add","tile":18}]` | §1.3 |
| 自摸 `["discard","win"]` → `ai_only` | easy 种子 100–499 中 1 例：`hand=[20,20,20,25]`、`drawn=25`、`win_tile=25`、`win_from=-1`、`ai_only=true` | §1.3、§17.4 |
| 流局结算（seed=2） | 全自动打完；`liuju=true`、`pigs=[0]`、`callers={"2":2,"3":0}`、`next_dealer=1` | §14.6、C.3 |
| `next_round()` | seed2 结算后调用：`round=2, dealer=1, phase="miss", totals` 保留 | §13.4 |
| 多杠 / 自摸+杠 | 本规格 360 局 `auto_step` 未出现；bridge-audit 真实 `ios/Fixtures/kongs_multi_an.json`（2 项 `kong_an` + `win`）与 `window.json`（四按钮）已覆盖；扩展排布用合成 | §11.3、§16.4 G3/G4、§20 |

### C.3 seed=2 结算原始 `ledger`（与 §14.6 对照）

```json
[
 {"from":2,"to":0,"points":1,"kind":"kong","reason":"贴杠"},
 {"from":3,"to":0,"points":1,"kind":"kong","reason":"贴杠"},
 {"from":0,"to":1,"points":2,"kind":"win","reason":"自摸 · 平胡 0番"},
 {"from":2,"to":1,"points":2,"kind":"win","reason":"自摸 · 平胡 0番"},
 {"from":3,"to":1,"points":2,"kind":"win","reason":"自摸 · 平胡 0番"},
 {"from":0,"to":1,"points":8,"kind":"pig","reason":"花猪赔付"},
 {"from":0,"to":2,"points":8,"kind":"pig","reason":"花猪赔付"},
 {"from":0,"to":3,"points":8,"kind":"pig","reason":"花猪赔付"},
 {"from":0,"to":2,"points":1,"kind":"kong_refund","reason":"花猪 · 退杠分"},
 {"from":0,"to":3,"points":1,"kind":"kong_refund","reason":"花猪 · 退杠分"}
]
```

- `wins=[{"seat":1,"tile":22,"types":["平胡"],"fan":0,"selfdraw":true,"from":-1}]`；`delta={"0":-26,"1":14,"2":6,"3":6}`；`totals=[-26,14,6,6]`；`no_call=[]`；`dealer=0`；`round=1`；`wall_left=0`；`last_discard={"seat":2,"tile":9}`（所以该局回看时左上角会显示 1筒 大牌）。[B]
- 其他真实 `reason` 实测样例（供 U4 扩展）：`暗杠`、`点杠`、`贴杠`、`自摸 · 清一色 3番`、`自摸 · 金钩钓 大对子 3番`、`点炮 · 七对 2番`、`点炮 · 平胡 海底炮 1番`、`花猪赔付`、`查叫 · 听2番`、`未听 · 退杠分`、`花猪 · 退杠分`、`杠上炮 · 转给胡家`。[B]

### C.4 Fixture 对照与补充建议（真实 fixtures 已由 bridge-audit 落盘于 `ios/Fixtures/`）

**直接可用（21 个真实 state，详见 `ios/Fixtures/README.md`；截图/回归优先用它们）**：

| 规格章节 | 现有真实 fixture | 备注 |
|---|---|---|
| §8 定缺 | `initial_miss.json`、`exchange_done_miss.json` | `initial_miss` 为 seed143 庄家起手 14 张；非庄 13 张/7+6 可由 `next_round.json`（13 张、`actions=["miss"]`）或换三张后的 13 张状态补 |
| §9 换三张 | `exchange_open.json`（14 张 7+7）、`exchange_done_miss.json`（换后 14 张、新 counts） | 13 张换三张（round2 非庄）可用定向状态补 |
| §7 牌桌行牌 | `discard_turn_opening.json`（14 张无 drawn）、`discard_turn.json`（13+摸1，`last_discard` 非空）、`after_kong_direct.json`、`after_kong_add.json` | 行牌/副露/打杠/补杠后的真实状态；03-table 的“1 行副露+已胡+当前弃牌”可用 `discard_turn`/`settled_rob_kong` 等调整或真实重放 |
| §10 响应窗口 | `window.json`（**四按钮全** `win/pung/kong_direct/pass`）、`window_kong_direct.json`（杠/碰/过）、`window_timeout` trace（left 8→0） | 三按钮「胡/碰/过」的 04-window 形态可由 `settled_hujia` 前置或合成 `["win","pung","pass"]` 补；两按钮由 `["pung","pass"]`/`["win","pass"]` 合成 |
| §11 自摸/杠/多杠 | `kongs_multi_an.json`（2 项 `kong_an` + `win`，`drawn=16`）、`kongs_kong_add.json`（单 `kong_add`）、`after_kong_add.json`、`after_kong_direct.json` | 覆盖单杠直发、双按钮、2 项多杠面板、`kongs[].tile==drawn`；**无 04-window 那类三按钮自摸+暗杠画面截图；视觉按源码** |
| §12/§17.4 托管/回放 | `ai_only.json`、`traces/ai_only_hujia.json`（`ai_step`×6→settled）、`traces/ai_only_phase_window.json`（phase=window 但 window=null） | 验证回放循环与“不弹窗/不发 pass” |
| §13–§15 结算 | `settled_hujia.json`、`settled_selfdraw.json`、`settled_liuju.json`、`settle_detail.json`（6 类 ledger）、`settled_multi_ron.json`、`settled_rob_kong.json`、`settled_kong_transfer.json`、`round2_settled.json`（两局累计） | 覆盖花猪/查叫/退杠/抢杠/杠上炮/一炮双响/累计；`settlement_checks.json` 已核对 ledger=delta=零和、回看牌数公式 |
| §13.4 下一局 | `next_round.json`（round=2, dealer=1, turn=1 但 actions=["miss"], hand 13, totals 保留） | 验证定缺不看 turn |
| §17.6 恢复 | `traces/session_roundtrip.json`（中盘/ai_only/settled/next_round/路径重绑）、`traces/window_resume_observed.json`（读档后续走 8→8→7） | `data_dir/profile_path` 重绑见 bridge-audit §11.4 |

**仍需补充的 fixture（优先合成/定向，置于 `ios/Fixtures/Synthetic/` 并在 README 标注，保持 `contract_version/core_version` 与字段形状）**：

1. `window_win_pung_pass` / `window_pung_pass` / `window_win_pass`（三/两按钮形态；或由真实窗口动作序列重放取得）
2. `multi_kong_mixed`（`kong_add` + `kong_an` 混合 2 项）、`multi_kong_3`、`multi_kong_5`、`multi_kong_8`（只测面板排布；`actions` 与 `kongs` 自洽）
3. `table_two_meld_lines`（自己 4 组杠类/4 副露 → 2 行，验证锚点与 §20 R1 保护）、`table_no_meld`（0 行对照）
4. `window_left0.json`（`window.left=0` → 立即自动过）、`window_left3.json`（中途恢复锚点）
5. `ai_only_phase_window` 已由 trace 覆盖（若 UI 直接吃 trace 里的 `state` 需转成单 state fixture）
6. `settled_selfdraw_with_discard`（自摸/流局结束且 `last_discard` 非空 → 回看显示大牌；`settled_liuju.json` 已满足回看大牌一项）
7. `history_settled_round1` + `next_round_round2`（若实现历史战绩：iOS 自存；测试可复用两个真实 fixture）

> 合成 fixture 必须与真实 bridge 形状一致；真实 fixture 优先。不要用 `auto_step` 生成回归基线（G14）。

---

## 附录 D：源码索引（Android，供逐项核对）

| 模块/函数 | GameView.java 行（约） | 说明 |
|---|---|---|
| 颜色/尺寸常量 | 95–127 | `SUIT_CN/SEAT_CN/SUIT_COLORS/C_GOLD/C_TEXT/...`；`TILE_W...OWN_SPAN`；`KONG_ADD_*` |
| 状态入口 `setState/goHome/handleBack` | 283–367 | selected/kongChooser/exchangePicks/settle 子路由/windowStamp/passSent/managed 重置 |
| 背景 `drawTableBg` | 566–592 | 渐变/光晕/暗纹/四角 |
| `drawHeader` | 594–631 | Header 胶囊/中间文字 |
| `drawAvatar` / `drawScore` / `drawMissingBadge` / `drawSeatBadge` / `drawDiscardHalo` | 634–771 | 头像/分数/徽章/金晕 |
| `meldTiles/meldsWidth/...` | 790–880 | 旧的结算辅助（部分未用）；现行 `meldGroupWidth` 在 1011 |
| `ownHandSlots/otherHandSlots/baseGapBefore/slotsWidth/layoutSlots/handDepth/packMelds/meldLinesWidth/meldGroupWidth/meldDepth` | 883–1029 | 手牌/副露布局纯函数 |
| `topBlockBottom` / `markWinningTile` / `drawSlotLocal` / `drawHandLocal` / `drawMeldGroup` / `drawMeldsLocal` | 1031–1158 | 统一座位牌行/副露/胡牌张 |
| `drawSeat` | 1160–1202 | 其他三家 |
| `centerY/drawCenter/highlightLastRiver/drawLastDiscard/drawRiverZone` | 1205–1326 | 毛毡/牌墙/牌河/当前弃牌 |
| `drawOwnArea` | 1329–1414 | 自己区域/状态文案/底部提示/按钮调度 |
| `drawOwnHand/ownSlotGap/drawOwnMelds` | 1416–1467 | 自己手牌/副露 |
| `drawActionButtons/labelFor/drawButton` | 1469–1541 | 响应/自摸按钮与样式 |
| `drawWindowCountdown/tileName` | 1543–1562 | 倒计时/进度/响应大牌/牌名 |
| `missHandTileW/missHandTopY/drawMissHand/handTileAt/handCutY` | 1564–1638 | 放大手牌/压暗下沿 |
| `drawExchangeOverlay/toggleExchangePick/submitExchange` | 1640–1732 | 换三张 |
| `drawMissOverlay` | 1734–1768 | 定缺 |
| `drawKongChooser` | 1770–1801 | 多杠面板 |
| `winTileOf/meldTileCount/seatLabel/seatEntries` | 1803–1874 | 结算辅助/明细聚合 |
| `drawPlayerTiles` | 1877–1937 | 结算行明牌/副露金框/胡牌张 |
| `drawSettle` / `drawSettleTableView` | 1939–2062 | 摘要/回看 |
| `drawSettleDetail` | 2065–2193 | 详情/滚动/滚动条/提示 |
| `drawBusy` / `drawFlash` | 2196–2215 | Busy/Toast |
| `drawLobby/drawRoom` | 2219–2383 | 联网（阶段2，不展开） |
| `drawHome/drawHomePill` | 2386–2461 | 首页 |
| `onTouchEvent` / `onHit` | 2465–2662 | 命中/守卫/动作派发 |
| `MainActivity`：`onCreate/onResume/onDestroy/onBackPressed` | 84–193 | 初始化/日志/返回键映射 |
| `MainActivity`：`onStartGame/onAction/onExchange/onToggleExchangeThree/onAutoStep/onNextRound` | 197–296 | 动作桥接 |
| `MainActivity`：`onPickLevel/onShowRules/onExitDialog` | 299–341 | 对话框文案 |
| `MainActivity`：`autoTick/aiTick/scheduleAuto/scheduleAi/done/failed` | 57–81, 354–378, 522–528 | 计时器/错误处理 |
| `DailyGameLog` | 全 139 行 | 日志格式/覆盖/去重 |
| `mjpilot/bridge/session.py`：`_state` / `act` / `auto_step` / `ai_step` / `next_round` / `save_state/from_state` | 257–637 | 字段/动作/回放/恢复 |
| `mjpilot/core/state.py`：`actions/_self_options/_responses/_open_window/_resolve_window/_declare_win/settle` | 173–217, 401–489, 624–670, 905–925 | 动作集合/窗口/结算 |
| `mjpilot/core/score.py`：`settle_detail/_settle_core/_KONG_NAMES` | 281–453 | ledger 生成/原因文案 |
| `mjpilot/core/rotation.py`：`next_dealer` | 全 29 行 | 轮庄 |

**相关文档**：`README-FIRST.md`、`android/README.md`、`design/17-android-seat-layout.md`、`design/18-android-kong-add-overlay.md`、`design/19-tile-asset-spec.md`、`assets/tiles-v1/README.md`、`design/20-multiplatform-maintenance-plan.md`、`android/docs/debug-game-log.md`；`docs/ios/state-matrix.md` 与 `ios/Fixtures/`（bridge-audit 任务）、`docs/ios/gate-spike.md`（python-embed 任务）由其他成员产出，本规格未修改它们。

---

## 文档结束 · 变更记录

| 版本 | 日期 | 说明 |
|---|---|---|
| v1 | 2026-12-24 | 首版：基于 Android 0.7.0 源码、720×1440 截图像素测量、真实 bridge 对局（seed 7 / 12 / 100–499 / 2 等）编写；本机无模拟器/真机，iOS 项均标记为待验证。 |
