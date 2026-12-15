# mjpilot v0.2.2 — 发布存档

- 版本：**0.2.2**
- 打标时间：2026-12-15 03:21:28 UTC
- 构建机：Linux 6.8.0-155-generic · 3.12.3
- 运行依赖：仅 Python 3.10+ 标准库，无第三方包
- 本版变更条目：3 条（见 `CHANGELOG.md` 与 `changelog.jsonl`）

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `mjpilot-0.2.2-src.tar.gz` | 245K | `fb6bd30f1f12c193dd7af346ab7749d6adeaf10b643f9e28646400644d1e4a46` |
| `mjpilot-client-0.2.2-win.zip` | 92K | `6ee2e64fcc7259e30209e34d0c6c175a0cc5dad46a8a7daf0e41df4492dd1b42` |
| `mjpilot-client-0.2.2.tar.gz` | 74K | `a1ff2915da75cc1a1be7276bb69c23629f63b9d397375af74a0dd471f16ec232` |
| `mjpilot-server-0.2.2.tar.gz` | 56K | `96a590a166c94fba67029d61071c8afd514b47a3bee8c1b42ad500885f1ba2ed` |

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
