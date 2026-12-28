"""Two simultaneous decisions on Battle, with one independent policy view per side."""
from random import Random

from training import SPLITS, Sampler, resistance_percentages
from .. import Battle, unit_rules
from ..catalog import DEFAULT
from ..state import CURRENT_RULES
from .actions import ACTION_COUNT, DEFAULT_INVENTORY, INVENTORY_MODES, commands, inventory_for_game
from .observation import PANEL, Public, report_view
from .reports import encode_report
from .accelerator import configured, select
from .arena_encoder import encode
from .season import Season

SNAPSHOT = ('hp', 'attack', 'defense', 'specialAttack', 'specialDefense', 'speed')


def member(build):
    """Adapt an already equipped pre-combat snapshot exactly once."""
    uid = build['sprite_id']
    if (uid not in DEFAULT or build.get('source') != 'game_bag_share'
            or build.get('tier', 'core') != 'core'):
        raise ValueError('只接受标准名单的首选背包配置')
    panel = {key: build['base_snapshot'][src] for key, src in zip(PANEL, SNAPSHOT)}
    reduction = build['damage_reduction_pp']
    resist = resistance_percentages(build)
    resist.update(暴击=reduction['critical'], 固定=reduction['fixed'], 百分比=reduction['percent'])
    # Unit applies base_panel before its panel override. Apply it to the incoming
    # pre-combat values here so 4661 does not lose its existing six-stat conversion.
    return dict(uid=uid, iv=build['talent'], panel=unit_rules.base_panel(uid, panel), resist=resist)


class _ObservedBattle(Battle):
    def __init__(self, **setup):
        self.public = Public()
        super().__init__(**setup)
        self.refresh()

    def __copy__(self):
        # advice.fork shallow-copies the referee. Hypothetical futures must not
        # write to the actual players' shared history, even for one event.
        new = Battle.__new__(Battle)
        new.__dict__ = self.__dict__.copy()
        del new.public
        return new

    def note(self, u, message):
        super().note(u, message)
        if u is self.front(u.side):
            self.public.note(u, message)

    def refresh(self):
        for side in (0, 1):
            self.public.front(self.front(side))


class Arena:
    """Referee API. Only encoded arrays cross the policy boundary."""
    def __init__(self, seed=1, *, split='train', season=None, inventory=DEFAULT_INVENTORY, backend=None):
        if type(seed) is not int or not 0 <= seed < 2**63 or split not in SPLITS:
            raise ValueError('需要非负 63 位整数种子及 train、validation 或 test 分组')
        self.backend = configured(backend)
        self.split = split
        if inventory not in INVENTORY_MODES:
            raise ValueError('当前规则不支持该药剂库存模式')
        self.inventory = inventory
        self.inventory_rng = Random((3 * seed + SPLITS.index(split)) ^ 0xAA0C1)
        self.rng = Random(3 * seed + SPLITS.index(split))
        self.sampler = Sampler(self.rng.getrandbits(64), standard_only=True,
                               templates=False, split=split)
        rows = self.sampler.coverage()
        if set(DEFAULT) != {r['sprite_id'] for r in rows} or any(
                r['groups'] and r['tier'] != 'core' for r in rows):
            raise ValueError('配置池和标准精灵名单不一致')
        self.pool = tuple(row['sprite_id'] for row in rows if row['groups'])
        self.season = season or Season.load()

    def reset(self, left=None, right=None, *, size=6, swap=False):
        if type(size) is not int or not 1 <= size <= 6 or type(swap) is not bool:
            raise ValueError('每队 1 至 6 只，换边须为布尔值')
        teams = []
        for given in (left, right):
            if given is None:
                ids = self.season.draw(self.rng, self.pool, size)
            else:
                ids = list(given)
                if not (1 <= len(ids) <= 6 and self.season.allows(ids)
                        and all(uid in self.pool for uid in ids)):
                    raise ValueError('指定阵容违反限制或不在当前配置池中')
            teams.append(ids)
        builds = [self.sampler.sample_team(ids) for ids in teams]
        stock = inventory_for_game(self.inventory, self.inventory_rng)
        if swap:
            builds.reverse()
            if stock is not None:
                stock.reverse()
        self.group_ids = [[x['group_id'] for x in team] for team in builds]
        rows = [[member(x) for x in team] for team in builds]
        self.setup = dict(left=rows[0], right=rows[1], host=self.rng.randrange(2),
                          seed=self.rng.getrandbits(64), rules_version=CURRENT_RULES)
        if stock is not None:
            self.setup['inventory'] = stock
        self.battle = _ObservedBattle(**self.setup)
        return self.views()

    def commands(self, side):
        return commands(self.battle, side)

    def report(self, side):
        return report_view(self.battle, side, self.commands(side))

    def observe(self, side):
        if self.backend == 'reference':
            return encode_report(self.report(side))
        return encode(self.battle, ((side, self.commands(side)),), select(self.backend))[0]

    def views(self):
        if self.backend == 'reference':
            return self.observe(0), self.observe(1)
        return encode(self.battle, ((0, self.commands(0)), (1, self.commands(1))), select(self.backend))

    def result(self):
        b = self.battle
        if not b.done:
            return None
        score = 0 if b.winner is None else (1 if b.winner == 0 else -1)
        return score, -score

    def step(self, left, right):
        actions = []
        for s, i in enumerate((left, right)):
            slots = self.commands(s)
            if type(i) is not int or not 0 <= i < ACTION_COUNT or slots[i] is None:
                raise ValueError(f'非法动作槽 {s} / {i!r}')
            actions.append(slots[i])
        b = self.battle
        b.public.begin()
        b.step(*actions)
        b.refresh()
        return self.views()
