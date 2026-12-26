"""Shared move IDs. Plain hits are explicit so an unknown effect fails coverage tests."""
from .catalog import STAGES, parts

PLAIN = {10001, 10006, 10047, 10127, 10171, 10356, 10361, 10362, 10363, 10364, 10467, 10538,
         10611, 10614, 15966, 11027, 19469, 12258, 11599, 13564, 12897, 12903, 14730, 16685,
         10201, 12748, 11088, 14102, 14108, 11077, 13931,
         10225, 10993, 15041, 14478, 14484, 14481, 10223, 10186, 11606, 14479, 11818,
         10368, 10499, 10539, 10710, 10711, 10712, 11317, 11837, 15588}
BUFFS = {
    22408: (1, 'acc'),
    20030: (1, 'spe'), 20290: (1, 'spe'), 25360: (2, 'spa spe'),
    20971: (2, 'atk'), 25891: (2, 'atk spe'), 20155: (2, 'acc'),
    20077: (1, 'atk spa'),
    20380: (2, 'spa spd'), 20265: (1, 'atk'),
    20168: (1, 'acc'), 21528: (1, 'def spd'), 26273: (2, 'spa spe'), 25441: (2, 'spa spe'),
    20117: (1, 'atk'), 20307: (1, 'def'), 20308: (1, 'atk spa'),
    20156: (1, 'atk'), 20157: (2, 'spe'), 20158: (1, 'def spd'),
    20521: (2, 'def spd'), 20530: (1, 'acc'), 20931: (2, 'spa'),
    25651: (2, 'atk spe'), 25293: (2, 'atk spe'), 25580: (1, ' '.join(STAGES)),
}
DEBUFFS = {20644: (1, 'def spd'), 31087: (2, 'def spd'), 20004: (1, 'def'),
           19201: (2, 'atk spa'), 20252: (1, 'spe acc'),
           20660: (1, 'def spd'), 30511: (2, 'def spd'),
           20041: (1, 'atk'), 31566: (2, 'atk spa'), 20082: (2, 'acc'),
           20546: (1, 'def spd'), 17586: (1, 'atk spa spd'),
           20154: (1, 'acc'), 19470: (1, 'spd acc'), 22358: (1, 'spe acc'),
           32337: (2, 'spe acc'), 20169: (1, 'acc'), 30671: (2, 'atk spe'),
           30945: (1, ' '.join(STAGES)), 21658: (2, 'spe'), 20689: (2, 'acc'), 30377: (2, 'def spd')}
PROC = {10589: (.15, -1, 'acc'), 10717: (.15, -1, 'def'), 10719: (.2, 1, 'spe'), 10366: (.15, -1, 'spd'), 14290: (.2, 1, 'spe'),
        10380: (.15, -1, 'def'), 10612: (.15, -1, 'def'), 11013: (.15, -1, 'def'),
        10370: (.15, -1, 'spe'), 10372: (.15, -1, 'acc'), 13103: (.15, 1, 'spa')}
AILMENT = {10150: ('冻伤', .1), 10344: ('冻伤', .1), 11839: ('害怕', .1), 31088: ('冻伤', 1),
           10025: ('冻伤', 1), 15756: ('害怕', .3),
           10114: ('中毒', .1), 20632: ('害怕', 1),
           20085: ('麻痹', 1), 10010: ('麻痹', .05)}


def prepare(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid == 10713:
        c.hits = b.rng.randint(2, 3)
    elif sid == 15966:
        c.hits = b.rng.randint(3, 5)
    elif sid == 38075:
        c.hits = max(1,min(5,1+u.temp['本招先制']))
    if ((sid == 11838 and v.low) or (sid in (11492,13564,12903) and not c.first)
            or (sid in (11393,12258,11599,14479,11818) and c.first)):
        c.power *= 2
    elif sid == 30378 and u.hp*3 < u.maxhp:
        c.power *= 3
    elif sid == 31837 and b.chance(.6 if u.low else .2):
        c.power *= 2
    if u.value('充电') and '电' in parts(c.move.element):
        c.multiplier *= 2
    if (sid == 10367 and c.first) or (sid == 10369 and u.low):
        c.crit = True


def hit(b, c):
    u, v, sid = c.user, c.target, c.id
    if sid in PLAIN or sid in {10713, 11838, 11492, 11393, 30378, 31837, 10367, 10369, 32909}:
        return
    if sid in BUFFS:
        n, keys = BUFFS[sid]
        b.change(u, n, keys.split())
    elif sid in DEBUFFS:
        n, keys = DEBUFFS[sid]
        b.change(v, -n, keys.split())
    elif sid in PROC:
        probability, n, key = PROC[sid]
        if b.chance(probability):
            b.change(u if n > 0 else v, n, (key,))
    elif sid in AILMENT:
        status, probability = AILMENT[sid]
        b.inflict(u, v, status, chance=probability)
    elif sid in (10716, 12898, 14733, 14897, 14485):
        b.damage(u, v, 50, '固定')
    elif sid == 11032:
        b.damage(u, v, 30, '固定')
    elif sid == 21506:
        u.give('免异常', 5, later=v.acted)
    elif sid == 20309:
        b.heal(u, u.maxhp//3)
    elif sid == 10718:
        v.limit_hp(v.maxhp-10)
        b.note(v, f'体力上限降至 {v.maxhp}')
    elif sid in (20310, 30946):
        u.charges['免攻'] = 1
    elif sid in (20159, 13105, 15965, 19471, 15042):
        b.clear_stages(v)
    elif sid == 10371:
        v.give('输出降低', 1, .5, later=v.acted)
    elif sid == 20160:
        b.change(u, 2, ('atk', 'spa'))
        b.change(v, -1, ('spe',))
    elif sid == 22962:
        u.give('弹控', 5, later=v.acted)
        b.heal(u, u.maxhp//3)
    elif sid == 23462:
        b.change(u, 2, ('atk', 'acc'))
        b.change(u, 1, ('spe',))
        u.give('吸血', 5, .2, later=True)
    elif sid == 24314:
        if b.chance(.5):
            b.change(v, -1)
    elif sid in (20527, 20266):
        if c.first:
            v.give('技能无效', 1)
    elif sid in (14291, 19472, 30513, 15040):
        b.clear_stages(u, False)
    elif sid in (21741, 20618, 20592):
        u.give('必暴', 2, later=True)
    elif sid == 20006:
        u.give('充电', 1, later=True)
    elif sid in (12904, 10016):
        b.heal(u, c.damage//2)
    else:
        raise NotImplementedError(f'缺少技能效果 {u.name} / {sid} {c.move.name}')
