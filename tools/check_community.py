"""Offline checks on player-written fragments. No reconstruction or training labels."""
import json
import sys
from collections import Counter
from datetime import datetime
from itertools import product
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'replays/field/community.json'
if __name__ == '__main__' and not __package__:
    sys.path.insert(0, str(ROOT))

from pvp import Battle, items
from pvp.catalog import DEFAULT, effectiveness, profile, skill
from pvp.terms import skill_args, soul_args, source_versions

SOURCES = {
    'vine': ('gate_blocked', 'gate_active', 'both_items', 'tianzun'),
    'snake': ('prior_illusion', 'fresh_illusion', 'drain_item'),
    'light': ('blessing',), 'hole': ('cap',), 'transcript': ('figure3',),
    'nature': ('old_clear',), 'qilin': ('old_heal',),
}
SPECIAL = {'old_clear': 'history_only', 'old_heal': 'history_only',
           'figure3': 'secondary_transcript', 'drain_item': 'author_rule'}
POTION = 'item:300750'  # Synthetic, never assigned to a player.


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _validate(data):
    hashes = source_versions()
    _require(data['schema_version'] == 1 and data['seerapi'] == '4c7b35c49228fe433658b2287ccb80e8ae56ad65'
             and hashes['skill'] == '1d590ff3' and hashes['soulmark'] == 'f8be40e4',
             '资料版本已变化，需重新核对分片。')
    _require(data['policy'] == dict(use='offline_partial_checks_only', training_allowed=False,
                                   formal_evaluation_allowed=False, match_time=None, client_build=None,
                                   actions_verified=0, original_media_verified=False), '仅限离线局部核对。')
    cases = data['cases']
    _require(set(data['sources']) == SOURCES.keys() and set(cases) == set().union(*SOURCES.values()),
             '来源或案例清单变动。')
    for key, ids in SOURCES.items():
        source = data['sources'][key]
        url = urlsplit(source['url'])
        stamps = [source[k] for k in ('published_at', 'edited_at', 'committed_at') if k in source]
        _require(url.scheme == 'https' and url.hostname in ('www.bilibili.com', 'github.com', 'news.4399.com')
                 and url.path.strip('/') and all(source[k] for k in ('author', 'title', 'version'))
                 and len(stamps) == 1, key)
        datetime.fromisoformat(stamps[0].replace('Z', '+00:00'))
        for name in ids:
            row = cases[name]
            _require(row['source'] == key and row['kind'] == SPECIAL.get(name, 'player_report')
                     and row['locator'] and row['gaps'] and data['policy'].keys().isdisjoint(row)
                     and bool(row.get('claim')) == (name == 'drain_item')
                     and bool(row.get('reported')) == (name != 'drain_item'), name)


def _result(compatible, **details):
    return dict(result='compatible' if compatible else 'different', **details)


def _gate(report, blocked):
    # No known cause for "did not take effect". Test one possible route, with both rolls.
    outcomes = []
    for seed in (1, 2):
        b = Battle([3291], [3056], rules_version=5, seed=seed)
        u = b.front(0)
        _require((u.name, u.skills[25294].name) == (report['user'], report['skill']), '瀚空之门')
        if blocked:
            u.give('封属', 1)
        cast = b.execute(u, 25294, True)
        outcomes.append(dict(seed=seed, invalid=cast.invalid, took_effect=bool(u.value('瀚空之门')),
                             extra_action=bool(u.memory['星皇之怒']), pp=u.pp[25294]))
    return _result(any(all(o[k] == report[k] for k in ('took_effect', 'extra_action')) for o in outcomes),
                   pool='standard', skill=25294, synthetic_block=blocked, outcomes=outcomes)


def _supplies(report):
    # 4197 is outside both pools. 27525 max PP=5 from the pinned skill shard.
    _require(report['user'] == '巨藤武士' and report['opponent'] == profile(3378, experimental=True)['name']
             and report['events'] == ['返场时所有技能 PP 耗尽', '对手心灵契约', '双方同回合用药', '己方开出幽森狱守']
             and skill(3378, 30786, experimental=True).name == '心灵契约', '双药片段')
    gains = {str(i): min(5, item.pp) for i, item in items.ITEMS.items() if item.pp}
    return dict(result='partial', skill=27525, pp_from_zero_if_item_only=gains)


