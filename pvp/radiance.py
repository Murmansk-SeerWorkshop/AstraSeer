"""圣光灵神. Its two fifth skills share a soul but not the same resurrection rule."""
from .catalog import STAGES, profile, skill
from .soul_terms import _verified
from .peak_terms import params, stage_change
from .terms import status_name

# The two 100s have no field labels. Do not infer a probability or multiplier.
_RETURN_DIVISOR, _, _, _POWER_TURNS, _, _, _ = _verified(638, 922, (2, 100, 1, 2, 100, 1, 1))

COMPONENTS = (16684, 16688, 23771, 17908, 17955, 30466, 30469)


def gain(b, u, n):
    if 38635 in u.skills:
        u.memory['神途之熠'] = min(7, u.memory['神途之熠']+n)
        b.note(u, f"神途之熠 {u.memory['神途之熠']} 层")


def revive(b, u):
    if u.hp or u.memory['重生']:
        return
    v = b.enemy(u)
    u.memory['重生'] = 1
    b.set_hp(u, u.maxhp, '复活', reason='重生')
    b.note(u, '重生，体力回满')
    cleared = b.clear_stages(v)
    if b.purge(v) or cleared:
        u.memory['重生免异常'] = 1
    u.give('复活增威', _POWER_TURNS, later=u.acted, removable=False)
    gain(b, u, 1)
    if u.memory['神途之熠']:
        b.cleanse(u)
        u.element = '神灵'
        b.note(u, '转为神灵系，双方无法主动切换')


def start(b, u):
    if u.element == '神灵':
        u.memory['神途之熠'] //= 2
        if not u.memory['神途之熠']:
            u.element = profile(3311)['element']
            b.note(u, '神途之熠耗尽，恢复原系别')


def power(b, c):
    u, v = c.user, c.target
    if c.id == 38635:
        c.power = sum(skill(3311, k).power for k in COMPONENTS[:u.memory['神途之熠']])//4
    if c.id == 38634:
        c.floor = 180
    if (c.id == 16688 and '疲惫' in v.status) or (c.id == 30467 and not c.first):
        c.power *= 2
    if u.value('复活增威'):
        c.power *= 2


def component(b, u, v, mid):
    if mid == 16684:
        u.give('免异常', 2, missed_window=v.acted)
        b.clear_stages(v)
    elif mid == 23771:
        u.give('神圣领域', 3)
        v.give('输出降低', 2, .5, missed_window=v.acted)
        u.give('失强封属', 3, later=True)
    elif mid == 17908:
        b.damage(u, v, v.memory['上次伤害'], '固定')
        u.give('增伤', 2, 1, later=True)
    elif mid == 17955:
        u.give('承伤上限', 2, 250, missed_window=v.acted)
        b.change(u, 1, b.rng.sample(STAGES, 1))
    elif mid == 30466:
        if b.purge(v):
            turns, extra = params(30466, 1124)
            u.give('额外增伤', turns, extra/100, later=True)
        u.give('免异常', *params(30466, 48), missed_window=v.acted)
    elif mid == 30469:
        v.give('禁疗', *params(30469, 679), missed_window=v.acted)
        if b.legacy_replay:
            b.change(u, 1, ('atk',))
        else:
            u.temp['救赎强化'] = 1


