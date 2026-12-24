# mobile-view/v1 全流程状态矩阵与 iOS 接入实测

> 适用：mjpilot **0.7.0**，`contract_version = "mobile-view/v1"`，`core_version = "0.7.0"`。
> 唯一入口：`mjpilot.bridge`（`Table` 对象接口或模块级函数）。本文所有 JSON 字段、动作、计时、错误
> 均来自 **真实 bridge 调用**，不是从规则推演；未修改 `mjpilot/` 任何既有源码或测试
> （`shasum -a 256 -c SHA256SUMS`：360 项全部 OK）。
>
> 配套产物：
> - 样例：[`ios/Fixtures/`](../../ios/Fixtures/README.md)（21 个原始 state + 9 个实测轨迹/核对报告 + `index.json`）
> - 生成/校验脚本：[`ios/scripts/capture_fixtures.py`](../../ios/scripts/capture_fixtures.py)
> - 实测环境：CPython **3.12.14**（`/Users/lixiaobai/AIWork/.venv-mjpilot/bin/python`），macOS，工作目录交接包根。
> - 轨迹里出现 `A143` 等简写 = `seed=143` 的那一局，策略见 §16。

---

## 0. 先看这 12 条硬规则（iOS 实现直接照做）

1. **不要用 `phase == "window"` 判断要不要弹响应浮层**：`ai_only` 期间会出现
   `phase="window"` 但 `window=null`、`actions=[]`（[`traces/ai_only_phase_window.json`]）。
   浮层条件 = `!settled && window != null`；倒计时/按钮只读 `actions`。
2. **8 秒超时由 UI 自己负责**：本地对局的 bridge **不会**自动推进响应窗口（`state()` 轮询只让
   `window.left` 从 8 掉到 0，`phase/actions` 不变；`ai_step` 无操作；`expire_window()` 只被
   `net/server.py` 调用）。**非托管：倒计时归零且 `actions` 含 `"pass"` 时由 UI 发 `act("pass")`**。
   托管：调用 `auto_step()`，由代理决定胡/碰/杠/过（不是固定 pass）。
3. **完整手牌 = `hand + ([drawn] if drawn >= 0 else [])`**。`hand` 已排序且已去掉刚摸的 `drawn`；
   `drawn=-1` 时 `hand` 就是全部手牌（庄家起手 14 张、碰后 11/8/…、已胡/窗口/定缺/换三张）。
   `me.suit_counts`、`me.residue`、`me.hand_count`、`players[0].hand_count` 都按**含 drawn 的完整手牌**算。
4. **`kongs` 是「可杠选项列表」，不是动作名列表**：`actions` 里 `kong_an`/`kong_add` 各只出现一次，
   具体牌在 `kongs: [{kind, tile}]`（可多选；`kong_an` 升序在前、`kong_add` 按副露顺序在后）。
   点选后发 `act("kong_an", tile=<kongs[].tile>)` / `act("kong_add", tile=…)`。**永远只发 `kongs[]` 里的
   `{kind,tile}`**——core 对传错的 tile 不做校验（§14.1，会负计数/静默多收杠分）。
   `kongs[].tile` 可能是刚摸的 `drawn`（暗杠：hand 数组里只有 3 张 + drawn 1 张 = 4 张）。
5. **响应窗口动作**：`win` / `pung` / `kong_direct` / `pass` 都不带参数（`tile/suit/tiles` 被忽略）。
   `window = {tile, from, left}`：`tile` 是那张弃牌 id，`from` 是打牌者座位，`left` 是剩余秒数快照（8→0）。
   此时 `turn == from`（打牌者），不是「轮到你」。`kong_direct` 只会在窗口里出现（杠别人打出的牌）。
6. **已胡后**：`ai_only=true` 且 `settled=false` 时 `actions=[]`、**没有 `settle` 字段**；以约 200ms 节奏
   循环 `ai_step()`（每次推进到下一个可见动作或直接结算），直到 `settled=true`。`auto_step()` 在
   `ai_only` 期间是 no-op；`next_round()` 在 `settled=false` 时抛 `ValueError: 本局还没结束`。
7. **终局回看只靠 `settle.rows` + `settle.wins`**：每个已胡者的**胡的那一张实体牌**不在 `rows[].hand` 里
   （自摸/点炮/抢杠胡都一样；同 id 的其它副本仍可能在 `hand` 里，例如自摸时手里原有三张 8筒、胡第四张），
   要按 seat 从 `wins[].tile` 取一张单独金框追加；非胡者 `rows[].hand` 就是全部手牌；`rows[].melds` 是副露（碰 3 / 杠 4）。核对公式：
   `hand_len + meld_tiles + (won ? 1 : 0) == (won ? 14 : 13) + kong_count`（每杠多 1 张实体牌）。8 个
   settled 样例全部通过，见 [`traces/settlement_checks.json`]。
8. **结算明细只信 `settle.ledger`**：逐笔 `{from, to, points, kind, reason}`，`points>0` 且 from=付款方、
   to=收款方；按座位「收 − 付」汇总恒等于 `settle.delta[seat]`，零和。`kind` 共 6 类实际出现：
   `kong` / `kong_transfer` / `win` / `pig` / `call` / `kong_refund`（`fault` 仅在规则函数，正常对局不可达）。
   `rows[].desc` 只是摘要，不要拿它算分。
9. **`settle` 只在 `over` 后出现**；`settled == over`（在 bridge 返回中恒同真同假），`phase="settled"`，
   `ai_only=false`。`next_round()` 后旧局 `settle` 消失；bridge 不保留历史局。要跨局回看/战绩详情，
   iOS 自己把每局 settled 的 state（或 `settle`）存进沙盒。
10. **`next_round()`** 要求 `settled=true`；轮庄：一炮多响→点炮者；否则最先胡牌者（`wins[0].seat`）；
    无胡→原庄连庄。`round+1`，`totals`/`players[].score` 保留，`settle.delta` 只是本局。
    流局时 `settle.liuju=true`（牌墙摸完且胡牌数 < 3；有 0/1/2 家胡都算），仍可能带 `wins`。
11. **存档含全部隐藏信息**（四家手牌、牌墙、AI rng_state、events、绝对路径）。`save_session()` 的 JSON
    字符串只进 App 沙盒；恢复后 `state()` 的 `actions/ai_only/settled/settle` 都由恢复后的 Game 重新计算且
    与存档前逐字段相等；窗口按 `window_remaining` 续走。**raw 里的 `data_dir/profile_path` 是旧绝对路径**，
    `Table.from_state(raw, data_dir=new)` 不会重绑 `profile_path`；iOS 恢复时应在受信侧改写这两个字段（§11.4）。
12. **回归/截图不要用 `auto_step` 生成**：托管代理 `_auto_agent` 用未播种 rng 采风格参数，同一 seed
    多次运行结局可能不同（实测 seed 3/4/7/15/191；§14.2）。本仓库样例的「人」由脚本内确定性策略代打；
    AI 对手（level=normal）本身确定。若产品需要「托管结果可复现」，属于 core/bridge 待修项。

---

## 1. 入口、确定性与 `data_dir`

### 1.1 两种调用方式

```python
from mjpilot.bridge import Table

t = Table(data_dir, level='normal', seed=143, exchange_three=False)   # 推荐：对象接口
st = json.loads(t.state())            # 首次 create_table 等价状态
st = json.loads(t.act('discard', tile=9))
st = json.loads(t.ai_step())          # 仅 ai_only 有意义
st = json.loads(t.next_round())       # 仅 settled 后
raw = t.save_state()                  # dict；模块级 save_session() 返回等价 JSON 字符串

from mjpilot import bridge            # 模块级（进程内单例 _TABLE）
bridge.create_table(data_dir, 'normal', 143, False)
bridge.act('miss', suit=1)
bridge.save_session(); bridge.load_session(raw_json); bridge.next_round()
```

- 两种方式状态机完全一致；**不要混用**：`Table(...)` 不会改模块级 `_TABLE`，只有 `create_table/new_session/load_session`
  会替换 `_TABLE`。模块级全部调用在 `_TABLE is None` 时抛 `ValueError: 还没有开局`。
- `Table` 方法：`state() act(kind, tile=-1, suit=-1, tiles='') auto_step() ai_step() next_round() save_state()`；
  类方法 `Table.from_state(data, data_dir=None)`。
- 模块级函数：`create_table(data_dir, level='normal', seed=-1, exchange_three=False)`、`act(kind, tile=-1, suit=-1, tiles='')`、
  `auto_step()`、`ai_step()`、`next_round()`、`state()`、`new_session(data_dir, level='normal', exchange_three=False)`、
  `save_session()`、`load_session(raw)`、`version()`。
- README 里 `bridge.create_table(...)` 的 `seed=-1` 表示随机；`Table(..., seed=None)` 也是随机。`new_session` 无 seed 参数（随机开新桌、重抽对手、清累计分）。
- `load_session(raw)` 只接受 raw（str 或 dict），**没有** `data_dir` 参数（实测传 `data_dir=` 抛 `TypeError`）；重绑路径见 §11.4。

### 1.2 `create_table` / `Table` 参数与确定性

| 参数 | 取值 | 实测行为 |
|---|---|---|
| `data_dir` | 字符串绝对路径 | 用于 `ai_profiles.json`（档案池）。**不要求预先存在**：`ensure_profiles` → `save_profiles` 会 `os.makedirs` 递归创建（实测不存在嵌套目录被自动创建并写入 12 人池）。但 `None` 直接 `TypeError`；`''` 会写到进程 cwd（实测在交接包根生成了 `ai_profiles.json`，已清理；iOS 绝不能传空串）；不可写路径不抛错，档案只在内存，战绩不落盘；若路径是普通文件，同样静默退化为内存档案。**iOS 建议：启动时用 `FileManager` 建好 `Application Support/mjpilot/` 并把绝对路径传给 `Table`/`create_table`。** |
| `level` | `'easy'`/`'normal'`/`'hard'` | 只影响 AI 档位与预算；其他值被静默改为 `'normal'`（`Table.__init__`）。样例全用 `normal`。 |
| `seed` | 整数；`-1`/`None` 随机 | `seed_base = int(seed)`（≥0）；每局 `Game(seed=(seed_base + round_no - 1) & 0xFFFFFFFF)`。**同 seed + 同 data_dir 初始池 + 同 level** → `create_table` 返回逐字节相同（实测 fresh 临时目录 seed=42 两次 `state()` 完全相等；同一 data_dir 重开也可复现，战绩统计不参与抽人/决策）。`seed=0` 合法。`seed>=2**32` 只在 `Game` 处回绕，抽对手仍用原值。 |
| `exchange_three` | bool | `bool(exchange_three)`；字符串 `'false'` 会被当真值——iOS 必须传布尔。 |

**确定性来源**：`Game` 用 `random.Random(seed)` 洗牌/发牌；三家 AI 是从 12 人默认档案池里按
`random.Random(seed_base*7+13).sample` 抽的 `Profile`，`make_agent()` 用 `random.Random(profile.seed)`；
`normal` 档决策不再消耗 rng（只有 `easy` 的 10% 扰动用 `agent.rng`）。因此「同 seed + 同一串人工动作 + 同 level」
完全可复现——本仓库 21 个样例即由此生成，`--check` 逐 JSON 对比为 0 差异。
**唯一例外**是 `auto_step` 托管代理（§14.2）。

**对手/档案**：`data_dir/ai_profiles.json` 不足 12 人时自动补齐默认池：
`p01..p12`，昵称 `老李/小陈/阿强/王婶/大刘/二娃/张姐/老周/小马/何叔/三妹/幺鸡`，风格轮换
（rational/efficiency/steady），默认档位轮换（normal/normal/hard/normal/easy），但 `Table` 会把本桌 `level`
覆盖到每个对手（`replace(prof, level=self.level)`）。**注意 `seed` 抽的是档案 id/昵称，不是「固定对手」**；
同一 data_dir 的 `ai_profiles.json` 若被外部改过（人数/顺序变化），抽到的人会不同。结算后 `record_result`
回写 `games/wins/score` 并重写整池；不影响后续抽人（抽的是池列表顺序）。
昵称可直接显示在 `players[].nick`（0 号固定 `'你'`）；重名时追加 `2/3` 后缀（`幺鸡2`）。

**一桌多局**：`Table` 的 `round_no` 从 1 开始；`next_round()` 不重新选对手、不重置 `totals`，`seed_base` 不变；
`create_table`/`new_session` 新建 `Table`（round 从 1、totals 清零、重抽对手；`new_session` 随机 seed）。
`save_state` 会保存 `seed_base`、`round_no`、`dealer`、`next_dealer`、`totals`、`agents`（含 rng state）等。

### 1.3 时序/线程

bridge 是纯同步、无内部线程/定时器；`clock` 只用于 `window_deadline`。所有调用应串行（Android 用单线程
executor）。iOS 建议：一个串行队列/actor 持有 Python 侧 `Table`（或模块级 `_TABLE`），主线程只消费 state JSON；
不要在 `state()`/`act()` 并发调用（会交错读写 `_TABLE`）。耗时：`create_table` <1ms；单次 `act`/`auto_step`
通常是 AI 连打 0–3 家，实测整局 16–49 次调用 <300ms（normal 档）；对局内不要在主线程做阻塞式长循环。

---

## 2. `state` 顶层契约（`_state()`，[`session.py`](../../mjpilot/bridge/session.py) 257–400 行）

每次成功返回都是 `ok=true` 的 JSON 对象：**非终局固定 24 个键，`over` 时追加 `settle`（25 个键）**，
没有可选/缺省键（`window`/`kongs`/`settle` 用 `null`/`[]`/省略表示空）。失败不是 `{ok:false}`，而是抛异常（§12）。

