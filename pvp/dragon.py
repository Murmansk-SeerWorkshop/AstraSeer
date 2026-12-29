"""武心婵. The three colored scales persist through a switch, white scales do not."""
from .oracle import draw as draw_statuses
from . import primitives as fx
from .peak_terms import params
from .state import CONTROL
from .terms import skill_args

COLORS = ('红色龙鳞', '黄色龙鳞', '蓝色龙鳞')
SCALE = {'攻击': 0, '固定': 0, '百分比': 0, '异常': 1, '弱化': 2}
DREAMS = (('王', '火'), ('轮回', '草'), ('神灵', '水'))
_RESTORE = (fx.heal(*params(28328, 43)), fx.pp(99))

# 瓏灵 and 瓏啸 have separate entries even when their current values agree.
_RED = {
    36632: (params(36632, 1984), params(36632, 1475), *params(36632, 1986), *params(36632, 1987)),
    36635: (skill_args(36635, 1984, 2), skill_args(36635, 1475, 2),
            *skill_args(36635, 1986, 1), *skill_args(36635, 1987, 1)),
}
_YELLOW = {36633: (*params(36633, 48), *params(36633, 1988)),
           36636: (*skill_args(36636, 48, 1), *skill_args(36636, 1988, 1))}
_BLUE = {36634: (*params(36634, 47), *params(36634, 1990)),
         36637: (*skill_args(36637, 47, 1), *skill_args(36637, 1990, 1))}


def enter(b, u):
    if u.entries == 1:
        enter_colors(u)
        b.note(u, '持有红、黄、蓝三色龙鳞')


def remove(b, v, i):
    if i == 0:
        b.purge(v)
    elif i == 1:
        b.clear_stages(v)
    else:
        b.clear_shield(v)
        if b.rules_version >= 5:
            b.clear_cover(v)
        else:
            v.cover = 0


def available(u, kind):
    if u.uid == 4500 and kind in SCALE:
        return bool(u.value('白色龙鳞') or u.memory[COLORS[SCALE[kind]]])
    return False


def absorb(b, u, kind):
    if not available(u, kind):
        return False
    if u.value('白色龙鳞'):
        u.temp['白鳞'+kind] = 1
        b.note(u, '白色龙鳞免疫'+kind)
    else:
        index = SCALE[kind]
        if b.rules_version >= 6:
            # 212–214. A trigger is scoped to this round and this appearance.
            u.temp['已触发'+COLORS[index]] = u.entries
            b.note(u, COLORS[index]+'免疫'+kind)
            return True
        u.memory[COLORS[index]] = 0
        b.note(u, COLORS[index]+'抵挡'+kind+'后消失')
        remove(b, b.enemy(u), index)
    return True


def random_status(b, u, v, n, controls=False, later=False):
    pool = CONTROL if controls else CONTROL+('中毒', '烧伤', '流血', '失明', '混乱', '冻伤', '束缚', '寄生')
    for k in draw_statuses(b, u, pool, n):
        b.inflict(u, v, k, later=later)


