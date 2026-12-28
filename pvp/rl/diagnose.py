"""Measure the training inputs and rollout path without an optimizer or an evaluation."""
import argparse
from collections import Counter
from pathlib import Path
import platform
from time import perf_counter

from .actions import DEFAULT_INVENTORY, INVENTORY_MODES
from .artifacts import canonical, fingerprint, write_json
from .baselines import BASELINES
from .env import Arena
from .eval import schedule
from .inference import Predictor
from .input_quality import Inputs, human_inputs, visible_inputs
from .runtime import configure
from .selfcheck import audit_data
from .train import OPPONENT_PERCENT


class Openings:
    """Count each distinct seed once. Referee data never enters the actor."""
    def __init__(self, arena):
        self.inventory = arena.inventory
        self.season = arena.season
        self.species = {uid: 0 for uid in arena.pool if arena.season.allows([uid])}
        self.unavailable = [r['sprite_id'] for r in arena.sampler.coverage()
                            if r['sprite_id'] not in self.species]
        self.single_build = sum(len(arena.sampler.group_ids(uid)) == 1 for uid in self.species)
        self.groups = {gid: 0 for uid in self.species for gid in arena.sampler.group_ids(uid)}
        self.pairs = 0
        self.stock = Counter()

    def check(self, plan, rows):
        import numpy as np
        for i in range(0, len(plan), 2):
            seed, seat = plan[i]
            if seat != 0 or plan[i+1] != (seed, 1):
                raise ValueError('诊断开局没有按种子独立换边')
            arena = Arena(seed, split='train', inventory=self.inventory, season=self.season)
            expected = arena.reset()
            if not np.array_equal(rows[i:i+2], expected):
                raise ValueError('换边后的策略开局与独立重算的两侧观测有差异')
            self.record(arena)

    def record(self, arena):
        for side, name in enumerate(('left', 'right')):
            for member, gid in zip(arena.setup[name], arena.group_ids[side], strict=True):
                self.species[member['uid']] += 1
                self.groups[gid] += 1
        self.pairs += 1
        counts = [v for stock in arena.setup.get('inventory', []) for v in stock.values()]
        mode = 'none' if not any(counts) else 'all_one' if all(v == 1 for v in counts) else 'other'
        self.stock[mode] += 1

    def report(self):
        return dict(matched_openings=self.pairs, stock=dict(self.stock),
                    eligible_species=len(self.species), eligible_groups=len(self.groups),
                    unavailable_species=self.unavailable, single_build_species=self.single_build,
                    sampled_species=sum(n > 0 for n in self.species.values()),
                    sampled_groups=sum(n > 0 for n in self.groups.values()),
                    species_slots={str(k): v for k, v in self.species.items()},
                    group_frequency={str(k): v for k, v in Counter(self.groups.values()).items()})


def _latency(net, report, iterations):
    """One serialized client prediction including encoding, GRU and device transfer."""
    import numpy as np
    result = dict(warmup=5, iterations=iterations)
    minimal = dict(turn=report['turn'], me={k: report['me'][k] for k in ('uid', 'hp', 'max')},
                   enemy={k: report['enemy'][k] for k in ('uid', 'pct')})
    for name, row in (('full', report), ('bars', minimal)):
        predictor = Predictor(net, view=name)
        state = None
        timings = []
        for _ in range(iterations + result['warmup']):
            start = perf_counter()
            result_row = predictor.predict(row, state)
            timings.append(1000 * (perf_counter() - start))
            state = result_row.state
            if (name == 'bars') != (result_row.probabilities is None):
                raise ValueError('策略在简化视角给出动作或丢弃了完整动作表')
        samples = timings[result['warmup']:]
        result[name] = {f'p{p}': round(float(np.percentile(samples, p)), 4)
                        for p in (50, 95)}
        result[name]['maximum'] = round(max(samples), 4)
    return result


def _simulate(a, net, arena):
    import torch
    from .model import bar_only
    from .rollout import play
    from .vector import Vector

    full, bars = Inputs(labeled=True), Inputs()
    openings = Openings(arena)
    opponent = net if a.against == 'self' else a.against
    trajectory_time = padding = steps = 0
    workers = min(a.workers, 2*min(a.pairs, a.batch))
    transports = set()
    with Vector(workers) as group:
        for start in range(0, a.pairs, a.batch):
            plan = schedule(a.seed+start, min(a.batch, a.pairs-start))
            started = perf_counter()
            _, data = play(group, net, plan, opponent, split='train', inventory=a.inventory,
                           season=arena.season, sample=True)
            trajectory_time += perf_counter() - started
            transports.add(group.transport)
            openings.check(plan, data['rows'][0])
            valid = data['valid']
            if not valid[0].all() or (valid[1:] & ~valid[:-1]).any():
                raise ValueError('对局在终局填充之后再次产生决策')
            rows = data['rows'][valid]
            steps += len(rows)
            padding += int((~valid).sum())
            for row, action in zip(rows, data['action'][valid], strict=True):
                full.add(row, int(action))
            for row in bar_only(torch.from_numpy(rows)).numpy():
                bars.add(row)
    simulation = dict(games_by_side=[a.pairs, a.pairs], against=a.against,
                      full=full.report(), bars=bars.report())
    throughput = dict(workers=workers, batch_pairs=a.batch, steps=steps,
                      encoder=group.backend, transports=sorted(transports),
                      padding_steps=padding, padding_fraction=round(padding/(steps+padding), 6),
                      seconds=round(trajectory_time, 6), steps_per_second=round(steps/trajectory_time, 2))
    return simulation, openings.report(), throughput


