"""圣光灵神. Its two fifth skills share a soul but not the same resurrection rule."""
from .catalog import STAGES, profile, skill

COMPONENTS = (16684, 16688, 23771, 17908, 17955, 30466, 30469)


def gain(b, u, n):
    if 38635 in u.skills:
        u.memory['神途之熠'] = min(7, u.memory['神途之熠']+n)
        b.note(u, f"神途之熠 {u.memory['神途之熠']} 层")


def revive(b, u):
    if u.hp or u.memory['重生']:
        return
    v = b.enemy(u)
    u.memory['重生'] = 1
    u.hp = u.maxhp
    b.note(u, '重生，体力回满')
    cleared = b.clear_stages(v)
    if b.purge(v) or cleared:
        u.memory['重生免异常'] = 1
    u.give('复活增威', 2, later=u.acted, removable=False)
    gain(b, u, 1)
    if u.memory['神途之熠']:
        b.cleanse(u)
        u.element = '神灵'
        b.note(u, '转为神灵系，双方无法主动切换')


def start(b, u):
    if u.element == '神灵':
        u.memory['神途之熠'] //= 2
        if not u.memory['神途之熠']:
            u.element = profile(3311)['element']
            b.note(u, '神途之熠耗尽，恢复原系别')


def power(b, c):
    u, v = c.user, c.target
    if c.id == 38635:
        c.power = sum(skill(3311, k).power for k in COMPONENTS[:u.memory['神途之熠']])//4
    if c.id == 38634:
        c.floor = 180
    if (c.id == 16688 and '疲惫' in v.status) or (c.id == 30467 and not c.first):
        c.power *= 2
    if u.value('复活增威'):
        c.power *= 2


def component(b, u, v, mid):
    if mid == 16684:
        u.give('免异常', 2, later=v.acted)
        b.clear_stages(v)
    elif mid == 23771:
        u.give('神圣领域', 3)
        v.give('输出降低', 2, .5, later=v.acted)
        u.give('失强封属', 3, later=True)
    elif mid == 17908:
        b.damage(u, v, v.memory['上次伤害'], '固定')
        u.give('增伤', 2, 1, later=True)
    elif mid == 17955:
        u.give('承伤上限', 2, 250, later=v.acted)
        b.change(u, 1, b.rng.sample(STAGES, 1))
    elif mid == 30466:
        if b.purge(v):
            u.give('额外增伤', 2, 1, later=True)
        u.give('免异常', 3, later=v.acted)
    elif mid == 30469:
        v.give('禁疗', 3, later=v.acted)
        b.change(u, 1, ('atk',))


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid in COMPONENTS:
        component(b, u, v, sid)
    elif sid == 23685:
        b.steal(u, v)
        u.give('属惫', 2, .6, later=v.acted)
        u.give('光华', 3)
    elif sid == 16686:
        b.clear_stages(v)
        b.pp(v, -2)
    elif sid == 23686:
        b.clear_stages(u, False)
        u.give('用招回复', 3, u.maxhp//2)
        u.give('受击疲惫', 2, .6, later=v.acted)
    elif sid == 16687:
        if b.chance(.1):
            b.damage(u, v, 200, '固定')
    elif sid == 23687:
        u.give('必暴', 1, later=True)
        u.give('必中', 1, later=True)
        u.give('攻击先制', 2, 1, later=True)
        v.give('耗竭', 3, 2, later=v.acted)
    elif sid == 23800:
        b.purge(v)
        u.give('闪避攻击', 2, later=v.acted)
        b.change(v, -2, b.rng.sample(STAGES, 2))
    elif sid == 25338:
        b.drain(u, v, 400 if u.hp < v.hp else 200, '固定')
        u.give('攻击疲惫', 4, .7)
        u.give('闪避攻击', 3, later=v.acted)
        u.give('命中封属', 3, later=v.acted)
    elif sid == 30467:
        u.give('承伤上限', 3, 280, later=v.acted)
    elif sid == 25339:
        b.change(u, 1)
        u.give('剑定', 3)
        u.give('先制', 1, 2, later=True)
        u.give('必暴', 1, later=True)
        u.give('必中', 1, later=True)
        u.give('归真', 5)
    elif sid == 30468:
        b.clear_stages(u, False)
        b.clear_stages(v)
        b.pp(v, -99, b.rng.sample(list(v.pp), 2+bool(u.temp['被攻击'])))
    elif sid == 38633:
        if not (b.purge(v) and b.inflict(u, v, '臣服')):
            v.charges['封属'] = 1
        if b.clear_stages(v):
            v.give('降先制', 1, 2, later=True)
    elif sid == 29506:
        u.give('弹控', 4, later=v.acted)
        if not b.inflict(u, v, '疲惫'):
            v.give('封属', 2, later=v.acted)
        u.give('闪避攻击', 4, later=v.acted)
        u.give('命中臣服', 4, later=v.acted)
        if u.hp == u.maxhp:
            for p in b.teams[u.side]:
                b.heal(p, 180)
        else:
            b.heal(u, u.maxhp*(2 if u.low else 1)//3)
    elif sid == 29507:
        boosted = bool(u.status or v.status)
        b.change(u, 2 if boosted else 1)
        if boosted:
            b.cleanse(u)
        u.give('归真', 4, 2)
        u.give('必暴', 2, later=True)
        u.give('必中', 2, later=True)
        u.give('先制', 2, 2, later=True)
    elif sid == 38634:
        n = sum(len(b.clear_stages(p, up)) for p in (u, v) for up in (True, False))
        b.damage(u, v, 70*n, '固定')
        u.give('吸血', 3, .7)
    elif sid == 38635:
        for mid in COMPONENTS[:u.memory['神途之熠']]:
            component(b, u, v, mid)
        b.heal(u, u.maxhp)
    else:
        return False
    if sid in (38633,29506,29507) and not u.memory[f'首效{sid}']:
        u.memory[f'首效{sid}'] = 1
        gain(b, u, 2)
    return True


def used(b, c):
    u, v = c.user, c.target
    if c.move.attack:
        b.damage(u, v, u.memory['上次受击']//2, '固定')
    if u.value('光华'):
        b.steal(u, v)
    if u.value('归真'):
        n = u.maxhp*(u.value('归真') if u.low else 1)//3
        b.heal(u, n)
        b.damage(u, v, n, '百分比')


def end(b, u, v):
    if u.value('剑定'):
        b.change(u, 1, ('atk', 'spe'))
    if u.value('神圣领域'):
        b.change(u, 1, ('atk', 'spe', 'acc'))


def verdict(b, c, ko):
    u = c.user
    if c.id == 38634:
        if ko:
            gain(b, u, 2)
        else:
            for p in b.teams[u.side]:
                if p is not u:
                    b.heal(p, 70)
    if ko and (c.id == 30469 or (c.id == 38635 and u.memory['神途之熠'] == 7)):
        b.party[c.target.side]['下一攻击无效'] = True
