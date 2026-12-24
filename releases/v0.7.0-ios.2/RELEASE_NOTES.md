# mjpilot iOS 0.7.0-ios.2 — 发布说明

- 发布日期：2026-12-24（Asia/Shanghai）
- 版本：**`0.7.0-ios.2`**（营销版本 `0.7.0`，build **`2`**，bundle id `com.mjpilot.ios`）
- 核心/契约：mjpilot `0.7.0`（提交 `842e4f8`，标签 `v0.7.0`）/ `mobile-view/v1`，**核心零改动**
- 原交接基线：`SHA256SUMS` **360/360 OK**；原 `README-FIRST.md`、`VERSION.md`、`RELEASE_NOTES.md`、`CHANGELOG.md` 等保持原样（历史快照）；iOS 交付以本文件、`ios/README.md`、`docs/ios/` 为准。

## 一句话

`0.7.0-ios.2` 是 iOS 客户端首个**真机验证通过 + 带越狱/侧载安装包 + 清理后的完整工作区**发布版：模拟器（iPhone 18 Pro / iOS 27.3）与真机（iPhone SE 2 / iOS 26.6.1，375×667 小屏）均完成真实启动、CPython 自检 53/53、真实触摸完整对局、结算/回看、冷恢复；`.2` 重新跑通主机、静态核验、模拟器全量 UI 测试并重打安装包。

## 交付物

| 交付物 | 位置 |
|---|---|
| 清理后的完整工作区 | 当前目录（源码 + 文档 + 证据 + 安装包；已移除 `.toolchain`、`ios/Build` 等构建缓存） |
| 完整工作区归档 | 未随 Git 分发（单文件约 150MB，超过 GitHub 100MB 限制）；保留在发送端/本地归档 |
| 越狱/侧载安装包（保留） | `ios/Jailbreak/`（rootless `.deb`、rootful `.deb`、ad-hoc `.ipa`、`README.md`、`SHA256SUMS`、`manifest.json`、`verify/`） |
| 发布复验记录（`.2`） | [docs/ios/RELEASE-VERIFICATION.md](../../docs/ios/RELEASE-VERIFICATION.md)、`docs/ios/evidence/ios-release-0.7.0-ios.2/` |
| 模拟器功能验证（`.1` 详细证据） | [docs/ios/RUNTIME-VERIFICATION.md](../../docs/ios/RUNTIME-VERIFICATION.md)、`docs/ios/evidence/ios-runtime/` |
| 真机功能验证（`.1` 详细证据） | [docs/ios/DEVICE-VERIFICATION.md](../../docs/ios/DEVICE-VERIFICATION.md)、`docs/ios/evidence/ios-device/` |
| 接手总报告 | [docs/ios/HANDOFF-REPORT.md](../../docs/ios/HANDOFF-REPORT.md) |
| 开发/构建/复跑指南 | [ios/README.md](../../ios/README.md)、[ios/CHANGELOG.md](../../ios/CHANGELOG.md) |
| 越狱包安装说明 | [ios/Jailbreak/README.md](../../ios/Jailbreak/README.md) |

### 保留的安装包（`ios/Jailbreak/`，`.2` 重打）

| 文件 | 大小 | SHA256 | 用途 |
|---|---|---|---|
| `mjpilot-ios-0.7.0-ios.2-jailbreak.ipa` | 6.83 MB | `9b9d82f239446f7ad7b15650d9b5fe50d62df380478957a95e5601838115deab` | TrollStore / AppSync / 越狱侧载（ad-hoc，无描述文件） |
| `mjpilot-ios_0.7.0-ios.2_iphoneos-arm64_rootless.deb` | 6.43 MB | `c1a6eb83d5162a4fb2edf2915a9b508d41eafdd9ea87bc9c5e49324c7cf81a8a` | rootless 越狱（Dopamine/palera1n rootless 等）→ `/var/jb/Applications/MJPilot.app` |
| `mjpilot-ios_0.7.0-ios.2_iphoneos-arm_rootful.deb` | 6.43 MB | `9a7a7337f8c437b647250e0001425970ae46fc0993905855702c99069f53cd9e` | rootful 越狱 → `/Applications/MJPilot.app` |

- 三个包内是同一份 **Xcode Release-iphoneos 优化 App**（20.93 MB / 628 files，含 `Assets.car` + AppIcon、CPython 3.12.16 运行时、12 扩展框架、stdlib、`mjpilot` 核心、28 张牌面）；ad-hoc 签名（`Signature=adhoc`, `TeamIdentifier=not set`），无 `embedded.mobileprovision`。
- 兼容：**arm64 only、iOS ≥ 16.0**；普通未越狱 iPhone 不能安装；**未在越狱设备实机安装/启动**（本机无越狱设备）；安装/报错处理见 [ios/Jailbreak/README.md](../../ios/Jailbreak/README.md)。
- 旧 `.1` 包已由 `.2` 替换（文件名/哈希不同）；`.1` 的构建记录保留在 `docs/ios/CHANGELOG.md` 与 `docs/ios/evidence/`。

