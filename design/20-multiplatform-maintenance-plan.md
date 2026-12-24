# 20 多端维护与 Android/CLI 可靠性计划（0.6.2 → 0.7.0）

> 状态：Phase 0 + Phase 1 已完成；Phase 2 iOS 已完成（0.7.0-ios.2，已归档）；鸿蒙待 DevEco/HarmonyOS 构建环境。
> 基线是已封板的 `v0.6.2-android.18`（提交 `c39c8e0`）；0.7.0 已在 main 发布（提交 `842e4f8`，标签 `v0.7.0`）；iOS 0.7.0-ios.2 已在 main 归档（标签 `v0.7.0-ios.2`）。
> 本文件不改 0.6.2 的封板标签；下一次正式发版从 `0.7.0` 开始。
> 当前优先级：**Android/CLI 已可靠；iOS 已完成并验证；鸿蒙仍需 DevEco/HarmonyOS 构建环境。**

## 0 结论

1. **源码层面 CLI 已同步**：CLI、Android 都使用根仓库的 `mjpilot/core`、`mjpilot/agents`；Android 通过 `sync_python.sh` 把同一份源码嵌入 APK，CLI 直接 import 同一份源码。
2. **不是所有 0.6.2 发布包都已同步**：`releases/v0.6.2/` 是较早的 Python/CLI 基础发行包；本次修复后的 CLI 包在 `releases/v0.6.2-android.18/` 中重新构建。使用 CLI 时应取这个最终归档，并重新安装，旧安装不会被自动替换。
3. **算法修复落到 core，CLI 就同步**；UI、日志、牌桌布局等只在 Android 的改动不属于算法层，CLI 不需要也不应包含。若发现任何规则/算分修复写在 `android_bridge.py` 或 Java 中，应先搬回 `mjpilot/core` 并补向量，而不是在 Android 里保留。
4. **可靠性优先的路线**：先完成 Phase 1（本文件 R1–R7），通过后才启动 iOS 和鸿蒙的 CPython 嵌入验证；鸿蒙验证不通过才考虑一次性迁移 C++ 核心，不在 ArkTS/Java 中复制算法。

## 1 现状核查

| 项目 | 当前事实 |
|---|---|
| 规则核心 | `mjpilot/core`，Python 标准库，约 2,113 行 |
| AI | `mjpilot/agents`，约 2,499 行 |
| CLI | `mjpilot/cli`，约 1,589 行，复用同一 Python 核心 |
| Android | Java 自绘 UI；Chaquopy 17.2.0 嵌入 CPython 3.12 |
| Android 复制方式 | `android/sync_python.sh` 从根目录复制 `__init__.py`、`android_bridge.py`、`android_online.py`、`core/`、`agents/`、`net/` |
| 测试 | 823 个 Python 测试；无语言无关 JSON 测试向量；无 Android/CLI 契约对照 runner |
| 最终 APK 核对 | `app.imy` 内 22 个 Python 模块的字节码签名与本仓库源码逐一一致（22/22） |
| 最终 CLI 包核对 | client/server/Windows 包内 `mjpilot/core/score.py` 与仓库 hash 一致 |
| 0.6.2 内 core 修复 | 包括杠上炮按“该次弃牌的胡牌者”转移、换三张、结算逐笔明细等；CLI 共用这些改动 |
| 未覆盖 | 核心仍直接使用 `time`、`agents/profiles.py` 仍有文件 I/O；无完整 save/restore 跨进程接口；无 `tests/vectors/`、无 CI 多端门禁 |

### 1.1 CLI 同步的结论

- 在仓库中直接运行 `python3 -m mjpilot`，或者使用 `releases/v0.6.2-android.18/` 的 `mjpilot-client-*.tar.gz` / Windows 包，**就是同一套修复后的算法**。
- 旧 `releases/v0.6.2/` 中的 CLI 包早于 Android 期间的算法修复；不要拿它做 0.6.2 最终回归。
- 本机如果曾经单独安装过 `mjpilot` 命令，需要重新从最终包安装；源码目录测试不会自动更新已安装副本。
- 明确不共享的部分：`GameView.java`、`MainActivity.java`、`DailyGameLog.java` 以及 `android_bridge._state()` 的展示字段。这些是 Android 适配层，不是算法。

## 2 不可变规则

