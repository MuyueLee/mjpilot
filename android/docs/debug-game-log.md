# 安卓调试牌局日志

调试用，不在界面显示入口。

## 位置

- 优先：应用专属外部目录 `Android/data/com.mjpilot.android/files/logs/mjpilot-game.log`
  - 手机上通常为 `/sdcard/Android/data/com.mjpilot.android/files/logs/mjpilot-game.log`
- 外部目录不可用时回退到应用内部 `files/logs/mjpilot-game.log`。

拉取示例：

```bash
adb pull /sdcard/Android/data/com.mjpilot.android/files/logs/mjpilot-game.log
```

## 保留与覆盖

- 固定写入同一个文件，不按天生成多个文件。
- 当天第一次打开或恢复应用（或跨天后的第一条日志）时，如果文件头日期不是今天，就**整体覆盖**旧日志并写入新日期；同一天内再次打开则继续追加。
- 因此文件中永远只有“当前日期”的牌局日志，约保留 1 天。

## 行格式

```
# date=2026-12-23
HH:mm:ss.SSS TAG 内容
```

常见 TAG：

| TAG | 内容 |
|---|---|
| `APP_START` | 应用版本、当前难度、换三张开关、日志路径 |
| `APP_STOP` | 应用退出 |
| `START_GAME` / `NEXT_ROUND` | 开新局/下一局 |
| `ACTION` | 玩家动作（出牌、碰、杠、胡、过、换三张等） |
| `STATE` | 单机/预览每次状态更新后的完整 JSON（连续相同 JSON 去重） |
| `ONLINE` | 联网轮询/操作返回的状态 JSON（连续相同去重） |
| `ONLINE_CALL` / `ONLINE_CONNECT` / `ONLINE_DISCONNECT` | 联网调用/连接/断开 |
| `PICK_LEVEL` / `TOGGLE_EXCHANGE` / `AUTO_STEP` | 难度、换三张、托管自动步 |
| `ERROR` | 客户端错误 |

`STATE`/`ONLINE` 行保存的是当前完整状态（含手牌、副露、牌河、结算 JSON），用于复盘和排查；联网轮询完全相同的 JSON 不会重复写入。