| 字段 | 类型 | 语义 / 实测注意点 |
|---|---|---|
| `ok` | bool | 成功恒 `true`。错误走异常，无 `ok:false`。 |
| `contract_version` / `core_version` / `version` | str | `"mobile-view/v1"` / `"0.7.0"` / `"0.7.0"`。 |
| `round` | int | 本桌第几局，从 1 起；`next_round` +1；新建桌重置 1。 |
| `dealer` | int | **本局**庄家座位（0–3）。`next_round` 后变为新庄；`settle.next_dealer` 是下一局庄家。 |
| `wall_left` | int | 牌墙剩余张数。起手 108−53=55；普通摸从牌墙头 `pop(0)`，杠后补牌从牌墙尾 `pop()`。牌墙摸完当次/下一次动作结算。 |
| `phase` | str | 实测仅：`exchange`、`miss`、`play`、`window`、`settled`（`deal`/`over` 不会出现在返回里：`deal` 在构造内完成；`over` 后 `_settle` 把 phase 置 `settled`）。`phase=="window"` 不等于你要响应（§7.6）。 |
| `turn` | int | 行牌指针：自己回合=0；`window` 时=打牌者(`window.from`)；`miss` 时=庄家；`exchange` 时=庄家；`ai_only` 时通常指向刚摸牌的 AI；`settled` 时保留最后一次值。**动作归属只看 `actions`/`window`，不要用 `turn` 判断。** |
| `over` | bool | 对局结束（3 家胡 或 牌墙耗尽）。实测恒与 `settled` 同值。 |
| `settled` | bool | 已结算。`over` 后为 true；`next_round` 前一直 true。 |
| `ai_only` | bool | `(not settled) and players[0].won and (not over)`：你已胡但本局未结束，需要 `ai_step` 逐拍播放。其余情况 false。**与 `settled` 互斥**。 |
| `totals` | int[4] | 本桌累计分（下标=座位）。每局 `_settle` 时 `totals[seat] += delta[seat]`；`create_table` 为 `[0,0,0,0]`；`next_round` 保留；`players[].score` 是它的镜像。 |
| `players` | object[4] | 按座位 0..3 固定顺序。字段见 §2.1。 |
| `me` | object | 你（座位 0）的摘要：`seat, nick, hand_count, missing, residue, melds[], suit_counts[3]`。`hand_count` 含 `drawn`；`residue` 定缺前为 0、定缺后=完整手牌中缺门张数；`suit_counts`=[条,筒,万] 按完整手牌（含 drawn）统计（定缺前也有值，可用于推荐缺门）。`melds` 同 `players[0].melds`。 |
| `hand` | int[] | 你的手牌 id，升序（条→筒→万、点数升序）；`drawn>=0` 时**已去掉一张 drawn**；`drawn=-1` 时即完整手牌。可能含重复，且可能与 `drawn` 同 id（手里原有同牌）；删/选牌按下标或 `lastIndex` 处理。 |
| `drawn` | int | 刚摸到的单牌 id；`-1` = 没有单独分离的摸牌。**何时 ≥0**：仅当 `not over && turn==0 && g.drawn is not None && 'discard' in actions`。即普通自己回合摸牌后、杠后补牌后（`hand` 去掉它）；**庄家起手 14 张直接打 / 碰后出牌 / 定缺 / 换三张 / 响应窗口 / 已胡 / 结算 / AI 回合都是 -1**。drawn 可能与 `kongs[]` 同 tile（暗杠用 3 张 hand + drawn）。 |
| `actions` | str[] | **你（座位 0）当前合法动作**；AI 待办/已胡/已结算时为空数组。顺序固定：`exchange`；`miss`；`window`=`[win?][pung?][kong_direct?]`+`pass`；`play`=`discard`+`[kong_an?]`+`[kong_add?]`+`[win?]`。全量取值：`exchange, miss, discard, kong_an, kong_add, win, pung, kong_direct, pass`。 |
| `window` | object\|null | 仅当 `phase=="window"` 且 `actions` 非空时给 `{tile, from, left}`；否则 `null`。**UI 浮层条件：`window != null`**。 |
| `kongs` | object[] | 仅当 `actions` 包含 `kong_an` 或 `kong_add` 时非空：`[{kind:"kong_an"|"kong_add", tile:int}]`；否则 `[]`。语义见 §6.4。 |
| `river` | int[4][] | 已打出且**仍留在牌河里**的牌 id，按座位分列（顺出牌先后）。被碰/杠/胡取走的牌不在 `river` 里；对应的牌河位置会被标记（`river_rows` 不暴露）。 |
| `last_discard` | object\|null | `{seat, tile}`：**最近一条仍在牌河里的弃牌**。由 `river_rows` 反向扫描最后一行最后一格：若该格已被碰/杠/胡取走（tag 非空）→ `null`。因此：开局/换三张/定缺后 `null`；别人刚打出一张且未被取走时=那张；碰后/杠后尚未再出牌时 `null`；点炮/抢杠胡/海底炮等最新弃牌被胡走时 `null`；自摸/流局结束时可能仍指向更早一张未取走的弃牌（如 `settled_selfdraw.last_discard={seat:3,tile:17}`）。**不要用它判断「谁刚摸了牌」；用它高亮牌河最后一张。** |
| `message` | str | 最近一条事件文案（`messages[-1]`）。初始 `'第 N 局开始'`；你摸牌 `'你摸到 X'`；你出牌 `'你 打出 X'`；碰 `'你 碰 X'`；杠 `'你 暗杠/贴杠 X'`；胡 `'你 胡 X 点炮/自摸 types'`；AI 动作 `'昵称 打出/碰/杠/胡 …'`；`'杠上炮：杠分转移'`；`'换三张完成，进入定缺'`；结算时 `'本局结束'` 先入队，随后最后一条可能是最后胡牌/出牌文案（如 A143 终局 `message='老李 胡 7筒 点炮 平胡 海底炮'`，`messages` 里 `'本局结束'` 在其前）。**AI 连打时 `message` 只保留最后一条**（如抢杠胡后又被「你摸到 6筒」覆盖，见 `traces/rob_kong_visibility.json`）。 |
| `messages` | str[] | 最近 6 条文案（`_msgs` 内部保留最近 12，`messages` 截最近 6）。用于滚动播报/toast；不是完整事件日志（完整 events 只在存档 `game.events` 里）。 |
| `settle` | object | **仅 `over` 时存在**（25 键），见 §9。`ai_only`/进行中/`next_round` 后都没有。 |

### 2.1 `players[]` / `me` / 副露

`players[i]` = `{seat, nick, hand_count, missing, won, win_tile, win_from, melds[], score}`：

- `hand_count`：`sum(hand)`，**含刚摸到的牌**。自己回合：你的 `players[0].hand_count == len(hand)+(drawn>=0)`；其他人
  在轮到自己摸牌/补牌后是 `14-3f`，出牌后 `13-3f`；`ai_only`/多响后刚摸牌的 AI 也会是 `14-3f`（例：`ai_only.json`
  `hand_count=[13,8,7,10]`，小马刚摸牌 8 张；`multi_ron_visibility` 里点炮的幺鸡 `turn=2, hand_count=11`）。
  已胡者胡牌张不算在 `hand_count` 里（自摸移出/点炮未入），恒为 `13-3f`。终局 `rows[].hand_count == len(rows[].hand)`。
- `missing`：定缺前 `-1`；定缺后 `0/1/2`（0=条、1=筒、2=万）。AI 的缺门在**你发出 `miss` 的那次调用里**全部补齐
  （`discard_turn_opening.missing=[1,1,2,2]`）；换三张/定缺初始全 `-1`；`next_round` 初始全 `-1`。
- `won` / `win_tile` / `win_from`：已胡标记、胡的那张牌 id、放炮/被抢杠座位；自摸 `win_from=-1`；未胡 `won=false, win_tile=-1, win_from=-1`。
  一炮多响时多个 `won=true` 且 `win_from`、`win_tile` 相同（`multi_ron_visibility`：你与阿强 `win_tile=16, win_from=2`）。
  抢杠胡时 `win_from`=开杠者（`rob_kong_visibility`：大刘 `win_tile=11, win_from=1`），`win_tile` 是那张杠牌。
- `melds[]`：`{kind, kind_cn, tile, from}`。`kind`：`pung`(碰,3张)、`kong_direct`(直杠/点杠,4张，来自弃牌)、`kong_add`(贴杠/补杠,4张，碰升级)、`kong_an`(暗杠,4张)。`kind_cn`：`碰/杠/贴杠/暗杠`。`tile`=该组牌 id；`from`：`pung`/`kong_direct`=被取牌的座位；`kong_add` 保留原碰的 `from`；**`kong_an` 的 `from`=自己座位（0）**（实测 `settle_detail.rows[0].melds=[{kind:"kong_an",tile:16,from:0}]`；D95 页面同）。不要用 `from==-1` 判断暗杠。
- `score`：`totals[seat]` 镜像（进行中=上一局结算后的累计；本局未结算时不包含本局）。
- `me` 额外有两个不在 `players[]` 的字段：`residue`（缺门在手张数，含 drawn；定缺前 0）、`suit_counts`（完整手牌三花色张数）。

**牌 id**：`0..8`=1–9 条，`9..17`=1–9 筒，`18..26`=1–9 万；`suit = id // 9`（0=条/1=筒/2=万），`rank = id % 9 + 1`；
显示名 = `f"{rank}{'条筒万'[suit]}"`。例：`1`=2条、`7`=8条、`10`=2筒、`16`=8筒、`23`=6万。

---

## 3. 阶段矩阵（一眼查表）

| 场景 | `phase` | `turn` | `actions` | `window` | `kongs` | `drawn` | 样例 |
|---|---|---|---|---|---|---|---|
| 换三张初始（exchange_three=true） | `exchange` | 庄家 | `["exchange"]` | null | [] | -1 | `exchange_open` |
| 定缺（换三张关闭的开局 / 换完 / next_round 后） | `miss` | 庄家（可能≠0） | `["miss"]` | null | [] | -1 | `initial_miss`、`exchange_done_miss`、`next_round` |
| 自己回合（摸牌后 / 起手 / 碰后） | `play` | 0 | `["discard"]` + 可选 `kong_an`/`kong_add`/`win` | null | 有杠选项时非空 | ≥0 或 -1 | `discard_turn`、`discard_turn_opening`、`kongs_multi_an`、`kongs_kong_add` |
| 响应窗口（你有权响应） | `window` | 打牌者 `from` | `win`/`pung`/`kong_direct` 子集 + `pass` | `{tile,from,left}` | [] | -1 | `window`、`window_timeout` |
| AI 之间待响应（你没份） | `window` | 打牌者 | `[]` | **null** | [] | -1 | `traces/ai_only_phase_window.json`、`ai_only_hujia` step5 |
| 你已胡、未结束 | `play`（偶尔 `window`） | AI | `[]` | null | [] | -1 | `ai_only`、`ai_only_hujia` |
| 终局（3 胡 / 流局） | `settled` | 最后一次值 | `[]` | null | [] | -1 | `settled_*`、`round2_settled` |
| `next_round` 后新局 | 同开局（`miss`/`exchange`） | 新庄 | `["miss"]`/`["exchange"]` | null | [] | -1 | `next_round` |

`over == settled`、`ai_only = !settled && players[0].won && !over`；`settle` 仅当 `over`。`phase=="settled"` 时 `actions=[]`、`window=null`、`kongs=[]`、`drawn=-1`。

---

## 4. 定缺 `miss`

- **触发**：`exchange_three=False` 时 `create_table` 直接是 `phase="miss"`（`initial_miss.json`）；换三张完成后自动进入 `miss`
  （`exchange_done_miss.json`）；`next_round` 后若关闭换三张也是 `miss`（`next_round.json`）。
- **初始形态**（`initial_miss.json`，seed=143）：
  ```json
  {"round":1,"dealer":0,"wall_left":55,"phase":"miss","turn":0,"over":false,"settled":false,"ai_only":false,
   "totals":[0,0,0,0],"hand":[0,1,3,5,7,8,9,10,13,19,19,23,23,25],"drawn":-1,
   "actions":["miss"],"window":null,"kongs":[],"last_discard":null,
   "message":"第 1 局开始","messages":["第 1 局开始"]}
  ```
  `players[].missing` 全 `-1`，`me.missing=-1`、`residue=0`、`suit_counts=[6,3,5]`、`hand_count=14`；AI 三家 `hand_count=13`。
- **合法动作**：`act("miss", suit=0|1|2)`（0=条、1=筒、2=万）。`suit` 必须是 int；`suit=None/-1/3` → `Err(E_BAD_SUIT)`；
  `suit="条"` 经 bridge 的 `int(suit)` → `ValueError`（core 的 `_do_miss` 支持字符串别名，但 bridge 层先 int 化了，iOS 只传 0/1/2）。
  `tile`/`tiles` 对 miss 无意义（被忽略）。
- **效果**：设置你的 `missing`；若四家都已定缺，`phase="play"`、`turn=dealer`，AI 连续定缺并让庄家开始行牌；返回的状态可能直接轮到
  你出牌（首局庄家=你 → `actions=["discard"]`、`drawn=-1`、`hand=14`：`discard_turn_opening.json`），也可能先出现响应窗口
  （如果你是闲家/别人打出你可碰胡的牌）。实测：`initial_miss` → `act("miss", suit=1)` 后返回 `discard_turn_opening`
  （`missing=[1,1,2,2]`，AI 各自选了最少的一门；`me.residue` 变为 3）。
- **next_round 后的定缺**（`next_round.json`，seed=3 第 2 局）：`round=2, dealer=1, turn=1, actions=["miss"]`，你 13 张、AI 庄家 14 张、
  `missing` 全 `-1`。**此时 `turn=1` 但你必须先发 `miss`**：定缺阶段 `actions(seat)` 只看「该家 missing 是否 None」，与 `turn` 无关。
- **UI 规则**：`phase=="miss" && actions` 含 `"miss"` 时弹定缺面板（可推荐 `me.suit_counts` 最少的一门，但**必须让玩家自己点**；桥不会校验
  「是否最少」——`missing` 可以是任意 0/1/2）。AI 的 `missing` 在玩家定缺前不可见（全 -1），不要提前显示。
- **错误动作**：`act("discard"|"win"|"pass")` 在 miss 阶段 → `ValueError: 当前不能做「…」；可做：['miss']`；状态不变。
- **边界**：`missing` 允许保留缺门牌（不会自动打出）；终局是花猪的判定依据（`residue>0`）。`me.suit_counts` 包含 `drawn`；换三张/定缺阶段 `drawn=-1`。

---

## 5. 换三张 `exchange`（`exchange_three=True`）

### 5.1 初始状态

- `create_table(..., exchange_three=True)` 返回 `phase="exchange"`、`actions=["exchange"]`、`window=null`、`kongs=[]`、`drawn=-1`、
  `missing` 全 `-1`、`wall_left=55`、`message="第 N 局开始"`。例（`exchange_open.json`，seed=7，第 1 局庄家=你）：
  `hand=[1,2,4,7,10,12,13,20,20,23,24,25,25,26]`（14 张），`me.suit_counts=[4,3,7]`，`players[].hand_count=[14,13,13,13]`。
- **手牌张数随庄家**：第 1 局庄家固定=你 → 14 张；`next_round` 后若换三张仍开启，新庄可能是 AI，此时你只有 **13 张**
  （实测 seed=7 第 2 局：`round=2, dealer=1, phase="exchange", actions=["exchange"], hand_len=13, drawn=-1`），
  `players[dealer].hand_count=14`。**不要假设换三张时你手里一定有 14 张，也不要用固定下标/固定张数校验。**
- **AI 尚未选牌**：`_advance` 在 `phase="exchange"` 时首先遇到座位 0（你）有 `exchange` 动作就停；你 `act("exchange")` 后，
  bridge 才在同一个调用里让 1/2/3 号 AI 依次选牌，四家全选完后一次性结算交换。UI 不需要轮询 AI 的换牌选择（也没暴露）。
- 换三张在**定缺之前**；关闭时直接进入 `miss`。

### 5.2 合法动作与参数：`act("exchange", tiles=...)`

- `tiles` 必须是**恰好 3 张牌 id**，三张必须**同一花色**（`tile // 9` 相同；不是看 rank）。允许重复（如 `"10,10,12"`），
  但每张的份数不能超过手里数量。顺序无关（按张数扣减）。**不要求三张连续/同点数，也不校验「是否最少的一门」。**
- 格式：推荐 CSV 字符串 `"10,12,13"`。实测 `Table.act("exchange", tiles=...)` 还接受：
  带空格的 `"10, 12, 13"`、中文逗号 `"10，12，13"`、Python `list`/`tuple` `[10,12,13]`（`_parse_tiles` 统一处理）。
  `tile`、`suit` 参数对 exchange 无意义（忽略）。模块级 `bridge.act("exchange", tiles="10,12,13")` 同。
- 三张都是 `tile//9=0` 的条牌 / `=1` 筒 / `=2` 万；`0..26` 之外的 id 报 `E_BAD_TILE`。**花色判定只由牌 id 决定**，与 `me.missing` 无关
  （此时还没定缺）。
- 合法样例：`exchange_open.json` 的 `hand` 里 筒只有 `10,12,13` 三张 → `act("exchange", tiles="10,12,13")`（`tiles` 必须是这 3 张；
  换成 `"20,23,24"` 也可，同属万）。脚本策略选「张数 ≥3 且最少的一门」→ 筒 `10,12,13`。

### 5.3 交换规则与结果

- 规则（`core/state.py::_resolve_exchange`）：四家都选定后同时交付：先各自扣掉 3 张，再按 `seat → (seat+1) % 4` 交给**下家**
  （东→南→西→北→东，与摸牌方向一致）：你（0）的牌给小马/座位 1，你收到上家/座位 3 的牌。花色必须与所换一致（同花换同花）。
- 你 `act("exchange")` 的返回就是「四家选完并交换完」的状态（`exchange_done_miss.json`）：
  `phase="miss"`, `actions=["miss"]`, `drawn=-1`, `hand` 仍 14 张（或闲家 13 张），`missing` 仍全 `-1`，
  `message="换三张完成，进入定缺"`，`messages=["第 1 局开始","换三张完成，进入定缺"]`，`last_discard=null`，`river` 全空。
  seed=7 实际：换出 `[10,12,13]`（筒），收到 `[1,3,6]`（条，来自座位 3 小陈）；
  `hand=[1,1,2,3,4,6,7,20,20,23,24,25,25,26]`，`me.suit_counts=[7,0,7]`（整门筒换空）。
- 交换完成后**还需定缺**：`act("miss", suit=…)` 才进 `play`。换到的牌会影响你的缺门选择（`me.suit_counts`/`hand` 已是新牌）。
- 换三张开局没有窗口/出牌/碰杠；`ai_only`、`window`、`kongs` 均不出现。
- `next_round` 保留 `exchange_three` 设置：seed=7 第 2 局又是 `phase="exchange"`（见 §5.1）；关闭时每局直接 `miss`。

### 5.4 错误动作（实测，全部保持 state 不变）

