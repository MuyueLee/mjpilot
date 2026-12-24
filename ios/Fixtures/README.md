# ios/Fixtures — 真实 bridge 状态样例（mobile-view/v1）

本目录全部由 [`ios/scripts/capture_fixtures.py`](../scripts/capture_fixtures.py) 驱动真实
`mjpilot.bridge.Table` 对局生成；对局在临时 `data_dir` 中进行，对手是默认本地虚拟档案
（老李/小陈/阿强…），**不含任何真实玩家数据**。语义、边界、证据与 UI 规则见
[`docs/ios/state-matrix.md`](../../docs/ios/state-matrix.md)。

```bash
# 重新生成（约 12s，其中 ~8s 为真实等待超时观测）
/Users/lixiaobai/AIWork/.venv-mjpilot/bin/python ios/scripts/capture_fixtures.py
# 只校验：在内存重新生成并与磁盘逐 JSON 对比（0=一致）
/Users/lixiaobai/AIWork/.venv-mjpilot/bin/python ios/scripts/capture_fixtures.py --check
```

## 目录

- `*.json`（21 个）：每个文件是 **一次 bridge 调用的原始 state 对象**，字段零增删、零改写
  （仅 pretty-print）。可直接 `JSONDecoder().decode(State.self, from:)`。
- `index.json`：清单（seed / 策略 / 场景 / tags / 说明）、`--check` 与复现说明。
- `traces/`：实测轨迹与自动核对报告。外层包装是本脚本加的，`state` 字段仍是原始返回。
  - `ai_only_hujia.json`：胡牌后 `ai_only` → `ai_step`×6 → `settled` 的逐拍状态。
  - `ai_only_phase_window.json`：`ai_only` 时 `phase=="window"` 但 `window=null`、`actions=[]` 的反例。
  - `window_timeout.json`：真实等待 8s：`state()` 轮询 `left` 8→0 不推进；`act("pass")` 才前进。
  - `rob_kong_visibility.json` / `multi_ron_visibility.json`：抢杠胡 / 一炮双响发生瞬间的可见字段。
  - `session_roundtrip.json`：`save_session/load_session` 往返核对（中盘、`ai_only`、`settled`、`next_round`、`profile_path` 重绑）。
  - `window_resume_observed.json`：读档后窗口倒计时续走的墙钟观测（`volatile`，`--check` 跳过严格比较）。
  - `settlement_checks.json`：全部 settled 样例的 ledger/delta、回看牌数、描述、轮庄规则自动核对（全过）。
  - `action_log.json`：每个会话的完整调用序列（可据此重放）。

## 样例速查

> 共 21 个 state；`--check` 实测 `compared=30 skipped_volatile=1 bad=0`。

| 文件 | seed / 策略 | 场景 |
|---|---|---|
| `initial_miss.json` | 143 / passive | 定缺阶段初始状态：`phase=miss, actions=["miss"]` |
| `exchange_open.json` | 7 / passive, exchange_three=true | 换三张初始：`phase=exchange, actions=["exchange"]`，hand 14 |
| `exchange_done_miss.json` | 7 / passive | 换三张完成进入定缺：`phase=miss`，`message="换三张完成，进入定缺"` |
| `discard_turn_opening.json` | 143 / passive | 定缺后庄家起手 14 张直接打：`drawn=-1, hand=14` |
| `discard_turn.json` | 143 / passive | 普通自己回合：`drawn=12, hand=13`，`last_discard` 非空 |
| `window.json` | 143 / passive | 最全响应窗：`actions=["win","pung","kong_direct","pass"]` |
| `window_kong_direct.json` | 79 / aggressive | 窗口含直杠选项：`actions=["pung","kong_direct","pass"]`，`window={tile:19,from:1,left:8}` |
| `after_kong_direct.json` | 79 / aggressive | `act("kong_direct")` 后：meld→`kong_direct 2万`、补牌 `drawn=23`、`hand_count=11` |
| `kongs_multi_an.json` | 95 / passive | `kongs=[{kong_an,10},{kong_an,16}]` 多选（16 正是刚摸的 drawn） |
| `kongs_kong_add.json` | 11 / aggressive | 补杠选项：`kongs=[{kong_add,7}]`，已碰 8条后摸到第 4 张 |
| `after_kong_add.json` | 11 / aggressive | `act("kong_add", tile=7)` 后：meld→`kong_add`，补牌 `drawn=15` |
| `ai_only.json` | 143 / passive | 你点炮胡后：`ai_only=true, settled=false, actions=[]`，无 `settle` |
| `settled_hujia.json` | 143 / passive | 胡牌终局：你龙七对点炮 + 小马自摸 + 老李海底炮；ledger kong+win |
| `settled_selfdraw.json` | 95 / passive | 你自摸龙七对 + 二娃点炮；2 胡 → `liuju=true`，`callers` 查叫 |
| `settled_liuju.json` | 95 / pig_claim | 纯流局无人胡：你花猪+暗杠退杠分；小陈/二娃听牌、老李未听 |
| `settle_detail.json` | 27 / pig | 最全 ledger：kong/win/pig/call/kong_refund 六类；花猪+查叫+有一家胡 |
| `settled_multi_ron.json` | 193 / passive | 一炮双响：你与阿强同胡幺鸡 8筒；`next_dealer=2` 点炮者 |
| `settled_rob_kong.json` | 71 / aggressive | 抢杠胡：大刘抢三妹的贴杠 3筒；`wins[].types` 含 `抢杠胡` |
| `settled_kong_transfer.json` | 11 / aggressive | 杠上炮：`ledger` 含 `kong_transfer` 3 分转给胡家；你是未胡带杠 |
| `next_round.json` | 3 / passive | 流局 1 胡后 `next_round()`：round=2、dealer=1、totals 保留、hand 13、`turn=1` 但 `actions=["miss"]` |
| `round2_settled.json` | 3 / passive | 第 2 局终局：`settle.totals` 为两局累计；`settle.delta` 仅本局 |

> 这些样例里的「人」由脚本内确定性策略代打（见 `capture_fixtures.py` 顶部 `PASSIVE/AGGRESSIVE/PIG/PIG_CLAIM`），
> **不是** bridge 的 `auto_step` 托管（托管代理未播种、同 seed 不可复现，不能用来生成回归样例）。
> 抽取的每个状态都保留 bridge 原始全部字段；要裁剪给 Swift 模型时请以 `docs/ios/state-matrix.md`
> 的字段表为准，不要修改本目录里的原始 JSON。
