# mjpilot 0.7.0 — Android/CLI 可靠性版本

- 发布日期：2026-12-23
- 项目版本：`0.7.0`（`mjpilot.__version__`）
- Android：`0.7.0-android.1`，`versionCode 19`
- 封板标签：`v0.7.0`

## 重点

- **算法边界**：`Game` / `RuleAI` 时钟可注入；`Game` 可注入 RNG；档案文件 I/O 移到 `mjpilot/store/profiles.py`；核心静态边界测试。
- **完整状态恢复**：`Game.save_state/from_state`（含副露对象、窗口剩余时间）与 `Table.save_state/from_state/save_session/load_session`（含档案与 AI RNG/风格参数）。
- **移动 bridge**：新增 `mjpilot.bridge`，契约 `mobile-view/v1`；`android_bridge.py` 为兼容壳；Android debug 自检在 APK 内运行向量并调用真实 `Table`。
- **契约测试**：`tests/vectors` 53 条（50 局完整牌局动作 + 3 条计分规则），CLI `mjpilot vectors`、Android selftest 与发行包共用。
- **随机排查**：`tools/fuzz_games.py` 完成 1,000 局不变量检查。
- **发布链修复**：启动器 `--auto-log` 不再吞子命令；专用 `mjpilot-serve` 不带 auto-log；CLI/Linux/Windows 发行包内嵌测试向量。

## 验证

- 本机 Python 3.12.3：`838 tests OK`（1 skipped）；53 向量通过；1,000 局 fuzz 通过。
- 129（Python 3.10.12）：`838 tests OK`（13 skipped）；53 向量通过；CLI 干净安装后默认 `mjpilot vectors` 通过。
- Android debug：`0.7.0-android.1` 构建并运行 `--ez selftest true`，53 向量 + bridge smoke 通过。

## 说明

- 归档文件、大小与 SHA256 见 `MANIFEST.md` / `SHA256SUMS`。
- 0.6.2 最终封板归档 `releases/v0.6.2-android.18/` 保持不变。
- iOS/鸿蒙尚不在本版本范围内；Phase 2 需 macOS/Xcode 与 DevEco/HarmonyOS 构建环境。
