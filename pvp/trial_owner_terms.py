"""Reviewed rule 5 skill effects that depend on one owner's named mechanics."""

from . import primitives as fx
from .state import CONTROL


# 4554. The matching 1764 soul owns passive immunities and any independent
# layer gained from choosing and landing an attack. Skills share these fields.
SIGILS = ('圣诰', '邪诲')
SIGIL_HITS = {
    2062: {36851: ()},
    2063: {28441: ()},
    2064: {28442: ()},
    2065: {36856: ()},
    2066: {36857: (3,)},
    2067: {28441: (3, 100, 40, 1)},
    2077: {28442: (5, 280, 2, 180)},
    2078: {36856: (280,)},
}


def _add_sigil(b, v, form):
    key = SIGILS[form]
    if not v.hp or v.memory[key] >= 3:
        return False
    v.memory[key] += 1
    b.note(v, f'{key} +1，现有{v.memory[key]}层')
    return True


def _annihilate(b, u, v, count):
    # Glossary 236. Consume a pair once, even if a packet is lethal. When
    # two types have different depths, retain all unmatched layers on the pet.
    changed = False
    for _ in range(count):
        if not u.hp or not v.hp or any(v.memory[key] <= 0 for key in SIGILS):
            break
        for key in SIGILS:
            v.memory[key] -= 1
            if v.memory[key+'已触发'] > 0:
                v.memory[key+'已触发'] -= 1
        v.give('湮灭', 1, removable=False)
        b.damage(u, v, 238, '真实', reason='湮灭')
        changed = True
    return changed


def _dual_conditions(b, u, v):
    timed, boosted = any(e.removable for e in v.effects.values()), bool(v.up)
    failed = changed = False
    if timed:
        changed = b.purge(v)
        failed = not changed
        changed |= _add_sigil(b, v, 0)
    if boosted and v.hp:
        reversed_boosts = bool(b.reverse_up(v))
        failed |= not reversed_boosts
        changed |= reversed_boosts
        changed |= _add_sigil(b, v, 1)
    if failed or (timed and boosted):
        changed |= _annihilate(b, u, v, 1)
    return changed


def sigil_hit(b, c, eid, args):
    u, v = c.user, c.target
    if (b.rules_version < 5 or not u.trial_only or u.uid != 4554 or not u.hp
            or c.id not in u.skills or SIGIL_HITS.get(eid, {}).get(c.id) != args):
        return False
    if eid == 2062:
        return bool(v.hp and _dual_conditions(b, u, v))
    if eid in (2063, 2064):
        form = eid - 2063
        changed = form != u.memory['形态']
        u.memory['形态'] = form
        if changed:
            b.note(u, '切换为'+('圣谕形态', '邪魇形态')[form])
        return changed
    if eid == 2065 and v.hp:
        if u.memory['形态'] == 0:
            effect = fx.drain_pp(2)
            result = effect.operation(b, u, v, *effect.args)
            return result.triggered if isinstance(result, fx.Outcome) else bool(result)
        v.give('封属', 2, missed_window=v.acted)
        return True
    if eid == 2066:
        return _annihilate(b, u, v, args[0])
    if eid == 2067:
        turns, percent = args[:2]
        u.give('闪避攻击', turns, percent/100, missed_window=v.acted)
        u.give('圣谕复苏', turns, c.id, missed_window=v.acted)
        return True
    if eid == 2077:
        u.give('圣邪吸取', args[0], c.id, later=v.acted)
        return True
    if eid == 2078 and v.hp:
        loss = b.drain(u, v, args[0], '固定')
        if loss < 180 and _add_sigil(b, v, 1-u.memory['形态']):
            return True
        return bool(loss)
    return False


def sigil_use(b, u, v, args):
    # 2077. The threshold tests actual HP lost, not the requested amount
    # or the user's recovery. The bonus follows the current form.
    _, amount, divisor, extra = args
    loss = b.drain(u, v, amount*(2 if u.hp*divisor < u.maxhp else 1), '固定')
    if loss < 180 and v.hp:
        bonus = b.damage(u, v, extra, '真实', reason='圣邪吸取')
        added = _add_sigil(b, v, u.memory['形态'])
        return bool(loss or bonus or added)
    return bool(loss)


