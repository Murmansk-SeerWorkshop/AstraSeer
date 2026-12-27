# ② 文字模拟器核心

在 `codex/engine` 工作。读根目录 `AGENTS.md`、本目录[开发日志](LOG.md)和 [pvp 说明](../../../pvp/README.md)。

## 范围

- 维护 `pvp/engine.py`、`effects.py`、`state.py`、`primitives.py`、`conditions.py`、`settlement.py`、`ledger.py`、`trace.py`、`session.py` 的通用行为和注册接口。以上相对文件均在 `pvp/` 内。旧版 `legacy/` 目录中的 `arena.py`、`effects.py` 和 `learn.py` 不参与这条开发线。
- 回合、先制、命中和失效、控制、状态时长、伤害分段、回血、换人、补位、胜负与回放统一在本模块维护。新增共用能力要有清晰的触发时机、执行者、目标和失败分支。
- 本窗口维护通用机制测试，包括 `tests/pvp/test_pvp.py`、`tests/pvp/test_pvp_shared.py`、`tests/pvp/test_pvp_primitives.py`、`tests/pvp/test_pvp_timing.py`、`tests/pvp/test_pvp_replacement.py`、`tests/pvp/test_pvp_ledger.py`、`tests/pvp/test_pvp_trace.py` 等。新增文件用 `tests/pvp/test_pvp_engine_*.py`。不要顺手改专属精灵脚本、图鉴或看板。需要变更跨模块接口时，将兼容方案和最小用例记录在本日志，交总控同步。

## 验收

运行 `./tools/check_module.ps1`。重构时用同阵容、同种子、同操作比较前后状态和回放，检查随机抽取顺序、KO 后补位、双换、试验隔离和旧回放。真实机制修正要保留独立证据和反例，不能用修改后的输出直接覆盖预期。提交后推送到 `origin/codex/engine`。
