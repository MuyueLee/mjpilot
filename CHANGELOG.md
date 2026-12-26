# 变更记录

> 本文件由 `tools/changelog.py render` 从 `changelog.jsonl` 生成，**不要手改**。
> 新增条目：`python3 tools/changelog.py add --kind fix --area <模块> --severity <级别> --summary "..."`

## v0.7.0 — 2026-12-23

共 14 条。

### 新增（added）

- `test/vectors` `medium` 新增53条跨平台契约向量、向量runner与1000局随机不变量检查
  - tests/vectors包含50条完整牌局动作向量（含杠上炮、流局、花猪、换三张等）与3条计分规则向量；runner支持game/rule、schema校验、零匹配失败、逐条容错；CLI新增mjpilot vectors；Android debug通过同一runner；tools/fuzz_games.py完成1000局不变量检查。
  - 文件：`tests/vectors/README.md`、`tests/vectors/schema.json`、`tests/run_vectors.py`、`mjpilot/contract.py`、`mjpilot/tests/test_vectors.py`、`mjpilot/tests/test_fuzz_smoke.py`、`tools/export_vectors.py`、`tools/fuzz_games.py`、`mjpilot/cli/app.py`
  - 测试：`mjpilot/tests/test_vectors.py`、`mjpilot/tests/test_fuzz_smoke.py`
- `android/ui` `medium` Android 胡牌播报：其他玩家自摸/点炮提示与自身胡牌按钮区分
  - ① 其他玩家胡牌后顶部静默播报 2.4 秒（一炮多响 2.8 秒），显示胡牌者、胡牌张、自摸/点炮、放炮者；自己放炮显示「你放炮」；多条事件排队，点击可提前关闭，首次进入/重连不重播历史。② 一炮多响按同一放炮者与胡牌张合并，显示「一炮双响/三响」。③ 胡牌者座位徽章持续显示「已胡·自摸」/「已胡·点炮」；结算摘要顶部增加本局胡牌摘要。④ 自己的响应窗口按钮改为「胡·点炮」，自摸回合改为「胡·自摸」，状态行显示「可以胡（点炮）」或「可以自摸！」；按钮加宽并带轻微金色呼吸描边。⑤ 不添加任何提示音、音频、振动或触感；不改变规则/计分/AI/桥接协议。⑥ Android 0.7.0-android.2（versionCode 20）；debug_preview 新增 win/selfwin 预览与对应测试。
  - 文件：`android/app/src/main/java/com/mjpilot/android/GameView.java`、`android/app/src/main/java/com/mjpilot/android/MainActivity.java`、`android/app/build.gradle`、`mjpilot/bridge/debug_preview.py`、`mjpilot/tests/test_android_bridge.py`、`design/22-win-announcement-ux.md`、`design/README.md`、`android/README.md`、`README.md`、`docs/development.md`
  - 测试：`mjpilot/tests/test_android_bridge.py`
- `solo` 单机支持按座位编辑三家电脑的名字和头像
  - Android、iOS 首页对手设置，命令行 solo --edit-opponents。按设备保存，续局保留原桌设置。
  - 文件：`mjpilot/store/opponents.py`、`mjpilot/bridge/session.py`、`mjpilot/cli/app.py`、`mjpilot/cli/solo.py`、`android/app/src/main/java/com/mjpilot/android/GameView.java`、`android/app/src/main/java/com/mjpilot/android/MainActivity.java`、`ios/MJPilot/Views/HomeView.swift`、`ios/MJPilot/Views/TableRenderer.swift`、`ios/MJPilot/Models/GameModels.swift`
  - 测试：`mjpilot/tests/test_opponents.py`
- `android` 单机新增罗老师语录，支持分场景编辑、试听和随机中文播报
  - 文件：`android/app/src/main/java/com/mjpilot/android/TableQuotes.java`、`android/app/src/main/java/com/mjpilot/android/GameView.java`、`android/app/src/main/java/com/mjpilot/android/MainActivity.java`、`android/app/src/main/AndroidManifest.xml`
  - 测试：`android/tools/TableQuotesTest.java`
- `online` `high` **BREAKING** 联网房间对战补齐 iOS 客户端并部署公网服务端；胡牌者仍显示缺门；新增平胡开关（默认关闭）
  - 规则内核新增 allow_pinghu（默认 false），分析/听口/胡牌检测与 AI/查叫/桥接/CLI/服务端建房全链路透传；Android/iOS 首页加入平胡开关与联网建房参数。胡牌玩家徽章改为「缺X·已胡」，保留缺门信息。联网桥接把非房主视角旋转到自己 0 号位，修复多真人时牌桌错位；iOS 新增大厅/房间/牌桌入口，复用 CPython 联网桥与 _socket 扩展。服务端部署至 47.242.65.141:19872（systemd，--fill-ai），本机与远端均完成双真人+电脑整局结算验证。
  - 文件：`mjpilot/core/rules.py`、`mjpilot/core/hu.py`、`mjpilot/core/state.py`、`mjpilot/agents/rule_ai.py`、`mjpilot/net/server.py`、`mjpilot/android_online.py`、`mjpilot/bridge/session.py`、`mjpilot/cli/app.py`、`android/app/src/main/java/com/mjpilot/android/GameView.java`、`android/app/src/main/java/com/mjpilot/android/MainActivity.java`、`ios/MJPilot/App/AppModel.swift`、`ios/MJPilot/Views/HomeView.swift`、`ios/MJPilot/Views/TableRenderer.swift`、`ios/MJPilot/Native/mjpilot_embed_runtime.py`
  - 测试：`mjpilot/tests/test_pinghu_switch.py`、`mjpilot/tests/test_android_online.py`

### 变更（changed）

- `core/arch` `high` 核心时钟/RNG/档案I/O边界与Game/Table完整状态恢复
  - Game与RuleAI通过可注入Clock读取时间；Game支持显式rng；agents.profiles只保留模型/逻辑，文件I/O移到store.profiles；新增Game.save_state/from_state（副露重建为Meld对象、窗口剩余时间跨进程恢复）与Table.save_state/from_state/save_session/load_session（含档案、AI RNG/风格参数）；Server把注入时钟传给游戏与AI。核心静态边界测试防止回退。
  - 文件：`mjpilot/core/clock.py`、`mjpilot/platform/clock.py`、`mjpilot/core/state.py`、`mjpilot/agents/rule_ai.py`、`mjpilot/agents/profiles.py`、`mjpilot/store/profiles.py`、`mjpilot/net/server.py`、`mjpilot/__init__.py`
  - 测试：`mjpilot/tests/test_core_boundary.py`、`mjpilot/tests/test_state.py`、`mjpilot/tests/test_agents.py`
- `bridge/contract` `high` 抽出mjpilot.bridge通用契约与Android兼容壳，桥接自检覆盖真实Table
  - 新增mjpilot/bridge（mobile-view/v1，contract_version/core_version）；android_bridge.py改为兼容shim；debug_preview移出生产bridge；Android debug selftest在APK内运行向量并实际走Table create/auto_step/state/save/load；向量作为Android assets随APK打包并复制到内部目录，无需外部推送。
  - 文件：`mjpilot/bridge/__init__.py`、`mjpilot/bridge/session.py`、`mjpilot/bridge/debug_preview.py`、`mjpilot/android_bridge.py`、`mjpilot/contract.py`、`android/sync_python.sh`、`android/app/src/main/java/com/mjpilot/android/MainActivity.java`
  - 测试：`mjpilot/tests/test_bridge_contract.py`、`mjpilot/tests/test_android_bridge.py`
- `android/ui` `medium` Android 胡牌播报改为默认阻塞 5 秒，点击继续可提前恢复
  - ① 实测发现 AI 连续推进时 2.4 秒非阻塞播报难看清；胡牌确认条改为默认阻塞：出现时全屏轻微压暗，冻结本地 AI 自动推进（托管 autoTick 与人类胡后 aiTick），牌桌输入与返回键被拦截；点击确认条立即继续，5 秒后自动继续。② 多条胡牌事件按队列逐条各冻结 5 秒，一炮多响仍合并为一条；重新开始/新局清空队列。③ 仍不含提示音、音频、振动或触感；联网模式界面会阻塞确认，但服务器推进需后续协议层冻结。④ Android 0.7.0-android.3（versionCode 21）；debug_preview('win') 用于验证阻塞确认条。
  - 文件：`android/app/src/main/java/com/mjpilot/android/GameView.java`、`android/app/src/main/java/com/mjpilot/android/MainActivity.java`、`android/app/build.gradle`、`android/README.md`、`design/22-win-announcement-ux.md`、`android/docs/screenshots/14-win-banner.png`、`README.md`、`docs/development.md`
  - 测试：`mjpilot/tests/test_android_bridge.py`