- **算法只有一份**：所有规则、番型、计分、状态机、AI 决策都在根仓库 Python 核心；平台层不得复制。
- **平台层只做适配**：UI、输入、存储、网络生命周期、权限、日志、线程调度。
- **CLI 是算法回归台**：每个 core 改动都必须能被 CLI + 测试向量复现。
- **bug 先复现再修**：每个规则/算分 bug 必须新增一条 JSON 向量，修复前失败、修复后通过。
- **接口版本化**：UI 状态契约与完整存档分开版本；不能把内部对象直接暴露给平台。
- **0.6.2 不继续改**：后续修复进 0.7.x；热修必须从对应 tag 切分支并重新发版。

## 3 推荐路线与决策门

### Phase 1 之后才讨论的路线

- **默认路线 A**：Python 单核 + CPython 嵌入 iOS/鸿蒙；平台只写 UI/适配层。iOS 使用 CPython 静态嵌入；鸿蒙先验证 CPython 交叉编译与 NAPI 打包。
- **备选路线 B**：若鸿蒙 CPython 验证不通过，则把 core 一次性迁移到 C++（首选；Rust 需验证 OHOS 工具链）。迁移期 Python 作为对照 oracle，完成双跑后以 C++ 为唯一核心。
- **不作为主路线**：KMP 在鸿蒙没有无痛共享核心的成熟路径，容易演变为在 ArkTS 里再写一套规则。

**鸿蒙决策门（只有通过 Phase 1 才启动）**：在目标鸿蒙版本、目标架构、真机或官方模拟器上，能够 import Python 核心、运行一局、输出契约向量、打包 HAP、冷启动和包体可接受。任何一项失败，直接进入路线 B 评估；不在业务 UI 里放规则逻辑。

## 4 目标目录

保持 monorepo，先不搬现有 `mjpilot/core`：

```text
mjpilot/
  core/          # 纯规则；不 import time/os/open/socket/subprocess
  agents/        # AI；时钟、RNG、档案存储由外部注入
  net/           # 与服务器通信的共享协议层
  bridge/        # 新增：稳定 JSON 接口，平台唯一入口
  cli/           # 参考实现与调试工具
tests/vectors/   # 新增：语言无关 JSON 向量
ci/              # 新增：core/cli/android 检查脚本
android/         # Java UI + Chaquopy
ios/             # Phase 2 新增
harmony/         # Phase 2 新增
assets/          # 牌面素材与旧版备份
docs/            # 契约、ADR、清单
```

## 5 分阶段计划

### Phase 0：基线固定（0.5 天）

- [ ] 确认 `v0.6.2-android.18` 标签和归档不再修改。
- [ ] 从该 tag 创建开发工作分支；不覆盖封板 tag。
- [ ] 记录当前 CLI 最终安装包来源：`releases/v0.6.2-android.18/mjpilot-client-0.6.2.tar.gz` 与 Windows 包。
- [ ] 在 README 或 `docs/` 写明：0.6.2 的最终 CLI 包以最终归档为准，旧 `v0.6.2` 目录只作历史存档。
- **验收**：新分支基线可运行全部 823 测试；旧 tag 不变。

### Phase 1：Android/CLI 可靠性（P0，先做）

以下 R1–R7 是 iOS/鸿蒙开工的硬前置。

#### R1 核心边界清理

涉及：`mjpilot/core/state.py`、`mjpilot/agents/rule_ai.py`、`mjpilot/agents/profiles.py`。

- [ ] 注入 `Clock`：`Game` 的响应窗口和 `RuleAI` 的决策预算不再直接 import `time`；CLI、bridge、测试分别传入真实时钟/假时钟。
- [ ] 注入 `Random`：`Game` 支持显式 rng，默认构造保留 seed 行为；AI 已有 rng 注入，统一文档。
- [ ] 拆分档案存储：`agents/profiles.py` 只保留档案模型/纯逻辑；文件读写移到 `mjpilot/store` 或平台提供的 `ProfileStore`；Android/CLI 显式传路径。
- [ ] 固定 RNG/版本说明：在文档中写明 Python 3.12 `random.Random` 是当前随机契约；若将来迁 C++，必须移植或升级契约。
- **验收**：
  - `grep -R "import time" mjpilot/core` 为 0；core 无 `open(`、`socket`、`subprocess`。
  - 用 fake clock 能单测响应窗口倒计时；现有 823 测试仍通过。

#### R2 抽出通用移动 bridge

涉及：`mjpilot/android_bridge.py`、`mjpilot/android_online.py`、`android/sync_python.sh`、Android `MainActivity`。

