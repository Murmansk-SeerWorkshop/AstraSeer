"""Verified rule-5 trial signatures for group E, hit clauses 425–1061."""
from .catalog import STAGES, effectiveness
from .soul_fire import matches_status
from .terms import status_name
from .trial_extra_e_common import applied, feedback


CASES = {
    425: {24413: (2, -2), 35067: (2, -2)},
    473: {14107: (300, 0, 2)},
    495: {33696: (6, 10), 33992: (0, 10), 34597: (0, 20), 35661: (6, 20), 37392: (2, 30)},
    497: {17912: (100, 100, 400), 37380: (200, 100, 400)},
    540: {32177: (1,)},
    565: {37555: (4,)},
    657: {37391: (0, 400)},
    773: {28810: ()},
    777: {31273: (1,)},
    813: {18385: (), 27496: (), 30131: ()},
    869: {34599: (40, 10, 100)},
    879: {31536: (), 37321: ()},
    938: {32395: (1,)},
    980: {37907: ()},
    985: {34594: (2,)},
    1003: {29444: (100, 15, 1)},
    1020: {27500: (1,)},
    1061: {32666: (), 37806: ()},
}


def hit(b, c, eid, args):
    u, v = c.user, c.target
    if eid == 425:
        # Same per-stat checks as 32042. A failed decrease grants no boost.
        count, delta = args
        taken = False
        for key in b.rng.sample(STAGES, count):
            if b.change(v, delta, (key,)):
                b.change(u, -delta, (key,))
                taken = True
        return taken
    if eid == 473:
        threshold, index, step = args  # skill_effect_param/2
        return c.damage < threshold and b.change(u, step, (STAGES[index],))
    if eid == 495:
        code, chance = args
        if not v.hp or not matches_status(b, v, status_name(code)) or not b.chance(chance/100):
            return False
        b.ko(u, v, instant=True)  # Glossary 354, including normal revival checks.
        return True
    if eid == 497:
        base, step, cap = args
        amount = min(cap, base + step*max(0, u.uses[c.id]-1))
        if effectiveness(v.element, u.element) > 1:  # same direction as 1530
            amount *= 2
        return bool(b.damage(u, v, amount, '固定'))
    if eid == 540 and not c.first:
        u.give('必暴', args[0], later=True)
        return True
    if eid == 565 and c.first:
        return bool(b.heal(u, u.maxhp//args[0]))
    if eid in (657, 777) and b.clear_stages(v):
        if eid == 657:  # skill_effect_param/10[0] = 对手能力提升
            b.damage(u, v, args[1], '固定')
        else:  # Engine c20be52 checks 必先 separately from numerical priority.
            u.give('必先', args[0], later=True)
        return True
    if eid == 773 and 0 < u.hp < v.hp:
        # Absolute current HP, unlike 32339's proportional exchange.
        mine = u.hp
        b.set_hp(u, v.hp, '交换体力')
        b.set_hp(v, mine, '交换体力', src=u)
        return True
    if eid == 813:
        _, transferred = feedback(b, u, v, times=2)
        return transferred
    if eid == 869:
        # The text counts triggers, unlike the uses in 497 and 1163.
        base, step, cap = args
        key = '穹·戾临寰宇触发' if c.id == 34599 else f'速度附伤·{c.id}'
        rate = min(cap, base + step*u.memory[key])
        loss = b.damage(u, v, u.stat('spe')*rate//100, '百分比')
        if loss and rate < cap:
            u.memory[key] += 1
        return bool(loss)
    if eid == 879 and b.purge(v):
        b.heal(u, u.maxhp)
        return True
    if eid == 938:
        return b.change(v, -args[0]*(2 if c.first else 1))
    if eid == 980 and c.first:
        v.give('封属', 1)
        return True
    if eid == 985 and b.steal(u, v):
        v.give('封属', args[0], later=True)
        return True
    if eid == 1003:
        chance, code, step = args
        return applied(b, u, v, status_name(code), chance/100) or b.change(v, -step)
    if eid == 1020:
        return b.change(u, args[0]*(1 if v.up else 2))
    if eid == 1061:
        turned = b.reverse_up(v)
        if not turned:
            return bool(b.clear_stages(v))
        for key, step in turned.items():
            b.change(u, step, (key,))
        return True
    return False