- `net` `high` **BREAKING** 19872 公网服务改为 TLS + APP 内置挑战应答认证
  - 新增 net/security.py 与 app_auth.py：客户端固定内置私有 CA，校验服务端证书与主机名/IP SAN；连接后服务端下发一次性 nonce，客户端用 APP 内置共享密钥做 HMAC-SHA256 应答，错误或缺失认证直接断开。Server 支持 ssl_context/app_secret，Client 支持 TLS 与认证握手并在重连时重新认证；CLI serve 支持证书/密钥/密钥文件及环境变量，CLI join、Android、iOS 默认启用安全连接，--plain 保留本地明文调试。公网 systemd 服务已切换 TLS/认证并以非 root 用户运行。iOS 打包清单增加 _ssl 扩展。
  - 文件：`mjpilot/net/security.py`、`mjpilot/app_auth.py`、`mjpilot/net/client.py`、`mjpilot/net/server.py`、`mjpilot/net/proto.py`、`mjpilot/cli/app.py`、`mjpilot/cli/online.py`、`mjpilot/android_online.py`、`android/app/src/main/java/com/mjpilot/android/MainActivity.java`、`ios/MJPilot/App/AppModel.swift`、`ios/scripts/xcode_process_python.sh`、`ios/scripts/verify_ios_app.py`
  - 测试：`mjpilot/tests/test_tls_auth.py`、`mjpilot/tests/test_server.py`

### 修复（fixed）

- `deploy/cli` `high` 修复--auto-log吞子命令与serve启动器自动日志豁免，发行包自带向量
  - CLI/Windows启动器改用--auto-log=，不再把vectors/solo等子命令当作日志目录；专用mjpilot-serve直接exec serve，不附带auto-log；client/server包内包含mjpilot/vectors，安装后mjpilot vectors默认可用；补启动器与包内容回归测试。
  - 文件：`deploy/build_packages.sh`、`deploy/client-install.sh`、`deploy/win/mjpilot.bat`、`deploy/win/install.ps1`、`mjpilot/cli/app.py`、`README.md`
  - 测试：`mjpilot/tests/test_package.py`
- `core/bridge` `high` 复核修复：副露存档恢复、发行包内置向量与serve启动器豁免
  - Game.from_state 将副露dict重建为Meld并新增回归；Table会话存档支持续局；Game/Table save_state测试覆盖20局；发行包客户端/服务端内嵌mjpilot/vectors，CLI默认mjpilot vectors可用；Android把tests/vectors打包为assets并在selftest中先解包，selftest同时跑bridge_smoke；向量runner对零匹配/坏JSON/缺字段返回失败；专用mjpilot-serve不再带auto-log；网络AI代理使用注入时钟。
  - 文件：`mjpilot/core/state.py`、`mjpilot/bridge/session.py`、`mjpilot/contract.py`、`tests/vectors/README.md`、`tests/vectors/schema.json`、`deploy/build_packages.sh`、`android/sync_python.sh`、`android/app/src/main/java/com/mjpilot/android/MainActivity.java`、`mjpilot/net/server.py`
  - 测试：`mjpilot/tests/test_state.py`、`mjpilot/tests/test_bridge_contract.py`、`mjpilot/tests/test_package.py`
- `cli` `low` 修复 --rules 读取列表或标量时崩溃或静默使用默认规则的问题
  - 提示规则文件路径及键值对示例，空文件仍使用默认规则。
  - 文件：`mjpilot/cli/app.py`
  - 测试：`mjpilot/tests/test_rules.py`
- `net` `high` 修复仅凭昵称抢座/房主权限；服务端降权为非 root 运行
  - 协议 join 仅在携带当前座位 token 时复用原座；无 token 的同名加入另占空位，不再踢掉原连接。start/kick/dissolve 改为校验房主座位 0 而非昵称，避免同名账号取得房主权限。公网服务端以 mjpilot 系统用户运行，启用 NoNewPrivileges/PrivateTmp/ProtectSystem=strict/ProtectHome，关闭 --no-log 写目录告警。
  - 文件：`mjpilot/net/server.py`、`mjpilot/tests/test_server.py`
  - 测试：`mjpilot/tests/test_server.py`

### 测试（test）

- `cli` `low` 让日志目录测试兼容 Windows
  - 将测试子进程的 LOCALAPPDATA 指向临时目录，并按宿主系统拼接预期路径。
  - 测试：`mjpilot/tests/test_ui_v11.py`

## v0.6.2 — 2026-12-16

共 20 条。

### 新增（added）

- `android` `high` 安卓客户端：以 mjpilot 内核构建单机血战到底 App（自绘腾讯麻将风牌桌、Chaquopy 嵌入 Python）
  - 新增 android/ 工程：Chaquopy 17.2 嵌入 Python 3.12，Java 自绘 Canvas 牌桌（GameView.java）——绿呢桌面、四家头像/分数/庄标、中央牌河与牌墙、底部手牌、碰/杠/胡/过 响应窗口（8s 倒计时）、定缺与结算浮层、托管开关；桥接层 mjpilot/android_bridge.py（Table.create_table/act/auto_step/next_round/state）复用 core 规则与 agents 档案 AI，每局后回写 ai_profiles.json、按 core.rotation 轮庄、跨局累计分；素材由 android/tools/gen_assets.py 自绘（27 张牌面+牌背+图标）；构建脚本 android/build.sh（JDK17+SDK34+Gradle8.9，arm64-v8a/x86_64）；android/README.md 含截图与构建/验证步骤；新增 mjpilot/tests/test_android_bridge.py 8 例。全量 790 例通过。
  - 文件：`mjpilot/android_bridge.py`、`mjpilot/tests/test_android_bridge.py`、`android/README.md`、`android/build.sh`、`android/sync_python.sh`、`android/settings.gradle`、`android/build.gradle`、`android/gradle.properties`、`android/app/build.gradle`、`android/app/src/main/AndroidManifest.xml`、`android/app/src/main/java/com/mjpilot/android/MainActivity.java`、`android/app/src/main/java/com/mjpilot/android/GameView.java`、`android/app/src/main/java/com/mjpilot/android/BridgeClient.java`、`android/tools/gen_assets.py`、`android/app/src/main/res/values/strings.xml`、`android/app/src/main/res/values/styles.xml`、`android/app/src/main/res/values/colors.xml`、`README.md`、`.gitignore`
  - 测试：`mjpilot/tests/test_android_bridge.py`
- `android` `high` 安卓客户端加联网对战：大厅/房间/对局/结算全流程，后台 asyncio 复用 mjpilot.net.Client
  - 新增 mjpilot/android_online.py：后台线程跑 asyncio，复用 net.client.Client；提供 connect/create/join/ready/start/rooms/leave/again/act/state（全部返回 JSON）；每 5s ping 心跳防服务端 15s 判离线托管；结算事件累计分、table 结构与单机 _state() 同构；Java 侧 BridgeClient 按 online_ 前缀路由到该模块；GameView 新增 SCR_LOBBY（创建/加入/房间列表/房间四人席位与准备状态/准备/开始/离开）与联网牌桌（房间号、离开确认、无托管）；MainActivity 新增连接对话框（默认 192.168.110.129:19872）、420ms 轮询、错误重连；AndroidManifest 补 INTERNET/ACCESS_NETWORK_STATE 权限；sync_python.sh 补同步 android_online.py 与 net/；新增 tests/test_android_online.py 4 例（真实服务端线程跑通连接→建房→开局→整局→结算→再来一局→断开）；实测模拟器对 129 服务器完成建房、20s 空闲心跳、开局、出牌、流局结算、再来一局与离开回大厅。全量 794 例通过。
  - 文件：`mjpilot/android_online.py`、`mjpilot/tests/test_android_online.py`、`android/README.md`、`android/sync_python.sh`、`android/app/src/main/AndroidManifest.xml`、`android/app/src/main/java/com/mjpilot/android/BridgeClient.java`、`android/app/src/main/java/com/mjpilot/android/GameView.java`、`android/app/src/main/java/com/mjpilot/android/MainActivity.java`
  - 测试：`mjpilot/tests/test_android_online.py`、`mjpilot/tests/test_android_bridge.py`
