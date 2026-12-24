# mjpilot

> 当前版本 **v0.7.0**（Android 构建 `0.7.0-android.1`；iOS 构建 `0.7.0-ios.2`；`v0.6.2` 已封板）。历史版本存档见 [releases/](releases/RELEASES.md)，变更见 [CHANGELOG.md](CHANGELOG.md)。

命令行四川麻将（血战到底），单机对 AI，也支持联网对局。规则口径见 `rules_v7.md`，设计与接口见 `design/`。

## 状态

| 模块 | 状态 |
|---|---|
| 牌编码 `core/tiles.py` | 完成，27 用例 |
| 胡牌/番 `core/hu.py` | 完成，60 用例 |
| 结算 `core/score.py` | 完成，57 用例 |
| 对局状态机 `core/state.py` | 完成，24 用例 |
| AI 三档 `agents/` | 完成，59 用例 |
| AI 风格模板 + 电脑档案 `agents/styles.py` `agents/profiles.py` | 完成，33 用例（`test_styles.py`） |
| 电脑玩家说明 `docs/ai-players.md` | 完成（12 人档案、三种风格、选人、自动复盘与自测） |
| 每局自动复盘 `replay_report.py` | 完成，20 用例（`test_replay_report.py`） |
| 联网 `net/` | 完成，60 用例（协议 + 服务端 + 客户端） |
| 存储 `store/db.py` | 完成，20 用例 |
| CLI 渲染/输入/屏读 | 完成，13 用例 |
| 回放 `cli/replay.py` | 完成 |
| 验收套件 `tests/test_acceptance.py` | 完成（13 例，覆盖 A1–A5） |
| 界面一致性审计 `tests/test_ui_audit.py` | 完成（提示里的每个键都断言可执行） |
| 安装包自检 `tests/test_package.py` | 完成（解包 import/启动/清单/安装脚本约定） |
| v7 第 1–3 章规则用例 `test_v7_ch1/2/3.py` | 完成（80 例，逐小节对齐 rules_v7） |
| QA 报告 `qa/` | 完成（v0.2.1 全量回归，13 条缺陷已修） |
| 响应窗口超时 | 完成（服务端 8s 自动过） |
| 多真人联网 | 完成（2 真人 + 2 电脑实测） |
| 联网补齐座位 + 托管 AI | 完成（`--fill-ai`） |
| 终局结算广播 / 再来一局 | 完成 |
| 部署 `deploy/`（Docker + install.sh） | 完成 |
| 安卓客户端 `android/` | 完成（自绘牌桌 / Chaquopy Python 内核 / 单机+联网对战+持续游戏，见 [android/README.md](android/README.md)） |
| iOS 客户端 `ios/` | 完成（SwiftUI + CPython 3.12 嵌入 / 单机完整流程 / 断点恢复 / 越狱侧载包（越狱包未实机验证），见 [ios/README.md](ios/README.md)；发布说明 [RELEASE-NOTES-0.7.0-ios.2.md](RELEASE-NOTES-0.7.0-ios.2.md)） |

Python 侧合计 838 个测试（当前构建环境），`python3 -m unittest discover -s mjpilot/tests -t .`。完整验收见 [docs/acceptance-report.md](docs/acceptance-report.md)。

## 快速开始

```bash
python3 -m mjpilot solo                 # 单机：本地开房，三家电脑托管（从档案池随机抽人）
python3 -m mjpilot --ai-roster solo     # 只看电脑档案池（昵称/风格/档位/战绩）
python3 -m mjpilot --log /tmp/g.log solo      # 打完后自动生成 /tmp/g-复盘.md
python3 tools/replay_report.py --help         # 单独对任意历史日志生成复盘
python3 -m mjpilot --ai-style rational solo   # 指定全场风格（rational 理性型 / efficiency 效率型）
python3 -m mjpilot --ai-level hard solo       # 临场覆盖档位（风格仍跟档案走）
python3 -m mjpilot --seed 42 solo       # 固定种子，可复盘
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

# 客户端
python3 -m mjpilot join --host 192.168.110.129 --port 9700 --nick 老李
python3 -m mjpilot replay <game_id>        # 回放落库的对局
```

## 键位

