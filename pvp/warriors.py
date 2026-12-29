"""Monster-specific, phase-local operations for 4766 and 3586."""
from . import primitives as fx
from .peak_terms import params
from .soul_terms import _verified
from .terms import status_name

GAIA_HEAL, GAIA_DAMAGE, GAIA_BOOST, _ = _verified(1967, 2377, (6, 6, 50, 1))
TYPE_CAP, RESIST, HIT_THRESHOLD, STAGE_COUNT, _, REDUCTION, REVIVE_DIVISOR, _ = _verified(
    879, 1171, (2, 15, 280, 3, 1, 50, 2, 1))

GUARD_TURNS, GUARD_DIVISOR, GUARD_TRUE_DAMAGE = params(29045, 1693)
RESTORE_TURNS, RESTORE_DIVISOR, LOW_DIVISOR = params(29046, 1065)
BLOOD_SHIELD, BLOOD_DAMAGE, BLEED_CHANCE, BLEED_CODE = params(26057, 1751)
GAIA_HITS = {
    29045: (fx.give('弹控', *params(29045, 191), start=fx.ON_ACTION),
            fx.give('免弱化', *params(29045, 47), start=fx.ON_ACTION),
            fx.give('免攻', *params(29045, 2301), start=fx.ON_ACTION), fx.give('神罡', GUARD_TURNS)),
    37919: (fx.clear().then(fx.give('输出上限', 3, 300, start=fx.ON_ACTION, foe=True)),
            fx.give('最低伤害', 3, 300, start=fx.NEXT)),
    37920: (fx.purge().then(fx.give('转化', 1, start=fx.NEXT)), fx.give('终末', 3)),
}
INCAROS_HITS = {
    31897: (fx.purge().then(fx.give('禁疗', *params(31897, 797), start=fx.ON_ACTION, foe=True)),),
    26026: (fx.give('免异常', 4, start=fx.ON_ACTION), fx.give('免弱化', 4, start=fx.ON_ACTION),
            fx.give('暴击率', 3, 5/16, start=fx.NEXT)),
    31836: (fx.steal().then(fx.give('增伤', 2, start=fx.NEXT)),),
    26027: (fx.change(2, ('atk',)), fx.change(1, ('def', 'spd')),
            fx.give('用招回复', 3, 250), fx.give('抵减', 3, 250, start=fx.ON_ACTION)),
}


