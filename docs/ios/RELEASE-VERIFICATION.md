# 0.7.0-ios.2 发布复验记录（2026-12-24）

> 版本：`0.7.0-ios.2`（营销版本 `0.7.0`，build `2`，bundle id `com.mjpilot.ios`，构建标签 `0.7.0-ios.2`）
> 基线：mjpilot `0.7.0` / `mobile-view/v1`，核心未改；原包 `SHA256SUMS` 360/360 OK
> 说明：详细功能验证（模拟器/真机截图与逐项日志）在 `0.7.0-ios.1` 上完成，见 [RUNTIME-VERIFICATION.md](RUNTIME-VERIFICATION.md)、[DEVICE-VERIFICATION.md](DEVICE-VERIFICATION.md)。`.2` 的代码行为与 `.1` 相同（仅版本号/build 标签/发布文档/工程与打包脚本调整）；本文件记录 `.2` 的实际复验结果。

## 1. `.2` 相对 `.1` 的变更

- 版本升级：`0.7.0-ios.2` / build `2`；`Info.plist`（`CFBundleVersion=2`、`MJPilotBuildLabel=0.7.0-ios.2`）、`AppInfo.version/buildNumber`、首页/规则页版本提示、`verify_ios_app.py` 期望值、`package_jailbreak.py` 默认版本同步更新。
- Xcode 工程重新生成（`ios/scripts/gen_xcodeproj.rb`）：App target 与 UI Test target 均写入 `DEVELOPMENT_TEAM=89AFM7927F`（可用 `MJPILOT_DEVELOPMENT_TEAM` 覆盖）；`CURRENT_PROJECT_VERSION=2`；共享 scheme `MJPilot` 保留；UI Test target 保留。团队配置从“仅在 App target 且由 Xcode 手工写入”变为可复现。
- 越狱/侧载安装包重打为 `.2`（旧 `.1` 包由 `ios/Jailbreak/` 替换）：rootless/rootful `.deb` + ad-hoc `.ipa`，SHA256 见 §4。
- 发布整理：清理构建缓存/临时产物（见 §5）；新增本文件与顶层 `RELEASE-NOTES-0.7.0-ios.2.md`；更新 `ios/README.md`、`ios/CHANGELOG.md`、`ios/Jailbreak/README.md`、`HANDOFF-REPORT.md`。
- **无游戏逻辑/布局/交互行为改动**（`home.metrics`、UI Test 截图附件、真机 375×667 适配等已在 `.1` 的真机验证版本中）。

## 2. `.2` 实际复验结果

环境：Xcode 27.3（27C47）、iOS 27.3 Simulator runtime（`27.3 - 24C64`）、iPhone 18 Pro 模拟器（`1CB9415A-AB34-4B3B-A8A7-36910150C728`）。证据目录：`docs/ios/evidence/ios-release-0.7.0-ios.2/`。

| 项 | 结果 | 证据 |
|---|---|---|
| 原交接包完整性 | **360/360 OK**；核心零改动 | `shasum -a 256 -c SHA256SUMS`；清理后复跑 |
| Fixtures 校验 | `compared=30 skipped_volatile=1 bad=0` | `ios/scripts/capture_fixtures.py --check` |
| 主机预览构建 + 渲染 | `RENDER=PASS`（17 张设计对照图，首页版本 `.2`） | `render.log`；`docs/ios/evidence/screenshots/` |
| 主机流程/恢复/换三张+杠/命中 | `FLOW=PASS`（seed95：53/53、窗口超时、自摸、aiTicks、totals `[16,-3,-1,-12]`）；`RESTORE=PASS`；exchange `FLOW=PASS`（seed11）；`hit: passed=23 failed=0 total=23`；`HOST VERIFY OK` | `host-verify.log`；`docs/ios/evidence/host-flow*/` |
| 直接构建（ad-hoc） | device arm64 20.09 MB、simulator arm64 26.50 MB；各 **36/36 PASS** | `direct-device-verify.txt`、`direct-simulator-verify.txt` |
| Xcode Debug 构建 + UI Test 构建 | `build-for-testing` 成功；TEST BUILD SUCCEEDED | `xcodebuild-simulator-build-for-testing.log` |
| Xcode Release 模拟器构建 | **BUILD SUCCEEDED**；`verify_ios_app.py` **36/36 PASS** | `xcodebuild-simulator-release.log`、`xcode-release-sim-verify.txt` |
| 模拟器全量 UI Test（`.2`） | **3 tests / 0 failures / 153.456s** | `xcodebuild-simulator-uitest.log` |
| ├ `testExchangeAndSelfKong`（seed11） | passed **45.127s**；换三张→暗杠 `kong_an tile=17`→结算→第 2 局换三张 | 同上 |
| ├ `testHomeAndGameplay`（seed143） | passed **49.225s**；14 次出牌、6 个窗口（5 过 + 1 胡）、结算、第 2 局 | 同上 |
| └ `testWindowTimeoutAndAiOnly`（seed95） | passed **59.104s**；自动过 8.047s、`ai_only` 6 步 1.360s、自摸、详情/回看、第 2 局 | 同上；`simulator-app.log` |
| `.2` 模拟器自检/日志 | `APP_START version=0.7.0-ios.2`；`SELFTEST ok=true passed=53 failed=0 bridge=ok`；`SETTLED totals=[16,-3,-1,-12]` | `simulator-app.log`、`simulator-selftest.json` |
| Release 真机签名构建（generic iOS） | **BUILD SUCCEEDED**（Apple Development / Team `89AFM7927F`）；用于重打越狱包 | `xcodebuild-device-release.log` |
| 越狱包（`.2`）静态/格式校验 | ad-hoc App `verify_ios_app.py` **36/36 PASS**；IPA 解包 + 两个 deb 解包 `codesign --verify --deep --strict` 通过；`md5sums` 628/628；三包二进制一致；无 `embedded.mobileprovision` | `jailbreak-validation.txt`、`jailbreak-device-verify.txt`、`ios/Jailbreak/verify/device-verify.txt` |
| `.2` 真机安装/对局复跑 | **未复跑**：发布时 iPhone SE（`00008030-000429D60E83802E`）在 `devicectl` 为 `unavailable`（用户准备更换新 iPhone）；`.1` 真机证据见 [DEVICE-VERIFICATION.md](DEVICE-VERIFICATION.md)，同一代码仅版本字符串不同；新机连接后可按 §6 复跑 | `xcrun devicectl list devices`（发布时） |

