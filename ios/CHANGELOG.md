# iOS 变更记录（独立于原包 changelog.jsonl）

> 原交接包的 `changelog.jsonl` / `CHANGELOG.md` / `VERSION.md` 属于 0.7.0 封板快照，保持逐字节不变
> （`SHA256SUMS` 360/360 OK）。iOS 侧新增内容记录在本文件与 `docs/ios/HANDOFF-REPORT.md`。

## 0.7.0-ios.5 — 2026-12-27（胡牌倒计时/海底炮结算修复）

- 胡牌确认条：独立一次性定时器 + tick 双保险，5 秒自动继续；显示剩余秒数。
- 结算顶部摘要显示牌型与番数（海底炮等加番项可见）；核心加番回归测试通过。
- 版本 `0.7.0-ios.5`（build 5）。

## 0.7.0-ios.4 — 2026-12-26（单机对手设置）

**基线**：mjpilot `0.7.0` / `mobile-view/v1`，核心零改动；合入 `feat/solo-opponents-quotes`（`83deafc`）。

### 变更

- 单机对手设置：`HomeView` 新增「对手设置」面板（最多 4 字名字、9 个头像表情），写入 Application Support 的 `opponents.json`；`PlayerInfo.avatar` 与 `TableRenderer` 支持头像绘制；新开桌生效，续局保留。
- iOS 版本号 `0.7.0-ios.4`（build 4）；`Info.plist`、`AppInfo`、工程配置、校验与打包脚本同步。
- 保持 iOS 14.0 最低目标、胡牌阻塞播报与所有 `.3` 修复。

## 0.7.0-ios.3 — 2026-12-26（胡牌阻塞 + iOS 14 越狱版）

**基线**：mjpilot `0.7.0` / `mobile-view/v1`，核心零改动。

### 变更

- **胡牌阻塞**（design 22）：`AppModel` 新增 `WinNotice` 队列与同 round 内 `won` 由 false→true 的检测（一炮多响按 from+tile 合并）；`GameTableView` 顶部确认条 + 全屏遮罩，默认冻结 5 秒、点击提前继续，冻结期间牌桌输入/托管/AI 计时暂停；徽章 `已胡·自摸/点炮`；自己可胡按钮 `胡·自摸/胡·点炮` 并加宽呼吸；结算摘要顶部显示本局胡牌摘要；无声音/触感。
- **iOS 14 兼容**：`MinimumOSVersion=14.0`；新增 `Views/DrawSurface.swift`（iOS 用 Core Graphics/UIViewRepresentable，macOS 预览继续用 SwiftUI Canvas）；替换 `foregroundStyle`、`overlay(alignment:)`/`overlay{}`、`.animation(_:value:)`、`SpatialTapGesture`、新版 `alert`；移除 `Task`/`@MainActor`/`@unchecked Sendable`，避免 iOS 14 需要 `libswift_Concurrency.dylib`。
- **版本**：`0.7.0-ios.3`（build 3）；`Info.plist`、`AppInfo`、`gen_xcodeproj.rb`、`build_ios_app.sh`、`verify_ios_app.py`、`package_jailbreak.py` 对齐；deb `Depends: firmware (>= 14.0)` 由 `MinimumOSVersion` 派生。
- **CI**：runner 改为 `macos-15` + Xcode 16.4；新增构建/核验失败注解与 evidence 上传。
- **产物**：GitHub Release `v0.7.0-ios.3`（IPA + rootless/rootful deb + manifest + SHA256SUMS）。未在 iOS 14 真机/越狱机实测。

## 0.7.0-ios.2 — 2026-12-24（真机验证版 / 发布整理）

**基线**：mjpilot `0.7.0` / `mobile-view/v1`，核心零改动；原包 `SHA256SUMS` 360/360 OK。

### 变更

