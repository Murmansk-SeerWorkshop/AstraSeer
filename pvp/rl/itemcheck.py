"""定向检查四种药剂的合法性、实际结算和训练信号。仅运行标准 train 练习局。"""
import argparse
from pathlib import Path
import sys

from . import preflight, train
from .actions import ACTION_COUNT, INVENTORY_MODES, ITEM_IDS, ITEM_START
from .artifacts import PACKAGE, canonical, source_hash, write_json
from .inference import Predictor
from .item_scenarios import CASES, branch, conditions, coverage_distribution, discover, restore
from .reports import encode_report
from .selfcheck import audit_data
from .trainability import _CAPABILITIES

_LABELS = dict(healthy='健康', hp='受伤', pp='PP 不足', control='受控',
               ailment='非控制异常', stages='能力下降')
_NEEDS = dict(_LABELS, ailment='有异常（含控制）')


def _probabilities(predictor, history):
    """Replay the same single-side history both as live reports and as one GRU sequence."""
    import numpy as np
    import torch
    prior = None
    for report in history:
        before = prior
        prediction = predictor.predict(report, prior)
        prior = prediction.state
    probs = prediction.probabilities
    mask = np.asarray(history[-1]['mask'], dtype=bool)
    if (probs is None or len(probs) != ACTION_COUNT or not np.isclose(sum(probs), 1.)
            or np.asarray(probs)[~mask].any()):
        raise ValueError('单侧推理未输出合法的十四槽概率')
    rows = np.stack([encode_report(r) for r in history])
    x = torch.as_tensor(rows, device=predictor.device)[:, None, :]
    logits, *_ = predictor.net.predict_all(x)
    observed = logits[-1, 0].softmax(-1).cpu().numpy()
    if not np.allclose(probs, observed, atol=1e-5, rtol=1e-5):
        raise ValueError('逐报推理与 GRU 整段重算的出招概率不一致')
    return list(probs), before


def _compare(name, plan, predictor):
    arena, history = restore(plan)
    row = arena.observe(plan.side)
    probabilities, before = _probabilities(predictor, history)
    disabled, no_stock = restore(plan, with_items=False)
    empty_probs, _ = _probabilities(predictor, no_stock)
    if (any(empty_probs[ITEM_START:]) or any(no_stock[-1]['mask'][ITEM_START:])
            or any(coverage_distribution(disabled.observe(plan.side))[ITEM_START:])):
        raise ValueError('库存为零时仍能选到药剂')
    partial = dict(history[-1])
    del partial['inventory']
    if (predictor.predict(partial, before).probabilities is not None
            or coverage_distribution(encode_report(partial)) is not None):
        raise ValueError('库存不明的药剂动作表被当成了可靠指令')

    ref = branch(plan, plan.reference[plan.side])
    # Use all four as negative controls on an intact front. For status checks
    # also try the other cleanser, which targets a different kind of impairment.
    if name == 'healthy':
        candidates = range(ITEM_START, ACTION_COUNT)
    elif name in ('control', 'stages'):
        candidates = sorted(_CAPABILITIES['control'] | _CAPABILITIES['stages'])
    else:
        candidates = sorted(_CAPABILITIES[name])
    items = {}
    for i in candidates:
        result = branch(plan, i)
        result['outcome_delta'] = result['outcome'] - ref['outcome']
        result['public_change_delta'] = round(result['public_change'] - ref['public_change'], 8)
        items[str(ITEM_IDS[i-ITEM_START])] = result
    return dict(seed=plan.seed, side=plan.side, prefix_steps=len(plan.prefix), turn=history[-1]['turn'],
                needs=sorted(conditions(row)), reference=ref, items=items,
                policy_probabilities=probabilities, exploration_probabilities=list(coverage_distribution(row)),
                no_stock_masked=True, unknown_inventory_outcome_only=True)