- `android/settle` `medium` 结算页重做：本局结算展示牌面（副露金框区分/手牌/胡牌张）、结算详情逐笔得分明细；人类胡牌后电脑按 2 倍速顺序打完
  - ①本局结算标题固定为「本局结算」（流局·查叫写入副标题），每家展示副露+手牌+胡牌张，碰/杠副露用金色底框+分隔线与手牌区分；未胡无杠 13 张、有杠 14 张、胡牌 13+胡牌张。②新增「结算详情」页（可点击进入/返回，支持上下滑动）：按玩家列出每笔得分（分-原因-谁给谁），如「+8 来自你 · 自摸 · 清大对 3番」「-2 给王婶 · 暗杠」「+8 来自你 · 查叫 · 听3番」「+2 来自王婶 · 未听 · 退杠分」；数据来自 core.score.settle_detail（与 settle 同源同实现），桥接、联网服务端、在线客户端均带 ledger；单机/在线结算行补充 hand_count 与可见手牌。③人类胡牌后不再一口气把剩余牌局跑完：bridge 新增 ai_only 状态与 ai_step（每次推进到一次可见动作），MainActivity 每 200ms 调一次（约 2 倍速），并显示「你已胡牌 · 其他玩家出牌中…」；托管/自动测试相应适配。④新增 test_settle_detail（含 200 组随机与 settle 对照）与 test_post_win_play，扩展在线测试断言；修复示例局（南家自摸清大对3番+北家暗杠+流局查叫+北家退杠，无花猪）。⑤Android 版本 0.6.2-android.8（versionCode 8），全套 802 测试通过（skip 1）。
  - 文件：`android/tools/gen_assets.py`、`mjpilot/core/score.py`、`mjpilot/core/state.py`、`mjpilot/android_bridge.py`、`mjpilot/android_online.py`、`mjpilot/net/server.py`、`android/app/src/main/java/com/mjpilot/android/GameView.java`、`android/app/src/main/java/com/mjpilot/android/MainActivity.java`、`android/app/src/main/res/drawable-nodpi/tiles.png`、`android/app/build.gradle`、`android/README.md`、`mjpilot/tests/test_settle_detail.py`、`mjpilot/tests/test_post_win_play.py`
  - 测试：`mjpilot/tests/test_settle_detail.py`、`mjpilot/tests/test_post_win_play.py`、`mjpilot/tests/test_android_online.py`
- `android/exchange` `high` 新增换三张玩法：主页开关、发牌后定缺前选3张同花色交换
  - ①核心 state.py 新增 exchange 阶段：庄家14/闲家13，每人恰好选3张同花色牌，四家选定前不改手牌且事件不公开牌面，全员选定后按逆时针方向 seat→seat+1（东→南→西→北→东）同时交换，随后进入定缺并可重新决策；非法张数/混花色/牌张不足均拒绝。②AI RuleAI 在各档位/风格下自动从张数最少且≥3的花色挑选3张孤张，托管、CLI、联网托管均可用。③CLI 增加 --exchange-three 及规则文件开关，单机/联网输入3个牌位完成换牌；联网 Server 支持房间级 exchange_three（缺省继承服务端规则），Client.create 接受房间规则参数。④Android 首页新增「换三张：开/关」持久化开关，换三张浮层大牌两行显示、点选3张同花色牌上浮金框、确认按钮高亮；选择不公开，换完自动进入定缺；联网建房携带开关。⑤新增 debug_preview('exchange')，文档截图更新；Android 0.6.2-android.10（versionCode 10）。⑥全量测试通过。
  - 文件：`mjpilot/core/state.py`、`mjpilot/agents/rule_ai.py`、`mjpilot/cli/app.py`、`mjpilot/cli/input.py`、`mjpilot/cli/solo.py`、`mjpilot/cli/online.py`、`mjpilot/android_bridge.py`、`mjpilot/android_online.py`、`mjpilot/net/client.py`、`mjpilot/net/server.py`、`android/app/src/main/java/com/mjpilot/android/GameView.java`、`android/app/src/main/java/com/mjpilot/android/MainActivity.java`、`android/app/build.gradle`、`android/docs/screenshots/01-home.png`、`android/docs/screenshots/02-exchange.png`、`android/docs/screenshots/02-miss.png`、`android/README.md`、`mjpilot/rules.yaml`、`design/02-规则内核.md`、`design/16-电脑玩家策略规则.md`
  - 测试：`mjpilot/tests/test_exchange_three.py`、`mjpilot/tests/test_android_online.py`、`mjpilot/tests/test_input.py`
- `android/ui` `medium` 结算可回看终局牌桌；新增每日调试牌局日志
  - ①结算画面：摘要底部按钮改为「结算详情」与「终局牌桌」并列；结算详情右上角也加「终局牌桌」。切回后显示最终牌桌（含最终手牌、副露、牌河、胡牌标记），底部提供「返回结算」按钮，系统返回键也回到结算；回看期间不触发任何出牌/碰杠操作，新的结算会重置回看状态。②调试日志：新增 DailyGameLog，写入应用专属外部目录 logs/mjpilot-game.log（外部目录不可用时回退内部）；文件头日期不是当天时整体覆盖，同一天继续追加；在 onCreate/onResume 及每次日志前检查日期；记录 APP_START/STOP、START_GAME（含 seed）、ACTION、STATE（完整 JSON，连续相同去重）、ONLINE/ONLINE_CALL/CONNECT/DISCONNECT、AUTO_STEP、ERROR 等，无界面入口；说明见 docs/debug-game-log.md。③Android 0.6.2-android.18（versionCode 18）；全量 823 项通过（跳过1项）；模拟器验证终局牌桌/返回结算切换与日志文件生成、同日追加、跨天首开覆盖。
  - 文件：`android/app/src/main/java/com/mjpilot/android/GameView.java`、`android/app/src/main/java/com/mjpilot/android/MainActivity.java`、`android/app/src/main/java/com/mjpilot/android/DailyGameLog.java`、`android/app/build.gradle`、`android/README.md`、`android/docs/debug-game-log.md`、`android/docs/screenshots/05-settle.png`、`android/docs/screenshots/13-settle-review.png`
  - 测试：`mjpilot/tests/test_android_bridge.py`

### 变更（changed）

- `cli/render` `medium` 牌面默认改为紧凑模式并删除大牌面：去掉 --compact 开关与其他显示分支
  - ①render() 删除 big 参数与 11×6 ASCII 牌面分支，手牌固定走 hand_block（3 列一张：牌序一行 + 牌面一行）；②删除 tile_art()/_faces()；③CLI 去掉 --compact（紧凑已是唯一显示），online/solo 调用同步去掉 big=；④docs/design/README/deploy win README/launcher help 中相关说明同步改写；⑤测试里 12 处 --compact 参数与 tile_art 高度断言清理；全量 782 例通过。
  - 文件：`mjpilot/cli/render.py`、`mjpilot/cli/app.py`、`mjpilot/cli/solo.py`、`mjpilot/cli/online.py`、`mjpilot/tests/test_render.py`、`README.md`、`deploy/build_packages.sh`、`deploy/win/README.txt`、`docs/demo-solo.txt`、`design/04-CLI-交互.md`、`design/15-界面示意.md`
  - 测试：`mjpilot/tests/test_render.py`、`mjpilot/tests/test_cli_e2e.py`、`mjpilot/tests/test_ui_v4.py`、`mjpilot/tests/test_package.py`
- `android/assets` `medium` 重绘条子牌面：传统竹节/幺鸡/W-M 8条，3 倍超采样；筒/万去掉角标数字并加绿底边
  - 参考腾讯《蜀乐四川麻将》牌面重绘 Android 贴图：①条子改为「竹节」画法（白芯 + 深绿描边 + 两侧竹节凸起），1条为绿色麻雀（红眼/橙喙/长尾），5条中心、7条顶部、9条中列为红色竹，8条为 W/M 连笔（两端短竹节）；②筒/万去掉左上角标数字，牌面改为象牙白渐变 + 细边框 + 底部绿色边条；③整套素材 3 倍超采样后 LANCZOS 缩到 180×240，边缘更平滑；牌背与启动图标同步重绘；④版本 0.6.2-android.3（versionCode 3），dist 只保留最新 APK；docs 截图更新；模拟器实测单机/联网界面显示正常。
  - 文件：`android/tools/gen_assets.py`、`android/app/src/main/res/drawable-nodpi/tiles.png`、`android/app/src/main/res/drawable-nodpi/tile_back.png`、`android/app/build.gradle`、`android/README.md`
  - 测试：`mjpilot/tests/test_android_bridge.py`
- `android/assets` `low` 万字牌数字改为柔和白芯 + 深棕描边，替代原来的深蓝色，小尺寸下更清晰
  - build_wan 的中文数字（一二三四五六七八九）从深蓝 INK 改为柔和白色填充 (253,249,236) + 深棕描边 (48,32,18) 3.0px（设计坐标），与条子「白芯描边」笔意一致；centered() 支持描边参数；Android 版本升到 0.6.2-android.4（versionCode 4），重建 APK 并在模拟器上确认手牌小尺寸下数字清楚；更新 03-table 截图。
  - 文件：`android/tools/gen_assets.py`、`android/app/src/main/res/drawable-nodpi/tiles.png`、`android/app/build.gradle`、`android/README.md`、`android/docs/screenshots/03-table.png`
  - 测试：`mjpilot/tests/test_android_bridge.py`
