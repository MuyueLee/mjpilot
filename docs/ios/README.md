# iOS 文档索引

> 实现与构建入口见 [ios/README.md](../../ios/README.md)；界面规格见 [design/21-ios-ux-spec.md](../../design/21-ios-ux-spec.md)；发布说明见 [RELEASE-NOTES-0.7.0-ios.2.md](../../RELEASE-NOTES-0.7.0-ios.2.md)。

| 文档 | 内容 |
|---|---|
| [HANDOFF-REPORT.md](HANDOFF-REPORT.md) | iOS 接手、Gate、实现与验证总报告 |
| [gate-spike.md](gate-spike.md) | CPython 3.12 嵌入 mjpilot 的主机/iOS 构建 Gate 记录 |
| [state-matrix.md](state-matrix.md) | `mobile-view/v1` 全流程状态矩阵与 iOS 接入实测 |
| [RUNTIME-VERIFICATION.md](RUNTIME-VERIFICATION.md) | 模拟器（iPhone 18 Pro / iOS 27.3）真实启动与 UI 验证 |
| [DEVICE-VERIFICATION.md](DEVICE-VERIFICATION.md) | 真机（iPhone SE 2 / iOS 26.6.1）签名、安装、UI 测试与冷恢复 |
| [RELEASE-VERIFICATION.md](RELEASE-VERIFICATION.md) | 0.7.0-ios.2 发布复验、越狱包静态校验与复跑命令 |

## 当前验证状态

- 核心/契约：mjpilot `0.7.0` / `mobile-view/v1`，核心零改动。
- `.1`：模拟器与真机完整流程已通过（53/53；真机 3 个 XCUITest 场景 0 failures；冷恢复）。
- `.2`：模拟器全量 UI Test `3 tests / 0 failures / 153.456s`；Release 真机构建成功；IPA 与 rootless/rootful `.deb` 的 `codesign`/格式/`md5sums` 校验通过。
- `.2` 真机复跑：未进行（发布时旧 iPhone unavailable）；`.1` 同代码验证见上。
- 越狱/侧载包：未在越狱设备实机安装；普通未越狱 iPhone 不能直接安装。
- 未做：TestFlight/App Store、联网对战、系统级锁屏/后台挂起/网络切换、更多设备尺寸。

## 证据目录

- `evidence/ios-runtime/`：模拟器截图与日志
- `evidence/ios-device/`：真机截图与 XCUITest 附件
- `evidence/ios-release-0.7.0-ios.2/`：`.2` 发布复验（构建、UI Test、越狱包校验）
- `evidence/ios-app/`、`evidence/screenshots/`、`evidence/host-flow*/`：静态核验、设计对照图、主机流程

> 证据文件包含本机路径、Apple Team/证书信息、设备 UDID 等；仓库为公开仓库，这些内容也公开可见；请勿再提交凭据，如需隐藏历史信息需重写历史并脱敏。
