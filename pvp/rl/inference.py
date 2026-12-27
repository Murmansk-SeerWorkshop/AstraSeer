"""Local prediction API. No network is initialized and no weights are read on import."""
from dataclasses import dataclass, field

from ..catalog import DEFAULT
from .actions import ACTION_COUNT, ITEM_IDS, ITEM_START
from .calibration import load_temperatures
from .observation import GLOBAL, MOVE, WIDTH, unpack
from .reports import encode_report

__all__ = ('Prediction', 'Predictor', 'encode_report')


@dataclass(frozen=True)
class Prediction:
    probabilities: tuple[float, ...] | None
    value: float
    win: float
    draw: float
    loss: float
    calibrated: bool
    outcome_logits: tuple[float, float, float]
    state: object = field(repr=False, compare=False)


def _validate(row):
    import numpy as np

    if row.shape != (WIDTH,) or not np.isfinite(row).all():
        raise ValueError('只接受一个有限的单侧决策输入')
    ids, units, _, moves, context, mask = unpack(row)
    if any(uid and uid not in DEFAULT for uid in ids):
        raise ValueError('战报包含标准名单外的精灵')
    if (not np.isin(mask, (0, 1)).all() or not np.isin(units[:, 0], (0, 1)).all()
            or not (units[:, 0].reshape(2, 6).sum(1) == 1).all()
            or not ids[units[:, 0] == 1].all()):
        raise ValueError('前排或动作掩码有误')
    if (units[6:, 12:15].any() or units[6:, 25:].any()
            or moves[6:, :, MOVE.index('remaining')].any()
            or moves[6:, :, MOVE.index('pp_known')].any()):
        raise ValueError('不能读取对手的隐藏配置或 PP')
    for slot, key in enumerate(ITEM_IDS, ITEM_START):
        if mask[slot] and (not context[GLOBAL.index(f'known_{key}')]
                           or context[GLOBAL.index(f'item_{key}')] <= 0):
            raise ValueError('无法确认合法动作的药剂库存')


class Predictor:
    """Pass state explicitly to make crossing players, games or branches opt-in."""

    def __init__(self, net, *, temperature=None, view='full'):
        from .model import trained

        self.net = net.eval()
        self.device = next(net.parameters()).device
        metadata = getattr(net, 'metadata', {})
        self.purpose = metadata.get('provenance', {}).get('purpose', 'untrained')
        self.checkpoint_sha256 = getattr(net, 'checkpoint_sha256', None)
        self.calibration_sha256 = None
        self.trained = trained(net)
        if view not in ('full', 'bars'):
            raise ValueError('预测视角应为 full 或 bars')
        self.view = view
        if temperature is not None and not .1 <= temperature <= 10.:
            raise ValueError('校准温度不合法')
        self.temperature = temperature

    @classmethod
    def from_checkpoint(cls, path, *, device='cpu', calibration=None, view='full'):
        from .model import load_policy

        net = load_policy(path, device=device)
        if calibration is None:
            return cls(net, view=view)
        temperatures, checksum = load_temperatures(calibration, net, (view,))
        result = cls(net, temperature=temperatures[view], view=view)
        result.calibration_sha256 = checksum
        return result

    def predict(self, row, state=None):
        """Predict the next decision only. Keep one state for one side of one game."""
        import numpy as np
        import torch
        from .model import HIDDEN, bar_only

        if isinstance(row, dict):
            row = encode_report(row)
        row = np.asarray(row, dtype=np.float32)
        _validate(row)
        if state is not None:
            if (not isinstance(state, torch.Tensor) or tuple(state.shape) != (1, 1, HIDDEN)
                    or not torch.isfinite(state).all()):
                raise ValueError('GRU 状态无效')
            state = state.to(self.device, dtype=torch.float32)
        with torch.inference_mode():
            x = torch.as_tensor(row, device=self.device)[None, None]
            if self.view == 'bars':
                x = bar_only(x)
            logits, value, outcomes, output = self.net.predict_all(x, state, allow_empty=True)
            if not all(torch.isfinite(t).all() for t in (logits, value, outcomes, output)):
                raise ValueError('模型产生了非有限预测')
            probabilities = None
            if self.view == 'full' and row[-ACTION_COUNT:].any():
                probabilities = tuple(logits[0, 0].softmax(-1).cpu().tolist())
            scores = outcomes[0, 0]
            loss, draw, win = (scores / (self.temperature or 1.)).softmax(-1).cpu().tolist()
            return Prediction(probabilities=probabilities, value=float(value[0, 0]),
                              win=win, draw=draw, loss=loss, calibrated=self.temperature is not None,
                              outcome_logits=tuple(scores.cpu().tolist()), state=output.cpu())
