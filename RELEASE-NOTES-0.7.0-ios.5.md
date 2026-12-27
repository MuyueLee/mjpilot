# mjpilot iOS 0.7.0-ios.5 发布说明

- 版本：`0.7.0-ios.5`（营销版本 `0.7.0`，build `5`，bundle id `com.mjpilot.ios`）
- 最低系统：**iOS 14.0**（arm64）
- 构建：GitHub Actions `macos-15` + Xcode 16.4
- 发布标签：`v0.7.0-ios.5`
- 下载：<https://github.com/MuyueLee/mjpilot/releases/tag/v0.7.0-ios.5>

## 相对 0.7.0-ios.4 的修复

- **胡牌阻塞 5 秒自动继续**：保留 `tick()` 的 deadline 检查，并新增独立的一次性 `DispatchQueue.main.asyncAfter` 定时器（带 notice token，点击提前继续后不会误关下一条）；确认条显示「点击继续 · 剩 Xs」倒计时。
- **结算摘要显示番型/番数**：结算顶部摘要现在显示每个胡家的牌型与封顶番数（如「平胡 海底炮 1番」），便于确认海底炮等加番项；核心计番（海底炮 +1 番、封顶 3 番）已通过回归测试。
- 其他保持 0.7.0-ios.4 的全部功能与 iOS 14 兼容修复。

## 产物（GitHub Release）

- `mjpilot-ios-0.7.0-ios.5-jailbreak.ipa`
- `mjpilot-ios_0.7.0-ios.5_iphoneos-arm64_rootless.deb`
- `mjpilot-ios_0.7.0-ios.5_iphoneos-arm_rootful.deb`
- `manifest.json`（min_ios=14.0）、`SHA256SUMS`
