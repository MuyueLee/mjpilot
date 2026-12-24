# iOS 真机验证（iPhone SE 第二代 / iOS 26.6.1，2026-12-24 追加）

> 对应构建：`0.7.0-ios.1`（真机功能验证基线；`.2` 发布时旧机 unavailable，未复跑；新 iPhone 连接后按 [RELEASE-VERIFICATION.md](RELEASE-VERIFICATION.md) §6 复跑）
> 真机：**iPhone SE（第二代，iPhone12,8，375×667 pt @2x，小屏紧凑档）** · **iOS 26.6.1** · 设备名 `Xiaomi@L` · UDID `00008030-000429D60E83802E`
> 签名：`Apple Development: lili.hw@gmail.com (6WLZG28D99)` · Personal Team `89AFM7927F` · `iOS Team Provisioning Profile: com.mjpilot.ios`（UI Test runner：`com.mjpilot.ios.uitests.xctrunner`）
> 构建/主机：Xcode 27.3（27C47）· macOS 27.2.1 arm64 · 主机端 Python-Apple-support macOS 3.12.10；**iOS 设备/模拟器内嵌 CPython 运行时实际为 3.12.16**（见 §2）

## 0. 结论

| 项 | 结果 | 证据 |
|---|---|---|
| 真机签名构建 | **PASS** | `xcodebuild -destination 'generic/platform=iOS' build` → BUILD SUCCEEDED；App 由 Apple Development 证书签名，Team `89AFM7927F`；`embedded.mobileprovision` 自动生成（`xcodebuild-device-generic.log`） |
| 安装到 iPhone SE | **PASS** | `xcrun devicectl device install app` → App installed；桌面出现「川麻血战」0.7.0（`install.log`、`launch.log`） |
| 真机首次启动 | **PASS** | 信任开发者证书后 `devicectl device process launch` 成功；`APP_START version=0.7.0-ios.1`；进程存活 |
| 真机 CPython 自检 | **PASS** | `selftest.json`：`ok:true, passed:53, failed:0, bridge.ok:true`；`runtime-info.json`：CPython **3.12.16**、`utf8_mode=true`、扩展模块 `_random/_sha2/zlib/_json/math/...` 实际加载；耗时约 0.56s（17:21:03.279→03.839） |
| 真机真实触摸完整对局（小屏） | **PASS（3 个场景）** | XCUITest 在 iPhone SE 上实跑：`testWindowTimeoutAndAiOnly` 71.9s、`testExchangeAndSelfKong` 60.2s、`testHomeAndGameplay` 54.5s，全部 0 failures |
| 真机 8 秒自动过 | **PASS** | 设备日志 `WINDOW_OPEN 17:21:21.163 → WINDOW_TIMEOUT 17:21:29.199 → ACTION pass 17:21:29.201`，**8.036s**；期间未点击（`device-timeout-ai.log`） |
| 真机 `ai_only` 逐张推进 | **PASS** | 设备日志 `AI_ONLY 17:21:46.829 wall=5` → **6 次 `AI_STEP`**（间隔 0.220/0.194/0.305/0.192/0.230s）→ `SETTLED 17:21:48.041`，共 **1.212s**，totals `[16,-3,-1,-12]` |
| 真机结算/详情/终局回看 | **PASS** | 真实触摸 `settle.detail` → `detail.review` → `review.back` → `settle.next` 均成功；真机截图 `device-11-detail.png`、`device-12-review.png` |
| 真机换三张 + 暗杠 + 窗口点胡 | **PASS** | `testExchangeAndSelfKong`（seed11）：首页开换三张 → 选 3 张条 → 确认 → 15 次出牌 → 点杠 `kong_an tile=17` → 窗口 `win,pung,pass` 点「胡」→ 结算 → 第 2 局换三张；截图 `device-exchange_kong-*.png` |
| 真机响应窗口点「过」/「胡」 | **PASS** | seed95：窗口 `pung,pass` 手点「过」两次 + 首个窗口自动过；seed143：6 个窗口 `["pass","pass","pass","pass","pass","win"]`，最后点胡成功 |
| 真机冷恢复 | **PASS** | 测试结束进程终止后重新 `devicectl process launch`：设备日志 `RESTORE round=2 phase=miss settled=false totals=[7,3,-7,-3]`、`SELFTEST 53/53`；`device-cold-restore.log`、`trusted-session-meta.json` |
| 小屏（375×667）视觉 | **PASS（观察）** | 25 张真机截图：首页、定缺、换三张选牌、牌桌、响应窗口、暗杠副露、ai_only、结算摘要、详情、回看、第 2 局全部在 4.7 英寸屏完整显示，无截断/按钮不可达；详见 §4 |
| TestFlight / App Store | **未验证** | Personal Team 不支持；需付费 Apple Developer Program、Archive/导出、隐私清单与审核 |

