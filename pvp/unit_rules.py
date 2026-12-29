"""Owner-specific panel, body and resource rules. No battle or hook imports."""
from .catalog import scaled


def base_panel(uid, panel):
    if uid == 4661:
        return dict.fromkeys(panel, sum(panel.values())//2)
    return panel


def body_roles(uid, slot):
    if uid == 4950:
        return ('钺', '御') if slot == 0 else ('御', '钺')
    return '', None


def spend_pp(u, mid, cost):
    if u.uid == 4661:
        return u.skills[mid].pp - u.pp[mid]
    if u.rules_version >= 11 and u.value('保留首气') and u.pp[mid]:
        return max(1, u.pp[mid]-cost)
    return max(0, u.pp[mid]-cost)


def stat(u, key, ignore_boost, map_stage=None):
    if (u.rules_version>=11 and key in ('atk','spa')
            and (u.value('双攻归零') or u.value('诫罚双攻归零'))):
        return 0
    if u.uid == 4510 and key in ('def', 'spd'):
        return min(u.stat(k, ignore_boost=ignore_boost, map_stage=map_stage) for k in ('atk', 'spa'))
    n = u.value('同步能力'+key) or u.base[key]
    if (key == 'atk' and u.lead == '钺') or (key == 'spe' and u.lead == '御'):
        n += 100
    stage = u.stage(key)
    if map_stage is not None:
        stage = map_stage(stage)
    if ignore_boost or u.value('强化失效') or (u.rules_version >= 11 and key == 'spe' and u.temp['星烁失速']):
        stage = min(0, stage)
    return scaled(n, stage) + (u.temp['法天借防'] if u.rules_version >= 11 and key == 'atk' else 0)


def stage(u, key):
    n = u.stages[key]
    if u.memory['逆命之威'] and n < 0:
        n = max(-n, u.memory['逆命之威'])
    if key == 'acc' and u.rival and u.rival.uid == 4676:
        n = max(-6, n-u.memory['蚩庸之锁'])
    if u.soul == 2150 and u.rival and u.memory['弥沦之镜']:
        other = u.rival.stages[key]
        if n < other:
            n = max(other, u.memory['弥沦之镜'])
    return n