- `android/assets` `low` 1条改线条小鸟、3筒斜排、8条W/M拉高收紧；Android 打包 0.6.2-android.7
  - 按用户参考图继续细化牌面：①1条改为线条画小鸟（绿线描边白填充、红眼、冠羽、竖纹胸、两侧卷翅、横杆圆珠、四根垂尾），替换实心绿鸟；②3筒三颗改为左上→右下的斜线排列；③8条上下两段拉高到约82并收紧中间间隔到约16，维持上 W（∧）下 M（∨）两端竖竹节；④令牌面重新生成，版本 0.6.2-android.7（versionCode 7），重新打包 release APK，并在模拟器 debug 预览确认显示正常；更新 04-window 截图。
  - 文件：`android/tools/gen_assets.py`、`android/app/src/main/res/drawable-nodpi/tiles.png`、`android/app/build.gradle`、`android/README.md`、`android/docs/screenshots/04-window.png`、`android/docs/screenshots/tile-1tiao.png`、`android/docs/screenshots/tile-3tong.png`、`android/docs/screenshots/tile-8tiao.png`、`android/docs/screenshots/tile-7tong.png`、`android/docs/screenshots/tile-tiao-row.png`、`android/docs/screenshots/tile-tong-row.png`、`android/docs/screenshots/tile-wan-row.png`
  - 测试：`mjpilot/tests/test_android_bridge.py`
- `android/ui` `medium` 放大定缺徽章/其他玩家牌面，新增当前弃牌放大展示
  - ①自己的定缺徽章字号 9.5→16 并加金边，移到状态行右侧，避免遮挡名字与累计分；名字行的缺门/已胡徽章改为按实测宽度排布，避免与昵称重叠。②其他玩家手牌背面加大（上方 6.4×8.6→12×16，左右 7.2×9.6→11.5×15.3），副露加大（上方 9.5×12.6→15.5×20.7 且超出时按比例缩放，左右 7.6×10.2→11×14.67）。③单机/联网桥接状态新增 last_discard（最新一张仍未被碰/杠/胡的弃牌），牌桌左上角用大牌面+金框标出「刚出」，仅最新弃牌被取走时隐藏；新增 debug_preview('table') 普通行牌预览。④Android 0.6.2-android.12（versionCode 12），模拟器更新 03-table/04-window 截图；全量 821 项通过（跳过 1 项）。
  - 文件：`android/app/src/main/java/com/mjpilot/android/GameView.java`、`mjpilot/android_bridge.py`、`mjpilot/android_online.py`、`mjpilot/tests/test_android_bridge.py`、`mjpilot/tests/test_android_online.py`、`android/docs/screenshots/03-table.png`、`android/docs/screenshots/04-window.png`、`android/README.md`、`android/app/build.gradle`
  - 测试：`mjpilot/tests/test_android_bridge.py`、`mjpilot/tests/test_android_online.py`
- `android/ui` `medium` 安卓牌桌座位布局 v2：统一牌张视角、头像旁徽章、胡牌张与无字弃牌面板
  - ①四家手牌与副露统一为 25×33.33 牌张、间距 1.6、副露组间距 3.5；每家使用自己的局部坐标（你 0°、右家 -90°、上家 180°、左家 +90°），手牌/副露放不下自动换行；上家按 7+6/7+7 两行显示，左右家沿左右边竖排。②四家定缺/已胡徽章统一 14 号并贴近头像：自己在头像右侧（名字/累计分右移），左右家在头像上方，上家在头像右侧；修正文本测量双重缩放导致徽章/分数底过宽的问题。③自己正常手牌固定标准尺寸（13 张不再拉宽），自己的副露同步放大到 25×33.33；不预留空副露行，按钮/状态行按实际副露行数定位。④当前弃牌大牌面板去掉「刚出」文字，移入毛毡左上角，随可用高度缩放，最新弃牌被取走后隐藏。⑤已胡玩家在自家手牌行末追加 1 张明牌胡牌张（金框 +「胡」角标，计入换行），结算页同步补角标。⑥Android 0.6.2-android.13（versionCode 13）；全量 821 项通过（跳过 1 项），模拟器更新普通/响应/结算截图。
  - 文件：`android/app/src/main/java/com/mjpilot/android/GameView.java`、`android/app/build.gradle`、`android/README.md`、`android/docs/screenshots/03-table.png`、`android/docs/screenshots/04-window.png`、`design/17-android-seat-layout.md`
  - 测试：`mjpilot/tests/test_android_bridge.py`
- `android/ui` `medium` 安卓牌桌：高亮刚出牌玩家，区分暗杠/补杠/打杠展示
  - ①按 state.last_discard.seat 高亮最新弃牌者：头像外圈加金色光晕、昵称变金色；最新弃牌被碰/杠/胡取走（last_discard 为空）或结算时自动熄灭。②副露按杠型区分：暗杠显示 3 张牌背 + 1 张明牌；补杠（贴杠）前三张正常显示，第四张正面朝上并半叠在刻子最后一张上；打杠四张正面朝上，其中一张横放，位置按打杠来源相对本家调整（上家最左、对家中间、下家最右）。③牌组宽度计算同步按杠型调整，换行/居中/结算页宽度不再按四张竖牌估算；结算页也按同样规则展示。④安卓桥接与联网状态的副露补带 from 来源座位；自己的副露渲染改用 players[0].melds；新增 debug_preview('kongs') 预览与相关测试。⑤Android 0.6.2-android.14（versionCode 14）；全量 823 项通过（跳过 1 项）。
  - 文件：`android/app/src/main/java/com/mjpilot/android/GameView.java`、`android/app/build.gradle`、`android/README.md`、`android/docs/screenshots/03-table.png`、`android/docs/screenshots/04-window.png`、`android/docs/screenshots/05-settle.png`、`android/docs/screenshots/12-kongs.png`、`mjpilot/android_bridge.py`、`mjpilot/android_online.py`、`mjpilot/tests/test_android_bridge.py`、`mjpilot/tests/test_android_online.py`
  - 测试：`mjpilot/tests/test_android_bridge.py`、`mjpilot/tests/test_android_online.py`
- `android/ui` `medium` 安卓补杠第四张改为居中叠在第二、三张接缝且完全不透明
  - ①补杠（kong_add）第四张的中心改到第二、三张接缝中心：x0+1.5TW+1.5G（左缘39.9、右缘64.9），单侧覆盖约11.7（46.8%牌宽）；组宽由3.5TW+2G=90.7变为3TW+2G=78.2，副露换行/居中/结算底框同步重算。②第四张先铺不透明牌底（牌桌底色0xFF0E4733，结算0xFF0C3626），再画牌面，不透出底下第二、三张；不使用阴影/半透明遮罩/透明叠加。③保留实色深棕外描边0.8与实色金色描边1.4，线宽随牌张缩放；牌桌四家与结算页共用同一绘制。④暗杠、打杠、碰与其它布局不变。⑤Android 0.6.2-android.15（versionCode 15）；全量823项通过（跳过1项）；更新03-table/04-window/12-kongs截图与设计文档状态。
  - 文件：`android/app/src/main/java/com/mjpilot/android/GameView.java`、`android/app/build.gradle`、`android/README.md`、`android/docs/screenshots/03-table.png`、`android/docs/screenshots/04-window.png`、`android/docs/screenshots/12-kongs.png`、`design/18-android-kong-add-overlay.md`、`design/18-android-kong-add-overlay.png`
  - 测试：`mjpilot/tests/test_android_bridge.py`
- `android/ui` `low` 自己视角的手牌与副露放大到 27.2×36.27
  - ①自己的手牌与副露使用独立放大尺寸：OWN_TILE_W=27.2、OWN_TILE_H=36.27（原 25×33.33，约 +9%），手牌间距 0.8、可用宽 400，仍保持单行；14 张含摸牌间距占 397.6，居中显示。②自己的副露（含碰/杠）同步放大，并重算副露组宽、换行、自己副露块高度与底部按钮/状态锚点；手牌点击命中框同步使用新尺寸。③其他三家仍保持 25×33.33 与原有局部视角布局；补杠不透明叠放规则不变。④Android 0.6.2-android.16（versionCode 16）；全量 823 项通过（跳过 1 项）；更新 03-table/04-window/12-kongs 截图。
  - 文件：`android/app/src/main/java/com/mjpilot/android/GameView.java`、`android/app/build.gradle`、`android/README.md`、`android/docs/screenshots/03-table.png`、`android/docs/screenshots/04-window.png`、`android/docs/screenshots/12-kongs.png`、`design/17-android-seat-layout.md`
  - 测试：`mjpilot/tests/test_android_bridge.py`
