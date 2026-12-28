"""Differential checks on one documented opening. No rules are changed in play.

Keep the assumptions local to fresh Battle instances. A matching red number
or PP vector is never promoted to an equipment observation or a training row.
"""
from copy import copy
from itertools import product

from pvp.catalog import base_damage
from pvp.engine import Battle
from pvp.skill_terms import special_args


class _Probe(Battle):
    """Intervene only on the 738 timer. Do not patch module globals or RNG."""
    def __init__(self, *args, omit=(), refresh=True, ignore_invalid=False, **kwargs):
        self.omit = tuple(omit)
        self.refresh = refresh
        self.ignore_invalid = ignore_invalid
        self.applications = []
        self.silence = None
        super().__init__(*args, **kwargs)

    def after_use(self, c):
        u, v = c.user, c.target
        watch = u.side == 1 and not c.move.attack and v.value('星火')
        if watch:
            old = copy(u.effects.get('星火抑制'))
            active = bool(u.value('星火抑制'))
        super().after_use(c)
        if watch:
            new = u.effects.get('星火抑制')
            if new and (self.turn in self.omit or (active and not self.refresh)
                        or (c.invalid and self.ignore_invalid)):
                if old is None:
                    u.effects.pop('星火抑制')
                else:
                    u.effects['星火抑制'] = old
                new = old
            self.applications.append(dict(turn=self.turn, invalid=c.invalid,
                                          start=new.start if new else None,
                                          stop=new.stop if new else None,
                                          extended=bool(new and (not old or new.stop > old.stop))))
        if u.side == 1 and c.id == 36141:
            self.silence = dict(invalid=c.invalid, muted=c.hit_muted,
                                lost_starfire='星火' not in v.effects,
                                silence_status='沉默' in v.status)


def _case(left, right, rows, *, omit=(), refresh=True, intervention=None):
    from . import audit_field as field
    b = _Probe([left], [right], seed=1, host=0, audit=True, omit=omit, refresh=refresh)
    prefix = field.replay(b, rows[:3], anchor=True)
    if prefix['stop'] or b.turn != 4 or b.done or b.pending:
        raise ValueError('前缀不能合法执行，停止第 4 回合反事实核对。')
    field.restore_visible(b, rows[3]['before'])
    v = b.front(1)
    active = bool(v.value('星火抑制'))
    if intervention:
        if active:
            raise ValueError('不能同时注入两类失效原因。')
        if intervention == 'whole_invalid':
            v.give('封攻', 1)
        elif intervention == 'only_mute':
            v.charges['命中失效'] = 1
        else:
            raise ValueError('未知的失效条件。')
    result = field.resolve(b, rows[3])
    event = result.get('foe_hit')
    if b.silence is None or event is None or result['moves'] != field.expected_moves(rows[3]):
        raise ValueError('缺少静默事件或出手次序不符，不能把缺失当作零伤害。')
    return dict(applications=b.applications, active=active, red=event['loss'],
                after_red=event['after'], end_hp=result['after']['active'],
                reason=event.get('reason'), formula=event.get('formula', {}), **b.silence)


