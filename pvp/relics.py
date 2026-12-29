"""530. Extra defeated members are counters, never legal replacements."""

from . import oracle
from .catalog import parts
from .soul_arrivals import carries
from .state import control_names


def initialize(b, u):
    if b.rules_version >= 11 and b.experimental and u.uid == 3847 and carries(u, 38455, 2526, ()):
        u.memory['咽咎尸骸'] = 1
        b.note(u, '魂·罪恶支骸召唤咽咎尸骸')


def enter(b, u):
    # One dead member in total. When both benches have a choice, deterministic
    # team order is provisional. No death callback is emitted by a summon.
    from .trial_effects import _vanish_first

    if any(_vanish_first(b, side) for side in b.order):
        u.memory['咽咎尸骸'] += 1
        b.note(u, '消逝一只阵亡精灵，召唤咽咎尸骸')
        return True
    return False


def strip(b, u, v, count, amount):
    if not v.hp or v.element == '普通':
        return False
    element = v.element
    removed = parts(element)
    if not b.override_element(v, '普通'):
        return False
    if u.memory['咽咎尸骸']:
        u.memory['咒骸增伤'] += 50 * len(removed)
    names = oracle.draw(b, u, control_names(b), len(removed))
    missed = sum(not b.inflict(u, v, name) for name in names)
    if missed:
        u.marks['咒骸魂契'] = (u.entries, element, amount)
        u.charges['魂契余次'] += missed * count
    return True


def extra(b, u, v):
    if not v.hp or not u.hp or not u.charges['魂契余次'] or isinstance(u.temp.get('选择编号'), str):
        return False
    entry, element, base = u.marks['咒骸魂契']
    if entry != u.entries:
        return False
    u.spend('魂契余次')
    if not u.charges['魂契余次']:
        del u.marks['咒骸魂契']
    b.note(u, '额外行动·咒骸魂契')
    b.element_damage(u, v, base + u.memory['咒骸增伤'], element, reason='咒骸魂契')
    return True


def consume(b, u, v):
    if u.memory['咽咎尸骸'] and v.hp and len(v.status) >= 6:
        u.memory['咽咎尸骸'] -= 1
        b.note(u, '消耗咽咎尸骸，判定秒杀')
        return b.ko(u, v, instant=True)
    return False


def lethal(b, u):
    if u.hp and u.memory['咽咎尸骸'] and not u.temp['尸骸致死'] and u is b.front(u.side):
        u.temp['尸骸致死'] = 1
        for key in ('atk', 'def', 'spa', 'spd', 'spe'):
            u.base[key] += 50
        b.adjust_hp_stat(u, 50, '咽咎尸骸')
        b.note(u, '首次造成致死伤害，能力值提升 50')
