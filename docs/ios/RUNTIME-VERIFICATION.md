# iOS 模拟器运行验证（2026-12-24 追加）

> 对应构建：`0.7.0-ios.1`（历史功能验证；`0.7.0-ios.2` 复验见 [RELEASE-VERIFICATION.md](RELEASE-VERIFICATION.md)：模拟器全量 UI 3 tests / 0 failures / 153.456s，自动过 8.047s、ai_only 6 步 1.360s）
> 本文件保留 `.1` 的详细功能证据与截图；`.2` 行为相同，仅版本号/build 与发布文档/打包调整。
> 环境：Xcode 27.3（27C47）· iOS 27.3 Simulator runtime（`27.3 - 24C64`）· iPhone 18 Pro（402×874 pt @3x，arm64）
> 真实 app 进程 · 真实 CPython 3.12.16（iOS 运行时实测；主机 macOS 为 3.12.10）· 真实触摸（XCUITest）· 真实 iOS 沙盒。**此前"iOS 运行时未验证"的阻塞已解除。**
> **真机（iPhone SE 2 / iOS 26.6.1）验证见 [DEVICE-VERIFICATION.md](DEVICE-VERIFICATION.md)**；本文档覆盖 iPhone 18 Pro / iOS 27.3 模拟器。
> 第二轮补测（16:18–16:34）：等待 8 秒自动过、`ai_only` 逐张推进、自摸、结算详情/终局回看、换三张、暗杠全部在模拟器上实际跑通；完整 UI Test target **3 tests / 0 failures / 149.05s**。

## 0. 结论

| 项 | 结果 | 证据 |
|---|---|---|
| 真实 iOS 模拟器启动 App | **PASS** | `sim-01-home.png`、`mjpilot-game.log` 的 `APP_START` |
| iOS 上 CPython 初始化 + `import mjpilot` | **PASS** | `selftest.json`：`ok:true, passed:53, failed:0, bridge.ok:true`；`runtime-info.json` |
| `.fwork` 动态扩展实际加载 | **PASS** | `runtime-info.json` 的 `extension_modules` 含 `_bisect,_bz2,_json,_lzma,_opcode,_random,_sha2,math,zlib` 等；53 条向量与 bridge 均执行成功 |
| 真实触摸完整对局 | **PASS（3 场景）** | 16:18 后补测：`testWindowTimeoutAndAiOnly`（seed95）、`testExchangeAndSelfKong`（seed11）、`testHomeAndGameplay`（seed143）；全量 UI Test **3 tests / 0 failures / 149.05s**（`xcodebuild-uitest-all.log`） |
| 响应窗口：点击过 / 点击胡 | **PASS** | 点击「过」：seed95 窗口 `pung,pass` 手动点过；点击「胡」：`testHomeAndGameplay` 全量运行的 `manualWindows=["pass","pass","pass","pass","pass","win"]`（seed143 第 6 个窗口点胡），随后结算成功 |
| 响应窗口：8 秒自动过 | **PASS（模拟器实测）** | seed95 首个窗口不点击：App 日志 `WINDOW_OPEN 16:23:54.014` → `WINDOW_TIMEOUT 16:24:02.059` → `ACTION pass 16:24:02.060`，**8.045s**；UI 轮询实测 6.84s 后离窗（检测延迟约 1.2s）；截图 `sim-09-window-countdown.png`（剩 7s，碰/过） |
| `ai_only` 逐张推进 | **PASS（模拟器实测）** | seed95 自摸后：`AI_ONLY wall=5` 于 16:24:16.593；6 次 `AI_STEP`（wall 4→3→2→1→0→0，间隔 0.209/0.297/0.203/0.296/0.224s）→ `SETTLED` 16:24:17.891，共 **1.298s**；截图 `sim-10-self-win-buttons.png`（胡/杠）、`sim-11-ai-only.png`（已胡其他玩家出牌中）；结果 `totals=[16,-3,-1,-12]` 与宿主 seed95/Fixture 一致 |
| 结算详情 / 终局回看 | **PASS（模拟器实测）** | XCUITest 点原生 `settle.detail` → `detail.back` 出现 → 点 `detail.review` → `review.back` 出现 → 返回摘要 → 点 `settle.next` 进入第 2 局；截图 `sim-12-settlement-selfdraw.png`、`sim-13-settlement-detail.png`、`sim-14-settle-review.png`、`sim-15-round2.png` |
| 换三张 / 暗杠 | **PASS（模拟器实测）** | seed11：首页点「换三张」→ 标签变「开」→ 选 3 张条（2/3 时确认按钮禁用）→ 确认 → 定缺 → 行牌 → 自回合点「杠」→ `kong_an tile=17` → 结算 `totals=[-2,0,1,1]` → 再来一局为第 2 局换三张；截图 `sim-16-exchange-select.png`、`sim-17-exchange-miss.png`、`sim-18-kong-meld.png`、`sim-19-exchange-settlement.png`、`sim-20-round2-exchange.png`；日志 `exchange-kong.log` |
| 结算 + 下一局 | **PASS** | 模拟器截图 `sim-05-settlement.png`；测试点击原生按钮 `settle.next` 后进入第 2 局（`phase=miss`） |
| iOS 沙盒写入 | **PASS** | 实际容器 `Application Support/MJPilot/{trusted_session.json, ai_profiles.json, evidence/{selftest,runtime-info}.json, logs/mjpilot-game.log}` |
| 杀进程后冷恢复 | **PASS** | `simctl terminate` 后重新 `simctl launch`；日志 `RESTORE round=2 phase=miss totals=[-24,9,6,9]`；`sim-07-cold-restore.png` 显示第 2 局定缺、累计分保留 |
| Release 构建也能运行 | **PASS** | `xcodebuild -configuration Release` BUILD SUCCEEDED；安装启动后 `RESTORE round=2` + `SELFTEST ok=true passed=53 failed=0`（`sim-08-release-launch.png`、`selftest-release.json`） |
| Xcode 工程可构建 | **PASS** | `xcodebuild ... build`（Debug/Release）BUILD SUCCEEDED；`xcodebuild build-for-testing` TEST BUILD SUCCEEDED；UI Test 通过 |
| 真机安装 / 运行 | **PASS（见 DEVICE-VERIFICATION.md）** | iPhone SE 2 / iOS 26.6.1；Personal Team 签名、安装、启动、自检 53/53、3 场景 XCUITest、冷恢复 |
| TestFlight / App Store | **未验证** | Personal Team 不支持；需付费 Apple Developer Program、Archive/审核 |
| 真实锁屏/系统后台挂起/网络切换 | **未验证** | 已测主动杀进程冷恢复；未做物理锁屏/系统内存回收/弱网场景 |

