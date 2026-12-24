# mjpilot iOS 接手报告（0.7.0-ios.2）

> 交接快照：`mjpilot-ios-handoff-v0.7.0.zip`（mjpilot 0.7.0 / 提交 `842e4f8` / 标签 `v0.7.0`）
> 完成日期：2026-12-24 · 当前发布：`0.7.0-ios.2`（营销版本 `0.7.0`，build `2`，bundle id `com.mjpilot.ios`）；历史功能验证在 `0.7.0-ios.1` 完成
> 核心/契约：mjpilot `0.7.0` / `mobile-view/v1`，**未修改任何核心文件**；原包 `SHA256SUMS` 360/360 仍 OK。
> 发布版更新（2026-12-24 18:05–18:15）：版本升级为 `0.7.0-ios.2` / build `2`，重新生成 Xcode 工程（App + UI Test target 均写入 Team `89AFM7927F`），重打越狱/侧载安装包并清理工作区；`.2` 已复跑主机、直接/Release 静态核验（36/36）与模拟器全量 UI Test（3 tests / 0 failures / 153.456s，自动过 8.047s、ai_only 6 步 1.360s），越狱包校验通过；`.2` 真机复跑待新 iPhone（发布时旧机 unavailable）。详见 [RELEASE-VERIFICATION.md](RELEASE-VERIFICATION.md) 与顶层 `RELEASE-NOTES-0.7.0-ios.2.md`。
> 运行验证更新（2026-12-24 15:15–17:30，`.1`）：**模拟器与真机均通过**。模拟器（iPhone 18 Pro / iOS 27.3）：完整对局、8 秒自动过、`ai_only` 逐张推进、自摸、详情/回看、换三张、暗杠、冷恢复；**真机（iPhone SE 第二代 / iOS 26.6.1 / 375×667 小屏，Personal Team 签名）**：安装启动、CPython 自检 53/53、3 个真实触摸对局场景 0 failures、8.036s 自动过、6 次 `AI_STEP` 共 1.212s、换三张+暗杠+窗口点胡、冷恢复。详见 [RUNTIME-VERIFICATION.md](RUNTIME-VERIFICATION.md) 与 [DEVICE-VERIFICATION.md](DEVICE-VERIFICATION.md)。

## 0. 结论摘要

已在 `/Users/lixiaobai/AIWork/mjpilot/mjpilot-ios-handoff-v0.7.0` 解压交接包并完成接手：**原生 SwiftUI 单机版 iOS 客户端已实现，CPython 3.12 嵌入在主机真实运行通过、iOS 设备/模拟器 arm64 构建与静态核验通过**。

**Gate 状态更新：模拟器 PASS、真机 PASS；仅 TestFlight/App Store 未验证。** 初版交付时受 Xcode 许可/无 CoreSimulator 限制；用户完成 Xcode 首启、iOS 27.3 runtime 后，模拟器验证通过；用户配置 Personal Team（`89AFM7927F`）、连接 iPhone SE 2、开启开发者模式/UI 自动化并信任证书后，**真机签名构建、安装、启动、CPython 自检 53/53、真实触摸完整对局、结算/回看、冷恢复均通过**。真机为 375×667 小屏，25 张真机截图确认紧凑布局可用。全量 UI Test：模拟器 3 tests / 0 failures / 149.05s；真机 3 场景分别 71.9s / 60.2s / 54.5s，全部 0 failures。证据见 [RUNTIME-VERIFICATION.md](RUNTIME-VERIFICATION.md)、[DEVICE-VERIFICATION.md](DEVICE-VERIFICATION.md)、`docs/ios/evidence/ios-{runtime,device}/`。**仍未验证/未做**：TestFlight/App Store 归档审核（Personal Team 不支持）；系统级物理锁屏/后台挂起/网络切换；托管整局 `auto_step`、多杠选择面板、响应「碰/杠」点击、点炮/抢杠胡、换三张错误提示等少数交互未逐项实点；其他真机型号/旧系统/iPad/横屏与真机性能剖析未做。

| 维度 | 结论 | 证据 |
|---|---|---|
| 原包基线 | PASS：360/360 SHA256；838 tests OK（1 skipped）；53 vectors；Fixtures `compared=30 skipped_volatile=1 bad=0` | 本报告 §2 |
| Gate：CPython 主机真实运行 | PASS：CPython 3.12.10 + mjpilot 0.7.0；53/53 + bridge smoke；save/load 逐字节一致；跨进程恢复；并发无竞态 | [gate-spike.md](gate-spike.md)、`ios/spike/evidence/host/` |
| Gate：iOS 构建/链接/静态 | PASS：device arm64 与 simulator arm64 均构建；各 44/44 静态检查；最终 App 各 36/36 | `ios/spike/evidence/ios/`、`evidence/ios-app/` |
| Gate：iOS 模拟器实际运行 | **PASS（2026-12-24 15:15 后追加；16:18–16:34 补测）**：真实启动、CPython 53/53、XCUITest 真实触摸多局、结算/下一局、冷恢复、Release 启动；**自动过 8s、ai_only 逐张、自摸、详情/回看、换三张、暗杠、窗口点胡**均实测 | [RUNTIME-VERIFICATION.md](RUNTIME-VERIFICATION.md)、`evidence/ios-runtime/` |
| Gate：iOS 真机实际运行 | **PASS（2026-12-24 17:00–17:30）**：Personal Team 签名构建 → iPhone SE 2 / iOS 26.6.1 安装启动 → 自检 53/53 → XCUITest 3 场景真实触摸对局 0 failures（含 8s 自动过、ai_only、换三张+暗杠、窗口点胡/过、详情/回看）→ 冷恢复 | [DEVICE-VERIFICATION.md](DEVICE-VERIFICATION.md)、`evidence/ios-device/` |
| 越狱 / 侧载安装包 | **已打包（未在越狱设备实测）**：rootless/rootful `.deb` + ad-hoc `.ipa`；格式/签名/载荷校验通过；arm64、iOS ≥ 16.0 | [ios/Jailbreak/README.md](../../ios/Jailbreak/README.md)、`ios/Jailbreak/`、本报告 §3.4 |
| TestFlight / App Store | **未验证**：Personal Team 不支持；需付费 Apple Developer Program、Archive/导出、隐私清单与审核 | DEVICE-VERIFICATION §5 |
| 客户端功能（第一阶段） | 已实现：首页、定缺、换三张、出牌、碰/杠/胡/过、窗口超时、多杠、托管、ai_only、结算摘要/详情/回看、下一局、断点恢复、日志 | §4、§5 |
| 联网对战（第二阶段） | **未实现**；首页占位并提示后续开放 | §4.3 |
| 算法单一真源 | 保持：规则/番型/计分/状态机/AI 全在 Python；Swift 仅展示/输入/计时/存档；唯一布局/展示辅助不含计分 | §4.1、verify 的源哈希一致项 |
| 是否需要路线 B（C++ 核心） | 否（未触发）：主机已真实运行 CPython；iOS 二进制完成链接与符号闭合。运行时风险不等于需迁移核心 | §3.5 |