- [ ] 新增 `mjpilot/bridge/session.py`（或 `mjpilot/bridge/__init__.py`），提供 `MobileSession`，概念接口：
  ```text
  create_session(options) -> {contract_version, core_version, state}
  act(session_id, action) -> state
  auto_step(session_id) / ai_step(session_id) -> state
  next_round(session_id) -> state
  state(session_id) -> ui state
  ```
- [ ] 返回状态统一带 `contract_version: "mobile-view/v1"` 与 `core_version`。
- [ ] `android_bridge.py` 先做兼容 shim，内部转调新 bridge；不立即删除旧接口。
- [ ] `debug_preview` 从生产 bridge 移到 debug 模块；Android debug 构建继续可用。
- [ ] `sync_python.sh` 增加 `bridge` 包；Android 构建后校验 `app.imy` 中核心模块与仓库一致。
- **验收**：Android 旧调用全部可用；debug/release 构建成功；新增 bridge 有独立契约测试。

#### R3 完整存档/恢复接口

- [ ] 定义 `Game.save_state()` / `Game.from_state()`（带 `state_version`），保存牌墙、手牌、副露、牌河、窗口状态、结算账本等；至少让“保存→恢复→继续出牌”得到同一结果。
- [ ] 完整状态只通过受信 bridge 返回，不与 UI 的 `ui_state` 混用；完整状态含未公开手牌，不进入调试日志/截图。
- [ ] 为 save/restore 增加往返测试和“恢复后继续打一局”测试。
- **验收**：随机抽取 20 个中局状态保存/恢复后，后续动作序列结果一致。

#### R4 建立语言无关测试向量

- [ ] 新增 `tests/vectors/`：`schema.json`、`rules/`、`regressions/`、`games/`。
- [ ] 从现有测试导出首批向量，覆盖：杠上炮多家胡、流局查叫、花猪、一炮多响、换三张、结算明细、窗口过期、非法动作。
- [ ] 每条向量包含 `schema`、`id`、`core_version`、`rule_set`、`rng_version`（涉及随机时）、`input`、`expected`。
- [ ] 提供 Python runner（CLI 可直接调用）和 JSON schema 校验。
- **验收**：首批至少 50 条向量全部通过；每个已知 bug 至少 1 条回归向量；向量比较使用规范化 JSON。

#### R5 CLI/Android 对照与回归

- [ ] CLI 增加向量模式（例如 `python3 -m mjpilot.tests.vectors` 或 CLI 子命令），CI 第一条命令运行它。
- [ ] Android debug 增加自检入口：通过 Chaquopy 调用同一个向量 runner，把结果写入调试文件或 logcat；宿主机脚本检查退出码/结果。
- [ ] 对照同一 `seed` + 动作序列：CLI/core 与 Android bridge 的 `ui_state` 和最终结算一致。
- [ ] 保留并扩展现有 `test_android_bridge.py`、`test_android_online.py`。
- **验收**：至少 20 局固定 seed 对照 0 差异；APK 内 22 个 Python 模块与源码一致。

#### R6 随机与不变量测试

- [ ] 新增 `tools/fuzz_games.py` 或测试：随机生成合法动作，跑固定数量牌局（首期 1,000 局，可配置）。
- [ ] 不变量：初始牌数 108；每家手牌/副露不超过合法数量；总分守恒为零；结算后 `settle` 明细求和等于 delta；结束状态不能继续动作；不抛未处理异常。
- [ ] 对已知高风险规则（杠上炮、一炮多响、流局查叫、花猪、换三张）增加定向生成。
- **验收**：1,000 局无崩溃、无不变量失败；失败时输出 seed 和动作序列，可直接转成向量。

#### R7 安装包与端到端验证

- [ ] 用 `deploy/build_packages.sh` 重新构建 CLI 三包，包内核心 hash 与仓库一致。
- [ ] 在干净临时目录安装 CLI 包，运行 `mjpilot --version`、固定 seed 完整对局、向量模式。
- [ ] 构建 Android debug，模拟器/真机安装启动，完成一局；确认最终版本、日志和结算正常。
- [ ] 检查 Java 与 `android_bridge.py` 是否有规则/算分逻辑；发现即移回 core + 加向量。
- [ ] 运行 `python3 tools/changelog.py check` 与全部 Python 测试。
- **验收清单**（全部通过才能进入 Phase 2）：
  - 823 测试 + 新向量/新测试全绿；
  - 1,000 局不变量测试通过；
  - CLI 干净安装可用；
  - Android debug 完整对局通过；
  - CLI 与 Android 对照 0 差异；
  - 旧封板 tag 未改动，变更记录完整。

