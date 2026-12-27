"""Train or inspect a local supervised baseline for the standard simulator only."""
import argparse
from dataclasses import dataclass
from math import exp, fsum
from pathlib import Path
import sys

from . import prior_io
from .artifacts import canonical
from .prior_features import Prefix, advance, read


@dataclass(frozen=True)
class Prediction:
    state: Prefix
    win: float
    draw: float
    loss: float
    calibrated: bool
    probabilities: None = None


@dataclass(frozen=True, slots=True)
class Prior:
    """A simulation-only conditional outcome estimate. No policy or action probabilities."""
    purpose = 'baseline'
    view = 'bars'
    _coef: tuple
    _train: frozenset
    _validation: frozenset
    temperature: float
    reason: str
    metrics: dict
    samples: dict

    @property
    def trained(self):
        return not self.reason

    @classmethod
    def load(cls, path):
        data = prior_io.load(path)
        eligible = data['spec']['eligible']
        return cls(tuple(zip(*data['weights'])), frozenset(eligible['train']),
                   frozenset(eligible['validation']), data['temperature'],
                   prior_io.insufficiency(data), data['metrics'], data['samples'])

    def predict(self, report, state=None):
        if not self.trained:
            raise ValueError('模拟基线未通过验收，' + self.reason)
        frame = read(report)
        x, prefix = advance(frame, state)
        if any(p.own not in self._train or p.enemy not in self._train for p in prefix.frames):
            raise ValueError('该精灵没有标准训练配置，无法给出血条基线')
        logits = [fsum(a*b for a, b in zip(x, col, strict=True)) for col in self._coef]
        peak = max(logits)
        # The temperature is only validated for continuous histories in
        # the validation species pool. Still return a raw estimate elsewhere.
        calibrated = (len(prefix.frames) == frame.turn and
                      all(p.own in self._validation and p.enemy in self._validation
                          for p in prefix.frames))
        temperature = self.temperature if calibrated else 1.
        exps = [exp((z-peak)/temperature) for z in logits]
        total = fsum(exps)
        loss, draw, win = (v/total for v in exps)
        return Prediction(prefix, win, draw, loss, calibrated)


def _progress(name, counts, elapsed):
    print(f"{name} {counts['games']} 局，双方共 {counts['reports']} 条观察，"
          f"{elapsed:.1f} 秒", file=sys.stderr, flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description='标准池 6v6 模拟监督基线，仅估计胜平负。')
    paths = parser.add_mutually_exclusive_group()
    paths.add_argument('--output', type=Path, default=Path('.cache/prior/bars.json'))
    paths.add_argument('--check', type=Path, help='只校验本地基线并打印留出指标')
    parser.add_argument('--overwrite', action='store_true', help='明确允许原子替换输出')
    parser.add_argument('--seed', type=int, default=3100000)
    parser.add_argument('--train-pairs', type=int, default=640)
    parser.add_argument('--calibration-pairs', type=int, default=160)
    parser.add_argument('--validation-pairs', type=int, default=256)
    args = parser.parse_args(argv)
    path = args.check or args.output
    try:
        if args.check is None:
            from .prior_train import train
            if not args.overwrite and path.exists():
                raise ValueError('输出已存在，请选新路径，或明确指定 --overwrite')
            spec = prior_io.specification()
            payload = train(args.seed, args.train_pairs, args.calibration_pairs,
                            args.validation_pairs, progress=_progress)
            prior_io.publish(path, payload, spec, overwrite=args.overwrite)
        model = Prior.load(path)
    except (OSError, ImportError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(canonical(dict(path=str(path), purpose=model.purpose, view=model.view,
                         simulation_only=True, trained=model.trained, reason=model.reason,
                         temperature=model.temperature, samples=model.samples,
                         metrics=model.metrics)))


if __name__ == '__main__':
    main()