def white(b, u, v, release):
    if release or u.temp['白鳞攻击']:
        u.charges['翻倍'] = 1
    if release or u.temp['白鳞固定']:
        b.damage(u, v, 300, '固定')
    if release or u.temp['白鳞百分比']:
        b.damage(u, v, u.maxhp*3//10, '百分比')
    if release or u.temp['白鳞异常']:
        random_status(b, u, v, 2, controls=True, later=not release)
    if release or u.temp['白鳞弱化']:
        b.change(v, -2)
    if release:
        expire(b, u, v)


def expire(b, u, v):
    del u.effects['白色龙鳞']
    for i in range(3):
        remove(b, v, i)


def leave(b, u):
    # Glossary 215: white disappears on switching. The other colors persist.
    if not b.legacy_replay and u.hp and u.value('白色龙鳞'):
        expire(b, u, b.enemy(u))


def battle_end(b, u, v):
    if not b.legacy_replay and u.value('白色龙鳞'):
        white(b, u, v, False)


def end(b, u, v):
    if b.legacy_replay and u.value('白色龙鳞'):
        white(b, u, v, False)
    if u.value('白色龙鳞') and u.effects['白色龙鳞'].stop == u.turn+1:
        expire(b, u, v)
    if b.legacy_replay:
        unlock(b, u)


def after_turn(b, u, v):
    if not b.legacy_replay and b.rules_version < 6:
        unlock(b, u)


def unbeaten(b, u):
    for i, color in enumerate(COLORS):
        if u.temp.pop('已触发'+color, None) == u.entries and u.memory[color]:
            u.memory[color] = 0
            b.note(u, color+'消失')
            remove(b, b.enemy(u), i)
    unlock(b, u)


def unlock(b, u):
    if not u.memory['第五解封'] and not any(u.memory[key] for key in COLORS):
        u.memory['第五解封'] = 1
        u.give('白色龙鳞', 3, later=True, removable=False)
        b.note(u, '第五技能解封，接下来三回合获得白色龙鳞')


def rejects(c):
    u, v, m = c.user, c.target, c.move
    return any((v.value('梦'+a) and m.element == a) or (u.value('梦'+a) and d in v.element)
               for a, d in DREAMS)


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if 36629 <= sid <= 36631:
        u.give('梦'+DREAMS[sid-36629][0], 5, later=v.acted)
    elif 28321 <= sid <= 28323:
        u.memory[COLORS[sid-28321]] = 1
    elif sid == 28324:
        b.set_hp(u, max(1, u.hp-300), '消耗')
        b.damage(u, v, 300, '固定')
    elif sid == 28325:
        random_status(b, u, u, 1)
        random_status(b, u, v, 1)
    elif sid == 28326:
        b.change(u, -1)
        b.change(v, -1)
    elif 36632 <= sid <= 36637:
        index = (sid-36632)%3
        strong = bool(u.memory[COLORS[index]] or u.value('白色龙鳞'))
        remove(b, v, index)
        if index == 0:
            (turns, reduction), (rounds, extra), fixed, percent = _RED[sid]
            u.give('减伤', turns, reduction/100, missed_window=v.acted)
            u.give('减粉', rounds, extra/100, missed_window=v.acted)
            scale = 2 if strong else 1
            b.damage(u, v, fixed*scale, '固定')
            b.damage(u, v, u.maxhp*percent*scale//100, '百分比')
        elif index == 1:
            turns, count = _YELLOW[sid]
            u.give('免异常', turns, missed_window=v.acted)
            random_status(b, u, v, count, controls=strong)
        else:
            turns, drop = _BLUE[sid]
            u.give('免弱化', turns, missed_window=v.acted)
            b.change(v, -drop*(2 if strong else 1))
    elif sid == 28327:
        n = sum(u.memory[k] for k in COLORS)
        boost, = params(28327, 1991)
        b.change(u, boost*(2 if n or u.value('白色龙鳞') else 1))
        if not n and not u.value('白色龙鳞'):
            enter_colors(u)
            n = 3
        turns, divisor = params(28327, 57)
        u.give('用招回复', turns, u.maxhp//divisor)
        u.give('沧吟', *params(28327, 1993))
        rounds, priority, lock = params(28327, 1994)
        if n:
            u.give('先制', rounds, n*priority, later=True)
        if u.value('白色龙鳞'):
            v.give('禁换', lock, later=True)
            v.give('失先', lock, later=True)
    elif sid == 28328:
        n = sum(u.memory[k] for k in COLORS)
        if n:
            for key in COLORS:
                u.memory[key] = 0
            u.give('锁回合', n, missed_window=v.acted)
            u.give('锁强化', n, missed_window=v.acted)
            v.give('锁弱化', n, missed_window=v.acted)
        if u.value('白色龙鳞'):
            white(b, u, v, True)
        fx.run(b, u, v, '命中', _RESTORE)
    else:
        return False
    return True


def enter_colors(u):
    for key in COLORS:
        u.memory[key] = 1