### Phase 1 建议排期（1 名开发者，按顺序执行）

| 任务 | 预计工作量 | 依赖 | 主要产出 |
|---|---|---|---|
| R0 基线固定 | 0.5 天 | 无 | 0.7.0 开发分支/基线记录 |
| R1 核心边界清理 | 2 天 | R0 | Clock/RNG 注入、ProfileStore、边界检查 |
| R2 通用 bridge | 2 天 | R1 | `mjpilot/bridge`、Android 兼容 shim、debug 迁移 |
| R3 存档/恢复 | 1 天 | R1、R2 | `save_state`/`from_state` 及往返测试 |
| R4 测试向量 | 2 天 | R1、R2 | `tests/vectors`、schema、runner、首批 50 条 |
| R5 CLI/Android 对照 | 1.5 天 | R4 | 双端向量 runner、20 局对照、debug 自检 |
| R6 随机/不变量 | 1 天 | R4 | 1,000 局 fuzz、失败最小化脚本 |
| R7 安装包/E2E | 1.5 天 | R2–R6 | 干净安装、Android 完整对局、验收报告 |

合计约 **10–12 个工作日**。若 R1/R2 触发大范围改动，先保 R4–R7 的验证能力，再拆小 R1/R2，不要把 iOS/鸿蒙排进同一迭代。

### Phase 2：iOS / 鸿蒙运行时验证（Phase 1 通过后）

#### iOS（已完成，0.7.0-ios.2）

- [x] 在 macOS/Xcode 构建环境验证 CPython 嵌入；实际采用 Python-Apple-support 3.12-b15 的 **动态 `Python.framework` + 12 个扩展 dylib**（设备 arm64 + 模拟器通用），不是静态库。
- [x] Swift/Objective-C++ 调用 `mjpilot.bridge`；53 条向量、bridge smoke、固定 seed 对局、冷恢复均通过。
- [x] 测量冷启动、包体、内存；验证文件沙盒/进程终止后的冷恢复；**系统级锁屏/后台挂起/网络切换仍未测**。
- [x] SwiftUI 完整单机 UI；规则/番型/计分/状态机/AI 仍全部在 Python。
- **验收**：模拟器（iPhone 18 Pro / iOS 27.3）与真机（iPhone SE 2 / iOS 26.6.1）启动、53/53、真实触摸多局、结算/回看、冷恢复通过；详见 `docs/ios/` 与 `RELEASE-NOTES-0.7.0-ios.2.md`。
- **发布**：`0.7.0-ios.2`，标签 `v0.7.0-ios.2`，归档 `releases/v0.7.0-ios.2/`（APK 不适用；含 IPA、两个 deb、源码交接包、校验）。

#### 鸿蒙

- [ ] 在 DevEco/HarmonyOS 构建环境验证 CPython 交叉编译、HAP 打包、NAPI 调用、真机启动。
- [ ] 运行同一批向量与固定 seed 对局。
- [ ] 做“通过/不通过”决策记录；不通过则启动 C++ 核心迁移评估。
- [ ] 通过后 ArkTS 只写 UI/输入/存储/生命周期/网络适配；不写规则。
- **验收**：鸿蒙测试入口跑向量全部通过；决策记录落盘。

### Phase 3：正式三端开发（仅在 Phase 2 结果明确后）

- [ ] iOS/鸿蒙薄壳接入 `bridge` 的 UI 契约。
- [ ] 三端跑同一批向量；平台发版 manifest 记录 core 版本。
- [ ] 新增平台只改适配层；core bug 一律走“复现→向量→修 core→三端回归”。
- [ ] 若走 C++ 迁移：先冻结向量→Python/C++ 双跑→切换唯一核心→收口，不允许长期双实现。

## 6 测试向量规范（草案）

```text
tests/vectors/
  schema.json
  rules/score.kong_transfer.multiwin.json
  rules/score.liuju.check_call.json
  rules/score.liuju.pig.json
  regressions/<issue>-<name>.json
  games/seed-12345-normal.json
```

规则向量字段示例（字段名以最终实现为准）：

