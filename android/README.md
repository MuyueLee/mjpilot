# 川麻血战（Android 客户端）

以 [mjpilot](../README.md) 的规则内核为基础做的安卓版：**血战到底**、单机人机与**联网对战**
（对接 `python3 -m mjpilot serve` 服务端）、定缺、碰/杠/胡/过、托管、累计记分、下一局轮庄。界面参照腾讯麻将式的牌桌布局——
绿呢桌面、四家头像与分数、中央牌河与牌墙、底部大号手牌、浮层式定缺/结算面板——
牌面使用 `mjpilot-tiles-v1` 素材包（实物牌俯拍矢量化重绘，见 [docs/tiles-v1-README.md](docs/tiles-v1-README.md)），其余界面与图标为自绘；不含第三方品牌素材。

| 首页 | 换三张 | 定缺 | 牌桌 |
|---|---|---|---|
| ![home](docs/screenshots/01-home.png) | ![exchange](docs/screenshots/02-exchange.png) | ![miss](docs/screenshots/02-miss.png) | ![table](docs/screenshots/03-table.png) |

| 响应窗口（碰/杠/胡/过） | 本局结算 | 结算详情（分-原因-谁给谁） | 下一局（轮庄） |
|---|---|---|---|
| ![window](docs/screenshots/04-window.png) | ![settle](docs/screenshots/05-settle.png) | ![settle-detail](docs/screenshots/11-settle-detail.png) | ![round2](docs/screenshots/06-round2.png) |

| 杠型展示（暗杠 / 补杠 / 打杠） |
|---|
| ![kongs](docs/screenshots/12-kongs.png) |

| 结算回看（终局牌桌） |
|---|
| ![settle-review](docs/screenshots/13-settle-review.png) |

| 联网大厅 | 房间 | 联网对局 | 联网结算 |
|---|---|---|---|
| ![lobby](docs/screenshots/07-online-lobby.png) | ![room](docs/screenshots/08-online-room.png) | ![online](docs/screenshots/09-online-table.png) | ![online-settle](docs/screenshots/10-online-settle.png) |

| 胡牌播报（一炮双响） | 自摸机会 |
|---|---|
| ![win-banner](docs/screenshots/14-win-banner.png) | ![selfwin](docs/screenshots/15-selfwin.png) |

## 启动检查更新

