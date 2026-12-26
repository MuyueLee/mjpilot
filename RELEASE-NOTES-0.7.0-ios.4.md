# mjpilot iOS 0.7.0-ios.4 发布说明

- 版本：`0.7.0-ios.4`（营销版本 `0.7.0`，build `4`，bundle id `com.mjpilot.ios`）
- 最低系统：**iOS 14.0**（arm64）
- 构建：GitHub Actions `macos-15` + Xcode 16.4
- 发布标签：`v0.7.0-ios.4`
- 下载：<https://github.com/MuyueLee/mjpilot/releases/tag/v0.7.0-ios.4>

## 相对 0.7.0-ios.3 的新增

- **单机对手设置**（合入协作者 `binddns` 的 `feat/solo-opponents-quotes`）：首页新增「对手设置」，可分别设置右手（南）/对家（西）/左手（北）的名字（最多 4 字）和头像（9 个表情可选，默认剪影）；保存在设备 `Application Support/MJPilot/opponents.json`，从新开的一桌生效，续局/读档保留原桌设置。
- 牌桌头像位置支持绘制自定义表情头像；无设置时保持原剪影。
- 保留 0.7.0-ios.3 的胡牌阻塞播报、iOS 14 兼容、`libswift_Concurrency` 免依赖等全部改动。

> 协作者同批合入的 Android「罗老师语录」TTS 仅存在于 Android 端，本 iOS 包不包含该功能。

## 产物（GitHub Release）

- `mjpilot-ios-0.7.0-ios.4-jailbreak.ipa`
- `mjpilot-ios_0.7.0-ios.4_iphoneos-arm64_rootless.deb`
- `mjpilot-ios_0.7.0-ios.4_iphoneos-arm_rootful.deb`
- `manifest.json`（min_ios=14.0）、`SHA256SUMS`

## 验证

- Python 全量测试在合入前分支上通过：845 tests OK（skip 32）；Android Java 编译通过。
- iOS 构建由 GitHub Actions tag 触发：Xcode 16.4 device Release、模拟器直构、`verify_ios_app.py` 36/36、ad-hoc 重签、IPA/deb 打包与 Release 发布。
- 仍未在 iOS 14 真机/越狱机实测；真机签名/TestFlight 不在本发布范围。