- `1`-`14`：打第 n 张牌
- `t` / `g` / `w`：定缺 条 / 筒 / 万
- `p` 碰、`k` 杠（自动识别是打杠/暗杠/贴杠）、`h` 胡、空格 过
- 对局中 `q` 退出（牌河全量显示，无需展开）
- 手牌紧凑模式为「牌序一行 + 牌面一行」，列宽 3、左右对齐；颜色：条绿/筒青/万红，缺门压暗
- 颜色需 tty；Windows 依赖 VT 打开，失败自动降级为无色
- 结算界面 `d` 在简要/明细之间切换，`q` 退出

## 电脑玩家（风格与档案）

电脑玩家有两层属性，**正交**：档位管「算得多细」，风格管「往哪边偏」。

- 风格模板（`agents/styles.py`，可注册新增）：
  - `rational` **理性型**：按本局期望分打分，少输多赢（`score = w_g·收益 − w_l·损失`）；
  - `efficiency` **效率型**：牌效率贪心（v0.2.x 的老策略，原样保留，同时是回归基线）。
- 档案（`agents/profiles.py`）：每台电脑 = 模板 + 档位 + 个体种子 + 战绩，落在
  `$XDG_STATE_HOME/mjpilot/ai_profiles.json`（Windows `%LOCALAPPDATA%\mjpilot\`），
  **性格永不改**；单机开局从这里随机抽 3 个当对手，同 `--seed` 同对手。
- 名牌只显示昵称，风格不露；要看风格用 `--ai-show-style`，或查日志 `[AI] 座位 N 档案 pXX`。
- 玩法/档案/加新风格的完整说明见 [docs/ai-players.md](docs/ai-players.md)；
  口径与取舍见 [design/16-电脑玩家策略规则.md](design/16-电脑玩家策略规则.md)；
  EV 常数用 `python3 tools/calibrate_ev.py --games 200` 标定。

## 规则要点（v7）

- 108 张，条筒万各 1-9 各 4 张，无字牌。
- 庄家 14 张、其余 13 张起手；定缺后缺门牌不可碰杠、不可参与胡牌。
- 张数公式：手牌 + 副露 = `14 + 杠数`；等待摸牌时少 1。
- 番：平胡 0、大对子 1、清一色 2、清大对 3、七对 2、龙七对 3、十八罗汉 3；根每根 +1；封顶 3 番。
- 胡牌分 `2^min(番,3) + 自摸1`；杠分 暗杠 2/家、贴杠 1/家、打杠 2/点杠者。
- 流局：花猪 8 分赔每个非花猪，查叫按理论最大番封顶赔付。

## 已实测环境

- Linux + Python 3.12.3（开发机）
- Linux + Python 3.10.12（`192.168.110.129`，全量测试 + 跨机对局通过）

## Windows

```bat
:: 免安装
mjpilot.bat solo
mjpilot.bat join --host 192.168.110.129 --port 9700 --nick 老李

