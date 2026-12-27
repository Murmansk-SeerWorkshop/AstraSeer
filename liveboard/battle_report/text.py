"""Parse explicit, side-labelled battle reports, never inferred player choices."""
import re
import unicodedata
from functools import lru_cache

from ..reader import roster
from .hud import _banner_id


# SeerAPI 4c7b35c4, item/id/shards/0002.json. Names identify items only.
ITEMS = {300701: '全能恢复药剂', 300749: '修的神奇药水', 300750: '龙的振奋药水', 300751: '雷诺的急救包'}
_ITEM_IDS = {name: key for key, name in ITEMS.items()}
_ITEM_IDS.update({str(key): key for key in ITEMS})
_ITEM_IDS.update({'全能恢复': 300701, '修': 300749, '龙': 300750, '雷诺': 300751})
_SIDES = {'我方': 'me', '己方': 'me', '对方': 'enemy', '敌方': 'enemy'}
_OBSERVED = ('text', 'manual', 'ocr', 'live', 'video', 'image', 'field')
_STATES = {'受控': 'controlled', '被控': 'controlled', '被控制': 'controlled', '未受控': 'normal',
           '解除控制': 'normal', '免控': 'immune', '免疫控制': 'immune'}
_COLORS = {'红': 'red', '粉': 'pink', '白': 'true', '真实': 'true', '真': 'true'}
_TURN = re.compile(r'(?:第?([0-9]{1,3})回合|回合:?([0-9]{1,3}))')
_SIDE = re.compile(r'(我方|己方|对方|敌方):?')
_TARGET = re.compile(r'对(我方|己方|对方|敌方)造成了?(.+)')
_SEPARATOR = re.compile(r'[\n\r;。!]|,(?!\s*[0-9])|[,·|]\s*(?=我方|己方|对方|敌方|第|[0-9]{1,3}回合)')
_NAME = re.compile(r'(?=.*[一-鿿])[一-鿿A-Za-z0-9][一-鿿A-Za-z0-9·-]{0,20}(?<![·-])')
_REJECT = re.compile(r'未知|不明|遮挡|未确认|未识别|无法|不能|未能|没有|未使用|未释放|失败|'
                     r'尝试|准备|建议|预计|选择|触发|魂印|取消|不会|未命中|无效|未生效|打断|吗|[?□…]')
_ACTION = re.compile(r'(.{0,22}?)(使用|使出|释放|施放|发动|出招|用药|服用)了?:?(.*)')
_DAMAGE = r'(红|粉|白|真实|真)色?(?:伤害|伤|字)'
_AMOUNT = r'-?([0-9]{1,5})点?'


@lru_cache(maxsize=1)
def _skill_names():
    return {s['name'] for pet in roster().values() for s in pet['skills']}


def _known(event):
    """Only annotate exact IDs, without correcting or completing visible text."""
    name = event.get('name')
    if event['kind'] == 'switch':
        if name not in roster():
            return False
        event['pet_id'] = roster()[name]['id']
    if event['kind'] == 'skill' and 'owner' in event:
        uid = _banner_id(event['owner'], name)
        if uid is None:
            return False
        event['skill_id'] = uid
        return True
    if event['kind'] in ('skill', 'pp') and name:
        return name in _skill_names()
    return True


def _label(word):
    for left, right in ('「」', '【】', '《》', '“”', '[]', '""', '『』'):
        if word.startswith(left) and word.endswith(right):
            return word[1:-1]
    return word


def _pp(body):
    hit = re.fullmatch(r'(.{1,24}?)(?:PP|次数):?([0-9]{1,2})(?:/([0-9]{1,2}))?', body, re.I)
    if not hit:
        return
    name = _label(hit[1].rstrip(':'))
    result = dict(kind='pp', pp=int(hit[2]))
    if hit[3]:
        if not int(hit[3]) or result['pp'] > int(hit[3]):
            return
        result['max_pp'] = int(hit[3])
    slot = re.fullmatch(r'(?:技能槽?|槽位?|第)([1-5])(?:格|槽|技能)?', name)
    if slot:
        return dict(result, slot=int(slot[1]))
    if _NAME.fullmatch(name) and not re.search('技能|槽|使用|释放|恢复|减少|扣除|剩余', name):
        return dict(result, name=name)


