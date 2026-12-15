# mjpilot v0.3.0 — 发布存档

- 版本：**0.3.0**
- 打标时间：2026-12-15 05:45:20 UTC
- 构建机：Linux 6.8.0-155-generic · 3.12.3
- 运行依赖：仅 Python 3.10+ 标准库，无第三方包
- 本版变更条目：1 条（见 `CHANGELOG.md` 与 `changelog.jsonl`）

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `mjpilot-0.3.0-src.tar.gz` | 293K | `8451ba39f469ba1dd83eed332326703af9cf8676fd026bf5301242c124fd5b90` |
| `mjpilot-client-0.3.0-win.zip` | 108K | `37cfc99bf3f733dd700298677398b13c064fba2210c8c27cedffef6f94e1a1f3` |
| `mjpilot-client-0.3.0.tar.gz` | 89K | `b5c18ac2fa5f9621e87c73b64518011c72a0d37a6ab7d0bea5654f0e581b6920` |
| `mjpilot-server-0.3.0.tar.gz` | 70K | `46072793a0bd257ba1a532aed6689b5410dd82c3e28422e041bf0e1399a5f1fd` |

## 校验

```bash
cd releases/v0.3.0 && sha256sum -c SHA256SUMS
```

## 部署落点

| 目标 | 方式 | 落点 |
|---|---|---|
| Linux 客户端 | `PREFIX=~/.local bash install.sh` | `~/.local/bin/mjpilot` |
| Linux 服务端 | `sudo bash install.sh` | `/opt/mjpilot` + systemd |
| Windows 客户端 | 解压后 `mjpilot.bat` | `%LOCALAPPDATA%\mjpilot` |
