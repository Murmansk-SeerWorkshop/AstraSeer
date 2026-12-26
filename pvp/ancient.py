"""乔列尼德, with pre-order skill-type checks and the mark on the next entrant."""
from .state import CONTROL, RESTRICT


def enter(b, u):
    live = sum(p.hp > 0 for p in b.teams[u.side])
    dead = sum(p.out and not p.memory['消逝'] for p in b.teams[u.side])
    u.shield += 100*(min(6, live) if u.soul == 832 else live)
    u.charges['古龙增伤'] = dead
    if u.soul == 832:
        if live < 3:
            u.charges['减半'] = 2
        if dead < 3:
            u.charges['破晓'] = 1
    else:
        u.charges['破晓'] = live//2
        u.charges['抵暴'] = live//3
        u.charges['古龙减伤'] = dead//2
        u.charges['额外荒古'] = dead//3
        u.charges['终止衍化'] = (min(live, 3)+min(dead, 3))//2
    b.note(u, f'入场护盾 {u.shield}')


def intimidate(b, u, v, n):
    if n:
        v.memory['荒古之慑'] = min(5, v.memory['荒古之慑']+n+u.charges['额外荒古'])
        b.note(v, f"荒古之慑 {v.memory['荒古之慑']} 层")


def gain(b, u):
    u.memory['逆命之威'] = min(5, u.memory['逆命之威']+1)
    b.note(u, f"逆命之威 {u.memory['逆命之威']} 层")


def same(u, sid):
    return u.last_move and u.skills[sid].attack == u.skills[u.last_move].attack


def selected(b, u, sid, other):
    if not isinstance(sid, int):
        return
    if not u.last_move:
        if u.soul == 2005:
            u.temp['初选'] = 1
        return
    if u.soul == 2005:
        u.temp['威慑'] = 1
    if same(u, sid):
        if u.soul == 2005:
            b.pp(u, 1)
    else:
        n = b.heal(u, u.maxhp//3, skill=False)
        if u.soul == 2005:
            u.temp['古龙伤害'] = n
        else:
            b.damage(u, b.enemy(u), u.maxhp//3, '百分比')


def acted(b, u):
    v = b.enemy(u)
    b.damage(u, v, u.temp.pop('古龙伤害', 0), '百分比')
    if u.temp.pop('威慑', 0):
        intimidate(b, u, v, 1)


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid in (31565,38074):
        if sid == 38074:
            n = sum(-n for n in u.stages.values() if n < 0)
            b.drain(u, v, n*(90 if v.up else 45), '固定')
            if v.up:
                b.drain(u, v, v.maxhp//4)
                if u.hp < u.maxhp:
                    b.inflict(u, v, '焚烬')
        if b.steal(u, v):
            v.give('封属', 2 if sid == 38074 else 1, later=v.acted or sid==31565)
        u.give('先制', 2, 2, later=True)
    elif sid == 22999:
        b.damage(u, v, v.hp*b.rng.randint(20,50)//100, '百分比')
    elif sid == 31567:
        party = b.party[v.side]
        party['龙神惩戒'] = min(4, party.get('龙神惩戒', 0)+1)
    elif sid == 25892:
        success = False
        for key, n in b.clear_stages(u, False).items():
            if b.change(v, -2*n, (key,)):
                success = True
        if success:
            v.charges['技能无效'] = 1
        b.drain(u, v, min(450,150+100*u.uses[sid]), '固定')
    elif sid == 31568:
        u.give('抵减', 2, 200, later=v.acted)
    elif sid == 25893:
        b.change(u, 2 if u.hp > v.hp else 1)
        if u.hp*3 < u.maxhp:
            b.damage(u, v, u.maxhp, '固定')
        b.heal(u, u.maxhp)
        u.give('弹控', 5, later=v.acted)
    elif sid == 31569:
        if b.purge(v):
            b.change(u, 1)
        if c.damage > 300:
            b.inflict(u, v, b.rng.choice(CONTROL), chance=.7)
    elif sid == 29142:
        before = sum(u.stages.values())
        u.stages = v.stages.copy()
        if sum(u.stages.values()) > before:
            gain(b, u)
        else:
            intimidate(b, u, v, u.memory['逆命之威'])
        u.give('弹控', 5, later=v.acted)
        if b.cleanse(u):
            v.give('禁换', 2, later=True)
        if u.low:
            b.damage(u, v, u.maxhp, '百分比')
        b.heal(u, u.maxhp)
        b.damage(u, v, 2*b.previous_fixed, '百分比')
    elif sid == 38075:
        if b.purge(v):
            b.change(v, -1)
        if c.damage > 300:
            pool = [k for k in CONTROL if k not in RESTRICT]+['烧伤','冻伤','流血','中毒','寄生']
            for key in b.rng.sample(pool,3):
                b.inflict(u, v, key)
        elif c.damage < 300:
            u.give('龙寤', 2, later=True)
    elif sid == 38076:
        if c.broke_guard:
            b.purge(v)
        if not b.inflict(u, v, '臣服'):
            b.change(u, -1)
        if c.crit:
            u.give('免攻', 1, later=True)
    elif sid != 31570:
        return False
    return True


def verdict(b, c, ko):
    u = c.user
    if c.id == 31570:
        if ko:
            b.heal(u, u.maxhp)
        else:
            u.give('必暴', 2, later=True)
    elif c.id == 38076:
        if ko:
            u.maxhp += 45*c.target.memory['荒古之慑']
            b.heal(u, u.maxhp)
        else:
            b.heal(u, (u.maxhp-u.hp)*45//100)