def quality_warnings(data, pool, human, reports):
    messages = []
    if not data['season_active']:
        messages.append('赛季快照在本机当前时间未生效或已经过期，正式使用前需复核分组。')
    if pool and pool['unavailable_species']:
        messages.append('部分标准精灵没有本分组可选配置，不能将这批结果外推到全部标准精灵。')
    if pool and pool['single_build_species']:
        messages.append('部分精灵仅有一个训练配置。模型可能凭精灵编号记住面板，需要用独立配置检验。')
    if pool and pool['sampled_groups'] < pool['eligible_groups']:
        messages.append('这批开局未覆盖所有可选的训练配置。')
    if human is None:
        messages.append('未提供已确认的人工示范，无法判断玩家选择分布。')
    else:
        if not human['inputs']['voluntary']:
            messages.append('已确认的人工视角没有自主选择，不能用于模仿出招。')
        if min(human['perspectives_by_side']) == 0:
            messages.append('人工示范仅覆盖一侧玩家，需复核角色偏差。')
        if human['sources'] == 1:
            messages.append('全部人工训练局来自同一来源。来源数不能替代独立玩家人数。')
    if reports is None:
        messages.append('没有可用的读屏战报，无法衡量实战输入缺失。')
    elif reports['missing']['mask']['count']:
        messages.append('部分读屏战报没有可靠的完整动作表，这些输入只能用于结局推理。')
    return messages


def _warnings(report):
    messages = quality_warnings(report['data'], report['sampling'], report['human'], report['reports'])
    if not report['simulation']['full']['voluntary']:
        messages.append('模拟批次没有自主选择，不能形成 PPO 策略梯度。')
    return messages


def arguments(argv):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model', type=Path, help='可选本地 policy.pt，默认以固定种子初始化临时网络')
    p.add_argument('--demonstrations', type=Path, help='全量已确认整局 JSONL，仅统计 train')
    p.add_argument('--reports', type=Path, help='无标签单侧战报，每行一个 encode_report 字典')
    p.add_argument('--pairs', type=int, default=4, help='独立训练开局数，每个种子对调座位')
    p.add_argument('--batch', type=int, default=4, help='每批模拟开局对数')
    p.add_argument('--iterations', type=int, default=50, help='每种视角预热后的延迟测量次数')
    p.add_argument('--seed', type=int, default=47)
    p.add_argument('--inventory', choices=INVENTORY_MODES, default=DEFAULT_INVENTORY)
    p.add_argument('--against', choices=(*BASELINES, 'self'), default='balanced')
    p.add_argument('--workers', type=int, default=1)
    p.add_argument('--threads', type=int, default=1)
    p.add_argument('--device', choices=('cpu', 'cuda', 'mps'), default='cpu')
    p.add_argument('--output', type=Path, help='可选 JSON 摘要，拒绝覆盖文件')
    a = p.parse_args(argv)
    if (min(a.batch, a.workers, a.threads, a.pairs, a.iterations) < 1
            or a.seed < 0 or a.seed+a.pairs > 2**63):
        p.error('对局对数、批量、线程、迭代次数须为正数，种子范围须符合非负 63 位整数')
    if a.output and a.output.exists():
        p.error('输出路径已被占用')
    return a


def main(argv=None):
    a = arguments(argv)
    import numpy as np
    import torch
    from .model import Policy, load_policy

    data = audit_data(a.seed)
    reports = visible_inputs(a.reports) if a.reports else None
    configure(a.device, a.threads, a.seed)
    arena = Arena(a.seed, split='train', inventory=a.inventory)
    arena.reset()
    net = load_policy(a.model, device=a.device) if a.model else Policy().to(a.device).eval()
    human = human_inputs(a.demonstrations, getattr(net, 'metadata', None)) if a.demonstrations else None
    weights = {key: t.detach().cpu().clone() for key, t in net.state_dict().items()}
    with torch.inference_mode():
        latency = _latency(net, arena.report(0), a.iterations)
        simulation, sampling, throughput = _simulate(a, net, arena)
    if any(not torch.equal(weights[key], t.cpu()) for key, t in net.state_dict().items()):
        raise RuntimeError('诊断发现模型参数发生变化')
    if fingerprint() != data['fingerprint']:
        raise ValueError('诊断期间规则或配置发生变化，请在同一个版本下重跑')
    runtime = dict(torch=str(torch.__version__), numpy=str(np.__version__),
                   python=platform.python_version(), platform=platform.system()+'-'+platform.machine(),
                   device=a.device, threads=a.threads)
    result = dict(format='seer-training-diagnostics/1', split='train', seed=a.seed, data=data,
                  model_sha256=net.checkpoint_sha256 if a.model else None, purpose=Predictor(net).purpose,
                  parameters=sum(p.numel() for p in net.parameters()), parameters_unchanged=True,
                  optimizer_steps=0, inventory=a.inventory, runtime=runtime, reports=reports, human=human,
                  simulation=simulation, sampling=sampling, throughput=throughput, latency_ms=latency,
                  training_opponent_percent=dict(OPPONENT_PERCENT))
    result['warnings'] = _warnings(result)
    if a.output:
        write_json(a.output, result)
    print(canonical(result))
    return result


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, ImportError) as error:
        raise SystemExit(str(error)) from error
