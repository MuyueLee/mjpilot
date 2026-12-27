# mjpilot Android 0.7.0-android.5 发布说明

- 版本：`0.7.0-android.5`（versionCode `23`，bundle id `com.mjpilot.android`）
- 最低系统：Android 7.0（minSdk 24）
- 构建：GitHub Actions（ubuntu-latest + JDK 17 + Android SDK 34 + Gradle 8.9）
- 发布标签：`v0.7.0-android.5`
- 下载：<https://github.com/MuyueLee/mjpilot/releases/tag/v0.7.0-android.5>

## 相对 0.7.0-android.4 的修复

- **胡牌阻塞 5 秒自动继续**：修复 `drawWinNotice` 在最后 80ms 内停止重绘导致的卡死，现持续安排重绘直到截止时间并自动推进；确认条显示「点击继续 · 剩 Xs」倒计时。
- **结算摘要显示番型/番数**：结算顶部摘要现在显示胡家牌型与封顶番数（如「平胡 海底炮 1番」），便于确认海底炮等加番项；核心计番（海底炮 +1 番、封顶 3 番）已通过回归测试。
- 其他保持 0.7.0-android.4 的全部功能（单机对手设置、罗老师语录等）。

## 产物（GitHub Release）

- `mjpilot-android-0.7.0-android.5-release.apk`
- `manifest.json`、`SHA256SUMS`

> APK 仍沿用项目原有的 debug key 签名（`signingConfig signingConfigs.debug`），可直接安装/侧载。