| 调用 | 结果 |
|---|---|
| `act("exchange", tiles="0,1,2")`（示例里 0 条不在手） | `Err(E_BAD_TILE)`：`1条 张数不足`（先做同花色校验，全条后再按张数） |
| `tiles` 含混花色（如手里 1 张条 + 2 张筒） | `Err(E_BAD_EXCHANGE)`：`换三张的三张牌必须同一花色` |
| 2 张 / 4 张 / `""` / `None` | `Err(E_BAD_EXCHANGE)`：`换三张必须恰好选择 3 张牌` |
| `"0,0,99"` / 负数 / 非 int 列表项 | `Err(E_BAD_TILE)`：`99 不是合法牌` 等 |
| 某张牌手里不够（含重复超量） | `Err(E_BAD_TILE)`：`{牌名} 张数不足` |
| `"abc"` / `"1,2,x"` | `ValueError: invalid literal for int() with base 10: 'abc'`（`_parse_tiles` 直接 int） |
| `act("discard", …)` / `act("miss", …)` 在 exchange 阶段 | `ValueError: 当前不能做「discard」；可做：['exchange']` |
| 已换完再 `act("exchange", …)` | `ValueError: 当前不能做「exchange」；可做：['miss']` |
| 换三张关闭时 `act("exchange", …)` | `ValueError: 当前不能做「exchange」；可做：['discard']`（或窗口动作） |

> UI：选满 3 张同花才允许点「确定」；不同花色/数量不足在本地就拦住（桥也会拒绝）。推荐从 `hand` 选牌：`exchange` 阶段
> `drawn=-1`，全部牌都在 `hand`；不要按 `drawn` 逻辑删牌。

---

## 6. 自己回合（`phase="play"` 且 `actions` 含 `discard`/`kong_*`/`win`）

### 6.1 手牌构成（最容易错的地方）

- **完整手牌（14-3f 或 13-3f 等） = `hand` + `[drawn]`（若 `drawn>=0`）**；`hand` 固定升序且不含刚摸的 `drawn`。
- `drawn>=0` 的四种场景：① 普通摸牌后（`discard_turn.json`：`drawn=12`，`hand` 13 张）；② 杠后补牌（`after_kong_add.json`：`drawn=15`，
  `hand` 7 张，`melds` 已有 `kong_add`）；③ 暗杠补牌（同）；④ 摸到第 4 张后 `kongs` 里出现 `kong_an`，`kongs[].tile` 可能等于 `drawn`
  （`kongs_multi_an.json`：`drawn=16`，`hand=[10,10,10,10,16,16,16,18,18,19,19,24,24]`，`kongs=[{kong_an,10},{kong_an,16}]`）。
- `drawn=-1` 的常见场景：**庄家起手/天胡**（`discard_turn_opening.json`：`hand` 14 张、`actions=["discard"]`；若起手可胡，`actions` 含 `win`，
  仍 `drawn=-1`）；**碰后出牌**（`hand` 少 3 张、`drawn=-1`，`actions=["discard"]`；例 B11 碰后 `hand=11`；再碰 `hand=8`）；**响应窗口**；
  **定缺/换三张**；**已胡/`ai_only`**；**结算**；**AI 回合**。
- `me.suit_counts` / `me.residue` / `hand_count` 都以完整手牌计：`discard_turn.json` 中 `me.suit_counts=[6,3,5]`、`hand` 13 张 + `drawn=12`(4筒)
  → 筒 3 张含 drawn；`me.residue=3`（缺筒，完整手牌里 3 张筒）。`players[0].hand_count=14`，`len(hand)=13`。UI 显示「14 张」要用
  `me.hand_count` 或 `len(hand)+(drawn>=0)`；手牌槽位用 `hand` 各一张 + 右侧 `drawn` 单独一张（留缝/高亮）。
- **摸牌/补牌后的 `message`**：普通摸牌 `你摸到 X`；杠后补牌也只是一条 `你摸到 X`（`after_kong_add.messages` 为
  `[..., 你摸到 8条, 你 贴杠 8条, 你摸到 7筒]`）。**没有 `kong_draw` 字段**：补牌只能从「上一步是 kong_*」或 `melds` 变化推断
  （补牌来自牌墙尾，可能立刻自摸「杠上开花」；例 A3 第 2 局小马杠上开花）。

### 6.2 `actions` 何时含什么（`core/state.py::_self_options`）

仅当 `phase=="play" && turn==0 && 未胡 && 未结束` 时计算，顺序固定：

1. `"discard"`：始终有（只要不是空手无副露的异常态）。
2. `"kong_an"`：手里某牌**完整手牌**有 4 张且**不是缺门**（`tile//9 != missing`）。`actions` 只出现一次。
3. `"kong_add"`：已有 `pung` 副露，完整手牌里有该牌 ≥1 张且非缺门。`actions` 只出现一次。
4. 若 `wall_left == 0`：**移除** `kong_an`/`kong_add`（牌墙没牌不能杠/补牌；暗杠在最后一张摸完后不可用）。
5. `"win"`：仅当「刚摸进一张（`drawn is not None`）」或「庄家起手 14 张未摸且无牌河无副露」时，用 `analyze_hu(完整手牌, melds, missing)` 判定可胡；
   **碰后/杠后没有补牌机会时不能直接胡**。自摸胡时 `actions` 形如 `["discard","win"]`（`kongs_multi_an` 还带 `kong_an`）。
   注意 `win` 在 `actions` 里的位置在最后；`win` 与 `kong_*` 可同时存在，由玩家选。

**`kong_*` 只在自家回合出现**（别人打出的牌可杠时是响应窗口的 `kong_direct`，不在 `kongs`/`actions` 的自家回合里）。
`kongs` 只在 `actions` 含 `kong_an` 或 `kong_add` 时非空；其他时候恒 `[]`（包括窗口、已胡、结算）。

### 6.3 动作参数

| 动作 | 参数 | 实测/说明 |
|---|---|---|
| `discard` | `tile=<完整手牌中有的牌 id>` | 必须 `0<=tile<27` 且完整手牌里有；`tile=-1`/缺省/`>=27` → `ValueError: bad tile`（bridge 先拦）；不在手里 → `Err(E_BAD_TILE): {牌名} 不在手里`。**可打 `drawn` 那张，也可打 `hand` 里任意一张**；`tile` 同 id 有多张时打出一张即可（`hand` 排序，不区分是哪张副本）。`tile` 不允许用列表/`index`（bridge 只接 `tile`；core 的 `index` 别名 bridge 未暴露）。 |
| `kong_an` | `tile=<kongs[] 里某条 kong_an 的 tile>`；省略/`-1` → core 自动选**最小 id 的可暗杠牌** | 必须来自 `kongs[]`（见 §14.1 不校验）。成功后：扣 4 张、`melds` 追加 `{kind:"kong_an", tile, from:0}`、收暗杠分（2 分/家，向除自己外未胡的座位）、从**牌墙尾**补 1 张（`drawn`=补牌，`turn=0`），再打一张；可能立刻自摸（杠上开花）。`actions` 仍保留其他可选杠。实测 A95 `kongs=[{kong_an,10},{kong_an,16}]`：传 `tile=16` 后 `melds` 增 `kong_an 16`、补到 `drawn=17`、`kongs` 只剩 `[{kong_an,10}]`、`actions=["discard","kong_an"]`（还能继续杠 10）。 |
| `kong_add` | `tile=<kongs[] 里某条 kong_add 的 tile>`；省略/`-1` → core 自动选第一个满足的 pung | 必须来自 `kongs[]`。成功后：`pung`→`kong_add`（保留原 `from`）、扣 1 张、收贴杠分（1 分/家，向除自己外未胡的座位）、从牌墙尾补 1 张，再打一张。**可能被抢杠胡**：若有人可胡这张，杠不成立、meld 保持 `pung`、不计杠分；抢杠者按点炮胡（`types` 含 `抢杠胡`），`win_from`=开杠者；详见 §9.5/`rob_kong_visibility`。 |
| `win` | 无参数（`tile/suit/tiles` 忽略） | 自家回合 = 自摸；响应窗口 = 点炮/抢杠胡。`win` 不在 `actions` 时 → `ValueError: 当前不能做「win」`。 |

> **暗杠/贴杠都是「先杠后补再打」**：`act("kong_*")` 返回的状态已是补牌后、仍轮到你打牌（`actions` 通常 `["discard", …]`、`drawn=补牌`）。
> 不会返回「杠完等补牌」的中间态；也没有单独的 `kong_draw` 字段。若补牌后可胡，`actions` 含 `win`。
> 杠分发生时点：`_kong_score` 在杠成立时立刻记入 `kong_log`，但分数只在终局 `settle` 结算（`settle.ledger` 的 `kong` 行）；进行中 `totals` 不变。

### 6.4 `kongs` 多选结构（实测）

```json
// kongs_multi_an.json（seed=95）：两个暗杠候选；16 正是刚摸到的 drawn
"actions": ["discard", "kong_an", "win"],
"kongs": [{"kind": "kong_an", "tile": 10}, {"kind": "kong_an", "tile": 16}],
"drawn": 16, "hand": [10,10,10,10,16,16,16,18,18,19,19,24,24]
```

```json
// kongs_kong_add.json（seed=11）：补杠候选；已碰 8条，刚摸到第 4 张 8条
"actions": ["discard", "kong_add"],
"kongs": [{"kind": "kong_add", "tile": 7}],
"drawn": 7, "hand": [2,9,14,14,17,17,17],
"me": {"melds": [{"kind":"pung","kind_cn":"碰","tile":7,"from":2}, {"kind":"pung","kind_cn":"碰","tile":4,"from":2}], ...}
```

- 生成规则（[`session.py`] 342–353）：若 `kong_an` 在 `actions`：遍历 `t=0..26`，`me.hand[t]==4`（完整手牌，含 drawn）且非缺门 → `{kong_an,t}`；
  若 `kong_add` 在 `actions`：按 `me.melds` 顺序，`m.kind=="pung"` 且完整手牌有该牌 ≥1 且非缺门 → `{kong_add,m.tile}`。
  **先所有暗杠（按牌 id 升序）再所有贴杠（按副露顺序）**。
- `actions` 里 `kong_an`/`kong_add` 各只出现一次，**不能用它区分有几张可杠**；UI 的「杠」按钮逻辑对齐 Android：
  `kongs.length == 1` → 直接 `act(kongs[0].kind, tile=kongs[0].tile)`；`kongs.length > 1` → 弹多选面板（显示牌面 + 暗杠/贴杠），
  选中后发对应 `{kind, tile}`。
- **`kongs[].tile` 可能是 `drawn`**（如上例 16）：因为暗杠按完整手牌计数，而 `hand` 数组里只有 3 张，`drawn` 是第 4 张。
  UI 多选面板显示「暗杠 8筒」时应把 `hand` 中 3 张 + drawn 合成 4 张预览，或直接按牌名显示，不要因 `hand.count(tile)<4` 就过滤掉。
- `kongs` 与 `actions` 中 `win` 同时存在（A95）时，按钮区应同时有「胡」「杠」（杠打开多选），不要互相吞掉。
- 传 `tile` 省略/`-1` 时 core 的自动选择：`kong_an` 选最小 id 的四张；`kong_add` 选第一个满足的 `pung`。**多选 UI 必须显式传 `tile`**，否则
  面板显示与实际执行可能不一致。

### 6.5 自己回合样例字段

`discard_turn.json`（seed=143，A143）：`phase="play", turn=0, actions=["discard"], drawn=12, hand=[0,1,3,5,7,8,10,13,19,19,23,23,25]`，
`me={...,"hand_count":14,"missing":1,"residue":3,"suit_counts":[6,3,5]}`，`players[].hand_count=[14,13,10,13]`，
`last_discard={"seat":3,"tile":18}`，`river=[[9],[],[18],[18]]`，`message="你摸到 4筒"`。
`discard_turn_opening.json`：`drawn=-1, hand` 14 张、`last_discard=null`、`river=[[],[],[],[]]`、`message="第 1 局开始"`。

**`last_discard` 与 `river`**：`river` 是四列「仍在牌河」的牌（被取走即删）；`last_discard` 是 `river_rows` 最后一行最后一格未被取走时的 `{seat,tile}`。
碰/杠/胡取走最新弃牌后 `last_discard=null`（例 `kongs_kong_add.json`：上家刚打 5万? 实际 `last_discard={seat:3,tile:13}`；碰后、你摸牌后仍指更早的未被取走的弃牌；
`after_kong_add` 同）。`ai_only.json`（你胡走 2条后）`last_discard=null`。`settled_*` 中：点炮/抢杠/多响终局常 `null`；自摸终局可能保留更早弃牌（`settled_selfdraw.last_discard={seat:3,tile:17}`、`settled_multi_ron={seat:2,tile:23}`）。
**不要用 `last_discard` 推断最后动作**；它只用于牌河高亮（且规则见上）。

---

## 7. 响应窗口 `window` 与 8 秒超时

### 7.1 何时出现

别人（AI 或你？——你打出的牌不会给你自己响应；只会触发 AI 行动）打出一张弃牌后，bridge 会为所有**可响应的其他未胡座位**计算选项
（`_responses`）：`win`（`analyze_hu(手牌, melds, missing, new_tile=tile)` 成立）、`pung`（手里同牌 ≥2）、`kong_direct`（同牌 ≥3 且
`wall_left>0`）；三者都要求该家**不缺这门**且未胡未 out；最后追加 `pass`。若没有任何候选 → 直接下一家摸牌。
有候选时 `phase="window"`、`window_tile/from`、`pending`（待响应座位升序）、`window_deadline=now+8.0`。

- **只有你（0）在 `pending` 里**，bridge 返回的 `window` 才非空（`if g.phase == 'window' and actions:`）；`actions` 就是**你的**选项（`[...]+["pass"]`）。
- 若候选里只有 AI（你没份），`_advance` 会自己让 AI 响应；返回状态可能是 `phase="window"` 但 `window=null, actions=[]`（若 AI 还在连续
  动作中且刚出现可见事件，如 `ai_only` / `ai_step`；见 §8）。**UI 浮层只看 `window != null`。**
- 你打出牌后若 AI 可碰/杠/胡：`act("discard")` 的返回可能直接是 AI 碰/杠/胡之后的局面；若下一个仍需要你响应，返回的 `window` 是新的那张牌。
- 自己回合不能主动进入窗口；`turn` 在窗口里等于打牌者 `from`（例 `window.json`：`turn=2, window.from=2`；`window_timeout` 状态也 `turn=2, from=2`）。

### 7.2 `window` 字段与动作

```json
// window.json（seed=143）：老李(2)打出 2条(tile=1)，你四种都能做
"phase": "window", "turn": 2,
"actions": ["win", "pung", "kong_direct", "pass"],
"window": {"tile": 1, "from": 2, "left": 8},
"drawn": -1, "hand": [1,1,1,7,7,19,19,22,22,23,23,25,25],
"last_discard": {"seat": 2, "tile": 1}
```

| 字段 | 语义 |
|---|---|
| `window.tile` | 被响应的那张弃牌 id（`0..26`）。可能同时是 multiple 家胡/碰的对象。 |
| `window.from` | 打这张牌的座位（`0..3`）；放炮/被抢杠时也是它；`last_discard.seat == from`（最新弃牌还在河里时）。 |
| `window.left` | `max(0, round(window_deadline - clock.now()))`，整数秒，窗口打开时=8；随时间递减到 0，**不会触发任何自动动作**。快照值，不是实时值；UI 收到 state 时记下本地单调时钟，按 `left` 做本地倒计时（与 Android 的 `windowLeft/windowStamp` 相同）。`left` 可能因网络/调度 <8；若收到时已 0，立即发 pass（或交给托管）。 |

