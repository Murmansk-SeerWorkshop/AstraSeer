"""狂沙之主·萨特. The two souls attach different effects at different times."""
from .catalog import STAGES, effectiveness


def dust(b,u):
    u.charges['黯穹之尘']=1
    if u.low:
        b.purge(b.enemy(u))
    b.note(u,'获得黯穹之尘')


def enter(b,u):
    if u.soul == 2079:
        dust(b,u)


def fifth_factor(u,v):
    fifth = next(m for m in u.skills.values() if m.fifth)
    return effectiveness(fifth.element,v.element) if fifth.attack else None


def start(b,u):
    if 2*u.hp > u.maxhp:
        u.temp['沙限'] = 1
    if u.low and u.soul == 2079:
        u.temp['先制'] += 2
        if effectiveness(u.element,b.enemy(u).element) > fifth_factor(u,u):
            b.cleanse(u)


def cap(b,u,src,amount,cast):
    if not u.temp['沙限']:
        return amount
    threshold = fifth_factor(src,u) if u.soul == 2079 and cast else None
    tighter = threshold is not None and cast.factor > threshold
    limit = u.maxhp//(4 if tighter else 2)
    if tighter and amount > limit:
        b.heal(u,u.maxhp//2,skill=False)
    return min(amount,limit)


def opponent_used(b,u,c):
    key = '攻击' if c.move.attack else '属性'
    past = u.marks.get('上次对手招式')
    u.marks['上次对手招式'] = key
    if not past:
        return
    if key == past:
        u.charges['免异常'] = 1
    else:
        u.temp['对手变招'] = 1
        if u.soul == 1578:
            u.give('黯天之尘',1,later=True,removable=False)


def battle_end(b,u,v):
    if u.soul == 1578 and u.low:
        u.give('先制',1,2,later=True,removable=False)
        if u.temp['对手变招']:
            b.purge(v)
    if u.soul == 2079 and u.temp['对手变招']:
        dust(b,u)


def priority(u,v):
    n = int(bool(u.charges['黯天之尘'] or u.value('黯天之尘')))
    if u.charges['黯穹之尘']:
        # Working approximation of 克制系数的级数, explicitly flagged in the notes.
        n += int(effectiveness(u.element,v.element))
    return n


def spent(b,u,m):
    if not m.attack:
        return
    u.temp['旧尘'] = u.spend('黯天之尘') or u.value('黯天之尘')
    u.temp['新尘'] = bool(u.charges['黯穹之尘'])
    if u.temp['旧尘'] or u.temp['新尘']:
        b.pp(u,2)


def power(b,c):
    u,v = c.user,c.target
    if u.temp['旧尘'] or u.temp['新尘']:
        c.multiplier *= 1.8
    if c.id in (35790,38118):
        c.ignore_shield = True
    if c.id == 35790 and not v.status:
        c.multiplier *= 1.5
    if c.id == 35792 and v.status:
        c.multiplier *= 2
    if c.id == 38118:
        c.multiplier *= 2 if v.status else 1.5


def used(b,c):
    if c.id == 22410 and c.missed:
        b.heal(c.user,c.user.maxhp//4)


def hit(b,c):
    u,v,sid = c.user,c.target,c.id
    if c.move.attack and u.temp['新尘']:
        u.spend('黯穹之尘')
    if sid == 22409:
        b.change(v,-1,('spe',))
        b.change(v,-2,('acc',))
    elif sid == 22410:
        b.inflict(u,v,'害怕')
    elif sid == 24930:
        for key in ('免弱化','免异常','地岩装甲'):
            u.give(key,3,later=v.acted)
    elif sid == 27922:
        u.give('反暴',3,later=v.acted)
        b.change(u,2,b.rng.sample(STAGES,2))
    elif sid == 35788:
        if b.reverse_up(v):
            v.charges['封属'] = 1
        else:
            b.clear_stages(v)
        b.drain(u,v,v.maxhp//(2 if u.low else 4))
    elif sid == 35790:
        b.drain(u,v,400 if u.hp<v.hp else 200,'固定')
    elif sid == 27923:
        u.give('弹控',4,later=v.acted)
        u.give('沙尘闪避',3,later=v.acted)
        u.give('减粉',4,.4,later=v.acted)
        u.give('沙尘反制',3,later=v.acted)
    elif sid == 27924:
        b.change(u,2 if u.hp*2>u.maxhp else 1)
        u.give('吸取',4,3)
        u.give('无视强化',2,later=True)
        u.give('先制',2,2,later=True)
    elif sid in (35792,38118):
        if b.reverse_down(u):
            v.give('封属',2,later=v.acted)
        if sid == 35792 and not v.status:
            b.damage(u,v,250,'真实')
        elif sid == 38118:
            if v.status:
                b.drain(u,v,250,'固定')
            else:
                n = min(250,v.hp)
                v.hp -= n
                b.heal(u,n,skill=False)
                b.note(u,f'汲取 {n} 点体力')
                b.blessing(v)
    elif sid in (35793,38348):
        if sid == 35793:
            u.charges['黯天之尘'] = 1
        else:
            dust(b,u)
        if b.purge(v) or (u.low and sid == 38348):
            b.inflict(u,v,'石化')
            if sid == 38348:
                b.inflict(u,v,'臣服')
        if not b.inflict(u,v,'束缚'):
            b.damage(u,v,u.maxhp*3//10,'真实' if b.immune(v,'百分比') else '百分比')
    elif sid not in (35789,35791,10121,13577):
        return False


def verdict(b,c,ko):
    u,v = c.user,c.target
    if c.id in (35793,38348) and ko:
        b.party[v.side]['下一攻击无效'] = True
    elif c.id == 38348:
        if c.damage:
            b.heal(u,c.damage//2)
        else:
            v.give('禁换',2,later=True)
    elif c.id == 35789 and not ko:
        u.give('先制',1,1,later=True)
    elif c.id == 35791 and not ko:
        u.give('必暴',2,later=True)