**至此，`README-FIRST.md` 要求的“模拟器与真机实际运行”均已完成**：模拟器（iPhone 18 Pro / iOS 27.3）与真机（iPhone SE 2 / iOS 26.6.1）都通过启动、CPython 自检 53/53、真实触摸完整对局、结算/回看、冷恢复；真机额外验证了 375×667 紧凑布局。

## 1. 从签名到真机启动的过程

1. **Developer Mode**：用户在 iPhone 上开启（Settings → Privacy & Security → Developer Mode → 重启确认）；`devicectl details` 显示 `Developer Mode Status: Enabled (1)`，DDI 成功挂载，`devicectl device info processes` 可列出进程。
2. **Personal Team / 证书**：`security find-identity -v -p codesigning` 显示 `Apple Development: lili.hw@gmail.com (6WLZG28D99)`；项目 App target 的 Debug/Release 已设置 `DEVELOPMENT_TEAM = 89AFM7927F`（用户在 Xcode 中配置）。
3. **真机签名构建**（无需设备在线即可完成）：
   ```bash
   xcodebuild -project ios/MJPilot.xcodeproj -scheme MJPilot -configuration Debug \
     -destination 'generic/platform=iOS' -derivedDataPath "$PWD/ios/Build/DerivedData" build
   # -> ** BUILD SUCCEEDED **
   # 自动生成 iOS Team Provisioning Profile: com.mjpilot.ios
   # 产物：ios/Build/DerivedData/Build/Products/Debug-iphoneos/MJPilot.app（23MB，签名 Team 89AFM7927F）
   ```
   注意：`xcodebuild build-for-testing` 的 UI Test runner 需要额外 `DEVELOPMENT_TEAM=89AFM7927F -allowProvisioningUpdates`，才会自动创建 `com.mjpilot.ios.uitests.xctrunner` 的 profile。
4. **安装与信任**：
   - `xcrun devicectl device install app --device 00008030-000429D60E83802E .../Debug-iphoneos/MJPilot.app` → `App installed`（桌面出现「川麻血战」）。
   - 首次 `process launch` 被系统拒绝：`invalid code signature, inadequate entitlements or its profile has not been explicitly trusted by the user`。
   - 用户在 iPhone **设置 → 通用 → VPN 与设备管理 → 开发者 App → Apple Development: lili.hw@gmail.com → 信任** 后，再次启动成功。
5. **UI 自动化权限**：第一次跑 XCUITest 报 `Timed out while enabling automation mode`；用户在 iPhone **设置 → 开发者 → 启用 UI 自动化** 并保持解锁后，重跑通过（`xcodebuild-device-uitest-timeout.log`）。
6. **冷启动**：测试结束 App 被终止；`devicectl device process launch` 再次启动，从真实沙盒 `trusted_session.json` 恢复第 2 局（见 §3）。

## 2. 真机运行环境（`runtime-info.json`）

```json
{
  "executable": "/private/var/containers/Bundle/Application/.../MJPilot.app/MJPilot",
  "extension_modules": ["_bisect","_bz2","_json","_lzma","_opcode","_random","_sha2","math","zlib"],
  "filesystem_encoding": "utf-8",
  "mjpilot_version": "0.7.0",
  "python_implementation": "cpython",
  "python_version": "3.12.16",
  "prefix": "/private/var/containers/Bundle/Application/.../MJPilot.app/python",
  "tmpdir": "/private/var/mobile/Containers/Data/Application/.../tmp",
  "utf8_mode": true
}
```

