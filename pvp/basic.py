"""Shared moves. Validate their complete SeerAPI signatures at import."""
from . import primitives as fx, skill_terms
from .catalog import parts

# Only reviewed moves without ordinary or hidden effects are plain attacks.
PLAIN = {10001, 10006, 10047, 10127, 10171, 10186, 10201, 10223, 10225, 10356, 10361,
         10362, 10363, 10364, 10368, 10467, 10499, 10538, 10539, 10611, 10614, 10710,
         10711, 10712, 10993, 11027, 11077, 11088, 11317, 11606, 11837, 12748, 12897,
         13931, 14102, 14108, 14478, 14481, 14484, 14730, 15041, 15588, 16685, 19469}
HIDDEN_CRIT = {10367: 1, 10369: 3}
for _sid in PLAIN | HIDDEN_CRIT.keys():
    skill_terms.check_signature(_sid, (), hidden=HIDDEN_CRIT.get(_sid))

HITS = skill_terms.compile_hits()
PREPARATION = skill_terms.compile_preparation()
POST = skill_terms.compile_post()


def prepare(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid in PREPARATION and c.allows(PREPARATION[sid][0]):
        eid, a = PREPARATION[sid]
        original_power = c.power
        if eid == 31:
            c.hits = b.rng.randint(*a)
        elif eid == 1930:
            step, increment, limit = a
            c.hits = max(1, min(limit, 1 + (u.temp['本招先制']//step)*increment))
        elif ((eid == 2 and v.low) or (eid == 30 and not c.first) or (eid == 40 and c.first)):
            c.power *= 2
        elif eid == 645 and u.hp*a[0] < u.maxhp:
            c.power *= a[1]
        elif eid == 511 and b.chance((a[0] + (a[2] if u.hp*a[1] < u.maxhp else 0))/100):
            c.power *= 2
        if b.ledger is not None:
            multi = eid in (31, 1930)
            name = f'攻击准备·连击 {c.hits} 次' if multi else f'攻击准备·威力 {original_power}→{c.power}'
            b.ledger.rule(b, u, name, multi or c.power != original_power, hits=c.hits,
                          power=c.power, seerapi=[dict(effect_id=eid, args=list(a))])
    if u.value('充电') and '电' in parts(c.move.element):
        c.multiplier *= 2
    if (sid == 10367 and c.first) or (sid == 10369 and u.low):
        c.crit = True


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid in PLAIN or sid in HIDDEN_CRIT or sid in PREPARATION or sid == 32909:
        return
    if fx.hit(b, c, HITS):
        return
    if sid not in POST:
        raise NotImplementedError(f'缺少技能效果 {u.name} / {sid} {c.move.name}')
    eid, a = POST[sid]
    if eid == 38:
        cap = v.maxhp
        b.limit_hp(v, v.maxhp-a[0], src=u)
        b.note(v, f'体力上限降至 {v.maxhp}')
        name, triggered = '降低对手体力上限', v.maxhp < cap
    elif eid == 52:
        if c.first:
            v.give('技能无效', a[0])
        name, triggered = '先手使对手技能无效', c.first
    elif eid == 1:
        restored = b.heal(u, c.damage//2)
        name, triggered = '攻击伤害回复', bool(restored)
    else:
        raise NotImplementedError(f'缺少命中后处理 {sid} / {eid}')
    if b.ledger is not None:
        b.ledger.rule(b, u, '命中·'+name, triggered, seerapi=[dict(effect_id=eid, args=list(a))])
