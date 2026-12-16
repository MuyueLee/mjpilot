# mjpilot v0.6.2 — 发布存档

- 版本：**0.6.2**
- 打标时间：2026-12-16 09:47:19 UTC
- 构建机：Linux 6.8.0-155-generic · 3.12.3
- 运行依赖：仅 Python 3.10+ 标准库，无第三方包
- 本版变更条目：1 条（见 `CHANGELOG.md` 与 `changelog.jsonl`）

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `mjpilot-0.6.2-src.tar.gz` | 346K | `45dc077a46a0bae1a7a8452a76e8cb4342fa549e5ac74e3f1dd1ec33eb958431` |
| `mjpilot-client-0.6.2-win.zip` | 126K | `6a7c6cde1dfc3945f1fee9e184bafb177b5ae7c6aee1b22e6b1d5ab72e9a8280` |
| `mjpilot-client-0.6.2.tar.gz` | 105K | `a2ffb6a070e915d3329b9a8dbcc7f8ec828871515ff6bb66fe286171e75b3abf` |
| `mjpilot-server-0.6.2.tar.gz` | 85K | `d3cac05b94ce23e78504242a588e1a12d9f7d9b529c4d3ffef69933ce6ed0422` |

## 校验

```bash
cd releases/v0.6.2 && sha256sum -c SHA256SUMS
```

## 部署落点

| 目标 | 方式 | 落点 |
|---|---|---|
| Linux 客户端 | `PREFIX=~/.local bash install.sh` | `~/.local/bin/mjpilot` |
| Linux 服务端 | `sudo bash install.sh` | `/opt/mjpilot` + systemd |
| Windows 客户端 | 解压后 `mjpilot.bat` | `%LOCALAPPDATA%\mjpilot` |
