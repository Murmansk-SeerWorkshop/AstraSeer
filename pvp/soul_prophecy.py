"""2098. Foretell the two uses on one entry, never infer consumption from absence."""

MARKS = {
    1713: (
        4498,
        2098,
        (1, 0),
        '登场附挫折、迷失预言，实际消耗两种后获凯旋，击败恢复。高血预约解弱和异常，低血换血补次数',
        '多倍耗气、转招和无效技消耗顺序，后排无存活时的回气待核',
    ),
}


def enter(b, u, v):
    if v.hp:
        u.marks['预言目标'] = (v.slot, v.entries)
        v.charges['挫折预言'] = v.charges['迷失预言'] = 1
        v.charges['预言已用'] = 0


def pay(u, m):
    if m.attack:
        u.temp['使用过攻击'] = 1
        if u.spend('挫折预言'):
            u.charges['预言已用'] |= 1
            return '挫折'
    elif u.spend('迷失预言'):
        u.charges['预言已用'] |= 2
        return '迷失'


def after(b, c):
    u, v = c.user, c.target
    if u.hp and u is b.front(u.side) and u.entries == c.user_entry:
        if c.prophecy == '挫折':
            b.damage(v, u, 150, '真实', reason='挫折预言')
        elif c.prophecy == '迷失':
            b.inflict(v, u, '混乱', 3)


def start(b, u, v):
    if u.charges.pop('预言净化', 0) == b.turn:
        clean = b.cleanse(u)
        if b.clear_stages(u, positive=False) or clean:
            u.temp['预言先制'] = 1
    if u.hp * 2 > u.maxhp:
        u.charges['预言净化'] = b.turn + 1


def priority_bonus(b, u, mid):
    return u.temp['预言先制']


def finish(b, u, v):
    if u.marks.get('预言目标') == (v.slot, v.entries) and v.charges['预言已用'] == 3:
        u.memory['凯旋预言'] = 1
        u.marks.pop('预言目标')
    if u.low:
        ally = max((p for p in b.members(u.side) if p is not u and p.hp), key=lambda p: p.hp, default=None)
        if ally:
            hp = u.hp
            b.set_hp(u, ally.hp, '交换体力')
            b.set_hp(ally, hp, '交换体力', src=u)
            b.pp(u, 1)


def post_ko(b, u, v):
    if u.memory.pop('凯旋预言', 0):
        b.heal(u, u.maxhp, skill=False)
        b.pp(u, 99)


HOOKS = {1713: dict(enter=enter, start=start, priority_bonus=priority_bonus, finish=finish, post_ko=post_ko)}
