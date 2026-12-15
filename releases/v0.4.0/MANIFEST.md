# mjpilot v0.4.0 — 发布存档

- 版本：**0.4.0**
- 打标时间：2026-12-15 08:01:32 UTC
- 构建机：Linux 6.8.0-155-generic · 3.12.3
- 运行依赖：仅 Python 3.10+ 标准库，无第三方包
- 本版变更条目：1 条（见 `CHANGELOG.md` 与 `changelog.jsonl`）

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `mjpilot-0.4.0-src.tar.gz` | 332K | `ddb92b50c72f77494fc22697e5900a2eb1cb3dee611624c8cedd4306ae20f00f` |
| `mjpilot-client-0.4.0-win.zip` | 122K | `e89deae912b208766fd5bfc155c2024877ca137c9423129402fd682fca513bf8` |
| `mjpilot-client-0.4.0.tar.gz` | 102K | `bb9e98332fc74661a9ce1d1df707843c8982338df41c3e8945802f135313b965` |
| `mjpilot-server-0.4.0.tar.gz` | 82K | `c5a349f04fd2d77e72965e665239a1a8ea81f1e05e539e9a8fb8c3ede3d97301` |

## 校验

```bash
cd releases/v0.4.0 && sha256sum -c SHA256SUMS
```

## 部署落点

| 目标 | 方式 | 落点 |
|---|---|---|
| Linux 客户端 | `PREFIX=~/.local bash install.sh` | `~/.local/bin/mjpilot` |
| Linux 服务端 | `sudo bash install.sh` | `/opt/mjpilot` + systemd |
| Windows 客户端 | 解压后 `mjpilot.bat` | `%LOCALAPPDATA%\mjpilot` |
