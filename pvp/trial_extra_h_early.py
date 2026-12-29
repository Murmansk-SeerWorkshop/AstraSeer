"""H 169–1162, reviewed skill/argument pairs from SeerAPI 4c7b35c4."""
from .terms import status_name
from .trial_extra_a_common import inflict
from .trial_extra_h_common import actual_use, applied, landed_attack, spend_attack


_USED = ('hit', 'used')
_END = ('hit', 'turn_end')
CLAUSES = {
    169: ('iconHit', _END, {25533: (3, 70, 7)}),
    427: ('iconHit', _USED, {23268: (2, -1), 37382: (3, -1)}),
    571: ('iconHit', _END, {25940: (2, 500), 35795: (5, 500), 37130: (4, 500), 37749: (3, 500)}),
    584: ('iconHit', _USED, {29047: (3, 15)}),
    726: ('iconHit', ('hit', 'opponent_use'), {19219: (2,), 38384: (2,)}),
    796: ('iconHit', _END, {29346: (4, 4)}),
    812: ('iconHit', _END, {28702: (4,)}),
    923: ('iconHit', _USED, {29025: (4, 300)}),
    927: ('iconHit', _USED, {
        27067: (3, 2, 2), 27579: (4, 2, 2), 27638: (4, 3, 2), 29412: (4, 2, 2),
    }),
    1004: ('iconHit', _USED, {28735: (3, 200), 30132: (3, 150)}),
    1027: ('iconHit', _USED, {29269: (3, 300)}),
    1035: ('iconHit', _USED, {
        26427: (80, 15, 2, 100, 28), 28534: (100, 6, 1, 100, 6), 28740: (80, 22, 2, 60, 6),
    }),
    1036: ('iconHit', _USED, {37136: (2, 260), 38227: (2, 300)}),
    1105: ('iconHit', _USED, {28740: (3, 50)}),
    1162: ('iconHit', ('hit', 'used', 'incoming_damage'), {
        25939: (2, 80, 6, 6, 1, 300), 28533: (3, 50, 6, 6, 1, 300), 29016: (3, 100, 6, 6, 1, 300),
    }),
}
_KEYS = {
    169: '回合末疲惫', 427: '攻击降双防', 571: '延时固定伤害', 584: '攻击概率秒杀',
    726: '对手先手封攻', 796: '回合末吸取当前体力', 812: '回合末速度段数附伤',
    923: '先手定额吸取', 927: '随招回血低血附伤', 1004: '随招比血附伤',
    1027: '随招无强化附伤', 1035: '异常失败后攻击附控', 1105: '攻击取高双攻附伤',
    1162: '随招害怕或抵减',
}
_FEAR_GUARD = '害怕未触发抵减来源'


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 1036:
        if not b.purge(v):
            return False
        c._trial_h_next_attack = c.id, eid
        return True
    key = _KEYS[eid]
    if eid == 1035:
        if not applied(b, u, v, status_name(args[1]), args[0]/100):
            u.give(key, args[2], c.id, later=True)
    elif eid == 812:
        u.give(key, 1, c.id, removable=False)
    elif eid == 571:
        # A second use cannot move the pending deadline or add another pulse.
        if key in u.effects and u.effects[key].stop > u.turn:
            return False
        u.give(key, args[0], c.id, later=True)
    else:
        later = (eid == 726 or (eid == 923 and not c.first)
                 or (eid in (427, 584, 1105) and not c.move.attack))
        u.give(key, args[0], c.id, later=later)
    return True


def opponent_use(b, u, v, sid, eid, args, c):
    if (u.value(_KEYS[eid]) != sid or not actual_use(v, u, c) or not c.first
            or not c.move.attack or c.invalid or v.value('封攻') or v.charges['封攻']
            or v.value('技能无效') or v.charges['技能无效']):
        return False
    # The engine preserves a veto on this cast. A later reaction may interrupt
    # the use before charges are consumed, so never lend the attacker a charge.
    # Leave existing bans to the engine: c.invalid short-circuits 技能无效.
    c.invalid = True
    return True


def turn_end(b, u, v, sid, eid, args):
    key = _KEYS[eid]
    if u.value(key) != sid or not v.hp:
        return False
    if eid == 169:
        return inflict(b, u, v, status_name(args[2]), chance=args[1]/100, later=True)
    if eid == 571 and u.effects[key].stop == u.turn+1:
        del u.effects[key]
        return bool(b.damage(u, v, args[1], '固定'))
    if eid == 796:
        return bool(b.drain(u, v, v.hp//args[1]))
    if eid == 812:
        del u.effects[key]
        steps = u.stages['spe']
        return steps > 0 and bool(b.damage(u, v, v.maxhp*steps//args[0], '百分比'))
    return False


def used(b, u, v, sid, eid, args, c):
    if eid == 1036:
        return spend_attack(u, v, c, sid, eid, args[0]) and bool(b.damage(u, v, args[1], '固定'))
    if not actual_use(u, v, c):
        return False
    if u.value(_KEYS[eid]) != sid:
        return False
    if eid == 927:
        amount = u.maxhp//args[1]
        if b.rules_version >= 12:
            return bool(b.heal_with_damage(u, v, amount, attach=u.hp*args[2] < u.maxhp))
        loss = b.damage(u, v, amount, '百分比') if u.hp*args[2] < u.maxhp else 0
        return bool(b.heal(u, amount) or loss)
    if not v.hp:
        return False
    if eid == 923:
        return c.first and bool(b.drain(u, v, args[1], '固定'))
    if eid == 1004:
        return bool(b.damage(u, v, args[1]*(2 if u.hp > v.hp else 1), '固定'))
    if eid == 1027:
        return not u.up and bool(b.damage(u, v, args[1], '固定'))
    if eid == 1162:
        # All three skill/analyze texts specify own skills and attack damage
        # (598), more specific than the formatting adjustment on the type.
        if not applied(b, u, v, status_name(args[2]), args[1]/100):
            u.charges[_FEAR_GUARD] = sid
        return True
    if not landed_attack(u, v, c):
        return False
    if eid == 427:
        return b.change(v, args[1], ('def', 'spd'))
    if eid == 584 and b.chance(args[1]/100):
        # 354. The generic KO operation also serves non-instant-KO effects.
        if b.immune(v, '秒杀'):
            return False
        b.ko(u, v, instant=True)
        return True
    if eid == 1035:
        return applied(b, u, v, status_name(args[4]), args[3]/100)
    if eid == 1105:
        amount = max(u.stat('atk'), u.stat('spa'))*args[1]//100
        return bool(b.damage(u, v, amount, '百分比'))
    return False


def incoming_damage(b, u, v, sid, eid, args, kind, amount, c):
    # All observed 1162 signatures grant one flat reduction on failure.
    if kind == '攻击' and amount > 0 and u.charges[_FEAR_GUARD] == sid:
        del u.charges[_FEAR_GUARD]
        return max(0, amount-args[5])
    return amount
