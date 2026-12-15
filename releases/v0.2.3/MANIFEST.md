# mjpilot v0.2.3 — 发布存档

- 版本：**0.2.3**
- 打标时间：2026-12-15 03:53:44 UTC
- 构建机：Linux 6.8.0-155-generic · 3.12.3
- 运行依赖：仅 Python 3.10+ 标准库，无第三方包
- 本版变更条目：3 条（见 `CHANGELOG.md` 与 `changelog.jsonl`）

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `mjpilot-0.2.3-src.tar.gz` | 261K | `e1adec2f73388eb61797f6b978511d31f43246a8992cfd8da955ebe937092b7b` |
| `mjpilot-client-0.2.3-win.zip` | 93K | `029e5691e87aee49e327db57a9fff815926327c79243b2662e041b9dc037af43` |
| `mjpilot-client-0.2.3.tar.gz` | 76K | `a1e8c9f9a254ae4dfdc8b96d08e90a8eda75e90efcbaaaa1c0d94d916abea5fc` |
| `mjpilot-server-0.2.3.tar.gz` | 57K | `ad88f0add37c6de3d84552ab02cbd986c1a4ee6a339daa3b68d30915de881661` |

## 校验

```bash
cd releases/v0.2.3 && sha256sum -c SHA256SUMS
```

## 部署落点

| 目标 | 方式 | 落点 |
|---|---|---|
| Linux 客户端 | `PREFIX=~/.local bash install.sh` | `~/.local/bin/mjpilot` |
| Linux 服务端 | `sudo bash install.sh` | `/opt/mjpilot` + systemd |
| Windows 客户端 | 解压后 `mjpilot.bat` | `%LOCALAPPDATA%\mjpilot` |
