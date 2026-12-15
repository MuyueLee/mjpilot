# mjpilot v0.5.0 — 发布存档

- 版本：**0.5.0**
- 打标时间：2026-12-15 08:20:52 UTC
- 构建机：Linux 6.8.0-155-generic · 3.12.3
- 运行依赖：仅 Python 3.10+ 标准库，无第三方包
- 本版变更条目：1 条（见 `CHANGELOG.md` 与 `changelog.jsonl`）

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `mjpilot-0.5.0-src.tar.gz` | 335K | `246bd1dad149158f7669da1dd1546c44cfe5f21bf77778638400a5876199ec23` |
| `mjpilot-client-0.5.0-win.zip` | 123K | `e5250847175f9ba1c0d2a021b3d7559585fa1b2e9087fe7364adcbfbb6b04a3d` |
| `mjpilot-client-0.5.0.tar.gz` | 103K | `48ed4e90653184b13a962a83af0aea237e7715d9e0f413d6f49d98d034be0b9f` |
| `mjpilot-server-0.5.0.tar.gz` | 83K | `0abeeb854bd28c01b23d16922dd36427074c76a3d78a807855db6023c5872ca9` |

## 校验

```bash
cd releases/v0.5.0 && sha256sum -c SHA256SUMS
```

## 部署落点

| 目标 | 方式 | 落点 |
|---|---|---|
| Linux 客户端 | `PREFIX=~/.local bash install.sh` | `~/.local/bin/mjpilot` |
| Linux 服务端 | `sudo bash install.sh` | `/opt/mjpilot` + systemd |
| Windows 客户端 | 解压后 `mjpilot.bat` | `%LOCALAPPDATA%\mjpilot` |