## 1. 环境与构建

用户完成 Xcode 首次配置后：

```text
xcodebuild -checkFirstLaunchStatus  -> 0
Xcode 27.3 (27C47)
xcrun simctl list runtimes -> iOS 27.3 (27.3 - 24C64) - com.apple.CoreSimulator.SimRuntime.iOS-27-3
booted device: iPhone 18 Pro (1CB9415A-AB34-4B3B-A8A7-36910150C728)
```

构建命令：

```bash
xcodebuild -project ios/MJPilot.xcodeproj -scheme MJPilot -configuration Debug \
  -destination 'platform=iOS Simulator,id=1CB9415A-AB34-4B3B-A8A7-36910150C728' \
  -derivedDataPath "$PWD/ios/Build/DerivedData" build
# -> ** BUILD SUCCEEDED **（xcodebuild-simulator.log）

xcodebuild ... -configuration Release ... build
# -> ** BUILD SUCCEEDED **（xcodebuild-release-simulator.log）；Release app 29.07 MB / 628 files（universal x86_64+arm64）

xcodebuild build-for-testing / test-without-building ...
# -> TEST BUILD SUCCEEDED；Executed 1 test, with 0 failures（xcodebuild-uitest-seed143.log）
```

- Xcode 末阶段脚本 `Process Python runtime` 实际执行成功：安装 stdlib、12 个扩展框架、原样 `mjpilot`、53 向量、28 牌面。
- `Assets.xcassets/AppIcon` 被 `actool` 正常编译（`AppIcon60x60@2x.png`、`Assets.car` 等）；Xcode 构建包含 AppIcon。
- 静态核验：Release 模拟器 App **36/36 PASS**（`xcode-release-verify/simulator-verify.txt`）。Debug App 含 Xcode 16+ 的 `MJPilot.debug.dylib` 调试动态库（主可执行是 stub），因此 `verify_ios_app.py` 的"单二进制 `_Py*` 未定义符号"模型不适用于 Debug；Release 与直接构建包均为单可执行，36/36。Debug 包的完整性由 `codesign --verify --deep --strict` 与实际启动/对局验证覆盖。直接 device/sim 构建复核仍 36/36。

