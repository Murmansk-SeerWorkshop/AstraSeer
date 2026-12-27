"""Read one stable desktop Session row or web battle-screen-v1 record."""
import re

from ..reader import roster


_SIDES = ('me', 'enemy')
_CONFIRMED = ('ocr', 'manual', 'field')


def _number(value, low, high):
    return type(value) is int and low <= value <= high


def _name(value):
    if isinstance(value, str):
        value = value.strip()
        if (re.fullmatch(r'[一-鿿A-Za-z0-9][一-鿿A-Za-z0-9·-]{0,31}(?<![·-])', value)
                and value not in ('未知', '遮挡', '未确认', '未识别')):
            return value


def _items(row, key):
    items = row.get(key)
    if isinstance(items, (list, tuple)):
        yield from (item for item in items if isinstance(item, dict))


def _banner_id(owner, name):
    # An exact title can still have two IDs on one pet (涂蝶 / 混色).
    ids = {move['id'] for move in roster().get(owner, {}).get('skills', ())
           if move['name'] == name}
    if len(ids) == 1:
        return ids.pop()


def parse_row(row):
    """Return visible readings only. Repeated popups and banners stay separate.

    Accept committed observations, not raw frame buffers. The caller supplies
    the row order and handles changes to the last Session row.
    """
    if not isinstance(row, dict) or row.get('schema') not in (None, 'battle-screen-v1'):
        return []
    turn, origin = row.get('turn'), row.get('source')
    if not _number(turn, 1, 999):
        return []
    manual = row.get('edited') is True or origin == 'manual'
    if row.get('usable') is False and not manual:
        return []
    reading = 'manual' if manual else 'field' if origin == 'field' else 'ocr'
    reliable = (origin in (None, 'live', 'image', 'video', *_CONFIRMED)
                and row.get('confidence', 'observed') == 'observed')
    result = []

    def add(side, kind, source, *, pending=False, **fields):
        if source not in (*_CONFIRMED, 'matched', 'candidate'):
            source = 'unverified'
        observed = reliable and source in _CONFIRMED and not pending
        event = dict(turn=turn, side=side, kind=kind, source=source,
                     confidence='observed' if observed else 'candidate', **fields)
        result.append(event)
        return event

    active = {}
    for side in _SIDES:
        pet = row.get(side)
        if not isinstance(pet, dict):
            pet = {}
        name = _name(pet.get('name'))
        if name:
            unit = add(side, 'active', pet.get('source', origin), name=name,
                       pending=pet.get('slot_pending') or pet.get('confidence') == 'candidate')
            active[side] = unit
            if _number(pet.get('slot'), 1, 6):
                unit['slot'] = pet['slot']
            if _number(pet.get('id'), 1, 99999):
                unit['pet_id'] = pet['id']

        # The left percentage is derived. On the right only the percentage
        # is visible, even when a separate estimate contains a unique HP.
        if side == 'me':
            hp, cap = pet.get('hp'), pet.get('max')
            if _number(cap, 1, 99999) and _number(hp, 0, cap):
                add(side, 'hp', reading, hp=hp, max_hp=cap)
        else:
            pct, digits = pet.get('pct'), pet.get('digits')
            if not pet.get('percent_conflict') and type(pct) in (float, int) and 0 <= pct <= 100:
                bar = add(side, 'hp', reading, pct=pct)
                if _number(digits, 0, 2):
                    bar['digits'] = digits

        # Web status is manually annotated. An icon similarity hint alone
        # cannot establish control, and unknown does not mean normal.
        condition, source = pet.get('condition'), pet.get('condition_source', origin)
        if side == 'me' and not condition:
            condition, source = row.get('status'), 'manual'
        if condition in ('controlled', 'normal', 'immune'):
            add(side, 'condition', source, condition=condition)

    # Session confirms digits independently of the title. An uncertain
    # title must not turn a slot reading into a named move or an action.
    for skill in _items(row, 'skills'):
        slot, pp, cap = skill.get('slot'), skill.get('pp'), skill.get('max_pp')
        if _number(slot, 1, 5) and _number(cap, 1, 99) and _number(pp, 0, cap):
            counter = add('me', 'pp', reading, slot=slot, pp=pp, max_pp=cap)
            name = _name(skill.get('name'))
            if (name and skill.get('source', origin) in _CONFIRMED
                    and skill.get('confidence') != 'candidate'):
                counter['name'] = name

    for banner in _items(row, 'skill_events'):
        side = banner.get('side')
        owner, name = _name(banner.get('owner')), _name(banner.get('name'))
        if side not in _SIDES or not owner or not name:
            continue
        unit = active.get(side)
        pending = (banner.get('owner_pending') or banner.get('confidence') == 'candidate'
                   or unit and (unit['name'] != owner or unit['confidence'] != 'observed'))
        uid = _banner_id(owner, name)
        event = add(side, 'skill', banner.get('source', origin), pending=pending or uid is None,
                    owner=owner, name=name)
        if event['confidence'] == 'observed':
            event['skill_id'] = uid

    for kind in ('damage', 'heal'):
        for popup in _items(row, kind + '_events'):
            side, amount, color = popup.get('side'), popup.get('amount'), popup.get('kind')
            # A visible red −0 is distinct from no popup.
            minimum = 0 if kind == 'damage' and color == 'red' else 1
            if side not in _SIDES or not _number(amount, minimum, 99999):
                continue
            if kind == 'damage' and color not in ('red', 'pink', 'true'):
                continue
            event = add(side, kind, popup.get('source', reading), amount=amount,
                        pending=popup.get('confidence') == 'candidate')
            if kind == 'damage':
                event['color'] = color
    return result
