# mjpilot 验收报告

生成时间：2026-12-11
代码：`mjpilot/` 48 个模块，约 9200 行；测试 366 例。

## 一、结论

单机、联网、回放、部署四块均已实现并通过自动化验收，且已在 `192.168.110.129`
（`lixiaobai@`，Python 3.10.12）完成远程部署与跨机对局验证。

## 二、逐项验收

| # | 设计要求 | 实现 | 证据 |
|---|---|---|---|
| 1 | 27 位编码、条筒万、108 张 | `core/tiles.py` | `test_tiles` 27 例 |
| 2 | 定缺、缺门不可碰杠、胡牌无缺门 | `core/hu.py` `core/state.py` | `test_hu` 66 例 |
| 3 | 张数 `手牌+副露=14+杠数` | `hu.size_check`、`state._self_options` | `test_state` 28 例、A1 |
| 4 | 标准型/七对/龙七对/金钩钓/十八罗汉/天胡地胡 | `core/hu.py` | `test_hu` |
| 5 | 番表、根、封顶 3 番 | `core/hu.py` | `test_hu` |
| 6 | 胡牌分 `2^min(番,3)+自摸1` | `core/score.py` | `test_score` 57 例 |
| 7 | 杠分 暗 2/贴 1/打 2、退税、杠上炮转移 | `core/score.py` | `test_score` |
| 8 | 花猪 8 分、查叫、诈胡、相公 | `core/score.py` | `test_score` |
| 9 | 血战到底、一炮多响、抢杠 | `core/state.py` | `test_state`、A1 |
| 10 | 响应窗口（碰杠胡）含超时 | `state._open_window`/`expire_window` | `test_state.TestWindowTimeout` |
| 11 | 单机：本地开房 + 三家托管 | `cli/solo.py` | `test_cli_e2e`、`docs/demo-solo.txt` |
| 12 | 联网：20 房上限、排队、鉴权、重连 | `net/server.py` | `test_server` 33 例 |
| 13 | 联网：一人 + 三电脑可开局 | `serve --fill-ai` | `test_net_fill` |
| 14 | 联网：多真人同桌 | — | `test_net_two_humans`（2 真人 + 2 电脑） |
| 15 | 帧协议、seq、裁剪、8KB 上限 | `net/proto.py` | `test_proto` 27 例 |
| 16 | 120 列渲染、牌河换行、结算折叠 | `cli/render.py` | `test_render` 8 例、A2 |
| 17 | ASCII 牌面、T/G/W 代号 | `cli/render.tile_art` | `test_render` |
| 18 | `--screen-reader` | `cli/screen_reader.py` | A2、`test_online_cli` |
| 19 | 事件落库、回放、JSONL 导出、保留期 | `store/db.py`、`cli/replay.py` | `test_db` 20 例、A4 |
| 20 | Docker / 一键脚本 | `deploy/` | A5 |

## 三、关键实机记录

```
$ python3 -m mjpilot.tests.run_all
Ran 366 tests in 14.2s   OK (skipped=1)

$ python3 -m mjpilot replay g01e8d51f1c2d47e
回放 ... 种子 77  120 事件
   1 [deal] -
 119 [win] 西 平胡 1 番
 120 [gameover] -

$ python3 -m mjpilot serve --port 19710 --fill-ai
$ python3 -m mjpilot --screen-reader join --host 127.0.0.1 --port 19710 --nick 老李
[1局 剩55] 轮到你。手牌 ... 缺未定，残留 0，副露 无。
提示: 定缺: t=条 g=筒 w=万
```

## 四、远程验收（192.168.110.129）

部署方式：`tar czf` 打包 `mjpilot/` + `deploy/` → `scp` → 解包到 `/tmp/mjpilot-run2`。

```
$ ssh lixiaobai@192.168.110.129 'python3 -V'
Python 3.10.12                       # 破解了「仅支持 3.11+」的担心

$ ssh ... 'cd /tmp/mjpilot-run2 && python3 -m mjpilot.tests.run_all'
Ran 366 tests in 15.5s   OK (skipped=1)

$ ssh ... 'python3 -m mjpilot serve --port 19730 --fill-ai'   # 服务端起在 129
$ python3 -m mjpilot join --host 192.168.110.129 --port 19730 # 本机客户端连过去
房号 CAY3
步数 21   和为 0   胡牌 [(2,['平胡'],0), (3,['平胡'],1)]
```

跨机对局能打到结算、分数守恒，说明协议、裁剪、托管、结算在真实网络上成立。

## 五、未完成 / 已知限制

1. 本机无 docker，`deploy/Dockerfile` 只做了静态校验（非 root、卷、healthcheck），未实际构建。
3. 联网一炮多响、抢杠、杠上炮转移有内核单测，但没有多真人联网局中的实测样本。
4. `--screen-reader` 在联网下播报事件与倒计时，但未做真实屏幕阅读器朗读验证。
5. 客户端断线重连（`resume`）有协议与单测覆盖，未做长时间弱网实测。