动作（均无参数）：
- `"win"`：点炮胡（或抢杠胡不在此窗口，见 §7.5）；可同时有多家 `win`（一炮多响，默认 `multi_ron=True`）。胡牌后 `_declare_win` 从牌河取走该牌并标记；`won=true, win_tile=tile, win_from=from`；若因此达到 3 家胡或牌墙已空 → 直接结算；否则 `ai_only` 视你其余状态（你胡→`ai_only=true`）。
- `"pung"`：碰：扣手里 2 张，`melds` 追加 `{kind:"pung", tile, from}`，从牌河取走该牌；`turn=0`、`phase="play"`、`drawn=-1`、`actions=["discard"]`（碰后直接打，不摸牌）。返回状态已包含这些；`message="你 碰 {牌名}"`。
- `"kong_direct"`：直杠/点杠：扣手里 3 张，`melds` 追加 `{kind:"kong_direct", tile, from}`，取走弃牌，收点杠分（出牌者付 2 分），从牌墙尾补 1 张；`turn=0`、`phase="play"`、`drawn=补牌`、`actions=["discard", …]`（可能补牌后可胡/可再杠）；`message` 为 `你摸到 X`（杠事件在 `messages` 里）。直杠动作的实测样例见 `window_kong_direct.json` → `after_kong_direct.json`（seed=79 aggressive）：窗口 `window={tile:19,from:1,left:8}`、`actions=["pung","kong_direct","pass"]`（你手里 3 张 2万）；`act("kong_direct")` 返回 `phase="play", turn=0, actions=["discard"], drawn=23`、`hand` 10 张、`me.hand_count=11`、`me.melds=[{kind:"kong_direct",kind_cn:"杠",tile:19,from:1}]`、`messages` 末尾 `["你 杠 2万","你摸到 6万"]`、`players[].hand_count=[11,13,13,10]`；之后轮到你打牌（补牌后可自摸/再杠，按 `actions` 判断）。
- `"pass"`：过。**必做于超时**（§7.4）。若仍有其他 AI 待响应，`_advance` 在返回前继续让它们响应；返回可能是下一个窗口或轮到你/结算。
- 动作优先级（`_resolve_window`）：有 `win` 的座位先结算（一炮多响按响应顺序，默认全算；`next_dealer` 看 `multi_ron_log` → 点炮者）；无 `win` 时 `kong_direct` 优先于 `pung`，同一种 kind 取 `responded` 插入顺序中的第一个 `who[0]`（你若有份且先响应，则同 kind 你先；不同 kind 始终 `kong_direct` > `pung`，例如你碰、之后某 AI 直杠同一张，则 AI 直杠成立）。
- 非法：窗口里发 `discard`/`miss`/`exchange`/`kong_an`/`kong_add` → `ValueError: 当前不能做「…」；可做：[…]`；发不在 `actions` 的 `win/pung/kong_direct/pass` 同理；状态不变。

### 7.3 `actions` 的所有实测组合

`["win","pung","kong_direct","pass"]`（`window.json`）、`["win","pung","pass"]`、`["win","pass"]`（`multi_ron_visibility`）、
`["pung","kong_direct","pass"]`、`["pung","pass"]`（`window_timeout`）。`win` 永远排最前、`pass` 永远最后；`kong_direct` 需要手里同牌 ≥3 且牌墙不空
（牌墙空时不提供直杠；自摸/碰不受此限）。缺门牌不能碰/杠/胡（`_can_touch`）。

### 7.4 8 秒超时：确定结论

**结论：本地对局（`bridge.Table`/模块级）不会自己超时推进；非托管时 UI 必须在本地倒计时归零时发 `act("pass")`。托管时调用 `auto_step()`，由托管代理决策（可能胡/碰/杠/过），不是固定 pass。**

证据（全部实测）：

1. `core/state.py::expire_window()` 只被 `mjpilot/net/server.py::_window_timeout()` 调用（`grep -rn expire_window mjpilot` 仅这两处 + 定义）；
   `bridge/session.py` 没有任何 deadline 检查、没有定时器/线程。`mjpilot/__init__.py` 注入的默认时钟是 `time.monotonic`，只用于计算 `left`。
2. [`traces/window_timeout.json`]（seed=143 第一个窗口，老李打出 6万，`actions=["pung","pass"]`）：
   - 刚打开：`window={"tile":23,"from":2,"left":8}`，`phase="window"`。
   - 只反复调用 `table.state()`（纯读取）直到 `left==0`：`window={"tile":23,"from":2,"left":0}`，`phase="window"`、`actions=["pung","pass"]`、
     `settled=false`、`over=false`、`message`/`messages`/`river` 全部不变；再调 `state()` 仍相同；`ai_step()` 返回**完全相同**的 state（human 未胡时 no-op）。
   - 另一次分时探测（同窗口）：`t=+0.00s left=8`、`+1.22s left=7`、`+2.41s left=6`、`+6.02s left=2`、`+8.43s left=0`——约 7.5s 后 `round` 到 0。
   - 此时 `act("pass")` 才前进：返回下一个窗口 `{"tile":19,"from":3,"left":8}`（王婶打出 2万，`turn=3, actions=["pung","pass"]`）。
3. **托管不是超时 pass**：同一过期窗口上调用 `table.auto_step()` → 托管代理选择「碰」：`message="你 碰 6万"`、`me.melds` 追加
   `{kind:"pung",tile:23,from:2}`、`phase="play"`、`actions=["discard"]`、`window=null`。若窗口含 `win`，托管代理「有胡必胡」；否则按 EV/效率决定
   碰/杠/过（`agents/rule_ai.py`）。所以：**托管时不发 pass，继续按节奏 `auto_step()`；非托管时归零发 `act("pass")`。**
4. Android 对照（[`GameView.java`] 312–321、528–537、1545–1551；[`MainActivity.java`] 57–81、354–369）：
   收到含 `window` 的 state 时以 `left` 为锚点、`SystemClock.uptimeMillis()` 本地倒计时；`!busy && remaining<=0 && !passSent && actions.contains("pass")`
   时自动发 `onAction("pass")`；每 200ms 重绘。托管时 `autoTick` 约 420ms 调 `auto_step`，通常在 8s 前已用代理动作解决窗口。
5. `window_seconds=8.0` 是 `Game` 的属性，**不在 state JSON 里**（存档 `game.window_seconds` 有）；倒计时基准取首个 `left`（正常=8）或硬编码 8.0。
6. `left` 只是快照：`state()` 不刷新 `window_deadline`；合法动作/超时都不改变它；只有窗口关闭（你响应且 pending 清空 / 被 AI 解决）才清 `window_deadline`。
   `left` 归零后如果 UI 一直不发动作，桥会**无限期**停在该窗口（不会替玩家过；也不会因 `ai_step` 前进）。
7. 重连/读档时窗口剩余时间：见 §11.3（从存档 `window_remaining` 续走；若存档时 left=8，读档仍 8；不是重新给 8 秒也不是归零）。

**iOS 建议实现**（与 Android 同构）：

```swift
// 收到 state 时
if let w = state.window, !state.settled {
    windowDeadline = state.clockNow + TimeInterval(w.left)   // 本地单调时钟
    passSent = false
}
// 每 ~100–200ms tick
if let w = state.window, !state.settled, state.actions.contains("pass"), !busy, !managed, !passSent,
   state.clockNow >= windowDeadline {
    passSent = true
    send(.act("pass"))        // 成功后新 state 会换窗口/清 window；失败(如已被解决)则忽略并刷新 state()
}
```

- 托管：同一 tick 里改为 `auto_step()`（不需要本地 pass 截止；但仍要防止 `busy` 重入）。
- 用户点了 `win/pung/kong_direct` 或 `pass` 后把 `passSent=true`/忽略后续 tick，直到新 state 到达。
- 若 `left==0` 的 state 刚到就立即到点：发 pass。
- 注意 `state.window` 的 `left` 可能因读档/恢复 <8；始终以 `left` 为准，不要固定等 8 秒。

### 7.5 抢杠胡（不在响应窗口里）

`kong_add` 被抢时，发生在开杠者的动作里（通常是 AI 在你 `act("discard")` 后的连打中；或你自家回合 `act("kong_add")` 时由 AI 抢——若 AI 能胡）。
`_do_turn` 的 `kong_add` 分支先算 `_robbers`：能胡这张的未胡未 out 座位（排除开杠者、缺门），默认 `multi_ron=True` 全算、否则只取最小 seat；
有 robber 时：**杠不成立**（meld 保持 `pung`、无 `kong` 计分、不补牌）、把第 4 张从开杠者手里扣掉、每个 robber `_declare_win(tile, from_seat=开杠者, selfdraw=False)`，
`types` 追加 `抢杠胡`；`win_tile`=该杠牌、`win_from`=开杠者；之后摸牌权交给 `robbers[-1]` 下家（若未 over）。

实测 [`traces/rob_kong_visibility.json`]（seed=71）：你打出 2筒（`act("discard", tile=10)`）返回后，`players[3].won=true, win_tile=11, win_from=1`；
`messages` 出现 `大刘 胡 3筒 点炮 平胡 抢杠胡`，但 `message` 已被后续 `你摸到 6筒` 覆盖；`last_discard` 仍是 `{seat:0,tile:10}`（你的弃牌，因抢杠牌从未进牌河）。
到终局 `settle.wins[0]={"seat":3,"tile":11,"types":["平胡","抢杠胡"],"fan":1,"selfdraw":false,"from":1}`，`ledger` 的 win 行
`{from:1,to:3,points:2,kind:"win",reason:"点炮 · 平胡 抢杠胡 1番"}`（2 = 2^1，无自摸加成）。若被抢者是 AI 且你也是 robber，则你会在该
`act("discard")` 返回里直接 `won=true`、`ai_only=true`（`_advance` 看到 `players[0].won` 即停）。实时提示建议扫描 `messages` 新增项或 `players[].won/win_from`；
`types` 中 `抢杠胡` 只有终局 `settle.wins[].types` 才有完整结构化字段。

---

## 8. 已胡后 `ai_only` 与 `ai_step` 节奏

### 8.1 何时 `ai_only=true`

`ai_only = (not settled) and players[0].won and (not over)`。即：你已胡（自摸/点炮/多响/抢杠胡），但本局还没结束（尚未 3 家胡且牌墙未空）。
- 你若以**第 3 家胡**或**牌墙最后一张相关**结束本局，则直接 `over=true, settled=true, ai_only=false`、返回即带 `settle`（例 `multi_ron` seed=193 最终是张姐第 3 家；无 `ai_only`；`settled_multi_ron` 之前 16 次 `ai_step`）。
- 否则你胡后的那次返回：`ai_only=true, settled=false, over=false, phase="play"（下一家已摸牌）, turn=下一家, actions=[], window=null, kongs=[], drawn=-1`，**没有 `settle`**；
  `players[0].won=true, win_tile=胡张, win_from=放炮者或 -1`；`hand` 为你剩下的手牌（自摸/点炮/抢杠胡均不再含胡张）；`last_discard` 在点炮/抢杠/多响后通常为 `null`；
  其他 `players[].hand_count` 已是下一家摸牌后的值（`ai_only.json`: `[13,8,7,10]`，小马刚摸牌 8 张）。
- 你胡了以后不会再需要任何人类动作：`actions` 恒 `[]`，`act(…)` 任何 kind → `ValueError: 当前不能做「…」；可做：[]`（`pass` 也报「当前不能做」）。
  `auto_step()` 在 `ai_only` 时是 **no-op**（返回同一 state）。
- `next_round()` 在 `ai_only` 时抛 `ValueError: 本局还没结束`。

### 8.2 `ai_step()` 语义与节奏

- 仅当 `players[0].won && !over && !settled` 时有意义；否则返回**原样 state**（实测：human 未胡时 `ai_step()==state()`；`settled` 后同样 no-op；`auto_step` 在 `ai_only` 同样 no-op）。不会抛错。
- 每次调用让 AI 连续行动，直到出现**一次可见事件**（`discard`/`claim`(碰或直杠)/`kong`(暗杠/贴杠)/`kong_transfer`(杠上炮)/`win`）或本局结束，然后返回该时刻的 state；
  期间的不可见事件（`draw`/`pass`/`claim_hold`/`kong_score` 等）不单独停。若本局在本次调用中结束，`ai_step` 内部 `_settle()` 后返回 `settled=true` 的终局（`ai_only=false`，带 `settle`）。
- **iOS 以约 200ms 定时器循环调用 `ai_step()`**（Android `MainActivity.aiTick`：`scheduleAi` 200ms；`isAiOnly()` 且未结算时继续），每次用返回 state 重绘/播报；直到 `settled=true` 停止。
  `auto_step`/`ai_step` 都是同步快速返回（不做 200ms 等待），节奏完全由 UI 控制。
- **每一步可见事件**（`traces/ai_only_hujia.json`，seed=143 你点炮龙七对后，共 6 次 `ai_step`）：

| 拍 | 调用 | 返回后的可见变化（`message`） | `phase` | `won` | `last_discard` |
|---|---|---|---|---|---|
| 0 | `act("win")` | `你 胡 2条 点炮 龙七对`（ai_only 起点） | play | [0] | null |
| 1 | `ai_step` | `小马 胡 9条 自摸 平胡`（AI 自摸，可见 win，本拍立即停；`turn=2`） | play | [0,1] | null |
| 2 | `ai_step` | `老李 打出 9条`（discard） | play | [0,1] | {seat:2,tile:8} |
| 3 | `ai_step` | `王婶 打出 8筒`（discard） | play | [0,1] | {seat:3,tile:16} |
| 4 | `ai_step` | `老李 打出 1筒`（discard） | play | [0,1] | {seat:2,tile:9} |
| 5 | `ai_step` | `王婶 打出 7筒`（discard；此时 AI 之间待响应 → `phase="window"`, `window=null`, `actions=[]`） | window | [0,1] | {seat:3,tile:15} |
| 6 | `ai_step` | `老李 胡 7筒 点炮 平胡 海底炮`；**同一次调用内**老李响应胡并 `_settle` → `settled=true, over=true, ai_only=false`，带 `settle`；`last_discard=null` | settled | [0,1,2] | null |

- 可见事件可能是：AI 自摸胡（`win`）、AI 点炮胡（`win`）、AI 打出牌（`discard`）、AI 碰/直杠（`claim`）、AI 暗杠/贴杠（`kong`）、杠上炮转移（`kong_transfer`）；
  一次 `ai_step` 只保证「最多到下一个可见事件」——如果该可见事件之后同一 `apply` 里还带出连锁（如点炮胡后直接 `_settle`、或抢杠胡后继续），仍会一并反映在返回 state 里。
- **AI 之间待响应**：`ai_step` 可能在打出一张牌后停住并返回 `phase="window", window=null, actions=[]`（例 step 5；`traces/ai_only_phase_window.json` 的 step 1 也是同型：`小陈 打出 6筒` 后，`ai_only=true, phase="window", window=null, actions=[]`）。
  **这不是要你操作**：下一次 `ai_step` 让待响应 AI 过/碰/胡。UI 在 `ai_only` 期间不要弹响应浮层、不要发 `pass`/任何动作，只继续 `ai_step`。
- 已胡的你不参与后续响应/摸牌；AI 会继续按规则打到 3 家胡或牌墙耗尽；终局 `wins` 包含你 + 后续 AI 胡；`next_dealer` 按最先胡牌者（你是第 1 个胡 → 下一局庄家=你，0）；若是你点炮/多响由别人先胡则按对应规则。
- 实测 AI 之间也可能出现 `phase="window"`（待响应）且下一拍 `claim`/`win`（`ai_only_hujia` step5→6）。`ai_step` 返回的 state 与 `state()` 一致（返回即最新）。
- 边界：`ai_only` 只在你已胡后出现；**你未胡时 AI 的行动由 `act`/`auto_step` 内部 `_advance` 一口气推进到「轮到你 / 你需要响应 / 结算」，不会返回 `ai_only`**。因此 UI 的 `ai_only` 轮询不应在正常对局中启动。

`traces/ai_only_phase_window.json`（seed=20）：
- step 0（`act("win")`）：`phase=play, turn=2, actions=[], ai_only=true, won=[0,1], last_discard=null, message="你 胡 2万 点炮 平胡"`（阿强此前已胡）。
- step 1（`ai_step`）：`phase="window", turn=2, actions=[], ai_only=true, window=null, won=[0,1], last_discard={seat:2,tile:14}, message="小陈 打出 6筒"`。
- step 2（`ai_step`）：`phase="settled", over=true, settled=true, ai_only=false, won=[0,1,3], message="老李 胡 6筒 点炮 平胡"`，带 `settle`。

---

## 9. 结算 `settle`（仅 `over`）与终局回看

### 9.1 出现条件与生命周期

- `settle` 只在 `g.over` 时由 `_state()` 计算并附加；`over` 后 `Table._advance/ai_step/act/auto_step` 都会 `_settle()`（`settled=true, phase="settled", next_dealer` 计算、`totals` 累加、战绩回写）。
  实测所有返回：`over == settled`；`over=false ⇒ 无 settle`；`over=true ⇒ 有 settle 且 phase="settled"`。
- 触发结局：`len(won) >= 3`（三家胡）或 `wall_left == 0`（流局；`_check_end(force=True)` / `_next_turn` / `_draw_for`）。
  `is_liuju = over and len(win_log) < 3`：**流局可以有 0/1/2 家胡**（`settled_selfdraw` 2 胡、`settle_detail` 1 胡、`settled_liuju` 0 胡）；3 家胡时 `liuju=false`。
