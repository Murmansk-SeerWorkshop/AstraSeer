"""训练前只读检查。使用训练参数预览一批，绝不更新参数或保存模型。"""
from pathlib import Path
import sys

from . import train
from .artifacts import canonical, write_json
from .diagnose import _latency, quality_warnings
from .env import Arena
from .input_quality import visible_inputs
from .runtime import check_directory, console_config, read_state
from .selfcheck import audit_data

_ERRORS = (OSError, ImportError, ValueError, TypeError, KeyError, IndexError,
           ArithmeticError, RuntimeError, EOFError)


def arguments(argv):
    parser = train.argument_parser(preview=True, description=__doc__)
    parser.add_argument('--reports', type=Path, help='仅用于统计缺失率的单侧可见战报 JSONL')
    parser.add_argument('--iterations', type=int, default=20, help='预热后的单帧延时测量次数')
    parser.add_argument('--output', type=Path, dest='summary', help='可选 JSON 摘要，须放在 RUN 之外')
    parser.epilog = 'RUN 可省略，恢复时必填。默认预览下一批，目标多大也只采一批。'
    a = parser.parse_args(argv)
    a.dry_run = True
    if not a.resume and a.updates is None:
        a.updates = 1
    return a


def _destination(a):
    if a.summary:
        summary = a.summary.resolve()
        if a.output:
            run = a.output.resolve()
            if summary.is_relative_to(run) or run.is_relative_to(summary):
                raise ValueError('预检摘要须放在独立的训练目录之外')
        if (summary.exists() or summary.suffix.lower() in ('.pt', '.pth', '.safetensors')
                or any(p and p.resolve() == summary for p in (a.reports, a.demonstrations, a.initial))):
            raise ValueError('摘要文件路径已占用或与输入、权重路径冲突')


def _gaps(actual, expected):
    """Signed difference of observed missing rates. Never score raw reports."""
    return {field: round(entry['fraction'] - expected['missing'][field]['fraction'], 6)
            for field, entry in actual['missing'].items()}


def _quality(report):
    warnings = report['warnings']
    visible = report['reports']
    warnings.extend(quality_warnings(report['data'], report['sampling'], report['human'], visible))
    if not report['scope']['directory_checked']:
        warnings.append('未指定 RUN，尚未检查训练目录。')
    if report['config']['provenance']['purpose'] == 'quick':
        warnings.append('计划使用 quick 快速实验用途，权重不能用于正式预测或评测。')
    if not report['hyperparameters']['sparse_weight']:
        warnings.append('已关闭血条视角辅助损失。仅有少量可见字段时需单独验证结局预测。')
    if report['scope']['heldout_identities']:
        warnings.append('联合示范中的留出行仅核对来源、局号及分组。完整语料还需通过整局验收。')
    if report['uncommitted_metrics_bytes']:
        warnings.append('指标有未提交尾部，正式恢复会保留副本并回到检查点。预检未改动文件。')
    if report['simulation']:
        warnings.append('仅预览一个对手批次，不能从这些胜平负标签判断模型水平。')
        if report['pending_imitation']:
            warnings.append('尚有模仿轮次，模拟使用当前冻结策略。正式模仿后的选择与抽样将会变化。')
    for name, desc in (('simulation', '训练模拟'), ('human', '人工训练视角')):
        source = report[name]
        if not source:
            continue
        if visible:
            report['input_gaps'][name] = _gaps(visible, source['inputs'])
            report['input_gaps'][name+'_bars'] = _gaps(visible, source['bars'])
            if any(v > 0 for v in report['input_gaps'][name].values()):
                warnings.append(desc+'与可见战报的输入完整度不同，详见 input_gaps 分字段缺失率差。')
        missing = [k for k, n in source['outcomes'].items() if not n]
        if missing:
            warnings.append(desc+'缺少结局类别 '+', '.join(missing)+'。')
        unseen = [str(s['index']) for s in source['slots'] if not s['legal']]
        unused = [str(s['index']) for s in source['slots'] if s['legal'] and not s['selected']]
        if unseen:
            warnings.append(desc+'未出现合法槽位 '+', '.join(unseen)+'。')
        if unused:
            warnings.append(desc+'已合法但未选择的槽位有 '+', '.join(unused)+'。')
        control = source['effects']['control']
        if not control['effective']:
            warnings.append(f"{desc}受控 {control['needed']} 步，可用解控药 {control['available_at_need']} 步，"
                            f"其中选择 {control['chosen_at_need']} 次。未观察到成功解控。")


def _message(error):
    if isinstance(error, OSError):
        return error.strerror or '文件或进程操作失败'
    return str(error) or type(error).__name__


