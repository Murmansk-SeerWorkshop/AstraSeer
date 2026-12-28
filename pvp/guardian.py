"""混元天尊 and 辛. A summoned life pool is not a switchable party member."""
from . import primitives as fx, soul_terms
from .peak_terms import params
from .terms import status_name

SOUL = soul_terms.guardian()

HEROES = {'圣光灵王', '圣光灵皇', '圣光灵神', '重生之翼', '瀚宇星皇', '天启帝君', '混元天尊',
          '帝皇之钺', '帝皇之御', '天启星魂', '凌波清芙', '缥缈幽芙', '空洄星徒', '星辰万象·天启星魂'}

HITS = {
    32907: (fx.purge().then(fx.give('易伤', *params(32907, 789), start=fx.NEXT, foe=True)),
            fx.clear().then(fx.inflict(status_name(params(32907, 636)[1])))),
}
# 三项反制使用同一个可消除的回合状态，具体响应在出招阶段处理。
SHACKLE = params(26542, 1269)[0]
if not SHACKLE == params(26542, 1165)[0] == params(26542, 861)[0]:
    raise ValueError('虚空桎梏的反制时长不一致，需拆分计时')


def _boost():
    stage, low = params(26543, 1397)
    if low != 2:
        raise ValueError('天造草昧不再使用半血判定，需复核')
    duration, drain, _ = params(26543, 971)
    turns, extra = params(26543, 693)
    return (fx.low().then(fx.change(stage*2)).otherwise(fx.change(stage)),
            fx.give('吸取', duration, drain), fx.give('先制', *params(26543, 843), start=fx.NEXT),
            fx.give('额外增伤', turns, extra/100, start=fx.NEXT))


BOOST = _boost()


def deploy(b, u):
    """1061. Only the original leader can bind the opposing first operation."""
    if u.slot == 0 and u.entries == 1:
        v = b.enemy(u)
        b.party[v.side]['首发禁换'] = b.turn
        v.give('禁换', 1, removable=False)
        if v.hp and b.choices(v.side) and b.chance(SOUL.expel_chance):
            b.request_expulsion(v)


def enter(b, u):
    if u.entries == 1:
        u.memory['辛'] = u.maxhp
        b.note(u, f'召唤辛，体力 {u.maxhp}')


def pre_start(b, u):
    if b.rules_version >= 6:
        return
    if u.slot == 0 and u.entries == 1 and u.stay == 0:
        if b.choices(1-u.side) and b.chance(SOUL.expel_chance):
            b.expel(b.enemy(u))
        b.enemy(u).give('禁换', 1, removable=False)
    if u.memory['辛阵亡回合'] == b.turn-1 and not u.memory['辛']:
        b.expel(b.enemy(u))


def start(b, u):
    if u.memory['辛']:
        missing = u.maxhp-u.memory['辛']
        u.temp['增伤'] += (missing*100//(u.maxhp*SOUL.loss_step))/10
        if u.status:
            v = b.enemy(u)
            b.pp(v, -99, [b.rng.choice(list(v.pp))])
        u.temp['辛弱化'] = bool(u.down)
    fallen = sum(p.out and not p.memory['消逝'] for p in b.teams[u.side])
    u.temp['闪避'] += fallen*SOUL.dodge*(2 if b.enemy(u).name in HEROES else 1)


def share(b, u, n):
    if not u.memory['辛'] or n <= 0:
        return n
    taken = n*SOUL.share_percent//100
    if b.ledger is not None:
        b.ledger.rule(b, u, '魂印·辛分担', bool(taken), soul=1061, eid=1357,
                      percent=SOUL.share_percent, shared=taken)
    u.memory['辛'] = max(0, u.memory['辛']-taken)
    if taken:
        b.note(u, f"辛分担 {taken}，剩余 {u.memory['辛']}")
    if not u.memory['辛']:
        if b.rules_version >= 6:
            _lose_xin(b, u)
        else:
            u.memory['辛阵亡回合'] = b.turn
            b.note(u, '辛阵亡，下一回合荒神融合')
    return n-taken


def _lose_xin(b, u):
    """403. Fusion is immediate. Only displacement waits for the next decision."""
    u.memory['辛'] = 0
    u.memory['辛阵亡回合'] = b.turn
    b.note(u, '辛阵亡，荒神融合')
    b.request_expulsion(b.enemy(u))


def defeated_at(b, u):
    if b.rules_version >= 6 and u.memory['辛']:
        _lose_xin(b, u)


def protected(b, u, kind):
    if b.party[u.side].get('辛之印记', 0) >= b.turn:
        return True
    return (kind != '异常' and u.uid == 3788 and u.memory['辛阵亡回合'] > 0
            and (b.rules_version >= 6 or u.memory['辛阵亡回合'] < b.turn))


def battle_end(b, u, v):
    if u.temp['辛弱化']:
        b.damage(u, v, v.maxhp//SOUL.damage_divisor, '百分比')


def defeated(b, u):
    u.memory['辛'] = 0
    party = b.party[u.side]
    if '辛之印记' not in party:
        party['辛之印记'] = b.turn+SOUL.mark_turns
        b.note(u, '己方后续三回合获得辛之印记')


def hit(b, c):
    if fx.hit(b, c, HITS):
        return True
    u, v, sid = c.user, c.target, c.id
    alive = u.memory['辛'] > 0
    if sid == 32908:
        if b.chance(.5):
            b.pp(u, 1)
    elif sid == 26541:
        b.change(v, -1)
        if b.clear_shield(v):
            b.change(v, -2 if u.hp < v.hp else -1)
    elif sid == 26542:
        u.charges['免异常'] = params(26542, 1440)[0]
        u.give('虚空桎梏', SHACKLE, missed_window=v.acted)
        if not alive or b.chance(.5):
            u.give('锁回合', 2, missed_window=v.acted)
    elif sid == 32910:
        if b.chance(.05):
            b.ko(u, v)
        else:
            b.change(v, -1)
    elif sid == 26543:
        fx.run(b, u, v, '命中', BOOST)
        if not alive:
            u.charges['减半'] = 1
    elif sid == 32911:
        high, divisor = params(32911, 1088)
        low, status, count, _ = params(32911, 1256)
        if c.damage > high:
            b.drain(u, v, v.maxhp//divisor)
        if c.damage < low and not b.inflict(u, v, status_name(status)):
            u.charges['翻倍'] = count
        if alive and b.reverse_down(u):
            v.give('封属', 2, missed_window=v.acted)
    elif sid == 32912:
        if alive:
            b.heal(u, c.damage//2)
    else:
        return False
    return True


def verdict(b, c, ko):
    if c.id == 32912:
        u = c.user
        if not ko and c.allows(1218):
            u.give('先制', *params(32912, 1218), later=True)
        elif ko and c.allows(1436):
            chance, stage = params(32912, 1436)
            if b.chance(chance/100):
                b.heal(u, u.maxhp)
            else:
                b.change(u, stage)