- **版本升级**：`0.7.0-ios.2`（营销 `0.7.0`、build `2`、bundle `com.mjpilot.ios`）；更新 `Info.plist`（`CFBundleVersion=2`、`MJPilotBuildLabel=0.7.0-ios.2`）、`AppInfo`、首页/规则页版本提示、`verify_ios_app.py` 期望值、`package_jailbreak.py` 默认版本。
- **Xcode 工程可复现**：更新 `ios/scripts/gen_xcodeproj.rb` 并重新生成 `ios/MJPilot.xcodeproj`；App target 与 UI Test target 均写入 `DEVELOPMENT_TEAM=89AFM7927F`（`MJPILOT_DEVELOPMENT_TEAM` 可覆盖）；`CURRENT_PROJECT_VERSION=2`；共享 scheme `MJPilot`、UI Test target、末阶段 Python 处理脚本保留。
- **越狱/侧载安装包重打为 `.2`**：`ios/Jailbreak/` 旧 `.1` 包替换为 `.2` rootless `.deb`、rootful `.deb`、ad-hoc `.ipa`；SHA256SUMS/manifest/verify 更新；详见 `ios/Jailbreak/README.md` 与 `docs/ios/RELEASE-VERIFICATION.md`。
- **发布清理**：移除 `.toolchain/`（382MB）、`ios/Build/`（894MB）、`.DS_Store`、`__pycache__`、`xcuserdata`、`/tmp` 临时文件；保留源码、文档/证据、`ios/Jailbreak/` 安装包。
- **文档**：新增顶层 `RELEASE-NOTES-0.7.0-ios.2.md`、`docs/ios/RELEASE-VERIFICATION.md`；更新 `ios/README.md`、`docs/ios/HANDOFF-REPORT.md`、`RUNTIME-VERIFICATION.md`/`DEVICE-VERIFICATION.md` 头注、`ios/Jailbreak/README.md`。
- **功能行为**：相对 `.1` 无游戏逻辑/布局改动；`.1` 的真机/模拟器功能证据继续适用（见下）。

### `.2` 实际复验（2026-12-24 18:05–18:15）

- 原包 `SHA256SUMS` **360/360 OK**；Fixtures `compared=30 skipped_volatile=1 bad=0`。
- 主机：`RENDER=PASS`（17 张设计对照图，版本 `.2`）；`FLOW=PASS`（seed95 totals `[16,-3,-1,-12]`）；`RESTORE=PASS`；exchange `FLOW=PASS`（seed11）；`hit: passed=23 failed=0 total=23`；`HOST VERIFY OK`。
- 直接 ad-hoc 构建：device 20.09 MB、simulator 26.50 MB，各 **36/36 PASS**。
- Xcode 模拟器：Debug `build-for-testing` 成功；Release **BUILD SUCCEEDED**、**36/36 PASS**。
- `.2` 模拟器全量 UI Test：**3 tests / 0 failures / 153.456s**（`testExchangeAndSelfKong` 45.127s、`testHomeAndGameplay` 49.225s、`testWindowTimeoutAndAiOnly` 59.104s）；`APP_START version=0.7.0-ios.2`；`SELFTEST 53/53`；自动过 **8.047s**；`ai_only` **6 次 `AI_STEP`、1.360s**；`SETTLED totals=[16,-3,-1,-12]`。
- Release 真机签名构建（generic iOS，Team `89AFM7927F`）成功；越狱包重打并校验：ad-hoc App **36/36 PASS**、IPA/两个 deb 解包 `codesign --verify --deep --strict` 通过、`md5sums` 628/628、三包二进制一致、无 `embedded.mobileprovision`。
- `.2` 真机复跑：**未复跑**（发布时 iPhone SE 为 `unavailable`，用户准备更换新 iPhone）；`.1` 真机证据（见下）为同一代码仅版本字符串不同。新机连接后按 `docs/ios/RELEASE-VERIFICATION.md` §6 复跑。
- 证据：`docs/ios/evidence/ios-release-0.7.0-ios.2/`、`docs/ios/RELEASE-VERIFICATION.md`。