## 1. 接手工作的判断

`README-FIRST.md` 指定的任务：在安装 Xcode 的 Mac 上为 mjpilot 实现 **iOS 客户端**，用 Swift/UIKit 或 SwiftUI 做薄壳，复用 Python 算法核心；**不把规则、番型、计分、状态机、AI 复制到 Swift**。顺序：

1. 先跑基线（已完成，见 §2）。
2. 第一道 Gate：最小 iOS 工程嵌入 CPython 3.12，启动后 `import mjpilot`，跑 `contract.selftest(vectors)` 及 `bridge.create_table/auto_step/state/save_session/load_session`；模拟器与真机验证并记录冷启动/包体/内存/线程/沙盒/前后台；失败才评估路线 B。
3. 第一阶段功能：首页（难度、换三张开关）→ 单机完整对局（定缺→换三张→出牌→碰/杠/胡/过→结算）→ 结算摘要/详情/终局牌桌回看 → 断点/进程回收恢复（`save_session/load_session`，存档只进沙盒）→ 可选调试日志。
4. 第二阶段才是联网对战（本版未做）。

本次交付把 1、2 的**可验证部分**与 3 全部落地，并留下 2 的 iOS 运行时首验步骤与 4 的边界。

## 2. 基线复验

| 项 | 环境 | 结果 |
|---|---|---|
| 原包完整性 | `shasum -a 256 -c SHA256SUMS` | **360/360 OK**（新文件不在原清单内；原文件未改） |
| 全套 Python 单测 | 工作区 `.venv-mjpilot`（Python 3.12.14 + PyYAML；Apple `/usr/bin/python3` 因 Xcode 许可报 69，改用可用的 CPython 3.12） | **838 tests OK（1 skipped）**，约 45s |
| 向量 | `tests/run_vectors.py`、`python -m mjpilot vectors` | **passed=53 failed=0** |
| Fixtures 自检 | `capture_fixtures.py --check` | **compared=30 skipped_volatile=1 bad=0** |
| 环境 | Xcode 27.3（27C47），Swift 6.4.4；macOS 27.2.1 arm64；无 Xcode 许可/simctl/CoreSimulator | 见 `ios/spike/evidence/environment.txt`、`gate-spike.md` |

> 初始用无 PyYAML 的 Python 运行单测时，`test_rules`/`test_ui_audit` 有 3 个失败；安装 PyYAML 到独立 venv 后全绿，属测试环境依赖而非交接包缺陷（README 的 838 OK 基线成立）。

## 3. Gate 结果

### 3.1 主机真实 CPython 运行（PASS）

实际用 Python-Apple-support **3.12-b15 / CPython 3.12.10** 的 macOS `Python.framework`，以 isolated `PyConfig` 初始化解释器，真实加载交接包原样 `mjpilot`：

- C 探针 `probe_c`：`selftest={"ok": true, "passed": 53, "failed": 0, "failures": [], "bridge": {"ok": true}}`；`create_table` → `act("miss")` → `auto_step`×5 → `save_session` → `load_session` 状态逐字节+语义一致；`probe_c.result=PASS`。
- Swift 宿主 `MjpilotHost`（Swift → C 嵌入层 → CPython → bridge）：`HOST_GATE=PASS`、新进程 `HOST_RESTORE=PASS`；显式与包内默认 vectors 路径均 53/53；`save_session` 20 顶层键 / 34168 字符；新进程恢复后继续 `auto_step`；非法动作、坏存档、坏 vectors 均按预期报错且不破坏状态；后台 8×`auto_step` + 主线程 8×`state()` 并发 30s 内完成无死锁。
- 关键纠正：**3.12-b15 的 iOS 包不是静态库**，只有动态 `Python.framework`（device arm64 6.58MB + simulator 通用 13.25MB），无 `.a`；扩展模块是 dylib，按官方 `utils.sh` 约定转成 `Frameworks/<mod>.framework/<mod>` + `lib-dynload/<mod>.cpython-312-<platform>.fwork` + `.origin`。本工程使用 12 个扩展模块：`_bisect, _bz2, _datetime, _json, _lzma, _opcode, _random, _sha2, _sqlite3, _uuid, math, zlib`（硬依赖 `math/_random/_sha2/zlib/_sqlite3`）。
- 关键发现：仅靠 GIL 不能串行化整次 `auto_step`（CPython 会在长调用中途切线程，实测出现 `Err: 9条 不在手里` 等）；嵌入 C 层已用 `pthread_mutex` 串行化每次 C→Python 调用，并发实测通过。主工程使用同一份修复后的 `mjpilot_embed.c`。

详细 flags、资源布局、`PyConfig` 字段、签名/App Store 注意、14 项未验证点见 [gate-spike.md](gate-spike.md)。

### 3.2 iOS 构建 / 链接 / 静态核验（PASS）

本机 `xcodebuild`/`xcrun simctl` 不可用；直接用 Xcode toolchain 的 `clang`/`swiftc` 与直接路径工具完成构建：

| 产物 | 路径 | 结果 |
|---|---|---|
| Gate 探针 App | `.toolchain/build/ios/MjpilotGate.app`、`.toolchain/build/ios-sim/MjpilotGate.app` | device 44/44、simulator 44/44 静态检查 PASS；未实际启动 |
| **最终 App device** | `ios/Build/iOS/device/MJPilot.app` | **36/36 PASS**；20.08MB / 623 files；`Mach-O 64-bit executable arm64`，`LC_BUILD_VERSION platform 2, minos 16.0` |
| **最终 App simulator** | `ios/Build/iOS/simulator/MJPilot.app` | **36/36 PASS**；26.49MB / 623 files；`platform 7, minos 16.0` |

最终 App 的 36 项核验（`ios/scripts/verify_ios_app.py`，证据 `evidence/ios-app/{device,simulator}-verify.txt`）包括：arm64 Mach-O/平台/minOS；仅依赖系统框架 + `@rpath/Python.framework/Python`；唯一 `LC_RPATH=@executable_path/Frameworks` 且无绝对构建路径；30 个未定义 `_Py*` 全部由随包 Python.framework 导出；16 个 `_mjpilot_embed_*` 定义且无未解析；12/12 扩展框架为 arm64 dylib、bundle id 前缀 `com.mjpilot.ios.ext.*`、`.fwork↔.origin↔binary` 往返一致、无残留 `.so`；stdlib 已裁剪（无 test/tkinter/idlelib/unittest/ctypes 等）；`mjpilot` 核心与向量、Tiles（28 张）在包内；11 个核心文件 + 向量 schema 与交接包**逐字节一致**；Info.plist（bundle id、版本、build label `0.7.0-ios.1`、minOS 16.0、portrait、Dark、CFBundleSupportedPlatforms）；ad-hoc 签名 `codesign --verify --deep --strict` 通过（`Signature=adhoc, TeamIdentifier=not set`，**不是真机/上架签名**）。

