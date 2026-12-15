> **状态: 已归档 → 二期**（2026-12-11 决定：本期先做规则引擎，摄像头识别二期再审）

# 摄像头识别改进方案

现方案：一次拍照 → 单帧 YOLO(27 类, imgsz640, conf0.5) → bbox 最大 y×0.6 硬切 → 直接覆盖手牌。问题在四个环节：单帧、分类与检测合一、几何硬切、结果不可校正。

## 0. 目标指标

| 指标 | 现在 | 目标 |
|---|---|---|
| 槽位级准确率（每张牌对不对） | 未测，单帧+小目标估 ≤85% | ≥99.5% |
| 整串一致率（13/14 张全对） | — | ≥95% |
| P95 端到端延迟 | 一次性请求，秒级 | < 150 ms/帧 |
| 人工改牌次数/局 | 每张错牌都要改 | ≤1 |

## A 档：不改模型（1-2 人日）

1. **连续采集**：`captureAndDetect()` 改为一轮 10-15 帧、间隔 150-200 ms，取帧差 > 阈值的帧上传（`web/app.js:598`）。
2. **透视校正**：手牌四角单应变换到正视角；牌架四角可由用户点两下或由最大外接矩形估计。
3. **槽位化**：校正后按 x 投影切槽（间距一致性 + 宽度方差最小），每槽取该槽内所有帧的最高置信类别。
4. **多帧投票**：每槽 ≥3 帧一致且加权置信 ≥0.75 才定稿；否则标 `uncertain`。
5. **一致性校验**：每类 ≤4、手牌总数 ≤14、缺门花色槽位必须 0，违规槽位强制复核。
6. **草稿确认**：识别结果进 `pendingHand`，前端逐槽显示缩略图 + 置信度，确认后 `set_hand()`（不是直接 `analyzer.hand=`，修 `app.py:286`）。

```python
# detection/slots.py
import numpy as np

def rectify(img, corners):                      # corners: 左上/右上/右下/左下
    import cv2
    w = int(np.linalg.norm(np.array(corners[1]) - np.array(corners[0])))
    h = int(np.linalg.norm(np.array(corners[3]) - np.array(corners[0])))
    dst = np.float32([[0,0],[w,0],[w,h],[0,h]])
    return cv2.warpPerspective(img, cv2.getPerspectiveTransform(np.float32(corners), dst), (w,h))

def to_slots(dets, tol=0.6):
    """把检测按 x 聚类成槽位：间距一致、宽度相近。"""
    dets = sorted(dets, key=lambda d: d.center[0])
    slots, cur = [], []
    for d in dets:
        if cur and d.center[0] - cur[-1].center[0] > tol * (d.bbox[2]-d.bbox[0]):
            slots.append(cur); cur = []
        cur.append(d)
    if cur: slots.append(cur)
    return slots

def vote(slot_frames, min_hits=3, min_conf=0.75):
    """slot_frames: 多帧中同一槽位的候选列表。"""
    tally = {}
    for f in slot_frames:
        for d in f:
            tally.setdefault(d.class_id, []).append(d.confidence)
    if not tally: return None, 0.0, 'empty'
    cid, confs = max(tally.items(), key=lambda kv: (len(kv[1]), sum(kv[1])))
    w = sum(sorted(confs, reverse=True)[:3]) / max(1, min(3, len(confs)))
    return cid, w, ('firm' if len(confs) >= min_hits and w >= min_conf else 'uncertain')

def validate(ids, void_suit):
    bad = []
    for i, c in enumerate(ids):
        if c is None: continue
        if c // 9 == void_suit: bad.append((i, 'void'))
        elif ids.count(c) > 4: bad.append((i, 'over4'))
    if sum(1 for c in ids if c is not None) > 14: bad.append((-1, 'total'))
    return bad
```

前端采集：

```js
async function scanHand() {
  const frames = [];
  for (let i = 0; i < 12; i++) {
    frames.push(grabFrameBase64());          // canvas.toDataURL('image/jpeg', 0.95)
    await sleep(180);
  }
  const r = await fetch('/api/detect_batch', {method:'POST',
    body: JSON.stringify({frames, missing_suit: missingSuit})});
  showPending((await r.json()).data);        // 槽位 + 置信度 + uncertain 标记
}
```

## B 档：重训 + 两阶段（3-5 人日）

- **检测改单类**：检测器只输出"牌"框（`nc:1`），27 类交给裁剪后分类器（MobileNetV3-small / 224×224）。牌面差异是笔画级纹理，检测头同时分类容易在 2万/3万/6万/9万上混。
- **分辨率**：imgsz 960-1280，加 P2 小目标头（`yolo11n` 的 P2 变体）。
- **数据**：合成 5000-10000 张（牌面贴图 + 透视 ±25° + 光照梯度 + 遮挡 + 牌架/桌布背景），真实 300-500 张标注，合成:真实 ≈ 10:1 混训微调；每类真实实例 ≥300。
- **增强**：`fliplr=0 flipud=0` 保持；`degrees=25, perspective=0.0005, scale=0.3, copy_paste=0.3`（`detection/train.py:141-146`）。
- **导出**：ONNX（`simplify=True`）；服务端 `onnxruntime`，端侧 CoreML/NNAPI。
- 训练集要包含"牌背朝上""手遮挡""反光"三类负样本，避免把牌背当牌。

## C 档：端侧 + 时序跟踪（5-8 人日）

- 前端 TFJS/WebGPU 或 MediaPipe 跑量化模型，只上传槽位摘要不上传整帧。
- 槽位跟踪：IoU + 卡尔曼，状态机 `空→出现→稳定→移除`，仅在变迁时触发重算。
- 桌面牌、牌河、已碰杠区各自独立 ROI，不再用 y×0.6 全图硬切（`detection/model.py:301-306`）。
- 固定牌架 + 俯拍支架（45°）、柔光、锁曝光/焦距（`applyConstraints({exposureMode:'manual'})`）、白卡定白平衡。

## 改造点对照

| 位置 | 现状 | 改法 |
|---|---|---|
| `web/app.js:598` | 单帧拍照 | 12 帧采集 + 本地帧差筛选 |
| `web/app.js:669` | `clearHand()` 后全覆盖 | `pendingHand` 逐槽确认 |
| `app.py:286` | `analyzer.hand = hand_tiles` | `analyzer.set_hand(...)` 让 visible 正确 |
| `app.py:206` | 单图 `/api/detect` | 新增 `/api/detect_batch` 多帧 |
| `detection/model.py:301` | bbox 最大 y×0.6 | 透视校正 + 列聚类 + ROI |
| `detection/model.py:207` | imgsz 640 | 960-1280 + 单类检测 |
| `detection/model.py:103` | conf 0.5 一票否决 | 0.35 起步 + 多帧投票，低分标记复核 |
| `detection/train.py:141` | 增强固定 | 增加 perspective/copy_paste/负样本 |

## 风险与对策

- 牌面小且相似 → 两阶段 + 高分辨率 + 每类均衡。
- 手遮挡 → 多帧投票 + uncertain 人工确认。
- 反光/白牌 → 柔光箱、偏振片、白平衡锁定、训练加入高光样本。
- 端侧性能 → 量化 + 单类小模型 + 只在槽位变化时推理。

## 验收

50 组真实场景回归（光照/角度/牌架/遮挡/缺门牌残留）逐组整串真值；门槛：槽位准确率 ≥99.5%、整串 ≥95%、P95 <150 ms、误检导致的错误推荐 ≤2%。
