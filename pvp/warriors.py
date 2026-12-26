"""Monster-specific, phase-local operations for 4766 and 3586."""


def advance(b, u):
    path = '血天邪' if u.marks['逆转'] else '血邪天'
    pos = path.index(u.marks['武道'])
    u.marks['武道'] = path[(pos+1) % 3]
    b.note(u, '武道衍化至' + u.marks['武道'] + '之道')
    if u.spend('衍化强化'):
        b.change(u, 1)
    u.memory['衍化次数'] += 1
    if u.memory['衍化次数'] >= 3 and u.marks['武道'] == '血':
        b.pp(u, 99)
        u.memory['衍化次数'] = 0


def guard(b, c):
    """Called once per incoming attack, before the hit callbacks."""
    u, v = c.user, c.target
    mode = v.marks['武道']
    trigger = ((mode == '血' and v.field_turns <= 10)
               or (mode == '邪' and u.stay > 2)
               or (mode == '天' and not c.crit))
    if not trigger:
        return
    if v.marks['逆转']:
        c.reflect = True
    else:
        v.memory['抵挡'] += c.raw
        c.invalid = c.blocked = True
        b.note(v, f'{mode}之道抵挡 {c.raw}')
    advance(b, v)


def gaia(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid == 37909:
        if b.purge(v):
            b.pp(v, -99, [s.id for s in v.skills.values() if s.attack])
        advance(b, u)
        u.give('额外增伤', 1, .5, later=True)
    elif sid == 29045:
        u.give('弹控', 5, later=v.acted)
        u.give('免弱化', 5, later=v.acted)
        u.give('免攻', 2, later=v.acted)
        u.give('神罡', 3)
    elif sid == 29046:
        u.marks['逆转'] = False
        u.charges['衍化强化'] = 1
        b.change(u, 2 if u.hp > v.hp else 1)
        u.give('归真', 4, 2)
        u.give('先制', 2, 2, later=True)
    elif sid == 37910:
        if b.reverse_down(u):
            b.inflict(u, v, '害怕')
        u.marks['逆转'] = True
        stored = u.memory.pop('抵挡', 0)
        b.damage(u, v, min(stored, u.maxhp*3//2), '固定')
    elif sid == 37911:
        if c.limited:
            b.inflict(u, v, '害怕')
        if b.steal(u, v):
            v.give('封属', 2, later=True)
        if u.marks['逆转']:
            v.give('输出降低', 2, .5, later=v.acted)
        else:
            v.give('禁疗', 2, later=v.acted)
    elif sid == 29051:
        u.give('弹控', 5, later=v.acted)
        u.give('免弱化', 5, later=v.acted)
        if c.first:
            u.give('弱攻无效', 1)
    elif sid == 37919:
        if b.clear_stages(v):
            v.give('输出上限', 3, 300, later=v.acted)
        u.give('最低伤害', 3, 300, later=True)
    elif sid == 37920:
        if b.purge(v):
            u.give('转化', 1, later=True)
        u.give('终末', 3)
    elif sid == 29052:
        b.change(u, 2 if u.hp > v.hp else 1)
        u.give('归真', 4)
        u.give('先制', 2, 2, later=True)
    elif sid == 37921:
        if b.clear_stages(v):
            b.heal(u, u.maxhp)
        if not c.crit:
            u.give('必暴', 1, later=True)
    else:
        return False
    return True


def gaia_after(b, c):
    u, v = c.user, c.target
    if u.value('神罡'):
        if b.immune(v, '百分比'):
            b.damage(u, v, 250, '真实')
        else:
            b.damage(u, v, v.maxhp//3, '百分比')
    if u.value('归真'):
        n = u.maxhp * (u.value('归真') if u.low else 1) // 3
        b.heal(u, n)
        b.damage(u, v, n, '百分比')
    if u.value('终末') and c.move.attack:
        b.damage(u, v, max(u.stat('atk'), u.stat('spa'))*3//10, '百分比')
    b.damage(u, v, v.maxhp//(3 if u.marks['武道'] == '邪' else 6), '百分比')


def shield_broken(b, u):
    if u.spend('血色护盾'):
        v = b.enemy(u)
        b.damage(u, v, 400, '固定')
        b.inflict(u, v, '流血')


def incaros(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid == 31894:
        if b.reverse_up(v, 2):
            u.give('先制', 1, 1, later=True)
        else:
            b.clear_stages(v)
        b.heal(u, c.damage)
    elif sid == 26056:
        u.give('反馈', 4)
        u.shield += u.up*50
        u.give('狂热', 3)
    elif sid == 31895:
        amount = b.clear_shield(u)
        b.damage(u, v, amount, '固定')
    elif sid == 26057:
        b.change(u, 2 if u.hp > v.hp else 1)
        if u.low:
            b.damage(u, v, u.maxhp//2, '百分比')
        b.heal(u, u.maxhp//2)
        u.shield += 400
        u.charges['血色护盾'] = 1
    elif sid == 31896:
        if not (u.hp > v.hp and b.inflict(u, v, '害怕', chance=.5)):
            b.purge(v)
        u.charges['抵减'] = u.temp['造成伤害']
    elif sid == 38119:
        n = b.clear_shield(u) or c.cost
        b.damage(u, v, n, '固定')
        if not v.down:
            b.heal(u, c.damage)
        v.give('降先制', 2, 2, later=True)
    elif sid == 31897:
        if b.purge(v):
            v.give('禁疗', 2, later=v.acted)
    elif sid == 26026:
        u.give('免异常', 4, later=v.acted)
        u.give('免弱化', 4, later=v.acted)
        u.give('暴击率', 3, 5/16, later=True)
    elif sid == 31836:
        if b.steal(u, v):
            u.give('增伤', 2, 1, later=True)
    elif sid == 26027:
        b.change(u, 2, ('atk',))
        b.change(u, 1, ('def', 'spd'))
        u.give('用招回复', 3, 250)
        u.give('抵减', 3, 250, later=v.acted)
    else:
        return False
    return True


def verdict(b, c, ko):
    u, v = c.user, c.target
    if c.id == 38119 and not ko and not b.change(v, -1):
        v.give('禁换', 2, later=True)
    if c.id == 31897:
        if ko:
            b.heal(u, u.maxhp)
            b.pp(u, 99)
        else:
            b.pp(v, -1)
    if c.id == 29051 and ko and c.first:
        u.give('弱攻无效', 1, later=True)