## 2. 首次启动踩坑与修复（重要）

第一次启动（15:15）能进入首页，但日志写：

```text
[ERROR] bridge init: mjpilot_embed_init(): Py_InitializeFromConfig: failed to get the Python codec of the filesystem encoding [in init_fs_encoding]
```

原因：`ios/scripts/xcode_process_python.sh` 最初只从 `ios-arm64_x86_64-simulator/lib-arm64/python3.12` 复制 stdlib；而 Python-Apple-support 的 slice `lib-arm64/python3.12` 只含 `_sysconfigdata__ios_arm64-iphonesimulator.py` 与 `lib-dynload/`，公共标准库（`encodings`、`json` 等）在 **XCFramework 根的 `lib/python3.12`**。于是 `Py_Initialize` 找不到 `encodings/codecs`。直接构建脚本使用 `build_ios_bundle.py`（已复制公共 stdlib），所以不受影响；Xcode 路径是新写的脚本，首次真实启动才暴露。

修复：`xcode_process_python.sh` 改为 **公共 stdlib（`XCFW/lib/python3.12`）+ slice 的 `_sysconfigdata*.py` 与 `lib-dynload/*.so`→扩展框架** 合并安装到 `<App.app>/python/lib/python3.12`，与 `build_ios_bundle.py`/官方 `utils.sh` 布局一致。重新构建后同一模拟器启动：

```text
APP_START version=0.7.0-ios.1 core=0.7.0 level=normal exchange=false
SELFTEST ok=true passed=53 failed=0 bridge=ok
```

`runtime-info.json`：`mjpilot_version=0.7.0`、`filesystem_encoding=utf-8`、`executable=<...>/MJPilot.app/MJPilot`、`path` 含 `python/lib/python3.12`、`lib-dynload`、`app`；实际加载的 `extension_modules` 包含 `_bisect,_bz2,_json,_lzma,_opcode,_random,_sha2,math,zlib`（`_sqlite3/_datetime/_uuid` 等按需加载未出现在本次 imports）。`.fwork`/`@rpath` 的运行时加载因此得到实证。

## 3. 真实触摸 UI 测试（XCUITest）

新增 `ios/MJPilotUITests/MJPilotUITests.swift` 与工程内 UI Test target（`MJPilotUITests`，通过共享 scheme 运行）。牌桌是 Canvas 自绘：`GameTableView` 给 Canvas 加了 accessibility label/value（`phase/actions/drawn/hand/actionY/window/aiOnly/settled`），供 VoiceOver 与测试读取；首页/结算按钮为原生 SwiftUI Button（`home.start`、`settle.next`、`settle.detail`、`settle.review`、`settle.home` 等）。

测试逻辑：

1. 启动（清空旧安装/偏好）；等待 `home.start` 与 `契约自检通过` 文本（≠硬编码等待；53/53 实际断言）；
2. 读取 `home.start.frame` 反推安全区（实测 `window=402×874`、`u=1.005`、safeTop=60.0、safeBottom=34、DH=776.13），按同一 400 设计坐标公式计算触摸点；
3. 点 `home.start` → 画布状态变 `phase=miss`；
4. 点定缺中间「筒」→ 进入行牌；
5. 循环：`actions` 含 `discard` 时点最右手牌两次（选中上浮→再点打出）；`window=1` 时按固定顺序胡→杠→碰→过计算按钮位置，能胡则点胡否则点过；`aiOnly=1` 时等待 `ai_step`；`settled=1` 停止；
6. 若结算：断言 `settle.next` 存在→点击→等待第 2 局 `phase=miss`；保持前台供宿主截图。

结果：