def _action(body):
    switch = re.fullmatch(r'(?:换上|换入|切换(?:精灵)?[至为到]?|派出|换人)了?:?(.*)', body)
    if switch:
        name = _label(switch[1])
        if _NAME.fullmatch(name):
            return dict(kind='switch', name=name)
        return
    hit = _ACTION.fullmatch(body)
    if not hit:
        return
    owner = _label(hit[1].removeprefix('的'))
    if owner and (not _NAME.fullmatch(owner)
                  or re.search('未|没|将|欲|想|若|能|可|请|打算|禁止|拒绝|需要|不$', owner)):
        return
    name = _label(re.sub(r'^(?:技能|药剂|道具):?', '', hit[3]))
    item_id = _ITEM_IDS.get(name)
    combined = re.fullmatch(r'(.+?)(?:\(([0-9]{6})\)|([0-9]{6}))', name)
    if combined:
        item_id = _ITEM_IDS.get(combined[1])
        if item_id != int(combined[2] or combined[3]):
            return
    if item_id and hit[2] in ('使用', '用药', '服用') and not hit[3].startswith('技能'):
        if owner and owner not in roster():
            return
        return dict(kind='item', name=ITEMS[item_id], item_id=item_id)
    if (hit[2] in ('用药', '服用') or hit[3].startswith(('药剂', '道具')) or not _NAME.fullmatch(name)
            or re.search('药|急救|回合|使用|释放|受到|伤害|造成|效果|体力|恢复|道具|技能|PP', name)):
        return
    event = dict(kind='skill', name=name)
    if owner:
        event['owner'] = owner
    return event


def _event(body):
    if not body or _REJECT.search(body) or _SIDE.search(body):
        return
    state = _STATES.get(body.removeprefix('状态').removeprefix(':'))
    if state:
        return dict(kind='condition', condition=state)
    # Damage belongs to the recipient. A bare HP delta has no colour.
    value = re.sub(r'^(?:受到|承受)了?', '', body)
    hit = re.fullmatch(_DAMAGE + ':?' + _AMOUNT, value)
    if hit:
        return dict(kind='damage', color=_COLORS[hit[1]], amount=int(hit[2]))
    hit = re.fullmatch(_AMOUNT + _DAMAGE, value)
    if hit:
        return dict(kind='damage', color=_COLORS[hit[2]], amount=int(hit[1]))
    heal = re.fullmatch(r'(?:绿字|回复|回血|恢复体力):?\+?([0-9]{1,5})(?:点?体力)?', body)
    if heal:
        return dict(kind='heal', amount=int(heal[1]))
    return _pp(body) or _action(body)


def parse_report(text, *, turn=None, source='text'):
    """Return observations in reading order. Only a turn header carries over.

    Each clause needs a side. A damaged turn header invalidates the previous
    turn, including a caller-supplied default. No raw report is retained.
    """
    if not isinstance(text, str) or not isinstance(source, str):
        return []
    result = []
    text = unicodedata.normalize('NFKC', text).replace('−', '-')
    for part in _SEPARATOR.split(text):
        part = re.sub(r'\s+', '', part)
        if not part:
            continue
        uncertain = re.search(r'疑似|可能|推测|待核|待确认', part)
        side = _SIDE.search(part)
        prefix = part[:side.start()] if side else part
        if '回合' in prefix or prefix.lstrip('【[').startswith('第'):
            # A doubtful heading cannot supply a turn to subsequent lines.
            header = _TURN.fullmatch(_label(prefix.rstrip(':')))
            turn = int(header[1] or header[2]) if header else None
        elif prefix and not re.fullmatch(r'(疑似|可能|推测):?', prefix):
            continue
        if not side or type(turn) is not int or not 1 <= turn <= 999 or len(part) > 120:
            continue
        label = side[1]
        body = re.sub(r'^(疑似|可能|推测):?|\((?:精灵)?待核\)$', '', part[side.end():])
        target = _TARGET.fullmatch(body)
        if target:
            label, body = target.groups()
        event = _event(body)
        if event and (not target or event['kind'] == 'damage'):
            if event.get('amount') == 0 and event.get('color') != 'red':
                continue
            observed = not uncertain and source in _OBSERVED and _known(event)
            result.append(dict(event, turn=turn, side=_SIDES[label], source=source,
                               confidence='observed' if observed else 'candidate'))
    return result