## 0.7.0-ios.1 — 2026-12-24（首版，单机）

**基线**：mjpilot 0.7.0（提交 `842e4f8`，标签 `v0.7.0`）；契约 `mobile-view/v1`；未修改任何 `mjpilot/` 核心文件。

### 新增

- **iOS App target**：原生 SwiftUI/Canvas 单机客户端（`ios/MJPilot/`，bundle `com.mjpilot.ios`，营销版本 `0.7.0`，build `1`，构建标签 `0.7.0-ios.1`）。
  - 首页：牌扇/标题、单机开局、难度（简单/普通/困难，持久化）、换三张开关（持久化）、玩法说明、联网入口占位（敬请期待，明确未开放）。
  - 完整单机对局：定缺、换三张（同花色选 3 张）、出牌（点选上浮/再点打出）、响应窗口（胡→杠→碰→过 + 8 秒倒计时 + 超时自动过）、自摸胡、暗杠/补杠/打杠、多杠选择面板、托管（约 420ms/步）、已胡后 `ai_only` 约 200ms/步 `ai_step` 逐张推进。
  - 结算：摘要（按本局得失排名、番型/花猪/查叫描述、累计分、副露+手牌+胡牌张金框「胡」角标）、详情（逐笔 ledger 按 方向+对方+reason 合并）、终局牌桌回看（其他三家牌背+胡牌张+副露；自己手牌明牌，与 Android 对齐）、再来一局/返回大厅、下一局庄家提示。
  - 断点恢复：每次状态变化自动写受信存档；冷启动自动恢复；进入后台立即保存；回前台重新同步 `state()` 与窗口倒计时；主动返回大厅清档；恢复时受信重绑 `data_dir`/`profile_path`。
  - 调试日志：`Application Support/MJPilot/logs/mjpilot-game.log`，按天覆盖，不记录隐藏手牌/完整存档。
  - 启动自检：自动运行 `contract.selftest`（53 条向量 + bridge smoke），首页展示结果，并写 `evidence/selftest.json`、`runtime-info.json`。
- **CPython 3.12 嵌入**：复用 Gate 探针的 C 嵌入层、Swift 封装与分发 shim（`ios/MJPilot/Native/`）。Python-Apple-support 3.12-b15 / CPython 3.12（macOS 主机 3.12.10；iOS 运行时实测 3.12.16）；动态 `Python.framework` + 12 个扩展框架（`_bisect,_bz2,_datetime,_json,_lzma,_opcode,_random,_sha2,_sqlite3,_uuid,math,zlib`）。C 嵌入层加入 `pthread_mutex` 串行化整次调用，修复 GIL 不足以串行化 `auto_step` 的并发竞态。
- **工程与构建**：`ios/MJPilot.xcodeproj`（Ruby xcodeproj 生成，共享 scheme `MJPilot`，含 AppIcon 资产、Embed Python.xcframework、末阶段 `xcode_process_python.sh`）；无 xcodebuild 的直接工具链构建脚本 `build_ios_app.sh`（device/simulator ad-hoc `.app`）；`fetch_python_apple_support.sh`、`bootstrap.sh`、`verify_ios_app.py`。
- **主机验证工具**：`ios/preview/RenderHarness.swift`（render/flow/restore/hit）；`ios/Fixtures/`（21 状态 + 9 traces，由 bridge-audit 生成）；`verify_host.sh`、`render_screenshots.sh`。
- **文档**：`docs/ios/HANDOFF-REPORT.md`、`docs/ios/gate-spike.md`、`docs/ios/state-matrix.md`、`design/21-ios-ux-spec.md`、`ios/README.md`、本文件；截图/验证证据在 `docs/ios/evidence/`。

### 验证（本机）

