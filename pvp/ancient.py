"""乔列尼德, with pre-order skill-type checks and the mark on the next entrant."""
from .oracle import draw as draw_statuses
from .state import CONTROL, RESTRICT
from .soul_terms import _verified
from .peak_terms import params
from .terms import status_name

PRIORITY, DIVISOR, SHIELD, GUARDS, REDUCTION, PER_FALLEN, THRESHOLD, _ = _verified(
    832, 1116, (1, 3, 100, 2, 50, 10, 30, 1))


def enter(b, u):
    live = sum(p.hp > 0 for p in b.teams[u.side])
    dead = b.fallen(u.side)
    shield = min(600, SHIELD*live) if u.soul == 832 else 100*live
    u.shield += shield
    u.charges['古龙增伤'] = dead
    if u.soul == 832:
        if shield < 300:
            u.charges['减半'] = GUARDS
        if dead*PER_FALLEN < THRESHOLD:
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


def same(u, move):
    return u.last_move and move.attack == (u.marks.get('上次入魅') or u.skills[u.last_move].attack)


def selected(b, u, sid, other):
    if not isinstance(sid, int):
        return
    if not u.last_move:
        if u.soul == 2005:
            u.temp['初选'] = 1
        return
    if u.soul == 2005:
        u.temp['威慑'] = 1
    if same(u, b.effective_move(u, sid)):
        if u.soul == 2005:
            b.pp(u, 1)
    else:
        amount = u.maxhp//3 if u.soul == 2005 else min(u.maxhp-u.hp, u.maxhp//DIVISOR)
        n = b.heal(u, amount, skill=False)
        if u.soul == 2005:
            u.temp['古龙伤害'] = n
        else:
            b.damage(u, b.enemy(u), amount, '百分比')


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
            b.drain(u, v, n*params(38074, 2171)[0]*(2 if v.up else 1), '固定')
            if v.up:
                divisor, code = params(38074, 2327)
                b.drain(u, v, v.maxhp//divisor)
                if u.hp < u.maxhp:
                    b.inflict(u, v, status_name(code))
        if b.steal(u, v):
            turns = params(38074, 872)[0] if sid == 38074 else params(31565, 985)[0]
            v.give('封属', turns, later=v.acted or sid==31565)
        haste = params(38074, 843) if sid == 38074 else params(31565, 843)
        u.give('先制', *haste, later=True)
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
            v.charges['技能无效'] = params(25892, 1289)[0]
        base, step, cap = params(25892, 837)
        b.drain(u, v, min(cap, base+step*max(0, u.uses[sid]-1)), '固定')
    elif sid == 31568:
        u.give('抵减', 2, 200, missed_window=v.acted)
    elif sid == 25893:
        b.change(u, params(25893, 885)[0] * (2 if u.hp > v.hp else 1))
        divisor, threshold = params(25893, 1290)
        amount = u.maxhp//divisor
        if u.hp*threshold < u.maxhp:
            b.damage(u, v, amount, '固定')
        b.heal(u, amount)
        u.give('弹控', *params(25893, 191), missed_window=v.acted)
    elif sid == 31569:
        if b.purge(v):
            b.change(u, *params(31569, 959))
        threshold, chance, count = params(31569, 1291)
        if c.damage > threshold:
            # The data gives the number of ailments but not their pool.
            if b.rules_version >= 11 and b.party[u.side].get('堕灵神谕'):
                for status in draw_statuses(b, u, CONTROL, count):
                    b.inflict(u, v, status, chance=chance/100)
            else:
                for _ in range(count):
                    b.inflict(u, v, b.rng.choice(CONTROL), chance=chance/100)
    elif sid == 29142:
        before = sum(u.stages.values())
        u.stages = v.stages.copy()
        if sum(u.stages.values()) > before:
            gain(b, u)
        else:
            intimidate(b, u, v, u.memory['逆命之威'])
        u.give('弹控', params(29142, 191)[0], missed_window=v.acted)
        if b.cleanse(u):
            v.give('禁换', params(29142, 2332)[0], later=True)
        divisor, threshold = params(29142, 1239)
        amount = u.maxhp//divisor
        low = u.hp*threshold < u.maxhp
        if b.rules_version >= 12:
            b.heal_with_damage(u, v, amount, attach=low)
        else:
            if low:
                b.damage(u, v, amount, '百分比')
            b.heal(u, amount)
        b.damage(u, v, params(29142, 2330)[0]*b.previous_fixed//100, '百分比')
    elif sid == 38075:
        if b.purge(v):
            b.change(v, -params(38075, 1234)[0])
        high, count = params(38075, 2337)
        low, turns, _ = params(38075, 793)
        if c.damage > high:
            pool = [k for k in CONTROL if k not in RESTRICT]+['烧伤','冻伤','流血','中毒','寄生']
            for key in draw_statuses(b, u, pool, count):
                b.inflict(u, v, key)
        elif c.damage < low:
            u.give('龙寤', turns, later=True)
    elif sid == 38076:
        if c.broke_guard:
            b.purge(v)
        chance, code, loss = params(38076, 1837)
        if not b.inflict(u, v, status_name(code), chance=chance/100):
            b.change(u, -loss)
        if c.crit:
            u.give('免攻', params(38076, 2334)[0], later=True)
    elif sid != 31570:
        return False
    return True


def verdict(b, c, ko):
    u = c.user
    if c.id == 31570:
        if ko and c.allows(672):
            b.heal(u, u.maxhp)
        elif not ko and c.allows(582):
            u.give('必暴', *params(31570, 582), later=True)
    elif c.id == 38076 and c.allows(2333):
        per_mark, percent = params(38076, 2333)
        if ko:
            u.maxhp += per_mark*c.target.memory['荒古之慑']
            b.heal(u, u.maxhp)
        else:
            b.heal(u, (u.maxhp-u.hp)*percent//100)