- `settled` 后 `actions=[]`, `window=null`, `kongs=[]`, `drawn=-1`；不能 `act`（`ValueError: 本局已结束`）；`auto_step`/`ai_step` 返回原 state。
- `next_round()` 后新局没有 `settle`；**bridge 不保留上一局 `settle`/回看数据**。`save_session` 在 `next_round` 后保存的也是新局；要留存历史局，iOS 在 `settled` 时自行落盘（推荐存整个 state 或 `settle` + 必要展示信息）。
- 断线/重连/读档：`settle` 不单独持久化，但 `Game.save_state()` 保存 `win_log`、`kong_log`、`settle_ledger`、`delta`、`players`、`river_rows`、`multi_ron_log` 等；`load_session` 后 `state()` 重新计算 `settle`，与存档前逐字段相同（`traces/session_roundtrip.json` 的 `settled` 段）。**只要存档时已 settled，读档即可继续显示完整结算/回看/next_round。**

### 9.2 `settle` 字段

| 字段 | 类型 | 语义 |
|---|---|---|
| `delta` | `{str(seat): int}` | **本局**净分，键是字符串 `"0".."3"`（值可为负/0；零分座位也在）。`sum == 0`。例 `settled_hujia.delta={"0":7,"1":3,"2":-7,"3":-3}`。 |
| `totals` | int[4] | **本桌累计分（含本局）**；等于 state `totals` 与 `players[].score`。`next_round` 后保留；`settle.totals = 上局 totals + 本局 delta`（`round2_settled`：`[5,33,-19,-19]+[-10,10,-6,6]=[-5,43,-25,-13]`）。 |
| `liuju` | bool | `over and len(wins)<3`（流局/荒庄）；3 家胡 false。 |
| `next_dealer` | int | 下一局庄家：一炮多响→点炮者；否则 `wins[0].seat`（最先声明胡者）；无胡→本局 `dealer` 连庄。`next_round()` 采用它。 |
| `pigs` | int[] | 仅流局：未胡且手里仍留缺门牌（`residue>0`）的座位（升序）；非流局恒 `[]`。可多家（`pigs()` 遍历所有人；本仓库样例为 1 家：你）。 |
| `callers` | `{str(seat): int}` | 仅流局：未胡、非花猪且听牌者 → 理论最大番（封顶后，`max_theory_fan`，0 番也列出）；非流局恒 `{}`。例 `settle_detail.callers={"2":2}`。 |
| `no_call` | int[] | 仅流局：未胡、非花猪且不听者（升序）；非流局恒 `[]`。 |
| `wins` | object[] | 胡牌记录（声明顺序，`win_log` 顺序）。每条 `{seat, tile, types:[str], fan:int, selfdraw:bool, from:int}`。`fan` 是封顶番（= `capped`，`win_log` 里也有 `fan`/`capped`；`fan` 用于计分，`types` 用于展示；封顶 3 番）。`from`：点炮/抢杠放炮者；自摸 `-1`。一炮多响多条同 `tile`/`from`。`types` 例：`["平胡"]`、`["平胡","海底炮"]`、`["龙七对"]`、`["金钩钓","大对子"]`、`["平胡","抢杠胡"]`、`["平胡","杠上开花"]`、`["平胡","海底捞月"]`、`["清一色"]`、`["大对子"]`、`["七对"]` 等。 |
| `rows` | object[4] | **按座位 0..3** 每家一行（不是按得分排序；Android 显示时自行按 delta 降序排序）。字段见 §9.3。 |
| `ledger` | object[] | 逐笔得分明细（**唯一权威明细**）。每条 `{from:int, to:int, points:int, kind:str, reason:str}`；`points>0`；`from`=付款方，`to`=收款方。按座位汇总（收−付）= `delta`。见 §9.4。 |

### 9.3 `rows[]`：结算摘要 + 终局回看数据

`{seat, nick, delta, desc, won, melds[], hand[], hand_count, missing}`：

- `delta`：本局净分（= `settle.delta[str(seat)]`）；`nick` 同 `players[].nick`；`won` 同 `players[].won`。
- `desc`（摘要文案，规则实测/核对见 `settlement_checks.json`）：
  - 已胡：`"{types 以空格连接} {fan}番 {自摸|点炮}"`，例 `"平胡 海底炮 2番 点炮"`、`"金钩钓 大对子 3番 自摸"`、`"平胡 抢杠胡 1番 点炮"`、`"龙七对 3番 自摸"`。
  - 流局未胡：花猪 → `"花猪（缺门残留 N）"`（N=手牌里缺门张数）；未听 → `"未胡·未听"`；听牌 → `"未胡·听{fan}番"`（理论最大番，`callers[seat]`）。
  - 非流局未胡（只有 `未胡`，不查花猪/查叫）→ `"未胡"`。
- `melds[]`：同 `players[].melds`（`{kind, kind_cn, tile, from}`）。
- `hand[]`：该家**终局手牌**（升序 ids）。
  - 未胡者：完整手牌（`13-3f` 张；如带杠则手牌仍 `13-3f`，副露里杠是 4 张）。例 `settled_liuju` 你 `hand` 10 张 + `kong_an` 4 张。
  - 已胡者：**不含胡的那一张实体牌**（自摸时 `_declare_win` 从手牌扣 1；点炮/抢杠胡时胡张本来就不在手里；同 id 的其它副本仍可在 `hand` 里）。所以 `len(hand) = 13-3f`（= `hand_count`），回看时需追加一张 `wins[].tile`（金色高亮）。例 `settled_hujia` 你 `hand` 13 张含三张 1条，`wins[0].tile=1` → 追加后四张 1条（龙七对）；`settled_selfdraw` 你 `hand` 含三张 8筒(tile=16)，`wins[1].tile=16` → 追加第四张 8筒；`settled_multi_ron` 阿强 `hand` 10 张含两张 8筒，`wins[1].tile=16` → 追加第三张 8筒（点炮胡的牌与手牌同 id 可重复，**不能按 id 去重**）。
- `hand_count`：`players[].hand_count` 拷贝；终局等于 `len(hand)`（已胡者也不含胡牌张）。**不用于回看牌数**；回看用 `len(hand)+meld_tiles+(won?1:0)`。
- `missing`：该家缺门（0/1/2）。

**回看算法（与 Android `drawPlayerTiles` 一致，已用 8 个 settled 样例验证）**：

```
melds = row.melds                                    // 碰 3 / 杠(直/贴/暗) 4
hand  = row.hand                                     // 已胡者不含胡张
winTile = wins.first(where: { $0.seat == row.seat })?.tile
draw: melds（按 from 朝向/分组）→ 分隔 → hand 全部 → 若 row.won 且 winTile != nil：追加 winTile 金框
期望张数 = (row.won ? 14 : 13) + row.melds.filter{ $0.kind.hasPrefix("kong_") }.count
```

| 样例 | 验证（`settlement_checks.json`） |
|---|---|
| `settled_hujia` | 你 13+0+1=14；小马(已胡) 7+6+1=14；老李(已胡) 7+6+1=14；王婶(未胡,1 贴杠) 10+4=14=13+1 |
| `settled_selfdraw` | 你(已胡) 13+0+1=14；小陈(未胡,2 贴杠) 7+8=15=13+2；二娃(已胡,1 碰) 10+3+1=14；老李(未胡,1 碰) 10+3=13 |
| `settled_multi_ron` | 阿强(已胡,1 直杠) 10+4+1=15=14+1；幺鸡(未胡,1 碰) 10+3=13；你(已胡) 13+0+1=14；张姐(已胡) 13+0+1=14 |
| `settled_rob_kong` | 你(未胡,2 碰+1 暗杠) 4+10=14=13+1；三妹(已胡,1 贴杠+3 碰) 1+13+1=15=14+1；小马 10+3+1=14；大刘 13+0+1=14 |
| `settle_detail` | 你 13；张姐(未胡,1 直杠) 7+7=14=13+1；三妹(未胡,4 碰) 1+12=13；老周(已胡,1 贴杠+2 碰) 4+10+1=15=14+1 |
| `settled_liuju` | 你(花猪,1 暗杠) 10+4=14=13+1；小陈(未胡,1 贴杠+1 碰) 7+7=14=13+1；二娃(未胡,1 碰) 10+3=13；老李(未胡,1 碰) 10+3=13 |
| `settled_kong_transfer` | 你(未胡,1 贴杠+1 碰) 7+7=14=13+1；王婶(已胡) 13+0+1=14；小陈(已胡) 13+0+1=14；老周(已胡,1 贴杠) 10+4+1=15=14+1 |
| `round2_settled` | 你(未胡) 13；小马(已胡,1 直杠) 10+4+1=15=14+1；二娃(未胡,1 碰) 10+3=13；张姐(已胡,1 碰) 10+3+1=14 |

> 结论：**仅靠 bridge 的 `settle.rows` + `wins` 就足以还原四家完整牌面（含副露/胡牌张/花猪手牌）**，无需额外字段；`players[].melds/hand_count/win_tile` 也可交叉校验。
> Android 的「终局牌桌」就是 `rows[].hand/melds` + `wins`；不需要 `save_session` 或隐藏牌。若只存 `settle` 不存 raw，也够回看；`settle` 里没有 `players[].score` 以外的时间/牌河信息（回看只需手牌+副露；若还想还原牌河/牌墙，需存整个 state——`river` 在 state 里，`wall` 只存在于 raw）。
> 注意 `settled_selfdraw` 的 `next_dealer=2`：最先胡的是二娃（点炮），不是自摸的你；`settled_rob_kong.next_dealer=3`（大刘抢杠胡最先）；`settled_kong_transfer.next_dealer=2`（小陈点炮胡最先）；`settled_hujia.next_dealer=0`（你先胡）；`settled_multi_ron.next_dealer=2`（一炮双响→点炮者）；`settle_detail.next_dealer=3`（老周最先胡）；`settled_liuju.next_dealer=0`（无胡连庄）；`round2_settled.next_dealer=3`（张姐最先胡）。

### 9.4 `ledger` 逐笔规则（`core/score.py::_settle_core`，实测 6 类）

每条 `{from, to, points, kind, reason}`；`points` 为正整数；同一条 `from=付款方`、`to=收款方`。

| `kind` | `reason` 实测取值 | 何时产生 / 金额 |
|---|---|---|
| `kong` | `暗杠` / `贴杠` / `点杠` | 每次杠成立时逐付款方记一笔：`from`=付款方 → `to`=开杠者。暗杠 2 分/家（向除自己外未胡且未 out 的座位）；贴杠 1 分/家（同左）；直杠（点杠）2 分，仅出牌者付。`players` 已胡者不再付（`_kong_score` 的 `alive` 排除 `won` 与 out）。例 `settled_hujia` 王婶贴杠：你/小马/老李各付 1 → 三笔 `{to:3, points:1, kind:"kong", reason:"贴杠"}`。 |
| `kong_transfer` | `杠上炮 · 转给胡家` | 开杠者（暗杠/贴杠后）打出的下一张被胡（点炮）时：该杠收入（`sum(payers)`）从开杠者转给胡家（多胡平分，余数给靠前者）；原 `kong` 各笔保留，另记 `from=开杠者 → to=胡家, points=该杠总额/份数`。只有「这张弃牌」的胡牌者拿；若该弃牌被碰/杠走、或开杠者又摸打后则不再转移（`_pending_kong` 清理）。实测 `settled_kong_transfer`：老周贴杠 1条（你/王婶/小陈各付 1 → 3 笔 `to:3`）+ 下一张 3筒被小陈点炮胡 → 追加 `{from:3,to:2,points:3,kind:"kong_transfer",reason:"杠上炮 · 转给胡家"}`。`wind` 提示：`messages` 出现 `杠上炮：杠分转移`（但会被后续消息挤出 6 条窗口）。 |
| `win` | `自摸 · {types} {fan}番` 或 `点炮 · {types} {fan}番` | 每次胡逐付款方记一笔：`from`=付款方 → `to`=胡家；`amount = 2^min(fan, cap=3) + (自摸 ? 1 : 0)`。点炮：仅放炮者付（`from`=放炮者；一炮多响各自付）。自摸：向**此刻尚未胡**的其他座位收（`already_won` 排除先胡者；后胡者仍付）→ 所以同一局自摸的付款方随胡牌顺序变化。例 `settled_hujia`（胡牌顺序：你点炮 → 小马自摸 → 老李点炮）：`{from:2,to:0,points:8,reason:"点炮 · 龙七对 3番"}`（老李付你 8）；小马自摸平胡向尚未胡的老李(2)、王婶(3) 各收 2（`{from:2,to:1,points:2}`、`{from:3,to:1,points:2}`）；老李点炮海底炮 2 番，王婶付 4（`{from:3,to:2,points:4}`）。`from` 一律为付款方（对点炮=放炮者，不是胡家）。 |
| `pig` | `花猪赔付` | 仅流局：每个花猪向每个非花猪、非其他花猪的座位各付 `pig_points=8` 分。多花猪时彼此不付。例 `settled_liuju`：你(0) 花猪 → 向 1/2/3 各 8。 |
| `call` | `查叫 · 听{fan}番` | 仅流局：每个无叫者（`no_call`，排除已胡/花猪）向每个听牌者（`callers`）付 `2^min(fan, cap)`；`fan=0` → 1 分。例 `settled_liuju`：老李(未听) → 小陈(听1番) 2、→ 二娃(听0番) 1；`settle_detail`：张姐(未听) → 三妹(听2番) 4。 |
| `kong_refund` | `花猪 · 退杠分` / `未听 · 退杠分` | 仅流局：花猪/无叫者本局已收的**未转移**杠分退回给原付款方（注意方向：`_rec(actor, seat, pts, 'kong_refund', …)` → `from`=开杠者（退款方）、`to`=原付款方（收款方）；金额=该付款方在该杠里付的分数）。`settled_liuju`：你暗杠收 1/2/3 各 2 → 三笔 `{from:0,to:1,points:2,kind:"kong_refund",reason:"花猪 · 退杠分"}` 等；`settle_detail`：张姐点杠你 2 分（`{from:0,to:1,points:2,kong,点杠}`），张姐未听 → `{from:1,to:0,points:2,kind:"kong_refund",reason:"未听 · 退杠分"}`。被 `kong_transfer` 的杠不再退（已转给胡家）；只退 `transfer=false` 的记录。 |
| `fault` | `犯规赔付` | `_settle_core` 的规则函数支持 `false_win/wrong_count`，正常对局不产生；本仓库样例无。UI 可留默认分支。 |

**核对**：`settlement_checks.json` 对每个 settled 样例断言 `ledger 按座位汇总 == settle.delta == rows[].delta`、零和、`settle.totals == state.totals == players[].score`，全部通过。
**UI 结算详情**：对每个座位 `seat`，筛 `ledger` 中 `to==seat || from==seat` 且 `points>0` 的项；`to==seat` 记为收入（对方=`from`），`from==seat` 记为支出（对方=`to`）；按 `(方向, 对方, reason)` 合并（Android `seatEntries` 即此逻辑）；排序/滚动本地决定。对方名字用 `rows`/`players` 的 `nick`；`ledger` 只有座位号。
**展示「谁给谁」**：可直接列 `from → to`；`rows[].delta` 用于摘要正负色；`desc` 用于一行摘要。

### 9.5 特殊胡型在 `settle` 中的样子

