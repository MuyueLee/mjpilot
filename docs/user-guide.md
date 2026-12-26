# 使用指南（CLI）

> 面向使用者的 CLI / 规则 / 电脑玩家 / 联网说明。仓库总览见 [README](../README.md)，开发与测试见 [development.md](development.md)，设计文档见 [design/README](../design/README.md)。

## 快速开始

```bash
python3 -m mjpilot solo                 # 单机：本地开房，三家电脑托管（从档案池随机抽人）
python3 -m mjpilot --ai-roster solo     # 只看电脑档案池（昵称/风格/档位/战绩）
python3 -m mjpilot --log /tmp/g.log solo      # 打完后自动生成 /tmp/g-复盘.md
python3 tools/replay_report.py --help         # 单独对任意历史日志生成复盘
python3 -m mjpilot --ai-style rational solo   # 指定全场风格（rational 理性型 / efficiency 效率型）
python3 -m mjpilot --ai-level hard solo       # 临场覆盖档位（风格仍跟档案走）
python3 -m mjpilot --seed 42 solo       # 固定种子，可复盘
python3 -m mjpilot --allow-pinghu solo  # 允许平胡（默认关闭；关闭时须有番牌型）
python3 -m mjpilot --screen-reader solo # 屏读模式
python3 -m mjpilot --log game.log solo  # 整局写日志到指定文件
python3 -m mjpilot --auto-log= solo     # 指定日志目录（默认就写，见下）
python3 -m mjpilot --no-log solo        # 关掉日志
python3 -m mjpilot --no-clear solo      # 不清屏，保留滚动
python3 -m mjpilot --no-color solo      # 关掉颜色（NO_COLOR=1 同理）
```

联网：

```bash
# 服务端（--fill-ai：空位由电脑补齐，一个人也能开局）
python3 -m mjpilot serve --host 0.0.0.0 --port 9700 --fill-ai

# 本地明文客户端（显式 --plain）
python3 -m mjpilot join --host <SERVER_IP> --port 9700 --plain --nick 老李

# 公网节点（TLS + APP 内置挑战应答认证，默认）
python3 -m mjpilot join --host 47.242.65.141 --port 19872 --nick 老李
python3 -m mjpilot replay <game_id>        # 回放落库的对局
```

服务端启用 TLS 与 APP 认证：

```bash
MJPILOT_APP_SECRET_FILE=/etc/mjpilot/app_secret \
python3 -m mjpilot serve --host 0.0.0.0 --port 19872 --fill-ai \
  --tls-cert /etc/mjpilot/tls/server.crt --tls-key /etc/mjpilot/tls/server.key \
  --app-secret-file "$MJPILOT_APP_SECRET_FILE"
```

公网服务端使用 systemd `EnvironmentFile` 提供 `MJPILOT_APP_SECRET`、`MJPILOT_TLS_CERT`、`MJPILOT_TLS_KEY`；客户端固定内置 CA 证书（`mjpilot/app_auth.py`），用内置共享密钥对服务端 nonce 做 HMAC-SHA256 应答。

## 键位

- `1`-`14`：打第 n 张牌
- `t` / `g` / `w`：定缺 条 / 筒 / 万
- `p` 碰、`k` 杠（自动识别是打杠/暗杠/贴杠）、`h` 胡、空格 过
- 对局中 `q` 退出（牌河全量显示，无需展开）
- 手牌紧凑模式为「牌序一行 + 牌面一行」，列宽 3、左右对齐；颜色：条绿/筒青/万红，缺门压暗
- 颜色需 tty；Windows 依赖 VT 打开，失败自动降级为无色
- 结算界面 `d` 在简要/明细之间切换，`q` 退出

## 单机对手设置

Android 和 iOS 在首页点「对手设置」，分别填写右手（南）、对家（西）、左手（北）的名字并选择头像，点「保存」。名字最多 4 字，留空沿用随机档案名。选「默认」可恢复剪影，点「恢复默认」后再保存可清空三家设置。

Windows 在项目根目录执行 `.\.venv\Scripts\python.exe -m mjpilot solo --edit-opponents`，其他系统执行 `python3 -m mjpilot solo --edit-opponents`。按照提示输入名字和头像编号，回车保留，名字输入 `-` 恢复随机，头像输入 `0` 恢复默认。终端需支持表情符号。以后直接运行 `solo` 即可沿用。

每台设备单独保存，设置文件为电脑档案目录下的 `opponents.json`。新开桌生效，续局和读档保留原桌设置。名字和头像只跟座位绑定，不影响 AI 策略、档案战绩或联网玩家。自定义名字会出现在本地对局记录中。

## 电脑玩家（风格与档案）

电脑玩家有两层属性，**正交**：档位管「算得多细」，风格管「往哪边偏」。

- 风格模板（`agents/styles.py`，可注册新增）：
  - `rational` **理性型**：按本局期望分打分，少输多赢（`score = w_g·收益 − w_l·损失`）；
  - `efficiency` **效率型**：牌效率贪心（v0.2.x 的老策略，原样保留，同时是回归基线）。
