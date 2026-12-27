"""Public event memory and fixed, player-relative features for offline battles."""
from dataclasses import dataclass, field
from math import prod
import re

from ..catalog import STAGES
from ..items import ITEMS, remaining
from ..state import CONTROL
from ..terms import combat
from .actions import ACTION_COUNT, ITEM_IDS

PANEL = ('hp', 'atk', 'def', 'spa', 'spd', 'spe')
RESIST = ('暴击', '固定', '百分比', *dict.fromkeys(combat()['statuses'].values()))
ENTITY = ('active', 'alive', 'hp_fraction', 'hp_lower', 'hp_upper', 'lead_axe',
          'lead_guard', 'control', 'silence', 'ailments', 'type_out', 'type_in',
          'reserve', 'shield', 'cover', 'hp_known', 'control_known', 'stages_known', 'lead_known',
          *STAGES, *('base_' + k for k in PANEL), *RESIST,
          'panel_known', 'resist_known', 'reserve_known', 'shield_known', 'cover_known')
MOVE = ('attack', 'special', 'power', 'capacity', 'accuracy', 'priority', 'sure',
        'crit', 'fifth', 'hit', 'inherent', 'combined', 'other', 'same_type',
        'effectiveness', 'damage_proxy', 'remaining', 'last_used', 'pp_known')
GLOBAL = ('turn', 'replacement', 'wait', 'first_equal_base_priority', 'own_loss',
          'foe_loss', 'own_immune', 'foe_immune', 'own_status', 'foe_status',
          'own_failed', 'foe_failed', 'own_alive', 'foes_seen', 'foes_ko',
          *(f'item_{key}' for key in ITEM_IDS), *(f'known_{key}' for key in ITEM_IDS),
          *(f'own_used_{key}' for key in ITEM_IDS), *(f'foe_used_{key}' for key in ITEM_IDS))
SHAPES = ((12,), (12, len(ENTITY)), (12, 5), (12, 5, len(MOVE)), (len(GLOBAL),), (ACTION_COUNT,))
WIDTH = sum(map(prod, SHAPES))


def unpack(row):
    """Views into a contiguous NumPy or Torch batch with any leading dimensions."""
    if row.shape[-1] != WIDTH:
        raise ValueError(f'单侧观测宽度应为 {WIDTH}')
    offset, result = 0, []
    for shape in SHAPES:
        size = prod(shape)
        result.append(row[..., offset:offset+size].reshape(*row.shape[:-1], *shape))
        offset += size
    return tuple(result)


def hp_bounds(before, after, loss):
    """Conservative max HP interval from two rounded bars in tenths of a percent."""
    diff = before - after
    if loss <= 0 or not 0 < after < before <= 1000 or diff <= 1:
        return None
    return (1000*loss + diff) // (diff+1), 1000*loss // (diff-1)


def _bar(u):
    return (2000*u.hp + u.maxhp) // (2*u.maxhp) if u.maxhp else 0


@dataclass
class Seen:
    uid: int
    element: str = ''
    lead: str = ''
    hp: int = 0
    stages: tuple = ()
    status: tuple = ()
    moves: dict = field(default_factory=dict)
    hits: list = field(default_factory=list)

    def update(self, u):
        if self.lead != u.lead:
            self.hits.clear()
        self.element, self.lead, self.hp = u.element, u.lead, _bar(u)
        self.stages = tuple(u.stages[k] for k in STAGES)
        self.status = tuple(u.status)


_DAMAGE = re.compile(r'^(?:攻击|固定|百分比|真实)伤害 -(\d+)')
_CONTROL = frozenset(CONTROL)
_ITEMS_BY_NAME = {item.name: key for key, item in ITEMS.items()}