- `android/ui` `low` 牌面素材替换为 mjpilot-tiles-v1 实拍还原版
  - ①验收 mjpilot-tiles-v1.zip：tiles.png 1620×720 RGBA（9×3，单格 180×240）、tile_back.png 180×240 RGBA；27 张顺序为条1–9/筒1–9/万1–9，无字牌/花牌/红五。②每格牌面本体不透明、仅圆角外透明；27 张统一裁剪、圆角18px、象牙白底/矢量化字形；无外部阴影/水印。③替换 android/app/src/main/res/drawable-nodpi/ 下 tiles.png 与 tile_back.png，旧素材备份在 work/old_tiles_v1/；素材包 README 复制到 android/docs/tiles-v1-README.md。④首页素材说明、README 及 01/02/03/04/05/12 截图同步更新；牌面尺寸、旋转、选中金框、胡牌角标、补杠不透明叠放代码均无需改动。⑤Android 0.6.2-android.17（versionCode 17）；全量 823 项通过（跳过1项）。
  - 文件：`android/app/src/main/res/drawable-nodpi/tiles.png`、`android/app/src/main/res/drawable-nodpi/tile_back.png`、`android/docs/tiles-v1-README.md`、`android/app/src/main/java/com/mjpilot/android/GameView.java`、`android/app/build.gradle`、`android/README.md`、`android/docs/screenshots/01-home.png`、`android/docs/screenshots/02-exchange.png`、`android/docs/screenshots/02-miss.png`、`android/docs/screenshots/03-table.png`、`android/docs/screenshots/04-window.png`、`android/docs/screenshots/05-settle.png`、`android/docs/screenshots/12-kongs.png`、`design/19-tile-asset-spec.md`
  - 测试：`mjpilot/tests/test_android_bridge.py`
- `android/ui` `low` 旧自绘牌面生成脚本默认不再覆盖 v1 素材
  - android/tools/gen_assets.py 的 main() 不再调用 build_sheet()/build_back()，默认只生成启动图标，避免误运行覆盖 mjpilot-tiles-v1 的 tiles.png/tile_back.png；旧牌面生成函数保留，可按需手动调用。
  - 文件：`android/tools/gen_assets.py`
  - 测试：`mjpilot/tests/test_android_bridge.py`
- `release/version` `medium` 0.6.2 封板：最终版本归档、素材保管与工作区清理
  - ①版本封板：项目版本 0.6.2，Android 最终构建 0.6.2-android.18（versionCode 18）；源码/README/Android 版本号保持一致。②最终归档目录 releases/v0.6.2-android.18/：APK、完整源码快照、Python 客户端/服务端发行包、牌面素材原包、MANIFEST 与 SHA256SUMS；封板标签 v0.6.2-android.18。基础 v0.6.2 历史归档保留不改，并在 releases/RELEASES.md 标明以最终封板为准。③素材保管：assets/tiles-v1/ 保存完整原包解压内容+原始 zip+逐文件 SHA256SUMS；assets/legacy/tiles-v0/ 保存替换前旧牌面；assets/README.md 记录来源与校验方法。④清理：移除 work/ 临时截图与素材解压树、Android Gradle 构建缓存/APK 临时产物、旧 dist 包与 __pycache__/本地运行数据库；保留 .toolchain（构建工具链）、work2/source.docx 与外部参考目录。⑤回归：823 项通过（跳过1项）；最终 APK aapt 校验 versionCode=18；归档 SHA256 全量校验通过。
  - 文件：`README.md`、`releases/RELEASES.md`、`assets/README.md`、`assets/tiles-v1/README.md`
  - 测试：`mjpilot/tests/test_changelog.py`

### 修复（fixed）

- `android/assets` `low` 修正七筒与八条：七筒顶部三颗改斜线排列；八条改为上 M 下 W（原先上下颠倒）
  - 对照腾讯《蜀乐四川麻将》牌面：①七筒顶部三颗圆改为斜线（左上→右下）排列，底部仍是 2×2 四颗；②八条两段连笔上下对调：上为 M（两个峰在上、两端在下）、下为 W（两端在上、中间峰在下），与参考图一致；③Android 版本升到 0.6.2-android.5（versionCode 5），重建 APK 并以 debug 预览截图确认；更新 04-window 文档截图。
  - 文件：`android/tools/gen_assets.py`、`android/app/src/main/res/drawable-nodpi/tiles.png`、`android/app/build.gradle`、`android/README.md`、`android/docs/screenshots/04-window.png`
  - 测试：`mjpilot/tests/test_android_bridge.py`
- `android/ui` `medium` 定缺界面放大并点亮自己的手牌
  - 定缺遮罩只压暗手牌区上方，底部手牌不再被压暗；13/14 张手牌改为两行放大显示（牌宽上限 40，较原单行约 +45%），底部提示改为「对照花色张数 · 选一门作缺门」；新增 debug_preview('miss') 合成状态用于界面验收；Android 版本升至 0.6.2-android.9（versionCode 9），模拟器实测截图更新至 android/docs/screenshots/02-miss.png。
  - 文件：`android/app/src/main/java/com/mjpilot/android/GameView.java`、`mjpilot/android_bridge.py`、`android/app/build.gradle`、`android/docs/screenshots/02-miss.png`、`android/README.md`
  - 测试：`mjpilot/tests/test_android_bridge.py`
- `core/score` `high` 杠上炮只转给该次弃牌的胡牌者，修复多家胡牌时误转给自摸玩家
  - ①根因：_settle_core 把带 transfer 的杠收入按整局 won_seats 平分，血战到底多家胡牌时包含先/后自摸的玩家；各家杠上炮出现「二娃自摸却又收到杠上炮」的错账。②修复：state._resolve_window 在所有胡家确定后调用 _mark_kong_transfer，仅在杠后打出的那一张被胡时把该杠标 transfer 并记录 to=[该次胡牌者]（一炮多响时包含全部胡家）；score._normalize_kong 保留 to，transfer_kong 与结算明细优先按每条记录的 to 分配，旧记录无 to 时保持原回落逻辑。③顺带修复：杠后弃牌被碰/杠走时清理开杠者的待转移标记，避免该家下一次普通弃牌被误判为杠上炮。④Android 版本 0.6.2-android.11（versionCode 11），全量 819 项通过（跳过 1 项）。
  - 文件：`mjpilot/core/state.py`、`mjpilot/core/score.py`、`mjpilot/tests/test_score.py`、`mjpilot/tests/test_settle_detail.py`、`mjpilot/tests/test_special_wins.py`、`android/app/build.gradle`、`android/README.md`
  - 测试：`mjpilot/tests/test_special_wins.py`、`mjpilot/tests/test_settle_detail.py`、`mjpilot/tests/test_score.py`

## v0.6.1 — 2026-12-16

共 1 条。

### 修复（fixed）

- `core/state` `high` 流局退杠分只退「没胡且没上听」的人：修正判听把挂着摸牌的玩家误判为无叫
  - ①max_theory_fan 原来直接对 p.hand 调 waiting()，而流局时玩家手里常挂着刚摸的那张（14-3f 张）或杠后补的牌（15-3f 张），waiting 因张数不匹配一律返回空 → 听牌者被判无叫，于是既被查叫罚分又被退杠分（用户报告的规则错误）。改为按 13-3×副露数 算出「打牌后应有的张数」，用新增 _trim_forms() 枚举打掉多余的那几张，再逐个判听取最大番；②settle 里退税与查叫原本共用 and callers 条件，全场都没听（callers 空）时谁都不退杠，改为 listeners/silent 分别判断，退税只看有没有无叫者；③refund_kong docstring 明确「who 只传无叫者与花猪，不能传所有未胡者」；④新增 tests/test_kong_refund.py 13 例（含 Game 级：听牌者杠分不退、无叫者退回、全场无叫也退、查叫关闭时不退）；全量 783 例通过。
  - 文件：`mjpilot/core/state.py`、`mjpilot/core/score.py`、`mjpilot/tests/test_kong_refund.py`、`rules_v7.md`
  - 测试：`mjpilot/tests/test_kong_refund.py`、`mjpilot/tests/test_score.py`、`mjpilot/tests/test_liuju.py`

## v0.6.0 — 2026-12-15

共 2 条。

### 新增（added）

- `cli/solo` `high` 单机持续游戏：结算后可开出下一局（N），同批玩家轮换庄家 + 会话累计记分
  - 结算画面新增 N/R 下一局（D 明细、Q 退出）；下一局沿用同一批档案/座位/昵称（你固定座位 0），种子按 起始种子+局号-1 递增。庄家判定新模块 core/rotation.py next_dealer()：一炮多响（Game.multi_ron_log 记录的 2~3 家同张点炮）→ 点炮者做庄；否则 win_log 最先胡牌者做庄；流局暂按原庄家连庄（待确认）。会话内 totals[4] 跨局累加并在结算屏显示「累计: …」；每局单独日志（第 2 局起 <名>-r2.log）与复盘；牌桌标题/结算显示庄家。新增 core/state.py multi_ron_log 记录与 tests/test_rotation.py（8 例）。
  - 文件：`mjpilot/cli/solo.py`、`mjpilot/core/state.py`、`mjpilot/core/rotation.py`、`mjpilot/cli/render.py`、`docs/ai-players.md`、`design/16-电脑玩家策略规则.md`、`mjpilot/tests/test_rotation.py`
  - 测试：`mjpilot/tests/test_rotation.py`、`mjpilot/tests/test_ui_audit.py`

