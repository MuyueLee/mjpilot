# mjpilot v0.3.1 — 发布存档

- 版本：**0.3.1**
- 打标时间：2026-12-15 06:52:54 UTC
- 构建机：Linux 6.8.0-155-generic · 3.12.3
- 运行依赖：仅 Python 3.10+ 标准库，无第三方包
- 本版变更条目：3 条（见 `CHANGELOG.md` 与 `changelog.jsonl`）

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `mjpilot-0.3.1-src.tar.gz` | 316K | `ceed6bdabb985ebe39ce98b5a6586ef633fb48f6437ec9b7159a213488666122` |
| `mjpilot-client-0.3.1-win.zip` | 116K | `1727fd9d88da1d4419afcfcaf8e2b2196c8a418485d60f70da4e8f882b579522` |
| `mjpilot-client-0.3.1.tar.gz` | 97K | `ff21ca688e013dd10e5ac9c1e80bb4d27eaf1e0e75ca34232aeea11e30213b7d` |
| `mjpilot-server-0.3.1.tar.gz` | 77K | `9e1e5a77e7e5fe8ce6486032ba015e8575f3d0f8aed7b313f539bb8626338e89` |

## 校验

```bash
cd releases/v0.3.1 && sha256sum -c SHA256SUMS
```

## 部署落点

| 目标 | 方式 | 落点 |
|---|---|---|
| Linux 客户端 | `PREFIX=~/.local bash install.sh` | `~/.local/bin/mjpilot` |
| Linux 服务端 | `sudo bash install.sh` | `/opt/mjpilot` + systemd |
| Windows 客户端 | 解压后 `mjpilot.bat` | `%LOCALAPPDATA%\mjpilot` |
