"""Rules 6. Grey moth 2099, glossary 527/528, skill 38426/2506."""
from .catalog import effectiveness


def _record(b, u, label, **values):
    from .trial_souls import _record as record
    record(b, u, label, **values)


def active(b):
    return b.experimental and b.rules_version >= 6 and any(p.get('天烬海') for p in b.party)


def _sea(b, u, n):
    team = b.party[u.side]
    team['天烬海'] = team.get('天烬海', 0) + n
    _record(b, u, '己方天烬海增加', amount=n, layers=team['天烬海'])


def remove_fire(b, u):
    if u.uid != 4912 or not u.hp or u.element != '火虫' or u.memory['告天堂的残灰']:
        return False
    u.element = '虫'
    u.memory['告天堂的残灰'] = 1
    b.note(u, '消耗火系，此后获得渐烬改为增加两层天烬海')
    return True


def _gain(b, u):
    if u.memory['告天堂的残灰']:
        _sea(b, u, 2)
    elif not u.memory['渐烬耗尽']:
        cap = 5 * (1 + sum(p.out for side in (0, 1) for p in b.members(side)))
        if u.memory['渐烬'] < cap:
            u.memory['渐烬'] += 1
            _record(b, u, '获得渐烬', layers=u.memory['渐烬'])


def use(b, u, v, c):
    if (c.user is not u or c.target is not v or c.bonus or not c.move.attack
            or u.entries != c.user_entry or v.entries != c.target_entry
            or (u.charges['首次赴火'] and not u.memory['渐烬不限首次'])):
        return
    u.charges['首次赴火'] = 1
    _gain(b, u)
    if b.immune(v, '固定') and b.immune(v, '百分比'):
        # Only repeat at an observed use. No additional out-of-turn triggers.
        u.memory['渐烬不限首次'] = 1
    b.drain(u, v, v.maxhp//3, skill=False)


def opponent_use(b, u, v, c):
    if (c.user is not v or c.target is not u or c.bonus or not c.move.attack
            or u.entries != c.target_entry or v.entries != c.user_entry
            or u.charges['首次迎火']):
        return
    u.charges['首次迎火'] = 1
    u.temp['迎火减伤'] = 1
    if effectiveness(c.move.element, u.element) < 1:
        v.charges['封属'] = max(v.charges['封属'], 1)
    _record(b, u, '对手首次使用攻击技能，当回合减伤')


def priority_bonus(b, u, mid):
    return u.memory['渐烬']//5


def damage_bonus(b, u, v, c):
    return u.memory['渐烬']/10 if b._current_attack(c, u, v) else 0


def survive_damage(b, u, v, kind, loss, c):
    if u.hp or u.out or not loss or u.memory['渐烬耗尽']:
        return
    layers = u.memory.pop('渐烬', 0)
    if not layers:
        return
    # The original hit still counts. Restoring HP is a separate recovery,
    # including its ordinary bans, reductions, ledger and after-heal effects.
    if b._recover(u, u.maxhp, skill=False, lethal=True) and u.hp:
        u.memory['渐烬耗尽'] = 1
        b.cleanse(u)
        b.clear_stages(u, False)
        u.charges['免攻'] = max(u.charges['免攻'], 1)
        _sea(b, u, layers)


def end_turn(b):
    for side, party in enumerate(b.party):
        if not party.get('天烬海'):
            continue
        front = b.front(side)
        if front.uid != 4912 or not front.hp:
            party['天烬海'] -= 1
            if not party['天烬海']:
                del party['天烬海']


def after_defeat(b, u):
    # 528 says 被击败后. Do not suppress death effects as 307 does.
    if u.out and not u.temp['主动退场'] and not u.memory['消逝']:
        u.memory['消逝'] = 1
        u.maxhp = 0
        b.note(u, '天烬海使被击败的精灵消逝')
