"""Stable live observations and a picture-free battle log for the desktop app."""
from copy import deepcopy
from datetime import datetime, timezone
from difflib import SequenceMatcher
from .reader import distinctive_banner, plain_name, read_banner, roster, spelling
from .health import DamageWindow, Estimates, bar_change, drop_between, _valid_loss


STATES = {'unknown':'未确认', 'normal':'未受控', 'controlled':'受控', 'immune':'免控'}


def readiness(row):
    """Report field availability, not a claim of accuracy or full battle state."""
    if not row:
        return False, False, False
    names = all(row[s].get('slot') and row[s].get('source') in ('ocr','manual')
                for s in ('me','enemy'))
    bars = all(row['me'].get(key) is not None for key in ('hp','max')) and row['enemy'].get('pct') is not None
    slots = {sk['slot'] for sk in row['skills'] if type(sk.get('pp')) is int
             and type(sk.get('max_pp')) is int and 0 <= sk['pp'] <= sk['max_pp'] <= 99 and sk['max_pp']}
    return names, bars, slots == {1,2,3,4,5}


def _key(name):
    return spelling(plain_name(name)) if name else ''


def _correction_key(pet):
    if pet.get('source') == 'matched' and pet.get('raw_name'):
        return pet['raw_name']
    return pet.get('original_name', pet.get('name'))


def _near(a, b):
    """One uncertain glyph. Never equate two verified names this way."""
    if max(len(a),len(b)) < 4 or abs(len(a)-len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x,y in zip(a,b)) == 1
    if len(a) < len(b):
        a, b = b, a
    return any(a[:i]+a[i+1:] == b for i in range(len(a)))


def _compatible(a, b):
    """A different known cap vetoes a fuzzy match. A shared cap never proves one."""
    return not (a.get('max') and b.get('max') and a['max'] != b['max'])


def _same_bar_correction(old, new):
    """Extra tolerance only when a clean name immediately follows a weak one."""
    if (new.get('source') != 'ocr' or not new.get('max') or new.get('hp') is None
            or old.get('max') != new['max'] or old.get('hp') != new['hp']):
        return False
    a, b = _key(old['name']), _key(new['name'])
    if min(len(a),len(b)) < 3 or a in b or b in a:
        return False  # 雷伊 and 圣霆雷伊 can both be present.
    shared = sum(m.size for m in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks())
    return shared >= 2 and max(len(a),len(b)) - shared <= 2


def _events(before, now, *, with_health=True):
    """Short, separate observations for the rail. Keep raw numbers in the log."""
    out = {}
    for side in ('me','enemy'):
        pet = now[side]
        old = before[side] if before else {}
        name = pet.get('name')
        if not pet.get('slot'):
            out[side] = ''
        elif not old.get('name') or old.get('name') != name:
            out[side] = ('换上 ' if old.get('name') else '出战 ') + name
        elif pet.get('pct') == 0:
            out[side] = name + ' · KO'
        elif (with_health and old.get('pct') is not None and pet.get('pct') is not None
              and old['pct'] != pet['pct']):
            out[side] = name + (' · 受伤' if old['pct'] > pet['pct'] else ' · 回复')
        else:
            out[side] = ''
        flag = pet.get('condition')
        if flag and (flag != old.get('condition') or old.get('name') != name or before['turn'] != now['turn']):
            out[side] = ' · '.join(filter(None, (out[side], STATES[flag])))
    return out


def _core(row):
    me, enemy = row['me'], row['enemy']
    # Identity is read from the displayed name only, independent of artwork.
    return (row['turn'], me.get('name'), me.get('source') in ('ocr','manual'),
            me.get('hp'), me.get('max'), me.get('pct'),
            enemy.get('name'), enemy.get('source') in ('ocr','manual'),
            enemy.get('pct'), enemy.get('digits'), row.get('raw_status',row.get('status')))


def _skills(row):
    return {s['slot']: (s.get('name'), (s.get('pp'), s.get('max_pp'))) for s in row['skills']}


