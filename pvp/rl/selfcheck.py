"""Local readiness checks. Default is data-only. No retained weights or formal training."""
import argparse
from contextlib import redirect_stdout
from datetime import datetime
from importlib.util import find_spec
import io
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from training import SPLITS, Sampler
from .actions import ACTION_COUNT
from .artifacts import canonical, digest, manifest, write_json
from .season import Season


def audit_data(seed, *, training_only=False):
    spec = manifest(training_only=training_only)
    season = Season.load()
    if spec['season'] != season.fingerprint:
        raise ValueError('自检期间赛季表发生变化')
    groups, shares, result = set(), set(), {}
    for split in (('train',) if training_only else SPLITS):
        sampler = Sampler(standard_only=True, split=split)
        pool = []
        count = 0
        for entry in sampler.coverage():
            uid = entry['sprite_id']
            if entry['groups']:
                pool.append(uid)
            for gid in sampler.group_ids(uid):
                row = sampler.build(uid, gid)
                if row['tier'] != 'core' or gid in groups or shares.intersection(row['linked_share_ids']):
                    raise ValueError('分组发生重叠或混入待核配置')
                groups.add(gid)
                shares.update(row['linked_share_ids'])
                count += 1
        season.draw(Random(seed), pool, size=6)
        result[split] = dict(species=len(pool), groups=count)
    if not training_only and len(groups) != sum(
            e['groups'] for e in Sampler(standard_only=True).coverage()):
        raise ValueError('有首选配置未进入任何分组')
    key = 'training_fingerprint' if training_only else 'fingerprint'
    return dict(ready=True, groups=result, season_start=season.start.isoformat(),
                season_end=season.end.isoformat(),
                season_active=season.start <= datetime.now(season.start.tzinfo) < season.end,
                manifest=spec, **{key: digest(spec)},
                dependencies={m: find_spec(m) is not None for m in ('numpy', 'torch')})


def _fixture(net, device):
    """Four hand-written decisions exercise all heads, independent of real games."""
    import numpy as np
    import torch
    from .reports import encode_report

    def view(turn, hp, pct):
        return encode_report(dict(turn=turn, me=dict(uid=4950, hp=hp, max=1000),
                                  enemy=dict(uid=4422, pct=pct),
                                  skills=[dict(id=38566, pp=10), dict(id=29466, pp=4)],
                                  mask=[1, 1] + [0]*(ACTION_COUNT-2)))

    rows = np.asarray([[view(1, 900, 95), view(1, 800, 80)],
                       [view(2, 780, 60), view(2, 550, 70)]])
    with torch.no_grad():
        logits, value, _ = net(torch.as_tensor(rows, device=device))
        action = torch.tensor([[0, 1], [1, 0]], device=device)
        logp = logits.log_softmax(-1).gather(2, action[..., None]).squeeze(-1)
    return dict(rows=rows, action=action.cpu().numpy(), logp=logp.cpu().numpy(),
                value=value.cpu().numpy(), valid=np.ones((2, 2), dtype=bool),
                reward=np.asarray([[0., 0.], [1., -1.]], dtype=np.float32),
                outcome=np.array([1, -1], dtype=np.int8), split='train')


def _same(a, b):
    import torch

    if type(a) is not type(b):
        return False
    if isinstance(a, torch.Tensor):
        return torch.equal(a.cpu(), b.cpu())
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return a == b


def check_torch(seed, device, *, optimize):
    import torch
    from .inference import Predictor
    from .optimize import ppo
    from .runtime import Learner, Metrics, config, configure, read_state, run_lock
    from .train import DEFAULTS

    configure(device, 1, seed)
    hp = dict(DEFAULTS, device=device, seed=seed, batch=2, episodes=2, epochs=1, snapshot=1)
    settings = config(hp, {'purpose': 'smoke'})
    learner = Learner(settings)
    sample = _fixture(learner.policy, device)
    if optimize:
        before = learner.policy.memory.weight_ih_l0.detach().clone()
        stats = ppo(learner.policy, learner.optim, sample, epochs=1, batch=2, device=device)
        if stats['batches'] != 1 or torch.equal(before, learner.policy.memory.weight_ih_l0):
            raise RuntimeError('合成检查未完成一次有效更新')
        learner.updates, learner.steps = 1, 4
        learner.history.record(0, sample['outcome'])
        learner.history.add(learner.policy, 1)
    with TemporaryDirectory(prefix='seer-selfcheck-') as name, run_lock(Path(name), False):
        path = Path(name)
        log = Metrics(path)
        with redirect_stdout(io.StringIO()):
            log.emit(event='synthetic-check', steps=learner.steps)
        learner.save(path, log)
        expected = learner.rng.getrandbits(63), torch.rand(4, device=device)
        restored = Learner(settings, state=read_state(path/'state.pt'))
        observed = restored.rng.getrandbits(63), torch.rand(4, device=device)
        if (not _same(learner.policy.state_dict(), restored.policy.state_dict())
                or not _same(learner.optim.state_dict(), restored.optim.state_dict())
                or not _same(learner.history.entries, restored.history.entries)
                or not _same(expected, observed)):
            raise RuntimeError('模型、优化器、对手历史或随机状态未能复现')
        model = Predictor.from_checkpoint(path/'policy.pt', device=device)
        if model.trained or model.purpose != 'smoke':
            raise RuntimeError('合成检查的权重不能用于展示胜率')
        decision = model.predict(sample['rows'][0, 0])
        if not decision.probabilities or any(decision.probabilities[2:]):
            raise RuntimeError('非法动作概率未归零')
    return dict(torch=str(torch.__version__), device=device, checkpoint_restored=True,
                optimizer_steps=learner.updates, synthetic_decisions=4, retained_weights=False,
                parameters=sum(p.numel() for p in learner.policy.parameters()))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=47)
    parser.add_argument('--torch', action='store_true', help='增加不更新参数的前向和保存恢复测试')
    parser.add_argument('--optimizer-smoke', action='store_true', help='只对合成的四步检查一次优化')
    parser.add_argument('--device', choices=('cpu', 'cuda', 'mps'), default='cpu')
    parser.add_argument('--output', type=Path)
    a = parser.parse_args(argv)
    if not 0 <= a.seed < 2**63:
        parser.error('种子需要非负 63 位整数')
    result = audit_data(a.seed)
    if a.torch or a.optimizer_smoke:
        result['runtime'] = check_torch(a.seed, a.device, optimize=a.optimizer_smoke)
    if a.output:
        write_json(a.output, result)
    print(canonical(result))
    return result


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, ImportError) as error:
        raise SystemExit(str(error)) from error