```json
{
  "schema": "mjpilot.vector/v1",
  "id": "rules/score.kong_transfer.multiwin",
  "core_version": "0.7.0",
  "rule_set": "sichuan_v7",
  "rng_version": "python3.12-random",
  "kind": "rule",
  "input": {
    "winners": [],
    "kong_log": [],
    "rules": {}
  },
  "expected": {
    "delta": {},
    "items": []
  }
}
```

要求：

- 比较前对 JSON 做规范化（键排序、整数/布尔类型一致）。
- 涉及随机的向量记录 `rng_version`；换语言实现核心之前必须先解决 RNG 兼容。
- 向量的期望值由**一个权威实现**生成；修 bug 时先加失败向量，再改 core。
- 平台测试只读同一批文件，不在平台内维护另一套测试数据。

## 7 版本与发布

- 0.6.2：永久封板，tag `v0.6.2-android.18`；不再改算法。
- 下一阶段：开发版本 `0.7.0`；核心发版打 `core-v0.7.0`（或团队确认的等价标签）。
- 平台版本保留现有风格：`0.7.0-android.N`、`0.7.0-ios.N`、`0.7.0-harmony.N`；每个发布说明记录依赖的 core 版本与契约版本。
- 每个平台/agent 的 `changelog.jsonl` 条目增加 `area` 区分 `core`、`bridge`、`android`、`ios`、`harmony`。
- 发布包仍归档到 `releases/`；CLI 与 Android、iOS、鸿蒙各自有 manifest 和 SHA256。
- 当前 CLI 使用说明必须指向 `releases/v0.6.2-android.18/` 的最终包，不能引用旧 `releases/v0.6.2` 作为最终版。

## 8 风险与边界

- **鸿蒙 CPython 嵌入未验证**：这是最大技术不确定项；Phase 2 之前不承诺；需要 DevEco/HarmonyOS 构建环境和真机。
- **iOS 构建环境**：当前 Linux 工作区只能完成 Python/Android 部分；iOS 的 CPython 嵌入与 Xcode 验证必须在 macOS 构建机进行。
- **随机一致性**：Python `random.Random` 的序列是当前契约的一部分；迁 C++ 前必须验证或升级。
- **完整存档的隐私**：`save_state` 包含对手手牌，只能由平台沙盒存储，不能进入 UI 状态、调试日志截图或网络请求。
- **核心边界清理会触碰热路径**：R1 必须配假时钟/假存储单测；每一步保持现有 823 测试全绿。
- **网络层**：`mjpilot/net` 是共享协议/客户端层，不强行塞进纯 core；如果未来改用 C++，协议也必须有 JSON/二进制向量测试。

## 9 第一个迭代的 Definition of Done

- [ ] 不改变 0.6.2 tag；新工作基于 0.7.0 开发分支。
- [ ] CLI 源码与最终发行包都包含最新 core；旧安装有明确重装说明。
- [ ] R1–R7 全部验收通过。
- [ ] `tests/vectors/` 至少 50 条并有三端可复用的 runner。
- [ ] Android 与 CLI 对照 20 局无差异；APK 核心模块与源码一致。
- [ ] 1,000 局随机不变量通过；CLI 干净安装通过。
- [ ] 明确记录鸿蒙/ iOS 下一步验证，不在 Android/CLI 可靠性未达标前写平台算法。

---

**执行顺序一句话：先把 Python core 收回单一真源，把 bridge 和 JSON 向量立起来，用 CLI 与 Android 做双端对照并跑完 1,000 局不变量；通过之后，再让 iOS/鸿蒙验证 CPython 运行时，鸿蒙不通过才考虑 C++ 单源迁移。**


## 10 执行进度（2026-12-23）