def _confirm_skills(row, previous, confirmed):
    """Confirm names and PP independently. Never copy old or maximum PP into a new observation."""
    changed = False
    for skill in row['skills']:
        slot = skill['slot']
        old_name, old_pp = confirmed.get(slot, (None, (None, None)))
        prev_name, prev_pp = previous.get(slot, (None, (None, None)))
        name, pp = skill.get('name'), (skill.get('pp'), skill.get('max_pp'))
        if name != old_name:
            if name == prev_name:
                changed = True
            else:
                skill.update(name=None, power=None, priority=None, kind=None, source='missing')
        if pp != old_pp:
            if pp == prev_pp:
                changed = True
            else:
                skill.update(pp=None, max_pp=None)
    return changed


def _summary(before, now):
    events = []
    for banner in now.get('skill_events',()):
        side = '我方' if banner['side'] == 'me' else '对方'
        note = '（待核）' if banner['source'] == 'matched' else ''
        if banner.get('owner_pending'):
            note = '（精灵待核）'
        events.append(side + '释放' + banner['name'] + note)
    if before is None:
        return ' · '.join(['首次记录', *events])
    for side, label in [('me', '我方'), ('enemy', '对方')]:
        a, b = before[side], now[side]
        if not (a.get('name') and b.get('slot')):
            continue
        if a['name'] != b['name']:
            events.append(label + '换上' + b['name'])
            continue
        key = 'hp' if side == 'me' else 'pct'
        if a.get(key) is None or b.get(key) is None or a[key] == b[key]:
            continue
        if side == 'me' and a.get('max') == b.get('max'):
            events.append(f"我方体力 {b[key] - a[key]:+g}")
        if side == 'enemy':
            events.append(f"对方体力 {b[key] - a[key]:+g} 个百分点")
    if not events:
        return '进入下一回合' if now['turn'] > before['turn'] else '更新读数'
    return ' · '.join(events)


def _popup_keys(items, *, healing=False):
    """Number identical lines independently, ignoring their order on screen."""
    counts = {}
    if not isinstance(items,(list,tuple)):
        return
    for item in items:
        if not isinstance(item, dict):
            continue
        side, amount = item.get('side'), item.get('amount')
        kind = None if healing else item.get('kind')
        if (side not in ('me','enemy') or not healing and kind not in ('red','pink','true')
                or type(amount) is not int or amount <= 0):
            continue
        key = (side,kind,amount)
        counts[key] = counts.get(key,0) + 1
        yield (*key, counts[key])


def _visible_events(data):
    """Keys follow the displayed text, even if the active pet or turn changes."""
    for side,kind,amount,n in _popup_keys(data.get('popups')):
        yield (side,'damage_events',kind,amount,n), dict(side=side,kind=kind,amount=amount)
    for side,_,amount,n in _popup_keys(data.get('heals'),healing=True):
        yield (side,'heal_events',amount,n), dict(side=side,amount=amount)
    banners = data.get('banners',())
    if not isinstance(banners,(list,tuple)):
        banners = ()
    selected = {}
    for item in banners:
        if not isinstance(item,dict):
            continue
        side = item.get('side')
        if (side not in ('me','enemy') or item.get('source') not in ('ocr','matched')
                or not all(isinstance(item.get(k),str) and item[k].strip()
                           for k in ('name','raw_name','owner'))):
            continue
        # A single side has only one banner region. Reject conflicting titles.
        selected[side] = item if side not in selected else None
    # A saved correction can supply the actor when the nameplate OCR could not.
    raw = data.get('raw',{}).get('banners',{})
    for side,texts in raw.items():
        if side in ('me','enemy') and data.get(side,{}).get('source') == 'manual':
            selected[side] = read_banner(side,texts,data[side]['name'])
    for side,item in selected.items():
        if item:
            event = {k:item[k] for k in ('side','name','raw_name','source','owner')}
            if (data.get(side,{}).get('source') == 'matched'
                    and distinctive_banner(event,raw.get(side,()))):
                event['owner_pending'] = True
            yield (side,'skill_events',item['name']), event