def acted(b, u):
    # Effect 523 also applies when the seventh component of 38635 landed.
    if u.temp.pop('救赎强化', 0):
        b.change(u, *stage_change(params(30469, 523)))


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid in COMPONENTS:
        component(b, u, v, sid)
    elif sid == 23685:
        b.steal(u, v)
        u.give('属惫', 2, .6, missed_window=v.acted)
        u.give('光华', 3)
    elif sid == 16686:
        b.clear_stages(v)
        b.pp(v, -2)
    elif sid == 23686:
        b.clear_stages(u, False)
        u.give('用招回复', 3, u.maxhp//2)
        u.give('受击疲惫', 2, .6, missed_window=v.acted)
    elif sid == 16687:
        if b.chance(.1):
            b.damage(u, v, 200, '固定')
    elif sid == 23687:
        u.give('必暴', 1, later=True)
        u.give('必中', 1, later=True)
        u.give('攻击先制', 2, 1, later=True)
        v.give('耗竭', 3, 2, missed_window=v.acted)
    elif sid == 23800:
        b.purge(v)
        u.give('闪避攻击', 2, missed_window=v.acted)
        b.change(v, -2, b.rng.sample(STAGES, 2))
    elif sid == 25338:
        b.drain(u, v, params(25338, 894)[0]*(2 if u.hp < v.hp else 1), '固定')
        index, chance, _ = params(25338, 470)  # skill_effect_param/18: index 3 is four turns.
        u.give('攻击疲惫', index+1, chance/100)
        turns, _ = params(25338, 1125)
        u.give('闪避攻击', turns, missed_window=v.acted)
        u.give('命中封属', turns, missed_window=v.acted)
    elif sid == 30467:
        u.give('承伤上限', 3, 280, missed_window=v.acted)
    elif sid == 25339:
        b.change(u, *stage_change(params(25339, 585)))
        u.give('剑定', params(25339, 433)[0])
        u.give('先制', *params(25339, 843), later=True)
        turns, = params(25339, 681)
        u.give('必暴', turns, later=True)
        u.give('必中', turns, later=True)
        u.give('归真', params(25339, 532)[0])
    elif sid == 30468:
        b.clear_stages(u, False)
        b.clear_stages(v)
        count, extra = params(30468, 1126)
        b.pp(v, -99, b.rng.sample(list(v.pp), count+(extra if u.temp['被攻击'] else 0)))
    elif sid == 38633:
        chance, code, count = params(38633, 1756)
        if not (b.purge(v) and b.inflict(u, v, status_name(code), chance=chance/100)):
            v.charges['封属'] = count
        if b.clear_stages(v):
            v.give('降先制', 1, params(38633, 868)[0], later=True)
    elif sid == 29506:
        u.give('弹控', params(29506, 191)[0], missed_window=v.acted)
        chance, code, turns = params(29506, 2616)
        if not b.inflict(u, v, status_name(code), chance=chance/100):
            v.give('封属', turns, missed_window=v.acted)
        turns, dodge, _ = params(29506, 2615)
        u.give('闪避攻击', turns, dodge/100, missed_window=v.acted)
        u.give('命中臣服', turns, missed_window=v.acted)
        divisor, threshold, party_heal = params(29506, 2613)
        if u.hp == u.maxhp:
            for p in b.teams[u.side]:
                b.heal(p, party_heal)
        else:
            b.heal(u, u.maxhp*(2 if u.hp*threshold < u.maxhp else 1)//divisor)
    elif sid == 29507:
        boosted = bool(u.status or v.status)
        b.change(u, params(29507, 2621)[0]*(2 if boosted else 1))
        if boosted:
            b.cleanse(u)
        u.give('归真', params(29507, 1065)[0], 2)
        turns = params(29507, 681)[0]
        u.give('必暴', turns, later=True)
        u.give('必中', turns, later=True)
        u.give('先制', *params(29507, 843), later=True)
    elif sid == 38634:
        n = sum(len(b.clear_stages(p, up)) for p in (u, v) for up in (True, False))
        per, amount = params(38634, 2612)
        b.damage(u, v, n//per*amount, '固定')
        index, pct = params(38634, 417)
        u.give('吸血', index+1, pct/100)  # 417 的回合数是从 0 开始的枚举
    elif sid == 38635:
        for mid in COMPONENTS[:u.memory['神途之熠']]:
            component(b, u, v, mid)
        b.heal(u, u.maxhp//params(38635, 43)[0])
    else:
        return False
    if sid in (38633,29506,29507) and not u.memory[f'首效{sid}']:
        u.memory[f'首效{sid}'] = 1
        gain(b, u, 2)
    return True


def used(b, c):
    u, v = c.user, c.target
    if c.move.attack:
        b.damage(u, v, u.memory['上次受击']//_RETURN_DIVISOR, '固定')
    if u.value('光华'):
        b.steal(u, v)
    if multiplier := u.value('归真'):
        if multiplier == 2:
            _, divisor, threshold = params(29507, 1065)
            n = u.maxhp*(multiplier if u.hp*threshold < u.maxhp else 1)//divisor
        else:
            n = u.maxhp//params(25339, 532)[1]
        b.heal(u, n)
        b.damage(u, v, n, '百分比')


def end(b, u, v):
    if u.value('剑定'):
        b.change(u, *stage_change(params(25339, 433)[1:]))
    if u.value('神圣领域'):
        b.change(u, 1, ('atk', 'spe', 'acc'))


def verdict(b, c, ko):
    u = c.user
    if c.id == 38634:
        if ko and c.allows(2620):
            gain(b, u, 2)
        elif not ko and c.allows(1307):
            for p in b.teams[u.side]:
                if p is not u:
                    b.heal(p, params(38634, 1307)[0])
    if ko and (c.id == 30469 or (c.id == 38635 and u.memory['神途之熠'] == 7)) and c.allows(1128):
        b.party[c.target.side]['下一攻击无效'] = params(30469, 1128)[0]