每次启动应用时，后台读取 [GitHub Releases](https://github.com/MuyueLee/mjpilot/releases)，只考虑带有完整安卓安装包的公开正式版。标签使用 `v0.7.0-android.4` 格式，附件使用 `mjpilot-android-0.7.0-android.4-release.apk` 格式。版本号逐段按数字比较，忽略 iOS 版、草稿和预发布版。

发现更高版本后，系统下载管理器自动在后台下载 APK，可使用非漫游移动数据。应用重启会复用已有下载。安装包须有 GitHub 提供的 SHA-256 摘要，大小不超过 256 MiB。下载后核对大小、摘要、包名、版本号、递增的 versionCode 及签名。校验通过后才在大厅提示，点「立即安装」直接打开系统安装器，首次可能需要允许本应用安装未知应用。选择「稍后再说」不会打断本次游戏。离线或检查失败仍可进入牌局。

发布构建必须持续使用同一签名密钥，不能在每次 CI 构建时重新生成调试密钥。不兼容的版本会被丢弃，直到版本或文件摘要变化才重新下载。应用不会自动卸载或清除游戏数据。

## 单机语音

首页点「罗老师语录」，每行输入一句，最多 100 字。点「试听」随机朗读当前栏的一句，点「保存」生效。可按定缺完成、摸牌出牌、碰杠、自己胡牌、自己点炮、对手胡牌、牌墙首次降至 12 张以内和结算分别设置。场景留空时使用通用栏，通用栏也留空则该场景静音。默认收录 18 条语录，普通摸打使用通用栏，其他场景从对应语录中随机抽取。有多条可选时避免连续重复。旧版自定义配置会保留，点「恢复默认」再点「保存」即可换成新版语录。

自动播放只在单机局势变化时按概率触发，正常续局至少间隔 25 秒。可关闭「牌局中随机播放」。语录保存在本机。内置 18 条使用 Microsoft Kangkang 普通话男声离线录音，试听和自动播放共用同一套音频。自定义文字由手机系统合成，优先选择引擎标明的中文男声，未找到时沿用系统中文音色。自定义语音是否需要联网取决于手机语音引擎。

更新内置文字后，可在装有 Kangkang 中文语音包及 FFmpeg 的 Windows 上运行 `powershell.exe -File android/tools/build_male_quotes.ps1` 重新生成对应的 OGG 文件。音频按文字匹配，改动后的句子不会误播旧录音。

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
- **牌面素材**：当前为 `mjpilot-tiles-v1`（实物牌俯拍矢量化重绘，来源见
  `docs/tiles-v1-README.md`）：`tiles.png` 1620×720（9×3，单格 180×240）、`tile_back.png` 180×240；
  `android/tools/gen_assets.py` 仍用于生成其它界面图标。

## 2 功能

| 功能 | 说明 |
|---|---|
| 单机对局 | 你（东家/座位 0）对三家电脑；电脑从 12 人档案池抽取，昵称/风格/档位跟档案走 |
| 联网对战 | 首页「联网对战」→ 填服务器地址/端口/昵称 → 大厅（创建/加入/房间列表）→ 房间（准备/开始/离开）→ 牌桌（复用同一 GameView）→ 结算（再来一局/返回大厅） |
| 难度 | 首页可切 简单/普通/困难（影响算力，风格仍跟档案） |
| 换三张 | 主页「换三张：开/关」开关（默认关）；开启后每局发牌完先选3张同花色牌，四家按逆时针同时交换给下家，再进入定缺；选择期间不公开牌面，已选牌上浮高亮 |
| 定缺 | 开局浮层选择条/筒/万，显示各花色张数；底部手牌放大为两行、不被遮罩压暗；缺门牌不能碰杠 |
| 出牌 | 点一张牌选中（上浮高亮），再点一次打出；新摸的牌在右侧留缝并描边 |
| 牌面信息 | 四家定缺/已胡徽章统一 14 号并贴近头像；其他三家手牌与副露用 25×33.33 牌张、按本家视角沿屏幕边排列（左右家旋转 90°）；自己视角的手牌与副露放大为 27.2×36.27（手牌仍单行、间距 0.8）；已胡玩家的胡牌张用金框 +“胡”角标；当前弃牌在毛毡左上角放大显示（无文字），打出该牌的玩家头像加金色光晕、名字变金；暗杠三背一明、补杠前三张为刻子、第四张正面居中叠在第二、三张接缝上（不透明牌底 + 实色深棕/金双描边，不做透底/半透明效果）、打杠四张正面且按来源横放一张（上家最左、对家中间、下家最右） |
| 结算回看 | 结算摘要的「终局牌桌」和结算详情右上角的「终局牌桌」可切回终局牌桌；牌桌底部「返回结算」/系统返回键回到结算，回看期间不触发出牌等操作 |
| 调试日志 | 应用专属外部目录 logs/mjpilot-game.log；每天首次打开/恢复或跨天首条日志时整体覆盖，当天追加；不显示界面入口，详见 docs/debug-game-log.md |
| 牌面素材 | mjpilot-tiles-v1：27 张象牙白数牌（条/筒/万各 1–9）+ 深绿金纹牌背；1620×720 图集 / 180×240 单格；实拍矢量化重绘，来源说明见 docs/tiles-v1-README.md |
| 响应窗口 | 别人打出可碰/杠/胡的牌时弹出「胡 / 碰 / 杠 / 过」按钮，8 秒倒计时，超时自动过 |
| 胡牌播报 | 其他玩家自摸/点炮时顶部弹出静默播报，默认冻结牌局 5 秒（点击“继续”可提前恢复，5 秒后自动继续，期间暂停本地电脑推进与牌桌输入；支持一炮多响合并），并显示放炮者；座位徽章持续显示「已胡·自摸」/「已胡·点炮」。自己的胡牌按钮区分「胡·自摸」与「胡·点炮」。不加入声音、振动或触感。 |
| 自摸/杠 | 自己回合出现「胡」「杠」按钮；多种杠时弹出选牌面板 |
| 托管 | 右上角开关；开启后由内置代理自动帮你打，关闭恢复手动 |
| 结算 | 弹出结算面板：名次、本局得失、累计分、胡牌番型/花猪/听牌番数、下一局庄家 |
| 持续游戏 | 「再来一局」保留同一批对手与累计分；庄家按 `core/rotation.next_dealer`（一炮多响→点炮者，其次最先胡牌者，流局连庄） |
| 档案战绩 | 每局结束回写 `ai_profiles.json`（在 App 私有目录） |
| 玩法说明 | 首页可看规则摘要 |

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
./build.sh release        # 产物：dist/mjpilot-android-0.7.0-android.3-release.apk
./build.sh                # debug 包
```

`build.sh` 会先执行 `sync_python.sh`（复制 `mjpilot/__init__.py`、`android_bridge.py`、
`android_online.py`、`contract.py`、`core/`、`agents/`、`net/`、`bridge/`、`platform/`、`store/`，
并把 `tests/vectors` 复制为 Android assets），再调用 Gradle。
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
`--ez preview true` 验证了碰/杠/胡/过按钮与点击回调；`--es pkind win` 会先载入 table 基线再注入一炮双响，验证胡牌播报；`--es pkind selfwin` 验证「胡·自摸」按钮。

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
- **没有音效/语音**。
- **动画有限**：出牌/结算直接重绘；胡牌播报有滑入效果，自己的胡牌按钮有轻微呼吸描边。
- **牌桌为竖屏**，未做横屏与平板适配。
- 状态栏高度按系统处理，极小屏（<400dp 宽）可能显得拥挤。
- 托管与人类用同一套 AI（`RuleAI`），不会比对手更强。
- 开发预览接口 `debug_preview` 仅 debug 构建可用（`BuildConfig.DEBUG`），不影响 release。

## 7 调试牌局日志

调试用，无界面入口。文件位于应用专属外部目录
`Android/data/com.mjpilot.android/files/logs/mjpilot-game.log`
（外部目录不可用时回退到内部 `files/logs/mjpilot-game.log`），当天内追加，
每天首次打开/恢复或跨天后的第一条日志会把旧日志整体覆盖，只保留当前日期的内容。
行格式、TAG 与拉取命令见 [docs/debug-game-log.md](docs/debug-game-log.md)。
