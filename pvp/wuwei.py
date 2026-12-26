"""无为觉者. Observe the selected slot's PP before inversion, including the zero-cap fifth."""
from .catalog import STAGES


def before_use(b,u,m):
    u.temp['零气'] = not u.pp[m.id]
    if not u.temp['零气']:
        b.cleanse(u)
        u.charges['免异常'] = 1
    return u.temp['零气']


def power(b,c):
    if c.id == 37460:
        n = c.user.memory['万相乖离']
        c.power += 50*n
        if n >= 1 or c.user.element == c.target.element:
            c.power += 170


def hit(b,c):
    u,v,sid = c.user,c.target,c.id
    if sid == 28776:
        b.change(u,2,('def','spd'))
    elif sid == 28777:
        u.give('免物攻伤害',2,later=v.acted)
        u.give('避特攻',2,later=v.acted)
    elif sid in (37452,37453):
        b.change(v if sid==37452 else u,-1 if sid==37452 else 1,b.rng.sample(STAGES,3))
    elif sid == 28778:
        b.clear_stages(u,False)
        b.clear_stages(u)
    elif sid == 37454:
        v.give('降先制',2,2,later=True)
    elif sid == 37455:
        b.pp(v,-2)
    elif sid == 28779:
        for p in (u,v):
            p.give('禁换',2,later=True)
    elif sid == 37456:
        v.limit_hp(v.maxhp-50)
    elif sid == 37457 and c.first:
        u.temp['无圣显'] = 1
    elif sid == 37458:
        if not b.purge(v):
            b.pp(v,-99)
        if b.steal(u,v):
            b.pp(v,-99)
        b.pp(v,-1)
        selected = v.temp['选择编号']
        if selected and not v.pp[selected] and not v.acted:
            v.give('停动',1,removable=False)
    elif sid == 28780:
        for key in ('免异常','免弱化'):
            u.give(key,5,later=v.acted)
        u.give('十玄',4,later=v.acted)
    elif sid == 28781:
        b.change(u,2 if u.hp==u.maxhp else 1)
        u.give('吸取',4,3)
        u.give('先制',2,2,later=True)
    elif sid == 37459:
        b.pp(u,4)
        if b.clear_stages(u,False):
            b.inflict(u,v,'臣服')
        if v.temp['已切换'] and not b.inflict(u,v,'臣服'):
            b.inflict(u,v,'束缚')
    elif sid == 37460:
        n = u.memory['万相乖离']
        if c.first or n >= 2:
            b.pp(v,-1)
        if not c.first or n >= 3:
            b.purge(v)
        if not v.status or n >= 4:
            b.drain(u,v,v.maxhp//3)
        if v.status or n >= 5:
            b.inflict(u,v,'臣服')
        if v.hp < 300 or n >= 6:
            b.ko(u,v)


def used(b,c):
    u = c.user
    if u.temp['零气'] and u.memory['万相乖离'] < 6:
        u.memory['万相乖离'] += 1
        b.note(u,f'万相乖离 {u.memory["万相乖离"]} 层')


def opponent_used(b,u,c):
    if u.value('十玄'):
        if c.move.attack:
            b.inflict(u,c.user,'束缚',later=True)
        else:
            b.heal(u,u.maxhp//3)
            b.damage(u,c.user,u.maxhp//3,'百分比')


def battle_end(b,u,v):
    if u.temp['使用技能']:
        return
    # Capture the conditions once, then purge the old effects before adding new ones.
    for sid,condition in ((28781,v.up),(37458,bool(u.status)),
                          (28780,not v.temp['使用技能'] and not v.temp['已切换']),(37459,u.hp < u.maxhp)):
        if not condition or not u.pp.get(sid):
            continue
        b.pp(u,-99,[sid])
        b.note(u,'触发无为 · '+u.skills[sid].name)
        if sid == 37458:
            v.give('禁换',1,later=True)
        elif sid == 28780:
            b.pp(v,-2)
        elif sid == 28781:
            b.purge(v)
        else:
            v.give('降先制',1,2,later=True)


def verdict(b,c,ko):
    if not ko:
        return
    u,v = c.user,c.target
    if c.id == 37459 and '臣服' in v.status:
        b.party[v.side]['继任臣服'] = True
    u.memory['万相乖离'] = 0
    for p in b.teams[v.side]:
        if not p.hp and not p.reserve and not p.memory['消逝']:
            p.memory['消逝'] = 1
            p.maxhp = 0
            b.note(p,'消逝')
