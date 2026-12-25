# 文档索引

> 公开仓库。文档与 `docs/ios/evidence/` 含内部主机地址、个人电脑路径、Apple Team/证书信息和测试截图；请勿再提交凭据，如需隐藏历史信息需重写历史并脱敏。

## 从哪里开始

| 文档 | 内容 |
|---|---|
| [根 README](../README.md) | 项目概览、当前版本、快速开始、仓库结构 |
| [CLI 使用指南](user-guide.md) | CLI 命令、键位、电脑玩家、规则要点、Windows、日志与结算细节 |
| [开发、测试与发布](development.md) | 环境、测试、向量、打包、部署、changelog、GitHub 仓库与发布注意 |
| [贡献说明](../CONTRIBUTING.md) | 分支、测试、向量和变更记录流程 |
| [设计文档索引](../design/README.md) | 规则/架构/协议/AI/Android/iOS 设计 |

## 运行与平台

- [Android 客户端](../android/README.md)：Java UI + Chaquopy Python 内核；单机/联网。
- [iOS 客户端](../ios/README.md)：SwiftUI + CPython 3.12 嵌入；单机完整流程。
- [iOS 文档索引](ios/README.md)：Gate、状态矩阵、模拟器/真机验证、发布复验与证据。
- [iOS 0.7.0-ios.2 发布说明](../RELEASE-NOTES-0.7.0-ios.2.md)。
- 鸿蒙：尚未实现；阶段计划见 [design/20-multiplatform-maintenance-plan.md](../design/20-multiplatform-maintenance-plan.md)。

## 规则、AI 与验收

- [规则口径 v7](../rules_v7.md)
- [电脑玩家说明](ai-players.md)：风格、档案、选人、自动复盘。
- [验收报告](acceptance-report.md)：历史验收记录（时间为准）。
- [129 对局复盘](replay-129-2026-12-15.md)：内部复盘样本。
- [QA 记录](../qa/README.md)
- [iOS 状态矩阵](ios/state-matrix.md)：`mobile-view/v1` 状态字段与接入实测。

## 设计与架构

完整列表见 [design/README.md](../design/README.md)。最常用：

- [00-摘要](../design/00-摘要.md)
- [01-架构](../design/01-架构.md)
- [02-规则内核](../design/02-规则内核.md)
- [03-协议与联网](../design/03-协议与联网.md)
- [11-模块接口](../design/11-模块接口.md)
- [12-测试清单](../design/12-测试清单.md)
- [20-多端维护计划](../design/20-multiplatform-maintenance-plan.md)
- [21-iOS 界面规格](../design/21-ios-ux-spec.md)

## 版本、变更与发布

- [版本存档](../releases/RELEASES.md)
- [变更日志](../CHANGELOG.md)（由 [changelog.jsonl](../changelog.jsonl) 生成）
- [iOS 发布复验](ios/RELEASE-VERIFICATION.md)
- [GitHub 仓库与发布注意](development.md#github-仓库与发布注意)
- [MJPilot 非商业许可协议](../LICENSE) / [商业许可模板](../COMMERCIAL-LICENSE.md)
- 归档结构：`releases/v<版本>/` 放安装包/发布说明/校验；完整工作区大文件不进入 Git。