- **自摸**：`wins[].selfdraw=true, from=-1`；`types` 含 `平胡` 等 + 可能的 `杠上开花`（`kong_draw` 杠后补牌自摸）/`海底捞月`（摸最后一张自摸）/`天胡`/`地胡`；ledger `自摸 · …`，金额 `2^fan+1`，向未胡者收。例 `settled_selfdraw` 你自摸龙七对 3 番：`{from:1,to:0,points:9}`、`{from:3,to:0,points:9}`（二娃已先胡不付；小陈、老李各 9）。
- **点炮**：`selfdraw=false, from=放炮者`；`types` 含 `海底炮`（放炮者刚摸最后一张后打出）等；ledger `点炮 · …`，仅放炮者付 `2^fan`。例 `settled_hujia` 你龙七对 3 番：老李付 8。
- **一炮多响**：`wins` 中多条 `selfdraw=false` 且 `from`、`tile` 相同；`delta` 中放炮者对每个赢家分别付；`next_dealer`=放炮者（`multi_ron_log`）；`types` 各自计算。`settled_multi_ron`：你(0) 与阿强(1) 同胡幺鸡(2)的 8筒（`tile=16`）；ledger 中 `{from:2,to:0,points:1,reason:"点炮 · 平胡 0番"}`、`{from:2,to:1,points:2,reason:"点炮 · 平胡 1番"}`（幺鸡付你 1、付阿强 2），另有你付阿强点杠 2 分；`next_dealer=2` 幺鸡。
- **抢杠胡**：见 §7.5；`wins[].types` 含 `抢杠胡`，`from`=开杠者；`selfdraw=false`；ledger 的 win 行 reason 含 `抢杠胡`；被抢的杠不计分（无对应 `kong` 行）；`next_dealer` 若它是最先胡则=抢杠者。`settled_rob_kong`：大刘 `{from:1,to:3,points:2,reason:"点炮 · 平胡 抢杠胡 1番"}`。
- **杠上炮**：见 §9.4 `kong_transfer`；`wins` 本身只是点炮胡（`types` 不加杠上炮标记），转移体现在 `ledger`；`messages` 有「杠上炮：杠分转移」。
- **杠上开花**：自摸者的 `types` 含 `杠上开花`，`fan` 已含加番；例 `round2_settled` 小马自摸杠上开花 2 番：付方 0/2 各 5（2^2+1 = 5，自摸 +1 分）；另 A3 第 1 局小马也是杠上开花 1 家胡的流局（见 `next_round` 说明）。
- **海底捞月/海底炮**：`types` 带标记；例 `settled_hujia` 老李海底炮 2 番；`settled_multi_ron` 张姐海底捞月 1 番。
- **天胡/地胡**：`_first_turn_bonus` 可能加在自摸 `types`（天胡=庄家起手即胡；地胡=闲家首摸即胡，且全桌无碰杠）；本仓库样例未出现；字段形态不变。
- **七对/龙七对/清一色/大对子/金钩钓**：仅体现为 `types`/`fan`；回看时胡牌张仍单独追加（不要求 UI 识别牌型）。

---

## 10. `next_round`：轮庄、累计分、新局

- 前置：`settled == true`；否则 `ValueError: 本局还没结束`（进行中、`ai_only` 均报此）。
- 行为（`Table.next_round`）：`self.dealer = self.next_dealer`；`_new_game()`：`round_no += 1`；`seed = (seed_base + round_no - 1) & 0xFFFFFFFF`；
  同一批对手/同一批 `agents`（rng 状态继续）；`totals` 保留；`settled=False`、`next_dealer=dealer`、`last_delta={}`、`_msgs=['第 N 局开始']`；然后 `_advance()`。
  返回状态：`round=新值, dealer=新庄, totals=旧 totals, phase=miss（或 exchange_three 时 exchange）, settled=false, over=false, ai_only=false, 无 settle`。
- 轮庄规则（`core/rotation.py::next_dealer`，`settle.next_dealer` 同）：① `multi_ron_log` 非空 → 最近一条的 `from`（一炮多响点炮者）；
  ② 否则 `win_log[0]['seat']`（最先胡牌者）；③ 无胡 → 原 `dealer`（流局连庄）。
  - `settled_hujia`：你先胡 → `next_dealer=0`（连庄/你继续做庄）。
  - `settled_multi_ron`：你与阿强同胡幺鸡的 8筒 → `next_dealer=2`（点炮者幺鸡做庄，不是最先胡的你）。
  - `settled_liuju`（0 胡）：`next_dealer=0` 原庄连庄。
  - `settled_selfdraw`（二娃先点炮胡）：`next_dealer=2` 二娃做庄。
  - `round2_settled`：第 2 局由小马(1)做庄（第 1 局最先胡者）；第 2 局最先胡张姐(3) → `next_dealer=3`。
- `next_round.json`（seed=3，第 1 局流局 1 胡，小马做庄）：
  ```json
  {"round":2,"dealer":1,"wall_left":55,"phase":"miss","turn":1,"over":false,"settled":false,"ai_only":false,
   "totals":[5,33,-19,-19],"hand":[1,3,5,7,9,9,9,11,11,14,16,19,23],"drawn":-1,
   "actions":["miss"],"window":null,"kongs":[],"river":[[],[],[],[]],"last_discard":null,
   "message":"第 2 局开始","messages":["第 2 局开始"]}
  ```
  玩家 `hand_count=[13,14,13,13]`，`score=[5,33,-19,-19]`，`missing` 全 -1。**`turn=1` 但 `actions=["miss"]`**：定缺阶段四家各自定缺，你仍必须先 `act("miss", suit=…)`；
  之后桥让 AI 定缺并轮到庄家小马出牌/产生窗口。若你第 1 局最先胡/连庄，`next_round` 后 `dealer=0`，你起手 14 张、`turn=0`，同样 `actions=["miss"]`。
- `exchange_three=True` 时 `next_round` 后是 `phase="exchange"`；新庄若是 AI，你 13 张（§5.1）；交换后仍要 `miss`。
- 累计分：`round2_settled` 展示 `settle.totals` 累计、`settle.delta` 仅本局；`players[].score == totals`；`state.totals`。
  **不要用 `settle.totals` 当本局加减**；摘要标题可用 `state.round` + `settle.totals`，每行用 `row.delta`、累计用 `settle.totals[seat]`。
- 与 `create_table`/`new_session` 区别：新桌（`create_table`/`new_session`）重置 `round=1`、`dealer=0`、`totals=[0,0,0,0]`、重抽对手（`new_session` 随机 seed；`create_table(seed=…)` 可复现）；`next_round` 保留同桌累计/对手/seed_base，按公式推进种子。
- 终局回看历史：`next_round()` 之后旧局不可从 bridge 取回（无 `last_settle` 字段）；`settle` 仅当前局。需要历史回顾/战绩曲线 → iOS 在每次 settled 时把 `settle`（或整个 state）写入沙盒（可配合 `round`/时间戳）。`save_session` 只保存当前桌面的当前局+累计，不保存历史局 settle。

---

## 11. `save_session` / `load_session` 与断点恢复

### 11.1 API 与 raw 内容

- 对象接口：`raw_dict = table.save_state()`；恢复：`h = Table.from_state(raw_dict)`（或 `Table.from_state(raw_dict, data_dir=新目录)`，见 §11.4）。
- 模块级：`raw_json = bridge.save_session()`（`str`，compact JSON，`ensure_ascii=False`）；恢复：`state_json = bridge.load_session(raw_json)`（返回 state JSON，等价于 `_TABLE.state()`）；`load_session` 也接受 dict。
- **raw 是受信存档，含全部隐藏信息**。实测中盘 raw（seed=143 第 2 次动作后）：
  - 顶层键：`session_version, data_dir, level, exchange_three, profile_path, profiles, pool, seats_pid, agents, auto_agent, nicks, totals, round_no, dealer, seed_base, settled, next_dealer, last_delta, msgs, game`。
  - `game` 内含：`seed, rules, round, dealer, nicks, players`（**四家完整手牌计数/副露/exchange_tiles**）、`wall`（**完整牌墙顺序**）、`river, river_rows, discard_counts, events, phase, turn, drawn, pending, responded, _window_options, window_tile, window_from, window_seconds, window_remaining, kong_log, _pending_kong, _discard_from_kong, _rob_kong_seat, win_log, settle_ledger, multi_ron_log, over, delta`。
  - `agents`：每个 AI 的 `{level,budget,style,style_params,stats,rng_state}`（`auto_agent` 同结构；未用过 `auto_step` 时为 `null`）。
  - raw 体积（本机实测，含临时绝对路径）：中盘 **25,698 B**；已结算 **35,526 B**；模块级中途 24,972 B。随牌局进度/事件数增长。
  - **只能写 App 沙盒**（如 `Application Support/mjpilot/session.json`，用 `Data.write(options: .atomic)` / 文件保护）；不要进日志/剪贴板/普通 UI/网络；调试日志只记录大小/hash/阶段即可。
- `save_session()` 无桌面时 `ValueError: 还没有开局`；`load_session("不是json")` → `json.JSONDecodeError`；`load_session("{}")` → `ValueError: 不支持的会话状态版本`；`game.state_version` 非 1 → `ValueError: 不支持的 Game 状态版本`。

### 11.2 各阶段恢复行为（实测，[`traces/session_roundtrip.json`]）

| 存档时阶段 | 恢复后 `state()` | 继续行为 |
|---|---|---|
| 中盘普通自己回合（`drawn=12, hand=13`） | 与存档前深度相等（`actions=["discard"]`, `drawn`, `last_discard`, `messages` 全同） | 与原始桌面用同一策略续打：**25 步每一步返回都相等**，终局 totals `[7,3,-7,-3]`；用读档副本从零续打也与原始结局完全一致（AI rng_state 已恢复）。 |
| 响应窗口 | `window.left` 从存档 `window_remaining` 续走（非归零、非重置 8 秒）；`actions` 仍为窗口选项；`act("pass")` 可用；与原始会话后续一致 | 详见 §11.3。 |
| `ai_only`（已胡未结束） | `ai_only=true, settled=false, actions=[], 无 settle`；与存档前相等 | 与原始会话各做 6 次 `ai_step`：**逐次输出完全相等**；最后一次终局 `settled=true` 且 `settle` 相等；totals `[7,3,-7,-3]`。 |
| `settled` | `settled=true, over=true, actions=[], ai_only=false, 带 settle`；与存档前相等（`rows/ledger` 全同） | 可回看；`next_round()` 结果与原始会话的 `next_round()` **完全相等**（round=2, dealer=0, totals 保留）。 |
| `miss` / `exchange` / 定缺后起手 / 自己回合任意时刻 | 同理逐字段相等（`actions`、`missing`、`kongs` 等由 Game 重算） | 继续相应动作即可；`save_state` 保存 `players[].missing` 与换三张选择/阶段。 |

`load_session` 的返回是 state JSON（不是 raw）；恢复后模型/动作集合完全按当前 phase 重算——不存在「读档后 actions 为空/ai_only 丢失/settled 丢失/窗口消失」的情况（除 window 剩余秒数按上文续走）。
**`settle` 只在自己 over 后出现；读档的 settled 存档会重新生成它；进行中存档读档后仍 `settled=false`、无 `settle`。**

### 11.3 窗口倒计时续走（墙钟观测，`traces/window_resume_observed.json`）

- 存档时（窗口刚打开）`window={"tile":23,"from":2,"left":8}`，`game.window_remaining≈8.0`。
- 原会话等 2.3s：`state().window.left == 6`。
- 读档后**立即**读：`left == 8`（从存档剩余 8.0s 续走，不因停机流逝、也不是归零）；再等 1.2s：`left == 7`。
- 两边各发 `act("pass")`：返回的下一个窗口完全相同（`{"tile":19,"from":3,"left":8}`，`pass_results_equal=true`）。
- 含义：进程被杀期间倒计时暂停（保存在 `window_remaining`），恢复后继续；但**只在存档那一刻有效**——若 App 在窗口开启 5 秒后才被系统杀死/或未及时存档，那 5 秒不会追回（iOS 应在进入后台/周期性/收到窗口时存 raw；或按应用生命周期自行补偿，bridge 不替你计时）。若读档后 `left` 已为 0（存档时已过期），按 §7.4 立即发 pass/托管。`window_remaining` 可能是小数秒；桥用 `round` 转整数 `left`。

### 11.4 `data_dir/profile_path` 重绑（实测缺口）

`save_state()` 把创建时的 `data_dir` 与 `profile_path` **绝对路径**写进 raw（`raw_has_data_dir=true`、`raw_profile_path_is_absolute=true`、`raw_string_contains_absolute_data_dir=true`）。`Table.from_state(data, data_dir=new_dir)` 只覆盖 `obj.data_dir`；`obj.profile_path = data.get('profile_path') or join(obj.data_dir,…)` → **仍用 raw 里的旧 profile_path**（`override_keeps_old_profile_path=true`）。实测：

- `from_state(raw, data_dir=new_dir)` 后打完下一局：`new_dir/ai_profiles.json` **不会写**（`new_dir_profile_written_after_override=false`）；旧目录路径若仍可写会被重新创建/写回（本机临时目录可写时旧 `ai_profiles.json` 被更新）；在 iOS 上旧容器路径通常已不可写 → `record_result → try_save` 捕获 `OSError` 静默返回 False，内存 `pool` 战绩更新但**不落盘**（不抛错、不影响对局）。
- 若在受信侧改写 raw：`raw["data_dir"]=current_sandbox; raw["profile_path"]=current_sandbox+"/ai_profiles.json"` → 再 `Table.from_state(raw)` 或 `bridge.load_session(json.dumps(raw))` → 新目录 `ai_profiles.json` 被正确写入（`rebased_raw_new_dir_profile_written=true`，第 2 局 totals `[5,9,-9,-5]`）。
- 模块级 `load_session(raw)` 没有 `data_dir` 参数（传了 `TypeError`，`load_session_accepts_data_dir=false`），所以不能靠它重绑；iOS 若坚持模块级入口，需要先解码 raw、改写两字段、再 `json.dumps` 后 `load_session`（raw 只在受信侧内存里处理）。

**iOS 恢复建议（伪代码）**：

```swift
var raw = try JSONDecoder().decode([String: AnyCodable].self, from: savedData) // 或直接 JSONSerialization 可变字典
raw["data_dir"] = currentSandboxDir
raw["profile_path"] = currentSandboxDir + "/ai_profiles.json"
let stateJSON = bridge.loadSession(json.dumps(raw))     // 或 Table.from_state(raw)
```

（若产品接受战绩不落盘，也可原样 `load_session(savedRaw)`；对局/结算/回看仍完全正确。另：`ai_profiles.json` 是本地虚拟档案，放沙盒即可。）

### 11.5 断点恢复的其余边界

- 读档后 `Table` 不会自动重建 `_auto_agent` 之外的定时器/窗口计时（无）；`clock` 是新的系统单调时钟（`Game.from_state` 用默认时钟，`window_deadline = now+remaining`）。
- 读档后 `next_round` 的种子公式用恢复的 `seed_base`/`round_no`；AI `rng_state` 已恢复；`totals/totals`、`dealer`、`next_dealer`、`settled`、`_msgs` 均恢复。
- 读档后 `profiles/pool` 来自 raw（不重新读 `ai_profiles.json`）；若外部修改档案文件，读档仍用 raw 里的池；下一局 `_pick_opponents` 也不会重抽（`_new_game` 不调 `_pick_opponents`）。
- `raw` 的 `auto_agent`：未用过托管为 `null`；用过则恢复其 rng/参数（托管续局可复现）。但新开一局托管仍随机（§14.2）。
- UI 层：保存 raw 时不要把它塞进 `state` 或日志；`save_session` 的字符串不应被 Swift 日志打印。iOS 可仅存一个 `session.json`（单桌）+ 可选 `lastSettle` 历史，按需。

---

## 12. 错误动作处理

**错误形态**：成功永远返回 state JSON（`ok:true`）；失败抛 Python 异常，`Table.act` 等不会返回 `{ok:false}`。
- bridge 自身校验失败：`ValueError`（中文消息）或 `TypeError`（参数类型）。
- 进入 core 后：`mjpilot.core.errors.Err`（`code` + `msg`；`str(e)` 为中文 msg）。**Android `BridgeClient` 只取 `Throwable.getMessage()`，所以只看到 msg、看不到 `code`**；iOS 若嵌入层能把异常类型/属性带出来可读 `e.code`，否则按 msg 做兜底；日志建议同时记录操作类型与当前 state 摘要。
- 读档/JSON：`json.JSONDecodeError`（ValueError 子类）、`ValueError`、`KeyError`（缺字段时）。

**实测错误表**（均不改变对局状态，除非另行注明）：