- 首次运行（随机 seed=-1，清理安装）：`turns=16 sawOwnDiscard=true reachedSettle=true`，`Test Case ... passed (59.104 seconds)`，0 failures（`xcodebuild-uitest.log`）。
- 固定 seed=143（Debug 构建读 `MJPILOT_UI_SEED` 环境变量；正式包忽略）：`turns=15 sawOwnDiscard=true sawWindow=true reachedSettle=true`，结算 `liuju=true totals=[-24,9,6,9]`，点击再来一局后 `round2 phase=miss`，`passed (64.070 seconds)`，0 failures（`xcodebuild-uitest-seed143.log`）。
- 实际模拟器截图（从宿主 `simctl io screenshot` 抓取）：
  - [sim-01-home.png](evidence/ios-runtime/sim-01-home.png)：真实 CPython 自检 53/53。
  - [sim-02-miss.png](evidence/ios-runtime/sim-02-miss.png)：定缺。
  - [sim-03-table.png](evidence/ios-runtime/sim-03-table.png)：行牌中（自己回合）。
  - [sim-04-window.png](evidence/ios-runtime/sim-04-window.png)：响应窗口「老李打出 6 万 · 可以碰/杠/胡」；实际只显示可用「碰 / 过」，剩 6s，底部提示「请选择操作 · 或等待倒计时自动过」。
  - [sim-05-settlement.png](evidence/ios-runtime/sim-05-settlement.png)：本局结算摘要（流局查叫，花猪；四家牌面、累计分、下一局庄家「你」）。
  - [sim-06-round2-miss.png](evidence/ios-runtime/sim-06-round2-miss.png)：点击「再来一局」后的第 2 局定缺。
  - [sim-07-cold-restore.png](evidence/ios-runtime/sim-07-cold-restore.png)：杀进程重开后自动恢复第 2 局（累计分/庄家/手牌保留）。
  - [sim-08-release-launch.png](evidence/ios-runtime/sim-08-release-launch.png)：Release 构建安装后启动（恢复第 2 局，自检 53/53）。
  - 补测截图 `sim-09…20` 见 §3A（窗口倒计时、自摸按钮、ai_only、龙七对结算/详情/回看、换三张选择、暗杠副露、第 2 局换三张）。

> UI 测试中的触摸是 XCUITest 发往模拟器 App 的真实 UI 触摸/按压（非直接调用模型）；`SpatialTapGesture` 命中、原生按钮点击、结算按钮切换在模拟器上实际生效。为可测性增加的 accessibilityValue 不改变视觉或游戏逻辑。

## 3A. 补测记录（2026-12-24 16:18–16:34）

目标：补上首轮未逐一实测的路径。新增/扩展 `MJPilotUITests`：
- `testWindowTimeoutAndAiOnly`：seed=95、不主动杠、首个响应窗口**不点击**等 8 秒自动过、其余窗口手点「过」、自摸点「胡」、`ai_only` 等待、结算后走详情/回看/再来一局。
- `testExchangeAndSelfKong`：seed=11、首页开启换三张、选三张同花并确认、自回合有暗杠时点「杠」、结算后再来一局。
- `testHomeAndGameplay`：seed=143，通用冒烟（窗口点击过/胡、结算、下一局）。
- 每个用例启动时 `MJPILOT_UI_RESET=1` 清空存档/偏好/日志，互不污染；`MJPILOT_UI_SEED` 固定 seed（均仅 Debug 构建；Release/正式包忽略）。

### A. 8 秒自动过（seed=95，`timeout-ai.log`）

```text
16:23:54.014 [WINDOW_OPEN] round=1 left=8 actions=pung,pass
16:24:02.059 [WINDOW_TIMEOUT] remaining<=0 -> auto pass
16:24:02.060 [ACTION] name=pass tile=-1 suit=-1 tiles=0
```