def advance(b, u):
    if '武道' not in u.marks:
        return
    path = '血天邪' if u.marks['逆转'] else '血邪天'
    pos = path.index(u.marks['武道'])
    u.marks['武道'] = path[(pos+1) % 3]
    b.note(u, '武道衍化至' + u.marks['武道'] + '之道')
    if u.spend('衍化强化'):
        b.change(u, 1)
    # A complete path winds once around 血、邪、天. Reversing over the
    # same edge cancels that step, so 血→邪→血 twice never refills PP.
    step = -1 if u.marks['逆转'] and not b.legacy_replay else 1
    u.memory['衍化次数'] += step
    if abs(u.memory['衍化次数']) >= 3 and u.marks['武道'] == '血':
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
    if fx.hit(b, c, GAIA_HITS):
        return True
    u, v, sid = c.user, c.target, c.id
    if sid == 37909:
        if b.purge(v):
            b.pp(v, -99, [s.id for s in v.skills.values() if s.attack])
        advance(b, u)
        turns, extra = params(37909, 693)
        u.give('额外增伤', turns, extra/100, later=True)
    elif sid == 29046:
        u.marks['逆转'] = False
        u.charges['衍化强化'] = params(29046, 2293)[0]
        b.change(u, params(29046, 885)[0] * (2 if u.hp > v.hp else 1))
        u.give('归真', RESTORE_TURNS, 2)
        u.give('先制', *params(29046, 843), later=True)
    elif sid == 37910:
        if b.reverse_down(u):
            b.inflict(u, v, status_name(*params(37910, 733)))
        u.marks['逆转'] = True
        stored = u.memory.pop('抵挡', 0)
        b.damage(u, v, min(stored, u.maxhp*params(37910, 2292)[0]//100), '固定')
    elif sid == 37911:
        if c.limited:
            chance, code = params(37911, 2300)
            b.inflict(u, v, status_name(code), chance=chance/100)
        if b.steal(u, v):
            v.give('封属', *params(37911, 985), later=True)
        lock, weaken, reduction = params(37911, 2291)
        if u.marks['逆转']:
            v.give('输出降低', weaken, reduction/100, missed_window=v.acted)
        else:
            v.give('禁疗', lock, missed_window=v.acted)
    elif sid == 29051:
        u.give('弹控', 5, missed_window=v.acted)
        u.give('免弱化', 5, missed_window=v.acted)
        if c.first:
            u.give('弱攻无效', 1)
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
            b.damage(u, v, GUARD_TRUE_DAMAGE, '真实')
        else:
            b.damage(u, v, v.maxhp//GUARD_DIVISOR, '百分比')
    if factor := u.value('归真'):
        # 29052 uses the same named buff but has no low-HP clause.
        if factor == 1:
            n = u.maxhp//3
        else:
            n = u.maxhp * (factor if u.hp*LOW_DIVISOR < u.maxhp else 1) // RESTORE_DIVISOR
        b.heal_with_damage(u, v, n)
    if u.value('终末') and c.move.attack:
        b.damage(u, v, max(u.stat('atk'), u.stat('spa'))*3//10, '百分比')
    b.damage(u, v, v.maxhp*(2 if u.marks['武道'] == '邪' else 1)//GAIA_DAMAGE, '百分比')


def shield_broken(b, u):
    if u.spend('血色护盾'):
        v = b.enemy(u)
        b.damage(u, v, BLOOD_DAMAGE, '固定')
        b.inflict(u, v, status_name(BLEED_CODE), chance=BLEED_CHANCE/100)


def incaros(b, c):
    if fx.hit(b, c, INCAROS_HITS):
        return True
    u, v, sid = c.user, c.target, c.id
    if sid == 31894:
        if b.reverse_up(v, 2):
            u.give('先制', 1, *params(31894, 970), later=True)
        else:
            b.clear_stages(v)
        b.heal(u, c.damage*params(31894, 101)[0]//100)
    elif sid == 26056:
        u.give('反馈', *params(26056, 922))
        group, amount = params(26056, 1013)
        u.shield += u.up//group*amount
        u.give('狂热', params(26056, 1336)[0])
    elif sid == 31895:
        amount = b.consume_shield(u) if b.rules_version >= 5 and b.experimental else b.clear_shield(u)
        b.damage(u, v, amount, '固定')
    elif sid == 26057:
        b.change(u, params(26057, 885)[0] * (2 if u.hp > v.hp else 1))
        divisor, threshold = params(26057, 1239)
        amount = u.maxhp//divisor
        low = u.hp*threshold < u.maxhp
        if b.rules_version >= 12:
            b.heal_with_damage(u, v, amount, attach=low)
        else:
            if low:
                b.damage(u, v, amount, '百分比')
            b.heal(u, amount)
        u.shield += BLOOD_SHIELD
        u.charges['血色护盾'] = 1
    elif sid == 31896:
        if not (u.hp > v.hp and b.inflict(u, v, '害怕', chance=.5)):
            b.purge(v)
        u.charges['抵减'] = u.temp['造成攻击伤害' if b.rules_version >= 5 else '造成伤害']
    elif sid == 38119:
        n = (b.consume_shield(u) if b.rules_version >= 5 and b.experimental else b.clear_shield(u)) or c.cost
        b.damage(u, v, n, '固定')
        if not v.down:
            b.heal(u, c.damage)
        v.give('降先制', *params(38119, 619), later=True)
    else:
        return False
    return True


def verdict(b, c, ko):
    u, v = c.user, c.target
    if c.id == 38119 and not ko and c.allows(2351):
        drop, turns = params(38119, 2351)
        if not b.change(v, -drop):
            v.give('禁换', turns, later=True)
    if c.id == 31897:
        if ko and c.allows(1156):
            fx.run(b, u, v, '击败判定', fx.RESTORE)
        elif not ko and c.allows(1285):
            b.pp(v, -params(31897, 1285)[0])
    if c.id == 29051 and ko and c.first:
        u.give('弱攻无效', 1, later=True)
