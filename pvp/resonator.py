"""Trial 4816. Team ownership, on/off state and a living Eve are separate checks."""
KEY = '赛博共振器'


def activate(b, u):
    team = b.party[u.side]
    if KEY not in team or u.uid != 4816 or not u.hp or u is not b.front(u.side):
        return False
    team[KEY] = True
    b.note(u, '开启赛博共振器')
    return True


def on_use(b, c):
    """298. Either side actually using a fifth closes both fields."""
    if c.move.fifth and not c.bonus:
        for team in b.party:
            if team.get(KEY):
                team[KEY] = False
                b.note(c.user, '使用第五技能，关闭赛博共振器')


def blocks(b):
    return any(team.get(KEY) for team in b.party)


def start(b, u):
    if not b.party[u.side].get(KEY):
        return
    if '沸涌' in u.status:
        u.status['沸涌'] += 2
    else:
        b.inflict(u, u, '沸涌', turns=2)
    if u.status.get('沸涌', 0) - b.turn > 3:
        b.damage(u, u, 300, '真实', reason='赛博共振器')


def turn_end(b, u, v):
    if not b.party[u.side].get(KEY):
        return
    empty = [mid for mid, pp in u.pp.items() if not pp]
    if empty and (restored := b.pp(u, 99, empty)) > 0:
        b.reverse_up(v)
        amount = 50 * restored
        if v.hp:
            b.drain(u, v, amount, '固定', skill=False)
        u.shield += amount
        u.cover += amount
        b.note(u, f'赛博共振器恢复 {restored} PP，获得 {amount} 点护盾和护罩')
