"""艾夏拉."""
from . import primitives as fx
from .peak_terms import params
from .soul_terms import _verified
from .terms import status_name

BONUS, REDUCTION, START_STATUS, PRIORITY, END_STATUS, _ = _verified(959, 1249, (50, 50, 8, 1, 8, 1))

ILLUSION = params(26274, 1322)[0]
if ILLUSION != params(26274, 1235)[0]:
    raise ValueError('虚妄幻境的反制与闪避时长不一致，需拆分计时')
HITS = {
    26274: (fx.give('弹控', *params(26274, 191), start=fx.ON_ACTION),
            fx.give('虚妄幻境', ILLUSION, start=fx.ON_ACTION)),
}

START = (fx.clear().then(fx.inflict(status_name(START_STATUS))),)
BOOST = (fx.give('吸取', *params(26275, 971)[:2]),
         fx.give('先制', *params(26275, 843), start=fx.NEXT),
         fx.give('必暴', *params(26275, 58), start=fx.NEXT))


def start(b, u):
    v = b.enemy(u)
    if not v.up:
        u.temp['先制'] += PRIORITY
    else:
        fx.run(b, u, v, '魂印·回合开始', START)


def fallen_at_end(b, u, v):
    timed = b.purge(v)
    if b.clear_stages(v) or timed:
        b.inflict(u, v, status_name(END_STATUS), later=True)


def hit(b, c):
    if fx.hit(b, c, HITS):
        return True
    u, v, sid = c.user, c.target, c.id
    if sid == 32336:
        success = False
        for key, n in b.clear_stages(u, False).items():
            if b.change(v, -n, (key,)):
                success = True
        if success:
            b.change(u, *params(32336, 1359))
    elif sid == 32338:
        b.heal(u, b.rng.randint(150, 300))
        if b.chance(.3):
            b.pp(v, -99, b.rng.sample(list(v.pp), 3))
    elif sid == 32339:
        if u.hp and v.hp:
            mine, theirs = max(1, v.hp*u.maxhp//v.maxhp), max(1, u.hp*v.maxhp//u.maxhp)
            b.set_hp(u, mine, '交换体力比例')
            b.set_hp(v, theirs, '交换体力比例', src=u)
            b.note(u, '与对手交换体力比例')
    elif sid == 26275:
        b.change(u, params(26275, 1283)[0] * (2 if c.first else 1))
        fx.run(b, u, v, '命中', BOOST)
    elif sid == 32340:
        b.purge(v)
        base, status, interval, bonus = params(32340, 1365)
        steps = (u.maxhp-u.hp)*100//(u.maxhp*interval)
        b.inflict(u, v, status_name(status), chance=(base+bonus*steps)/100)
    elif sid == 32341:
        if b.purge(v):
            b.party[u.side]['免异常次数'] = params(32341, 928)[0]
        v.give('禁疗', *params(32341, 679), missed_window=v.acted)
        base, increase, cap = params(32341, 1163)
        percent = min(cap, base+increase*max(0, u.uses[sid]-1))
        b.damage(u, v, (u.stat('spa')+u.stat('spe'))*percent//100, '百分比')
    else:
        return False
    return True
