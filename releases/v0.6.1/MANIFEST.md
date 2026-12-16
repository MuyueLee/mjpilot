# mjpilot v0.6.1 — 发布存档

- 版本：**0.6.1**
- 打标时间：2026-12-16 01:41:10 UTC
- 构建机：Linux 6.8.0-155-generic · 3.12.3
- 运行依赖：仅 Python 3.10+ 标准库，无第三方包
- 本版变更条目：1 条（见 `CHANGELOG.md` 与 `changelog.jsonl`）

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `mjpilot-0.6.1-src.tar.gz` | 346K | `b85c8fca9ec11df63249139fef1518f74867a5b976d20852965e9a90130905f6` |
| `mjpilot-client-0.6.1-win.zip` | 126K | `237bf67b51f515f2e6422e19ec09512a4c3fe8e9c0ca233c0e6e2f58d23628aa` |
| `mjpilot-client-0.6.1.tar.gz` | 105K | `ab65cc492487428dd5aa66912bd30a174f31e382cc79b93e2228a71813e0ea10` |
| `mjpilot-server-0.6.1.tar.gz` | 85K | `9556999be4f08c9ba1e54aaadce80c2f0662fae75a273ae19980ed5c98038b67` |

## 校验

```bash
cd releases/v0.6.1 && sha256sum -c SHA256SUMS
```

## 部署落点

| 目标 | 方式 | 落点 |
|---|---|---|
| Linux 客户端 | `PREFIX=~/.local bash install.sh` | `~/.local/bin/mjpilot` |
| Linux 服务端 | `sudo bash install.sh` | `/opt/mjpilot` + systemd |
| Windows 客户端 | 解压后 `mjpilot.bat` | `%LOCALAPPDATA%\mjpilot` |
