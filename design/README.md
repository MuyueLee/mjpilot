# mjpilot 设计方案

> 设计文档按时间顺序保留；实现的最终行为以 `mjpilot/` 代码与 `mjpilot/tests/` 为准。当前项目状态见 [README](../README.md)，文档总索引见 [docs/README.md](../docs/README.md)。

| 文件 | 内容 |
|---|---|
| [00-摘要.md](00-摘要.md) | 结论、文档索引 |
| [01-架构.md](01-架构.md) | 分层、双模式、目录、并发 |
| [02-规则内核.md](02-规则内核.md) | 编码、校验、胡牌、番/根/封顶、结算顺序 |
| [03-协议与联网.md](03-协议与联网.md) | 帧、权威、重连、防作弊 |
| [04-CLI-交互.md](04-CLI-交互.md) | CLI 布局、宽字符、输入、无障碍 |
| [05-AI.md](05-AI.md) | 三档 AI、托管、预算 |
| [06-里程碑.md](06-里程碑.md) | M0–M5 与验收 |
| [07-待确认信息.md](07-待确认信息.md) | 已确认参数 |
| [08-参考项目要点.md](08-参考项目要点.md) | 参考仓库可复用点与坑 |
| [09-内核原型.md](09-内核原型.md) | 可运行切片与通过用例 |
| [10-验收与风险.md](10-验收与风险.md) | 指标、风险、依赖、发布 |
| [11-模块接口.md](11-模块接口.md) | 各模块函数签名 |
| [12-测试清单.md](12-测试清单.md) | 逐条规则用例清单 |
| [13-双模式驱动.md](13-双模式驱动.md) | 驱动接口、确定性、回放 |
| [14-数据与隐私.md](14-数据与隐私.md) | 表结构、保留、导出 |
| [14-v7规则用例-第1到3章.md](14-v7规则用例-第1到3章.md) | v7 第 1–3 章规则用例 |
| [15-界面示意.md](15-界面示意.md) | 界面示意图（历史评审稿） |
| [16-电脑玩家策略规则.md](16-电脑玩家策略规则.md) | 电脑玩家策略 v2：单局期望分最大化 + 风格权重 |
| [17-android-seat-layout.md](17-android-seat-layout.md) | 安卓牌桌座位布局 v2 |
| [18-android-kong-add-overlay.md](18-android-kong-add-overlay.md) | 安卓补杠（贴杠）第四张叠加设计 |
| [19-tile-asset-spec.md](19-tile-asset-spec.md) | 安卓牌面素材替换规格 |
| [20-multiplatform-maintenance-plan.md](20-multiplatform-maintenance-plan.md) | 多端维护与 Android/CLI 可靠性计划（0.6.2 → 0.7.0）；含 Phase 2 记录 |
| [21-ios-ux-spec.md](21-ios-ux-spec.md) | iOS 原生界面与交互规格（对齐 Android 0.7.0） |
| [22-win-announcement-ux.md](22-win-announcement-ux.md) | Android/iOS 胡牌播报设计（静默版，无提示音/触感） |
| [proto/](proto/) | 内核原型代码 |
