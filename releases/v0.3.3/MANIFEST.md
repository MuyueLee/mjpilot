# mjpilot v0.3.3 — 发布存档

- 版本：**0.3.3**
- 打标时间：2026-12-15 07:49:04 UTC
- 构建机：Linux 6.8.0-155-generic · 3.12.3
- 运行依赖：仅 Python 3.10+ 标准库，无第三方包
- 本版变更条目：1 条（见 `CHANGELOG.md` 与 `changelog.jsonl`）

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `mjpilot-0.3.3-src.tar.gz` | 323K | `5f1e03ee68b200e3025634b8b117505a15cb8eb892981a94b683907e594e4313` |
| `mjpilot-client-0.3.3-win.zip` | 116K | `35aadeeb9da41fc6b969416731888f8ec11644c604487bc8f2f7ba8982c64030` |
| `mjpilot-client-0.3.3.tar.gz` | 97K | `a404ea21ea40e44b9ea3a916c2b629e95ffd0021d5038338865c13fd0cf98218` |
| `mjpilot-server-0.3.3.tar.gz` | 77K | `55fa13a4792293cc7f144d1acc2883c79209b48fd6cc112d84f24ccbd6b69443` |

## 校验

```bash
cd releases/v0.3.3 && sha256sum -c SHA256SUMS
```

## 部署落点

| 目标 | 方式 | 落点 |
|---|---|---|
| Linux 客户端 | `PREFIX=~/.local bash install.sh` | `~/.local/bin/mjpilot` |
| Linux 服务端 | `sudo bash install.sh` | `/opt/mjpilot` + systemd |
| Windows 客户端 | 解压后 `mjpilot.bat` | `%LOCALAPPDATA%\mjpilot` |
