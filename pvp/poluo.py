"""珀萝 2153 / 2600. Plot progress belongs to the team, clues to individual slots."""
from .catalog import best_type, effectiveness, parts

STAGES = ('起', '承', '转', '合', '无人生还')
LETTERS = 'ABCD'
# The client uses pinyin initials. Match the known Chinese initials of this kit.
CLUES = {'A': ('暗', '害怕'), 'B': ('白', '流血'), 'C': ('残', '诅咒')}
REWARDS = ('免异常次数', '承免攻击伤害', '转免攻击')


def _reward(team, index):
    if index < len(REWARDS):
        key = REWARDS[index]
        team[key] = team.get(key, 0) + 1


def spend(team, key):
    if not team.get(key):
        return False
    team[key] -= 1
    return True


def mark(b, u, v):
    """Skill 29485, effect 2600. Moving a clue cannot leave two copies."""
    team = b.party[u.side]
    if (u.uid != 4956 or not v.hp or v is not b.enemy(u)
            or team.get('谋死进度') not in STAGES[:-1]):
        return False
    index = STAGES.index(team['谋死进度'])
    letter = LETTERS[index]
    current = v.marks.get('谋死', '')
    if letter in current:
        return False
    owners = {ch: member for member in b.members(v.side)
              for ch in member.marks.get('谋死', '')}
    if letter in owners and not current:
        chosen = b.rng.choice(sorted(owners))
        source = owners[chosen]
        rest = source.marks.pop('谋死').replace(chosen, '')
        if rest:
            source.marks['谋死'] = rest
        v.marks['谋死'] = chosen
        if chosen == max(owners):
            for past in range(index + 1):
                _reward(team, past)
        b.note(v, '转移谋死' + chosen)
    else:
        v.marks['谋死'] = current + letter
        b.note(v, '获得谋死' + letter)
    return True


def begin(b, u, v):
    key = '珀萝最优系别' if v.marks.get('谋死') else '珀萝消回合'
    u.temp[key] = u.entries


def finish(b, u, v):
    if u.temp.pop('珀萝消回合', None) == u.entries and v.hp and b.purge(v):
        b.feedback_status(u, v)


def factor(u, v, element, ordinary, chosen=None):
    """489. Opposing optimal-type requests cancel, leaving the original pair."""
    offense = u.temp.get('珀萝最优系别') == u.entries
    defense = v.temp.get('珀萝最优系别') == v.entries
    if u.rules_version >= 11:
        offense = offense or u.charges['厄难择系']
        defense = defense or v.charges['厄难择系']
    if u.rules_version >= 13:
        offense = offense or u.charges['极龙择系'] == u.turn
        defense = defense or v.charges['极龙择系'] == v.turn
    if defense:
        if offense or chosen:
            return ordinary
        return min(effectiveness(element, kind) for kind in (v.element, *parts(v.element)))
    if offense:
        return best_type((u.element,), v.element)
    return best_type((element, chosen), v.element) if chosen else ordinary


def lethal_match(c, v):
    if c.user.uid != 4956 or not v.status or c.original_id is not None:
        return False
    marks = v.marks.get('谋死', '')
    return 'D' in marks or any(ch in marks and name in v.status and c.move.name.startswith(prefix)
                               for ch, (prefix, name) in CLUES.items())


def damage(b, src, dst, amount, kind, cast):
    """582–589. A zero packet never forces a KO pending live confirmation."""
    if not amount or not dst.hp or not dst.marks.get('谋死') or dst is not b.front(dst.side):
        return amount
    if (kind == '攻击' and b._current_attack(cast, src, dst)
            and lethal_match(cast, dst) and amount < dst.hp):
        b.note(dst, '谋死使本次伤害视为致死伤害')
        return dst.hp
    return amount


def advance(b, dst):
    team = b.party[1-dst.side]
    stage = team.get('谋死进度')
    if stage in STAGES[:-1]:
        index = STAGES.index(stage)
        if LETTERS[index] in dst.marks.get('谋死', ''):
            _reward(team, index)
            team['谋死进度'] = STAGES[index + 1]
            b.note(dst, f'谋死触发，对方从{stage}推进至{STAGES[index+1]}')


def reduction(b, dst):
    if dst.soul == 2153 and (stage := b.party[dst.side].get('谋死进度')):
        return STAGES.index(stage) / 10
    return 0
