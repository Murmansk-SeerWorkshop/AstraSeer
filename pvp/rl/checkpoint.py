"""Inspect a committed run and, on request, recover a policy without another update."""
import argparse
from io import BytesIO
from pathlib import Path

from .artifacts import canonical, fingerprint, read_snapshot
from .runtime import Learner, Metrics, config, configure, read_state
from .train import validate_hyperparameters


def _matches(policy, state):
    import torch

    settings = state['config']
    expected = dict(updates=state['updates'], imitation_epochs=state['imitation_epochs'],
                    provenance=settings['provenance'], fingerprint=settings['fingerprint'])
    return (policy.metadata == expected
            and all(torch.equal(state['model'][key], t) for key, t in policy.state_dict().items()))


def inspect_checkpoint(folder, destination=None):
    """Use the exact restore checks. No writer lock, log repair, stepping or auto-export."""
    from .model import PURPOSES, export, load_policy

    folder = Path(folder)
    if destination is not None and Path(destination).exists():
        raise FileExistsError(destination)
    raw, checksum = read_snapshot(folder/'state.pt')
    state = read_state(BytesIO(raw))
    del raw
    saved = state['config']
    hp, provenance = saved['hyperparameters'], saved['provenance']
    validate_hyperparameters(hp)
    if provenance.get('purpose') not in PURPOSES or config(hp, provenance) != saved:
        raise ValueError('检查点用途、规则、程序或运行环境不兼容')
    logs = Metrics(folder, state['metrics'], dry_run=True, expected=state)
    configure(hp['device'], hp['threads'], hp['seed'])
    learner = Learner(saved, state=state)
    result = dict(format='seer-checkpoint-inspection/1', state_sha256=checksum,
                  fingerprint=saved['fingerprint'], purpose=provenance['purpose'],
                  updates=learner.updates, steps=learner.steps, imitation_epochs=learner.imitation_epochs,
                  metric_prefix=logs.prefix(), uncommitted_bytes=logs.uncommitted_bytes,
                  snapshots=len(learner.history.entries), policy_status='missing')
    current = folder/'policy.pt'
    if current.exists():
        try:
            published = load_policy(current)
        except (ValueError, OSError):
            result['policy_status'] = 'invalid'
        else:
            result['policy_status'] = 'current' if _matches(published, state) else 'different'
            result['policy_sha256'] = published.checkpoint_sha256
    if saved['fingerprint'] != fingerprint():
        raise ValueError('检查期间规则或数据发生变化')
    if destination is not None:
        export(destination, learner.policy, updates=learner.updates,
               imitation_epochs=learner.imitation_epochs, provenance=provenance)
        recovered = load_policy(destination)
        if not _matches(recovered, state):
            raise ValueError('重新加载的导出权重与断点不一致')
        result['export_sha256'] = recovered.checkpoint_sha256
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, help='包含 state.pt 与 metrics.jsonl 的训练目录')
    parser.add_argument('--export', type=Path, help='可选，完整核对后写入一个新策略文件')
    args = parser.parse_args(argv)
    result = inspect_checkpoint(args.folder, args.export)
    print(canonical(result))
    return result


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, ImportError) as error:
        raise SystemExit(str(error)) from error
