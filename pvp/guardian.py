"""混元天尊 and 辛. A summoned life pool is not a switchable party member."""

HEROES = {'圣光灵王', '圣光灵皇', '圣光灵神', '重生之翼', '瀚宇星皇', '天启帝君', '混元天尊',
          '帝皇之钺', '帝皇之御', '天启星魂', '凌波清芙', '缥缈幽芙', '空洄星徒', '星辰万象·天启星魂'}


def enter(b, u):
    if u.entries == 1:
        u.memory['辛'] = u.maxhp
        b.note(u, f'召唤辛，体力 {u.maxhp}')


def pre_start(b, u):
    if u.slot == 0 and u.stay == 0:
        if b.choices(1-u.side) and b.chance(.5):
            b.expel(b.enemy(u))
        b.enemy(u).give('禁换', 1, removable=False)
    if u.memory['辛阵亡回合'] == b.turn-1 and not u.memory['辛']:
        b.expel(b.enemy(u))


def start(b, u):
    if u.memory['辛']:
        missing = u.maxhp-u.memory['辛']
        u.temp['增伤'] += (missing*5//u.maxhp)/10
        if u.status:
            v = b.enemy(u)
            b.pp(v, -99, [b.rng.choice(list(v.pp))])
        u.temp['辛弱化'] = bool(u.down)
    fallen = sum(p.out and not p.memory['消逝'] for p in b.teams[u.side])
    u.temp['闪避'] += fallen*(.12 if b.enemy(u).name in HEROES else .06)


def share(b, u, n):
    if not u.memory['辛'] or n <= 0:
        return n
    taken = n*3//5
    u.memory['辛'] = max(0, u.memory['辛']-taken)
    if taken:
        b.note(u, f"辛分担 {taken}，剩余 {u.memory['辛']}")
    if not u.memory['辛']:
        u.memory['辛阵亡回合'] = b.turn
        b.note(u, '辛阵亡，下一回合荒神融合')
    return n-taken


def battle_end(b, u, v):
    if u.temp['辛弱化']:
        b.damage(u, v, v.maxhp//4, '百分比')


def defeated(b, u):
    u.memory['辛'] = 0
    party = b.party[u.side]
    if '辛之印记' not in party:
        party['辛之印记'] = b.turn+3
        b.note(u, '己方后续三回合获得辛之印记')


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    alive = u.memory['辛'] > 0
    if sid == 32907:
        if b.purge(v):
            v.give('易伤', 2, later=True)
        if b.clear_stages(v):
            b.inflict(u, v, '疲惫')
    elif sid == 32908:
        if b.chance(.5):
            b.pp(u, 1)
    elif sid == 26541:
        b.change(v, -1)
        if b.clear_shield(v):
            b.change(v, -2 if u.hp < v.hp else -1)
    elif sid == 26542:
        u.charges['免异常'] = 2
        u.give('虚空桎梏', 3, later=v.acted)
        if not alive or b.chance(.5):
            u.give('锁回合', 2, later=v.acted)
    elif sid == 32910:
        if b.chance(.05):
            b.ko(u, v)
        else:
            b.change(v, -1)
    elif sid == 26543:
        b.change(u, 2 if u.low else 1)
        u.give('吸取', 4, 3)
        u.give('先制', 2, 2, later=True)
        u.give('额外增伤', 2, .5, later=True)
        if not alive:
            u.charges['减半'] = 1
    elif sid == 32911:
        if c.damage > 300:
            b.drain(u, v, v.maxhp//3)
        elif c.damage < 300 and not b.inflict(u, v, '疲惫'):
            u.charges['翻倍'] = 1
        if alive and b.reverse_down(u):
            v.give('封属', 2, later=v.acted)
    elif sid == 32912:
        if alive:
            b.heal(u, c.damage//2)
    else:
        return False
    return True


def verdict(b, c, ko):
    if c.id == 32912:
        u = c.user
        if not ko:
            u.give('先制', 2, 2, later=True)
        elif b.chance(.5):
            b.heal(u, u.maxhp)
        else:
            b.change(u, 1)
