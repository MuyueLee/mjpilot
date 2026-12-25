# 贡献说明

本项目为公开项目；先读 [README](README.md)、[使用指南](docs/user-guide.md)、[开发指南](docs/development.md) 和 [许可协议](LICENSE)。

## 改动流程

1. 从当前 `main` 创建功能分支；避免直接改已封板 tag。
2. 规则/计分/状态机/AI 只改 `mjpilot/` 单一核心，不在 Android/iOS 复制实现。
3. 缺陷先在 `mjpilot/core` 或 `mjpilot/agents` 复现，并新增 `tests/vectors/` 回归向量（或对应测试）。
4. 运行 `python3 tests/run_vectors.py` 和 `python3 -m unittest discover -s mjpilot/tests -t .`。
5. 修改 `mjpilot/**/*.py` 时按 [开发指南](docs/development.md#版本与变更记录) 更新 `changelog.jsonl` 并运行 `python3 tools/changelog.py check`。
6. 平台改动：Android 见 [android/README.md](android/README.md)，iOS 见 [ios/README.md](ios/README.md)；新增平台只写适配层。

## 提交信息

建议使用 `feat(scope): ...`、`fix(scope): ...`、`docs: ...`、`release: ...`。版本号/标签/归档流程见 [releases/RELEASES.md](releases/RELEASES.md)。


## 许可与贡献

- 项目采用 [MJPilot 非商业许可协议 1.0](LICENSE)；**禁止未经书面授权的商业使用**。
- 提交 contribution 即表示同意 `LICENSE` 第 5 条：授予权利人全球、永久、免费、不可撤销、可再许可的使用与商业化权利，包括用于商业许可。
- 如贡献包含第三方代码/素材，请在 PR 中注明来源和许可证；不接受无法确认权属的贡献。
- 商业许可事宜见 [COMMERCIAL-LICENSE.md](COMMERCIAL-LICENSE.md)，通过 https://github.com/MuyueLee 联系权利人。
