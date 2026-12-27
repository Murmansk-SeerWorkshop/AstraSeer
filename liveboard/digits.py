"""Conservative second reader for outlined damage on complex backgrounds."""
from functools import lru_cache

import numpy as np
from PIL import Image, ImageFont, ImageDraw, ImageFilter

@lru_cache(maxsize=1)
def _digits():
    # Synthetic Latin digits from the local Windows font collection. No game assets.
    result = []
    for face in ('arialbd.ttf', 'calibrib.ttf', 'msyhbd.ttc', 'bahnschrift.ttf', 'segoeuib.ttf'):
        try:
            font = ImageFont.truetype(face, 66)
        except OSError:
            continue
        for digit in '0123456789':
            a,b,x,y = font.getbbox(digit)
            glyph = Image.new('L',(x-a,y-b))
            ImageDraw.Draw(glyph).text((-a,-b),digit,255,font=font)
            glyph = glyph.crop(glyph.getbbox())
            width = round(44*glyph.width/glyph.height)
            canvas = Image.new('L',(40,48))
            canvas.paste(glyph.resize((width,44)),((40-width)//2,2))
            small = canvas.filter(ImageFilter.GaussianBlur(1.4)).resize((16,20))
            result.append(np.asarray(small,np.float32).ravel())
    if not result:
        return None
    masks = np.asarray(result).reshape(-1,10,320)
    masks -= masks.mean(axis=2,keepdims=True)
    return masks / np.maximum(1,np.linalg.norm(masks,axis=2,keepdims=True))


def _match(grey, n):
    # Match the entire number at one shared offset and in a single font.
    if _digits() is None:
        return None
    strip = Image.fromarray(grey.astype(np.float32))
    candidates = []
    for y in (0,2,4):
        for x in (0,2,4,6,8):
            sample = strip.crop((x,y,x+40*n,y+48)).resize((16*n,20))
            candidates.append(np.asarray(sample).reshape(20,n,16).transpose(1,0,2).reshape(n,320))
    tiles = np.array(candidates)
    tiles -= tiles.mean(axis=2,keepdims=True)
    tiles /= np.maximum(1,np.linalg.norm(tiles,axis=2,keepdims=True))
    scores = np.einsum('ijk,flk->fijl',tiles,_digits()).reshape(-1,n,10)
    best = scores[scores.max(axis=2).mean(axis=1).argmax()]
    a = best.argmax(axis=1)
    strongest = np.sort(best,axis=1)[:,-2:]
    return int(''.join(str(x) for x in a)),strongest[:,1].mean(),strongest[:,1].min(),np.diff(strongest,axis=1).min()


def _contrast(gradient):
    # A plus sign also has horizontal arms. Its vertical stroke interrupts
    # the central trough (or crest) of a minus.
    return np.minimum(gradient.mean(1), 2*gradient[:,5:11].min(1)).max()


def amounts(rgb):
    r,g,b = rgb.transpose(2,0,1)
    # At 1680x945 the sign is a short horizontal stroke, centered in the
    # standard HUD damage line. A leading effectiveness caption shifts it.
    grey = (r+2*g+b)//4
    y = 92
    for n in (2,3,4):
        for prefix in (0,65):
            x = 198-20*n+prefix
            line = grey[y-7:y+8, x-8:x+8]
            central = line[6:9]
            dark = np.minimum(line[:3],line[12:])-central
            bright = central-np.maximum(line[:3],line[12:])
            dark_score, white_score = _contrast(dark), _contrast(bright)
            if max(dark_score,white_score) < 17:
                continue
            box = rgb[y-29:y+23,x+11:x+19+40*n]
            red,green,blue = box.transpose(2,0,1)
            warm = (red-green>35)&(green<124)&(blue<116)&(red>73)
            if dark_score >= 17 and warm.mean() > .25:
                kind = 'red'
                bands = [255-green-np.maximum(110-red,0),2*(255-green)+red]
            elif white_score >= 66 and (np.minimum(np.minimum(red,green),blue)>130).mean() > .22:
                kind = 'true'
                bands = [np.minimum(np.minimum(red,green),blue),green]
            else:
                continue
            # Require agreement under two different color projections, a
            # good fit of every digit, and separation from the next match.
            a,b = (_match(channel,n) for channel in bands)
            if a is None or b is None or a[0] != b[0] or a[0] < 10**(n-1):
                continue
            if (min(a[1],b[1]) >= .58 and min(a[2],b[2]) >= .50
                    and min(a[3],b[3]) >= .035 and max(a[3],b[3]) >= .065):
                yield kind, a[0]
