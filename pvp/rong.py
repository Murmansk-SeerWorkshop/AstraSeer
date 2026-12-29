"""帝皇之戎. Slot identity determines the initial leader only at battle creation."""
from .oracle import draw as draw_statuses
from . import primitives as fx
from .skill_terms import special_args
from .peak_terms import params, stage_change
from .state import CONTROL
from .terms import status_name


def _starfire():
    reflect, = special_args(29466, 191)
    on_attack, _, _ = special_args(29466, 663)
    on_status, _ = special_args(29466, 738)
    chance, status, pp = special_args(29466, 2533)
    if on_attack != on_status:
        raise ValueError('星火两段持续时间不一致，需拆分计时')
    return (fx.give('弹控', reflect, start=fx.ON_ACTION), fx.give('星火', on_attack, start=fx.ON_ACTION),
            fx.inflict(status_name(status), chance/100).otherwise(fx.pp(pp)))


def starfire_trigger(b, owner, foe, attack):
    if attack:
        _, chance, code = special_args(29466, 663)
        b.inflict(owner, foe, status_name(code), chance=chance/100, later=True)
    else:
        _, turns = special_args(29466, 738)
        if b.legacy_replay:
            foe.give('封攻', turns, later=True)
        else:
            fx.suppress_next_attacks(foe, turns, starfire=True)