def _tianzun(report, tally):
    slots = DEFAULT[3788]
    moves = {skill(3788, sid).name: sid for sid in slots}
    ids = [moves[name] for name in report['ordered_skills']]
    fifth = skill(3788, ids[1])
    _require(report['user'] == profile(3788)['name'] and report['next_event'] == '用药'
             and report['opposing_skill_at_item'] == '木心归真' and ids == [26542, 32912, 26543, 32912]
             and fifth.fifth and ids.count(fifth.id) == tally['included_fifth_uses'], '天尊用药前序列')
    # Conditional bounds only. Assume default full slots, no restoration, all four
    # commands charged once in the aggregate. This does not simulate random drains.
    caps = [skill(3788, sid).pp for sid in slots]
    left = sum(caps) - tally['total_pp_spent']
    limits = [range(n - ids.count(sid) + 1) for sid, n in zip(slots, caps)]
    options = [r for r in product(*limits) if sum(r) == left]
    only_first = sum(not any(r[1:]) and r[0] > 0 for r in options)
    return dict(result='partial', skills=ids, default_slots=list(slots), full=caps,
                conditional_left=left, allocations=len(options), only_first=only_first,
                alternatives=[list(r) for r in options[-2:]])


def _snake(foe=3056):
    trial = foe == 3022
    opponent = dict(uid=foe, panel=dict(hp=2400, spe=200))
    if trial:
        opponent['moves'] = [19227, 24707, 24717, 19229]
    return Battle([dict(uid=3673, panel=dict(hp=2400, spe=800))], [opponent],
                  seed=1, host=0, rules_version=5, audit=True, experimental=trial,
                  inventory=[{300750: 1}, {300750: 2}])


def _break(foe, move, prior):
    b = _snake(foe)
    u, v = b.front(0), b.front(1)
    if prior:
        b.step(26274, POTION)
        _require(u.value('虚妄幻境'), '上回合未挂幻境。')
    b.step(POTION if prior else 26274, move)
    # The debit for casting and the clear can affect the same slot.
    rows = [r for r in b.ledger.report(b)['pp'] if r['target']['side'] == 1 and r['skill'] == move]
    cleared = [r['move'] for r in rows if r['reason'] == '效果' and r['before'] > 0 and r['after'] == 0]
    spent = sum(r['before'] - r['after'] for r in rows if r['reason'] == '出招')
    return dict(breaker_skill=move, sure=v.skills[move].sure, removed=not u.value('虚妄幻境'),
                cast_cost=spent, cleared=sorted(cleared))


def _illusion(report, prior):
    _require((report['user'], report['skill'], report['age_turns'])
             == (profile(3673)['name'], skill(3673, 26274).name, int(prior))
             and (report['breaker'], report['break_move']) == (('王哈', '先手') if prior else ('机盖', '必中第五')),
             '幻境片段身份或时序变化。')
    probe = _break(3022, 19227, True) if prior else _break(3056, 19369, False)
    if not prior:
        probe['control_one_turn_later'] = _break(3056, 19369, True)
    return _result(probe['removed'] and probe['cast_cost'] == 1 and len(probe['cleared']) == report['cleared_slots'],
                   pool='trial' if prior else 'standard', reported_slots=report['cleared_slots'], **probe)


def _second_turn(action):
    b = _snake()
    u, v = b.front(0), b.front(1)
    b.step(26275, POTION)
    hp, before = v.hp, u.effects['吸取'].stop - u.turn
    b.step(action, POTION)
    return hp - v.hp, before, u.effects['吸取'].stop - u.turn


def _drain(claim):
    duration, _, _ = skill_args(26275, 971, 3)
    _require((profile(3673)['name'], skill(3673, 26275).name) == (claim['user'], claim['skill']), '吸取片段')
    loss, before, after = _second_turn(POTION)
    control, _, _ = _second_turn(26274)
    return _result(duration == claim['duration'] and control > 0
                   and (loss > 0) == claim['item_triggers_drain']
                   and (before - after == 1) == claim['item_spends_turn'], pool='standard',
                   turns_left=[before, after], loss_on_item=loss, loss_on_skill=control)


