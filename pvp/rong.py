"""帝皇之戎. Slot identity determines the initial leader only at battle creation."""
from .state import CONTROL


def exchange(u):
    if u.reserve:
        u.body, u.reserve = u.reserve, u.body
        return True
    return False


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    marked = v.marks.get('讨') or v.marks.get('连诛')
    if sid == 38566:  # 御·幻羽神涤
        if b.purge(v):
            u.charges['转化'] = 1
        if b.steal(u, v, 2):
            v.give('降先制', 1, 3, later=True)
        cleared = b.cleanse(v)
        if cleared:
            v.give('停动', 2*cleared, later=v.acted)
        if u.lead == '钺':
            v.give('封属', 2 if marked else 1, later=v.acted)
        else:
            b.inflict(u, v, '瘫痪' if marked else '疲惫')
    elif sid == 29466:  # 瀚·星火灼夜
        u.give('弹控', 4, later=v.acted)
        u.give('星火', 4, later=v.acted)
        if not b.inflict(u, v, '臣服'):
            b.pp(u, 2)
    elif sid == 29467:  # 宇·列卿如阳
        b.change(u, 2 if '臣服' in v.status else 1)
        success = b.cleanse(u) if u.lead == '钺' else b.clear_stages(v)
        if success:
            v.give('禁换', 3, later=True)
        u.give('吸取', 4, 3)
        u.charges['穿伤'] = 2
        u.give('先制', 2, 2, later=True)
    elif sid == 38567:  # 钺·破夜黎明
        if not c.first:
            u.give('攻击先制', 1, 3, later=True)
        if b.reverse_down(u):
            b.inflict(u, v, '臣服')
        if u.lead == '钺':
            b.heal(u, c.damage)
    elif sid == 38568:  # 群辰·万煌戎行
        if exchange(u):
            b.note(u, f'换为{u.lead}主位，体力 {u.hp}/{u.maxhp}')
        u.charges['择系'] = 2
        u.marks['择系'] = '圣灵战斗' if u.lead == '钺' else '战斗自然'
        if v.marks.get('讨'):
            u.give('免攻', 2, later=v.acted)
        if v.marks.get('连诛'):
            u.charges['免攻'] = u.charges['免异常'] = 2
    else:
        alternative(b, c)


def alternative(b, c):
    """Each of the thirteen interchangeable attacks has two independent gates."""
    u, v, sid = c.user, c.target, c.id
    if b.purge(v):
        if sid in (38554, 38563):
            u.give('先制', 1, 3, later=True)
        elif sid in (38555, 38562):
            u.give('免攻击', 2, later=True)
        elif sid == 38556:
            b.change(u, 1)
        elif sid == 38557:
            u.give('先制', 2, 2, later=True)
        elif sid in (38558, 38559):
            u.give('额外增伤', 2, 1, later=True)
        elif sid == 38560:
            b.inflict(u, v, '焚烬')
        elif sid == 38561:
            u.give('必暴', 2, later=True)
        elif sid == 38564:
            b.drain(u, v, v.maxhp//3)
        elif sid == 38565:
            v.give('降先制', 1, 3, later=True)
        elif sid == 38569:
            b.heal(u, u.maxhp)
    if sid in (38554, 38557, 38558, 38560, 38564, 38569):
        success = b.clear_stages(v)
    else:
        success = b.steal(u, v)
    if not success:
        return
    if sid == 38554:
        b.inflict(u, v, '麻痹')
    elif sid == 38555:
        b.heal(u, u.maxhp)
    elif sid == 38556:
        v.give('封攻', 2, later=True)
    elif sid == 38557:
        b.change(u, 3, ('atk', 'spe'))
    elif sid == 38558:
        v.give('封属', 3, later=v.acted)
    elif sid == 38559:
        b.inflict(u, v, '害怕')
    elif sid == 38560:
        u.give('免攻击', 2, later=v.acted)
    elif sid in (38561, 38564):
        u.give('先制', 1, 3, later=True)
    elif sid == 38562:
        u.shield += 500
    elif sid == 38563:
        u.give('必暴', 2, later=True)
    elif sid == 38565:
        u.give('增伤', 2, 1, later=True)
    elif sid == 38569:
        v.give('禁疗', 3, later=v.acted)


def end(b, u, v):
    if u.lead == '御' and u.reserve and v.hp:
        count, u.memory['钺蓄势'] = divmod(u.memory['钺蓄势'], 300)
        pool = [s for s in CONTROL if s != '瘫痪' and s not in v.status]
        for status in b.rng.sample(pool, min(len(pool), count)):
            b.inflict(u, v, status, later=True)


def after_attack(b, c):
    u, v = c.user, c.target
    if u.reserve and v.hp and not c.invalid and not c.missed:
        v.marks['讨'] = 1
        b.note(v, '获得讨')
    if v.marks.get('讨') and not c.damage and v.hp:
        b.note(v, '讨触发')
        b.damage(u, v, v.maxhp//2, '百分比')
    for p in b.teams[v.side]:
        if p is not v and p.hp and p.marks.get('连诛'):
            b.damage(u, p, p.maxhp*p.marks['连诛']//8, '真实')