| 调用（发生在何时） | 异常 / 消息 |
|---|---|
| 无桌面时 `state/act/auto_step/ai_step/next_round/save_session`（模块级） | `ValueError: 还没有开局` |
| `act("discard", tile=0)` 在 miss/exchange 阶段 | `ValueError: 当前不能做「discard」；可做：['miss']`（或 `['exchange']`） |
| `act("win"/"pass"/"pung")` 在 miss 阶段 | `ValueError: 当前不能做「win」；可做：['miss']` 等 |
| 已有桌面但未 `settled` 时 `next_round()`（进行中/ai_only） | `ValueError: 本局还没结束` |
| 已 `over/settled` 后 `act(任何)` | `ValueError: 本局已结束`；（`auto_step`/`ai_step` 不报错，返回同一终局 state） |
| `ai_only` 时 `act("pass")` | `ValueError: 当前不能做「pass」；可做：[]` |
| 自己回合 `act("discard", tile=不在手里)` | `Err(E_BAD_TILE): {牌名} 不在手里`（如 `3条 不在手里`） |
| `act("discard", tile=-1)` / `tile=27` / 不带 tile（默认 -1） | `ValueError: bad tile`（bridge 层） |
| `act("discard", tile=None)` | `TypeError: int() argument must be … not 'NoneType'` |
| 自己回合 `act("pung")` / `act("exchange")`（关闭时） | `ValueError: 当前不能做「pung」；可做：['discard']` 等 |
| `act("win")` 但 `win` 不在 `actions` | `ValueError: 当前不能做「win」；可做：[…]` |
| 窗口里 `act("discard", …)` / `act("miss", …)` / `act("kong_an", …)` | `ValueError: 当前不能做「…」；可做：[窗口选项…]` |
| `act("exchange", …)` 各种非法（§5.4） | `Err(E_BAD_EXCHANGE/E_BAD_TILE)` 或 `ValueError` |
| `act("miss", suit=-1|3|缺省)` | `Err(E_BAD_SUIT): 定缺只能是 条/筒/万` |
| `act("miss", suit="条")` | `ValueError: invalid literal for int() with base 10: '条'`（bridge 先 int） |
| `act("exchange", tiles="abc")` | `ValueError: invalid literal for int() with base 10: 'abc'` |
| `act("kong_an"|"kong_add", tile=不在 kongs 的牌)` | **不报错但会破坏状态**：负计数 → 本次 `act` 或后续 `state()` 抛 `ValueError: N 号牌计数非法: -k`；`kong_add` 恰好扣到 1 张且无对应碰时静默多收杠分/补牌。见 §14.1。 |
| `load_session("not json")` | `json.JSONDecodeError` |
| `load_session("{}")` | `ValueError: 不支持的会话状态版本` |
| `bridge.load_session(raw, data_dir=…)` | `TypeError: load_session() got an unexpected keyword argument 'data_dir'` |

**iOS 处理建议**：
- 只发送 `actions` 里存在的动作（按钮仅按 `actions`/`kongs`/`window` 生成）；所有动作经单线程串行队列，`busy` 时忽略新点击（Android 同）。
- 收到异常：不要盲目重试同一动作（可能状态已过期/已被自动推进）；弹 toast + 重新 `state()` 刷新（或使用最近一次返回 state），必要时重新进入结算/ai_only 流程。
- 并发/双击/超时与用户点击竞态：`passSent` + `busy` 防重；stale 的 `pass` 若抛「当前不能做「pass」」按良性忽略并刷新 state。
- 日志：记录动作类型 + 参数 + 异常 msg（不含 raw/隐藏手牌）；调试构建可记录 state JSON（公开信息）到本地每日日志（参考 `android/docs/debug-game-log.md`）。
- 若需要在 UI 层做参数校验：`discard` 的 tile 必须在完整手牌中；`kong_*` 必须来自 `kongs[]`；`exchange` 三张同花且数量足够；`miss` suit∈{0,1,2}；其余无参数。**不要**在 Swift 里重算规则/番型/是否能胡——只做输入形状校验。

---

## 13. 边界与空值速查

| 主题 | 事实（实测） |
|---|---|
| 顶层键集合 | 非终局 24 键；`over` 时追加 `settle` = 25 键。没有可选字段缺失；`window`/`kongs` 用 `null`/`[]`。 |
| `drawn == -1` | 定缺/换三张/庄家起手与天胡/碰后/响应窗口/已胡/结算/AI 回合/`ai_only`/`next_round` 初始。此时 `hand` 是完整手牌（14 或 13-3f 或已胡剩余）。 |
| `drawn >= 0` | 仅 `turn==0 && phase=="play" && 'discard' in actions && g.drawn is not None`：普通摸牌后、杠后补牌后。`hand` 已去掉一张该牌；`hand + [drawn]` 为完整手牌。 |
| `drawn` 与 `hand` 同 id | 允许（例手里原有 8筒，又摸到 8筒；`hand` 仍含原有副本，`drawn` 单列）。删牌：从 `hand` 移除所选下标；`drawn` 单独槽。不要按 id 去重。 |
| `drawn` 与 `kongs[].tile` 相同 | 暗杠：`hand` 里只有 3 张 + `drawn` 1 张（`kongs_multi_an`：16）；`kongs` 按完整手牌计数。 |
| `hand` 长度 | `= me.hand_count - (drawn>=0 ? 1 : 0)`；`players[0].hand_count == me.hand_count`。终局 `rows[].hand_count == len(rows[].hand)`。 |
| `me.suit_counts` / `residue` | 含 `drawn`；定缺前 `residue=0`；定缺后缺门张数（可 0–14）。 |
| `players[].hand_count`（AI） | 含 AI 刚摸到的牌：其活跃回合 `14-3f`；出牌后 `13-3f`；已胡者 `13-3f` 且不含胡牌张。响应窗口时：打牌者刚出完 `13-3f`，其下家可能已摸牌 `14-3f`（`window.json`：`[13,7,7,10]`；小马/老李各 2 碰=f2 → 13-6=7；王婶 1 个贴杠=f1 → 13-3=10）。 |
| `missing == -1` | 尚未定缺：换三张/定缺初始、`next_round` 初始；AI 在你定缺前也是 -1。定缺后 AI 立刻补齐。 |
| `kongs == []` | 没有可杠选项/不在自己回合/`wall_left==0`/结算。`kongs` 非空时 `actions` 必含 `kong_an` 或 `kong_add`。 |
| `window == null` | 非窗口，或窗口里你不在 pending（`ai_only` 等）；**不要用 `phase=="window"` 单独判断浮层**。 |
| `window.left` | 整数 8→0；快照；不自动推进；窗口打开时 `round(8.0)=8`；约 ≥7.5s 后为 0；可能 <8（state 延迟/读档）；`left=0` 后仍保持窗口且 `actions` 不变直到有人动作。 |
| `last_discard == null` | 开局/换三张/定缺；最新弃牌被碰/杠/胡取走且未再出牌（`ai_only` 点炮后、`after_kong_add` 若最新被打走? 实测 `after_kong_add.last_discard={seat:3,tile:13}` 早前未被取走）；`settled` 中点炮/抢杠/多响终局常 null；自摸终局可能指向更早未被取走弃牌（`settled_selfdraw`、`settled_multi_ron`）。 |
| `settle` | 仅 over；`ai_only`/进行中/next_round 后不存在。读档 settled 会重新生成。 |
| `totals` | 进行中=之前各局累计（不预扣本局杠分）；`settle` 后含本局；`next_round` 保留；`create_table/new_session` 清零。`players[].score` 同步。 |
| `round` | 本桌局号；`next_round` +1；新桌重置 1；`settle` 里没有 `round`，用 state `round`。 |
| `message` vs `messages` | `message=messages.last`（`_msgs[-1]`）；`messages` 只保留最近 6 条；AI 连打/抢杠/杠上炮可被后续消息覆盖；`'本局结束'` 可能在 `messages` 中但不是 `message`（随后还有最后胡牌/出牌）。 |
| `turn` 在窗口/定缺/换三张 | 窗口=打牌者(`from`)；定缺/换三张=庄家（即便不是你的回合）；`next_round` 后 `turn=1` 但你仍有 `actions=["miss"]`。仅 `play` 且 `actions` 含 `discard` 时 `turn==0`。 |
| `kongs` 与 `win` 并存 | `["discard","kong_an","win"]`（A95）；按钮区同时显示胡/杠；杠打开多选，不要吞掉 win。 |
| 自摸 `win` 与碰后 | 碰后 `drawn=-1`、不能 `win`（除非后续摸牌/补牌）；`actions` 只有 `discard`，不显示胡按钮。 |
| 牌墙空 | `wall_left=0` 时 `actions` 不含 `kong_an/kong_add`；`kong_direct` 窗口选项也不提供；最后一张摸完自摸可 `海底捞月`，随后 `_next_turn`/`_check_end` 结算；`last_draw_was_end` 影响 `海底炮`。 |
| `river` vs `last_discard` | `river` 四列仍在场弃牌；被碰/杠/胡取走即删；`last_discard` 看 `river_rows` 最后格是否未被取走；两者可能一个非空另一个为 null。 |
| 已胡者 `melds` | 保留（`rows[].melds` 也保留）；`hand` 为剩余手牌；`hand_count`=`len(hand)`；回看追加胡张。 |
| `players[].win_from` | 自摸 `-1`；点炮/抢杠/多响=放炮/开杠座位；未胡 `-1`；`players[].win_tile` 未胡 `-1`。 |

---

## 14. 仅靠 bridge 的缺口、风险与 bug（未改 core；已先报 lead）

### 14.1 【高】`act("kong_an"/"kong_add", tile=…)` 不校验 tile；传错会破坏状态或静默多收杠分

- **位置**：[`mjpilot/core/state.py`] `_do_turn` 的 `kong_an`/`kong_add` 分支（319–351 行）直接使用 `action.get('tile')`，没有校验该牌是否满足「4 张且非缺门」或「已碰该牌 + 手里≥1 且非缺门」；
  [`mjpilot/bridge/session.py`] `act`（431–434 行）对 `kong_an`/`kong_add` 只做 `if int(tile) >= 0: act['tile'] = int(tile)`，不比对 `kongs[]` 或 `actions`（只校验 `kind in acts`）。
- **实测**（在 A95 的 `kongs=[{kong_an,10},{kong_an,16}]` 状态克隆上；原始状态不受影响）：
  - `act("kong_an", tile=0)`（完整手牌 0 张）：`ValueError: 0 号牌计数非法: -4`（`sort_tiles` 在算 `hand` 时发现负数）；`state()` 此后持续抛同一错——**会卡死该桌**。`tile=5` → `-4`；`tile=18`（手牌 2 张）→ `ValueError: 18 号牌计数非法: -2`。`tile=27` → `IndexError: list index out of range`，但发生在扣牌前，状态未变。
  - `act("kong_add", tile=2)`（B11：`kongs=[{kong_add,7}]`；tile=2 手牌 1 张、无对应碰）：**不报错**。返回值里 `melds` 仍是 `[pung 7, pung 4]`（没有新杠），但已按「贴杠」向 1/2/3 号各收 1 分（`kong_log` 多一笔 `{kind:'kong_add', actor:0, tile:2, payers:{1:1,2:1,3:1}}`）、从牌墙尾补了一张牌、`hand` 少了 2 张中的 1 张；后续能正常结算，totals 与正确走向不同（本次错误分支实测 `[6,-2,-3,-1]`）。`tile=0`（0 张）→ `ValueError: 0 号牌计数非法: -1`。
  - 正确用法：`tile=16`（A95）→ 正常暗杠 16、补到 `drawn=17`；`tile=7`（B11）→ 正常贴杠 7、补到 `drawn=15`；省略 tile → core 自动选第一个合法项（A95 选了 10）。
- **影响**：正常 UI 只从 `kongs[]` 取值不会触发；但双击/状态过期/多选面板索引错位/自行拼 tile 会触发，且**可能让 `state()` 抛错、整桌无法继续**（只能重开/读档）。
- **建议**：iOS 侧把 `kongs[]` 当作白名单，`act` 只发其中 `{kind,tile}`；多选面板用 (kind,tile) 二元组绑定，不用下标重新推。core/bridge 侧建议加白名单校验（抛 `E_ILLEGAL`/`E_BAD_TILE`），属后续版本改动，不在本次范围（本次未改核心；SHA256SUMS 仍全 OK）。若需要，可另加回归向量。

### 14.2 【中】`auto_step`（托管）结果不可复现；fixtures/截图回归不能用它

- **位置**：[`session.py`] `auto_step`（459–460 行）：`self._auto_agent = make_agent(self.level, style='rational')` 未传 `rng`；`RuleAI.__init__` 用 `random.Random()`（未播种）采 `style_params`（`w_g/w_l/nerve` 在区间内随机），而理性型 EV 决策依赖这些权重。对手 AI 用档案 seed 固定 rng，故只有托管「你」的代理随机。
- **实测**：同一 seed、同一 level、每次新建临时 data_dir，`auto_step`/`ai_step` 跑完整局 4 次：
  - seed=3：totals `(6,-3,-3,0)`×3 与 `(12,-1,-13,2)`×1（`style_params` 例：`w_g=0.984,w_l=0.802,nerve=0.333` vs `1.676/0.595/0.563`）；步数均 29 但过程不同。
  - seed=4：3 种不同结局（totals `(-4,1,4,-1)` / `(-3,1,4,-2)`，步数 17/13/15）。
  - seed=7：3 种（totals `(-1,3,1,-3)` / `(3,2,1,-6)` / `(-2,-2,6,-2)`，步数 19/21）。
  - seed=15：2 种；seed=191：2 种；其余 16 个 seed（1,2,5,6,8–14,20,27,143,224,245）4 次一致。
  - 同一批 seed 用脚本的确定性人工策略（不经 `auto_step`）连跑两次：**每一步 state 完全相同**（143/27/3/79 验证）。
- **影响**：a) 不能像本脚本这样用 `auto_step` 生成回归 fixtures/自动截图；b) 同一 seed 的「托管演示」在不同运行可能结局不同（产品若期望 seed 可复现需注意）；c) `save_state` 会保存 `auto_agent`（含 rng_state/参数），**存档后续局的托管可复现**；只是新开一局/首次创建时随机。`auto_step` 在 miss（固定选最少一门）与 exchange（`_exchange_tiles` 固定）阶段确定；随机只从第一次用 `_auto_agent` 做窗口/出牌决策开始。
- **建议**：iOS 的 fixtures/UI 测试用确定性状态样例（本仓库）或直接注入动作，不要依赖 `auto_step` 的结局；产品若需「托管可复现」，core/bridge 可改成 `make_agent(level, style='rational', rng=random.Random(<由 seed_base/round 派生的确定种子>))` 或把种子注入 Table——属后续变更，本次未改。

### 14.3 【中】读档不自动重绑沙盒路径；`load_session` 无 `data_dir` 参数

详见 §11.4。`Table.from_state(raw, data_dir=new)` 只改 `data_dir`，`profile_path` 仍指向 raw 里的旧路径；旧容器不可写时战绩回写被 `try_save` 静默吞掉（对局不受影响）。模块级 `load_session(raw)` 不能覆盖。**iOS 建议恢复时在受信侧改写 raw 的 `data_dir`+`profile_path` 再交给 `load_session`/`Table.from_state`**；或接受档案不落盘。另 raw 含绝对路径，不要当公开数据。

### 14.4 【产品缺口，非 bug】bridge 不保留历史局结算/回看；只保留当前局

`settle` 仅 `over` 时存在；`next_round()` 后旧 `settle` 不再可得；`save_state` 只存当前桌（当前局+累计），没有 `history`/`last_settle`。**若 iOS 需要「历史战绩/多局回看/结算分享」**，由 iOS 在每次 `settled` 时把 `settle`（+ state 中回看所需 `rows/wins`；若还要牌河/牌墙则存整个 state）持久化到沙盒。仅当前局回看：`settle.rows`+`wins` 足够（§9.3）。本次未要求 core 加历史字段。

### 14.5 【提示】实时「胡牌类型/番型」在终局前只有文案；结构化 `types` 仅在 `settle.wins`

进行中/`ai_only` 时 `players[].won/win_tile/win_from` 是结构化的，但 `types`/`fan` 不暴露（只在 `messages` 的 `'… 胡 X 自摸/点炮 types'` 文案里，且 AI 连打时可能被挤出 6 条窗口）。`settle.wins[]` 才是权威 `types/fan`。UI 实时胡牌横幅可解析 `messages` 新增项（或先显示「胡」+牌面，终局再展示番型）；不要自算番型/类型，也不要把实时 `message` 当最终结算。

### 14.6 【提示】`window_seconds=8.0` 不在 state；`window.left` 是快照

见 §7.4。iOS 用首个 `left` 或常量 8.0；本地单调时钟倒计时；`left` 归零由 UI 发 pass/托管。`window.left` 在 `state()` 中不会刷新 deadline，也不会触发过期事件。

### 14.7 【提示】`messages` 只有最近 6 条、`message` 会被覆盖；没有增量事件接口

