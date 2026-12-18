# 川麻血战（Android 客户端）

以 [mjpilot](../README.md) 的规则内核为基础做的安卓版：**血战到底**、单机人机与**联网对战**
（对接 `python3 -m mjpilot serve` 服务端）、定缺、碰/杠/胡/过、托管、累计记分、下一局轮庄。界面参照腾讯麻将式的牌桌布局——
绿呢桌面、四家头像与分数、中央牌河与牌墙、底部大号手牌、浮层式定缺/结算面板——
但**所有牌面与图标都是本仓库自绘素材**（`tools/gen_assets.py`），不含任何第三方美术资源。

| 首页 | 定缺 | 牌桌 |
|---|---|---|
| ![home](docs/screenshots/01-home.png) | ![miss](docs/screenshots/02-miss.png) | ![table](docs/screenshots/03-table.png) |

| 响应窗口（碰/杠/胡/过） | 结算 | 下一局（轮庄） |
|---|---|---|
| ![window](docs/screenshots/04-window.png) | ![settle](docs/screenshots/05-settle.png) | ![round2](docs/screenshots/06-round2.png) |

| 联网大厅 | 房间 | 联网对局 | 联网结算 |
|---|---|---|---|
| ![lobby](docs/screenshots/07-online-lobby.png) | ![room](docs/screenshots/08-online-room.png) | ![online](docs/screenshots/09-online-table.png) | ![online-settle](docs/screenshots/10-online-settle.png) |

## 1 架构

```
android/
  app/src/main/java/com/mjpilot/android/
    MainActivity.java     入口：只负责生命周期、初始化和对话框
    BridgeClient.java     与 Python 通信（单线程执行器 + 主线程回调）
    GameView.java         自绘牌桌（Canvas；布局、交互、浮层全在这里）
  app/src/main/res/       牌面贴图 tiles.png / 牌背 tile_back.png / 图标
  app/src/main/python/    构建时由 sync_python.sh 从仓库同步（不入库）
    mjpilot/android_bridge.py     单机桥接
    mjpilot/android_online.py     联网桥接（后台线程 asyncio + Client）
    mjpilot/core/*  mjpilot/agents/*  mjpilot/net/*
  tools/gen_assets.py     生成牌面、牌背、启动图标（PIL）
  sync_python.sh          把 ../mjpilot 的 Python 内核拷进工程
  build.sh                一键构建 APK
```

- **规则与 AI 全部在 Python**：`core/state.py`（状态机）、`core/hu.py`（胡牌/番）、
  `core/score.py`（结算）、`core/rotation.py`（庄家轮转）、`agents/*`（电脑玩家）。
- **单机桥接层** `mjpilot/android_bridge.py` 只做「Game 状态 → 扁平 JSON」的适配与
  人类动作转发，接口是 `create_table/act/auto_step/next_round/state`。
- **联网桥接层** `mjpilot/android_online.py` 复用 `mjpilot.net.client.Client`：在后台线程跑
  asyncio，提供 `connect/create/join/ready/start/rooms/leave/again/act/state`；
  每 5 秒发一次 `ping` 心跳（服务器 15 秒收不到帧就会把座位判离线并托管）；
  输出的 `table` 与单机版**同构**，所以 GameView 不用区分单机/联网。
  Java 侧每 420ms 轮询 `online_state()` 刷新界面。
- **Java 侧** 不碰规则：收到 JSON 后画出来，点击再回传动作字符串。
  这样 CLI 与 Android 共用同一套规则与 AI，行为一致。

## 2 功能

| 功能 | 说明 |
|---|---|
| 单机对局 | 你（东家/座位 0）对三家电脑；电脑从 12 人档案池抽取，昵称/风格/档位跟档案走 |
| 联网对战 | 首页「联网对战」→ 填服务器地址/端口/昵称 → 大厅（创建/加入/房间列表）→ 房间（准备/开始/离开）→ 牌桌（复用同一 GameView）→ 结算（再来一局/返回大厅） |
| 难度 | 首页可切 简单/普通/困难（影响算力，风格仍跟档案） |
| 定缺 | 开局浮层选择条/筒/万，显示各花色张数；缺门牌不能碰杠 |
| 出牌 | 点一张牌选中（上浮高亮），再点一次打出；新摸的牌在右侧留缝并描边 |
| 响应窗口 | 别人打出可碰/杠/胡的牌时弹出「胡 / 碰 / 杠 / 过」按钮，8 秒倒计时，超时自动过 |
| 自摸/杠 | 自己回合出现「胡」「杠」按钮；多种杠时弹出选牌面板 |
| 托管 | 右上角开关；开启后由内置代理自动帮你打，关闭恢复手动 |
| 结算 | 弹出结算面板：名次、本局得失、累计分、胡牌番型/花猪/听牌番数、下一局庄家 |
| 持续游戏 | 「再来一局」保留同一批对手与累计分；庄家按 `core/rotation.next_dealer`（一炮多响→点炮者，其次最先胡牌者，流局连庄） |
| 档案战绩 | 每局结束回写 `ai_profiles.json`（在 App 私有目录） |
| 玩法说明 | 首页可看规则摘要 |