### 3.3 运行验证：模拟器 PASS（15:15 后）；真机 PASS（17:00–17:30）

用户完成 Xcode 许可、`-runFirstLaunch` 与 iOS 27.3 runtime 下载后，实际执行并验证（完整记录见 [RUNTIME-VERIFICATION.md](RUNTIME-VERIFICATION.md)）：

- **构建**：`xcodebuild` Debug / Release 均 `** BUILD SUCCEEDED **`；`build-for-testing` `TEST BUILD SUCCEEDED`；Release 模拟器 App 36/36 静态核验、29.07 MB / 628 files（universal x86_64+arm64），AppIcon 由 `actool` 正常编译为 `Assets.car`。
- **首次启动踩坑并修复**：首次运行日志报 `Py_InitializeFromConfig: failed to get the Python codec of the filesystem encoding [in init_fs_encoding]`；根因是 Xcode 末阶段脚本只复制了 slice 的 `lib-arm64/python3.12`（sysconfigdata+lib-dynload），漏了 XCFramework 公共 `lib/python3.12`（encodings/codecs）。修复 `xcode_process_python.sh` 为“公共 stdlib + slice 数据”后重新构建，真实模拟器启动：`SELFTEST ok=true passed=53 failed=0 bridge=ok`；`selftest.json`、`runtime-info.json` 落在真实容器 `Application Support/MJPilot/evidence/`，`.fwork`/扩展模块 `_random/_sha2/zlib/_json/math/...` 实际加载。
- **真实触摸完整对局**：新增 `MJPilotUITests`（通过 scheme 构建运行）；XCUITest 在 iPhone 18 Pro（402×874，iOS 27.3）上实际点 `home.start` → 定缺 → 连续 15 次点手牌出牌 → 响应窗口（截图见 `sim-04-window.png`：老李打出 6 万，碰/过，剩 6s）→ 结算摘要 → 点「再来一局」→ 第 2 局定缺；`Executed 1 test, with 0 failures`（seed143 64.07s；随机 seed 另一次 59.10s、16 次出牌也通过，`xcodebuild-uitest.log`）。
- **冷恢复**：终止 App 后重新 `simctl launch`；真实容器存档恢复 round 2、phase miss、totals `[-24,9,6,9]`；日志 `RESTORE ...`，截图 `sim-07-cold-restore.png`；Release 构建安装后同样恢复 + 53/53（`sim-08-release-launch.png`）。
- **第二轮补测（16:18–16:34）**：seed95：首窗口不点击，日志 `WINDOW_OPEN 16:23:54.014 → WINDOW_TIMEOUT 16:24:02.059 → ACTION pass`（**8.045s**），截图 `sim-09-window-countdown.png`；自摸后 `AI_ONLY` → 6 次 `AI_STEP`（间隔 0.209/0.297/0.203/0.296/0.224s，wall 5→0）→ `SETTLED`（**1.298s**，totals `[16,-3,-1,-12]`）；截图 `sim-10-self-win-buttons.png`、`sim-11-ai-only.png`、`sim-12-settlement-selfdraw.png`；XCUITest 实际点 `settle.detail` → `detail.review` → `review.back` → `settle.next`（`sim-13/14/15`）。seed11：首页开换三张、选 3 张条确认、自回合点杠 `kong_an tile=17`、结算 `totals=[-2,0,1,1]`、第 2 局再换三张（`sim-16…20`、`exchange-kong.log`）。全量 UI Test **3 tests / 0 failures / 149.05s**；其中 seed143 的 `manualWindows` 含一次 `win`，证明窗口点胡实际走通。
- **包体/内存观测**：Debug/Release 均约 29MB（Debug 含 `MJPilot.debug.dylib`，Release 为 29.07MB/628 files universal）；模拟器进程 RSS 约 160–240MB（含宿主框架开销）；`simctl launch` 至 `SELFTEST` 日志约 0.22s（非首帧精确值）。仅作记录，未做性能验收/优化。

**真机验证（2026-12-24 17:00–17:30，完整记录见 [DEVICE-VERIFICATION.md](DEVICE-VERIFICATION.md)）**：

- 设备：iPhone SE（第二代，iPhone12,8，375×667pt 小屏），iOS 26.6.1；Personal Team `89AFM7927F`，证书 `Apple Development: lili.hw@gmail.com (6WLZG28D99)`；自动生成 `iOS Team Provisioning Profile: com.mjpilot.ios`。
- 签名构建：`xcodebuild -destination 'generic/platform=iOS' build` BUILD SUCCEEDED；`devicectl install` 成功；信任证书后启动成功。UI Test runner 通过 `DEVELOPMENT_TEAM=89AFM7927F -allowProvisioningUpdates` 自动生成 `com.mjpilot.ios.uitests.xctrunner` profile。
- 真机自检：`selftest.json` 53/53 + bridge；`runtime-info.json` 显示 **CPython 3.12.16**（iOS 运行时；macOS 主机为 3.12.10）、utf8、扩展模块 `_random/_sha2/zlib/_json/math` 等实际加载；启动→SELFTEST 约 0.56s（日志时间差）。
- 真机 XCUITest（3 场景全部 0 failures）：`testWindowTimeoutAndAiOnly` 71.914s（自动过 **8.036s**、`ai_only` 6 次 `AI_STEP` 共 **1.212s**、自摸、详情→回看→返回→第2局）；`testExchangeAndSelfKong` 60.229s（换三张选 3 条、`kong_an tile=17`、窗口点胡、15 次出牌、结算、第2局换三张）；`testHomeAndGameplay` 54.529s（14 次出牌、6 个窗口含点胡、结算、第2局）。
- 真机冷恢复：测试结束进程终止后重新 `devicectl process launch`；日志 `RESTORE round=2 phase=miss totals=[7,3,-7,-3]`、`SELFTEST 53/53`；完整存档只留设备沙盒，证据仅留脱敏 `trusted-session-meta.json`。
- 真机截图 25 张（750×1334，XCUITest 附件）：首页/定缺/换三张/牌桌/窗口/暗杠/自摸/ai_only/结算/详情/回看/第2局全部在 375×667 完整显示；未发现小屏截断/重叠。证据 `evidence/ios-device/`。

**仍未验证 / 未做（真机与系统级）**：

- TestFlight/App Store 归档、审核、隐私清单（Personal Team 不支持；需付费开发者账号/证书）；免费签名约 7 天到期。
- 实际系统锁屏、物理 Home 后台挂起、内存回收、网络切换未测（已验证进程终止→冷恢复）。
- 托管整局 `auto_step`、多杠选择面板（>1 选项）、响应「碰/杠」点击、点炮/抢杠胡、换三张错误提示等少数交互未在真机/模拟器逐项实点（宿主流程/Fixtures 已覆盖相关逻辑）；其他真机型号、旧 iOS 版本、iPad/横屏未测；真机性能/内存/FPS/温升未剖析。
- 早期 macOS 主机截图（`evidence/screenshots/`）保留作设计对照；真实模拟器截图为 `evidence/ios-runtime/sim-*.png`，真机截图为 `evidence/ios-device/device-*.png`。

