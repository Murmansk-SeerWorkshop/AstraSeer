"""Opponent HP inference from observed percentage changes and net loss.

Never fill either side's observed HP fields. HP candidates must be integers
consistent with both displayed endpoints using one display rule throughout.
"""
from math import isfinite
from time import monotonic


def _span(value, digits, mode):
    if (type(value) not in (int, float) or not isfinite(value) or not 0 <= value <= 100
            or type(digits) is not int or digits not in (0, 1, 2)):
        return None
    scale = 10**digits
    tick = round(value*scale)
    if abs(tick-value*scale) > 1.e-6:
        return None
    low = 2*tick - int(mode == 'round')
    return low, low+2, 200*scale


def _interval(span, capacity):
    low, high, den = span
    # [low, high), clipped to possible integer HP.
    return max(0, (low*capacity + den-1)//den), min(capacity, (high*capacity-1)//den)


def _valid_loss(loss):
    return type(loss) is int and 0 < loss <= 99999


def possible(sample, *, previous=None, search_limit=None):
    """Compatible (display rule, maximum) pairs, or None for a deferred UI search."""
    loss = sample.get('loss')
    if not _valid_loss(loss):
        return set()
    result = set()
    for mode in ('round', 'floor'):
        a = _span(sample.get('before'), sample.get('from_digits'), mode)
        b = _span(sample.get('after'), sample.get('to_digits'), mode)
        if not a or not b or not 0 < sample['after'] < sample['before']:
            return set()
        # loss / max_hp must lie strictly between the two extreme gaps.
        den = a[2]*b[2]
        high = a[1]*b[2]-b[0]*a[2]
        low = a[0]*b[2]-b[1]*a[2]
        start = max(loss+1, loss*den//high + 1)
        stop = min(99999, (loss*den-1)//low) if low > 0 else 99999
        if previous is not None:
            sizes = (m for rule,m in previous if rule == mode and start <= m <= stop)
        elif search_limit is not None and stop-start > search_limit:
            # Mixed precision can make just one rule expensive. Ignoring it
            # would falsely exclude valid maxima from all later estimates.
            return None
        else:
            sizes = range(start,stop+1)
        for m in sizes:
            l1,h1 = _interval(a,m)
            l2,h2 = _interval(b,m)
            if max(1,l1-loss,l2) <= min(h1-loss,h2):
                result.add((mode,m))
    return result


def _estimate(pairs, pet, count, sample, target):
    if not pet.get('pct'):
        return None
    spans = {mode:_span(pet['pct'],pet.get('digits'),mode) for mode in ('round','floor')}
    if sample:
        before = {mode:_span(sample['before'],sample['from_digits'],mode) for mode in spans}
    choices = {}
    lower,upper = 99999,0
    for mode,m in pairs:
        if not spans[mode]:
            continue
        lo,hi = _interval(spans[mode],m)
        if sample:
            a,b = _interval(before[mode],m)
            lo,hi = max(lo,a-sample['loss']), min(hi,b-sample['loss'])
        lo = max(1,lo)
        if lo <= hi:
            lower,upper = min(lower,m),max(upper,m)
            if upper-lower > .12*lower:
                return None  # More candidates cannot narrow the range.
            choices.setdefault(m,[]).append((lo,hi))
    if not choices:
        return None
    capacity = min(choices,key=lambda m:(abs(m-target),m))
    # Only enumerate integer HP for the selected maximum, not every candidate.
    values = (h for lo,hi in choices[capacity] for h in range(lo,hi+1))
    current = min(values,key=lambda h:(abs(h-pet['pct']*capacity/100),h))
    return dict(current=current, capacity=capacity, min=lower, max=upper,
                low=min(lo for ranges in choices.values() for lo,hi in ranges),
                high=max(hi for ranges in choices.values() for lo,hi in ranges),
                candidates=len(choices), samples=count)


class Estimates:
    """One independent fit per opponent. Corrections replay saved evidence."""
    def __init__(self):
        self.fits = {}

    def apply(self,row):
        pet = row['enemy']
        pet.pop('estimate',None)
        pet.pop('estimate_state',None)
        key = pet.get('slot')
        if not key:
            return
        pairs,count,total_loss,total_pct = self.fits.get(key,(None,0,0,0.))
        drop = row.get('enemy_drop')
        sample = drop if drop and drop.get('loss') else None
        if sample:
            resolution = (10**(-sample['from_digits']) + 10**(-sample['to_digits']))/2
            new = None
            if sample['before']-sample['after'] > resolution + 1e-8:
                new = possible(sample,previous=pairs,search_limit=6000)
            if new is None:
                sample['state'] = 'weak'
                sample = None
            else:
                pairs = new
                count += 1
                total_loss += sample['loss']
                total_pct += sample['before']-sample['after']
                self.fits[key] = pairs,count,total_loss,total_pct
                sample['state'] = 'accepted' if pairs else 'conflict'
        if pairs is None:
            return
        if not pairs:
            pet['estimate_state'] = 'conflict'
            return
        est = _estimate(pairs,pet,count,sample,100*total_loss/total_pct)
        if est:
            pet['estimate'] = est
        elif pet.get('pct'):
            pet['estimate_state'] = 'uncertain'

    def rebuild(self,rows):
        self.fits.clear()
        for row in rows:
            self.apply(row)


def bar_change(before, row, side):
    """A net change for display only. An uncertain percentage never supplies a point value."""
    if not before or row['turn']-before['turn'] not in (0,1):
        return None
    a,b = before[side],row[side]
    if (not b.get('slot') or a.get('slot') != b['slot'] or a.get('name') != b.get('name')
            or any(p.get('source') not in (None,'ocr','manual') or p.get('percent_conflict')
                   for p in (a,b))):
        return None
    if a.get('max') and b.get('max') and a['max'] != b['max']:
        return None
    if all(type(p.get('hp')) is int and p.get('max') and 0 <= p['hp'] <= p['max'] for p in (a,b)):
        delta = b['hp'] - a['hp']
        if delta and a['hp']:
            return ('gain' if delta > 0 else 'loss'),abs(delta)
        return None
    if not a.get('pct') or b.get('pct') is None or a['pct'] == b['pct']:
        return None
    gain = a['pct'] < b['pct']
    low,high = (a,b) if gain else (b,a)
    # Different precisions can report the same HP, e.g. 75% and 75.4%.
    for mode in ('round','floor'):
        x = _span(low['pct'],low.get('digits'),mode)
        y = _span(high['pct'],high.get('digits'),mode)
        if not x or not y or x[1]*y[2] > y[0]*x[2]:
            return None
    if gain:
        return 'gain',None
    drop = row.get('enemy_drop',{}) if side == 'enemy' else {}
    amount = drop.get('loss') if drop.get('state') == 'accepted' else None
    return 'loss',amount


def drop_between(before, row):
    if not before or row['turn']-before['turn'] not in (0,1):
        return None
    a,b = before['enemy'],row['enemy']
    if (not b.get('slot') or b['slot'] != a.get('slot') or b['name'] != a['name']
            or a.get('pct') is None or not b.get('pct') or b['pct'] >= a['pct']
            or a.get('digits') is None or b.get('digits') is None):
        return None
    return dict(before=a['pct'],after=b['pct'],from_digits=a['digits'],to_digits=b['digits'],
                loss=None,source=None,state='pending')


class DamageWindow:
    """Associate one repeated popup with one nearby drop, never across gaps."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.seen = self.since = self.late = None
        self.blocked = False
        self.repeats = 0
        self.consumed = False
        self.had_blank = False
        self.anchor = None
        self.last_pct = None

    def tap(self, data, last, live):
        now = monotonic()
        pet = data['enemy']
        popup_visible = bool(data.get('damage') or data.get('damage_ambiguous'))
        if (not live or not last or last['source'] != 'live' or not pet.get('name')
                or pet.get('name') != last['enemy'].get('name')
                or data['turn']-last['turn'] not in (0,1)
                or not pet.get('pct') or not last['enemy'].get('pct')
                or pet['pct'] > last['enemy']['pct']
                # A brief dip followed by healing can occur before the
                # two-frame confirmation. A popup then need not be net loss.
                or (self.last_pct is not None and pet['pct'] > self.last_pct)
                or any(p.get('source') in ('matched','unverified','candidate','missing')
                       for p in (pet,last['enemy']))):
            self.reset()
            # A popup still on screen during a switch or an OCR gap belongs
            # to neither new sample. Require a blank before using it again.
            self.consumed = popup_visible
            return
        if self.anchor is None or now - self.anchor > 1.5:
            self.reset()
            self.consumed = popup_visible
            if pet['pct'] == last['enemy']['pct']:
                self.anchor = now
            return
        self.anchor = now
        self.last_pct = pet['pct']
        if self.since is not None and now-self.since > 1.5:
            self.blocked = False
            self.consumed = True
            self.late = None
        if self.late is not None and now-self.late[0] > .9:
            self.late = None
        n = data.get('damage')
        if data.get('damage_ambiguous') or (n is not None and not _valid_loss(n)):
            self.blocked = True
            self.since = now
            return
        if self.blocked:
            return
        if not n:
            self.had_blank = True
            if self.consumed or self.repeats < 2:
                self.seen = None
                self.repeats = 0
                self.consumed = False
                self.since = None
            return
        if self.consumed:
            return
        # Equal numbers in different colors can be separate hits. Older
        # readings without popup metadata still match each other.
        kind = next((p.get('kind') for p in data.get('popups') or ()
                     if isinstance(p,dict) and p.get('side') == 'enemy' and p.get('amount') == n),None)
        popup = (n,kind)
        if self.seen and (self.seen != popup or self.had_blank):
            self.blocked = True
            self.since = now
        if self.seen is None:
            self.since = now
            self.seen = popup
        self.repeats += 1
        self.had_blank = False

    def associate(self, row, added):
        drop = row.get('enemy_drop')
        if added and drop:
            if self.late is not None:
                # The same popup could refer to either transition.
                self.late = None
                self.consumed = True
            elif self.anchor is not None:
                self.late = (monotonic(),row)
            else:
                self.consumed = True
        if added and row['source'] == 'live':
            self.anchor = monotonic()
        if self.late is None:
            return False
        if row is not self.late[1] or self.blocked or self.consumed:
            self.late = None
            return False
        if self.repeats < 2 or not self.seen:
            return False
        drop.update(loss=self.seen[0],source='ocr')
        self.consumed = True
        self.late = None
        return True
