# 素材保管

本目录保存 mjpilot 0.6.2 封板使用的牌面素材，以及被替换前的旧版自绘牌面备份。

## tiles-v1（当前使用）

- 来源：用户提供的压缩包 `mjpilot-tiles-v1.zip`（原包保留在本目录）。
- 内容：27 张数牌 + 1 张牌背；`tiles.png`（1620×720，9×3，单格 180×240）、`tile_back.png`、`individual/` 单张、预览/对照图、生成脚本。
- 验收结论：可作为 Android 图集直接使用；牌序为条 1–9 / 筒 1–9 / 万 1–9；牌面本体不透明、圆角外透明；无字牌/花牌/红五/水印。
- 运行时落点：`android/app/src/main/res/drawable-nodpi/tiles.png`、`tile_back.png`。
- 运行素材校验：

  ```bash
  cd assets/tiles-v1 && sha256sum -c SHA256SUMS
  ```

## legacy/tiles-v0（历史备份）

- 替换前的 27 张自绘牌面图集与牌背（`tiles.png`、`tile_back.png`），仅供回滚/对照。
- 旧版生成脚本仍保留在 `android/tools/gen_assets.py`，但默认只生成图标，避免误覆盖 v1。

## 说明

- 原始压缩包按原样保留；解压包中的文件仅清理了权限位，内容未改。
- `tiles-v1/SHA256SUMS` 覆盖该目录内所有文件（含原始 zip 与清单本身之外的派生文件）。