def _coverage(cases):
    missing = []
    for name in CASES:
        case = cases.get(name)
        if case is None:
            missing.append(f'未找到{_LABELS[name]}的可达局面')
            continue
        for key, result in case['items'].items():
            if not result['consumed']:
                missing.append(f'{_LABELS[name]}时 {key} 未扣库存')
            elif name == 'healthy':
                if any(result['gains'].values()):
                    missing.append(f'健康对照中的 {key} 仍发生了药效变化')
            elif result['slot'] in _CAPABILITIES[name] and not result['gains'][name]:
                missing.append(f'{_LABELS[name]}时 {key} 未观察到对应收益')
            elif result['slot'] not in _CAPABILITIES[name] and result['gains'][name]:
                missing.append(f'{_LABELS[name]}时 {key} 出现额外变化，需复核结算')
    return missing


def _batch(a, seed, version, positions):
    import torch
    from .preview import simulation

    # Always dry-run. Reuse the exact trainer's selection, inventory and opponent draw.
    flags = ['--purpose', 'quick', '--seed', str(seed), '--device', a.device,
             '--workers', str(a.workers), '--episodes', str(a.episodes), '--inventory', a.inventory]
    if a.model:
        flags.extend(('--initial', str(a.model)))
    args = preflight.arguments(flags)
    hp = train._resolve(args, None)
    learner, _, _, _ = train.prepare(args, hp, None, training_fingerprint=version)
    weights = {k: t.detach().cpu().clone() for k, t in learner.policy.state_dict().items()}
    with torch.inference_mode():
        simulated, _, _ = simulation(learner, hp, a.workers)
        predictor = Predictor(learner.policy)
        cases = {name: _compare(name, pos, predictor) for name, pos in positions.items()}
    if any(not torch.equal(weights[k], t.cpu()) for k, t in predictor.net.state_dict().items()):
        raise ValueError('药剂预检期间网络权重发生变化')
    identity = dict(trainer=learner.config['trainer'], purpose=predictor.purpose,
                    model_sha256=predictor.checkpoint_sha256)
    return identity, simulated, cases


def _counts(seed, simulated):
    signals = simulated['forward']['choice_signal']
    items = {str(key): signals['slots'][i] for i, key in enumerate(ITEM_IDS, ITEM_START)}
    needed = {k: dict(vals, effective=simulated['effects'][k]['effective'])
              for k, vals in signals['at_need'].items()}
    return dict(seed=seed, opponent=simulated['opponent'], games=simulated['games'],
                items=items, at_need=needed)


def _aggregate(batches):
    def totals(section, columns):
        return {key: {field: sum(b[section][key][field] for b in batches) for field in columns}
                for key in batches[0][section]}

    common = ('n', 'positive', 'negative')
    return dict(batches=batches, games=sum(b['games'] for b in batches),
                items=totals('items', common),
                at_need=totals('at_need', (*common, 'available', 'effective')))


def _check(a):
    if a.batches < 1 or a.seed < 0 or a.seed+a.batches > 2**63:
        raise ValueError('采样批数须为正，种子范围须符合非负 63 位整数')
    version = audit_data(a.seed, training_only=True)['training_fingerprint']
    positions = discover(a.seed, a.search_openings, a.search_steps)
    identity, simulated, cases = _batch(a, a.seed, version, positions)
    counts = [_counts(a.seed, simulated)]
    for seed in range(a.seed+1, a.seed+a.batches):
        observed, batch, _ = _batch(a, seed, version, {})
        if observed != identity:
            raise ValueError('训练程序或指定模型在采样期间发生变化')
        counts.append(_counts(seed, batch))
    if version != audit_data(a.seed, training_only=True)['training_fingerprint']:
        raise ValueError('药剂预检期间规则或训练配置发生变化')
    incomplete = _coverage(cases)
    warnings = list(incomplete)
    signals = _aggregate(counts)
    for key, entry in signals['items'].items():
        if not entry['positive'] and not entry['negative']:
            warnings.append(f'未观察到 {key} 的非零自主选择信号。')
    for name, entry in signals['at_need'].items():
        if not entry['n']:
            warnings.append(f'{_NEEDS[name]}时有 {entry["available"]} 个可选时点，未选对应药。')
    diagnostics = source_hash([PACKAGE/name for name in
                               ('itemcheck.py', 'item_scenarios.py', 'preview.py', 'trainability.py')])
    return dict(format='seer-item-check/1', split='train', device=a.device, workers=a.workers,
                seed=a.seed, search_openings=a.search_openings, search_steps=a.search_steps,
                training_fingerprint=version, diagnostic=diagnostics, **identity,
                optimizer_steps=0, weight_files_written=0, parameters_unchanged=True,
                sample_inventory=a.inventory, scenario_inventory='practice', continuation='balanced',
                coverage_complete=not incomplete, cases=cases, simulation=simulated,
                sample_summary=signals, warnings=warnings)


