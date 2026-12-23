# mjpilot 测试向量

这是跨平台契约测试的单一数据源：CLI、Android（以及后续 iOS/鸿蒙）必须运行同一批 JSON。

## 运行

```bash
python3 tests/run_vectors.py
python3 tests/run_vectors.py --filter score.transfer
```

`mjpilot.tests.test_vectors` 会把该 runner 接入全量 unittest。

## 类型

- `game`：固定 seed/rules + 完整动作序列，比对最终结算、win_log、逐笔账本、花猪/查叫。
- `rule`：直接调用 `mjpilot.core.score` 的纯函数，比对结果（当前包括杠上炮转移、结算）。

## 生成与维护

- `game` 向量由 `tools/export_vectors.py` 驱动 `RuleAI` 产生动作序列；runner **不调用 AI**，只重放记录动作。
- 新增 bug：先添加一条会失败的向量，再修 core；不得修平台层绕过。
- 比较前统一 JSON 规范化（字典键转字符串、递归 list/tuple）。
- 涉及随机的向量记录 `rng_version`；当前是 `python3.12-random`。
- 向量文件只描述输入/动作/期望，不包含 Python 对象或内部内存状态。