- 真机为 arm64 设备，链接/加载随包 `Python.framework`（ios-arm64 slice）与 12 个扩展框架；实际 import 到 `_random/_sha2/zlib/_json/math` 等。
- **版本说明**：Python-Apple-support 3.12-b15 的 iOS 框架 `Info.plist` 标称 `3.12.10`，但设备/模拟器运行时 `sys.version` 与二进制构建路径均显示 **CPython 3.12.16**（`runtime-info.json` 在 iOS 模拟器与真机上都是 `3.12.16`）；macOS 主机支持包的运行探针为 **3.12.10**。两者都是 CPython 3.12，核心 53 向量与完整对局结果一致。`verify_ios_app.py` 的 `python_framework_version_3_12_10` 项核对的是 `Info.plist` 元数据，仍为 3.12.10。
- 真机实际沙盒（通过 `devicectl device copy from --domain-type appDataContainer --domain-identifier com.mjpilot.ios` 取出）：
  `Library/Application Support/MJPilot/{ai_profiles.json, trusted_session.json, evidence/{selftest.json,runtime-info.json}, logs/mjpilot-game.log}`。完整 `trusted_session.json`（含隐藏手牌/AI RNG）只留在设备沙盒，不复制进证据目录；证据里仅保留脱敏 `trusted-session-meta.json`。

## 3. 真机 XCUITest 结果

命令（设备保持解锁、UI 自动化已启用）：

```bash
xcodebuild test-without-building -project ios/MJPilot.xcodeproj -scheme MJPilot -configuration Debug \
  -destination 'platform=iOS,id=00008030-000429D60E83802E' \
  -derivedDataPath "$PWD/ios/Build/DerivedData" \
  -only-testing:MJPilotUITests/MJPilotUITests/testWindowTimeoutAndAiOnly \
  DEVELOPMENT_TEAM=89AFM7927F -allowProvisioningUpdates \
  -resultBundlePath "$PWD/ios/Build/ui-test-result-device-timeout.xcresult"
```

### A. `testWindowTimeoutAndAiOnly`（seed95）— 通过（71.914s，0 failures）

- 几何实测：`window=(0,0,375,667)`、`u=0.9375`、`safeTop=19.06`、`dh=690.133`（iPhone SE 无底部 Home indicator；几何由 `home.metrics` accessibilityValue 的 `dh` 反推，非硬编码）。
- 真实触摸：首页 → 单机 → 定缺（选最少张数花色）→ 12 次出牌 → 3 个响应窗口 → 自摸 → 结算 → 详情 → 回看 → 返回 → 再来一局 → 第 2 局定缺。
- 首个窗口未点击；`WINDOW_OPEN 17:21:21.163 → WINDOW_TIMEOUT 17:21:29.199 → ACTION pass 17:21:29.201`，**8.036s**；UI 轮询从观察到离窗 6.75s（约 1.3s 检测延迟），随后进入自己回合 `drawn=25`。
- 自摸后 `AI_ONLY 17:21:46.829 wall=5` → 6 次 `AI_STEP`（17:21:46.900/47.120/47.314/47.619/47.811/48.041；间隔 0.220/0.194/0.305/0.192/0.230s）→ `SETTLED 17:21:48.041`，**1.212s**，totals `[16,-3,-1,-12]`（与宿主/模拟器/Fixture 一致）。
- 日志：`device-timeout-ai.log`；xcresult 附件导出为 `device-*.png`（11 张）。
- 关键真机截图：[device-01-home.png](evidence/ios-device/device-01-home.png)、[device-05-table.png](evidence/ios-device/device-05-table.png)、[device-06-window-waiting.png](evidence/ios-device/device-06-window-waiting.png)、[device-09-ai-only.png](evidence/ios-device/device-09-ai-only.png)、[device-10-settlement.png](evidence/ios-device/device-10-settlement.png)、[device-11-detail.png](evidence/ios-device/device-11-detail.png)、[device-12-review.png](evidence/ios-device/device-12-review.png)、[device-13-round2.png](evidence/ios-device/device-13-round2.png)。

