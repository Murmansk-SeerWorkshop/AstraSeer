# ④ 看板与读屏

在 `codex/liveboard` 工作。读根目录 `AGENTS.md`、本目录[开发日志](LOG.md)和[看板说明](../../../liveboard/README.md)。

## 范围

- 维护 `liveboard/`、`windows_app.py` 及读屏、窗口、阵容和界面测试。`liveboard/session.py` 是实战记录，`pvp/session.py` 是离线对局。文字模拟器界面 `liveboard/text_arena.py` 和实战对照 `liveboard/reference.py` 使用现有接口，跨模块需求交总控。
- 先用离线截图、合成 HUD 或隔离测试窗口复现问题。测试时不要操纵用户实战。保留双方各六格、同名分侧、返场复用、连续帧确认和未核实标记。对方血量推算需区分净扣血、治疗与换宠。识别性能要区分首次、稳定帧、缓存命中和端到端耗时。
- 维护 `tests/liveboard/test_fastocr.py`、`tests/liveboard/test_liveboard.py`、`tests/liveboard/test_session.py`、`tests/liveboard/test_health.py`、`tests/liveboard/test_desktop.py`、`tests/liveboard/test_dock.py`、`tests/liveboard/test_windows.py`、`tests/liveboard/test_trial_desktop.py` 和 `liveboard/test_model.cjs`。不改精灵规则和正式打包配置。

## 验收

运行 `./tools/check_module.ps1`，脚本会在当前工作树编译 Windows OCR 并运行 Python 和 Node 测试。注明视觉样本、分辨率、误读、漏读和实机未测部分。如需候选 EXE，用本工作树的 `build_windows.ps1` 指定脚本输出的 Python 路径及本树内 `-DistPath .\build\preview`，仅总控替换正式包。提交后推送到 `origin/codex/liveboard`。
