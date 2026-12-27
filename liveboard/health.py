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


def possible(sample):
    """All (display rule, maximum) pairs compatible with a nonlethal drop."""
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
        # Nearly indistinguishable endpoints cannot support a useful estimate.
        # Avoid a large search in the UI thread.
        if stop-start > 6000:
            continue
        for m in range(start,stop+1):
            l1,h1 = _interval(a,m)
            l2,h2 = _interval(b,m)
            if max(1,l1-loss,l2) <= min(h1-loss,h2):
                result.add((mode,m))
    return result


def _estimate(pairs, pet, count, sample, target):
    if not pet.get('pct'):
        return None
    spans = {mode:_span(pet['pct'],pet.get('digits'),mode) for mode in ('round','floor')}
    choices = {}
    for mode,m in pairs:
        if not spans[mode]:
            continue
        lo,hi = _interval(spans[mode],m)
        if sample:
            a,b = _interval(_span(sample['before'], sample['from_digits'], mode),m)
            lo,hi = max(lo,a-sample['loss']), min(hi,b-sample['loss'])
        if lo <= hi:
            choices.setdefault(m,set()).update(range(max(1,lo),hi+1))
    choices = {k:v for k,v in choices.items() if v}
    if not choices:
        return None
    lower,upper = min(choices),max(choices)
    if upper-lower > .12*lower:
        return None  # Show the observed percent until the range is narrower.
    capacity = min(choices,key=lambda m:(abs(m-target),m))
    current = min(choices[capacity],key=lambda h:(abs(h-pet['pct']*capacity/100),h))
    return dict(current=current, capacity=capacity, min=lower, max=upper,
                low=min(min(v) for v in choices.values()), high=max(max(v) for v in choices.values()),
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
        if sample and sample['before']-sample['after'] <= (
                10**(-sample['from_digits']) + 10**(-sample['to_digits']))/2 + 1e-8:
            sample['state'] = 'weak'
            sample = None
        if sample:
            new = possible(sample)
            pairs = new if pairs is None else pairs & new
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

    def tap(self, data, last, live):
        now = monotonic()
        pet = data['enemy']
        popup_visible = bool(data.get('damage') or data.get('damage_ambiguous'))
        if (not live or not last or last['source'] != 'live' or not pet.get('name')
                or pet.get('name') != last['enemy'].get('name')
                or data['turn']-last['turn'] not in (0,1)
                or not pet.get('pct') or not last['enemy'].get('pct')
                or pet['pct'] > last['enemy']['pct']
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
        if self.seen and (self.seen != n or self.had_blank):
            self.blocked = True
            self.since = now
        if self.seen is None:
            self.since = now
            self.seen = n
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
        drop.update(loss=self.seen,source='ocr')
        self.consumed = True
        self.late = None
        return True