### B. `testExchangeAndSelfKong`（seed11）— 通过（60.229s，0 failures）

- 首页点 `home.exchange` → 标签「换三张：开」；开局 `phase=exchange`；选 3 张条（真机截图 `device-exchange_kong-03-exchange-selected.png` 显示「已选 3/3 · 条」「确认换三张」可点）→ 确认 → 定缺 → 15 次出牌 → 自回合点「杠」→ `KONG direct=(kong_an, 17)` → 暗杠副露（`device-exchange_kong-08-after-kong.png`：三背一明 8 筒 + 手牌 10 张）→ 窗口 `win,pung,pass` 实际点「胡」→ 结算 → 第 2 局仍为换三张。
- 日志：`xcodebuild-device-uitest-other.log`（含 `KONG direct`、`WINDOW manual tap=win`、`turns=15`、`ROUND2 phase=exchange`）；截图 9 张 `device-exchange_kong-*.png`。

### C. `testHomeAndGameplay`（seed143）— 通过（54.529s，0 failures）

- 14 次出牌、6 个响应窗口：`manualWindows=["pass","pass","pass","pass","pass","win"]`（第 6 个窗口 `actions=win,pung,kong_direct,pass` 实际点「胡」）→ 结算 `totals=[7,3,-7,-3]` → 第 2 局定缺。
- 日志：`device-baseline143.log`、`xcodebuild-device-uitest-other.log`；截图 `device-baseline143-*.png`（5 张）。

### D. 真机冷恢复

测试结束后 App 进程已终止；`trusted_session.json` 为 round 2 / 未结算 / dealer 0 / totals `[7,3,-7,-3]`（脱敏元数据 `trusted-session-meta.json`）。重新 `devicectl device process launch com.mjpilot.ios` 后设备日志：

```text
17:30:06.722 [APP_START] version=0.7.0-ios.1 core=0.7.0 level=normal exchange=false
17:30:07.058 [RESTORE] round=2 phase=miss settled=false totals=[7, 3, -7, -3]
17:30:07.136 [SELFTEST] ok=true passed=53 failed=0 bridge=ok
17:30:07.140 [APP_ACTIVE] round=2 phase=miss settled=false
```

证明真机沙盒受信存档、路径重绑、`load_session` 与自动恢复均工作；证据 `device-cold-restore.log`。当前 App 仍停留在真机第 2 局定缺（可直接在手机上查看）。

## 4. 真机小屏（375×667）视觉检查

25 张真机截图（750×1334，来自 XCUITest `XCUIScreen` 附件）覆盖：首页、定缺、换三张选牌、牌桌行牌、响应窗口、暗杠副露、自摸按钮、ai_only、结算摘要、结算详情、终局回看、第 2 局。

观察结论：
- 首页：牌扇/标题/主按钮/联网占位/难度/换三张/玩法说明/自检状态/三行页脚全部在 667pt 高度内，无截断；底部距 Home 键区有安全余量。
- 牌桌：顶栏/四家/中央毛毡/牌河/手牌单行（14 张 27.2u 宽）在 375pt 宽内完整显示；响应窗口「碰/过」与大牌、倒计时不遮挡；暗杠后操作区随副露上移（`actionY` 从 524.13→483.87）仍可点。
- 结算摘要：四行牌面（含副露+胡牌张金框）与底部两排按钮在 667pt 高度内全部可见，无需滚动；详情页四张卡片与返回/终局牌桌按钮完整；回看页「返回结算」与提示完整。
- 真机系统状态栏/安全区适配正确（顶部 19.06pt、底部 0）；字体为 iOS 实际 Songti SC/系统字体，清晰可读。
- 未发现小屏必须修复的截断/重叠问题；仅保留 UX 规格中“极小屏 + 自己 2 行副露”的理论风险提示（本次真机未出现 2 行副露）。

![真机首页](evidence/ios-device/device-01-home.png)
![真机响应窗口](evidence/ios-device/device-06-window-waiting.png)
![真机结算摘要](evidence/ios-device/device-10-settlement.png)

## 5. 真机仍未覆盖 / 限制

