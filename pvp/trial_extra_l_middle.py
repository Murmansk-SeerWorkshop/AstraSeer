"""L 组 1899～2141。共用 1678 的在场方数和 1805 的跨登场层数。"""
from .terms import status_name


def priority(b, u, mid, eid, args) -> int:
    if eid == 1899:
        return u.charges['永昌玺']
    if eid == 1904 and b.enemy(u).up:
        return 3
    return 0


def prepare(b, c, eid, args) -> bool:
    if eid != 1905 or c.user.charges['永昌玺'] < 3:
        return False
    # 36391 的 1905 无参，3 和 37 均来自其原文。不要解释相邻的 1767。
    # strike 仅在 ignore_defense 未赋值时才读取 886，本招沿用引擎取高规则。
    if c.ignore_defense is None:
        c.ignore_defense = c.user.charges.pop('下次忽略双防', 0)
    c.ignore_defense = max(c.ignore_defense, 37)
    return True


def _gain_seals(u, count):
    before = u.charges['永昌玺']
    if before >= 6:  # 魂印 1678 排版说明。君临天下由魂印在回合初判定。
        return False
    u.charges['永昌玺'] = min(6, before+count)
    return True


def hit(b, c, eid, args) -> bool:
    u, v = c.user, c.target
    if eid == 1900:
        # 同 1878，在消除前检查回合类效果。锁回合导致的失败不算空消。
        if not any(effect.removable for effect in v.effects.values()):
            return _gain_seals(u, args[1])
        if not b.purge(v):
            return False
        b.inflict(u, v, status_name(args[0]))
        return True
    if eid == 1901:
        return b.change(u, args[0]*(2 if u.charges['永昌玺'] >= args[1] else 1))
    if eid == 1902:
        return _gain_seals(u, args[0])
    if eid == 1903:
        groups = u.charges['永昌玺']//args[0]
        return bool(groups and b.drain(u, v, groups*args[1], '固定'))
    if eid == 2106:
        # 术语 241、242、367。总层数恒为 4，满层时仍独立执行“然后”。
        up, down = u.memory['命起'], u.memory['魂落']
        if min(up, down) < 0 or up + down != 4:
            return False
        if down:
            u.memory['命起'] += 1
            u.memory['魂落'] -= 1
        if u.memory['命起'] > u.memory['魂落']:
            # 同 25605 的 1005，伤害基数为回复请求值。
            amount = u.maxhp//args[0]
            healed = b.heal(u, amount)
            loss = b.damage(u, v, amount, '百分比')
            return bool(down or healed or loss)
        return True
    return False
