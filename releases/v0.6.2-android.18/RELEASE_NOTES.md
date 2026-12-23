# mjpilot 0.6.2 最终封板（Android 0.6.2-android.18）

- 封板日期：2026-12-23
- 项目版本：`0.6.2`（`mjpilot.__version__`）
- Android：`0.6.2-android.18`，`versionCode 18`
- 封板标签：`v0.6.2-android.18`
- 基础 `v0.6.2` 历史归档：`releases/v0.6.2/`（Python/CLI 基础发行，不覆盖）

## 本版要点

- 牌面替换为 `mjpilot-tiles-v1` 实拍还原素材：象牙白牌面、深绿金纹牌背，27 张数牌 + 1 张牌背。
- 自己视角手牌/副露放大，单行手牌；补杠第四张居中叠放，暗杠三背一明、打杠按来源横放。
- 结算可切回终局牌桌复盘，结算详情/牌桌均可往返。
- 调试牌局日志：应用专属外部目录 `logs/mjpilot-game.log`；每天首次打开/恢复或跨天首条日志时覆盖，当天追加，无界面入口。
- 版本封板：Android 构建号、Python 版本号、changelog、README、releases 索引与 git tag 对齐。

## 归档内容

| 文件 | 说明 |
|---|---|
| `mjpilot-android-0.6.2-android.18-release.apk` | 最终安卓发布包 |
| `mjpilot-0.6.2-android.18-src.tar.gz` | 完整源码快照（含 Android、素材、设计/文档、Python 代码） |
| `mjpilot-client-0.6.2.tar.gz` / `mjpilot-client-0.6.2-win.zip` | Linux/Windows 客户端包 |
| `mjpilot-server-0.6.2.tar.gz` | 服务端包 |
| `mjpilot-tiles-v1.zip` | 用户提供的牌面素材原包 |
| `MANIFEST.md` / `SHA256SUMS` | 归档清单与校验和 |

完整素材解压内容与旧版牌面另存于仓库 `assets/`。

## 验证

- 全量 Python 回归：823 项通过（工作区 1 项跳过；源码快照 10 项跳过）。
- 最终 APK：`aapt2 dump badging` 确认 `versionCode=18`、`versionName=0.6.2-android.18`。
- 模拟器实测：新牌面、结算回看终局牌桌、返回结算、调试日志生成/同日追加/跨天首开覆盖。
- 归档：`cd releases/v0.6.2-android.18 && sha256sum -c SHA256SUMS`。