### 3.4 越狱 / 侧载安装包（2026-12-24 17:56–17:58；已打包，未在越狱设备实测）

- 用户追加需求：给越狱机器一个安装包。新增 `ios/scripts/package_jailbreak.py`，以 Xcode **Release-iphoneos** 真机产物（优化二进制 + 编译后的 `Assets.car`/AppIcon，约 20.93 MB / 628 files）为输入，删除 Apple Development 签名、`embedded.mobileprovision`、调试动态库，逐层 ad-hoc 重签（`codesign --sign -`，无 Team/描述文件）。
- 产物 `ios/Jailbreak/`（`.2` 已重打并替换 `.1`；SHA256 见 `ios/Jailbreak/SHA256SUMS` 与 [RELEASE-VERIFICATION.md](RELEASE-VERIFICATION.md) §4）：
  - `mjpilot-ios_0.7.0-ios.2_iphoneos-arm64_rootless.deb` → `/var/jb/Applications/MJPilot.app`（rootless：Dopamine/palera1n rootless 等；`Architecture: iphoneos-arm64`）；
  - `mjpilot-ios_0.7.0-ios.2_iphoneos-arm_rootful.deb` → `/Applications/MJPilot.app`（rootful；`Architecture: iphoneos-arm`）；
  - `mjpilot-ios-0.7.0-ios.2-jailbreak.ipa` → TrollStore / AppSync / 越狱侧载（`Payload/MJPilot.app`，ad-hoc，无描述文件）；
  - `SHA256SUMS`、`manifest.json`、`verify/device-verify.txt`、`README.md`（安装/兼容性/重建说明）。
- 校验（`.2` 重打后复验）：ad-hoc App `verify_ios_app.py --slice device` **36/36 PASS**；IPA 解包后、两个 deb 解包后均通过 `codesign --verify --deep --strict`（`Signature=adhoc`, `TeamIdentifier=not set`，无 `embedded.mobileprovision`）；deb 为 `debian-binary` + `control.tar.gz` + `data.tar.gz`，`control` 含 `Version: 0.7.0-ios.2`、`Depends: firmware (>= 16.0)`，`postinst/postrm` 刷新 uicache，`md5sums` 628 项全部匹配；三包内 App 二进制一致。原始记录 `docs/ios/evidence/ios-release-0.7.0-ios.2/jailbreak-validation.txt`。
- 兼容性/限制：**仅 arm64、MinimumOSVersion=16.0**；普通未越狱 iPhone 不能安装；**未在越狱设备上实际安装/启动/对局**（本机无越狱设备）。iOS ≤ 15 的越狱机需另行评估降级部署目标（`SpatialTapGesture` 为 iOS 16 API，需替换；本机无旧系统 runtime，无法实测），尚未做。用户需告知越狱机 iOS 版本与越狱工具（rootless/rootful），以便选用对应包或调整。

### 3.5 路线 B（C++ 核心）决策

**未触发，不需要**。依据：主机 CPython 3.12 真实运行通过；iOS arm64 构建/链接/静态核验通过；追加的 iOS 模拟器真实运行（CPython 53/53、`.fwork` 加载、真实触摸完整对局、冷恢复、Release 启动）也已通过。剩余仅真机签名/上架与系统级场景，不是 CPython 嵌入方案不可行；迁移 C++ 反而会引入算法双源/RNG 兼容风险。

## 4. iOS 客户端实现

### 4.1 代码结构与算法边界

- 入口 `ios/MJPilot/App/MJPilotApp.swift`；`AppModel.swift` 负责页面切换、计时、动作编排、preferences、自动存档/恢复、生命周期、日志与自检结果发布。
- `BridgeService.swift` 是对局唯一入口：`createTable/act/autoStep/aiStep/nextRound/state/saveSession/loadSession/selftest`。`loadSession` 只在受信侧把 raw 中 `data_dir`/`profile_path` 重绑到当前沙盒（修 bridge 不重绑的缺口），不改其余状态。
- `Native/` 为 Gate 验证过的嵌入层（`mjpilot_embed.{h,c}`、`MjpilotRuntime.swift`、`mjpilot_embed_runtime.py`）。`mjpilot_embed_runtime.py` 只做转发，不含规则。
- `Models/GameModels.swift` 是 `mobile-view/v1` 的 `Codable` 映射与纯展示辅助：排名（delta 降序，同分按座位）、ledger 展示合并（按 方向+对方+reason）、牌名、番型说明文本等；**不做任何计分/番型/胡牌/状态判断**。
- `Theme/` 与 `Views/`：SwiftUI/Canvas 视图；命中/布局（`TableLayout.swift`、`TableRenderer.swift`、`SettlementViews.swift`、`HomeView.swift`、`RulesView.swift`、`GameTableView.swift`、`TileArt.swift`、`BackdropView.swift`）。
- 核心源未改；`mjpilot/` 下没有 iOS 专用规则分支；App 内核心由构建脚本从交接包**原样复制**，verify 逐字节哈希核对 11 个核心文件 + vector schema。

### 4.2 功能清单（第一阶段）

