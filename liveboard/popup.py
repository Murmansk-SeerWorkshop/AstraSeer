"""Find signed red, pink and white damage numbers above one fighter."""
import re

import numpy as np
from PIL import Image

from . import digits
from .reader import compact


def _runs(values, gap=0):
    """Half-open runs of occupied rows or columns."""
    occupied = np.flatnonzero(values)
    if not occupied.size:
        return []
    breaks = np.flatnonzero(np.diff(occupied)>gap+1)
    return list(zip(occupied[np.r_[0,breaks+1]].tolist(),(occupied[np.r_[breaks,len(occupied)-1]]+1).tolist()))


def _numbers(mask):
    # Work at the 1680-wide HUD scale. The minus must be an isolated, short
    # horizontal stroke followed by digits several times its height.
    for top,bottom in _runs(mask.sum(1)>=6,2):
        if not 22 <= bottom-top <= 64:
            continue
        band = mask[top:bottom]
        cols = _runs(band.sum(0)>=2)
        for i,(x,end) in enumerate(cols[:-1]):
            if not 6 <= end-x <= 34:
                continue
            ys = np.flatnonzero(band[:,x:end].any(1))
            h = int(ys[-1]-ys[0]+1)
            if h > (end-x)*.7 or h > 13 or h < 2:
                continue
            if not .22 <= (ys[-1]+ys[0]+1)/2/(bottom-top) <= .85:
                continue
            if band[:,x:end].sum() < (end-x)*h*.55:
                continue
            right = end
            for a,b in cols[i+1:]:
                # A narrow 1 can leave a large gap to the next outlined digit.
                if a-right > max(14, (bottom-top)//2) or b-x > 218:
                    break
                right = b
            if right-end < 11 or not 112 <= (x+right)//2 <= 284:
                continue
            digits = band[:,end:right]
            if (digits.any(1).sum() < .75*(bottom-top)
                    or not .09 < digits.mean() < .79):
                continue
            yield (top+bottom)//2, band[:,cols[i+1][0]:right].copy()


def detect(region):
    """Return (kind, OCR tile, glyph reading) per line and a net-loss veto."""
    rgb = np.asarray(region.convert('RGB').resize((392,174),Image.Resampling.BILINEAR),dtype=np.int16)
    red,green,blue = rgb.transpose(2,0,1)
    warm = (red>75) & (red-green>49) & (red-blue>44) & (green<116) & (blue<115)
    pink = (red>127) & (red-green>47) & (blue-green>32) & (blue>115)
    weakest = np.minimum(np.minimum(red,green),blue)
    white = (weakest > 180) & (np.maximum(np.maximum(red,green),blue)-weakest < 36)
    found = [(y,kind,m) for kind,mask in (('red',warm),('pink',pink),('true',white))
             if mask.sum() >= 135 for y,m in _numbers(mask)]
    # A dark orange fill can leave a very thin minus on a scaled-down client.
    if not any(kind == 'red' for _,kind,_ in found) and warm.sum() >= 135:
        dark = (red>44) & (red-green>20) & (red-blue>30) & (green<85) & (blue<107)
        found.extend((y,'red',m) for y,m in _numbers(dark))
    other = set(digits.amounts(rgb))
    if not found and not other:
        return [],False
    # Two color projections of the same line cannot prove two hits. The
    # glyph reader only looks at the central line, never a whole stack.
    found.sort(key=lambda item: item[0])
    if len(other) > 1 or any(b[0]-a[0] < 22 for a,b in zip(found,found[1:])):
        return [],True
    kind2,value = next(iter(other),(None,None))
    readings = []
    for y,kind,mask in found:
        glyph = None
        if value and abs(y-92) <= 22:
            if kind != kind2:
                return [],True
            glyph,value = value,None
        image = Image.fromarray(np.where(mask,245,33).astype('uint8'))
        tile = image.resize((min(405,round(image.width*48/image.height)),48),Image.Resampling.BILINEAR)
        readings.append((kind,tile,glyph))
    if value:
        readings.append((kind2,None,value))
    if len(readings) > 3:
        return [],True
    heal = (green>150) & (green-red>61) & (green-blue>64)
    ambiguous = len(readings)>1 or (heal.sum()>330 and (heal.sum(1)>8).sum()>=19)
    return readings,bool(ambiguous)


def read(text):
    # The minus has already been verified in the color mask and cropped out.
    token = compact(text)
    m = re.fullmatch(r'[-−—–一﹣]?([1-9][0-9]{0,4})',token)
    return int(m[1]) if m else None
