# mjpilot

**川麻血战（四川麻将·血战到底）跨平台项目**：一套 Python 算法核心，驱动 CLI、Android 和 iOS 客户端；鸿蒙版本在计划中。

> 仓库为 **公开仓库**。当前版本 **0.7.0**：Android `0.7.0-android.3`，iOS `0.7.0-ios.2`。
> 历史版本见 [releases/RELEASES.md](releases/RELEASES.md)，变更见 [CHANGELOG.md](CHANGELOG.md)，文档总索引见 [docs/README.md](docs/README.md)。

## 当前状态

| 平台 | 版本 | 状态 |
|---|---|---|
| Python 核心 / CLI | `0.7.0` | 单机、联网、AI、存档、回放、打包；840 项 Python 测试基线 |
| Android | `0.7.0-android.3` | Java 自绘 UI + Chaquopy CPython；单机 + 联网；见 [android/README.md](android/README.md) |
| iOS | `0.7.0-ios.4` | SwiftUI + CPython 3.12 嵌入；单机完整流程 + 联网大厅/房间/牌桌、冷恢复、模拟器/真机验证、越狱侧载包；见 [ios/README.md](ios/README.md) |
| 鸿蒙 | — | 未开始；环境与 Gate 见 [design/20-multiplatform-maintenance-plan.md](design/20-multiplatform-maintenance-plan.md) |

**核心原则：算法单一真源。** 规则、番型、计分、状态机、AI 全在根仓库 `mjpilot/`；平台端只做 UI、输入、存储、生命周期和平台适配，不复制规则逻辑。移动端通过 [mjpilot.bridge](mjpilot/bridge/session.py) 的 `mobile-view/v1` JSON 契约访问核心，53 条跨平台测试向量位于 [tests/vectors/](tests/vectors/)。

## 主要能力

- 四川麻将血战到底：定缺、换三张、碰/杠/胡/过、一炮多响、抢杠、杠上炮/杠上开花、查花猪、查叫、番/根/封顶、天胡/地胡。
- 电脑玩家：三档 AI、五种风格模板、电脑档案与战绩、自动复盘。
- CLI：单机/联网、固定种子、日志与回放、屏读模式、Windows 启动器。
- Android：自绘牌桌、单机/联网、结算详情、终局牌桌回看、断点式日志。
- iOS：SwiftUI 单机 + 联网房间对战、CPython 运行核心、应用沙盒存档、进程终止后冷恢复；越狱 rootless/rootful `.deb` 与 ad-hoc IPA 安装包。

## 快速开始

环境：Python **3.10+**。核心与 CLI 默认使用标准库；`--rules` 和部分测试需要 PyYAML：

```bash
python3 -m pip install -r requirements-dev.txt   # 可选，PyYAML 仅用于 --rules/测试
python3 -m mjpilot solo                          # 单机：三家电脑
python3 -m mjpilot --seed 42 solo                # 固定种子，可复现
python3 -m mjpilot serve --host 0.0.0.0 --port 9700 --fill-ai
python3 -m mjpilot join --host <SERVER_IP> --port 9700 --plain --nick 玩家
```

公网节点默认使用 **TLS + APP 内置挑战应答认证**（`47.242.65.141:19872`）：

```bash
python3 -m mjpilot join --host 47.242.65.141 --port 19872 --nick 玩家
```

完整命令、键位、电脑玩家、规则说明和 Windows 用法见 [docs/user-guide.md](docs/user-guide.md)。

Android / iOS 构建入口见 [android/README.md](android/README.md) 和 [ios/README.md](ios/README.md)。iOS 需要 macOS + Xcode；首次构建会通过 `ios/scripts/bootstrap.sh` 获取并校验 Python-Apple-support。

## 仓库结构