### 变更（changed）

- `agents` `medium` 杠的三条风险进 Bold（退税/杠上炮转移/被抢）；新增 loss_scale 旋钮但标定 4.0 明显变差，默认回 1.0
  - ①_bonus 现在扣：流局退税 p_liuju×(1−听牌概率)×杠收入、杠上炮转移 最安全弃牌放铳概率×杠收入、贴杠被抢 p_rob×对手平均胡分（替代固定 4 分）；②新增 EV_DEFAULTS loss_scale，作用在 w_l×(loss+pen)；③用 300 对/600 局标定 loss_scale=4.0：稳健型 vs 效率型 −0.567±0.267（t=−2.12）、理性型 −0.557±0.266（t=−2.09）、单臂 600 局 −0.10 → 明显变差，默认改回 1.0（旋钮保留）；④复核默认 1.0 + 新杠定价：稳健型 vs 效率型 −0.043±0.254（t=−0.17），与 v0.5 打平；⑤新增 test_model_v04 杠定价/刻度用例（6 例），全量 770 例通过。
  - 文件：`mjpilot/agents/rule_ai.py`、`mjpilot/tests/test_model_v04.py`、`design/16-电脑玩家策略规则.md`、`docs/ai-players.md`
  - 测试：`mjpilot/tests/test_model_v04.py`

## v0.5.0 — 2026-12-15

共 1 条。

### 新增（added）

- `agents` `medium` 对手模型 v2：按巡目幂曲线估上听、松紧并入读牌、听口形状/进张种类；与 v0.4 在噪声内持平
  - ①opponents.read_one：巡目项由线性 p_round·r 改成幂曲线 p_round·r^1.5（前期低调后期加速），副露≥2 组加 0.08×(副露-1)；②松紧 loose 在 read_one 内部计算并乘到 tenpai 上（同时输出 loose 字段），新增 loose_mid/loose_fresh/loose_pull 参数贯通 rule_ai._reads；③新增 wait_shapes（两面/嵌张/单钓/双碰粗推断）与 OpponentRead.source；④rule_ai 新增 _ukeire_kinds()，进张宽度项乘 0.7+0.3×min(1,种类/6)；⑤踩坑：后期打中张 +0.05 加成与松紧下调互相抵消，已删除；⑥新增 6 例测试（幂曲线单调/加速、松紧下调、两副露抬升、形状存在），全量 756 例通过；⑦配对 300 对：稳健型 -0.05±0.25、理性型 -0.15±0.26；单臂 600 局 +0.11±0.19、流局 26%、胡 798/797（与 v0.4 噪声内持平，不宣称进步）
  - 文件：`mjpilot/agents/opponents.py`、`mjpilot/agents/rule_ai.py`、`mjpilot/tests/test_model_v04.py`、`design/16-电脑玩家策略规则.md`
  - 测试：`mjpilot/tests/test_model_v04.py`

## v0.4.0 — 2026-12-15

共 1 条。

### 新增（added）

- `agents` `high` 听口质量分档 + 方向健康度（放弃清一色保听）+ 对手模型（上听/花色/大牌/胡张/点炮风险），EV 系与效率型打平
  - 新增 agents/waits.py：classify(waits) 分 dead/thin/normal/good/wide 五档（quality 0.75-1.28）乘进已听 Gain；direction_health() 算清一色/大对子/七对活牌健康度（<0.35 判做死，番潜力折 0 退回保听）。新增 agents/opponents.py：read_one/read_all 只用公开信息读 tenpai、suit_focus、big_hand、wait_suits、wait_tiles（现物为 0、筋×0.45、壁×0.5、缺门不胡）、payout；tile_risk 汇总并做一炮多响放大。rule_ai：_loss 改走 tile_risk（替换旧 danger 曲线），_ev_claim 前刷新全量牌河剩余张数，_gain 已听乘听口 quality、未听按方向健康度折番潜力。测试新增 15 例（test_model_v04.py），全量 750 例通过。配对 300 对实测：稳健型 vs 效率型 +0.04±0.25（旧 -0.66±0.24），理性型 -0.06±0.25；600 局单臂 +0.11±0.19、流局 27%、胡 795/796
  - 文件：`mjpilot/agents/waits.py`、`mjpilot/agents/opponents.py`、`mjpilot/agents/rule_ai.py`、`mjpilot/tests/test_model_v04.py`、`design/16-电脑玩家策略规则.md`、`docs/ai-players.md`
  - 测试：`mjpilot/tests/test_model_v04.py`

## v0.3.3 — 2026-12-15

共 1 条。

### 新增（added）

- `tools/calibrate` `high` 标定加配对比较（同副牌消牌运）+ 标准误；修正结论：EV 两种风格无差别，且都显著差于效率型
  - ①新增 paired()/paired_evaluate() 与 CLI --paired-with/--paired-params：同一 seed 同一发牌，A/B 两套风格各打一遍，逐对差值求均值与标准误，报告 t 与胜负平；②配对模式内部固定 5 秒预算，避免 decide() 超时回落把计时噪声混进差值（不足预算时同组比较会得到 -0.30~-0.52 的假「接近打平」）；③evaluate() 输出每局标准差与均值标准误；④实测：单局净分 sd 4.73、600 局 SE ±0.19、200 局 SE ±0.33；配对 300 对 稳健型 vs 效率型 -0.66±0.24（t=-2.8 显著）、理性型 vs 稳健型 -0.08±0.085 且 85% 同局、激进 vs 保守 +0.20±0.24 且 50% 同局；⑤结论回写 design/16 §6.4：此前「稳健型 -0.44 最优」属噪声，EV 对权重尺度不变（只依赖 w_l/w_g 比值）导致风格杠杆很小；⑥新增 3 条测试（噪声字段、同策略配对必为 0 差、A/B 参数可分别固定）
  - 文件：`tools/calibrate_ev.py`、`mjpilot/tests/test_styles.py`、`design/16-电脑玩家策略规则.md`、`docs/ai-players.md`
  - 测试：`mjpilot/tests/test_styles.py`

## v0.3.2 — 2026-12-15

共 1 条。

### 修复（fixed）

- `tools/calibrate` `medium` 标定工具把 EV 常数灌进风格权重，导致稳健型与理性型跑出一模一样的数字；600 局重跑结论：稳健型区间最优、早巡惩罚不再调大
  - ①ev_params_for() 把 w_g/w_l/nerve/tol 从常数覆盖里剔除（要固定请显式 --home-params），修正后 steady 臂才真正独立；②calibrate_ev.py 支持 --home/--away/--home-params，可跑任意两风格对照；③600 局（3×200）结果：理性型均值 -0.56，稳健型 -0.44（最优），钉死权重 0.62/0.62 为 -0.52、0.75/0.85 为 -0.51，早巡 early_k=1.2/rounds=12 均值 -0.57（首块好看、泛化更差，不采纳）；④新增 3 条回归测试：常数不得覆盖风格权重、显式 home-params 优先、等权重不影响排序
  - 文件：`tools/calibrate_ev.py`、`mjpilot/tests/test_styles.py`、`design/16-电脑玩家策略规则.md`、`docs/ai-players.md`
  - 测试：`mjpilot/tests/test_styles.py`

## v0.3.1 — 2026-12-15

共 3 条。

### 新增（added）

- `agents` `high` 每局自动复盘 + 稳健型风格 + 早巡放铳惩罚（v0.3.1）
  - ①mjpilot/replay_report.py：解析渲染日志生成 Markdown 复盘（座位/档案权重、逐巡时间线含碰杠胡、逐人统计、结算拆解与零和校验、起手终局手牌与牌河），tools/replay_report.py 提供 CLI，单机结算后自动写 <日志名>-复盘.md，--no-replay-report 可关；②新增 steady 稳健型模板（w_g/w_l 锁 0.55-0.70），档案池改为 4 理性/4 稳健/4 效率，老池自动补齐缺的风格且不改已有档案；③Loss 乘早巡系数 early(r)=1+early_k·max(0,(8-r)/8)，前 8 巡放铳最多贵 1.8 倍；④rule_ai 增加 debug_rows 钩子供复盘/标定分析；测试新增 20 例（夹具为 129 上真实对局日志），全量 729 例通过；文档同步 docs/ai-players.md 三风格与复盘用法，design/16 记录「暗杠不必等缺清干净」的不采纳理由
  - 文件：`mjpilot/replay_report.py`、`tools/replay_report.py`、`mjpilot/agents/styles.py`、`mjpilot/agents/profiles.py`、`mjpilot/agents/rule_ai.py`、`mjpilot/cli/solo.py`、`mjpilot/cli/app.py`、`mjpilot/tests/test_replay_report.py`、`docs/ai-players.md`、`design/16-电脑玩家策略规则.md`、`README.md`
  - 测试：`mjpilot/tests/test_replay_report.py`

