# mjpilot v0.2.2 — 发布存档

- 版本：**0.2.2**
- 打标时间：2026-12-15 03:18:55 UTC
- 构建机：Linux 6.8.0-155-generic · 3.12.3
- 运行依赖：仅 Python 3.10+ 标准库，无第三方包
- 本版变更条目：2 条（见 `CHANGELOG.md` 与 `changelog.jsonl`）

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `mjpilot-0.2.2-src.tar.gz` | 215K | `b4231af367c0a1bca5219ee81c6a18d960ee4626808838655340c22b31221e10` |
| `mjpilot-client-0.2.2-win.zip` | 92K | `7946dfd7d1dd80bc013c5e15a59116ca0266b702f3e9879af9e7a71af56bbe67` |
| `mjpilot-client-0.2.2.tar.gz` | 74K | `e09b06ccc9fe936b42f4c24ae57a7e51fd3b519b05ebc96fa361abc71371b233` |
| `mjpilot-server-0.2.2.tar.gz` | 56K | `c42e2236b30ab6baa10ea4f9dcfd83c2aebdcb8a4ed4de07fbde13397662f99a` |

## 校验

```bash
cd releases/v0.2.2 && sha256sum -c SHA256SUMS
```

## 部署落点

| 目标 | 方式 | 落点 |
|---|---|---|
| Linux 客户端 | `PREFIX=~/.local bash install.sh` | `~/.local/bin/mjpilot` |
| Linux 服务端 | `sudo bash install.sh` | `/opt/mjpilot` + systemd |
| Windows 客户端 | 解压后 `mjpilot.bat` | `%LOCALAPPDATA%\mjpilot` |
