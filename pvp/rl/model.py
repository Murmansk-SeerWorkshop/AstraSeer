"""Shared entity/skill encoder, recurrent actor-critic and a separate W/D/L head."""
import torch
from torch import nn

from ..catalog import DEFAULT, profile
from .actions import ACTION_COUNT, ITEM_IDS
from .artifacts import CLASSES, atomic_writer, fingerprint
from .observation import ENTITY, GLOBAL, MOVE, WIDTH, unpack

HIDDEN = 256
FORMAT = 'seer-policy/2'
PURPOSES = ('training', 'quick', 'smoke', 'untrained')


def _index(keys, capacity):
    values = sorted(set(keys))
    if len(values) > capacity:
        raise ValueError('需要扩展 Embedding 词表容量')
    index = torch.zeros(max(values)+1, dtype=torch.long)
    index[values] = torch.arange(1, len(values)+1)
    return index


def bench_indices(active):
    slots = torch.arange(5, device=active.device)
    return slots + (slots >= active.unsqueeze(-1)).long()


def _embed(ids, index, table):
    # 0 = unobserved/padding. Unknown IDs do not alias a known character.
    valid = (ids > 0) & (ids < len(index))
    return table(index[ids.masked_fill(~valid, 0).long()])


def bar_only(x):
    """Project to a minimal reader: two names, own HP/cap, opposing bar and turn."""
    ids, units, _, _, context, _ = unpack(x)
    slim = torch.zeros_like(x, memory_format=torch.contiguous_format)
    names, seen, _, _, info, _ = unpack(slim)
    front = units[..., ENTITY.index('active')]
    names.copy_(ids * front)
    for name in ('active', 'alive', 'hp_fraction', 'hp_known', 'type_out', 'type_in'):
        k = ENTITY.index(name)
        seen[..., k].copy_(units[..., k] * front)
    seen[..., :6, 3:5].copy_(units[..., :6, 3:5] * front[..., :6, None])
    info[..., 0].copy_(context[..., 0])
    info[..., GLOBAL.index('own_alive')] = seen[..., :6, 1].sum(-1)/6
    info[..., GLOBAL.index('foes_seen')] = front[..., 6:].sum(-1)/6
    info[..., GLOBAL.index('foes_ko')] = (seen[..., 6:, 15] - seen[..., 6:, 1]).sum(-1)/6
    return slim


