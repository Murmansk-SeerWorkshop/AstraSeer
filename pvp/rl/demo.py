"""Export a verified offline replay and sidecar with pre-decision policy forecasts."""
import argparse
import json
from pathlib import Path
from random import Random

from ..session import Match, describe, outcome
from .actions import DEFAULT_INVENTORY, INVENTORY_MODES
from .artifacts import canonical, file_hash, fingerprint, write_json
from .baselines import BASELINES, choose
from .env import Arena
from .eval import require_policy
from .inference import Predictor
from .runtime import configure


def replay(predictor, path, *, seed, opponent='balanced', side=0, split='validation',
           inventory=DEFAULT_INVENTORY, diagnostic=False):
    """Replay independently through Match. The sidecar contains one side's options only."""
    path = Path(path)
    if path.exists():
        raise FileExistsError(path)
    if (type(side) is not int or side not in (0, 1) or split not in ('validation', 'test')
            or diagnostic and split != 'validation' or not diagnostic and not predictor.trained):
        raise ValueError('演示需使用合法阵营与已训练模型，诊断只能访问 validation')
    if isinstance(opponent, str):
        if opponent not in BASELINES:
            raise ValueError('未知的单侧基线')
    elif not isinstance(opponent, Predictor) or not diagnostic and not opponent.trained:
        raise ValueError('对手模型无效')
    arena = Arena(seed, split=split, inventory=inventory)
    views = arena.reset()
    match = Match(**arena.setup)
    rng = Random(seed ^ 0x56DE)
    state = rival_state = None
    decisions = []
    while not arena.battle.done:
        result = predictor.predict(views[side], state)
        state = result.state
        slots = arena.commands(side)
        probabilities = result.probabilities
        if probabilities is None:
            raise ValueError('演示要求完整的动作掩码')
        ordered = sorted((i for i, cmd in enumerate(slots) if cmd is not None),
                         key=lambda i: -probabilities[i])
        choices = [dict(slot=i, command=slots[i], name=describe(arena.battle, side, slots[i]),
                        probability=probabilities[i]) for i in ordered]
        decisions.append(dict(turn=arena.battle.turn, replacement=bool(arena.battle.pending),
                              win=result.win, draw=result.draw, loss=result.loss,
                              value=result.value, candidates=choices))
        if isinstance(opponent, str):
            reply = choose(opponent, views[1-side], rng)
        else:
            rival = opponent.predict(views[1-side], rival_state)
            rival_state = rival.state
            if rival.probabilities is None:
                raise ValueError('对手缺少完整的动作掩码')
            reply = max(range(len(rival.probabilities)), key=rival.probabilities.__getitem__)
        pair = (reply, ordered[0]) if side else (ordered[0], reply)
        match.play(*(arena.commands(s)[i] for s, i in enumerate(pair)))
        views = arena.step(*pair)
        if (arena.battle.snapshot() != match.battle.snapshot()
                or arena.battle.rng.getstate() != match.battle.rng.getstate()):
            raise RuntimeError('策略环境与审计回放的状态或随机流不一致')
    path.parent.mkdir(parents=True, exist_ok=True)
    match.save(path)
    Match.replay(json.loads(path.read_text(encoding='utf8')))
    return dict(format='seer-decisions/1', seed=seed, split=split, side=side, inventory=inventory,
                diagnostic=diagnostic, purpose=predictor.purpose, calibrated=predictor.temperature is not None,
                fingerprint=fingerprint(), replay_sha256=file_hash(path), result=outcome(match.battle),
                winner=match.battle.winner, decisions=decisions)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', type=Path)
    parser.add_argument('output', type=Path, help='标准 Match 回放，同时生成同名 .moves.json')
    parser.add_argument('--seed', type=int, default=910000)
    parser.add_argument('--side', type=int, choices=(0, 1), default=0)
    parser.add_argument('--split', choices=('validation', 'test'), default='validation')
    parser.add_argument('--against', default='balanced')
    parser.add_argument('--inventory', choices=INVENTORY_MODES, default=DEFAULT_INVENTORY)
    parser.add_argument('--calibration', type=Path)
    parser.add_argument('--diagnostic', action='store_true', help='仅在验证集上演示未训练的流程')
    parser.add_argument('--device', choices=('cpu', 'mps', 'cuda'), default='cpu')
    args = parser.parse_args(argv)
    sidecar = args.output.with_suffix('.moves.json')
    if sidecar.exists() or args.output.exists():
        parser.error('回放或决策记录已经存在，请指定新文件')
    configure(args.device, 1, args.seed)
    predictor = Predictor.from_checkpoint(args.model, device=args.device, calibration=args.calibration)
    rival = args.against
    label = rival
    if rival not in BASELINES:
        rival = Predictor(require_policy(rival, args.device, args.diagnostic))
        label = 'model-' + rival.checkpoint_sha256
    report = replay(predictor, args.output, seed=args.seed, opponent=rival, side=args.side,
                    split=args.split, inventory=args.inventory, diagnostic=args.diagnostic)
    report.update(model_sha256=predictor.checkpoint_sha256, opponent=label)
    if args.calibration:
        report['calibration_sha256'] = predictor.calibration_sha256
    write_json(sidecar, report)
    print(canonical(dict(result=report['result'], decisions=len(report['decisions']),
                         diagnostic=args.diagnostic, replay=str(args.output), sidecar=str(sidecar))))
    return report


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, ImportError) as error:
        raise SystemExit(str(error)) from error