def first_bonus(entries):
    # Battle.enter counts the initial lead. Player confirmation: only
    # subsequent entries reduce 2588, and repeated uses do not count.
    start, interval, loss, floor = special_args(38567, 2588)
    return max(floor, start - (max(0, entries-1) // interval)*loss)/100


def paired(reward, second, bonus):
    """Each gate is attempted once, even if the previous one failed."""
    return fx.purge().then(reward), second.then(bonus)


def _extra(turns, percent):
    return fx.give('额外增伤', turns, percent/100, start=fx.NEXT)


def _clear(code):
    # skill_effect_param/10 distinguishes the target from the user.
    if code != 0:
        raise ValueError('该技能的清强化对象已改变')
    return fx.clear()


_THUNDER_TARGET, _THUNDER_CODE = params(38554, 636)
_SEA_TARGET, _SEA_PRIORITY = params(38564, 629)
_BURN_CHANCE, _BURN_CODE = params(38560, 973)
HITS = {
    29466: _starfire(),
    38554: paired(fx.give('先制', *params(38554, 979), start=fx.NEXT),
                  _clear(_THUNDER_TARGET), fx.inflict(status_name(_THUNDER_CODE))),
    38555: paired(fx.give('免攻击', *params(38555, 1034), start=fx.NEXT),
                  fx.steal(), fx.heal(*params(38555, 1025))),
    38556: paired(fx.change(*params(38556, 959)), fx.steal(),
                  fx.give('封攻', *params(38556, 1060), start=fx.NEXT, foe=True)),
    38557: paired(fx.give('先制', *params(38557, 979), start=fx.NEXT),
                  fx.clear(), fx.change(*stage_change(params(38557, 538)))),
    38558: paired(_extra(*params(38558, 1124)), fx.clear(),
                  fx.give('封属', *params(38558, 736), start=fx.ON_ACTION, foe=True)),
    38559: paired(_extra(*params(38559, 1124)), fx.steal(), fx.inflict(status_name(*params(38559, 948)))),
    38560: paired(fx.inflict(status_name(_BURN_CODE), _BURN_CHANCE/100), fx.clear(),
                  fx.give('免攻击', *params(38560, 794), start=fx.ON_ACTION)),
    38561: paired(fx.give('必暴', *params(38561, 1224), start=fx.NEXT), fx.steal(),
                  fx.give('先制', *params(38561, 1123), start=fx.NEXT)),
    38562: paired(fx.give('免攻击', *params(38562, 1034), start=fx.NEXT),
                  fx.steal(), fx.shield(*params(38562, 1012))),
    38563: paired(fx.give('先制', *params(38563, 979), start=fx.NEXT), fx.steal(),
                  fx.give('必暴', *params(38563, 1180), start=fx.NEXT)),
    38564: paired(fx.drain(*params(38564, 942)), _clear(_SEA_TARGET),
                  fx.give('先制', 1, _SEA_PRIORITY, start=fx.NEXT)),
    38565: paired(fx.give('降先制', 1, *params(38565, 867), start=fx.NEXT, foe=True), fx.steal(),
                  fx.give('额外增伤', *params(38565, 1044), start=fx.NEXT)),
    38569: paired(fx.heal(), fx.clear(), fx.give('禁疗', *params(38569, 905), start=fx.ON_ACTION, foe=True)),
}


def exchange(u):
    if u.reserve:
        u.body, u.reserve = u.reserve, u.body
        return True
    return False


def hit(b, c):
    if fx.hit(b, c, HITS):
        return
    u, v, sid = c.user, c.target, c.id
    marked = v.marks.get('讨') or v.marks.get('连诛')
    if sid == 38566:  # 御·幻羽神涤
        if b.purge(v):
            u.charges['转化'] = special_args(sid, 1343)[0]
        if b.steal(u, v, 2):
            v.give('降先制', *special_args(sid, 1207), later=True)
        cleared = b.cleanse(v)
        if cleared:
            group, turns = special_args(sid, 2587)
            if cleared >= group:
                v.give('停动', (cleared//group)*turns, missed_window=v.acted)
        if u.lead == '钺':
            v.give('封属', 2 if marked else 1, missed_window=v.acted)
        else:
            b.inflict(u, v, '瘫痪' if marked else '疲惫')
    elif sid == 29467:  # 宇·列卿如阳
        boost, code = special_args(sid, 993)
        b.change(u, boost * (2 if status_name(code) in v.status else 1))
        success = b.cleanse(u) if u.lead == '钺' else b.clear_stages(v)
        if success:
            v.give('禁换', *special_args(sid, 2580), later=True)
        turns, divisor, _, _ = special_args(sid, 1647)
        u.give('吸取', turns, divisor)
        u.charges['穿伤'] = special_args(sid, 2586)[0]
        u.give('先制', *special_args(sid, 843), later=True)
    elif sid == 38567:  # 钺·破夜黎明
        if not c.first:
            u.give('攻击先制', 1, *special_args(sid, 1549), later=True)
        if b.reverse_down(u):
            b.inflict(u, v, status_name(*special_args(sid, 1054)))
    elif sid == 38568:  # 群辰·万煌戎行
        if exchange(u):
            b.note(u, f'换为{u.lead}主位，体力 {u.hp}/{u.maxhp}')
        yue, yu = special_args(sid, 2581)
        u.charges['择系'] = yue if u.lead == '钺' else yu
        u.marks['择系'] = '圣灵战斗' if u.lead == '钺' else '战斗自然'
        turns, attack, status = special_args(sid, 2585)
        if v.marks.get('讨'):
            u.give('免攻', turns, missed_window=v.acted)
        if v.marks.get('连诛'):
            u.charges['免攻'], u.charges['免异常'] = attack, status
    else:
        return False


def end(b, u, v):
    if u.lead == '御' and u.reserve and v.hp:
        count, u.memory['钺蓄势'] = divmod(u.memory['钺蓄势'], 300)
        pool = [s for s in CONTROL if s != '瘫痪' and s not in v.status]
        for status in draw_statuses(b, u, pool, min(len(pool), count)):
            b.inflict(u, v, status, later=True)


def after_attack(b, c):
    u, v = c.user, c.target
    if u.reserve and v.hp and not c.invalid and not c.missed:
        v.marks['讨'] = 1
        b.note(v, '获得讨')
    if b.rules_version < 6 or b._acting is None:
        attack_end(b, c)
    for p in b.teams[v.side]:
        if p is not v and p.hp and p.marks.get('连诛'):
            b.damage(u, p, p.maxhp*p.marks['连诛']//8, '真实')


def attack_end(b, c):
    """577 and 598. A previously marked target also checks a zero-damage attack."""
    u, v = c.user, c.target
    if v.marks.get('讨') and not c.damage and v.hp:
        b.note(v, '讨触发')
        b.damage(u, v, v.maxhp//2, '百分比')