### `.2` 模拟器关键时间戳（`simulator-app.log`）

```text
18:10:30.851 [WINDOW_OPEN] round=1 left=8 actions=pung,pass
18:10:38.898 [WINDOW_TIMEOUT] remaining<=0 -> auto pass     # 8.047s 自动过
18:10:54.144 [AI_ONLY] round=1 wall=5
18:10:54.198 [AI_STEP] round=1 wall=4 settled=false
18:10:54.407 [AI_STEP] round=1 wall=3 settled=false
18:10:54.604 [AI_STEP] round=1 wall=2 settled=false
18:10:54.909 [AI_STEP] round=1 wall=1 settled=false
18:10:55.204 [AI_STEP] round=1 wall=0 settled=false
18:10:55.504 [AI_STEP] round=1 wall=0 settled=true
18:10:55.504 [SETTLED] round=1 liuju=true totals=[16, -3, -1, -12]
```

- 自动过：`WINDOW_OPEN → WINDOW_TIMEOUT = 8.047s`（与 `.1` 模拟器 8.045s / 真机 8.036s 一致）。
- `ai_only`：6 次 `AI_STEP`，相邻间隔 0.209 / 0.197 / 0.305 / 0.295 / 0.300s，`AI_ONLY → SETTLED = 1.360s`（`.1` 模拟器 1.298s / 真机 1.212s，正常调度抖动）。
- 结算 `totals=[16,-3,-1,-12]` 与宿主/Fixture 一致。

## 3. 真机状态（`.2`）

- 发布清理时真机不可用；`.2` **未**在物理 iPhone 上安装/复跑。
- `0.7.0-ios.1` 真机验证（iPhone SE 2 / iOS 26.6.1）：安装启动、53/53、3 场景 XCUITest 0 failures、自动过 8.036s、ai_only 6 步 1.212s、换三张+暗杠+窗口点胡、冷恢复 `RESTORE round=2`；完整证据在 `docs/ios/evidence/ios-device/` 与 [DEVICE-VERIFICATION.md](DEVICE-VERIFICATION.md)。
- 新 iPhone 连接并完成 [DEVICE-VERIFICATION.md §7](DEVICE-VERIFICATION.md) 的信任/开发者模式/UI 自动化/保持解锁后，可运行 `.2` 真机复验（见 §6）。

## 4. `.2` 越狱/侧载安装包（`ios/Jailbreak/`）

| 文件 | 大小 | SHA256 |
|---|---|---|
| `mjpilot-ios-0.7.0-ios.2-jailbreak.ipa` | 6,825,706 B（6.83 MB） | `9b9d82f239446f7ad7b15650d9b5fe50d62df380478957a95e5601838115deab` |
| `mjpilot-ios_0.7.0-ios.2_iphoneos-arm64_rootless.deb` | 6,434,310 B（6.43 MB） | `c1a6eb83d5162a4fb2edf2915a9b508d41eafdd9ea87bc9c5e49324c7cf81a8a` |
| `mjpilot-ios_0.7.0-ios.2_iphoneos-arm_rootful.deb` | 6,433,148 B（6.43 MB） | `9a7a7337f8c437b647250e0001425970ae46fc0993905855702c99069f53cd9e` |

