# mjpilot v0.2.0 — 阶段版本存档

- 版本：**0.2.0**
- 打标时间：2026-12-14 11:00:25 UTC
- 构建机：Linux 6.8.0-155-generic · Python 3.12.3
- 运行依赖：**仅 Python 3.10+ 标准库**，无第三方包
- 测试：`python3 -m mjpilot.tests.run_all` → **565 例通过，skip 1**
- 从 `mjpilot-0.2.0-src.tar.gz` 可复现打包：内容一致（tar 时间戳不同）

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `mjpilot-0.2.0-src.tar.gz` | 188K | `d3a59e86b199ad8818c4777847f0e241d6857a4598b44cb5a375fead68be6d44` |
| `mjpilot-client-0.2.0-win.zip` | 90K | `69064e541a8fe381423cc5f8cf6f44640d73ef64bcf865ed977585b6199a88be` |
| `mjpilot-client-0.2.0.tar.gz` | 73K | `ca0bbf6320f89d6703540ba570af5d46809edbd363beda170804affeb04d1b20` |
| `mjpilot-server-0.2.0.tar.gz` | 54K | `e71939899b850649bbfbab7626db9800b23afb3a51b5f726f8f7c0493fc43dd6` |

## 安装落点（已在 192.168.110.129 验证）

| 目标 | 方式 | 落点 |
|---|---|---|
| Linux 客户端 | `PREFIX=~/.local bash install.sh` | `~/.local/bin/mjpilot`、`~/.local/lib/mjpilot` |
| Linux 服务端 | `sudo bash install.sh` | `/opt/mjpilot`、`/var/lib/mjpilot`、systemd `mjpilot.service` |
| Windows 客户端 | 解压后 `mjpilot.bat` 或 `install.bat` | `%LOCALAPPDATA%\mjpilot` |

## 本版重点

- 默认写日志，同目录恒有 `latest.log`
- 跨平台彩色：条绿 / 筒青 / 万红，缺门压暗，碰杠胡标记亮黄
- 紧凑手牌「牌序行 + 牌面行」列宽 3 对齐
- 结算屏展示各家手牌，按算番成搭、按得失排序
- 流局先查花猪再查叫；天胡/地胡 3 番；碰与点炮胡二选一
- 修复 `k` 键不能杠、碰后误挂胡、碰显示成杠、纯流局不结算等 16 项

完整清单见 `CHANGELOG.md`。

## 已知限制

- 系统级 systemd 需 root（用户级已验证可免 root 常驻）
- Windows 旧 conhost 若 VT 被策略禁用则无颜色，版面不变
- 未做弱网重连与真实读屏软件音频验证
