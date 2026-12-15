# majiang-sz 仓库结构分析

- 来源: https://github.com/faufderhar/majiang-sz（浅克隆，单提交 `822da31 build: 添加 pyproject.toml/setup.py 打包配置`）
- 本地路径: `repo/`（只读参照；规则附件已复制为 `rules_v7.md`）
- 语言: Python 3 + 原生 HTML/CSS/JS；MIT；`requires-python >=3.9`
- 体量: 25 个文件 / 约 200 KB（不含 .git），其中核心引擎 52 KB、前端 39 KB、识别模块 36 KB

## 1. 目录树与职责

```
repo/
├── app.py                  Flask API 服务器（12 KB）
│   ├── GET  /              前端页
│   ├── POST /api/analyze   手牌字符串 + 缺门 → 向听/进张/推荐 JSON
│   ├── GET  /api/quick_shanten
│   ├── POST /api/detect    YOLO 图片识别 → 同上
│   └── GET  /api/model_status
├── engine/                 纯计算库（无 Flask 依赖）
│   ├── tiles.py           34 位计数编码、Hand、VisibleTiles、川麻常量
│   ├── shanten.py         递归分解向听数、七对向听、进张、出牌打分
│   └── analyzer.py        危险度、三家缺门猜测、推荐合并排序
├── detection/              YOLOv11 识别管道
│   ├── model.py           检测→Hand、手牌/桌面分割
│   ├── train.py / colab_train.py / download_model.py
│   └── mahjong.yaml       27 类数据集配置（万→筒→条顺序）
├── web/
│   ├── index.html / style.css / app.js   点选牌、缺门按钮、结果卡片
│   ├── sw.js / manifest.json              PWA 离线缓存
│   └── icon-192.png / icon-512.png
├── models/model_config.json   外部 34 类权重 → 本项目 27 类的映射表
├── tests/test_engine.py       35 个 unittest 风格测试（依赖 pytest）
├── pyproject.toml / setup.py / requirements.txt / README.md / .gitignore
```

## 2. 数据流

```
用户点牌 → handState{1m..9s} → buildHandString()`123m456p789s`
        → POST /api/analyze {hand, missing_suit}
        → Hand.from_string → 34 位计数数组
        → calculate_shanten（清零缺门花色后递归拆面子/搭子/雀头）
        → get_effective_tiles / get_discard_analysis
        → _analyze_danger（筋牌 + 生张 + 三家缺门猜测）
        → final_score = 进攻分 − 危险度×50 → JSON → 结果卡片
```

## 3. 结构判断

1. **定位是"单手牌辅助计算器"，不是规则引擎**：无对局状态机、无牌墙、无玩家座次、无庄家、无轮次。
2. **单一输入面**：只有 `hand` 字符串与 `missing_suit`，手牌混装"手牌+新牌"；碰/杠/牌河/动作全靠外部脑补。
3. **计算层可复用**：`tiles.py` 编码与 `shanten.py` 递归框架质量尚可，是改造为 v7 引擎最值得保留的部分。
4. **测试是形状测试**：35 个用例全部通过，但多数断言是 `>= -1`、`<= 2`、`isinstance`，抓不到算法错误（见 `03-evidence.txt`，30 条规则断言 FAIL 27）。
5. **识别模块与规则无关**：只解决"把牌读进来"，类别顺序为 万(0-8)/筒(9-17)/条(18-26)，与附件的 条/筒/万 顺序相反。
6. **无依赖注入/无持久化**：状态全在单次请求内存里，`PlayerDiscards.melds` 定义了却从未被填充。

## 4. 可运行性

- 后端: `python3 app.py`（Flask，5001 端口）；本机缺 `flask`、`pytest`、`ultralytics`，纯 engine 逻辑可直接 import 运行。
- 测试: 需 `pip install pytest`；用 pytest 桩替代后 35/35 通过，说明用例本身可执行。