def arguments(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model', type=Path, help='可信的本地 policy.pt，默认使用固定种子初始化的临时网络')
    p.add_argument('--seed', type=int, default=train.DEFAULTS['seed'])
    p.add_argument('--device', choices=('cpu', 'mps', 'cuda'), default=train.DEFAULTS['device'])
    p.add_argument('--workers', type=int, default=1)
    p.add_argument('--episodes', type=int, default=8, help='独立的正常采样批量，默认 8 局')
    p.add_argument('--batches', type=int, default=1, help='连续种子下各自独立的冻结采样批数')
    p.add_argument('--inventory', choices=INVENTORY_MODES, default='practice',
                   help='仅影响独立采样，定向对照始终采用练习库存')
    p.add_argument('--search-openings', type=int, default=8, help='寻找局面时检查的训练开局数')
    p.add_argument('--search-steps', type=int, default=6, help='每个开局查找的决策步数')
    p.add_argument('--output', type=Path, help='可选本地 JSON 摘要，拒绝覆盖')
    return p.parse_args(argv)


def summary(result):
    lines = ['标准训练组药剂预检完成，未优化或保存权重。']
    for name, case in result['cases'].items():
        options = list(case['items'].values())
        consumed = sum(b['consumed'] for b in options)
        if name == 'healthy':
            change = f"观察到即时收益 {sum(any(b['gains'].values()) for b in options)} 次"
        else:
            change = f"目标状态改善 {sum(b['gains'][name] > 0 for b in options)} 次"
        better = sum(b['outcome_delta'] > 0 for b in options)
        worse = sum(b['outcome_delta'] < 0 for b in options)
        lines.append(f"{_LABELS[name]}时尝试 {len(options)} 种药，实际消耗 {consumed} 次，{change}，"
                     f"固定策略续局后结局改善 {better} 次、变差 {worse} 次。")
    simulation = result['sample_summary']
    terms = simulation['items'].values()
    lines.append(f"独立采样 {simulation['games']} 局，药剂自主选择 {sum(v['n'] for v in terms)} 次，"
                 f"其中出招项非零 {sum(v['positive'] + v['negative'] for v in terms)} 次。")
    for name, values in simulation['at_need'].items():
        lines.append(f"{_NEEDS[name]}时可自主选对应药 {values['available']} 步，"
                     f"实际自主选择 {values['n']} 次，出招项为正 {values['positive']} 次、"
                     f"为负 {values['negative']} 次。")
    lines.append('对照仅用于排查规则和覆盖，未将干预动作、局部收益或续局结果用作训练标签。')
    lines.extend('提醒　'+msg for msg in result['warnings'])
    return '\n'.join(lines)


def main(argv=None):
    a = arguments(argv)
    try:
        if a.output and (a.output.exists() or a.output.suffix.lower() in ('.pt', '.pth', '.safetensors')):
            raise ValueError('摘要路径已存在或与权重文件类型冲突')
        report = _check(a)
        if a.output:
            write_json(a.output, report)
    except preflight._ERRORS as error:
        message = preflight._message(error)
        print(canonical(dict(format='seer-item-check/1', error=message)))
        print('药剂预检失败，'+message, file=sys.stderr)
        return 1
    print(canonical(report))
    print(summary(report), file=sys.stderr)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