`act`/`auto_step`/`ai_step` 返回的是**完整 state**，没有 `events` 增量；AI 连打时一整个 `_advance` 的中间事件只以 `messages` 滚动文案体现（最多 12 内部/6 返回）。如需精确动画序列：`ai_only` 用 200ms `ai_step` 逐拍（每次一个可见事件）；普通回合 AI 连打不在 bridge 层拆分（一次 `act` 直接到你的下次动作/窗口/结算），UI 只能按 `messages`/对比前后 state 做摘要播报。`messages` 可由 iOS 本地保留更长历史（拼接每次新增后缀），不要依赖 bridge 存全量。

### 14.8 【提示】`create_table` 的 `data_dir` 行为与 `new_session` 随机

见 §1.2。`data_dir=None` TypeError；`''` 写入 cwd；不可写静默内存档案；iOS 传绝对沙盒目录并预先创建。`new_session` 无 seed 参数，不能用于可复现 QA；要固定 seed 重新开桌用 `create_table(dir, level, seed, exchange_three)`（会重抽对手、清累计）。`Table(...)` 不会替换模块级 `_TABLE`。

---

## 15. iOS 状态 → 界面/动作/计时规则清单

| 条件（来自 state） | 界面 | 可用动作 | 计时/自动 |
|---|---|---|---|
| `settled == true`（必有 `settle`） | 结算摘要（`rows` 按 delta 降序 + `desc`/`totals`/`next_dealer`）；入口「结算详情」「终局牌桌」 | `next_round`、返回大厅（本地清桌/new_session）、存历史 | 无倒计时；`ai_only=false`；禁用出牌/碰杠 |
| `ai_only == true` 且 `!settled` | 牌桌继续展示（你的手牌固定、亮出 `win_tile`），播放 AI 动作；**不弹响应浮层/定缺/换三张** | 仅 `ai_step()`（由定时器驱动）；`act` 全部非法；`next_round` 非法 | ~200ms 定时 `ai_step`；`phase=="window"` 且 `window==null` 时仍继续 `ai_step`；直到 `settled` |
| `window != null` 且 `actions` 含 `pass` | 响应浮层：`win`/`pung`/`kong_direct` 按钮（按 `actions` 顺序/存在性）+ 倒计时（`left`）+ 高亮被响应牌 `window.tile`、来源 `from` | 仅 `actions` 中的窗口动作（无参数）；`pass` | 本地单调时钟从 `left` 倒计时；归零且非托管 → `act("pass")`；托管 → `auto_step()`；`busy/passSent` 防重 |
| `phase=="exchange"` 且 `actions` 含 `exchange` | 换三张面板：从 `hand`（全部牌；14 或 13 张）选恰好 3 张同花；显示已选/可确定 | `act("exchange", tiles="a,b,c")` | 不计时（无超时；玩家不点就一直停） |
| `phase=="miss"` 且 `actions` 含 `miss` | 定缺面板：条/筒/万；可推荐 `me.suit_counts` 最少；`missing` 未定前 AI 不显示缺门 | `act("miss", suit=0|1|2)` | 不计时（无自动定缺；托管时 `auto_step` 会选最少门） |
| `actions` 含 `discard`（`turn==0,play`） | 手牌区：`hand` 各一张 + `drawn` 单独留缝（`drawn>=0`）；选中再点一次出牌；显示 `me.missing` 标记；其他家 `hand_count` 牌背 + `melds` + `won`/`win_tile` | `discard tile=…`；若 `win` 在 actions：自摸胡按钮；若 `kongs` 非空：杠按钮（多选/单选按 §6.4）；否则无其他 | 不计时（只在你操作时停）；托管时 `auto_step` 约 420ms 自动代打 |
| `actions=[]` 且 `!ai_only && !settled`、`window==null` | 理论上不应出现（正常 `act`/`auto_step` 会推进到你的动作或窗口/结算）；若出现（异常/调试）显示等待并可 `state()` 刷新 | 无 | 无 |
| 通用 | 牌河：`river[4]` 分列 + `last_discard` 高亮（注意 null 语义）；`message`/`messages` 播报；`players[].score`/`totals` 累计；`dealer` 庄标记；`wall_left` 剩余 | — | `state()` 纯读取可用于刷新/轮询，但不会推进 AI/超时（本地无服务端）；不要靠轮询推进对局 |
| 断点恢复 | 启动/回前台：若沙盒有 `session.json`，改写路径后 `load_session` → 按返回 state 走同一套条件 | 同上 | 窗口 left 按存档剩余续走；`ai_only` 继续 `ai_step`；`settled` 直接结算回看 |

**手牌/摸牌显示细节**：`hand` 已升序；`drawn>=0` 时手牌渲染 `hand` 的 13 张（或 10/7/4 等）再在右侧空一格显示 `drawn`；`drawn==-1` 时按 `hand` 原样显示（庄家 14 张起手、碰后 11 张等）。
选中/出牌用 `tile`（不是列表下标），`act("discard", tile=选中牌id)`；同一 id 多张打任意一张等价。`me.missing` 后，缺门牌加角标/置灰（仍可打出，规则不禁止；缺门牌不能碰杠胡由 bridge 的 `actions` 保证）。
**出牌合法性**：只要 `actions` 含 `discard`，完整手牌任意一张都可打（桥会校验在手里）；不要禁止打缺门牌或刚摸的牌。托管 `auto_step` 会自动选；非托管等玩家点。
**碰/杠/胡后的手牌**：`act("pung")`/`kong_direct`/`win` 返回的 state 已更新（`hand`/`melds`/`drawn`/`actions`）；不要本地推算，直接整体替换并重绘。

---

## 16. Fixtures、复现与自动核对

### 16.1 生成与校验

```bash
cd /Users/lixiaobai/AIWork/mjpilot/mjpilot-ios-handoff-v0.7.0
PY=/Users/lixiaobai/AIWork/.venv-mjpilot/bin/python
$PY ios/scripts/capture_fixtures.py              # 写 ios/Fixtures（约 12s）
$PY ios/scripts/capture_fixtures.py --check      # 重新生成并逐 JSON 对比；实测 compared=30 skipped_volatile=1 bad=0
$PY ios/scripts/capture_fixtures.py --out /tmp/x # 输出到别处
```

- 21 个 state（原始 bridge 返回）+ 9 个 traces + `index.json` + `README.md`；合计约 190 KiB。
- 生成参数：`level="normal"`，每个场景用新的临时 `data_dir`（自动生成默认 12 人档案池），`create_table(seed, level, exchange_three)` 起手；
  「人」由脚本内 `PASSIVE/AGGRESSIVE/PIG/PIG_CLAIM` 策略代打（完整动作序列见 `traces/action_log.json`）；AI 对手为 normal 档真实代理。
- 不修改 `mjpilot/`；`--check` 覆盖 30 个确定性产物（21 state + index + 8 trace），唯一 `volatile` 是 `traces/window_resume_observed.json`（墙钟观测）。
- 所有样例可重新生成；`--check` 在 CPython 3.12.14 上 0 差异。若未来 core/AI 行为变更导致 `--check` 失败，说明样例需要随版本重录（或先确认是否 core 回归）。

### 16.2 场景与策略一览

| 会话（seed / 策略） | 用途 | 产生的样例/轨迹 | 关键动作序列（详见 `action_log.json`） |
|---|---|---|---|
| `hujia_143` / passive | 定缺→出牌→全选项窗口→点炮胡→ai_only→结算 | `initial_miss`, `discard_turn_opening`, `discard_turn`, `window`, `ai_only`, `settled_hujia`, `traces/ai_only_hujia.json`, `traces/window_timeout.json`（另一会话同 seed 到首个窗口） | `miss suit=1` → `discard 9` → `discard 10` → `discard 12` → 窗口 pass×… → 第 20 步窗口全选项 → `win` → `ai_step`×6 |
| `selfdraw_95` / passive | 双暗杠多选→自摸→2 胡流局查叫 | `kongs_multi_an`, `settled_selfdraw` | `miss suit=0` → … → 状态含 2 个 `kong_an`（未杠，改 `win`）→ `win`（自摸龙七对）→ `ai_step`×6 |
| `kong_transfer_11` / aggressive | 碰→补杠→补牌→杠上炮转移→3 胡 | `kongs_kong_add`, `after_kong_add`, `settled_kong_transfer` | `miss suit=2` → … → `pung`×2 → `kong_add tile=7` → … → 终局 |
| `kong_direct_79` / aggressive | 窗口直杠选项→`kong_direct` 执行→补牌 | `window_kong_direct`, `after_kong_direct` | `miss suit=0` → `discard`… → 窗口 `["pung","kong_direct","pass"]` → `act("kong_direct")` → 补到 `drawn=23` |
| `rob_kong_71` / aggressive | 抢杠胡+金钩钓+未胡带杠回看 | `settled_rob_kong`, `traces/rob_kong_visibility.json` | `miss suit=0` → `pung`×2 → `discard 10` 触发 AI 抢杠胡 → … → `kong_an tile=16` → … |
| `multi_ron_193` / passive | 一炮双响→海底捞月→点炮者做庄 | `settled_multi_ron`, `traces/multi_ron_visibility.json` | `miss suit=2` → … → 窗口 `win`（你与阿强同胡 8筒）→ `ai_step`×16 → 终局 |
| `settle_detail_27` / pig | 花猪+查叫+退杠分+1 家点炮胡（ledger 6 类） | `settle_detail` | `miss suit=2` → 全程不胡/不碰/不杠、保留万；`discard`×… → 终局（你放炮老周、你花猪、张姐未听、三妹听2番） |
| `liuju_95` / pig_claim | 0 胡纯流局：花猪+暗杠退分+查叫 | `settled_liuju` | `miss suit=0` → 保留条；`kong_an tile=16`；`discard`… → 终局 |
| `next_round_3` / passive | 流局 1 胡→轮庄→第 2 局累计 | `next_round`, `round2_settled` | 第 1 局 `miss suit=1` → `discard`… → 结算（小马做庄）；`next_round` → `miss suit=2` → … → 第 2 局结算 |
| `exchange_7` / passive, exchange_three=true | 换三张→定缺 | `exchange_open`, `exchange_done_miss` | `act("exchange", tiles="10,12,13")` → `miss suit=1` |
| `ai_only_window_20` / passive | ai_only 期间 `phase=window/window=null` | `traces/ai_only_phase_window.json` | `win` 后 `ai_step`（phase window, window null）→ `ai_step`（settled） |
| 往返核对（内部会话，不产出 state 文件） | save/load 各阶段；profile 重绑 | `traces/session_roundtrip.json`, `traces/window_resume_observed.json`, `traces/settlement_checks.json` | 见 §11/§9 |

### 16.3 自动核对结果（`capture_fixtures.py` 断言 + `traces/*.json`）

- `settlement_checks.json`：8 个 settled 样例全部 `passed:true`、`issues:[]`：ledger 汇总=delta=rows[].delta、零和、回看牌数公式全过、pigs/callers/no_call/wins 划分互斥且并集=四家、desc 全部符合规则、`liuju==(wins<3)`、`next_dealer` 规则全过。`multi_ron=true` 仅 `settled_multi_ron`。
- `session_roundtrip.json`：`mid_play.state_equal=true`、25 步每步相等、读档副本终局相等；`ai_only` 6 次 `ai_step` 输出全等、`loaded_has_settle=false`；`settled` 读档相等且 `rows/ledger` 相等、`next_round_equal=true`；`profile_rebase` 三项实测；`module_level` 全过（`load_session_accepts_data_dir=false` 为已知缺口）。
- `window_timeout.json`：fresh left=8、过期 left=0 仍 window、`act("pass")` 返回下一窗口 left=8（§7.4）。
- `window_resume_observed.json`：8→（原会话 2.3s）6；读档立即 8；+1.2s→7；pass 结果相等（§11.3）。
- `ai_only_hujia.json`：7 个状态（act win + 6 ai_step），逐拍可见事件见 §8.2。
- 生成脚本大小/路径：`ios/scripts/capture_fixtures.py`；总产物约 182 KiB；`README.md` 为人工说明，`--check` 不比对它。

### 16.4 给 Swift 模型/解码的提示

- 顶层 `State` 固定字段 + `settle: Settle?`；`window: Window?`、`last_discard: LastDiscard?`；`kongs: [KongOption]`；`actions: [String]`（可用 enum + unknown fallback）。
- `settle.delta`、`settle.callers` 的键是**字符串** `"0".."3"`；`rows`/`wins`/`ledger` 里是 int 座位；JSONDecoder 用 `[String:Int]` 或自定义 key 解码；写模型时注意 int/string 键差异。
- `players[].melds[].from` 对 `kong_an` 是 `0`（自己），不是 `-1`；`hand_count` 与 `hand` 长度在非终局不相等（drawn / 已胡）。
- 未知字段/未来版本：`contract_version` 校验 `"mobile-view/v1"`；忽略未知键以向前兼容；字段语义变更按 README 应升 `contract_version`。`state` 中无 `settle` 时用可选。
- 回看用 `rows` 原始顺序（座位 0..3）；显示排序按 `delta` 降序（Android 同）。`settle.wins` 顺序≠座位顺序。
- 牌 id → 牌面：`assets/tiles-v1/tiles.png` 9×3 网格（每格 180×240），行=花色 条/筒/万、列=点数 1–9（详见 `assets/tiles-v1/README.md`、`design/19-tile-asset-spec.md`）。`tile` 仅 0..26；`-1` 只作为「无」哨兵（`drawn/win_tile/win_from/window.from` 等），不要当牌面绘制。

---

## 17. 实测命令/证据摘要（可复跑）

```bash
cd /Users/lixiaobai/AIWork/mjpilot/mjpilot-ios-handoff-v0.7.0
PY=/Users/lixiaobai/AIWork/.venv-mjpilot/bin/python
$PY --version                       # Python 3.12.14
$PY ios/scripts/capture_fixtures.py --check   # check: compared=30 skipped_volatile=1 bad=0
shasum -a 256 -c SHA256SUMS | grep -c ': OK$' # 360（无 FAILED；既有源码/测试未改）
```

关键一次性探测（结果已写入 §7/§11/§14 与 traces；脚本已固化可复现部分）：

- `window.left` 时序：`state()` 轮询 `+0.00s→8, +1.22s→7, +2.41s→6, +6.02s→2, +8.43s→0`；过期后 `auto_step` → `你 碰 6万`（托管不是 pass）。
- `auto_step` 4 次重复：seed 3/4/7/15/191 出现 2–3 种不同 totals/步数；确定性策略两次运行 143/27/3/79 逐步相等。
- kong 错 tile：`kong_an tile=0 → ValueError: 0 号牌计数非法: -4`（state 不可再取）；`kong_an tile=18 → -2`；`kong_add tile=2 → 无新杠但收 3×1 贴杠分并补牌`；`tile=27 → IndexError` 状态未变。
- `next_round`：seed=3 第 2 局开局 `round=2,dealer=1,totals=[5,33,-19,-19],phase=miss,turn=1,actions=['miss'],hand=13,drawn=-1,players[1].hand_count=14`；第 2 局终局 `totals=[-5,43,-25,-13]`。
- `create_table` data_dir：不存在嵌套目录被自动创建并写 `ai_profiles.json`；`None`→TypeError；`''`→写入 cwd（已清理）；`/System/...`、`/dev/null/sub`、只读目录、普通文件作目录 → 均不抛错、仅内存档案（战绩不落盘）。
- `Table.from_state(raw, data_dir=new)` 后打完下一局：新目录无 `ai_profiles.json`；改写 raw `data_dir`+`profile_path` 后新目录有；`load_session(raw, data_dir=…)` TypeError。
- 换三张格式：`tiles` 字符串 CSV、带空格、中文逗号、list、tuple 均可；混花色→`Err(E_BAD_EXCHANGE)`；数量/超量/越界→对应 `Err`；`"abc"`→`ValueError`；错误后 state 不变。
- 抢杠/多响/杠上炮/花猪/查叫/退分：`settled_*` 的 `wins`/`rows`/`ledger` 与 `traces/*visibility*` 即证据；`settlement_checks.json` 逐项核对通过。

**未修改声明**：本次仅新增/修改 `docs/ios/state-matrix.md`、`ios/Fixtures/**`、`ios/scripts/capture_fixtures.py`（以及 `ios/Fixtures/README.md`，属 `ios/Fixtures/**`）；`mjpilot/` 既有源码/测试、`SHA256SUMS` 覆盖文件未动。
发现项（§14.1 kong tile 校验、§14.2 托管不可复现、§14.3 路径重绑）已先回报 lead；未自行改 core。若后续要修复，建议流程按 README：先在 `mjpilot/tests`/`tests/vectors` 加回归，再改 core 并升 `contract_version`（如涉及字段语义）。