def check(a):
    result = dict(format='seer-training-preflight/1', split='train', blockers=[], warnings=[],
                  optimizer_steps=0, weight_files_written=0, parameters_unchanged=None,
                  simulation=None, sampling=None, throughput=None, human=None, reports=None,
                  input_gaps={}, training_opponent_percent=dict(train.OPPONENT_PERCENT),
                  scope=dict(directory_checked=False, heldout_identities=0, evaluation=False))
    phase = '目录'
    try:
        if a.resume and not a.output:
            raise ValueError('--resume 需要明确指定原训练目录 RUN')
        if a.output:
            check_directory(a.output, a.resume)
            result['scope']['directory_checked'] = True
        phase = '断点'
        state = read_state(a.output/'state.pt') if a.resume else None
        phase = '训练参数'
        if a.updates is None:
            a.updates = state['updates'] + 1
        hp = train._resolve(a, state, require_progress=True)
        if a.iterations < 1:
            raise ValueError('延时测量次数须为正整数')
        result.update(target=a.updates, hyperparameters=hp, workers=a.workers, save_every=a.save_every)
        phase = '训练配置与赛季'
        data = result['data'] = audit_data(hp['seed'], training_only=True)
        phase = '运行环境'
        missing = [name for name, ok in data['dependencies'].items() if not ok]
        if missing:
            raise ValueError('缺少训练依赖 '+', '.join(missing))
        import torch
        from . import preview
        phase = '设备、训练来源与断点一致性'
        learner, games, logs, heldout = train.prepare(
            a, hp, state, training_fingerprint=data['training_fingerprint'])
        result['scope']['heldout_identities'] = heldout
        result.update(config=console_config(learner.config), updates=learner.updates,
                      imitation_epochs=learner.imitation_epochs,
                      pending_imitation=hp['imitate'] - learner.imitation_epochs,
                      uncommitted_metrics_bytes=logs.uncommitted_bytes)
        del state
        if a.reports:
            try:
                result['reports'] = visible_inputs(a.reports)
            except _ERRORS as error:
                result['warnings'].append('可见战报不可用，已跳过统计。'+_message(error))
        net = learner.policy
        result['parameters'] = sum(p.numel() for p in net.parameters())
        before = {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}
        try:
            phase = '单侧推理'
            arena = Arena(hp['seed'], split='train', inventory=hp['inventory'])
            arena.reset()
            result['latency_ms'] = _latency(net, arena.report(0), a.iterations)
            if games:
                phase = '人工示范前向与回放'
                result['human'] = preview.human(net, games, hp)
            if learner.updates < a.updates:
                phase = 'PPO 采样、前向与回放'
                result['simulation'], result['sampling'], result['throughput'] = preview.simulation(
                    learner, hp, a.workers)
        finally:
            result['parameters_unchanged'] = all(
                torch.equal(before[k], v.cpu()) for k, v in net.state_dict().items())
        phase = '版本与只读性'
        if not result['parameters_unchanged']:
            raise RuntimeError('预检期间模型参数发生变化')
        if audit_data(hp['seed'], training_only=True)['training_fingerprint'] != data['training_fingerprint']:
            raise ValueError('预检期间训练配置、规则或赛季发生变化')
        _quality(result)
    except _ERRORS as error:
        result['blockers'].append(phase+'检查失败，'+_message(error))
    return result


def summary(report):
    lines = ['训练预检'+('阻塞' if report['blockers'] else '通过')+'，未优化、未保存权重。']
    for key, name in (('simulation', '训练模拟'), ('human', '人工示范')):
        source = report.get(key)
        if not source:
            continue
        counts = source['outcomes']
        actions = source['actions']
        effects = source['effects']
        lines.extend((
            f"{name}共 {source['games']} 局，{source['inputs']['observations']} 步，"
            f"自主 {source['inputs']['voluntary']} 步。按视角统计胜 {counts['win']}、"
            f"平 {counts['draw']}、负 {counts['loss']}。",
            f"换人 {actions['switch']['selected']}，补位 {actions['replacement']['selected']}，"
            f"等待 {actions['wait']['selected']}，选药 {actions['item']['selected']}。"
            f"药剂阶段回血 {effects['hp']['effective']} 次，回 PP {effects['pp']['effective']} 次，"
            f"解控 {effects['control']['effective']} 次，解除弱化 {effects['stages']['effective']} 次。"))
    if report.get('throughput'):
        speed = report['throughput']['steps_per_second']
        lines.append(f"采样每秒 {speed} 步，单侧完整观测推理 P95 为 {report['latency_ms']['full']['p95']} 毫秒。")
    lines.extend('阻塞项　'+item for item in report['blockers'])
    lines.extend('提醒　'+item for item in report['warnings'])
    return '\n'.join(lines)


def main(argv=None):
    a = arguments(argv)
    try:
        _destination(a)
    except _ERRORS as error:
        result = dict(format='seer-training-preflight/1', blockers=[_message(error)], warnings=[],
                      optimizer_steps=0, weight_files_written=0)
    else:
        result = check(a)
        if a.summary:
            try:
                write_json(a.summary, dict(result, ready=not result['blockers']))
            except _ERRORS as error:
                result['blockers'].append('预检报告写入失败，'+_message(error))
    result['ready'] = not result['blockers']
    print(canonical(result))
    print(summary(result), file=sys.stderr)
    return int(not result['ready'])


if __name__ == '__main__':
    raise SystemExit(main())