## 2.5 下载（内网 129）

APK 已放在 192.168.110.129 的 HTTP 服务上（systemd 单元 `mjpilot-apk.service`，监听 8800）：

- 下载页：<http://192.168.110.129:8800/>
- 直接下载：<http://192.168.110.129:8800/mjpilot-android-0.6.2-android.2-release.apk>
- 最新别名：<http://192.168.110.129:8800/mjpilot-android-latest.apk>
- SHA-256：`b7eb7d7e4541aff444192af20839c694effe3e4ee9f0f1f871b30107bb0f9abb`

手机与 129 在同一局域网即可访问（服务只提供内网下载）。

## 3 构建

依赖：

- JDK 17
- Android SDK Platform 34 + Build-Tools 34.0.0（`minSdk 24`，`targetSdk 34`）
- Gradle 8.9
- 主机 Python **3.12**（Chaquopy 17.2.0 需要与宿主 Python 主次版本一致）
- Android Gradle Plugin 8.7.3、Chaquopy 17.2.0（Gradle 会自动下载）

本机工具链放在仓库根的 `.toolchain/`（已加入 `.gitignore`）：`jdk/`、`gradle/`、
`sdk/`、`gradle-home/`、`android-home/`。`build.sh` 默认用它们，也可以用环境变量覆盖：

```bash
cd android
./build.sh release        # 产物：dist/mjpilot-android-0.6.2-android.2-release.apk
./build.sh                # debug 包
```

`build.sh` 会先执行 `sync_python.sh`（复制 `mjpilot/{__init__,android_bridge}.py`、
`core/`、`agents/` 到 `app/src/main/python/mjpilot/`），再调用 Gradle。
**改了 Python 内核后必须重新构建**，否则 APK 里还是旧代码。

架构：**arm64-v8a**（真机）与 **x86_64**（模拟器）。

> 说明：release 包目前用 debug 签名（`signingConfig signingConfigs.debug`），
> 方便直接安装；正式分发时换成自己的 keystore 即可。

## 4 在模拟器上验证（本次实测流程）

联网模式（对 `192.168.110.129:19872`，实测 2026-12-17）：填地址 → 大厅 → 创建房间 → 等待 20 秒
（验证心跳不判离线）→ 开始 → 定缺 → 出牌 → 打完整局 → 流局结算 → 再来一局（局数 +1、累计分保留）
→ 离开房间回到大厅。


```bash
# 1) 启动模拟器（无 KVM 时用软件模拟，极慢但可用）
ANDROID_I_WANT_MY_TCG=yes $SDK/emulator/emulator -avd mjpilot \
  -no-window -no-audio -no-snapshot -accel off -gpu swiftshader_indirect
# 2) 安装并启动
adb install -r android/dist/mjpilot-android-*.apk
adb shell am start -n com.mjpilot.android/.MainActivity
# 3) 开发预览：直接看响应窗口（仅 debug 包）
adb shell am start -n com.mjpilot.android/.MainActivity --ez preview true
```

实测结果（2026-12-17）：首页 →「开始游戏」→ 定缺 → 出牌（点选再点打出）→ 电脑依次行牌 →
托管打完整局 → 流局查叫结算 →「再来一局」进入第 2 局且庄家轮换到胡牌者、累计分保留；
`--ez preview true` 验证了碰/杠/胡/过按钮与点击回调。

## 5 自测

桥接层是纯 Python，可在主机直接跑：

```bash
python3 -m unittest mjpilot.tests.test_android_bridge -v
python3 -m unittest discover -s mjpilot/tests -t .
```

`test_android_bridge.py` 覆盖：初始状态与定缺、出牌、非法动作、整局自动结算、
下一局保留玩家与轮庄、累计分跨局、档案回写、结束后拒绝动作。
`test_android_online.py` 会在后台线程起一个真实服务端（`fill_ai=True`），跑通
连接→建房→开始→整局→结算→再来一局→断开，并断言 `table` 结构与零和。

## 6 已知限制

- **联网断线不自动恢复**：网络断开后界面显示「连接已断开」，需要退出后重新连接；
  没有实现 token 重连（`Client.auto_reconnect` 未接入）。
- **联网模式没有托管按钮**：服务端没有客户端主动托管的指令，断线 15 秒后由服务端自动托管。
- **联网结算不显示下一局庄家**：联网每局由服务端新建对局（默认东家起手），不按单机的
  轮庄规则；累计分是客户端会话内自己累加的。
- **没有音效/语音**，也没有换三张（`exchange_three` 未实现）。
- **无动画过渡**：出牌/结算都是直接重绘。
- **牌桌为竖屏**，未做横屏与平板适配。
- 状态栏高度按系统处理，极小屏（<400dp 宽）可能显得拥挤。
- 托管与人类用同一套 AI（`RuleAI`），不会比对手更强。
- 开发预览接口 `debug_preview` 仅 debug 构建可用（`BuildConfig.DEBUG`），不影响 release。
