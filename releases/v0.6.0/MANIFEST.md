# mjpilot v0.6.0 — 发布存档

- 版本：**0.6.0**
- 打标时间：2026-12-15 08:54:34 UTC
- 构建机：Linux 6.8.0-155-generic · 3.12.3
- 运行依赖：仅 Python 3.10+ 标准库，无第三方包
- 本版变更条目：2 条（见 `CHANGELOG.md` 与 `changelog.jsonl`）

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `mjpilot-0.6.0-src.tar.gz` | 342K | `42dfb9c0198905702853430349478b56d8030d379366e020506fa2699f2d806f` |
| `mjpilot-client-0.6.0-win.zip` | 125K | `d4f8cf867833f27347117e330e162a3529750623f4898e1c724ac876b4db488e` |
| `mjpilot-client-0.6.0.tar.gz` | 104K | `6ee7681bf4c6ceef9aa7d557dcc1a0c79460bb8db586e3ef50bf0e6170010f0a` |
| `mjpilot-server-0.6.0.tar.gz` | 84K | `d7cb270b35cc65d6fe8b4591d406521925a282ecea1919a105eb463d66245c56` |

## 校验

```bash
cd releases/v0.6.0 && sha256sum -c SHA256SUMS
```

## 部署落点

| 目标 | 方式 | 落点 |
|---|---|---|
| Linux 客户端 | `PREFIX=~/.local bash install.sh` | `~/.local/bin/mjpilot` |
| Linux 服务端 | `sudo bash install.sh` | `/opt/mjpilot` + systemd |
| Windows 客户端 | 解压后 `mjpilot.bat` | `%LOCALAPPDATA%\mjpilot` |