| 功能 | 状态 | 说明 / 对应 Android 参考 |
|---|---|---|
| 首页 | 已完成 | 牌扇 5 张万子、标题、单机对战；难度循环（简单/普通/困难，持久化）；换三张开关（默认关，持久化）；玩法说明；版本/核心/契约/自检状态。联网按钮保留视觉位置并标「敬请期待」，点击 toast 明确未开放。 |
| 定缺 | 已完成 | 面板显示条/筒/万张数；选择后 `act("miss", suit)`；底部放大两行手牌保持明亮；上方压暗；其他三家无缺门徽章（与初始状态一致）。 |
| 换三张 | 已完成 | `exchange_three=true` 时首局/每局初始 `phase=exchange`；三张同花色（可重复 id）、再点取消；选满 3 张才能确认；`act("exchange", tiles=...)` 后由 bridge 替三家选牌并进入定缺。 |
| 出牌 | 已完成 | 手牌单行（新摸牌右侧留缝+金描边）；点选上浮 8u 金框，再点打出；`drawn=-1` 庄家起手 14 张也支持；重复牌按槽位 index 区分。 |
| 响应窗口 | 已完成 | `window != nil` 且 `actions` 有 `pass` 才弹；按钮固定顺序 胡→杠→碰→过；倒计时环/进度条与大字「剩 Ns」；归零自动 `act("pass")`（仅 UI 负责，bridge 不会自动过期）；窗口期间不能点手牌/顶栏/其他按钮。 |
| 自摸 / 点炮 / 抢杠胡 | 已完成（展示/动作） | `actions` 含 `win` 显示「胡」；窗口 `win` 与自摸都走 `act("win")`；胡牌张金框「胡」角标；点炮/自摸/抢杠胡等由 core 产出，UI 只显示。 |
| 杠（暗杠/补杠/打杠） | 已完成 | 自回合 `kong_an`/`kong_add` 显示「杠」；`kongs` 多选弹「选择要杠的牌」，只发送 `kongs[]` 的 `{kind,tile}`（绝不手拼）；副露绘制：暗杠三背一明、补杠第四张叠在第二/三接缝（不透明牌底+深棕/金双描边）、打杠按来源横放一张（上家左/对家中/下家右）。 |
| 托管 | 已完成 | 顶栏切换；约 420ms/步 `auto_step`；托管中不响应手牌/动作按钮点击；浮层阶段不可开启（命中表只给浮层控件）；结算/下一局自动关闭。 |
| 已胡后 ai_only | 已完成 | 约 200ms/步 `ai_step`，按可见事件逐张推进，直到 `settled`；期间不能出牌；提示「你已胡牌 · 其他玩家出牌中…」。 |
| 结算摘要 | 已完成 | 按本局 delta 降序（同分按原座位）显示名次/昵称/本局得失/累计分/番型或花猪/查叫/未听描述/四家牌面+副露（胡牌张金框「胡」）；下一局庄家；结算详情、终局牌桌、再来一局、返回大厅。流局副标题「流局 · 查叫 · 累计记分」。 |
| 结算详情 | 已完成 | 只显示得分明细；ledger 按「方向 + 对方 + reason」合并；格式 `+N 来自 X · reason` / `-N 给 X · reason`；显示座次·昵称·庄、缺门、累计、desc；内容多时可拖拽滚动（自绘滚动容器，ImageRenderer 可重现）。 |
| 终局牌桌回看 | 已完成 | 与 Android 13-settle-review 一致：其他三家仍牌背+胡牌张+副露，自己手牌明牌；底栏「返回结算」；回看期间不触发任何出牌/操作；点击返回结算摘要。 |
| 下一局 | 已完成 | `next_round`；累计分保留、轮庄由 `core.rotation.next_dealer` 决定；第 2 局仍可能先换三张（若开启）；结算后托管关闭。 |
| 断点/进程回收恢复 | 已完成（主机跨进程验证） | 每次状态变化后写受信存档；启动自动 `load_session`；后台保存；前台重新 `state()` 同步；主动返回大厅弹确认并清档；损坏存档回大厅；路径重绑见 §4.1。 |
| 调试日志 | 已完成（主机验证） | `Application Support/MJPilot/logs/mjpilot-game.log`，按天覆盖；记录 APP_START/START_GAME/ACTION/AUTO/AI/RESTORE/APP_BACKGROUND/APP_ACTIVE/SETTLED/NEXT_ROUND/ERROR/SELFTEST 等；不含隐藏手牌或 raw 存档。 |
| 启动自检 | 已完成（主机验证） | 启动自动跑 `selftest`（后台队列，C 互斥）；首页显示「契约自检通过 · 53/53 向量 + bridge 冒烟」；写 `evidence/selftest.json`、`runtime-info.json`；失败显示错误。 |
| 联网对战 | 未实现 | 阶段二；`mjpilot.bridge` 无联网接口；不复制 `android_online.py` 到 Swift。 |

### 4.3 关键交互/状态规则（实现口径）

- 只认 `actions`/`kongs`/`window` 决定可用控件；不基于 `phase` 猜测可响应（`ai_only` 可 `phase=="window"` 但 `window==null`，此时走 `ai_step`）。
- `window` 的剩余秒数以 `state.window.left` 初始化本地墙钟 deadline；每 0.2s 级渲染更新进度；归零仅发 `pass`，不自己改规则状态。窗口期间 bridge 不自动推进，所以 UI 的超时 `pass` 是必需的。
- 托管 `auto_step` 代理可能胡/碰/杠（不是固定 pass）；`auto_step` 结果不可复现，因此截图/回归用确定性 Fixtures 而非托管；完整对局证据的托管相关路径只做 `ai_only` 与超时，未以托管结果作算法断言。
- 结算面板/详情/回看的状态由 `GameTableView.settleMode` 本地管理：进入结算重置摘要；点击详情/回看切换；下一局/返回大厅后重置。`settle` 只在 `over` 后出现。
- 退出：未结算点「大厅」弹「离开牌桌 / 当前牌局不会保留，确定返回大厅吗？」；确认 `goHome()` 清档；取消继续。结算后的「返回大厅」直接清档回首页（与 Android 一致）。
- 前后台：`.background` → `applicationDidEnterBackground()` 保存；`.active` → `applicationBecameActive()` 从 bridge 重新取 state 并同步窗口剩余；`onChange(of: scenePhase)` 在 `RootView`。主机 CLI 不经过 scenePhase，流程测试手动调用对应方法。
- 偏好：`UserDefaults` 的 `mjpilot.aiLevel`、`mjpilot.exchangeThree`；预览/测试用 suite `com.mjpilot.preview`，不污染真实偏好。

### 4.4 视觉与布局

- 画布 400 设计单位宽，`u=安全区宽/400`，`DH=安全区高/u`；390×844 预览（安全区 59/34）→ `u=0.975`、`DH≈770.3`。公式对齐 Android：自己手牌/副露 27.2×36.27u，其他三家 25×33.33u 旋转显示，牌河 22×29.33u 自适应，毛毡 x80..320，`handTop=DH-118`，底部操作区随副露行数自适应等。
- 视觉 token 见 `Theme.swift`：背景 `#15553C→#0C3F2E→#06261B`、金 `#E8C477`、正文 `#FFF4D8`、次要 `#B7D1BE`、面板 `#0D3728@95%`、胡 `#D75A4A→#9E2D24`、碰 `#3EA36B→#1F6B47`、杠 `#4B88C8→#2A5B93`、过 `#6C8173→#42574A`。
- 字体：标题 Songti SC（`Typography.serif`）；正文系统字体；Canvas 文字用 `.foregroundColor`（兼容 iOS 16，避免 `.foregroundStyle` 的 iOS 17 可用性限制）。
- 牌面来自 `assets/tiles-v1/individual`（28 张 180×240 RGBA）；`TileArt` 只做缩放、阴影、选中/新摸/胡牌金框与角标叠加。

## 5. 验证结果（本机实际执行）

### 5.1 主机端到端（真实 CPython + AppModel + SwiftUI 模型，不经 UI 手势）

命令：`bash ios/scripts/verify_host.sh` → `HOST VERIFY OK`。证据在 `evidence/host-flow/`、`evidence/host-flow-exchange/`。

