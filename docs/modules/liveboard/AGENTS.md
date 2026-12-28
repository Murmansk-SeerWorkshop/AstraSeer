# ④ 看板与读屏

在 `codex/liveboard` 工作。读根目录 `AGENTS.md`、本目录[开发日志](LOG.md)和[看板说明](../../../liveboard/README.md)。

## 公开发布边界

只展示读屏、人工校对、事实记录和规则推演。不得加入出招推荐、模型加载、胜率接口、模型专用开关、采样面板或包含上述内容的打包资源。 本窗口受根目录 [AGENTS.md](../../../AGENTS.md) 的公开仓库边界和 [LICENSE](../../../LICENSE) 约束。

开始前核对分支、公开 origin 和 .githooks 配置。只暂存本模块的公开文件，运行模块测试、python -B -m tools.check_public 和 git diff --cached --check。只向 origin 推送本窗口同名分支。禁止上传 AI 出招、训练代码、权重、私有数据与日志，禁止导入私有分支或跳过钩子。遇到混入先停止推送并交总控核对。

## 范围

- 维护 `liveboard/`、`windows_app.py` 及读屏、窗口、阵容和界面测试。`liveboard/session.py` 是实战记录，`pvp/session.py` 是离线对局。文字模拟器界面 `liveboard/text_arena.py` 和实战对照 `liveboard/reference.py` 使用现有接口，跨模块需求交总控。
- 先用离线截图、合成 HUD 或隔离测试窗口复现问题。测试时不要操纵用户实战。保留双方各六格、同名分侧、返场复用、连续帧确认和未核实标记。对方血量推算需区分净扣血、治疗与换宠。识别性能要区分首次、稳定帧、缓存命中和端到端耗时。
- 维护 `tests/liveboard/test_fastocr.py`、`tests/liveboard/test_liveboard.py`、`tests/liveboard/test_session.py`、`tests/liveboard/test_health.py`、`tests/liveboard/test_desktop.py`、`tests/liveboard/test_dock.py`、`tests/liveboard/test_windows.py`、`tests/liveboard/test_trial_desktop.py` 和 `liveboard/test_model.cjs`。不改精灵规则和正式打包配置。

## 验收

运行 `./tools/check_module.ps1`，脚本会在当前工作树编译 Windows OCR 并运行 Python 和 Node 测试。注明视觉样本、分辨率、误读、漏读和实机未测部分。如需候选 EXE，用本工作树的 `build_windows.ps1` 指定脚本输出的 Python 路径及本树内 `-DistPath .\build\preview`，仅总控替换正式包。提交后推送到 `origin/codex/liveboard`。