### 修复（fixed）

- `cli/solo` `medium` 复盘模块未打进安装包导致 solo 起不来；打包清单补 replay_report.py，导入改惰性
  - build_packages.sh 的 SERVER_MODULES/CLIENT_MODULES 是显式清单，新增的 mjpilot/replay_report.py 没进包，客户端包启动即 ModuleNotFoundError（test_package.test_solo_runs 抓到）。修：两份清单都补该文件；solo 里唯一的顶层 import 收进 write_replay_report 的 try 内，缺模块时只跳过复盘不打挂游戏
  - 文件：`deploy/build_packages.sh`、`mjpilot/cli/solo.py`
  - 测试：`mjpilot/tests/test_package.py`
- `replay_report` `low` 复盘生成器对「0 巡日志」（启动自检/中途退出）给出明确提示，不产出空表
  - 129 上 latest.log 被安装自检覆盖成一份没有对局的日志，复盘生成出空表且无提示。加一条判定：rounds 为空时在开头写「没有完整对局」的警告，座位/结算表照常输出但不误导
  - 文件：`mjpilot/replay_report.py`
  - 测试：`mjpilot/tests/test_replay_report.py`

## v0.3.0 — 2026-12-15

共 1 条。

### 新增（added）

- `agents` `high` 电脑玩家档案化：12 个具名对手、两种风格模板、单机随机出战，理性型补上听口扣河/摸牌价值/对手放铳倾向
  - v0.3.0：①agents/styles.py 风格模板注册表（rational 理性型=EV 期望分 / efficiency 效率型=v0.2.x 牌效率策略原样保留），支持 register_style 扩展；②agents/profiles.py 12 人档案（id/昵称/风格/档位/个体种子/战绩），落盘 $XDG_STATE_HOME/mjpilot/ai_profiles.json，性格永不改，单机按 --seed 派生随机抽三人、名牌只显示昵称；③理性型三项模型改进：_waits_river 听口扣全量牌河、kappa_d 给摸牌机会定价（碰花一次/杠补一张）、_looseness 由对手牌河中张率与生张率估计放铳倾向（松→听牌概率下调、进攻加成）；④CLI 增 --ai-style/--ai-profiles/--ai-roster/--ai-show-style 与 --ai-level auto；⑤tools/calibrate_ev.py 200 局坐标下降标定，净分差从 -0.78 收敛到 -0.45/局；⑥docs/ai-players.md 电脑玩家说明；测试 33 例（含多轮档案对局、听口扣河、摸牌价值、放铳倾向）
  - 文件：`mjpilot/agents/styles.py`、`mjpilot/agents/profiles.py`、`mjpilot/agents/rule_ai.py`、`mjpilot/agents/base.py`、`mjpilot/cli/solo.py`、`mjpilot/cli/app.py`、`tools/calibrate_ev.py`、`docs/ai-players.md`、`design/16-电脑玩家策略规则.md`、`mjpilot/tests/test_styles.py`、`README.md`
  - 测试：`mjpilot/tests/test_styles.py`

## v0.2.3 — 2026-12-15

共 5 条。

### 新增（added）

- `agents` `high` 电脑玩家风格模板与档案：理性型（EV 期望分）与效率型（老牌效率策略）并存，单机按档案随机抽人
  - 新增 agents/styles.py（StyleSpec + 注册表 + 别名，kind=ev/rank）与 agents/profiles.py（档案落盘、个体种子、战绩回写、随机抽人）；rule_ai 增加 _decide_ev（Gain/Loss/Bold/Penalty + 效率门 + 退向听闸）与 style/ev_params 形参，默认风格保持 efficiency 以免改变既有行为；base.player_river 增加 river_rows 回退修好牌河归属；solo 从档案抽三家电脑、名牌不带风格；CLI 增 --ai-style/--ai-profiles/--ai-roster/--ai-show-style 与 --ai-level auto；新增 tools/calibrate_ev.py（200 局自对弈坐标下降，训练块 -0.62 / 留出块 -0.94 分每局）；测试 test_styles.py 28 例
  - 文件：`mjpilot/agents/styles.py`、`mjpilot/agents/profiles.py`、`mjpilot/agents/rule_ai.py`、`mjpilot/agents/base.py`、`mjpilot/cli/solo.py`、`mjpilot/cli/app.py`、`tools/calibrate_ev.py`、`mjpilot/tests/test_styles.py`
  - 测试：`mjpilot/tests/test_styles.py`

### 修复（fixed）

- `core/state` `high` 五种特效牌全是死代码：杠上开花/海底捞月/海底炮/抢杠胡/杠上炮在 600 局随机对局里触发 0 次
  - 现在分别接上：杠后补牌标记 → 杠上开花；摸到最后一张标记 → 海底捞月/海底炮；贴杠前查抢杠 → 抢杠胡（原杠不成立、不产生杠分）；开杠后打牌放炮 → kong_log 标 transfer 走杠分转移。修复后 600 局：杠上开花 13、海底捞月 8、海底炮 15、抢杠胡 8、杠上炮 38
  - 文件：`mjpilot/core/state.py`、`mjpilot/core/hu.py`
  - 测试：`mjpilot/tests/test_special_wins.py`
- `agents/rule_ai` `high` 不能复现对局：make_agent 用未播种的 random.Random()，AI 决策不可复现
  - solo 与 server 改为按「牌局种子×31+座位」派生各座位 RNG；make_agent 新增 rng 参数；同种子两次对局事件流完全一致
  - 文件：`mjpilot/agents/rule_ai.py`、`mjpilot/cli/solo.py`、`mjpilot/net/server.py`
  - 测试：`mjpilot/tests/test_special_wins.py`
- `core/hu` `medium` 加番项不出现在牌型列表里，结算屏看不到「杠上开花」「抢杠胡」
  - ADDON_FLAGS 只影响番数不进 types；新增 ADDON_ORDER 把它们追加到 r.types，并去掉 analyze_hu 里错误的「必须有 kong_add 副露」二次判定（被抢的那家本来就没有）
  - 文件：`mjpilot/core/hu.py`
  - 测试：`mjpilot/tests/test_special_wins.py`

### 构建（build）

- `deploy` 新增 tools/deploy-remote.sh：一条命令把发布存档部署到远端并自检
  - 传输→sha256 校验→停服清旧→客户端用户级+服务端 systemd 安装→版本/端口核对→用发布源码快照跑全量测试；sudo 密码走环境变量不落盘
  - 文件：`tools/deploy-remote.sh`

## v0.2.2 — 2026-12-15

共 3 条。

### 新增（added）

- `tooling` 版本管理落地：git 仓库 + 结构化 changelog + 预提交钩子 + 一键发布脚本
  - changelog.jsonl 为真源；pre-commit 强制「改代码必须记 changelog」；tools/release.py 串起校验/测试/打包/归档/MANIFEST/tag
  - 文件：`tools/changelog.py`、`tools/pre-commit`、`tools/install-hooks.sh`、`tools/release.py`、`changelog.jsonl`、`CHANGELOG.md`
  - 测试：`mjpilot/tests/test_changelog.py`

### 修复（fixed）

- `tooling` `low` 发布快照漏打包 qa/，导致 changelog 校验在快照内失败；release.py 现加自检
  - 打包改为包含 qa/，并在临时目录解包后跑一遍 changelog check；tag 已存在时提示 --force-tag 而不是静默失败
  - 文件：`tools/release.py`

### 测试（test）

- `mjpilot/tests` 新增 changelog 守门测试：schema、版本一致性、MD 与 jsonl 同步
  - 文件：`mjpilot/tests/test_changelog.py`

## v0.2.1 — 2026-12-15

共 15 条。

### 新增（added）

- `qa` QA 报告入库：单元/CLI/联网/跨机/独立复核五份 + 汇总
  - 文件：`qa/README.md`
- `tooling` 结构化变更日志：changelog.jsonl 为真源，CHANGELOG.md 由工具生成
  - 文件：`tools/changelog.py`、`changelog.jsonl`、`CHANGELOG.md`

### 修复（fixed）

- `core/state` `high` state.py 里三个方法重复定义，新逻辑被旧代码覆盖
  - _resolve_window / current_round / _take_from_river 各定义两遍
  - 文件：`mjpilot/core/state.py`
- `core/state` `high` 一炮多响重复摘牌，牌河凭空少一张
  - 第二次胡同款牌时又从牌河摘走一张旧弃牌；改为同一实体牌只摘一次
  - 文件：`mjpilot/core/state.py`
  - 测试：`mjpilot/tests/test_after_win.py`