- **完整对局（seed=95，passive 策略与 Fixtures 一致）**：
  - 53/53 + bridge smoke；
  - 初始 `round=1 phase=miss hand=14 players=["你","小陈","二娃","老李"]`；受信存档已创建；
  - 结算 `round=1 liuju=true totals=[16,-3,-1,-12] steps=23 selfWins=1 kongs=0 timeouts=1 aiTicks=6 wall=55→0`；
  - 与真实 Fixtures `settled_selfdraw.json` 的 `totals=[16,-3,-1,-12]`、四家 delta/desc 一致（`龙七对 3番 自摸` 等）；
  - 不变量：delta 和=0、totals 和=0、rows 和=0、settle.rows=4、ledger 非空；
  - `next_round`：round=2、dealer=2、totals 保留；第二局中段存档；`applicationDidEnterBackground` 写盘；
  - 调试日志已写且不含 raw 存档/隐藏手牌。
- **跨进程恢复（restore 模式是全新进程 + 全新 CPython 解释器）**：
  - 自动恢复到牌桌 `round=2 phase=play dealer=2 totals=[16,-3,-1,-12] hand=13 drawn=8 actions=["discard"]`；
  - 与 saved-state 的 round/phase/totals/hand/drawn/actions 逐项一致 `matchedSaved=true`；`store.load()!=nil`、`managed=false`；
  - `applicationBecameActive()` 后状态一致；继续 `discard:8` 成功。
- **换三张 + 自杠（seed=11，`--exchange 1 --selfkong 1`）**：
  - 初始 `phase=exchange hand=14`；`exchange:[0,1,2]` → `miss:2` → 行牌 → `kong_an:17` → `discard:10`；
  - 结算 `liuju=false totals=[-2,0,1,1] steps=16 selfWins=0 kongs=1 wall=55→19`；零和/账本不变量通过；存档→第2局→后台保存通过。
- **命中布局**：`hit-result.json` → `passed=23 failed=0 total=23`（390×844 安全区 59/34、u=.975、dh=770.26）。覆盖：点新摸牌 `hand(13,12)`；选中上浮后命中区随动；顶栏 home/manage；`window` 四个按钮；窗口期间手牌不可点；`initial_miss` 三个花色框且手牌不可点；`exchange_open` 选三张同花后确认、未选满不确认、顶栏被阻断；`kongs_multi_an` 两个暗杠选项、面板阻断手牌；`ai_only` 手牌与托管都不可点。

### 5.2 截图（真实 bridge Fixtures / 真实 CPython 自检）

`bash ios/scripts/render_screenshots.sh` → 17 张 780×1688（390×844@2x），`RENDER=PASS`。首页自检由真实 CPython 异步返回；其余状态解码 Fixtures 后由同一 SwiftUI 视图渲染。预览外壳含状态栏/安全区示意（**不是** iOS 模拟器截屏）。

| 截图 | 状态 | 说明 |
|---|---|---|
| [01-home.png](evidence/screenshots/01-home.png) | 真实 CPython 启动 + 自检完成 | 首页、牌扇、gold 单机按钮、联网占位、难度/换三张/说明、自检 53/53、版本 |
| [02-miss.png](evidence/screenshots/02-miss.png) | `initial_miss` | 定缺面板 + 三花色张数 + 放大两行手牌 |
| [03-exchange.png](evidence/screenshots/03-exchange.png) | `exchange_open` + 选 0,1,2 | 换三张「已选 3/3 · 条」、确认按钮、选中牌上浮金框 |
| [04-exchange-done.png](evidence/screenshots/04-exchange-done.png) | `exchange_done_miss` | 换三张完成进入定缺 |
| [05-table.png](evidence/screenshots/05-table.png) | `discard_turn` + 选中新摸牌 | 牌桌完整布局、点选上浮、提示「再点一次打出 4筒」 |
| [06-window.png](evidence/screenshots/06-window.png) | `window`（win/pung/kong_direct/pass 全选项） | 胡→杠→碰→过、8s 进度、大牌、倒计时、被响应者高亮 |
| [07-kong-chooser.png](evidence/screenshots/07-kong-chooser.png) | `kongs_multi_an` + 多杠面板 | 两个暗杠选项，背景牌桌压暗 |
| [08-kong-add.png](evidence/screenshots/08-kong-add.png) | `kongs_kong_add` | 自己两副露 + 7 张手牌 + 新摸牌，自回合「杠」按钮（贴杠） |
| [09-ai-only.png](evidence/screenshots/09-ai-only.png) | `ai_only` | 已胡后自己牌面、胡牌张金框、其他玩家牌背/副露 |
| [10-settle-summary.png](evidence/screenshots/10-settle-summary.png) | `settled_liuju` | 流局摘要：花猪/查叫/听牌、累计、四家牌面（副露金框+胡牌张角标）、庄家、四按钮 |
| [11-settle-multiwin.png](evidence/screenshots/11-settle-multiwin.png) | `settled_multi_ron` | 非流局摘要、一炮多响等 |
| [12-settle-detail.png](evidence/screenshots/12-settle-detail.png) | `settled_kong_transfer` | 结算详情：贴杠/杠上炮转移/点炮/自摸，逐笔合并 |
| [13-settle-detail-liuju.png](evidence/screenshots/13-settle-detail-liuju.png) | `settled_liuju` | 流局花猪/查叫/退杠分详情 |
| [14-settle-review.png](evidence/screenshots/14-settle-review.png) | `settled_liuju` + 回看 | 终局牌桌回看：其他三家牌背+胡牌张+副露、自己明牌、返回结算 |
| [15-settle-selfdraw.png](evidence/screenshots/15-settle-selfdraw.png) | `settled_selfdraw` | 龙七对自摸 + 查叫详情 |
| [16-rules.png](evidence/screenshots/16-rules.png) | 规则浮层（顶部） | 玩法说明可滚动内容 |
| [17-rules-bottom.png](evidence/screenshots/17-rules-bottom.png) | 规则浮层（滚动到底，初始偏移 450） | 响应/结算/断点恢复/范围说明；自绘滚动容器截图验证 |

![首页](evidence/screenshots/01-home.png)
![牌桌](evidence/screenshots/05-table.png)
![响应窗口](evidence/screenshots/06-window.png)
![结算摘要](evidence/screenshots/10-settle-summary.png)

### 5.3 iOS 静态核验与工程

见 §3.2；证据 `evidence/ios-app/`。Xcode 工程结构校验（`xcodeproj-structure.txt`）：target `MJPilot` / `MJPilot.app`，deployment 16.0、Swift 5.0、bundle `com.mjpilot.ios`；阶段顺序 Sources → Frameworks → Resources → Embed Frameworks → Process Python runtime；17 个源引用全部存在；资源 `Assets.xcassets` 存在；`Python.xcframework` 链接并 Embed & Sign；脚本可执行且位于 Embed 之后；AppIcon 1024 存在；共享 scheme 存在。初版未执行 `xcodebuild`；**2026-12-24 追加：已实际执行 Debug/Release 构建 + UI Test 全部成功**，见 §3.3 与 [RUNTIME-VERIFICATION.md](RUNTIME-VERIFICATION.md)。

