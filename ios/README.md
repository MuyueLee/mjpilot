# mjpilot iOS 客户端（0.7.0-ios.4）

原生 SwiftUI「川麻血战」：**SwiftUI/Canvas 只做界面与平台适配；规则、番型、计分、状态机、AI、联网协议全部由内嵌 CPython 3.12 运行原样 `mjpilot` 核心**。发布说明见 [RELEASE-NOTES-0.7.0-ios.4.md](../RELEASE-NOTES-0.7.0-ios.4.md)，详细交接结论见 [docs/ios/HANDOFF-REPORT.md](../docs/ios/HANDOFF-REPORT.md)，模拟器证据见 [docs/ios/RUNTIME-VERIFICATION.md](../docs/ios/RUNTIME-VERIFICATION.md)，真机证据见 [docs/ios/DEVICE-VERIFICATION.md](../docs/ios/DEVICE-VERIFICATION.md)，Gate 证据见 [docs/ios/gate-spike.md](../docs/ios/gate-spike.md)，状态契约见 [docs/ios/state-matrix.md](../docs/ios/state-matrix.md)，界面规格见 [design/21-ios-ux-spec.md](../design/21-ios-ux-spec.md)。

## 当前状态（2026-12-26）

| 项 | 状态 |
|---|---|
| 项目版本 | `0.7.0-ios.4`（营销版本 `0.7.0`，build `4`，bundle id `com.mjpilot.ios`；`.3` 起支持 iOS 14） |
| 核心 / 契约 | mjpilot `0.7.0` / `mobile-view/v1`，**未改动任何核心文件** |
| 单机完整流程 | 已实现：首页→定缺/换三张→出牌/碰杠胡过→结算摘要/详情/终局回看→下一局 |
| 托管 / ai_only | 已实现：托管约 420ms/步；已胡后约 200ms/步 `ai_step` 逐张推进；响应 8s 超时由 UI 自动 `pass` |
| 断点恢复 | 已实现：每次状态变化写入沙盒受信存档；冷启动自动 `load_session` 续局；主动返回大厅清除 |
| 主机真实验证 | PASS：CPython 3.12.10 + 53 向量 + 完整对局 + 跨进程恢复 + 23 项命中布局 |
| iOS 构建/静态核验 | PASS：Xcode `xcodebuild` Debug/Release 均成功；direct device/simulator arm64 各自 36/36；Release 模拟器 App 36/36；ad-hoc 签名 |
| iOS 模拟器实际运行 | **PASS（`.1` 详细验证 + `.2` 复验）**：iPhone 18 Pro / iOS 27.3；CPython 自检 53/53；真实触摸多局（过/胡/8s 自动过、自摸、ai_only 逐张、详情/回看、换三张、暗杠、再来一局）；冷恢复；Release 启动 53/53；`.1` 全量 UI **3 tests / 0 failures / 149.05s**；`.2` 复验 **3 tests / 0 failures / 153.456s**（自动过 8.047s、ai_only 6 步 1.360s） |
| iOS 真机实际运行 | **PASS（`.1`，2026-12-24 17:00–17:30）**：Personal Team `89AFM7927F` 签名构建 → iPhone SE 2 / iOS 26.6.1（375×667 小屏）安装启动；CPython 自检 53/53；XCUITest 3 场景真实触摸对局 0 failures（含 8.036s 自动过、`ai_only` 6 步 1.212s、换三张+暗杠、窗口点胡/过、详情/回看）；冷恢复 `RESTORE round=2`；25 张真机截图。**`.2` 真机复跑待新 iPhone 连接**（发布时旧机 unavailable） |
| 越狱/侧载安装包 | **`.4` 已在 GitHub Actions 构建发布（未在越狱设备实测）**：rootless `.deb`（`iphoneos-arm64` → `/var/jb/Applications`）、rootful `.deb`（`iphoneos-arm` → `/Applications`）、ad-hoc `.ipa`（TrollStore/AppSync）；arm64 / **iOS ≥ 14.0**；36/36 + codesign + md5sums 校验；见 [release v0.7.0-ios.4](https://github.com/MuyueLee/mjpilot/releases/tag/v0.7.0-ios.4) 与 [Jailbreak/README.md](Jailbreak/README.md) |
| `.2` 发布复验 | **PASS**：主机 `RENDER/FLOW/RESTORE/HIT` 通过；直接构建 device/sim 各 36/36；Release 模拟器 36/36；模拟器全量 UI 3 tests / 0 failures / 153.456s；越狱包重打并校验；见 [docs/ios/RELEASE-VERIFICATION.md](../docs/ios/RELEASE-VERIFICATION.md) |
| TestFlight / App Store | **未验证**：Personal Team 不支持；需付费 Apple Developer Program、Archive/导出、隐私清单与审核 |
| 联网对战 | **已接入源码**：首页「联网对战」→ 连接服务器 → 大厅/创建/加入房间 → 准备/开始 → 复用牌桌与结算；服务端复用 `mjpilot.net`，iOS 侧新增 `online_*` bridge 分发与 `_socket` 扩展。Xcode 构建/真机联网验收待在 macOS 上完成 |

## 目录

```text
ios/
├── MJPilot.xcodeproj/          # Xcode 工程（Ruby xcodeproj 生成，含共享 scheme MJPilot）
├── MJPilot/                    # iOS App target 源码
│   ├── App/                    # MJPilotApp.swift 入口；AppModel.swift 用例/计时/存档编排
│   ├── Bridge/                 # CPython 嵌入配置、BridgeService（唯一对局入口）、Persistence
│   ├── Models/GameModels.swift # mobile-view/v1 Codable 模型与纯展示辅助
│   ├── Theme/Theme.swift       # 色板、字体、设计坐标缩放
│   ├── Views/                  # SwiftUI：首页、牌桌 Canvas、结算、规则
│   ├── Native/                 # mjpilot_embed.{h,c}、MjpilotRuntime.swift、分发 shim、桥接头
│   └── Resources/              # Info.plist、Assets.xcassets（AppIcon）
├── MJPilotUITests/             # XCUITest 真实模拟器触摸冒烟（首页→开局→定缺→出牌→响应→结算→下一局）
├── Fixtures/                   # 21 个真实 bridge 状态 + 9 个 traces（确定性生成）
├── preview/RenderHarness.swift # macOS 主机截图/端到端/命中验证（不进入 iOS target）
├── scripts/
│   ├── bootstrap.sh            # 下载/校验 Python-Apple-support、staging、生成工程
│   ├── fetch_python_apple_support.sh
│   ├── build_host_preview.sh   # → .toolchain/build/host-preview/MJPilotPreview
│   ├── render_screenshots.sh   # → docs/ios/evidence/screenshots/*.png
│   ├── verify_host.sh          # 完整对局/恢复/换三张+杠/命中，写 host-flow 证据
│   ├── build_ios_app.sh        # 无 xcodebuild 直接构建 ad-hoc MJPilot.app（device/simulator）
│   ├── xcode_process_python.sh # Xcode 末阶段：安装 stdlib/扩展框架/核心/向量/牌面
│   ├── verify_ios_app.py       # 36 项静态核验 → docs/ios/evidence/ios-app/*-verify.*
│   ├── gen_xcodeproj.rb        # 重新生成 MJPilot.xcodeproj（需 Ruby xcodeproj gem）
│   └── capture_fixtures.py     # 生成/校验 Fixtures（bridge-audit 产出）
├── Build/                      # 生成物（gitignore）：Resources、Python.xcframework、iOS app
├── CHANGELOG.md                # iOS 侧变更记录（不修改原 changelog.jsonl）
└── README.md
```

## 快速开始

前提：macOS + Xcode（含 iPhoneOS SDK）。**iOS 14 目标需 Xcode 16.x**（CI 用 `macos-15` + Xcode 16.4；Xcode 27 最低只支持 iOS 15）；CPython 3.12（macOS 主机 3.12.10；iOS 运行时 3.12.16）。脚本不依赖 CocoaPods/Chaquopy/网络安装器（首次会从 GitHub release 下载 2 个支持包）。

```bash
# 在 mjpilot 仓库根目录执行
bash ios/scripts/bootstrap.sh          # 可重复运行；缓存 .toolchain，staging Build，生成工程
```

### CI 构建（GitHub Actions，不需要本地 Mac）

`.github/workflows/ios.yml`：runner 为 `xcode-27`（GitHub 托管 macOS arm64 + Xcode 27）。

- **tag 推送**（`v*-ios*`，如 `v0.7.0-ios.3`）：自动构建 device Release（`xcodebuild`，含 Assets.car）、静态核验、打包 IPA/deb，并创建 GitHub Release 上传 `*.ipa` / `*.deb` / `SHA256SUMS` / `manifest.json`。
- **main 分支推送**（改动命中 iOS、核心、向量或牌面路径时）：自动跑构建与核验并上传 Artifacts，不创建 Release。
- **手动触发**（Actions → iOS Build → Run workflow）：可填版本号；勾选 `ui_tests` 会追加模拟器 XCUITest（约 2–5 分钟）。产物在该次运行的 Artifacts 里。
- SDK 解析不再写死小版本：`ios/spike/scripts/env.sh` 依次取 `XCODE` → `xcode-select -p` → `/Applications/Xcode.app`，并从所选 Xcode 中按版本排序取最新 SDK；Info.plist 的 `DTSDKName`/`DTPlatformVersion` 也从实际 SDK 派生。
- 产物二进制不再进 git（`.gitignore` 忽略 `releases/**` 与 `ios/Jailbreak/` 下的 ipa/deb/tar.gz/zip），历史归档也已从 git 历史移除；本地磁盘保留副本，历史 GitHub Release 资产需另行上传。仓库内只保留 `MANIFEST.md` / `SHA256SUMS` / `manifest.json`。
- 真机签名 / TestFlight / App Store 仍需 Apple Developer Program 证书与人工审核，CI 只产出 ad-hoc 侧载包。

### A. Xcode 打开（推荐给有许可的 Mac）

```bash
open ios/MJPilot.xcodeproj
# 选择 MJPilot scheme → iPhone 模拟器运行；真机/Archive 时在 Signing & Capabilities 选 Team。
# 命令行构建：
xcodebuild -project ios/MJPilot.xcodeproj -scheme MJPilot \
  -destination 'platform=iOS Simulator,name=iPhone 16' -configuration Debug build
```

- 首次构建后检查：App 启动自动运行 53 条向量 + bridge smoke，首页底部显示「契约自检通过 · 53/53 向量 + bridge 冒烟」，并写入沙盒 `Application Support/MJPilot/evidence/selftest.json`。
- 真机/TestFlight/App Store 必须用 **Apple 证书重签所有嵌套 framework 与 App**（`Python.framework` + 12 个扩展框架）；`Build` 里的 ad-hoc 产物不可直接分发。
- **模拟器已实测**（Xcode 27.3 + iOS 27.3 runtime，iPhone 18 Pro）：`xcodebuild` Debug/Release 构建成功、App 真实启动并自检 53/53、真实触摸完整对局/结算/下一局、杀进程冷恢复；详见 [docs/ios/RUNTIME-VERIFICATION.md](../docs/ios/RUNTIME-VERIFICATION.md)。
- **真机已实测**（iPhone SE 2 / iOS 26.6.1 / 375×667，Personal Team）：签名构建、安装、信任后启动、自检 53/53、3 个 XCUITest 场景 0 failures、冷恢复；详见 [docs/ios/DEVICE-VERIFICATION.md](../docs/ios/DEVICE-VERIFICATION.md)。真机 UI 测试需 `DEVELOPMENT_TEAM=89AFM7927F -allowProvisioningUpdates`，并在 iPhone 上开启开发者模式/UI 自动化、信任证书。
- 复跑 UI 测试：`xcodebuild -project ios/MJPilot.xcodeproj -scheme MJPilot -destination "platform=iOS Simulator,id=<UDID>" -derivedDataPath "$PWD/ios/Build/DerivedData" test`（Debug 构建固定 seed=143 以覆盖响应窗口；正式包忽略该环境变量）。
- **干净工作区提示（0.7.0-ios.3 发布包）**：发布归档已清理 `.toolchain/` 与 `ios/Build/`（可由脚本重建）；`.3` 安装包在 GitHub Release `v0.7.0-ios.3`（二进制不入 git 历史）。首次从干净工作区构建/测试前先执行 `bash ios/scripts/bootstrap.sh`（下载/校验 Python-Apple-support 3.12-b15、stage `ios/Build/Python.xcframework` 与 `Resources`、重新生成工程；默认团队 `89AFM7927F`，可用 `MJPILOT_DEVELOPMENT_TEAM` 覆盖）。详见 [RELEASE-NOTES-0.7.0-ios.4.md](../RELEASE-NOTES-0.7.0-ios.4.md) 与 [docs/ios/RELEASE-VERIFICATION.md](../docs/ios/RELEASE-VERIFICATION.md)。
- **越狱/侧载安装包 `.2`（未在越狱设备实测）**：`ios/Jailbreak/` 下有 rootless `.deb`、rootful `.deb`、ad-hoc `.ipa`（Xcode Release `.2` 真机产物去 Apple 签名/描述文件后 `codesign --sign -` 重签；含 AppIcon/Assets.car；arm64、iOS ≥ 16.0）。打包/格式/签名/载荷校验通过（`verify_ios_app.py` 36/36；`codesign --verify --deep --strict`；deb ar/control/md5sums），但未在越狱设备上安装/启动。详见 [ios/Jailbreak/README.md](Jailbreak/README.md)；重建脚本 `ios/scripts/package_jailbreak.py`。旧 `.1` 包已由 `.2` 替换。

### B. 不用 xcodebuild 的直接构建（本机实际执行的方式）

```bash
bash ios/scripts/build_ios_app.sh all
# → ios/Build/iOS/device/MJPilot.app        iphoneos arm64, ad-hoc, 20.08 MB
# → ios/Build/iOS/simulator/MJPilot.app     iphonesimulator arm64, ad-hoc, 26.49 MB
python3 ios/scripts/verify_ios_app.py --slice device --app "$PWD/ios/Build/iOS/device/MJPilot.app"
python3 ios/scripts/verify_ios_app.py --slice simulator --app "$PWD/ios/Build/iOS/simulator/MJPilot.app"
```

有 CoreSimulator 的 Mac 上可直接安装/启动模拟器包：

```bash
xcrun simctl boot "iPhone 16"   # 或已启动的 booted 模拟器
xcrun simctl install booted ios/Build/iOS/simulator/MJPilot.app
xcrun simctl launch --console booted com.mjpilot.ios
# 沙盒证据：xcrun simctl get_app_container booted com.mjpilot.ios data
#   → Library/Application Support/MJPilot/evidence/selftest.json、logs/mjpilot-game.log
```

> 注意：直接构建脚本不调用 `actool`，所以**直接构建的 ad-hoc .app 不含编译后的 AppIcon**；Xcode 工程（`xcodebuild` 已实测）会正常编译 `AppIcon`（`Assets.xcassets` → `Assets.car`）。真机 ad-hoc 签名仅用于结构/签名校验，不能安装。

### C. 主机验证（真实 CPython + 同一份 Swift 界面/模型）

```bash
bash ios/scripts/build_host_preview.sh   # → .toolchain/build/host-preview/MJPilotPreview
bash ios/scripts/verify_host.sh          # 写 docs/ios/evidence/host-flow*/ 与 hit-result.json
bash ios/scripts/render_screenshots.sh   # 写 docs/ios/evidence/screenshots/（17 张 780×1688）
```

主机预览用 Python-Apple-support 的 **macOS** `Python.framework`；`MJPilotRuntime` / `mjpilot_embed.c` / `AppModel` / `BridgeService` / 全部 SwiftUI 视图与 iOS target 是同一份源码（仅 `MJPilotApp.swift` 与 `RenderHarness.swift` 互斥）。

## 架构要点

- **唯一算法入口**：`BridgeService` → `MjpilotRuntime` → `mjpilot_embed.c`（C 互斥锁 + GIL）→ `mjpilot.bridge` / `mjpilot.contract`。Swift 不读写 `Game`/`Player` 内部对象，不实现规则、番型、计分、AI 或状态机。
- **嵌入层**：`ios/MJPilot/Native/` 直接复用 Gate 验证过的实现。进程内 CPython 3.12（macOS 主机 3.12.10 / iOS 运行时 3.12.16；isolated `PyConfig`、显式 `home`/`app_dir`/stdlib 路径、UTF-8、`sys.executable=<App.app>/MJPilot`、禁用 bytecode/site/signal handlers）；每次 C→Python 调用由 `pthread_mutex` 串行化，避免 `auto_step` 中途被线程切换打断导致的非法状态。
- **运行时布局**：`<App.app>/Frameworks/{Python.framework,12×<mod>.framework}`；`<App.app>/python/lib/python3.12`（裁剪 stdlib）；`<App.app>/app/mjpilot`（原样核心 + 包内 53 条 vectors）+ `mjpilot_embed_runtime.py`；`<App.app>/Tiles`（28 张牌面/牌背 PNG）。
- **界面**：牌桌/结算牌行用 SwiftUI `Canvas` 按 400 设计单位宽度、动态 `DH` 绘制；首页、定缺/换三张/多杠浮层、结算摘要/详情/回看用 SwiftUI 组件；`GameTableView` 用 `SpatialTapGesture` + `TableHitLayout` 完成点击命中。坐标/色值/字号依 `design/21-ios-ux-spec.md` 从 Android `GameView` 对齐并做 iOS 安全区适配。
- **状态与计时**（`AppModel`）：
  - 手动出牌：点选上浮，再点一次 `act("discard")`；交换牌只允许 3 张同花色；定缺传 `suit`；多杠只发送 `kongs[]` 中的 `{kind,tile}`。
  - 响应窗口：只认 `window != nil`（`ai_only` 时可能 `phase=="window"` 但 `window==null`）；按固定顺序 胡→杠→碰→过；非托管倒计时归零自动 `act("pass")`（bridge 不会自己过期，`expire_window` 仅服务端调用）。
  - 托管：`auto_step` 约 420ms/步（仅行牌/响应窗口；浮层阶段不可开启）。
  - 已胡后 `ai_only`：约 200ms/步 `ai_step`，按可见事件逐张推进到结算。
  - 下一局：`next_round`，轮庄/累计分由 bridge 决定。
- **断点恢复**：每次状态变化后 `save_session` → `Application Support/MJPilot/trusted_session.json`（原子写；iOS 上 `.completeFileProtection`；排除 iCloud 备份）。启动时若文件存在则 `load_session`；`BridgeService.loadSession` 只在受信侧把 `data_dir`/`profile_path` 重绑到当前沙盒（修 bridge 不重绑路径的已知缺口），其余会话/AI RNG/窗口状态原样恢复。主动「返回大厅」清掉存档，与 Android 口径一致（系统杀进程不触发清除）。
- **安全/隐私**：受信存档（含对手手牌与 AI RNG）只经 `BridgeService` 写沙盒，不进入日志、UI 状态、错误提示或截屏；调试日志 `logs/mjpilot-game.log` 仅记录生命周期、动作名/牌号、错误摘要与自检计数，按天覆盖。`selftest.json` 只含计数/运行时路径信息。
- **日志**：`Application Support/MJPilot/logs/mjpilot-game.log`，当天追加、跨天覆盖；无界面入口（可选功能，已实现）。

## 验证证据

| 证据 | 位置 | 结果 |
|---|---|---|
| 原交接基线 | 根目录 `SHA256SUMS`、本报告 | 360/360 OK；838 tests OK (1 skipped)；53 vectors；Fixtures `compared=30 bad=0` |
| Gate 主机 CPython | `docs/ios/gate-spike.md`、`ios/spike/evidence/host/` | C 探针 PASS；Swift `HOST_GATE=PASS`、`HOST_RESTORE=PASS`；53/53 |
| Gate iOS 构建/静态 | `ios/spike/evidence/ios/` | device 44/44、simulator 44/44；无运行时启动 |
| 最终 App 静态核验 | `docs/ios/evidence/ios-app/{device,simulator}-verify.{json,txt}` | 各 36/36 PASS；device 20.08 MB/623 files；sim 26.49 MB/623 files |
| 全流程/恢复/换三张+杠 | `docs/ios/evidence/host-flow*/` | `FLOW=PASS`（seed95：53/53，窗口超时 1、自摸 1、aiTicks 6、totals [16,-3,-1,-12]，与 Fixtures `settled_selfdraw` 一致）；`RESTORE=PASS`；交换+暗杠 `FLOW=PASS`（seed11，totals [-2,0,1,1]） |
| 命中布局 | `docs/ios/evidence/host-flow/hit-result.json` | 23/23 PASS |
| 截图（设计对照） | `docs/ios/evidence/screenshots/` | 17 张 780×1688（390×844@2x，安全区 59/34 示意 + 状态栏示意） |
| **模拟器实际运行** | `docs/ios/RUNTIME-VERIFICATION.md`、`docs/ios/evidence/ios-runtime/` | xcodebuild Debug/Release BUILD SUCCEEDED；真实启动 53/53；全量 XCUITest **3 tests / 0 failures / 149.05s**（完整对局、8s 自动过、ai_only 逐张、自摸、详情/回看、换三张、暗杠、窗口胡/过）；冷恢复 `RESTORE round=2`；Release 53/53；20 张模拟器截图 |
| **真机实际运行** | `docs/ios/DEVICE-VERIFICATION.md`、`docs/ios/evidence/ios-device/` | Personal Team 签名构建/安装/启动；iPhone SE 2 / iOS 26.6.1；自检 53/53；3 场景 XCUITest 0 failures（71.9s/60.2s/54.5s）；8.036s 自动过；ai_only 6 步 1.212s；换三张+暗杠+窗口点胡；冷恢复；25 张真机截图 |
| Xcode 工程结构 | `docs/ios/evidence/ios-app/xcodeproj-structure.txt` | 17 源文件/资源/Python.xcframework/脚本路径全部存在；`xcodebuild` Debug/Release 已实测成功 |
| **越狱/侧载包 `.2`** | `ios/Jailbreak/`、`ios/Jailbreak/README.md` | `.2` rootless/rootful `.deb` + ad-hoc `.ipa`；SHA256SUMS、manifest、`verify/device-verify.txt` 36/36；ad-hoc 无描述文件；**未在越狱设备实测** |
| **`.2` 发布复验** | `docs/ios/RELEASE-VERIFICATION.md`、`docs/ios/evidence/ios-release-0.7.0-ios.2/` | 主机/静态/模拟器全量 UI 3 tests 0 failures 153.456s；Release 模拟器 36/36；越狱包重打校验；真机 `.2` 待新 iPhone；清理清单 |

## 已知限制 / 下一步

1. **`.2` 真机复跑、上架、越狱实机与部分交互未验证**：`.1` 真机与 `.1`/`.2` 模拟器均已通过启动、自检 53/53、真实触摸完整对局、冷恢复，以及 8s 自动过、ai_only 逐张、自摸、详情/回看、换三张、暗杠、窗口点胡/过；`.2` 已通过主机 + 模拟器全量 UI + 静态/打包校验，但 `.2` 真机复跑待新 iPhone 连接（发布时旧机 unavailable）；TestFlight/App Store 未做（Personal Team 不支持、约 7 天到期）；越狱/侧载安装包已生成并校验格式/签名/载荷，但未在越狱设备安装/启动，且仅支持 arm64、iOS ≥ 16.0；物理锁屏/后台挂起未做；托管整局、多杠选择面板、响应「碰/杠」点击等少数交互未逐项实点；其他真机型号/旧系统/iPad/横屏、真机性能剖析未做。
2. **联网对战验收**：协议与状态适配复用 `mjpilot.android_online`，iOS 本地已验证 `online_connect/create/start/leave` 分发；`_socket` 扩展已加入打包清单。Xcode 构建、模拟器/真机联机验收仍需在 macOS 完成。
3. **App 图标**：Xcode 工程已配 `Assets.xcassets/AppIcon`；直接 ad-hoc 构建因 `actool` 不可用未编入 `Assets.car`。
4. **历史局**：`next_round` 后 bridge 只保留当前局 settle；跨局回看/战绩持久化需额外产品设计（本版未做，和 Android 同限制）。
5. **紧凑屏幕/横屏/iPad**：按 390×844 参考设计并支持等比缩放；375×667 与 2 行副露的重叠风险见 UX 规格 §20.1；横屏/平板未适配。
6. **无音效/语音/过渡动画**；胜负与结算直接刷新，与 Android 当前体验一致。
7. **响应总时长**：进度条分母固定 8s（bridge 未暴露 `window_seconds`；`window.left` 仍决定实际超时）；如规则层调整窗口秒数，需要 bridge 补字段并同步 UI。
8. **契约缺口未改核心**：`kong_an/kong_add` 的 `tile` 在 bridge 不校验（iOS 只发 `kongs[]` 项规避）；`auto_step` 未播种、不可复现（回归/截图用 fixtures，不用 auto_step）；`load_session` 路径重绑在 Swift 层处理；`settle` 仅 over 后存在。详见 `docs/ios/state-matrix.md` 与交接报告。
9. **App Store**：未做归档/隐私清单/审核；Python 动态框架与扩展模块的嵌套签名、App Store 政策需在具备证书的环境确认。