- 原包基线：`SHA256SUMS` 360/360 OK；838 tests OK（1 skipped）；53 vectors；Fixtures `compared=30 skipped_volatile=1 bad=0`。
- 主机真实 CPython：`selftest` 53/53 + bridge smoke；`HOST_GATE=PASS`、`HOST_RESTORE=PASS`（Gate）；最终 AppModel 流程 `FLOW=PASS`（seed95：`liuju=true`、`totals=[16,-3,-1,-12]`、窗口超时 1、自摸 1、aiTicks 6，与 Fixtures `settled_selfdraw` 一致）；`RESTORE=PASS`（新进程恢复并续打）；换三张+暗杠 `FLOW=PASS`（seed11，`totals=[-2,0,1,1]`）；命中布局 23/23。
- iOS 静态：device/simulator 各 36/36 PASS；ad-hoc 签名 `codesign --verify --deep --strict` 通过；`_Py*` 全部由随包 Python.framework 解析；12/12 扩展框架 `.fwork/.origin` 往返一致；包内核心源与交接包逐字节一致；53 向量、28 牌面在包内。
- 主机渲染 17 张 390×844@2x 截图（基于真实 bridge fixtures；首页自检为真实 CPython 结果）。

### 运行验证追加（2026-12-24 15:15–15:36；模拟器 PASS）

用户完成 Xcode 许可/首启/runtime 安装后：
- `xcodebuild` Debug、Release 均 **BUILD SUCCEEDED**；`build-for-testing` 成功；Release 模拟器 App 29.07MB/628 files，36/36 静态核验；`Assets.xcassets` 的 AppIcon 由 `actool` 正常编译。
- 新增 `MJPilotUITests` UI Test target；真实 iPhone 18 Pro（402×874，iOS 27.3）上真实触摸：首页自检 53/53 → 单机 → 定缺 → 15 次出牌 → 响应窗口（碰/过，倒计时）→ 结算摘要 → 再来一局 → 第 2 局；`Executed 1 test, with 0 failures`（seed143 64.07s）；随机 seed 另一次 59.10s / 16 次出牌通过。
- 真实容器写入 `Application Support/MJPilot/{trusted_session.json, ai_profiles.json, evidence/selftest.json, evidence/runtime-info.json, logs/mjpilot-game.log}`；`.fwork` 扩展实际加载（`_random,_sha2,zlib,_json,math` 等）；自检 53/53 + bridge smoke。
- 杀进程后重新 launch：`RESTORE round=2 phase=miss totals=[-24,9,6,9]`，自动回到第 2 局定缺；`sim-07-cold-restore.png`。Release 构建安装后同样恢复 + 53/53。
- 首次模拟器启动暴露并修复：`xcode_process_python.sh` 漏装 XCFramework 公共 `lib/python3.12`（encodings/codecs），导致 `Py_InitializeFromConfig ... init_fs_encoding` 失败；修复为“公共 stdlib + slice sysconfigdata/lib-dynload”合并安装。
- 体验/可测性修正：响应窗口底部提示改为「请选择操作 · 或等待倒计时自动过」；`ai_only` 阶段隐藏误导性「点牌选择」提示并禁用托管点击；Canvas 暴露 accessibilityValue；Debug 构建支持 `MJPILOT_UI_SEED` 固定 seed（正式包忽略）。
- 证据：`docs/ios/RUNTIME-VERIFICATION.md`、`docs/ios/evidence/ios-runtime/`（xcodebuild/UI Test 日志、真实容器日志/自检、`sim-01…08` 真实模拟器截图）。

### 第二轮模拟器补测（2026-12-24 16:18–16:34）