## `.2` 改了什么

1. **版本升级**：`0.7.0-ios.2` / build `2`；更新 `Info.plist`、`AppInfo`、首页/规则页版本提示、`verify_ios_app.py` 期望值、`package_jailbreak.py` 默认版本。
2. **Xcode 工程可复现**：重新运行 `ios/scripts/gen_xcodeproj.rb` 生成 `ios/MJPilot.xcodeproj`；App 与 UI Test target 均默认写入 Personal Team `89AFM7927F`（`MJPILOT_DEVELOPMENT_TEAM` 可覆盖）；`CURRENT_PROJECT_VERSION=2`；共享 scheme 与 UI Test target 保留。此前团队只在 App target 且由 Xcode 手工写入。
3. **发布整理**：新增本文件、`docs/ios/RELEASE-VERIFICATION.md`；更新 `ios/README.md`、`ios/CHANGELOG.md`、`ios/Jailbreak/README.md`、`docs/ios/HANDOFF-REPORT.md` 及运行/真机报告头注。
4. **清理开发环境**：移除 `.toolchain/`（382 MB）、`ios/Build/`（894 MB）、`.DS_Store`、`__pycache__`、`xcuserdata`、`/tmp` 测试临时文件；保留源码、文档、证据与安装包。
5. **重打越狱/侧载安装包**：从 `.2` Release 真机构建重新生成并校验。

> 功能行为相对 `.1` 无改动；`.1` 已详细验证的模拟器/真机功能（自动过 8s、`ai_only` 逐张、自摸、详情/回看、换三张、暗杠、窗口点胡/过、冷恢复、375×667 小屏布局）由 `.2` 主机 + 模拟器全量 UI + 静态核验复验；`.2` 真机复跑待新 iPhone 连接后进行。

## `.2` 实际复验结果（本机）

| 项 | 结果 |
|---|---|
| 原包基线 | `SHA256SUMS` **360/360 OK**；Fixtures `compared=30 skipped_volatile=1 bad=0` |
| 主机 | `RENDER=PASS`（17 张设计对照图）；`FLOW=PASS`（seed95 totals `[16,-3,-1,-12]`）；`RESTORE=PASS`；exchange `FLOW=PASS`（seed11）；`hit: passed=23 failed=0 total=23`；`HOST VERIFY OK` |
| 直接 ad-hoc 构建 | device 20.09 MB / simulator 26.50 MB；各 **36/36 PASS** |
| Xcode 模拟器 | Debug `build-for-testing` 成功；Release **BUILD SUCCEEDED**、**36/36 PASS** |
| `.2` 模拟器全量 UI Test | **3 tests / 0 failures / 153.456s**：`testExchangeAndSelfKong` 45.127s、`testHomeAndGameplay` 49.225s、`testWindowTimeoutAndAiOnly` 59.104s |
| `.2` 模拟器自检/时间 | `APP_START version=0.7.0-ios.2`；`SELFTEST 53/53`；自动过 **8.047s**；`ai_only` **6 次 `AI_STEP`、1.360s**；`SETTLED totals=[16,-3,-1,-12]` |
| Release 真机签名构建 | generic iOS **BUILD SUCCEEDED**（Apple Development / Team `89AFM7927F`），用于重打越狱包 |
| `.2` 越狱包 | ad-hoc App **36/36 PASS**；IPA + 两个 deb 解包后 `codesign --verify --deep --strict` 通过；`md5sums` 628/628；三包二进制一致；无描述文件 |
| `.2` 真机复跑 | **未复跑**：发布时 iPhone SE 为 `unavailable`（用户准备更换新 iPhone）；`.1` 真机证据见 `DEVICE-VERIFICATION.md`，同一代码仅版本字符串不同 |
| 越狱实机 | **未验证**（无越狱设备）；仅打包/签名/格式/载荷校验 |

详细记录与证据：[docs/ios/RELEASE-VERIFICATION.md](../../docs/ios/RELEASE-VERIFICATION.md)、`docs/ios/evidence/ios-release-0.7.0-ios.2/`。

## 已验证功能（`.1` 详细证据；`.2` 行为相同）