```text
mjpilot/          Python 核心：core / agents / net / cli / bridge / store / platform
tests/vectors/    53 条跨平台契约向量与 runner
android/          Android 工程（Java UI + Chaquopy）
ios/              iOS 工程（SwiftUI + CPython 3.12 嵌入）
assets/           牌面素材（tiles-v1 + legacy）
design/           规则、架构、协议、AI、Android/iOS 设计
docs/             使用指南、开发指南、验收记录、iOS Gate/验证证据
deploy/           CLI / 服务端 / Windows / Docker 打包与部署
releases/         版本归档、安装包、发布说明、校验
tools/            向量导出、fuzz、标定、changelog、发布工具
```

## 文档

| 入口 | 内容 |
|---|---|
| [docs/README.md](docs/README.md) | 文档总索引与阅读顺序 |
| [docs/user-guide.md](docs/user-guide.md) | CLI/规则/电脑玩家/联网使用说明 |
| [docs/development.md](docs/development.md) | 环境、测试、打包、部署、changelog 与 GitHub 仓库/发布注意 |
| [docs/ios/README.md](docs/ios/README.md) | iOS Gate、状态矩阵、模拟器/真机/发布验证 |
| [design/README.md](design/README.md) | 设计文档索引 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 分支、测试、向量与变更记录流程 |
| [releases/RELEASES.md](releases/RELEASES.md) | 版本归档与标签 |

## 开发与测试

```bash
python3 -m unittest discover -s mjpilot/tests -t .   # Python 测试基线
python3 tests/run_vectors.py                         # 53/53 向量
python3 -m mjpilot vectors                           # CLI 向量入口
python3 tools/fuzz_games.py --count 1000 --seed 9000 # 随机不变量
python3 tools/changelog.py check                     # 版本/变更记录校验
```

修改 `mjpilot/**/*.py` 后需按 [docs/development.md](docs/development.md#版本与变更记录) 更新 `changelog.jsonl`；提交前可安装钩子 `bash tools/install-hooks.sh`。

## 版本与发布

- `v0.7.0`（核心/CLI/Android 可靠性版）与 `v0.7.0-ios.2`（iOS 版）为当前标签；历史版本见 [releases/RELEASES.md](releases/RELEASES.md)。
- 版本归档位于 `releases/v<版本>/`；GitHub 单文件限制 100MB，完整 iOS 交接工作区 zip 不纳入 Git，源文件与安装包已在本仓库，超大附件应使用 GitHub Releases。
- 仓库公开可见；文档与 iOS 验证证据包含内部主机地址、本机路径、Apple Team/证书信息。请勿再向仓库提交凭据；如需隐藏这些历史信息，需重写历史并脱敏。当前扫描未发现真实私钥/API Key。

## 已知限制

- iOS 联网客户端源码已接入；当前 Linux 工作区未执行 Xcode 构建与真机联网验收；TestFlight/App Store 归档审核未做。
- iOS 越狱安装包已完成格式/签名/载荷校验，尚未在越狱设备实机安装；`.2` 真机复跑待新 iPhone 连接（`.1` 真机同代码已验证）。
- 鸿蒙版本未开始。
- Android/iOS 的 UI 细节和部分交互覆盖见各平台 README 与 `docs/ios/` 的「未验证/未做」清单。

## 许可证与商业授权

本项目采用自定义的 **[MJPilot 非商业许可协议 1.0](LICENSE)**（中文正式版；[English reference](LICENSE.en.md)）。这不是 OSI 开源许可证；项目公开可见，但**不是可自由商用的开源项目**。

- **允许**：个人学习、娱乐、朋友间非收费游玩；个人非商业复制/修改；保留声明的非商业分享。
- **禁止**：未经书面许可的出售、收费、广告、订阅、内购、打赏、商业部署、商业培训/咨询、商业分发、企业/组织经营活动使用等任何商业使用。
- **商业授权**：必须事先取得权利人书面许可并签署商业许可协议，按约定支付许可费/收入分成；模板见 [COMMERCIAL-LICENSE.md](COMMERCIAL-LICENSE.md)。
- **贡献**：提交代码/文档/素材即按 `LICENSE` 第 5 条授予权利人使用与商业许可所需权利；详见 [CONTRIBUTING.md](CONTRIBUTING.md)。

> 商业许可、授权或侵权举报请通过 GitHub 联系：https://github.com/MuyueLee