def sigil_expire(b, u, args):
    # 2067. Parameter 20[40] renders the full PP pool, 21[1] full HP.
    u.consume_due('圣谕复苏')
    restored = b.pp(u, args[2])
    healed = b.heal(u, u.maxhp//args[3])
    return bool(restored or healed)


# 4586. Glossaries 240, 331 and 368. Only a successfully registered verse
# can run as an extra action. It is not another use of the selected skill.
POEMS = {2086: 36998, 2087: 28534, 2088: 28535, 2089: 37004, 2090: 37005}
PAGE_HITS = {code: {sid: ()} for code, sid in POEMS.items() if code != 2086}
PAGE_HITS[2092] = {28535: (1, 1)}
PAGE_DAMAGE = {2094: {37005: (20, 2, 50)}}


def poet(u):
    return u.trial_only and (u.uid, u.soul, u.soul_eid) == (4586, 1791, 2175)


def queue_poem(b, c, eid):
    u, v = c.user, c.target
    if (not poet(u) or c.bonus or c.id != POEMS[eid] or u.temp['选择编号'] != c.id
            or c.id not in u.skills or b.front(u.side) is not u or b.enemy(u) is not v
            or c.user_entry != u.entries or getattr(c, 'target_entry', v.entries) != v.entries
            or not u.hp or not v.hp or (eid == 2089 and not c.first)):
        return False
    u.temp['待诵诗'] = eid
    u.temp['诵诗出场'] = u.entries
    u.temp['诗目标位置'] = v.slot
    u.temp['诗目标出场'] = v.entries
    return True


def page_hit(b, c, eid, args):
    u, v = c.user, c.target
    if (not poet(u) or not u.hp or c.id not in u.skills or
            (PAGE_HITS.get(eid) or PAGE_DAMAGE[eid]).get(c.id) != args):
        return False
    if eid in POEMS:
        return queue_poem(b, c, eid)
    pages = u.memory['空妄诗章']
    if eid == 2092:
        # The pre-refill count selects the branch. Refilling cannot shorten
        # the book. Use the priority locked for this action, before 2098.
        changed = b.change(u, args[0]*(2 if pages else 1))
        new = min(12, max(pages, u.temp['本招先制'])+(0 if pages else args[1]))
        if new > pages:
            u.memory['空妄诗章'] = new
            b.note(u, f'书写空妄诗章，现有{new}篇')
            changed = True
        return changed
    if eid == 2094 and pages > args[1]:
        total = 0
        for _ in range(pages):
            if not u.hp or not v.hp:
                break
            total += b.damage(u, v, args[2], '真实', reason='空妄诗章')
        return bool(total)
    return False


def _drain_fifth(b, u, v, sid):
    # Glossary 464. Credit only the actual PP taken and use the selected
    # fifth as the recipient of this additional action.
    fifth = next((s for s in v.pp if v.skills[s].fifth), None)
    if fifth is not None and v.pp[fifth]:
        taken = -b.pp(v, -v.pp[fifth], (fifth,))
        if taken:
            b.pp(u, taken, (sid,))


def perform_poem(b, u, v, eid):
    if (not poet(u) or u.temp['选择编号'] != POEMS[eid] or u.temp['诵诗出场'] != u.entries
            or u.temp['诗目标位置'] != v.slot or u.temp['诗目标出场'] != v.entries):
        return False
    if eid == 2087 and not any(code in v.status for code in CONTROL):
        return False
    if eid == 2088 and not any(e.removable for e in v.effects.values()):
        return False
    if not (u.memory['空元之渎'] or u.memory['空妄诗章']):
        return False
    if eid in (2088, 2089, 2090) and not callable(getattr(b, 'element_damage', None)):
        # Older engine candidates must not spend a page on a partial verse.
        b.note(u, '试验 · 属性伤害接口未接入，已跳过空元之诗')
        return False
    if not u.memory['空元之渎']:
        u.memory['空妄诗章'] -= 1
        b.note(u, f"抹除一篇空妄诗章，剩余{u.memory['空妄诗章']}篇")
    if eid == 2086:
        stain(b, u, v)
    elif eid == 2087:
        party = b.party[u.side]
        party['免异常次数'] = max(2, party.get('免异常次数', 0))
    elif eid == 2088:
        count = sum(pp < v.skills[sid].pp for sid, pp in v.pp.items())
        if count:
            b.element_damage(u, v, 50*count, '次元龙', reason='空元之诗·柱')
        if v.hp:
            v.give('禁换', 1, later=True)
    elif eid == 2089:
        if u.pp[37004]:
            b.element_damage(u, v, 50*u.pp[37004], '次元龙', reason='空元之诗·烙')
        if u.hp:
            u.charges['空元之烙'] = 1
    elif eid == 2090:
        difference = u.maxhp-v.maxhp
        if difference:
            amount = difference//2 if difference > 0 else -difference
            b.element_damage(u, v, amount, '次元龙', reason='空元之诗·均')
        if u.hp and v.hp and difference > 0:
            _drain_fifth(b, u, v, POEMS[eid])
    return True


def stain(b, u, v):
    purged, cleared = b.purge(v), b.clear_stages(v)
    if not (purged or cleared):
        return False
    b.inflict(u, v, '诅咒')
    return True


# 4515. Glossaries 217 through 221. The two weapons progress independently
# of the three combat forms. Only the weapon upgrade has a duration.
BLADE_HITS = {2014: {28334: ()}, 2015: {28335: ()}, 2016: {36657: (5, 100, 1)}}


def general(u):
    return u.trial_only and (u.uid, u.soul, u.soul_eid) == (4515, 1727, 2116)


def empowered_blade(b, u):
    return general(u) and u.memory['北冥狂刃截止'] >= b.turn


def blade_hit(b, c, eid, args):
    u, v = c.user, c.target
    if (b.rules_version < 5 or not general(u) or not u.hp or c.bonus
            or c.id not in u.skills or BLADE_HITS[eid].get(c.id) != args
            or u is not b.front(u.side) or v is not b.enemy(u)
            or u.entries != c.user_entry or v.entries != getattr(c, 'target_entry', v.entries)):
        return False
    if eid == 2016:
        u.give('北冥附控', args[0], c.id, later=v.acted)
    else:
        form = 1 if eid == 2014 else 2
        u.memory['霍光形态'] = 0 if u.memory['霍光形态'] == form else form
        b.note(u, '转为'+('强击', '无罔', '威破')[u.memory['霍光形态']]+'形态')
    return True


# 4853. Equipment is independent of the additional lines held by soul 2038
# (glossary 309). The soul owns stacking and sharing for those extra copies.
SONGS = {2372: 38171, 2373: 29215, 2374: 29216, 2375: 38172}
SONG_HITS = {
    2376: {29216: ()}, 2378: {38173: ()}, 2379: {38173: (15,)},
    2383: {38173: (50, 25)}, 2384: {38171: ()},
}


def singer(u):
    return u.trial_only and (u.uid, u.soul, u.soul_eid) == (4853, 2038, 2456)


def learn_song(b, u):
    # "未获得过" provisionally spans the entire battle, even after a song is
    # spent. The skill does not limit the draw to equipped matching moves.
    pool = [eid for eid in SONGS if not u.memory[f'唱词{eid}'] and not u.memory[f'唱词曾获{eid}']]
    if not pool:
        return False
    eid = pool[0] if len(pool) == 1 else b.rng.choice(pool)
    u.memory['唱词'] += 1
    u.memory[f'唱词{eid}'] += 1
    u.memory[f'唱词曾获{eid}'] = 1
    u.temp['本回合获得唱词'] += 1
    b.note(u, f'合奏 · 获得唱词 {eid}')
    return True


def song_hit(b, c, eid, args):
    u, v = c.user, c.target
    if (b.rules_version < 5 or not singer(u) or not u.hp or c.id not in u.skills
            or SONG_HITS[eid].get(c.id) != args or c.bonus
            or u is not b.front(u.side) or v is not b.enemy(u)
            or u.entries != c.user_entry or v.entries != getattr(c, 'target_entry', v.entries)):
        return False
    if eid == 2376:
        return b.change(u, 1 if u.memory['唱词'] else 2)
    if eid == 2378:
        return learn_song(b, u)
    if eid == 2379:
        # Renew one grant for the next defeat. Only the successor receives it.
        u.charges['阵亡后继增伤抗'] = args[0]
        return True
    if eid == 2383 and c.ignore_shield:
        # Only the damage which the shield could actually have absorbed counts.
        amount = getattr(c, 'ignored_shield', 0)
        if amount >= args[0]:
            u.charges['下次攻击增伤'] = amount//args[0]*args[1]
            return True
    if eid == 2384 and v.hp and v.memory['曝'] and '烧伤' in v.status:
        return b.convert_status(v, '焚烬', ('烧伤',))
    return False


# 3740. Skills can also be selected manually on the original 1014 form.
# Glossaries 284, 353, 371–373. An ineffective shield does not lose its value.
WATER_HITS = {2262: {28972: ()}, 2263: {37807: (250,)}, 2264: {37808: (25,)}}


def effective_shield(b, u):
    if b.rules_version < 5:
        return u.shield
    reader = getattr(b, 'effective_shield', None)
    if reader:
        return reader(u)
    return 0 if u.memory['蚀砚之泪'] >= 3 else u.shield


def add_water(b, u, amount):
    value = min(8, u.memory['永恒之水']+amount)
    if not u.hp or value <= u.memory['永恒之水']:
        return False
    u.memory['永恒之水'] = value
    b.note(u, f'永恒之水增至{value}道')
    return True


def add_tear(b, v):
    if not v.hp or v.memory['蚀砚之泪'] >= 4:
        return False
    v.memory['蚀砚之泪'] += 1
    b.note(v, f"蚀砚之泪增至{v.memory['蚀砚之泪']}滴")
    return True


def _water_damage(b, u, v, percent):
    # 2264. Partition a single integer budget along both axes. Keep the
    # total, the true component and the drain component exact after flooring.
    base = u.maxhp*percent//100
    water, tears = min(8, u.memory['永恒之水']), min(4, v.memory['蚀砚之泪'])
    true = base*water//8
    drain = base*tears//4
    both = base*water*tears//32
    loss = 0
    for kind, direct, absorbed in (('百分比', base-true-drain+both, drain-both),
                                   ('真实', true-both, both)):
        if direct and u.hp and v.hp:
            loss += b.damage(u, v, direct, kind)
        if absorbed and u.hp and v.hp:
            loss += b.drain(u, v, absorbed, kind)
    return bool(loss)


def water_hit(b, c, eid, args):
    u, v = c.user, c.target
    if (b.rules_version < 5 or not u.trial_only or not u.hp or u.uid != 3740
            or c.id not in u.skills or WATER_HITS[eid].get(c.id) != args):
        return False
    if eid == 2262:
        tears = v.memory['蚀砚之泪']
        return tears > u.memory['永恒之水'] and add_water(b, u, tears)
    if eid == 2263:
        consume = getattr(b, 'consume_shield', None)
        if not consume:
            b.note(u, '试验 · 护盾消耗接口未接入，已跳过 2263')
            return False
        # Consumption is distinct from breaking the barrier. A partial final
        # block is spent, but grants neither frost nor a tear.
        spent = consume(u)
        if spent:
            u.charges.pop('沧岚登场盾', None)
        for _ in range(spent//args[0]):
            if not u.hp or not v.hp:
                break
            b.inflict(u, v, '冻伤', turns=2)
            add_tear(b, v)
        return bool(spent)
    if eid == 2264:
        return _water_damage(b, u, v, args[0])
    return False
