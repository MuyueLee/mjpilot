# mjpilot v0.3.2 — 发布存档

- 版本：**0.3.2**
- 打标时间：2026-12-15 07:23:51 UTC
- 构建机：Linux 6.8.0-155-generic · 3.12.3
- 运行依赖：仅 Python 3.10+ 标准库，无第三方包
- 本版变更条目：1 条（见 `CHANGELOG.md` 与 `changelog.jsonl`）

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `mjpilot-0.3.2-src.tar.gz` | 318K | `0b1ec2880150aa0d65191c890b35b6efbe8cbd16986f2568054c27c34bcaaea8` |
| `mjpilot-client-0.3.2-win.zip` | 116K | `60fed7bd4a70e364b0ff45ba729d4ba59cc54bd2857b43204f4fa451d9654f92` |
| `mjpilot-client-0.3.2.tar.gz` | 97K | `b5e484b0975c68121694ceaa950785ae8c971228178e0eda2f682f8f97f6d2b9` |
| `mjpilot-server-0.3.2.tar.gz` | 77K | `dc60771e443b753b0694e8f5a004d9656d1a908baf00419f793cb0c37b85a7c5` |

## 校验

```bash
cd releases/v0.3.2 && sha256sum -c SHA256SUMS
```

## 部署落点

| 目标 | 方式 | 落点 |
|---|---|---|
| Linux 客户端 | `PREFIX=~/.local bash install.sh` | `~/.local/bin/mjpilot` |
| Linux 服务端 | `sudo bash install.sh` | `/opt/mjpilot` + systemd |
| Windows 客户端 | 解压后 `mjpilot.bat` | `%LOCALAPPDATA%\mjpilot` |