- `testWindowTimeoutAndAiOnly`（seed95）：首个响应窗口不点击，App 日志 `WINDOW_OPEN 16:23:54.014 → WINDOW_TIMEOUT 16:24:02.059 → ACTION pass`，**8.045s 自动过**；自摸后 `ai_only` 逐张推进：**6 次 `AI_STEP`**（wall 5→4→3→2→1→0，约 0.2–0.3s/步，共 1.298s）→ 结算 `totals=[16,-3,-1,-12]`；随后真实点击 结算详情 → 终局牌桌回看 → 返回结算 → 再来一局。
- `testExchangeAndSelfKong`（seed11）：首页开换三张（标签变「开」）→ 选 3 张条，2/3 时确认按钮禁用 → 确认 → 定缺 → 13 次出牌 → 自回合点「杠」→ `kong_an tile=17` → 结算 `totals=[-2,0,1,1]` → 第 2 局仍为换三张。
- 全量 `MJPilotUITests`：**3 tests / 0 failures / 149.054s**；`testHomeAndGameplay` 的 `manualWindows` 含一次 `win`，响应窗口点「胡」也实际走通。
- 调试/测试性增强：`AppModel` 新增 `WINDOW_OPEN/WINDOW_TIMEOUT/AI_ONLY/AI_STEP/AUTO_STEP` 日志；Debug-only `MJPILOT_UI_RESET`（清存档/偏好/日志）与 `MJPILOT_UI_SEED`；修复 reset 后日志目录不重建问题；Canvas accessibilityValue 增加 `handTiles/missing/kongs`。
- 新增模拟器截图 `sim-09…20`（倒计时、自摸按钮、ai_only、龙七对结算/详情/回看、换三张选牌、暗杠副露、第 2 局换三张）。
- 仍未逐项实点：托管整局 `auto_step`、多杠选择面板、响应「碰/杠」点击、点炮/抢杠胡、换三张错误提示；上架仍未验证。

### 真机验证（2026-12-24 17:00–17:30；iPhone SE 2 / iOS 26.6.1）

- Personal Team `89AFM7927F`（Apple Development: lili.hw@gmail.com）签名构建成功；`devicectl` 安装到 iPhone SE 第二代（375×667 小屏），信任证书后启动成功。
- 真机 `selftest.json` **53/53 + bridge**；`runtime-info.json`：CPython **3.12.16**、utf8、扩展模块 `_random/_sha2/zlib/_json/math` 等实际加载；启动→SELFTEST 约 0.56s；真实沙盒日志/自检/存档正常。
- 真机 XCUITest 3 场景全部 0 failures：`testWindowTimeoutAndAiOnly` 71.914s（自动过 **8.036s**；ai_only **6 次 `AI_STEP`** 共 **1.212s**；自摸；详情/回看；第 2 局）；`testExchangeAndSelfKong` 60.229s（换三张选牌、`kong_an tile=17`、窗口点胡、15 次出牌、结算、第 2 局换三张）；`testHomeAndGameplay` 54.529s（14 次出牌、6 窗口含点胡、结算、第 2 局）。
- 真机冷恢复：`RESTORE round=2 phase=miss totals=[7,3,-7,-3]`，随后 `SELFTEST 53/53`；完整存档只留设备沙盒，证据仅留脱敏元数据。
- 25 张真机截图（750×1334）确认 375×667 小屏首页/定缺/换三张/牌桌/窗口/暗杠/自摸/ai_only/结算/详情/回看/第 2 局完整显示，无截断/重叠；证据 `docs/ios/DEVICE-VERIFICATION.md`、`docs/ios/evidence/ios-device/`。
- 为兼容小屏/真机：HomeView 标题暴露 `home.metrics` accessibilityValue（u/dh，供测试精确计算安全区）；UI Test geometry 改为读取它，适配 iPhone SE（safeTop=19.06、safeBottom=0、dh=690.133）；测试增加 `XCTAttachment` 截图与较长超时；HomeView/UI 测试相关代码重新构建并验证。
- 真机 UI 测试需在 iPhone 设置→开发者→启用 UI 自动化，并保持解锁/常亮、信任开发者证书；`build-for-testing` 需 `DEVELOPMENT_TEAM=89AFM7927F -allowProvisioningUpdates` 为 runner 自动生成 profile。