- [x] R1：`Game`/`RuleAI` 时钟注入；`Game` 支持显式 `rng`；档案 I/O 移到 `mjpilot/store/profiles.py`（保留 `agents.profiles` 兼容入口）；核心静态边界测试通过。
- [x] R2：新增 `mjpilot/bridge`（`mobile-view/v1`、`contract_version`/`core_version`），`android_bridge.py` 改兼容壳；`debug_preview` 移出生产 bridge；`sync_python.sh` 已同步 `bridge/platform/store/contract.py`。
- [x] R3：`Game.save_state()`/`Game.from_state()` 完整状态（含窗口剩余时间），以及 `Table.save_state()`/`from_state()`（含档案、AI RNG/风格参数）会话存档；20 局中局与 3 轮 recovered 续局回归通过。
- [x] R4：`tests/vectors/` 53 条（50 局完整动作+3 条规则向量），`tests/run_vectors.py`/`mjpilot.contract` runner；已接入 unittest。
- [x] R5：CLI `mjpilot vectors` 跑 53/53；Android debug `--ez selftest true` 跑 53/53 + `bridge_smoke`；CLI 干净安装后默认目录跑 53/53；serve 启动器行为已复核。
- [x] R6：`tools/fuzz_games.py --count 1000 --seed 9000` 通过；小规模 smoke 进入测试。
- [x] R7：工作区最终 **838 tests OK（1 skipped）**；129（Python 3.10.12）**838 tests OK（13 skipped）**；53 向量通过；CLI 本机与 129 干净安装后默认向量通过；Android debug 自检 53/53 + bridge smoke；0.7.0 已发布。
- [x] 额外发现并修复：CLI/Windows 启动器 `--auto-log` 吃掉子命令的问题（`--auto-log=` 修复）；debug 预览倒计时不再发送无效 pass。
- [x] Phase 2 iOS：CPython 嵌入、模拟器/真机完整流程、发布包已完成（0.7.0-ios.2；见 `docs/ios/`）。
- [ ] Phase 2 鸿蒙：CPython/ArkTS 路线、HAP、NAPI 与真机验证（需要 DevEco/HarmonyOS 环境；Linux/129 不能替代）。
- [x] Table 会话存档（`save_session`/`load_session`）已补；`0.7.0` 版本号、changelog、归档、提交与 tag `v0.7.0` 完成。

本轮验证命令：

```bash
python3 -m unittest discover -s mjpilot/tests -t .   # 834 OK, 1 skipped
python3 tools/fuzz_games.py --count 1000 --seed 9000 # 1000 games ok
python3 tests/run_vectors.py                          # 53 passed
```

129 复验：`tar` 同步完整源码到 `/tmp/mjpilot-phase1`（不覆盖生产进程），
Python 3.10.12 下 838 tests / 53 vectors 全过；CLI 0.7.0 干净安装后默认 53 vectors 通过。


## 11 0.7.0 发布记录

- 项目版本：`0.7.0`；Android：`0.7.0-android.1`（versionCode 19）；标签：`v0.7.0`。
- 最终归档：`releases/v0.7.0/`（APK、源码快照、Python 三包、素材包、MANIFEST、SHA256SUMS、RELEASE_NOTES）。
- 本机：838 tests OK（1 skipped）；129：838 tests OK（13 skipped）；53 向量；1000 局 fuzz；Android debug selftest 53/53 + bridge smoke。
- 后续：iOS Phase 2 已完成（见第 12 节）；鸿蒙 Phase 2 仍需 DevEco/HarmonyOS 构建与真机环境。


## 12 iOS 0.7.0-ios.2 集成记录（2026-12-24）

- 来源：Mac mini 的 dsh desktop 交付；工作区根为 `mjpilot-ios-handoff-v0.7.0`；完整工作区归档为 `releases/v0.7.0-ios.2/mjpilot-ios-handoff-v0.7.0-ios.2.zip`。
- 集成：原样保留 `ios/`、`docs/ios/`、`design/21-ios-ux-spec.md`；不修改任何 Python 核心/Android/iOS 代码。新增根级发布说明与 iOS 归档，更新 README/RELEASES/本计划。
- 核心/契约：`0.7.0` / `842e4f8` / `v0.7.0`，`mobile-view/v1`；原始交接包 `SHA256SUMS` 仍为 360/360（设计文件名在 Mac zip 中为 MacRoman 编码，合并时保留仓库原有中文设计文件名）。
- 发布：`0.7.0-ios.2`（bundle `com.mjpilot.ios`，build 2，arm64，iOS ≥ 16.0）；归档 `releases/v0.7.0-ios.2/`；标签 `v0.7.0-ios.2`。
- 验证摘要：本机 Python 侧 838 tests / 53 vectors / 1000 fuzz；Mac：模拟器全量 UI 3 tests / 0 failures / 153.456s；真机 `.1` 3 场景 0 failures + 53/53 + 冷恢复；`.2` Release 真机构建成功、静态 36/36、越狱包签名/格式/md5 校验通过；`.2` 真机复跑、越狱实机、TestFlight/App Store、联网对战未做。
- 文档：`ios/README.md`、`ios/CHANGELOG.md`、`docs/ios/HANDOFF-REPORT.md`、`docs/ios/RELEASE-VERIFICATION.md`、`RELEASE-NOTES-0.7.0-ios.2.md`。