class _HudEvents:
    """Confirm banners and colored numbers independently from counters and HP."""
    def __init__(self):
        self.pending = {}
        self.held = set()
        self.absent = set()
        self.ready = []
        self.reported = {}
        self.carry = {}

    def interrupt(self):
        # Pausing or losing the HUD is not proof an overlay has disappeared.
        self.held.update(self.pending)
        self.pending.clear()
        self.absent.clear()
        self.ready.clear()

    def tap(self, data, source):
        visible = dict(_visible_events(data))
        self.carry = {}
        for field in ('popups','damage_events','heals','heal_events','banners','skill_events'):
            data.pop(field, None)
        if not (visible or self.pending or self.held or self.ready):
            return
        if source == 'manual':
            self.interrupt()
            return
        owners = {}
        for side in ('me','enemy'):
            pet = data[side]
            trusted = pet.get('name') and pet.get('source') in (None,'ocr','manual')
            owner = (data['turn'], pet.get('name'))
            owners[side,'damage_events'] = owner if trusted else None
            owners[side,'heal_events'] = owner if trusted else None
            # A distinctive, repeatedly legible banner can be shown with an
            # uncertain actor. Never promote its nameplate, damage or HP.
            known = pet.get('source') == 'matched' and pet.get('id')
            owners[side,'skill_events'] = owner if trusted or known else None

        # A one-frame dropout is common during animation. Re-arm only after
        # two clear frames without that occurrence, even across turns.
        self.held.update(k for k,(owner,_) in self.pending.items() if owners[k[:2]] != owner)
        # Multiple readable lines also set damage_ambiguous, for HP fitting only.
        enemy_damage = ('enemy','damage_events')
        obscured = data.get('damage_ambiguous') and not any(k[:2] == enemy_damage for k in visible)
        # A visible strip with unreadable text is not evidence that it ended.
        unreadable = set(data.get('raw',{}).get('banners',{}))
        unreadable.difference_update(k[0] for k in visible if k[1] == 'skill_events')
        absent = {k for k in self.held if k not in visible and owners[k[:2]]
                  and not (k[1] == 'skill_events' and k[0] in unreadable)
                  and not (obscured and k[:2] == enemy_damage)}
        self.held.difference_update(absent & self.absent)
        self.absent = absent & self.held
        # A number can remain visible into the next turn before its bar
        # catches up. Only an actually recorded, still visible popup counts.
        for key,(turn,name) in list(self.reported.items()):
            side,field = key[:2]
            if key not in self.held:
                del self.reported[key]
            elif key in visible and owners[side,field] == (turn+1,name):
                group = (side,'gain' if field == 'heal_events' else 'loss')
                self.carry[group] = self.carry.get(group,0) + visible[key]['amount']
        self.ready = [(k,o,e) for k,o,e in self.ready if owners[k[:2]] == o]
        pending = {}
        for key,event in visible.items():
            owner = owners[key[:2]]
            uncertain = data[key[0]].get('source') == 'matched' and not event.get('owner_pending')
            if not owner or uncertain or event.get('owner',owner[1]) != owner[1]:
                self.held.add(key)
            if key in self.held:
                continue
            if key not in self.pending and source != 'image':
                pending[key] = owner,event
                continue
            if key in self.pending:
                # Retain uncertainty from either frame, but never guess both
                # the actor and the skill for a single event.
                first = self.pending[key][1]
                if ((event.get('owner_pending') or first.get('owner_pending'))
                        and 'matched' in (first.get('source'),event.get('source'))):
                    continue
                if first.get('owner_pending') or first.get('source') == 'matched':
                    event = first
            self.ready.append((key,owner,event))
            self.held.add(key)
        self.pending = pending

    def write(self, row, pending=False):
        # HP or PP can settle later than a banner or popup. Write once to the
        # matching observation, without copying into future observations.
        if not self.ready or not row:
            return False
        updated, waiting = False, []
        for key, owner, event in self.ready:
            pet = row[key[0]]
            trusted = pet.get('source') in (None,'ocr','manual')
            flagged = event.get('owner_pending') and pet.get('source') == 'matched'
            if (pet.get('slot') and (trusted or flagged) and owner == (row['turn'],pet.get('name'))):
                row.setdefault(key[1],[]).append(event)
                if 'amount' in event:
                    self.reported[key] = owner
                updated = True
            elif pending:
                waiting.append((key,owner,event))
        self.ready = waiting
        return updated