- `WINDOW_OPEN → WINDOW_TIMEOUT = 8.045s`；随后 `ACTION name=pass` 由 AppModel 的 0.1s 定时器在剩余 ≤0 时自动发出，窗口关闭，状态变为自己回合 `actions=discard, drawn=25`。
- XCUITest 从首次观察到 `window=1` 到离窗实测 6.84s（轮询/触控等待有 1.2s 检测延迟，因此测试断言区间为 6.5–11.5s，实际以 App 日志 8.045s 为准）。
- 截图 `sim-09-window-countdown.png`：二娃打出 2 万，碰/过，剩 7s；测试未点任何按钮，倒计时结束后自动过。
- 首个窗口后另有两个窗口手点「过」（`manualWindows=["pass","pass"]`），验证手动响应也正常。

### B. `ai_only` 逐张推进（seed=95，`timeout-ai.log`）

```text
16:24:16.592 [ACTION] name=win tile=-1 suit=-1 tiles=0
16:24:16.593 [AI_ONLY] round=1 wall=5
16:24:16.660 [AI_STEP] round=1 wall=4 settled=false
16:24:16.869 [AI_STEP] round=1 wall=3 settled=false
16:24:17.166 [AI_STEP] round=1 wall=2 settled=false
16:24:17.369 [AI_STEP] round=1 wall=1 settled=false
16:24:17.665 [AI_STEP] round=1 wall=0 settled=false
16:24:17.889 [AI_STEP] round=1 wall=0 settled=true
16:24:17.891 [SETTLED] round=1 liuju=true totals=[16, -3, -1, -12]
```

- 自摸后 `ai_only` 持续 **1.298s**，共 **6 次 `AI_STEP`**，相邻间隔约 0.20–0.30s（约 200ms/步）；wall 5→4→3→2→1→0；最后一步 `settled=true`，`SETTLED totals=[16,-3,-1,-12]`，与宿主 seed95 流程与 `settled_selfdraw` Fixture 完全一致。
- 截图 `sim-10-self-win-buttons.png`（自摸时可点「胡/杠」）、`sim-11-ai-only.png`（自己与二娃已胡、其他玩家出牌中、手牌 14 张且胡牌张金框）、`sim-12-settlement-selfdraw.png`（龙七对自摸 + 查叫）。
- XCUITest 轮询 accessibilityValue 有延迟，只观察到 `ai_only` 末段约 0.21s（故断言仅要求捕获到状态）；逐张推进以日志时间戳为准。

### C. 结算详情 / 终局牌桌回看（seed=95）

- 点击原生按钮 `settle.detail` → 出现 `detail.back`（详情页）；截图 `sim-13-settlement-detail.png`（龙七对自摸逐笔、贴杠、点炮、查叫）。
- 点击 `detail.review` → 出现 `review.back`（终局牌桌回看）；截图 `sim-14-settle-review.png`（自己明牌+胡牌张「胡」角标、其他三家牌背+副露/胡牌张，自己“已胡”徽章，底部「返回结算」）。
- 点击 `review.back` → 回到摘要 → 点击 `settle.next` → 第 2 局 `phase=miss`；截图 `sim-15-round2.png`。三处断言均通过。

### D. 换三张 + 暗杠（seed=11，`exchange-kong.log`）

```text
16:26:51.210 [START_GAME] level=normal exchange=true seed=11
16:26:52.993 [ACTION] name=exchange tile=-1 suit=-1 tiles=3
16:26:54.059 [ACTION] name=miss tile=-1 suit=2 tiles=0
... 13 次 discard ...
16:27:17.776 [ACTION] name=kong_an tile=17 suit=-1 tiles=0
16:27:19.709 [ACTION] name=discard tile=10 suit=-1 tiles=0
16:27:19.716 [SETTLED] round=1 liuju=false totals=[-2, 0, 1, 1]
16:27:22.176 [NEXT_ROUND] from_round=1
```

- 首页点 `home.exchange` → 标签 `换三张：开`；开局 `phase=exchange, hand=14`；实际点选 3 张条（第 2 张后状态 `已选 2/3 · 条`、确认按钮灰不可点，截图 `sim-16-exchange-select.png`）→ 第 3 张 → 确认 → `phase=miss`（`sim-17-exchange-miss.png`）→ 点最少花色（万）定缺。
- 13 次出牌后，自回合（`actions` 含 `discard,kong_an`，`kongs=[kong_an:17]`）实际点「杠」→ `ACTION name=kong_an tile=17`；随后截到自己的暗杠副露（三张牌背 + 一张明 8 筒，手牌 10 张，`sim-18-kong-meld.png`）。
- 结算 `liuju=false totals=[-2,0,1,1]` 与宿主 seed11 流程一致；下一局仍是 `exchange_three=true` 的换三张（手牌 14），`sim-19-exchange-settlement.png`、`sim-20-round2-exchange.png`。

