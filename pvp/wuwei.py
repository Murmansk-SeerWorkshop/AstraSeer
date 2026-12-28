"""无为觉者. Observe the selected slot's PP before inversion, including the zero-cap fifth."""
from . import primitives as fx
from .catalog import STAGES
from .peak_terms import params
from .terms import status_name

_BOOST = params(28781, 893)[0]
_RESPONSE_TURNS, _RECOVERY = params(28780, 2099)
_BIND_TURNS, _BIND_CHANCE, _BIND_STATUS = params(28780, 663)
if _BIND_TURNS != _RESPONSE_TURNS:
    raise ValueError('十玄释的两个响应效果时长不同，不能共用回合标记')

# 2190 selects the passive branch, not its PP cost or number of turns.
_LOCK, _PP_LOSS, _PURGE, _DELAY = 3, 4, 5, 6
_PASSIVE_SKILL = {
    params(37458, 2190)[0]: 37458,
    params(28780, 2190)[0]: 28780,
    params(28781, 2190)[0]: 28781,
    params(37459, 2190)[0]: 37459,
}
if _PASSIVE_SKILL.keys() != {_LOCK, _PP_LOSS, _PURGE, _DELAY}:
    raise ValueError('无为条件编号缺失、重复或尚未核对')

HITS = {
    28776: (fx.change(2, ('def', 'spd')),),
    28777: (fx.give('免物攻伤害', 2, start=fx.ON_ACTION), fx.give('避特攻', 2, start=fx.ON_ACTION)),
    37454: (fx.give('降先制', 2, 2, start=fx.NEXT, foe=True),),
    28779: (fx.give('禁换', 2, start=fx.NEXT), fx.give('禁换', 2, start=fx.NEXT, foe=True)),
    28780: (fx.give('免异常', params(28780, 48)[0], start=fx.ON_ACTION),
            fx.give('免弱化', params(28780, 47)[0], start=fx.ON_ACTION),
            fx.give('十玄', _RESPONSE_TURNS, start=fx.ON_ACTION)),
    28781: (fx.full().then(fx.change(2*_BOOST)).otherwise(fx.change(_BOOST)),
            fx.give('吸取', *params(28781, 1647)[:2]),
            fx.give('先制', *params(28781, 843), start=fx.NEXT)),
}
NONEMPTY = (fx.cleanse(), fx.charges('免异常', 1))


def before_use(b,u,m):
    u.temp['零气'] = not u.pp[m.id]
    if not u.temp['零气']:
        fx.run(b, u, b.enemy(u), '魂印·使用技能前', NONEMPTY)
    return u.temp['零气']


def power(b,c):
    if c.id == 37460:
        n = c.user.memory['万相乖离']
        c.power += 50*n
        if c.allows(179) and (n >= 1 or c.user.element == c.target.element):
            c.power += params(37460, 179)[0]


def hit(b,c):
    if fx.hit(b, c, HITS):
        return
    u,v,sid = c.user,c.target,c.id
    if sid in (37452,37453):
        b.change(v if sid==37452 else u,-1 if sid==37452 else 1,b.rng.sample(STAGES,3))
    elif sid == 28778:
        b.clear_stages(u,False)
        b.clear_stages(u)
    elif sid == 37455:
        b.pp(v,-2)
    elif sid == 37456:
        b.limit_hp(v, v.maxhp-50, src=u)
    elif sid == 37457 and c.first:
        u.temp['无圣显'] = 1
    elif sid == 37458:
        if not b.purge(v):
            b.pp(v, -99, list(v.pp)[:params(37458, 2163)[0]])
        if b.steal(u,v):
            b.pp(v, -99, list(v.pp)[:params(37458, 931)[0]])
        chance, loss = params(37458, 39)
        if b.chance(chance/100):
            b.pp(v, -loss)
        selected = v.temp['选择编号']
        if selected and not v.pp[selected] and not v.acted:
            v.give('停动',1,removable=False)
    elif sid == 37459:
        chance, amount = params(37459, 1604)
        if b.chance(chance/100):
            b.pp(u, amount)
        if b.clear_stages(u,False):
            chance, code = params(37459, 1711)
            b.inflict(u, v, status_name(code), chance=chance/100)
        if v.temp['已切换']:
            chance, code, fallback, other = params(37459, 1868)
            if not b.inflict(u, v, status_name(code), chance=chance/100):
                b.inflict(u, v, status_name(other), chance=fallback/100)
    elif sid == 37460:
        n = u.memory['万相乖离']
        if c.first or n >= 2:
            b.pp(v, -params(37460, 700)[0])
        if not c.first or n >= 3:
            b.purge(v)
        if not v.status or n >= 4:
            b.drain(u, v, v.maxhp//params(37460, 1257)[0])
        if v.status or n >= 5:
            chance, code = params(37460, 1248)
            b.inflict(u, v, status_name(code), chance=chance/100)
        if v.hp < params(37460, 456)[0] or n >= 6:
            b.ko(u, v, instant=True)


def used(b,c):
    u = c.user
    if u.temp['零气'] and u.memory['万相乖离'] < 6:
        u.memory['万相乖离'] += 1
        b.note(u,f'万相乖离 {u.memory["万相乖离"]} 层')


def opponent_used(b,u,c):
    if u.value('十玄'):
        if c.move.attack:
            b.inflict(u, c.user, status_name(_BIND_STATUS), chance=_BIND_CHANCE/100, later=True)
        else:
            b.heal(u, u.maxhp//_RECOVERY)
            b.damage(u, c.user, u.maxhp//_RECOVERY, '百分比')


def battle_end(b,u,v):
    if u.temp['使用技能']:
        return
    # Capture the conditions once, then purge the old effects before adding new ones.
    for branch, condition in ((_PURGE, v.up), (_LOCK, bool(u.status)),
                              (_PP_LOSS, not v.temp['使用技能'] and not v.temp['已切换']),
                              (_DELAY, u.hp < u.maxhp)):
        sid = _PASSIVE_SKILL[branch]
        if not condition or not u.pp.get(sid):
            continue
        b.pp(u,-99,[sid])
        b.note(u,'触发无为 · '+u.skills[sid].name)
        if branch == _LOCK:
            v.give('禁换',1,later=True)
        elif branch == _PP_LOSS:
            b.pp(v,-2)
        elif branch == _PURGE:
            b.purge(v)
        else:
            v.give('降先制',1,2,later=True)


def verdict(b,c,ko):
    if not ko:
        return
    u,v = c.user,c.target
    if c.id == 37459 and c.allows(185) and status_name(params(37459, 185)[0]) in v.status:
        b.party[v.side]['继任臣服'] = True
    if b.rules_version < 6:
        post_ko(b, u)


def post_ko(b, u):
    # 273. A defeated enemy gets its 413 effects before the team disappears.
    u.memory['万相乖离'] = 0
    for p in b.teams[1-u.side]:
        if not p.hp and not p.reserve and not p.memory['消逝']:
            p.memory['消逝'] = 1
            p.maxhp = 0
            b.note(p,'消逝')