def _blessing(report):
    b = Battle([dict(uid=3711, soul=987, advanced=False), 3056], [3291], rules_version=5)
    u = b.front(0)
    first = u.memory['自然祝福']
    b.switch(0, 1)
    b.switch(0, 0)
    again = u.memory['自然祝福']
    _require(u.name == report['user'] and 0 <= report['immune'] <= report['statuses'], '异常批次')
    return dict(result='partial', pool='standard', soul=u.soul, entry_layers=[first, again],
                matches_reentry=report['layers_on_entry'] == again, mixed=0 < report['immune'] < report['statuses'])


def _cap(report, model):
    own, foe = report['hp']
    _require(report['suits'] == [False, False] and model['growth_round'] == 'floor'
             and model['remaining_cap_round'] == 'ceil', '上限假设改变。')
    growth, _, _ = soul_args(1919, 2306, 3)
    cost, unit, gain = skill_args(28942, 2254, 3)
    start = own * (100 + growth) // 100
    cap = (start * (100 - cost) + 99) // 100
    per_points = (start - cap) // unit * gain

    def projected(percent):
        return abs(foe - cap) * (100 + percent) // 100

    # A bench above the initial cap prevents immediate collapse. Do not impute a second attack.
    b = Battle([dict(uid=4717, panel={'hp': own}), dict(uid=2724, panel={'hp': 1000})],
               [dict(uid=2987, panel={'hp': foe})], experimental=True, rules_version=5, seed=1)
    u = b.front(0)
    _require((u.name, b.front(1).name) == (report['user'], report['opponent']), '上限片段身份')
    initial = u.maxhp
    b.execute(u, 28942, True)
    return dict(result='partial', pool='trial', author_caps=[start, cap], battle_caps=[initial, u.maxhp],
                battle_bonus=u.memory['宇宙胎动增伤'], author_projection=projected(model['bonus_percent']),
                per_point_projection=projected(per_points), stated_damage=model['stated_damage'])


def _figure(report):
    a, b = (profile(uid, experimental=True) for uid in (4946, 4872))
    _require((a['name'], b['name']) == (report['left'], report['right'])
             and 0 < report['left_hp'][0] <= report['left_hp'][1], '图 3 身份或血条')
    ratios = [effectiveness(x['element'], y['element']) for x, y in ((a, b), (b, a))]
    return dict(result='partial', pool='trial', native_ratios=ratios, matches=ratios == report['ratios'])


def check(data=None):
    """Return JSON-safe local comparisons. A difference is a finding, not an invalid input."""
    if data is None:
        data = json.loads(DATA.read_text(encoding='utf8'))
    _validate(data)
    cases = data['cases']
    r = {name: row['reported'] for name, row in cases.items() if 'reported' in row}
    _require(r['old_clear']['user'] == '莫妮卡' and r['old_clear']['events'] == ['对方补 PP', '对方一项技能被清']
             and r['old_heal']['user'] == '圣光麒麟' and len(r['old_heal']['turns']) == 3, '旧版顺序或形态变动。')
    own, other = r['old_heal']['printed_priority']
    results = {
        'gate_blocked': _gate(r['gate_blocked'], True),
        'gate_active': _gate(r['gate_active'], False),
        'both_items': _supplies(r['both_items']),
        'tianzun': _tianzun(r['tianzun'], cases['tianzun']['author_tally']),
        'prior_illusion': _illusion(r['prior_illusion'], True),
        'fresh_illusion': _illusion(r['fresh_illusion'], False),
        'drain_item': _drain(cases['drain_item']['claim']),
        'blessing': _blessing(r['blessing']),
        'cap': _cap(r['cap'], cases['cap']['author_model']),
        'figure3': _figure(r['figure3']),
        'old_clear': dict(result='history_only', pet=3355, soul=672),
        'old_heal': dict(result='history_only', pet=3315, soul=643, hypothetical_tie=own + 3 == other),
    }
    return dict(policy=data['policy'], rules_version=5, sources=len(data['sources']), cases=len(cases),
                by_kind=dict(Counter(row['kind'] for row in cases.values())),
                by_result=dict(Counter(row['result'] for row in results.values())),
                full_replays=0, insufficient_for_full_replay=len(cases), results=results)


if __name__ == '__main__':
    print(json.dumps(check(), ensure_ascii=False, indent=2))