### E. 全量 UI Test 结果

`xcodebuild test-without-building ... -only-testing:MJPilotUITests`（`xcodebuild-uitest-all.log`）：

```text
testExchangeAndSelfKong  passed (42.875 seconds)
testHomeAndGameplay      passed (48.124 seconds)   # manualWindows 含一次 win（点胡）
testWindowTimeoutAndAiOnly passed (58.056 seconds)
Executed 3 tests, with 0 failures (0 unexpected) in 149.054 seconds
```

其中 `testHomeAndGameplay` 的 `manualWindows=["pass","pass","pass","pass","pass","win"]` 证明**响应窗口点「胡」**也已在模拟器实际走通（随后正常结算）。加上 seed95 的点「过」与 8 秒自动过，响应窗口三条路径（手动过/手动胡/超时自动过）均已在 iOS 运行时验证。

### F. 本轮修复/增强

- `xcode_process_python.sh`：补装公共 stdlib（首次启动 `encodings` 失败根因）。
- `AppModel`：新增 `WINDOW_OPEN` / `WINDOW_TIMEOUT` / `AI_ONLY` / `AI_STEP` / `AUTO_STEP` 日志（不含手牌/存档）；Debug-only `MJPILOT_UI_RESET`（清存档/偏好/日志）与 `MJPILOT_UI_SEED`；reset 顺序提前到创建 GameLog 之前，修复重置后日志目录被删不重建的问题。
- `GameTableView` Canvas `accessibilityValue` 增加 `handTiles/missing/kongs`（均为玩家可见信息），供测试按实际手牌选择出牌；响应窗口提示、`ai_only` 提示/托管禁用为体验修正。
- `MJPilotUITests`：三场景通用驱动（计算安全区、交换选牌、按最少花色定缺、按 passive 策略出牌、窗口过/胡、自摸、暗杠、详情/回看/下一局）。

## 4. 冷启动恢复（实际模拟器）

1. UI 测试结束/App 终止时，受信存档位于 App 数据容器 `Library/Application Support/MJPilot/trusted_session.json`（实际文件存在；本次为 round 2、未结算、总计 `[-24,9,6,9]`、`phase=miss`）。
2. `xcrun simctl terminate`（或 XCUITest 自动终止）后再次 `xcrun simctl launch com.mjpilot.ios`；日志：

```text
[APP_START] version=0.7.0-ios.1 core=0.7.0 level=normal exchange=false
[RESTORE] round=2 phase=miss settled=false totals=[-24, 9, 6, 9]
[SELFTEST] ok=true passed=53 failed=0 bridge=ok
[APP_ACTIVE] round=2 phase=miss settled=false
```

3. `sim-07-cold-restore.png` 显示直接进入第 2 局定缺（而不是首页），庄家、四家累计分与手牌均恢复；`selftest.json` 仍为 53/53。证明 iOS 真实沙盒读写 + 路径重绑 + `load_session` 在 CPython iOS 上工作。

Release 构建安装后同样恢复成功，见 `mjpilot-game-release.log` 与 `selftest-release.json`。

## 5. 观测数据（仅作本次记录，不是性能验收）

| 项 | 观测 |
|---|---|
| Debug App（Xcode，模拟器） | 约 29 MB（`du -sh`；含 `MJPilot.debug.dylib`，630 files） |
| Release App（Xcode，模拟器） | 29.07 MB / 628 files（universal x86_64+arm64，含 x86_64 slice） |
| 直接构建 device | 20.08 MB / 623 files（arm64，ad-hoc） |
| 直接构建 simulator | 26.49 MB / 623 files（arm64，ad-hoc） |
| 模拟器进程 RSS（`ps -o rss`） | Debug 刚启动约 243 MB、稍后约 163 MB；Release 启动后约 235 MB；含模拟器宿主框架开销，**未做内存优化/泄漏测试** |
| 冷启动至 `SELFTEST` 日志落盘 | 约 0.22s（`simctl launch` 调用到日志出现，含 simctl 开销；不是首帧精确测量） |
| 完整 UI 对局耗时 | random seed 59.1s；seed143 64.1s（测试每步有等待/截图，非游戏速度基准） |
| 本地调试日志 | `mjpilot-game.log` 可见于实际容器；无 raw 存档/隐藏手牌输出 |