- **TestFlight / App Store**：Personal Team 不支持；未做 Archive 导出、App Store 审核、隐私清单、正式签名。
- **免费签名有效期**：约 7 天，到期需重装/重签；每台设备需信任开发者证书。
- **未逐一实测的交互**：托管 `auto_step` 整局、多杠选择面板（>1 选项）、响应「碰/杠」点击、点炮/抢杠胡、换三张错误提示；这些由宿主流程/Fixtures/模拟器覆盖相关逻辑，但未在真机逐项点击。
- **系统级前后台/锁屏**：已验证进程终止后冷恢复；未在真机做物理锁屏/Home 挂起/系统内存回收/网络切换；未测长时间后台。
- **性能**：真机启动到自检落盘约 0.56s（日志时间差，非首帧）；未测真机内存/FPS/温升/耗电，未做 Instruments 剖析。
- **其他设备/系统版本**：仅 iPhone SE 2（iOS 26.6.1）与 iPhone 18 Pro 模拟器（iOS 27.3）；未测其他真机型号、旧 iOS 版本、iPad/横屏。

## 6. 证据清单（`docs/ios/evidence/ios-device/`）

- `xcodebuild-device-generic.log`：真机签名构建（BUILD SUCCEEDED，Team 89AFM7927F，profile 自动生成）。
- `install.log`、`launch.log`、`launch-after-restore.log`：安装/首次启动/冷恢复启动。
- `xcodebuild-device-build-for-testing.log`：UI Test target 真机构建（TEST BUILD SUCCEEDED，含 runner profile）。
- `xcodebuild-device-uitest-timeout.log`：真机 `testWindowTimeoutAndAiOnly` 通过（71.914s）。
- `xcodebuild-device-uitest-other.log`：真机 `testExchangeAndSelfKong` + `testHomeAndGameplay` 通过（60.229s + 54.529s）。
- `container/selftest.json`、`container/runtime-info.json`、`container/mjpilot-game.log`：从真机 App 沙盒取出的自检/运行时/日志。
- `device-timeout-ai.log`、`device-baseline143.log`、`device-cold-restore.log`：真机各阶段日志（含 `WINDOW_OPEN/WINDOW_TIMEOUT/AI_ONLY/AI_STEP/SETTLED/RESTORE` 时间戳）。
- `trusted-session-meta.json`：冷恢复时的受信存档脱敏元数据（原始完整存档仅留设备沙盒）。
- `device-*.png`（25 张）：真机截图（`attachments-timeout/`、`attachments-other/` 为 xcresult 导出原件与 manifest）。
- `../ios-runtime/`：模拟器（iPhone 18 Pro / iOS 27.3）全部证据；`../HANDOFF-REPORT.md` 汇总。

## 7. 复跑

```bash
cd /Users/lixiaobai/AIWork/mjpilot/mjpilot-ios-handoff-v0.7.0
DEV=00008030-000429D60E83802E   # xcrun devicectl list devices 查看当前连接设备
# 构建真机 App + UI Test（UI Test runner 需要 team 覆盖与自动签名更新）
xcodebuild build-for-testing -project ios/MJPilot.xcodeproj -scheme MJPilot -configuration Debug \
  -destination "platform=iOS,id=$DEV" -derivedDataPath "$PWD/ios/Build/DerivedData" \
  DEVELOPMENT_TEAM=89AFM7927F -allowProvisioningUpdates
# 真机需：解锁、保持常亮、设置→开发者→启用 UI 自动化、已信任开发者证书
xcodebuild test-without-building -project ios/MJPilot.xcodeproj -scheme MJPilot -configuration Debug \
  -destination "platform=iOS,id=$DEV" -derivedDataPath "$PWD/ios/Build/DerivedData" \
  -only-testing:MJPilotUITests DEVELOPMENT_TEAM=89AFM7927F -allowProvisioningUpdates
# 查看真机沙盒日志/自检
xcrun devicectl device copy from --device "$DEV" --domain-type appDataContainer \
  --domain-identifier com.mjpilot.ios \
  --source 'Library/Application Support/MJPilot/logs/mjpilot-game.log' --destination /tmp/
```
