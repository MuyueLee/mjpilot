# mjpilot v0.6.2 最终封板（Android 0.6.2-android.18） — 发布存档

- 项目版本：**0.6.2**
- Android 构建：**0.6.2-android.18**（versionCode 18）
- 封板时间：2026-12-23
- 构建机：Linux 6.8.0-155-generic · Python 3.12.3
- 运行依赖：Python 3.10+ 标准库；Android 包独立安装
- 封板标签：`v0.6.2-android.18`
- 本版变更条目：0.6.2 共 20 条（见 `CHANGELOG.md` 与 `changelog.jsonl`；总历史 82 条）

## 交付物

| 文件 | 大小 | sha256 |
|---|---|---|
| `RELEASE_NOTES.md` | 1K | `330e08b485e0afa9ee471f527a60e642e20f44264c90e09b9fc4e00ea01402e5` |
| `mjpilot-0.6.2-android.18-src.tar.gz` | 19749K | `c462312f1dd01467d0f5a5b996194faa670648ad085b5b949e9ef4b2673254f8` |
| `mjpilot-android-0.6.2-android.18-release.apk` | 39193K | `6646488777a0d9e6c39f3b2fd06fae84bc42fadfa589a76de0ff2861cafd3258` |
| `mjpilot-client-0.6.2-win.zip` | 130K | `930e748a7d8c0054b55374490f936f331fdc840b3a145b18518d9a021558b73a` |
| `mjpilot-client-0.6.2.tar.gz` | 109K | `3150916d6060d7d1d305ed80e5555cc067f04fe3ad035c77fb8654125265e077` |
| `mjpilot-server-0.6.2.tar.gz` | 88K | `ecef3e3ed2216623feffc6ded51812b7eb44bd867c0c5a9f6ec4244333a7f5e4` |
| `mjpilot-tiles-v1.zip` | 6215K | `8f68518c666984c29e6e2e1de5bfdb974f19b7d808b1578230956e0536c67b71` |

## 校验

```bash
cd releases/v0.6.2-android.18 && sha256sum -c SHA256SUMS
```

## 部署落点

| 目标 | 方式 | 落点 |
|---|---|---|
| Android | `adb install -r mjpilot-android-0.6.2-android.18-release.apk` | 手机应用 `com.mjpilot.android` |
| Linux 客户端 | `PREFIX=~/.local bash install.sh` | `~/.local/bin/mjpilot` |
| Linux 服务端 | `sudo bash install.sh` | `/opt/mjpilot` + systemd |
| Windows 客户端 | 解压后 `mjpilot.bat` | `%LOCALAPPDATA%\mjpilot` |

## 说明

- 完整牌面素材与旧版备份见仓库 `assets/`；素材原包随本目录附带。
- `releases/v0.6.2/` 为较早的 Python/CLI 基础发行存档，保留不改。
- 本目录为 0.6.2 的最终封板归档；后续改动应升版本并新建归档。