## 6. 仍未验证 / 不在本版范围

- **真机安装/运行**：已在 iPhone SE 2 / iOS 26.6.1 通过（见 [DEVICE-VERIFICATION.md](DEVICE-VERIFICATION.md)）；App Store/TestFlight 需付费账号/证书/隐私清单，仍未验证。
- **系统级前后台/锁屏**：XCUITest 终止后冷启动已验证；未在真机/模拟器上走物理 Home/锁屏/系统内存回收/网络切换，也未观测后台挂起保存（代码路径 `scenePhase` 已实现，但未做系统级实测）。
- **仍未在模拟器逐一实测的交互**：托管 `auto_step` 自动代打整局（代码路径已实现，但自动化未专门跑）；多杠选择面板（`kongs.count>1` 的选项点击；仅在宿主 Fixtures/截图验证，实机 seed11 是单暗杠）；响应按钮「碰」「杠」的点击（实机已测「过」「胡」；`碰/杠` 的 claim 动作由宿主/hit 测试覆盖）；换三张选牌的错误提示（跨花色/超过 3 张的 toast）；越界点击/连点防抖。
- **外围**：真机已通过（见 DEVICE-VERIFICATION.md）；上架未验证；系统级锁屏/物理 Home 后台挂起/网络切换未测；iPad/横屏/其他 iOS 版本未适配测试；音效/动画未做；未做 Instruments 性能/泄漏剖析（RSS/启动数据见 §5）。
- **联网对战**（阶段二未实现）；`_socket/_ssl/_hashlib` 未打包/未测；跨局历史回看未做。

## 7. 复跑命令

```bash
cd /Users/lixiaobai/AIWork/mjpilot/mjpilot-ios-handoff-v0.7.0
UDID=1CB9415A-AB34-4B3B-A8A7-36910150C728     # 或 xcrun simctl list devices available 里任一 iPhone

# 1) 构建（Debug；同时构建 UI Test）
xcodebuild -project ios/MJPilot.xcodeproj -scheme MJPilot -configuration Debug \
  -destination "platform=iOS Simulator,id=$UDID" -derivedDataPath "$PWD/ios/Build/DerivedData" build-for-testing
# 2) 清旧安装后跑真实触摸测试（seed143；截图可由宿主 simctl io 抓）
xcrun simctl uninstall "$UDID" com.mjpilot.ios || true
xcodebuild test-without-building -project ios/MJPilot.xcodeproj -scheme MJPilot -configuration Debug \
  -destination "platform=iOS Simulator,id=$UDID" -derivedDataPath "$PWD/ios/Build/DerivedData"
# 3) 启动并看真实容器日志/自检
xcrun simctl launch "$UDID" com.mjpilot.ios
DATA=$(xcrun simctl get_app_container "$UDID" com.mjpilot.ios data)
cat "$DATA/Library/Application Support/MJPilot/evidence/selftest.json"
cat "$DATA/Library/Application Support/MJPilot/logs/mjpilot-game.log"

# 4) Release 构建与安装（已实测）
xcodebuild -project ios/MJPilot.xcodeproj -scheme MJPilot -configuration Release \
  -destination "platform=iOS Simulator,id=$UDID" -derivedDataPath "$PWD/ios/Build/DerivedData" build
xcrun simctl install "$UDID" "$PWD/ios/Build/DerivedData/Build/Products/Release-iphonesimulator/MJPilot.app"
xcrun simctl launch "$UDID" com.mjpilot.ios
```

完整日志/结果：`docs/ios/evidence/ios-runtime/`（`xcodebuild-*.log`、`mjpilot-game*.log`、`selftest*.json`、`runtime-info.json`、`xcode-release-verify/`）。原始截图见同目录 `sim-*.png`。