class Policy(nn.Module):
    """Inputs [time, players, features]. A GRU state belongs to exactly one player."""
    def __init__(self):
        super().__init__()
        # Rebuild the vocabulary from the local snapshot. Files may not remap IDs.
        self.register_buffer('pet_index', _index(DEFAULT, 1024), persistent=False)
        ids = (m['id'] for uid in DEFAULT for m in profile(uid)['skills'])
        self.register_buffer('move_index', _index(ids, 4096), persistent=False)
        self.species = nn.Embedding(1025, 16, padding_idx=0)
        self.skills = nn.Embedding(4097, 16, padding_idx=0)
        self.skill = nn.Sequential(nn.Linear(len(MOVE)+16, 32), nn.SiLU())
        self.entity = nn.Sequential(nn.Linear(len(ENTITY)+16+32, 64), nn.LayerNorm(64), nn.SiLU())
        self.memory = nn.GRU(4*64 + len(GLOBAL), HIDDEN)
        scene = HIDDEN + 128 + len(GLOBAL)
        self.query = nn.Sequential(nn.Linear(scene, 64), nn.Tanh())
        self.cast = nn.Linear(32, 64)
        self.switch = nn.Linear(64, 64)
        self.item = nn.Linear(64, len(ITEM_IDS))
        self.item_bias = nn.Parameter(torch.tensor(-1.1))
        self.outcome = nn.Sequential(nn.Linear(scene, 64), nn.SiLU(), nn.Linear(64, len(CLASSES)))
        self.value = nn.Sequential(nn.Linear(scene, 64), nn.SiLU(), nn.Linear(64, 1))
        self.switch_bias = nn.Parameter(torch.tensor(-.8))
        self.power_bias = nn.Parameter(torch.tensor(.35))

    def forward(self, x, hidden=None):
        logits, value, _, state = self.predict_all(x, hidden)
        return logits, value, state

    def predict_all(self, x, hidden=None, *, allow_empty=False):
        if x.ndim != 3 or x.shape[-1] != WIDTH or not x.shape[0] or not x.shape[1]:
            raise ValueError('输入应为 [时间步, 对局数, 单侧观测宽度]')
        t, n, _ = x.shape
        ids, rows, mids, moves, context, legal = unpack(x.flatten(0, 1))
        if not allow_empty and not legal.bool().any(-1).all():
            raise ValueError('终局没有可预测动作')
        pet = _embed(ids, self.pet_index, self.species)
        skill = _embed(mids, self.move_index, self.skills)
        codes = self.skill(torch.cat((skill, moves), -1)) * (mids != 0).unsqueeze(-1)
        units = self.entity(torch.cat((rows, pet, codes.sum(2)/5), -1))
        units = units * (ids != 0).unsqueeze(-1)
        own, enemy = units.split(6, dim=1)
        batch = torch.arange(t*n, device=x.device)
        active = rows[:, :6, 0].argmax(-1)
        player = own[batch, active]
        rival = enemy[batch, rows[:, 6:, 0].argmax(-1)]
        public = torch.cat((player, rival, context), -1)
        tokens = torch.cat((own.mean(1), enemy.mean(1), public), -1)
        history, next_state = self.memory(tokens.reshape(t, n, -1), hidden)
        scene = torch.cat((history.flatten(0, 1), public), -1)
        query = self.query(scene).unsqueeze(-1)
        attacks = self.cast(codes[batch, active])
        swaps = self.switch(own[batch[:, None], bench_indices(active)])
        scores = torch.bmm(torch.cat((attacks, swaps), 1), query).squeeze(-1) / 8
        # Trainable priors cannot override a disallowed command.
        power = moves[batch, active, :, MOVE.index('damage_proxy')].clamp(0, 3)
        bias = torch.cat((power * self.power_bias, self.switch_bias.expand_as(power)), -1)
        supplies = self.item(query.squeeze(-1)) + self.item_bias
        logits = torch.cat((scores + bias, supplies), -1).masked_fill(~legal.bool(), -1e9)
        return (logits.view(t, n, ACTION_COUNT), self.value(scene).view(t, n),
                self.outcome(scene).view(t, n, len(CLASSES)), next_state)


def atomic_save(path, state, *, overwrite=False):
    with atomic_writer(path, overwrite=overwrite) as f:
        torch.save(state, f)


def export(path, net, *, updates, imitation_epochs=0, overwrite=False, provenance=None):
    """Export only inference tensors. Optimizer, histories and RNGs belong in state.pt."""
    if any(type(n) is not int or n < 0 for n in (updates, imitation_epochs)):
        raise ValueError('检查点轮数不合法')
    origin = dict(provenance or {})
    if origin.setdefault('purpose', 'untrained') not in PURPOSES:
        raise ValueError('未知的策略用途')
    data = dict(format=FORMAT, fingerprint=fingerprint(), updates=updates,
                imitation_epochs=imitation_epochs, provenance=origin,
                split='train', weights=net.state_dict())
    atomic_save(path, data, overwrite=overwrite)


def load_policy(path, *, device='cpu'):
    data = torch.load(path, weights_only=True, map_location='cpu')
    if (not isinstance(data, dict) or data.get('format') != FORMAT
            or data.get('split') != 'train' or data.get('fingerprint') != fingerprint()
            or not isinstance(data.get('provenance'), dict)
            or data['provenance'].get('purpose') not in PURPOSES
            or any(type(data.get(k)) is not int or data[k] < 0
                   for k in ('updates', 'imitation_epochs'))):
        raise ValueError('模型的版本、规则、数据分组、赛季或特征不匹配')
    # Operational loading must not consume the learner's sampling stream.
    with torch.random.fork_rng(devices=[]):
        net = Policy()
    net.load_state_dict(data['weights'], strict=True)
    if any(not torch.isfinite(p).all() for p in net.parameters()):
        raise ValueError('模型包含非有限权重')
    net.metadata = {k: data[k] for k in ('updates', 'imitation_epochs', 'provenance', 'fingerprint')}
    return net.to(device).eval()


def trained(net):
    metadata = getattr(net, 'metadata', {})
    return (metadata.get('provenance', {}).get('purpose') == 'training'
            and bool(metadata.get('updates') or metadata.get('imitation_epochs')))
