# mjpilot iOS 0.7.0-ios.2

- 版本：**0.7.0-ios.2**（营销版本 `0.7.0`，build `2`，bundle id `com.mjpilot.ios`）
- 核心 / 契约：mjpilot `0.7.0`（提交 `842e4f8`，标签 `v0.7.0`）/ `mobile-view/v1`；核心零改动
- 发布日期：2026-12-24
- 平台：arm64（arm64e 可运行），最低 iOS 16.0
- 封板标签：`v0.7.0-ios.2`
- 发布说明：[../../RELEASE-NOTES-0.7.0-ios.2.md](../../RELEASE-NOTES-0.7.0-ios.2.md)
- 复验记录：[../../docs/ios/RELEASE-VERIFICATION.md](../../docs/ios/RELEASE-VERIFICATION.md)
- 交接总报告：[../../docs/ios/HANDOFF-REPORT.md](../../docs/ios/HANDOFF-REPORT.md)

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `README.md` | 7K | `6bdc9f4e5bf26ac73f3b7dbfe3f0d79685927be9051585577747452870a2a1a7` |
| `RELEASE_NOTES.md` | 10K | `c36f4387d209e3bdc1288b88b95f24d445f8b9b77dbd4c5353510d9e1521af67` |
| `manifest.json` | 1K | `d712b0b246f301e4d75ae99dcc4314589e8c4d242667f379b40ac4125396c193` |
| `mjpilot-ios-0.7.0-ios.2-jailbreak.ipa` | 6665K | `9b9d82f239446f7ad7b15650d9b5fe50d62df380478957a95e5601838115deab` |
| `mjpilot-ios_0.7.0-ios.2_iphoneos-arm64_rootless.deb` | 6283K | `c1a6eb83d5162a4fb2edf2915a9b508d41eafdd9ea87bc9c5e49324c7cf81a8a` |
| `mjpilot-ios_0.7.0-ios.2_iphoneos-arm_rootful.deb` | 6282K | `9a7a7337f8c437b647250e0001425970ae46fc0993905855702c99069f53cd9e` |
| `verify/device-verify.json` | 5K | `51aa645dab384b262ed4c7847892ed8622e693e81d9f0f6eff58700a44023f3c` |
| `verify/device-verify.txt` | 3K | `f7c2571e42ace8fe256347ecf20198eeb19e34805159664f571374adecbcccd1` |

## 说明

- Mac 端完整工作区归档约 149MB，因超过 GitHub 100MB 限制不纳入 Git；其源码/文档/安装包已完整位于本仓库。
- 本轮已把 iOS 工程、文档、设计规格和安装包合并到主仓库；源码与文档在本仓库的 `ios/`、`docs/ios/`、`design/21-ios-ux-spec.md`，安装包也在 `ios/Jailbreak/`。
- 越狱/侧载包为 ad-hoc 签名，**普通未越狱 iPhone 不能直接安装**；需要 Xcode/Personal Team 重签或越狱工具。未在越狱设备实机安装/启动。
- `.2` 复验：Xcode 模拟器 UI Test 3 tests / 0 failures / 153.456s；Release 真机构建成功；IPA/两个 deb 的 `codesign --verify --deep --strict` 与 md5sums 通过。`.2` 真机复跑未进行（旧 iPhone 发布时 unavailable）；`.1` 已完成真机 3 场景 XCUITest（0 failures）、53/53、冷恢复。
- TestFlight / App Store 未做；联网对战未实现。
- 完整校验：`cd releases/v0.7.0-ios.2 && sha256sum -c SHA256SUMS`。
