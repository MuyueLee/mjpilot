# mjpilot v0.2.2 — 发布存档

- 版本：**0.2.2**
- 打标时间：2026-12-15 03:20:30 UTC
- 构建机：Linux 6.8.0-155-generic · 3.12.3
- 运行依赖：仅 Python 3.10+ 标准库，无第三方包
- 本版变更条目：2 条（见 `CHANGELOG.md` 与 `changelog.jsonl`）

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `mjpilot-0.2.2-src.tar.gz` | 244K | `5603c876393633c11bf5b2f91ec85a970eb6ec6755625a9314747e04c575d629` |
| `mjpilot-client-0.2.2-win.zip` | 92K | `26c5a1e6bfb780f1a8de7a9ac3f4e9d7981dc50a01e170bc26aa7055e8455852` |
| `mjpilot-client-0.2.2.tar.gz` | 74K | `d02b7f3cdfb3016b54321d96e0700c18cbc0decf15021334cf7d1b3f41cc5f9c` |
| `mjpilot-server-0.2.2.tar.gz` | 56K | `a3188e4ea5253a130d7046ff76b8ca79cced2f8f002c33a3909edf519c7990c7` |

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