### 仍未验证 / 未实现

- **上架未验证**：TestFlight/App Store 归档与审核未做（Personal Team 不支持，需付费账号/证书/隐私清单）；免费签名约 7 天到期。

### 越狱 / 侧载安装包（2026-12-24 17:56–17:58；未在越狱设备实测）

- 新增 `ios/scripts/package_jailbreak.py`：以 Xcode **Release-iphoneos** 构建（优化二进制 + 编译 `Assets.car`/AppIcon）为输入，删除 Apple Development 签名、`embedded.mobileprovision`、调试动态库，逐个 ad-hoc 重签嵌套 framework 与 App。
- 输出到 `ios/Jailbreak/`：
  - `mjpilot-ios_0.7.0-ios.1_iphoneos-arm64_rootless.deb`（`/var/jb/Applications/MJPilot.app`，Dopamine/palera1n rootless 等，`Architecture: iphoneos-arm64`）；
  - `mjpilot-ios_0.7.0-ios.1_iphoneos-arm_rootful.deb`（`/Applications/MJPilot.app`，rootful 越狱，`Architecture: iphoneos-arm`）；
  - `mjpilot-ios-0.7.0-ios.1-jailbreak.ipa`（TrollStore / AppSync / 越狱侧载，`Payload/MJPilot.app`，ad-hoc，无描述文件）；
  - `SHA256SUMS`、`manifest.json`、`verify/device-verify.txt`、`README.md`。
- 校验：ad-hoc App `verify_ios_app.py --slice device` **36/36 PASS**；IPA 解包后与两个 deb 解包后均 `codesign --verify --deep --strict` 通过（`Signature=adhoc`, `TeamIdentifier=not set`，无 `embedded.mobileprovision`）；deb 为 `debian-binary + control.tar.gz + data.tar.gz`，`postinst/postrm` 刷新 uicache，`md5sums` 628 项全部匹配；三包 App 二进制一致。
- 兼容性：**arm64 only、MinimumOSVersion=16.0**；未在越狱设备上实机安装/启动/对局；iOS ≤ 15 的越狱机需另行评估降级部署目标（未做）。
- 系统级锁屏/物理 Home 后台挂起/内存回收/网络切换未实测（已测真机/模拟器进程终止→冷恢复）；托管整局、多杠选择面板、响应「碰/杠」点击、点炮/抢杠胡、换三张错误提示未逐项实点；其他真机型号/旧系统/iPad/横屏、真机性能剖析未做。
- 联网对战（阶段二）未实现；首页仅占位并提示后续开放。
- 直接 ad-hoc 构建未编译 Assets.car（`actool` 因 Xcode first-launch 插件不可用）；Xcode 工程已配置 AppIcon。
- 未做 App Store 归档、隐私清单、审核；ad-hoc 签名不能替代 Apple 证书。
- 无音效/动画；横屏/平板未适配；跨局历史回看未做（bridge 仅保留当前局 settle）。
- 直接 ad-hoc 构建不含编译后的 Assets.car/AppIcon；Xcode 构建已包含。

### 契约/核心缺口（仅记录，未改核心）

1. `act('kong_an'/'kong_add', tile=…)` 不校验 tile；iOS 只发 `kongs[]` 的 `{kind,tile}` 规避。
2. `auto_step` 托管代理未播种、不可复现；截图/回归用 fixtures，不用 auto_step。
3. `load_session` 不重绑 `data_dir`/`profile_path`；iOS 在受信侧重绑。
4. `settle` 仅在 `over` 后出现且不保留历史局；`next_round` 后旧局不可回看。
5. `window_seconds` 不在 state；iOS 进度分母固定 8s，超时以 `window.left` 为准。
6. 实际嵌入为动态 `Python.framework`（3.12-b15 无静态 `.a`），与 README-FIRST 的「静态嵌入」候选描述不同；详见 `docs/ios/gate-spike.md`。
