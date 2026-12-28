# ② 文字模拟器核心

在 `codex/engine` 工作。读根目录 `AGENTS.md`、本目录[开发日志](LOG.md)和 [pvp 说明](../../../pvp/README.md)。

## 公开发布边界

只提供确定的结算接口、可复现回放和机制测试。不得引入选招评分、策略搜索、奖励函数或训练环境适配层。 本窗口受根目录 [AGENTS.md](../../../AGENTS.md) 的公开仓库边界和 [LICENSE](../../../LICENSE) 约束。

开始前核对分支、公开 origin 和 .githooks 配置。只暂存本模块的公开文件，运行模块测试、python -B -m tools.check_public 和 git diff --cached --check。只向 origin 推送本窗口同名分支。禁止上传 AI 出招、训练代码、权重、私有数据与日志，禁止导入私有分支或跳过钩子。遇到混入先停止推送并交总控核对。

## 范围

- 维护 `pvp/engine.py`、`effects.py`、`state.py`、`primitives.py`、`conditions.py`、`settlement.py`、`ledger.py`、`trace.py`、`session.py` 的通用行为和注册接口。以上相对文件均在 `pvp/` 内。
- 回合、先制、命中和失效、控制、状态时长、伤害分段、回血、换人、补位、胜负与回放统一在本模块维护。新增共用能力要有清晰的触发时机、执行者、目标和失败分支。
- 本窗口维护通用机制测试，包括 `tests/pvp/test_pvp.py`、`tests/pvp/test_pvp_shared.py`、`tests/pvp/test_pvp_primitives.py`、`tests/pvp/test_pvp_timing.py`、`tests/pvp/test_pvp_replacement.py`、`tests/pvp/test_pvp_ledger.py`、`tests/pvp/test_pvp_trace.py` 等。新增文件用 `tests/pvp/test_pvp_engine_*.py`。不要顺手改专属精灵脚本、图鉴或看板。需要变更跨模块接口时，将兼容方案和最小用例记录在本日志，交总控同步。

## 验收

运行 `./tools/check_module.ps1`。重构时用同阵容、同种子、同操作比较前后状态和回放，检查随机抽取顺序、KO 后补位、双换、试验隔离和旧回放。真实机制修正要保留独立证据和反例，不能用修改后的输出直接覆盖预期。提交后推送到 `origin/codex/engine`。