- `agents/base` `high` AI 在真实对局里从不碰牌
  - claim_tile 只认 claim/last_discard/last/discard，内核 view 给的是 window_tile，恒返回 None；导致碰/直杠/贴杠/杠分转移全是死代码，流局率虚高到 53.5%
  - 文件：`mjpilot/agents/base.py`
  - 测试：`mjpilot/tests/test_ai_claims.py`
- `net/server` `medium` 结算后不补发快照、settle 不进房间日志
  - 客户端状态停在 playing，重连回放看不到结算
  - 文件：`mjpilot/net/server.py`
  - 测试：`mjpilot/tests/test_liuju.py`
- `core/state` `medium` Game.settle() 返回的 delta 缺零分座位、终局 phase 仍是 playing
  - 现在四家齐全（零分记 0）并把 phase 置为 settled
  - 文件：`mjpilot/core/state.py`
- `net/server` `low` 非流局也填充 callers/no_call
  - 只在该局真流局时给，并附带 liuju 字段
  - 文件：`mjpilot/net/server.py`
- `cli/app` `medium` 全局选项放在子命令之后报 unrecognized arguments
  - `mjpilot solo --no-clear` 直接失败；改为父子解析器共用同一套定义并用 SUPPRESS 默认值
  - 文件：`mjpilot/cli/app.py`
  - 测试：`mjpilot/tests/test_package.py`
- `cli/app` `medium` 服务端精简包无子命令 / --diag 抛 ModuleNotFoundError
  - 精简包里没有 solo，改为给可读提示并返回 2
  - 文件：`mjpilot/cli/app.py`
- `cli/app` `low` 横幅硬编码 mjpilot 0.1
  - 改为读 __version__
  - 文件：`mjpilot/cli/app.py`
- `cli/solo` `low` latest.log 首行为空
  - 文件头去掉前导换行
  - 文件：`mjpilot/cli/solo.py`
- `net/client` `low` 拒连抛裸 OSError
  - 包装成 Err(E_CONNECT, …)
  - 文件：`mjpilot/net/client.py`
- `net/server` `low` 队列已满文案硬编码 20 房
  - 改用实际 max_rooms
  - 文件：`mjpilot/net/server.py`
- `build` `blocker` dist/SHA256SUMS 未随版本更新，sha256sum -c 全部失败
  - 打包脚本现在自动生成校验文件
  - 文件：`deploy/build_packages.sh`

## v0.2.0 — 2026-12-14

共 24 条。

### 新增（added）

- `cli/log` 默认写日志：`--log` / `--auto-log` / `--no-log`，同目录恒有 `latest.log`
  - 文件名带时间戳与 PID；开屏与结算各提示一次路径
  - 文件：`mjpilot/cli/app.py`、`mjpilot/cli/solo.py`
- `cli/color` 跨平台彩色：条绿/筒青/万红，缺门压暗，碰杠胡标记亮黄
  - 非 tty、NO_COLOR、TERM=dumb、--no-color、Windows VT 打不开时自动降级
  - 文件：`mjpilot/cli/color.py`、`mjpilot/cli/render.py`、`mjpilot/cli/width.py`
- `core/hu` `decompose()` 按算番结构把手牌拆成面子/对子/搭子，结算屏据此成搭排列
  - 文件：`mjpilot/core/hu.py`
- `core/state` 流局结算：`is_liuju()/pigs()/max_theory_fan()/check_call()`，先查花猪再查叫
  - 文件：`mjpilot/core/state.py`、`mjpilot/core/score.py`
- `core/state` 天胡 / 地胡判定，各 3 番
  - 文件：`mjpilot/core/state.py`
- `qa` 界面一致性审计：把「提示里的键必须真能执行」写成断言
  - 文件：`mjpilot/tests/test_ui_audit.py`
- `deploy` 服务端支持用户级 systemd（`MJPILOT_UNIT_DIR` + `MJPILOT_SYSTEMCTL`）
  - 文件：`deploy/server-install.sh`

### 变更（changed）

- `cli/render` `medium` 巡行保留被打断的牌并标注 [碰→东]/[杠→北]/[胡→南]
  - 扁平牌河只列场上还剩的牌，巡行是叙事，否则碰杠胡之后读不懂
  - 文件：`mjpilot/core/state.py`、`mjpilot/cli/render.py`
  - 测试：`mjpilot/tests/test_ui_v7.py`
- `cli/render` `medium` 紧凑手牌改为「牌序行 + 牌面行」，列宽 3 对齐
  - 文件：`mjpilot/cli/render.py`
  - 测试：`mjpilot/tests/test_ui_v8.py`

### 修复（fixed）

- `cli/input` `high` `k` 键恒报「当前不能杠」
  - 按键映射成抽象名 kong，引擎产出 kong_direct/kong_an/kong_add，永远匹配不上
  - 文件：`mjpilot/cli/input.py`
  - 测试：`mjpilot/tests/test_ui_v9.py`
- `core/state` `high` 碰完还能挂一个「胡」
  - 自摸判定没检查「是不是刚摸牌」，碰完手牌凑巧成胡型就误判
  - 文件：`mjpilot/core/state.py`
  - 测试：`mjpilot/tests/test_ui_v7.py`
- `cli/settle` `high` 结算明细漏自摸付款方
  - 从结算后的 won 标记反推，此时所有人都已胡；改为内核在胡牌瞬间记账
  - 文件：`mjpilot/core/state.py`、`mjpilot/cli/solo.py`
  - 测试：`mjpilot/tests/test_ui_v6.py`
- `cli/render` `medium` 碰被显示成杠
  - build_view 重建副露时丢了 kind 字段
  - 文件：`mjpilot/cli/solo.py`、`mjpilot/cli/online.py`
  - 测试：`mjpilot/tests/test_ui_v11.py`
- `cli/render` `low` 结算牌面没有颜色
  - 结算板用了无色的 tile_txt
  - 文件：`mjpilot/cli/render.py`
  - 测试：`mjpilot/tests/test_ui_v11.py`
- `cli/solo` `high` 一胡没开、一杠没有的纯流局不结算
  - `if win_log or kong_log` 挡住了 settle()，四家全 +0
  - 文件：`mjpilot/cli/solo.py`
  - 测试：`mjpilot/tests/test_liuju.py`
- `cli/render` `low` 一炮多响只记一个赢家
  - 巡行标记改为 [胡→东/南]
  - 文件：`mjpilot/core/state.py`、`mjpilot/cli/render.py`
  - 测试：`mjpilot/tests/test_after_win.py`
- `cli/render` `medium` 窄终端边框错位
  - pad() 只补宽不截断；统一走 row() 并设 MIN_WIDTH=46
  - 文件：`mjpilot/cli/render.py`
  - 测试：`mjpilot/tests/test_ui_audit.py`
- `cli/replay` `low` replay 提示用不存在的 --list
  - 改为直接列出最近对局
  - 文件：`mjpilot/cli/replay.py`、`mjpilot/store/db.py`
- `cli/app` `low` --rules 文件不存在时抛 Python 栈
  - 转成一行 [错误] 提示
  - 文件：`mjpilot/cli/app.py`
- `deploy` `high` 服务端包缺 cli/tty.py，服务起不来
  - 打包清单没跟上新 import
  - 文件：`deploy/build_packages.sh`
  - 测试：`mjpilot/tests/test_package.py`
- `deploy` `high` 安装后服务读不到代码
  - 打包保留 0600，root cp -r 又保留，服务账号 Permission denied
  - 文件：`deploy/server-install.sh`、`deploy/client-install.sh`
- `deploy` `medium` mjpilot-ctl 误判「未注册」
  - pipefail + grep -q 提前退出触发 SIGPIPE
  - 文件：`deploy/build_packages.sh`
  - 测试：`mjpilot/tests/test_package.py`
- `deploy` `medium` 用户级 systemd 216/GROUP
  - 用户单元不接受 User=/Group= 与沙箱项，WantedBy 要 default.target
  - 文件：`deploy/server-install.sh`

### 移除（removed）

- `cli` `low` 删除「V 展开牌河」：牌河改为全量自动换行
  - 文件：`mjpilot/cli/solo.py`、`mjpilot/cli/render.py`

## v0.1.0 — 2026-12-13

共 4 条。

### 新增（added）

- `core` 按 rules_v7 实现内核：108 张、血战到底、定缺、番封顶 3、花猪 8、查叫、一炮多响、抢杠（仅贴杠）
  - 文件：`mjpilot/core/state.py`、`mjpilot/core/hu.py`、`mjpilot/core/score.py`
- `net` NDJSON 联网协议与服务端/客户端
  - 文件：`mjpilot/net/server.py`、`mjpilot/net/client.py`
- `store` sqlite 存档与 JSONL 导出
  - 文件：`mjpilot/store/db.py`
- `deploy` Docker / systemd / Windows 三种部署形态
  - 文件：`deploy/build_packages.sh`