- **模拟器（iPhone 18 Pro / iOS 27.3）**：真实启动、CPython 53/53 + bridge、扩展模块加载；完整对局；响应窗口点「过」/点「胡」/等待 8s 自动过；自摸；`ai_only` 逐张推进；结算摘要 → 详情 → 终局回看 → 返回 → 再来一局；换三张选择/确认/错误提示约束；暗杠副露；冷恢复；Release 启动 53/53。
- **真机（iPhone SE 2 / iOS 26.6.1 / 375×667，Personal Team）**：签名构建、`devicectl` 安装、信任证书后启动；真机 CPython 3.12.16 自检 53/53；3 个 XCUITest 场景 0 failures（71.914s / 60.229s / 54.529s）；自动过 8.036s；`ai_only` 6 步 1.212s；换三张+暗杠+窗口点胡；详情/回看；冷恢复 `RESTORE round=2 phase=miss totals=[7,3,-7,-3]`；25 张真机截图确认小屏布局。
- **越狱/侧载包**：格式/签名/载荷静态校验（见上）；未在越狱设备实测。

## 仍未验证 / 未做（如实保留）

- **`.2` 真机复跑**：待新 iPhone 连接；`.1` 真机证据适用同一代码。新机需按 `ios/README.md`/`DEVICE-VERIFICATION.md` 配置：连接信任、开发者模式、启用 UI 自动化、保持解锁/常亮、安装后信任开发者证书；当前 Mac 团队 `89AFM7927F`。
- **越狱实机**：未在越狱设备安装/启动；仅支持 arm64、iOS ≥ 16.0；iOS ≤ 15 越狱机需另行评估降级部署目标（未做）；越狱工具/rootless vs rootful 选择见 `ios/Jailbreak/README.md`。
- **TestFlight / App Store**：未做（Personal Team 不支持；需付费 Apple Developer Program、Archive/导出、正式签名、隐私清单与审核）；免费签名约 7 天到期。
- **系统级**：物理锁屏/Home 后台挂起/内存回收/网络切换未测（已测进程终止→冷恢复）；其他真机型号、旧 iOS、iPad/横屏、真机内存/FPS/温升/Instruments 剖析未做。
- **少数交互未逐项实点**：托管 `auto_step` 整局、多杠选择面板（>1 选项）、响应「碰/杠」点击、点炮/抢杠胡、换三张错误提示；相关逻辑由宿主流程/Fixtures/模拟器覆盖，未在真机逐项点击。
- **联网对战**：阶段二未实现（首页占位）；跨局历史回看未做；无音效/动画。

## 干净工作区如何重建

发布包已删除 `.toolchain/` 与 `ios/Build/`（可由脚本重建；`ios/Jailbreak/` 安装包已保留，无需重建即可安装）。

```bash
# 在 mjpilot 仓库根目录执行
# 1) 下载/校验 Python-Apple-support 3.12-b15（~62MB 下载），stage Build/Python.xcframework + Resources，并生成 Xcode 工程
bash ios/scripts/bootstrap.sh
# 2) 主机预览/流程（可选）
ios/scripts/build_host_preview.sh && ios/scripts/render_screenshots.sh && ios/scripts/verify_host.sh
# 3) Xcode 模拟器/真机（详见 ios/README.md、docs/ios/RELEASE-VERIFICATION.md §6）
open ios/MJPilot.xcodeproj
```

- 环境：macOS + Xcode 27.3（含 iOS SDK；已接受许可；真机需 iOS 26/27 runtime/DDI 与 Apple ID Personal Team）；Ruby `xcodeproj` 1.25.1 仅重新生成工程时需要。
- `bootstrap.sh` 默认团队 `89AFM7927F`；如用其他团队：`MJPILOT_DEVELOPMENT_TEAM=<TEAM_ID> bash ios/scripts/bootstrap.sh` 或在 Xcode Signing 改。
- 真机/越狱重建步骤见 [docs/ios/RELEASE-VERIFICATION.md](../../docs/ios/RELEASE-VERIFICATION.md) §6、[docs/ios/DEVICE-VERIFICATION.md](../../docs/ios/DEVICE-VERIFICATION.md) §7、[ios/Jailbreak/README.md](../../ios/Jailbreak/README.md) §5。

## 完整工作区归档

- Mac 端交付的完整工作区压缩包为 `mjpilot-ios-handoff-v0.7.0-ios.2.zip`（约 149MB，749 个条目）。
- 由于单文件超过 GitHub 100MB 限制，该压缩包不纳入 Git 仓库；本仓库以 `ios/`、`docs/ios/`、`ios/Jailbreak/` 和本发布说明为准。
- 归档 SHA256（发送端本地）：`63da80c9b0fc3e899855cea2cfafbfe2db7593c9458abba93cc58c6cccdd8b34`。
- 归档内原交接包 `SHA256SUMS` 360/360、`ios/Jailbreak/SHA256SUMS` 3/3 已由发送端复核；本仓库发布归档的 `SHA256SUMS` 覆盖除 `MANIFEST.md`/自身外的交付物。