`xcode_process_python.sh` 在临时 `.app` 中按 Xcode 同名环境变量模拟 device/simulator 两 slice：12 扩展框架、53 向量、28 牌面正确铺设，`.fwork`/`.origin` 名称随平台变化（`iphoneos` / `iphonesimulator`）；证据 `xcode-postbuild-simulation.txt`。这只证明脚本逻辑，不替代 Xcode 集成构建。

## 6. 明确未验证 / 未实现 / 风险

1. **上架与越狱实机未验证**（见 §3.3/§3.4）：真机已通过 Personal Team 签名安装、启动、自检 53/53、3 场景真实触摸对局、冷恢复；但 TestFlight/App Store 需要付费 Apple Developer Program、Archive/导出、正式签名、隐私清单与审核，均未做；免费签名约 7 天到期。越狱/侧载安装包（rootless/rootful deb + ad-hoc ipa）已生成并完成格式/签名/载荷校验，但未在越狱设备实机安装/启动；仅 arm64、iOS ≥ 16.0，iOS ≤ 15 越狱机未适配。
2. **系统级前后台/锁屏/网络切换未实测**：已测真机/模拟器进程终止→冷恢复；未测物理 Home/锁屏/内存回收/网络切换；设备仅 iPhone SE 2（iOS 26.6.1）与 iPhone 18 Pro 模拟器（iOS 27.3）；未测其他真机型号、旧 iOS 版本、iPad/横屏。窗口 8 秒自动过、`ai_only` 逐张、换三张、暗杠、窗口点胡/过、详情/回看已在真机+模拟器实测；托管整局/多杠选择面板/响应「碰/杠」点击等少数交互仍未逐项实点。
3. **联网对战未实现**（阶段二，符合 README-FIRST 建议范围）；首页保留占位并提示，不误导；`_socket/_ssl/_hashlib` 未打包/未测。
4. **AppIcon**：Xcode 构建已用 `Assets.xcassets` 编译 `Assets.car`/AppIcon（`sim` 构建实证）；直接 ad-hoc 构建脚本因本机 `actool` 不可直接调用不含编译后的图标；主交付以 Xcode 工程为准。
5. **截图两类**：`evidence/screenshots/` 是 macOS `ImageRenderer` 390×844 设计对照；`evidence/ios-runtime/sim-*.png` 是真实 iPhone 18 Pro 模拟器截屏（1206×2622）。真机字体度量/刘海/Home indicator/触控热区仍建议确认；规格提醒 375×667 紧凑档与 2 行副露时大牌/左牌河可能重叠，本版未做小屏专门验证。
6. **跨局历史/战绩**：bridge 不保留历史 settle；本版只展示当前局结算/回看；`ai_profiles.json` 仍由 bridge 回写（读档路径已重绑）。如需历史回看/战绩页另做存储与产品设计。
7. **动画/音效/横屏/平板**：未实现；仅竖屏 iPhone（`UIRequiresFullScreen=true`、portrait）。
8. **性能/内存未验收**：仅记录模拟器 RSS 约 160–240MB、启动→selftest 约 0.22s；未用 Instruments 剖析、未做泄漏/耗电/发热/帧率测试，未优化 Python 启动/包体。
9. **`window_seconds`**：进度条分母固定 8s（bridge 当前规则/默认值；`window.left` 决定实际超时）。若规则参数变化，需 bridge 暴露窗口总时长并同步 UI。

## 7. 核心 / 契约缺口（未改核心，均记录）

来源：`docs/ios/state-matrix.md` 实测与 `ios/Fixtures/traces/`。本版不改 `mjpilot/`；iOS 侧只做规避/适配：

| 缺口 | 影响 | iOS 处理 / 建议 |
|---|---|---|
| `kong_an`/`kong_add` 的 `tile` 不校验 | 传错可致负计数、`state()` 持续 `ValueError`（整桌卡死），或 `kong_add` 静默多收杠分 | UI **只**从 `state.kongs[]` 发 `{kind,tile}`；命中/选择路径已用真实多杠 Fixture 验证；建议后续在 core 加校验并补回归向量 |
| `auto_step` 代理未播种 | 同 seed 不保证同结局；存档 `auto_agent` RNG 可续 | 托管仅供娱乐，不用于确定性断言；截图/回归用 Fixtures；已实测 `ai_only` 的 `ai_step` 路径 |
| `load_session` 不重绑 `data_dir`/`profile_path` | 迁移后战绩静默写失败 | `BridgeService.loadSession` 受信重绑两字段；不改变会话状态；跨进程恢复已验证 |
| `settle` 仅 over 后存在、不保留历史局 | 只能在当前局结算/回看；`next_round` 后旧局不可回看 | 本版与 Android 同范围；如需历史另存 settled state/settle；不伪造旧局 |
| `window_seconds` 不在 state | 固定分母 8s 可能随规则变化失真 | 实际超时仍按 `window.left`；进度分母常量 8s；建议 bridge 增加 `window.total` |
| `mjpilot.bridge` 无联网接口 | 不能复用单机 bridge 做联网 | 阶段二：复用 `mjpilot/net` 或新增适配；需补 `_socket/_ssl/_hashlib` 等扩展；首页占位 |
| `after_win`/`ai_only` 阶段可能出现 `phase=="window"` 且 `window==null` | 误判会卡死 | 只认 `window!=nil`；`ai_only` 走 `ai_step`；Fixtures `traces/ai_only_phase_window.json` 覆盖，App 命中/流程已核 |
| 一炮多响/多杠等边界展示 | 需真实状态 | 已用 `settled_multi_ron`、`settled_rob_kong` 等 Fixtures 渲染/核对；未改 core |

## 8. 版本、文件与变更

- App：`0.7.0-ios.2`；`CFBundleShortVersionString=0.7.0`、`CFBundleVersion=2`；`MJPilotBuildLabel=0.7.0-ios.2`；bundle `com.mjpilot.ios`；minOS 16.0；portrait；Dark。（历史 `.1` 验证证据保留在 `docs/ios/evidence/ios-runtime/`、`ios-device/`、`ios-app/`；`.2` 复验见 `RELEASE-VERIFICATION.md`。）
- 核心：`mjpilot 0.7.0`；契约 `mobile-view/v1`；未改 `mjpilot/`、未改原 `VERSION.md`/`changelog.jsonl`/`SHA256SUMS` 覆盖文件（360/360 OK）。iOS 变更见 `ios/CHANGELOG.md`；`docs/ios/*`、`design/21-ios-ux-spec.md`、`ios/` 为新增。
- 新增/关键文件：
  - `ios/MJPilot/**`：Swift 源、嵌入层、Info.plist、Assets.xcassets/AppIcon。
  - `ios/MJPilot.xcodeproj` + 共享 scheme。
  - `ios/scripts/**`、`ios/preview/RenderHarness.swift`、`ios/Fixtures/**`（bridge-audit 产出）。
  - 文档：`docs/ios/HANDOFF-REPORT.md`（本文件）、`docs/ios/gate-spike.md`、`docs/ios/state-matrix.md`、`design/21-ios-ux-spec.md`、`ios/README.md`、`ios/CHANGELOG.md`。
  - 生成物（可重建，见 `ios/.gitignore` 与根 `.gitignore`）：`ios/Build/**`、`.toolchain/**`、`docs/ios/evidence/**`（截图/验证结果保留作交付证据）。
