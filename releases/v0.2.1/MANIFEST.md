# mjpilot v0.2.1 — 阶段版本存档

- 版本：**0.2.1**（QA 全量回归后的修复版）
- 打标时间：2026-12-15 02:33:56 UTC
- 构建机：Linux 6.8.0-155-generic · Python 3.12.3
- 运行依赖：**仅 Python 3.10+ 标准库**，无第三方包
- 测试：`python3 -m mjpilot.tests.run_all` → **645 例通过，skip 1**

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `mjpilot-0.2.1-src.tar.gz` | 205K | `69df251efcaca960fba09e20eadfc593e63f39c7173cf388e90c3d1f4a2b24e4` |
| `mjpilot-client-0.2.1-win.zip` | 92K | `3a314de5802790c459ac2be3f8d9de41d7d19e8b4b87377f744504c1540fc697` |
| `mjpilot-client-0.2.1.tar.gz` | 74K | `cce48b2870adaa4191f36a2bc3019173aff8d00f56ab17c941d005ae02373a06` |
| `mjpilot-server-0.2.1.tar.gz` | 55K | `61b42a407089e559a48d307b43c6170935860765001c1d29a72aedec096ef57a` |

## 相对 v0.2.0 的修复

- `state.py` 三个方法重复定义（`_resolve_window` / `current_round` / `_take_from_river`），后一份覆盖新逻辑
- 一炮多响重复摘牌：第二次胡同款牌会从牌河再摘走一张旧弃牌
- 结算后不补发快照、settle 不进房间日志（客户端停在 playing、重放无结算）
- `settle.delta` 缺零分座位；非流局也填充查叫字段
- 全局选项放在子命令之后被拒（`mjpilot solo --no-clear`）
- 服务端精简包无子命令 / `--diag` 抛 `ModuleNotFoundError`
- 横幅硬编码 `0.1`；`latest.log` 首行为空；拒连抛裸 `OSError`；队列文案硬编码 20 房
- `dist/SHA256SUMS` 未随版本更新，打包脚本现自动生成

## QA 结论

| 项目 | 结果 |
|---|---|
| 单元测试 | 645 通过 / skip 1 |
| 历史 16 项缺陷回归 | 16/16 |
| 300 局混合 AI 压测 | 零和、张数守恒、牌河守恒全通过 |
| 安装包自检 | 三包内容与清单一致，SHA256SUMS 校验通过 |
| 联网对局 | 单人+AI、双人+AI、5 seed 零和、快照裁剪、房间隔离 |
| 129 跨机 | 全量单测与联调通过 |

详细报告见 `qa/`（01-unit / 02-cli-e2e / 03-net / 04-remote129）。