def _red_scan(groups, observed, formula):
    """Exhaust all 39 rolls, conditional on the same stages and no crit.

    No flag was read for an actual suit. A 10% reduction is an illustrative
    test in the direction of SeerAPI suit 447, not an equipment identification.
    """
    if (formula['power'], formula['coefficient'], formula['multiplier']) != (85, 1.5, 2):
        raise ValueError('静默的校准基础公式已变化，应先复核扫值条件。')
    panels, variants = [], {}
    left = [(i, r['base_snapshot']['defense']) for i, r in groups.items() if r['sprite_id'] == 4950]
    right = [(i, r['base_snapshot']['attack']) for i, r in groups.items() if r['sprite_id'] == 4422]
    for (own, defense), (foe, attack) in product(left, right):
        panels.append(dict(shares=[own, foe], attack=attack, defense=defense))
        for roll in range(217, 256):
            raw = 2 * base_damage(85, attack, defense, 1.5, roll)
            # For one_floor, keep the fractional base until the final floor.
            numerator = (42*85*attack + 100*defense)*3*roll*90
            for label, value in (
                ('plain', raw), ('floor_final', raw*90//100),
                ('subtract_floor', raw - raw*10//100),
                ('one_floor', numerator//(50*defense*255*100)),
            ):
                counts = variants.setdefault(label, dict(range=[value, value], matches=0, possible=[]))
                lo, hi = counts['range']
                counts['range'] = [min(lo, value), max(hi, value)]
                if value == observed:
                    counts['matches'] += 1
                    counts['possible'].append([own, foe, roll])
    return dict(observed=observed, cases=len(panels)*39, panels=panels, variants=variants)


def _late(left, right, rows, *, ignore_invalid):
    """Hold the T4 no-renewal assumption fixed. Compare T7 invalid rain."""
    from . import audit_field as field
    b = _Probe([left], [right], seed=1, host=0, audit=True,
               refresh=False, ignore_invalid=ignore_invalid)
    run = field.replay(b, rows, anchor=True)
    if run['stop']:
        return dict(stop=run['stop'])
    end = run['turns'][-1]
    hit = end.get('foe_hit')
    if hit is None or end['turn'] != 8 or end['moves'] != field.expected_moves(rows[-1]):
        raise ValueError('第 8 回合缺少可比较的静默。')
    tick = next((e for e in end['events'] if e['target']['side'] == 0 and
                 e['kind'] == '百分比' and e['skill'] is None), None)
    return dict(stop=None, rain=next((x for x in b.applications if x['turn'] == 7), None),
                active=bool(end['suppression']), conversion=end['conversion'],
                red=hit['loss'], raw=hit['raw'], reason=hit.get('reason'),
                final=end['after']['active'], foe=end['after']['foe_pct'],
                tick=tick and dict(raw=tick['raw'], loss=tick['loss']),
                **b.silence)


def _rounding(n, resist):
    return dict(raw=n, resist=resist, floor_final=n*(100-resist)//100,
                subtract_floor=n - n*resist//100)


def _pp_end(before, caps, sid, cost, refund, mode):
    """Compute each visible slot, without peeking at any later HP or PP."""
    if cost > before[sid]:
        raise ValueError('该演算只比较起点不低于消耗的技能。')
    result = {mid: min(caps[mid], n+refund) for mid, n in before.items()}
    if mode == 'spend_first':
        result[sid] = min(caps[sid], before[sid]-cost+refund)
    elif mode == 'refund_first':
        result[sid] -= cost
    elif mode == 'protect_cost':
        # Already paid. Only restore PP that was missing before casting.
        result[sid] = before[sid]-cost+min(refund, caps[sid]-before[sid])
    elif mode == 'other_slots':
        result[sid] = before[sid]-cost
    else:
        raise ValueError('未知的次数顺序。')
    return result


def _pp(opening, rows, left):
    sid = str(rows[4]['skill'])
    if sid != '29466' or rows[0]['skill'] != int(sid):
        raise ValueError('只接受两次星火的独立观测。')
    _, _, refund = special_args(int(sid), 2533)
    caps = {str(i): skill.pp for i, skill in left.skills.items()}
    if opening['initial']['pp'] != caps:
        raise ValueError('视频起始技能次数与当前配招上限不符。')
    modes = ('spend_first', 'refund_first', 'protect_cost', 'other_slots')
    cases = []
    for mode, cost, first, fifth in product(modes, (1, 2), (False, True), (False, True)):
        first_pp, fifth_pp = (_pp_end(r['before']['pp'], caps, sid, cost, refund if proc else 0, mode)
                              for r, proc in ((rows[0], first), (rows[4], fifth)))
        cases.append(dict(mode=mode, cost=cost, refund_turn1=first, refund_turn5=fifth,
                          first=first_pp, fifth=fifth_pp,
                          compatible=(first_pp == rows[0]['after']['pp'] and
                                      fifth_pp == rows[4]['after']['pp'])))
    matrix = []
    for start in range(1, caps[sid]+1):
        values = {mode: _pp_end({sid: start}, caps, sid, 1, refund, mode)[sid] for mode in modes}
        matrix.append(dict(start=start, **values))
    return dict(refund=refund, joint=cases, counterexamples=matrix)


def study(opening, rows, groups):
    from . import audit_field as field
    # Fixed pilot panels. No search for a seed or fit to a future field value.
    left = field.member(groups[2824], opening['max'])
    right = field.member(groups[2469], 1100)
    variants = {
        'normal': {}, 'omit_second': dict(omit=(2,)), 'omit_third': dict(omit=(3,)),
        'omit_both': dict(omit=(2, 3)), 'no_refresh': dict(refresh=False),
        'whole_invalid': dict(refresh=False, intervention='whole_invalid'),
        'only_mute': dict(refresh=False, intervention='only_mute'),
    }
    cases = {name: _case(left, right, rows, **opts) for name, opts in variants.items()}
    scan = _red_scan(groups, rows[3]['foe_hit']['damage'], cases['no_refresh']['formula'])
    pilot = field.scenario(left, right, 1)
    late = {key: _late(left, right, rows, ignore_invalid=ignore)
            for key, ignore in [('on_use', False), ('on_valid', True)]}
    resist = left['resist']['百分比']
    wave = special_args(28091, 1855)[-1]
    rounding = dict(wave=_rounding(opening['max']//wave, resist),
                    silence=_rounding(opening['max']//8, resist))
    return dict(seed=1, shares=[2824, 2469], starfire=cases, red=scan, late=late, rounding=rounding,
                pp=_pp(opening, rows, pilot.front(0)))
