"""Future orders (244–247). A restored hit must never re-run the damage formula."""

from .soul_arrivals import carries
from .state import is_control

MARKS = {
    1809: (
        4604,
        2198,
        (1, 0),
        '未来指令按档位影响次数、先制、攻防和护盾。无效或命中效果失效时重放命中，'
        '消耗指令或崩溃并触发对应词条。按本次威力分别累计后两回合的吸取',
        '吸取类型、跨换下保留、额外行动与被击败顺序、挡伤时的命中恢复待核',
    ),
}
SPECIAL = {37110: 2111, 28598: 2112, 28599: 2113, 37113: 2114, 37114: 2115}


def initialize(b, u, v):
    u.memory['未来指令'] = 3


def tier(u):
    return u.memory['未来指令'] + u.memory['未来链接']


def priority_bonus(b, u, mid):
    return u.memory['崩溃先制'] + int(tier(u) > 0 and u.stat('spe') > b.enemy(u).stat('spe'))


def use(b, u, v, c):
    if tier(u) >= 2:
        c.ignore_positive_defense = c.project_attack = True
    if tier(u) >= 3:
        c.ignore_shield = c.orders_floor = True


def blocks_status(b, u, v, status):
    return bool(u.memory['崩溃免控'] and is_control(b, status))


def damage_bonus(b, u, v, c):
    return 0.4 * u.memory['崩溃数']


def collapse(b, u, v, mid, eid):
    if u.memory['未来指令']:
        u.memory['未来指令'] -= 1
        b.note(u, '消耗未来指令，取消崩溃')
        return
    if eid == 2115:
        sub = next((m for m in u.pp if m != mid and not u.memory[f'技能崩溃{m}']), None)
        if sub is None:
            if v.hp:
                u.temp['最终指令'] = u.entries
            return
        mid, eid = sub, SPECIAL.get(sub)
    if u.memory[f'技能崩溃{mid}']:
        return
    u.memory[f'技能崩溃{mid}'] = 1
    u.memory['崩溃数'] += 1
    b.note(u, f'{u.skills[mid].name}崩溃')
    if eid and carries(u, mid, eid, ()):
        if eid == 2111:
            v.charges['崩溃封属'] = 1
        elif eid == 2112:
            u.memory['崩溃免控'] = 1
        elif eid == 2113:
            u.memory['崩溃先制'] = 1
        elif eid == 2114:
            u.memory['未来指令'] = 2


def used(b, c):
    u, v = c.user, c.target
    if c.interrupted or v is not b.enemy(u) or v.entries != c.target_entry:
        return
    # Keep each contribution separate. A previous subtotal is never compounded.
    stored = u.marks.get('指令吸取', ())
    kept = [(expiry, n) for expiry, n in stored if expiry >= b.turn]
    power = max(0, c.power)
    amount = power + sum(n for _, n in kept)
    if amount and v.hp:
        old = v.hp
        b.drain(u, v, amount, '固定', skill=False)
        if v.hp and v.hp >= old:
            b.damage(u, v, amount, '真实', reason='未来指令')
    if v.hp and power:
        kept.append((b.turn + 2, power))
    u.marks['指令吸取'] = tuple(kept)
    if c.id not in SPECIAL and c.bypass and (c.invalid or c.hit_muted):
        collapse(b, u, v, c.id, None)


def action_end(b, u, v):
    if u.temp.pop('最终指令', 0) != u.entries or not v.hp:
        return
    damage = sum(u.stat(k) for k in ('atk', 'def', 'spa', 'spd', 'spe'))
    b.note(u, '额外行动·最终指令')
    b.sacrifice(u)
    u.memory['消逝'] = 1
    b.purge(v)
    b.clear_stages(v)
    b.element_damage(u, v, damage, '水·次元', reason='最终指令')


def leave(b, u, v, reason):
    u.marks.pop('指令吸取', None)


HOOKS = {
    1809: dict(
        initialize=initialize,
        use=use,
        blocks_status=blocks_status,
        damage_bonus=damage_bonus,
        priority_bonus=priority_bonus,
        used=used,
        action_end=action_end,
        leave=leave,
        sure_hit=lambda b, u, v, c: True,
        allow_zero_pp=lambda b, u, v, mid: tier(u) > 0,
    )
}