class Public:
    """Only visible fronts, announced moves, damage digits and outcome messages."""
    def __init__(self):
        self.seen = ({}, {})
        self.active = [None, None]
        self.begin()

    def begin(self):
        self.casts = []
        self.last = {}
        self.last_item = [None, None]
        self.immune, self.applied, self.failed = [0, 0], [0, 0], [0, 0]
        self.loss = [0., 0.]

    def potential(self, side):
        """Reward shaping uses only the bars seen on the field, frozen on departure."""
        lost = [sum(1-row.hp/1000 for row in team.values()) for team in self.seen]
        return .15 * (lost[1-side] - lost[side])

    def front(self, u):
        self.active[u.side] = u.uid
        roster = self.seen[u.side]
        if u.uid not in roster:
            roster[u.uid] = Seen(u.uid)
        row = roster[u.uid]
        row.update(u)
        return row

    def note(self, u, msg):
        s = u.side
        if msg.startswith('登场') or msg == '退场' or msg.startswith('副位接替'):
            self.front(u)
        elif msg.startswith('使用道具 '):
            # The visible item name is public. Never read the remaining stock suffix.
            name = msg.removeprefix('使用道具 ').partition('，')[0]
            self.last_item[s] = _ITEMS_BY_NAME.get(name)
        elif msg.startswith('使用 '):
            # A command that was selected but interrupted was never announced.
            m = next((m for m in u.skills.values() if m.name == msg[3:]), None)
            if m:
                self.front(u).moves[m.id] = None
                self.last[s, u.uid] = m.id
                self.casts.append((s, m.priority))
        elif msg.startswith('免疫') and msg.removeprefix('免疫').removeprefix('并反弹') in _CONTROL:
            self.immune[s] = 1
        elif msg.startswith('进入') and msg[2:].split(' ', 1)[0] in _CONTROL:
            self.applied[s] = 1
        elif msg in ('技能无效', '未命中', '无法行动'):
            self.failed[s] = 1
        elif hit := _DAMAGE.match(msg):
            prev = self.seen[s].get(u.uid)
            before = prev.hp if prev and prev.lead == u.lead else 0
            row = self.front(u)
            self.loss[s] += max(0, before-row.hp) / 1000
            if hp_bounds(before, row.hp, int(hit[1])):
                row.hits.append((before, row.hp, int(hit[1])))
                del row.hits[:-16]
        elif msg.startswith('恢复'):
            self.front(u)


def report_view(b, side, commands):
    """Take a causal snapshot. The opposing team and live opposing unit stay private."""
    pub = b.public
    other = 1 - side
    own = []
    for u in b.teams[side]:
        own.append(dict(
            uid=u.uid, hp=u.hp, max=u.maxhp, lead=u.lead, element=u.element,
            status=list(u.status), stages=dict(u.stages), panel=dict(u.base),
            resist={key: u.resist[key] for key in RESIST},
            shield=u.shield, cover=u.cover, reserve_hp=u.reserve.hp if u.reserve else 0,
            skills=[dict(id=m.id, pp=u.pp.get(m.id, 0), max_pp=m.pp) for m in u.skills.values()],
            last_used=pub.last.get((side, u.uid))))
    seen = [dict(uid=u.uid, lead=u.lead, element=u.element, pct=u.hp / 10,
                 status=list(u.status), stages=dict(zip(STAGES, u.stages)),
                 revealed=list(u.moves), hits=list(u.hits),
                 last_used=pub.last.get((other, u.uid))) for u in pub.seen[other].values()]
    me = own.pop(b.index[side])
    me['position'] = b.index[side]
    foe_index = list(pub.seen[other]).index(pub.active[other])
    enemy = seen.pop(foe_index)
    enemy['position'] = foe_index
    result = dict(turn=b.turn, replacement=bool(b.pending), wait=commands[0] == 'wait',
                  me=me, enemy=enemy, bench=own, enemy_bench=seen,
                  inventory=remaining(b, side),
                  own_last_item=pub.last_item[side], foe_last_item=pub.last_item[other],
                  mask=[action is not None for action in commands])
    if len(pub.casts) == 2 and pub.casts[0][0] != pub.casts[1][0]:
        result['first'] = 'me' if pub.casts[0][0] == side else 'enemy'
    for key, vals in (('loss', pub.loss), ('immune', pub.immune),
                      ('status', pub.applied), ('failed', pub.failed)):
        result['own_' + key], result['foe_' + key] = vals[side], vals[other]
    return result
