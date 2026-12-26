# mjpilot iOS 0.7.0-ios.3 发布说明

- 版本：`0.7.0-ios.3`（营销版本 `0.7.0`，build `3`，bundle id `com.mjpilot.ios`）
- 最低系统：**iOS 14.0**（arm64）
- 构建：GitHub Actions `macos-15` + Xcode 16.4（Xcode 27 已不支持 iOS 14 部署目标）
- 发布标签：`v0.7.0-ios.3`
- 下载：<https://github.com/MuyueLee/mjpilot/releases/tag/v0.7.0-ios.3>

## 变更

1. **胡牌阻塞机制（设计 22）**
   - 其他玩家胡牌时顶部弹出确认条（谁、胡牌张、自摸/点炮、谁放炮），一炮多响合并；默认冻结牌桌 5 秒，点击确认条提前继续，5 秒后自动继续。
   - 冻结期间牌桌输入被全屏遮罩拦截，托管/AI 推进暂停；多条事件逐条排队确认。
   - 胡牌者座位徽章：`已胡·自摸` / `已胡·点炮`；结算摘要顶部保留本局胡牌摘要。
   - 自己可胡：状态行与按钮区分 `胡·自摸` / `胡·点炮`，胡按钮更宽并带轻微呼吸。
   - 全为视觉/文字反馈，无声音、无触感、无振动；VoiceOver 播报同一文案。
2. **iOS 14 兼容**
   - `MinimumOSVersion=14.0`，工程部署目标 14.0；模拟器/设备构建目标均为 iOS 14。
   - SwiftUI `Canvas`（iOS 15+）改为 iOS 端 Core Graphics（`UIViewRepresentable`）+ macOS 预览端 SwiftUI Canvas 的统一 `DrawContext`。
   - 替换 iOS 15+ API：`foregroundStyle`→`foregroundColor`、`overlay(alignment:)`/`overlay{}`→iOS14 写法、`.animation(_:value:)`→`.animation(_:)`、`SpatialTapGesture`→`DragGesture(minimumDistance: 0)`、`alert(isPresented:)`→`Alert`。
   - 去掉 Swift 并发运行时依赖（`Task`/`@MainActor`/`Sendable`），避免 iOS 14 链接/嵌入 `libswift_Concurrency.dylib`。
3. **版本与验证脚本**
   - `Info.plist`、`AppInfo`、`gen_xcodeproj.rb`、`build_ios_app.sh`、`verify_ios_app.py`、`package_jailbreak.py` 全部对齐 `0.7.0-ios.3` / build 3 / minos 14.0。
   - deb control 的 `Depends: firmware (>= 14.0)` 改为由 App 的 `MinimumOSVersion` 派生。

## 产物（GitHub Release）

- `mjpilot-ios-0.7.0-ios.3-jailbreak.ipa`（TrollStore/AppSync 侧载）
- `mjpilot-ios_0.7.0-ios.3_iphoneos-arm64_rootless.deb`（rootless 越狱）
- `mjpilot-ios_0.7.0-ios.3_iphoneos-arm_rootful.deb`（rootful 越狱）
- `manifest.json`（min_ios=14.0）、`SHA256SUMS`

## 验证

- GitHub Actions 运行 `51898566492`（tag `v0.7.0-ios.3`）全绿：Xcode 16.4 xcodebuild Release device、模拟器直构、`verify_ios_app.py` 36/36、ad-hoc 重签后设备核验、IPA/deb 打包、上传与 Release 发布。
- 注意：**未在 iOS 14 真机/越狱机实测**（无设备）；只在 Xcode 16.4 下完成构建与静态核验。真机签名/TestFlight 仍不在本发布范围。