- 构建来源：`xcodebuild -configuration Release -destination 'generic/platform=iOS'`（`.2`，含 AppIcon/Assets.car 的优化二进制），去除 Apple 签名与描述文件后 ad-hoc 重签。
- 兼容性：arm64、iOS ≥ 16.0；rootless 装到 `/var/jb/Applications/MJPilot.app`，rootful 装到 `/Applications/MJPilot.app`，IPA 供 TrollStore/AppSync/越狱侧载；普通未越狱 iPhone 不能安装。
- **未在越狱设备实机安装/启动**；安装说明与限制见 [ios/Jailbreak/README.md](../../ios/Jailbreak/README.md)。

## 5. 发布清理（开发环境）

已从工作区移除（均可重建/重新获取）：

- `.toolchain/`（约 382 MB）：Python-Apple-support 下载/构建缓存；`ios/scripts/bootstrap.sh` 可重新下载并生成。
- `ios/Build/`（约 894 MB）：`DerivedData`、`Python.xcframework`、直接构建的 ad-hoc App、`JailbreakWork`、`.xcresult`、主机预览临时文件；`bootstrap.sh` + 构建脚本可重建。
- `.DS_Store`、`__pycache__`、`*.pyc`、Xcode `xcuserdata`、`/tmp` 下本轮测试临时文件。

保留：

- 全部源码、脚本、Xcode 工程（`ios/MJPilot.xcodeproj`，含共享 scheme 与 UI Test target）、`ios/Fixtures`、`ios/spike` 源码与证据。
- 全部文档与证据：`docs/ios/`（含 `evidence/ios-runtime/`、`evidence/ios-device/`、`evidence/ios-release-0.7.0-ios.2/`、设计对照图）。
- 最终安装包：`ios/Jailbreak/`（3 个 `.2` 包 + `README.md` + `SHA256SUMS` + `manifest.json` + `verify/`）。
- 原交接包基线文件与 `SHA256SUMS` 未改动（360/360 OK）。

> 干净工作区没有 `ios/Build` 与 `.toolchain`；首次构建/重跑测试前先执行 `bash ios/scripts/bootstrap.sh`（需要网络下载 Python-Apple-support 3.12-b15，约 62 MB 下载 + 解压；本机脚本会校验 SHA256）。越狱安装包已随包保留，不需要重建即可使用。

**发布归档**：`/Users/lixiaobai/AIWork/mjpilot/mjpilot-ios-handoff-v0.7.0-ios.2.zip`（约 149 MB，749 个条目）；SHA256 见同目录 `mjpilot-ios-handoff-v0.7.0-ios.2.zip.sha256`。已解包复核：原包 `SHA256SUMS` 360/360 OK、`ios/Jailbreak/SHA256SUMS` 3/3 OK、`unzip -tq` 无错误；归档内不含 `.toolchain/`、`ios/Build/`、`.DS_Store`、`__pycache__`。

## 6. 复跑（`.2`，新机/新环境）

```bash
cd /Users/lixiaobai/AIWork/mjpilot/mjpilot-ios-handoff-v0.7.0
# 干净工作区首次准备（下载/校验 Python-Apple-support、stage Build/、生成工程）
bash ios/scripts/bootstrap.sh
# 主机 + 模拟器静态/UI（模拟器 UDID 以 xcrun simctl list devices 为准）
ios/scripts/build_host_preview.sh && ios/scripts/verify_host.sh
xcodebuild -project ios/MJPilot.xcodeproj -scheme MJPilot -configuration Debug \
  -destination 'platform=iOS Simulator,id=<UDID>' -derivedDataPath "$PWD/ios/Build/DerivedData" \
  -only-testing:MJPilotUITests test
# 真机（连接新 iPhone、解锁、开发者模式 + UI 自动化 + 信任证书后）
xcodebuild build-for-testing -project ios/MJPilot.xcodeproj -scheme MJPilot -configuration Debug \
  -destination 'platform=iOS,id=<DEVICE_UDID>' -derivedDataPath "$PWD/ios/Build/DerivedData" \
  DEVELOPMENT_TEAM=89AFM7927F -allowProvisioningUpdates
xcodebuild test-without-building -project ios/MJPilot.xcodeproj -scheme MJPilot -configuration Debug \
  -destination 'platform=iOS,id=<DEVICE_UDID>' -derivedDataPath "$PWD/ios/Build/DerivedData" \
  -only-testing:MJPilotUITests DEVELOPMENT_TEAM=89AFM7927F -allowProvisioningUpdates
```

> `bootstrap.sh` 会用 `gen_xcodeproj.rb` 重新生成工程；默认团队 `89AFM7927F`（可用 `MJPILOT_DEVELOPMENT_TEAM=<TEAM_ID>` 覆盖）。若重新生成后 Xcode 报签名问题，在 Xcode → Signing & Capabilities 选择你的 Team。