- 原包目录/解压：`/Users/lixiaobai/AIWork/mjpilot/mjpilot-ios-handoff-v0.7.0`；原始 zip 在 `/Users/lixiaobai/AIWork/mjpilot-ios-handoff-v0.7.0.zip`，未改。
- `.2` 发布包：清理后的完整工作区归档在 `/Users/lixiaobai/AIWork/mjpilot/mjpilot-ios-handoff-v0.7.0-ios.2.zip`（顶层入口 `RELEASE-NOTES-0.7.0-ios.2.md`）；`.toolchain/` 与 `ios/Build/` 已清理（由 `ios/scripts/bootstrap.sh` 重建），`ios/Jailbreak/` 安装包保留。

## 9. 下一棒先做什么（模拟器与真机均已通过；剩余为上架/扩展验证）

1. **`.2` 发布状态**：主机/静态/模拟器全量 UI 已复验通过；`.1` 真机（iPhone SE 2 / iOS 26.6.1）已通过全部功能。**`.2` 真机复跑待新 iPhone 连接**（发布时旧机 unavailable）；按 [DEVICE-VERIFICATION.md](DEVICE-VERIFICATION.md) §7 配置后运行 `.2`，并把新机型结果追加到 `docs/ios/evidence/`。
2. **真机已完成首验**（见 DEVICE-VERIFICATION）：签名/安装/信任/UI 自动化已配置，3 个 XCUITest 场景通过；注意 Personal Team 约 7 天到期、UI 自动化开关、设备需解锁。`.2` 发布包已清理 `ios/Build/`（构建/安装时由 `bootstrap.sh` + xcodebuild 重新生成；`ios/Build/iOS/device/MJPilot.app` 为 ad-hoc 结构产物，真机签名产物为 `ios/Build/DerivedData/Build/Products/Debug-iphoneos/MJPilot.app`）。后续可做：`.2` 新 iPhone 复跑、真机物理锁屏/后台挂起、内存/温升/FPS、不同 iPhone 型号。
3. **补齐未逐项实点的交互**（可选）：自动过、ai_only、自摸、详情/回看、换三张确认、暗杠、窗口点胡/过已在真机+模拟器通过。尚未逐项实点：托管整局（约 420ms/步 `auto_step`）、多杠选择面板（>1 个杠选项）、响应「碰/杠」点击、点炮/抢杠胡、换三张错误提示；可继续扩 XCUITest 或依赖宿主/Fixtures 证据。
4. **系统级前后台/锁屏**：在模拟器用 XCUIDevice 按 Home / 锁屏、真机实测后台恢复；当前只测了主动杀进程冷恢复（`scenePhase` 保存路径已实现但未在 iOS 系统级触发验证）。
5. **App Store/TestFlight**：用付费 Apple Developer Program 在 Xcode Archive/导出，验证 Python.framework/扩展框架嵌套签名、App Store 政策、隐私清单；补 App 隐私说明与审核材料。Personal Team 仅用于真机开发测试（约 7 天）。
6. **性能/兼容性**：Instruments 剖析内存/启动；试 iPhone SE 级小屏（375×667）与不同 iPhone/iOS 版本；视需要优化 Python 启动/包体/资源裁剪。
7. **若做联网（阶段二）**：先设计 bridge 联网适配与扩展模块清单（`_socket/_ssl/_hashlib` 等），按 `design/20` Phase 2/3；不要把联网逻辑写进 Swift 或 Android 兼容壳；也不要把历史局回看临时塞进 UI。
8. **真机结果已记录**于 [DEVICE-VERIFICATION.md](DEVICE-VERIFICATION.md) 与 `docs/ios/evidence/ios-device/`；后续上架/其他设备结果建议另建报告。

## 10. 证据索引

- `docs/ios/gate-spike.md`（669 行）：CPython 嵌入 Gate 完整技术报告（下载 SHA、flags、资源布局、PyConfig、线程/GIL、沙盒、App Store 注意、14 项未验证、踩坑）。
- `docs/ios/state-matrix.md`（945 行）：mobile-view/v1 全阶段字段/动作/计时/边界/缺口/UI 规则、Fixtures 说明。
- `design/21-ios-ux-spec.md`（约 2111 行）：Android 对齐的 iOS 视觉/交互规格、19 章验收清单、与实现/Android 差异提醒。
- `ios/Fixtures/`：21 原始 state + 9 traces + index + README；`capture_fixtures.py --check` 可复现。
- `ios/spike/evidence/`：Gate 主机/iOS 静态原始证据。
- `docs/ios/evidence/host-flow*/`：最终 AppModel 流程、跨进程恢复、换三张+杠、命中测试 JSON/log。
- `docs/ios/evidence/ios-app/`：直接构建 App 的构建日志、36 项核验 JSON/txt、Xcode 工程结构、post-build 脚本模拟。
- `docs/ios/RUNTIME-VERIFICATION.md` + `docs/ios/evidence/ios-runtime/`：模拟器实际运行证据（xcodebuild Debug/Release、UI Test、真实容器日志/selftest/runtime-info、20 张模拟器截图 sim-01…20）。
- `docs/ios/DEVICE-VERIFICATION.md` + `docs/ios/evidence/ios-device/`：**真机实际运行证据**（Personal Team 签名构建、安装/启动、真机 selftest/runtime-info/日志、3 场景 XCUITest 日志、25 张真机截图、冷恢复日志、脱敏存档元数据）。
- `ios/Jailbreak/` + `ios/Jailbreak/README.md` + `ios/scripts/package_jailbreak.py`：**越狱/侧载安装包 `.2`**（rootless/rootful `.deb`、ad-hoc `.ipa`、SHA256SUMS、manifest、36/36 静态核验；未在越狱设备实测）。
- `docs/ios/RELEASE-VERIFICATION.md` + `docs/ios/evidence/ios-release-0.7.0-ios.2/`：**`.2` 发布复验**（主机/直接构建/Release 模拟器/模拟器全量 UI 3 tests 0 failures/越狱包重打校验/清理清单）；顶层 `RELEASE-NOTES-0.7.0-ios.2.md` 为发布入口。
- `docs/ios/evidence/screenshots/`：17 张 780×1688 截图 + `render.log`。