:: 安装（装到 %LOCALAPPDATA%\mjpilot，加 PATH，建快捷方式）
win\install.bat
```

启动器会 `chcp 65001` 并设 `PYTHONUTF8=1`；程序入口还会调 `SetConsoleMode` 打开 ANSI VT
（见 [cli/tty.py](mjpilot/cli/tty.py)）。`mjpilot --diag solo` 可打印编码/尺寸/VT 能力。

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
[日志] /home/life/.local/state/mjpilot/logs/mjpilot-20261214-090725-34247.log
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

## 版本管理与变更日志

改动必须留痕，且留痕要机器可读。

- **真源**：`changelog.jsonl`，一行一条 JSON，字段固定
  `{ts, version, kind, area, severity, summary, detail, files[], tests[], breaking}`。
- **人读版**：`CHANGELOG.md` 由 `tools/changelog.py render` 生成，**不要手改**。
- **记录一条**：

  ```bash
  python3 tools/changelog.py add --kind fix --area core/state --severity high \
      --summary "一炮多响重复摘牌" --detail "…" \
      --files mjpilot/core/state.py --tests mjpilot/tests/test_after_win.py
  ```

- **校验**：`python3 tools/changelog.py check` 检查 schema、版本号与 `__version__` 是否一致、
  条目里引用的文件是否真的存在。这条断言已进测试套件（`test_changelog.py`）。
- **查询**：`show <版本>` / `since <版本>`，输出 JSON 行，方便脚本消费。
- **发布**：

  ```bash
  python3 tools/release.py --bump patch --commit   # 校验 → 测试 → 打包 → 归档 → MANIFEST → commit+tag
  ```

- **预提交钩子**：`bash tools/install-hooks.sh`（clone 后跑一次）。规则是
  「改了 `mjpilot/**/*.py` 就必须动 `changelog.jsonl`」，否则提交被拒；
  同时会检查 `CHANGELOG.md` 与 jsonl 是否同步。

### 版本号规则

`0.x.y` 阶段：修缺陷升 `patch`，加功能升 `minor`。每次打 tag 都要有对应的
`releases/vX.Y.Z/`（四件套 + MANIFEST + SHA256SUMS）。

Android 客户端在项目版本后追加独立构建号；`v0.6.2` 的最终封板构建为
`0.6.2-android.18`，归档在 `releases/v0.6.2-android.18/`（含 APK、源码快照、
Python 三包与牌面素材包）。基础 Python/CLI 版本 `v0.6.2` 的历史归档保留在
`releases/v0.6.2/`，不覆盖。封板标签：`v0.6.2-android.18`。
`v0.7.0` 是 Android/CLI 可靠性版本：时钟/RNG/档案 I/O 边界、移动 bridge 契约、
53 条跨平台向量与 1000 局随机不变量；归档在 `releases/v0.7.0/`，标签 `v0.7.0`。
iOS 0.7.0-ios.2 已发布（SwiftUI + CPython 3.12 嵌入单机版；归档在
`releases/v0.7.0-ios.2/`，标签 `v0.7.0-ios.2`；见 [ios/README.md](ios/README.md)）。
鸿蒙运行时验证另行推进。

`v0.1.0` / `v0.2.0` 的源码早于 git 仓库建立，只能从 `releases/` 里的存档追溯；
`v0.2.1` 起历史由 git tag 记录。

## 规则参数

`mjpilot/rules.yaml` 覆盖默认口径，命令行 `--rules` 指定：

```bash
python3 -m mjpilot --rules my-rules.yaml solo
```

可调项：`cap_fan`、`pig_points`、`multi_ron`、`check_call`、`rob_kong`、
`kong_add`/`kong_an`/`kong_direct`、`selfdraw_bonus`、`exchange_three`。

## 目录

```
mjpilot/
├── core/     tiles / hu / score / state / rules / errors
├── agents/   base + rule_ai（三档）+ styles（风格模板）+ profiles（电脑档案）
├── cli/      app / solo / render / input / screen_reader
├── net/      proto / server / client
├── store/    db（sqlite，事件权威）
├── tests/    unittest，330 例
└── rules.yaml
```

## 测试

```bash
python3 -m mjpilot.tests.run_all
python3 -m unittest mjpilot.tests.test_state -v
```

## 安装包

`dist/` 下有两个独立包（Python 3.10+，无第三方依赖）：

| 包 | 内容 | 安装 |
|---|---|---|
| `mjpilot-server-0.2.0.tar.gz` | core / net / agents + `mjpilot-serve` + systemd 单元 | `sudo bash install.sh` |
| `mjpilot-client-0.2.0.tar.gz` | core / net / agents / cli / store + `mjpilot` | `bash install.sh` |
| `mjpilot-client-0.2.0-win.zip` | 同上 + `mjpilot.bat` / `mjpilot.ps1` / `install.bat` | 双击 `install.bat` 或直接跑 `mjpilot.bat` |

重新打包：`bash deploy/build_packages.sh`

## 部署

```bash
# 本机 CLI
bash deploy/install.sh cli

# 服务器（注册 systemd 服务）
sudo bash deploy/install.sh server

# Docker
docker compose -f deploy/docker-compose.yml up -d
```

## 验收

```bash
python3 -m unittest mjpilot.tests.test_acceptance -v
```

| 组 | 覆盖 |
|---|---|
| A1 规则内核 | 20 局自对弈分数守恒、同种子可复现、张数公式、血战上限三家 |
| A2 单机 CLI | 120 列每行等宽、屏读一行式、定缺/打牌输入 |
| A3 联网 | 一人 + 三电脑打完并结算、四客户端推进 40+ 合法动作 |
| A4 持久化 | 落库/回放/导出 JSONL/按保留期清理 |
| A5 打包 | Dockerfile、compose、install.sh、CLI 参数 |