- 档案（`agents/profiles.py`）：每台电脑 = 模板 + 档位 + 个体种子 + 战绩，落在
  `$XDG_STATE_HOME/mjpilot/ai_profiles.json`（Windows `%LOCALAPPDATA%\mjpilot\`），
  **性格永不改**；单机开局从这里随机抽 3 个当对手，同 `--seed` 同对手。
- 名牌只显示昵称，风格不露；要看风格用 `--ai-show-style`，或查日志 `[AI] 座位 N 档案 pXX`。
- 玩法/档案/加新风格的完整说明见 [ai-players.md](ai-players.md)；
  口径与取舍见 [design/16-电脑玩家策略规则.md](../design/16-电脑玩家策略规则.md)；
  EV 常数用 `python3 tools/calibrate_ev.py --games 200` 标定。

## 规则要点（v7）

- 108 张，条筒万各 1-9 各 4 张，无字牌。
- 庄家 14 张、其余 13 张起手；定缺后缺门牌不可碰杠、不可参与胡牌。
- 张数公式：手牌 + 副露 = `14 + 杠数`；等待摸牌时少 1。
- 番：平胡 0（由 `--allow-pinghu` / 规则文件 / 客户端开关启用，默认关闭）、大对子 1、清一色 2、清大对 3、七对 2、龙七对 3、十八罗汉 3；根每根 +1；封顶 3 番。
- 胡牌分 `2^min(番,3) + 自摸1`；杠分 暗杠 2/家、贴杠 1/家、打杠 2/点杠者。
- 流局：花猪 8 分赔每个非花猪，查叫按理论最大番封顶赔付。

## 已实测环境

- Linux + Python 3.12.3（开发机）
- Linux + Python 3.10.12（`<SERVER_IP>`，全量测试 + 跨机对局通过）

## Windows

```bat
:: 免安装
mjpilot.bat solo
mjpilot.bat join --host <SERVER_IP> --port 9700 --nick 老李

:: 安装（装到 %LOCALAPPDATA%\mjpilot，加 PATH，建快捷方式）
win\install.bat
```

启动器会 `chcp 65001` 并设 `PYTHONUTF8=1`；程序入口还会调 `SetConsoleMode` 打开 ANSI VT
（见 [cli/tty.py](../mjpilot/cli/tty.py)）。`mjpilot --diag solo` 可打印编码/尺寸/VT 能力。

### 每巡怎么读

牌面下方两行：

```
| 牌河（按打出顺序；已被碰/杠/胡的牌不在此列）
| 9W 2T 2W 8W 7T 7W 4W 4T 6T 8W
| 第3巡 : 东5T 南1G[碰→东] 西5W 北1T[胡→西]
```

- 上面一行是**场上还剩的牌**，被碰/杠/胡拿走的不在这里。
- 下面一行是**本巡叙事**，被打断的那张保留并标 `[碰→东]`/`[杠→北]`/`[胡→南]`，箭头指向取走这张牌的人。
- 碰家在同巡要补打一张，所以同一巡里会出现同一家两次；胡家也一样，由胡家下家接着行牌。

### 日志

默认就写日志，不需要任何参数：`mjpilot-YYYYmmdd-HHMMSS-PID.log`，开局长这样

```
[日志] $XDG_STATE_HOME/mjpilot/logs/mjpilot-20261214-090725-34247.log
```

- `--log FILE` 指定文件；`--auto-log DIR` 指定目录；`--no-log` 关闭。
- 同一目录里始终有一份 `latest.log`，就是最近一局——找不到带时间戳的文件就看它。
- 目录：Linux `$XDG_STATE_HOME/mjpilot/logs`（缺省 `~/.local/state/...`），Windows `%LOCALAPPDATA%\mjpilot\logs`。
- `serve` 不写本地日志（交给 systemd/journald）。

### 特殊牌局

- **定天缺**：定缺阶段可以指定手里一张都没有的花色，缺门残留即 0，不影响后续胡牌。
- **天胡**：庄家起手 14 张成胡，3 番。判定要求全桌未出牌、未碰杠。
- **地胡**：闲家第一次摸牌即胡，3 番。同样要求全桌未碰杠、河里至多 1 张。
- **多牌型取最大番**：一副牌同时满足多种牌型时（如清一色兼碰碰胡），按牌型底番取最高者，
  再叠加根与加番；七对系与十八罗汉不吃根（v7 §3.3）。

### 有人胡之后

已胡者停手，其余玩家照常行牌，**出牌记录一条不少**：牌河与巡行都继续追加，
联网快照不裁剪，存档与日志保留全部事件。一炮多响时巡行写 `[胡→东/南]`。

### 流局结算

牌墙摸完且不足三家胡即流局，按 **先查花猪、再查叫** 结算（v7 §3.7）：

- **只要本局真的结束就结算**，不看有没有人胡——纯查叫的流局同样要算。
- 花猪：手里还留着定缺花色，赔给每个**非花猪**玩家 `pig_points`（默认 8），花猪之间不互赔。
- 查叫：听牌者记录理论最大番；无叫者按各听牌者的 `2^番`（封顶 3 番）逐家赔付，
  明细会写成「东 无叫 ← 赔 南 4 分（2番）、西 1 分（0番）、北 1 分（0番）」。
- 花猪与无叫者的杠分按规则退回。
- 结算牌面的「说明」列会标 `花猪（残留 N）`、`未胡·无叫`、`未胡·听N番`，明细里逐条列出赔付关系。


## 规则参数

`mjpilot/rules.yaml` 覆盖默认口径，命令行 `--rules` 指定：

```bash
python3 -m mjpilot --rules my-rules.yaml solo
```

`allow_pinghu: false` 为默认值；设为 `true` 或传 `--allow-pinghu` 后，平胡牌型才可胡。房间/联网对局使用建房时传入的同名开关。

可调项：`cap_fan`、`pig_points`、`multi_ron`、`check_call`、`rob_kong`、
`kong_add`/`kong_an`/`kong_direct`、`selfdraw_bonus`、`exchange_three`、`allow_pinghu`。