class Session:
    def __init__(self):
        self.clear()

    @property
    def last(self):
        return self.rows[-1] if self.rows else None

    def clear(self):
        self.rows = []
        self._carried = {}
        self.teams = {'me': {}, 'enemy': {}}
        self.slots = {side: [None]*6 for side in self.teams}
        self.estimates = Estimates()
        self.damage = DamageWindow()
        self._hud = _HudEvents()
        self.names = {}
        self._pending_pics = {}
        self._before_match = {}
        self.interrupt()

    def interrupt(self):
        self._previous = None
        self.damage.reset()
        self._hud.interrupt()

    def _update_last(self, pending=False):
        if not self._hud.write(self.last,pending):
            return False
        self._describe(len(self.rows)-1)
        return True

    def _before(self, index):
        row = self.rows[index]
        before = self.rows[index-1].copy() if index else None
        # Compare names across an OCR gap, never HP or status.
        if before:
            for side in self.teams:
                if row[side].get('slot') and not before[side].get('slot'):
                    last = next((self.rows[i][side]['name'] for i in range(index-2,-1,-1)
                                 if self.rows[i][side].get('slot')),None)
                    before[side] = {'name': last}
        return before

    def _describe(self, index):
        row, before = self.rows[index], self._before(index)
        row.update(summary=_summary(before, row), events=_events(before, row))

    def turns(self):
        """Collect the rail by turn without changing the original exported observations."""
        turns = {}
        for i,row in enumerate(self.rows):
            turn = row['turn']
            if turn not in turns:
                turns[turn] = dict(actions={'me':[], 'enemy':[]}, skills=[], damage=[], heals=[],
                                   changes={'me':[], 'enemy':[]})
            log = turns[turn]
            before = self._before(i)
            for side,value in _events(before,row,with_health=False).items():
                if value and value not in log['actions'][side]:
                    log['actions'][side].append(value)
                change = bar_change(before,row,side)
                if change:
                    carried = self._carried.get(i,{}).get((side,change[0]))
                    if not carried or change[1] not in (None,carried):
                        log['changes'][side].append(change)
            log['skills'].extend(row.get('skill_events',()))
            log['damage'].extend(row.get('damage_events',()))
            log['heals'].extend(row.get('heal_events',()))
        return turns

    def _apply_name(self, side, pet):
        key = _correction_key(pet)
        name = self.names.get((side, key)) or self.names.get((side, pet.get('name')))
        if name:
            ref = roster().get(name, {})
            pet.update(original_name=key, name=name, id=ref.get('id'),
                       element=ref.get('element'), source='manual')

    def _resolve(self, side, pet):
        self._apply_name(side, pet)
        if side == 'enemy' and pet.get('source') == 'unverified':
            # The opponent only exposes a percentage. A similar name among
            # the pets already seen cannot rule out a different, unseen pet.
            return
        name = pet.get('name')
        k = _key(name)
        if not k:
            return
        uid = pet.get('id')
        known = [p for p in self.slots[side] if p]
        same = [p for p in known if uid and p.get('id') == uid]
        if not same:
            same = [p for p in known if _key(p['name']) == k and
                    not (uid and p.get('id') and uid != p['id'])]
        if not same and pet.get('source') in ('unverified','matched'):
            same = [p for p in known if _compatible(p, pet) and _near(k,_key(p['name'])) and
                    not (uid and p.get('id') and uid != p['id'])]
        if len(same) == 1:
            prior = same[0]
            if name != prior['name'] and not (uid and not prior.get('id')):
                pet.update(original_name=name, name=prior['name'], id=prior.get('id'),
                           element=prior.get('element'), source='matched')

    def _rename(self, side, old, new, ref, source, alias=None):
        """Keep the first occupied position. A merge frees just the duplicate."""
        slots, photos = self.slots[side], self.teams[side]
        # Correcting an OCR guess must not rename verified occurrences of
        # the guessed pet. Restore its last independent observation if split.
        kept = None
        if alias and old != new:
            kept = next((r[side] for r in reversed(self.rows) if r[side].get('slot') and r[side].get('name') == old
                         and _correction_key(r[side]) != alias), None)
        groups = [i for i,p in enumerate(slots) if p and
                  (p['name'] == new or (not kept and p['name'] == old))]
        if not groups and None not in slots:
            return False
        index = min(groups) if groups else slots.index(None)
        for i in groups:
            slots[i] = None
        pic = photos.pop(old,None)
        prior = self._before_match.pop((side,old),None)
        if kept:
            slots[kept['slot']-1] = kept
            photos[old] = prior
        if pic is not None or new not in photos:
            photos[new] = pic
        for i,row in enumerate(self.rows):
            p = row[side]
            if p.get('name') == old and (not alias or _correction_key(p) == alias):
                p.setdefault('original_name',alias or old)
                if source == 'manual':
                    self.names[side,alias or p['original_name']] = new
                p.update(name=new, id=ref.get('id'), element=ref.get('element'), source=source)
                if old == new and source == 'manual':
                    for event in row.get('skill_events',()):
                        if event['side'] == side:
                            event.pop('owner_pending',None)
                elif old != new and row.get('skill_events'):
                    # The banner was matched against the old owner's skill list.
                    # A name correction does not establish what the new pet used.
                    row['skill_events'] = [e for e in row['skill_events'] if e['side'] != side]
                    if not row['skill_events']:
                        row.pop('skill_events')
            if p.get('name') == new:
                p.pop('slot_pending', None)
                p['slot'] = index + 1
                slots[index] = p
            if side == 'enemy':
                # A correction can join two readings or separate them.
                # Preserve existing losses only on still-valid transitions.
                drop = drop_between(self.rows[i-1] if i else None, row)
                if drop is None:
                    row.pop('enemy_drop', None)
                else:
                    row.setdefault('enemy_drop', drop)
            self._describe(i)
        if side == 'enemy':
            self.estimates.rebuild(self.rows)
        return True

    def _doubtful_new_member(self, pet):
        # A cached frame can repeat broken OCR indefinitely. Permit clear
        # out-of-book names, but keep fragments available for manual review.
        key = _key(pet['name'])
        level = spelling(pet.get('raw_name') or '').startswith('lv100')
        if len(key) < (2 if level else 4) or any(c.isascii() for c in key):
            return True
        # The latest frame may have lost its bar. Use earlier caps only to
        # flag a collision, never to fill a missing value or assign identity.
        cap = pet.get('max')
        return not cap or any(r['me'].get('slot') and r['me'].get('max') == cap
                              for r in reversed(self.rows))

    def _place(self, side, pet, pic):
        slots = self.slots[side]
        name = pet.get('name')
        pet['slot'] = None
        if not name:
            return
        if name not in self.teams[side] and pet.get('id') and pet.get('source') in ('ocr','manual','matched'):
            possible = [p for p in slots if p and not p.get('id') and p.get('source') in ('unverified','matched')
                        and _compatible(p, pet)
                        and (_key(name) == _key(p['name']) or _near(_key(name),_key(p['name']))
                             or (side == 'me' and p is self.last[side] and _same_bar_correction(p, pet)))]
            if len(possible) == 1:
                self._rename(side,possible[0]['name'],name,pet,'matched')
        pos = next((i for i,p in enumerate(slots) if p and p['name'] == name), None)
        if pos is None:
            if pet.get('source') == 'unverified' and (side == 'enemy' or self._doubtful_new_member(pet)):
                pet['slot_pending'] = True
                return
            if None not in slots:
                return
            pos = slots.index(None)
        pet['slot'] = pos + 1
        if pet.get('source') == 'matched':
            self._before_match.setdefault((side,name),self.teams[side].get(name))
        else:
            self._before_match.pop((side,name),None)
        if pic is not None or name not in self.teams[side]:
            self.teams[side][name] = pic
        slots[pos] = pet

    def correct(self, side, name, index=None):
        """Apply a name correction only to matching readings on this side of this game."""
        if not self.last or not name:
            return
        current = self.last[side] if index is None else self.slots[side][index]
        if not current or not current.get('name'):
            return
        # Typed names follow the same spelling rules as OCR. Never fuzzy
        # match a deliberate correction to a different pet.
        spelling_key = _key(name)
        if spelling_key and name not in roster():
            name = next((n for n in (*roster(), *self.teams[side]) if _key(n) == spelling_key), name)
        old = current['name']
        pending = current.get('slot_pending')
        key = _correction_key(current)
        alias = key if key != old and current.get('source') in ('matched','manual') else None
        if not self._rename(side,old,name,roster().get(name,{}),'manual',alias):
            return False
        self.names[side,alias or old] = name
        if pending and current.get('slot') and side in self._pending_pics:
            self.teams[side][name] = self._pending_pics.pop(side)
        self.interrupt()
        return True

    @staticmethod
    def _mark(row, side, value):
        pet = row[side]
        if value == 'unknown':
            pet.pop('condition',None)
            pet.pop('condition_source',None)
            if side == 'me':
                row['status'] = row.pop('raw_status',row.get('status','unknown'))
            return
        pet.update(condition=value,condition_source='manual')
        if side == 'me':
            row.setdefault('raw_status',row.get('status','unknown'))
            row['status'] = value

    def mark_state(self, side, value):
        if not self.last or side not in self.teams or value not in STATES:
            return False
        pet = self.last[side]
        if not pet.get('slot') or pet.get('pct') == 0:
            return False
        self._mark(self.last,side,value)
        self._describe(len(self.rows)-1)
        return True

    def set_loss(self, row, value):
        """Replace or discard one observed net loss, retaining both HUD readings."""
        if (not any(r is row for r in self.rows) or 'enemy_drop' not in row
                or value is not None and not _valid_loss(value)):
            return False
        self.interrupt()
        drop = row['enemy_drop']
        drop.update(loss=value,source='manual' if value else None,state='pending')
        self.estimates.rebuild(self.rows)
        return drop['state'] != 'conflict'

    def push(self, data, pics, source='live'):
        turn = data.get('turn') if data else None
        if type(turn) is not int or not 1 <= turn <= 999 or (source != 'manual' and not data.get('usable')):
            self.interrupt()
            self._hud.held.update(k for k,_ in _visible_events(data or {}))
            return 'invalid'

        data = deepcopy(data)
        for side in self.teams:
            self._resolve(side,data[side])
        core, skills = _core(data), _skills(data)
        live = source not in ('image', 'manual')
        self.damage.tap(data,self.last,live)
        self._hud.tap(data,source)
        previous = self._previous
        self._previous = (core, skills) if live else None
        if live and (previous is None or previous[0] != core):
            return 'updated' if self._update_last(pending=True) else 'pending'
        if self.last and turn < self.last['turn']:
            self.interrupt()
            return 'restart'

        # Keep only the current portrait of each pet. A visual change can occur
        # without an OCR change, so refresh even on duplicate observations.
        same_core = self.last is not None and core == _core(self.last)
        updated = False
        if same_core:
            for side,pic in zip(('me','enemy'),pics):
                name = data[side].get('name')
                if self.last[side].get('slot_pending') and pic is not None:
                    self._pending_pics[side] = pic
                if name in self.teams[side] and pic is not None:
                    self.teams[side][name] = pic
            if self.damage.associate(self.last, False):
                self.estimates.rebuild(self.rows)
                updated = True  # PP can also finish confirming on this frame.
        confirmed = _skills(self.last) if same_core else {}
        if same_core and skills == confirmed:
            if self._update_last() or updated:
                return 'updated'
            return 'pending' if self._hud.pending else 'same'
        row = data
        if live:
            changed = _confirm_skills(row, previous[1], confirmed)
            if same_core and not changed:
                return 'updated' if self._update_last() or updated else 'pending'
        for side,pic in zip(('me','enemy'),pics):
            self._place(side,row[side],pic)
            if self.last and turn == self.last['turn']:
                past = self.last[side]
                pet = row[side]
                if (past.get('condition_source') == 'manual' and pet.get('slot')
                        and pet['slot'] == past.get('slot') and pet.get('pct') != 0):
                    self._mark(row,side,past['condition'])
        fields = [turn, row['me'].get('name'), row['me'].get('hp'),
                  row['enemy'].get('name'), row['enemy'].get('pct')]
        for skill in row['skills']:
            fields.extend((skill.get('name'), skill.get('pp')))
        row.update(observed=sum(value is not None for value in fields), source=source,
                   at=datetime.now(timezone.utc).isoformat(timespec='milliseconds'))
        self._pending_pics = {side:pic for side,pic in zip(('me','enemy'),pics)
                              if row[side].get('slot_pending') and pic is not None}
        drop = drop_between(self.last,row)
        if drop:
            row['enemy_drop'] = drop
        self.damage.associate(row,True)
        self._hud.write(row)
        self.estimates.apply(row)
        if self._hud.carry:
            self._carried[len(self.rows)] = self._hud.carry
        self.rows.append(row)
        self._describe(len(self.rows)-1)
        return 'added'
