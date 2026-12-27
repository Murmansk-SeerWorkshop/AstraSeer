"""Validated lookup for the 24 peak loadouts. Keep effect IDs and soul EIDs separate."""
import hashlib
import json

from .catalog import DEFAULT, ORIGINAL, STAGES, data
from .terms import combat, references, trigger_tag


# Alternative moves are not popularity labels. Some came from noisy banner candidates.
ALTERNATIVES = {4950: (*range(38554, 38566), 38569), 3788: (21741,), 4354: (27922,)}
GROUPS = (DEFAULT, ORIGINAL, ALTERNATIVES)


def stage_change(vector):
    """Six entries in SeerAPI stage order. Apply one change to all selected stats."""
    if (len(vector) != len(STAGES) or any(type(x) is not int or abs(x) > 6 for x in vector)
            or len(set(vector) - {0}) != 1):
        raise ValueError(f'不支持的能力等级变化 {vector}')
    keys = tuple(key for key, n in zip(STAGES, vector) if n)
    return next(n for n in vector if n), keys


def _compile(rows):
    result = {}
    for uid, loadout in (item for group in GROUPS for item in group.items()):
        if not set(loadout) <= {m['id'] for m in data()[uid]['skills']}:
            raise ValueError(f'精灵 {uid} 配招不属于其学习列表')
        for sid in loadout:
            if sid in result:
                continue
            key = str(sid)
            if key in rows['conflicts'] or key in rows['hidden'] or not rows['skills'].get(key):
                raise ValueError(f'配招 {sid} 的来源、隐藏效果或普通效果需要复核')
            clauses = result[sid] = {}
            for eid, args in rows['skills'][key]:
                if (type(eid) is not int or eid in clauses or not isinstance(args, list)
                        or any(type(n) is not int for n in args)):
                    raise ValueError(f'配招 {sid} 的效果 {eid} 重复或参数格式有误')
                if trigger_tag(eid) not in ('iconHit', 'iconInherent', 'iconComp', 'unmarked'):
                    raise ValueError(f'配招 {sid} 的效果 {eid} 触发类型未核对')
                clauses[eid] = tuple(args)
    return result


def _souls(rows):
    result = {}
    for uid, profile in data().items():
        for soul in profile['souls']:
            sid = soul['id']
            row = rows['souls'].get(str(sid))
            if (sid in result or not isinstance(row, list) or len(row) != 2
                    or type(row[0]) is not int or row[0] != soul['effect_id']
                    or not isinstance(row[1], list) or any(type(n) is not int for n in row[1])):
                raise ValueError(f'精灵 {uid} 的魂印 {sid} 与 SeerAPI EID 不一致')
            result[sid] = (uid, row[0], tuple(row[1]))
    return result


def signatures(moves, souls):
    """Pin order, values, labels, panels and ownership together, including empty clauses."""
    table = combat()
    def digest(value):
        raw = json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=True)
        return hashlib.sha256(raw.encode('utf8')).hexdigest()
    return {
        '技能': digest([GROUPS, table['statuses'], {
            sid: [table['skills'][str(sid)], [(eid, args, trigger_tag(eid)) for eid, args in clauses.items()]]
            for sid, clauses in moves.items()}]),
        '魂印': digest(souls),
    }


_MOVES = _compile(references())
SOULS = _souls(references())
REVIEWED = {
    '技能': 'fd416a42481eaf866c03cdffda2b031c18fc01084595269a7af3a7c38fd0c6fb',
    '魂印': '1f648454713d01491c89620c3ba151328aa0033d0acbf41d04da3c21f0960b2c',
}


def verify(moves, souls):
    for section, digest in signatures(moves, souls).items():
        if digest != REVIEWED[section]:
            raise ValueError(f'巅峰{section}数据与已核对版本不符，需复核后更新签名 {digest}')


verify(_MOVES, SOULS)


def with_effect(eid):
    return frozenset(sid for sid, holds in _MOVES.items() if eid in holds)


def is_reviewed(sid):
    return sid in _MOVES


def coverage():
    default = {sid for ids in DEFAULT.values() for sid in ids}
    effects = [a for sid in default for a in _MOVES[sid].values()]
    numeric = sum(a not in ((1, 0), (0, 0)) for _, _, a in SOULS.values())
    return (f'默认配招 {len(DEFAULT)} 只 / {len(default)} 招，{len(effects)} 条效果'
            f'（有参 {sum(map(bool, effects))}，无参 {effects.count(())}）。'
            f'含旧配招及备选共 {len(_MOVES)} 招。\n'
            f'魂印 {len(SOULS)} 个已核对 EID，{numeric} 个读取数值。'
            '触发与结算由本地脚本实现，覆盖数不代表实战准确率。')


def params(sid: int, eid: int) -> tuple[int, ...]:
    """An empty tuple is meaningful for a no-argument effect. Missing clauses fail."""
    if type(sid) is not int or type(eid) is not int or eid not in _MOVES.get(sid, ()):
        raise ValueError(f'配招 {sid} 没有效果 {eid}，需核对技能版本')
    return _MOVES[sid][eid]
