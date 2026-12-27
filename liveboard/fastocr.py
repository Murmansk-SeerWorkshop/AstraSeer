"""Local Windows HUD reader. One caller, one in-flight request, no frame backlog."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError as WorkerTimeout
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import time

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from PIL import Image, ImageChops

from . import popup, reader


# Source at 1680 x 945. Keep the same nameplates when the skill bar hides
# during a cast, even if its counters can no longer identify the layout.
_TILES = [
    (197, 2, 417, 31, 10, 10, 615, 53),
    (480, 34, 169, 30, 690, 8, 350, 62),
    (1100, 2, 392, 31, 10, 100, 607, 54),
    (1022, 34, 155, 30, 690, 96, 321, 62),
    (780, 72, 120, 50, 10, 185, 225, 94),
    (59, 715, 162, 84, 20, 295, 245, 127),
    (145, 796, 75, 32, 700, 316, 160, 68),
]
for i, x in enumerate((405, 674, 944, 1215)):
    _TILES.extend([(x - 115, 754, 230, 45, 10, 432 + i * 82, 391, 76),
                   (x + 3, 803, 115, 36, 680, 427 + i * 82, 230, 72)])

# A second layout has the skill labels and use counters about 18px lower.
_LOWER = [
    _TILES[0],
    _TILES[1],
    _TILES[2],
    (1033, 34, 135, 30, 690, 96, 263, 59),
    _TILES[4],
    (59, 734, 162, 81, 20, 290, 245, 127),
    (145, 814, 75, 32, 700, 316, 160, 68),
]
for i,x in enumerate((405,674,944,1215)):
    _LOWER.extend([(x-115,772,230,41,10,432+i*82,391,76),
                   (x+20,822,80,30,680,435+i*82,160,60)])


def _lower(crop):
    votes = 0
    for x in (405,674,944,1215):
        # The same counter has much denser vertical strokes than its backdrop.
        band = np.asarray(crop(x+15,805,91,49).resize((91,49)).convert('L'),dtype=np.int16)
        edges = np.abs(np.diff(band,axis=1))
        votes += edges[25:43].mean() > max(2.,1.3*edges[5:23].mean())
    return votes >= 3


def _name_strip(mono):
    """Remove luminous frame bands without clipping white name strokes."""
    pixels = np.asarray(mono)
    if not pixels.size:
        return None
    # A star or two should not determine the white point. Estimate the
    # background separately on each scanline, including lines crossing text.
    white = max(75, int(np.searchsorted(np.cumsum(mono.histogram()), pixels.size * .98)))
    k = int(mono.width * .30)
    background = np.partition(pixels, k, axis=1)[:, k:k+1]
    # A moving highlight may cover only part of a line. Open horizontally
    # over roughly two characters so isolated white strokes stay foreground.
    span = max(1, round(mono.width * .12))
    lows = sliding_window_view(pixels, span, axis=1).min(-1)
    # A translucent dialog dims even white strokes below the fixed threshold.
    dim = 75 < white < 150
    if not dim and max(background.max(), lows.max()) < .35 * white:
        return None  # Keep the original OCR input on ordinary dark nameplates.
    floor = np.maximum(background.astype(np.float32), .45 * white)
    if (lows.max(axis=1, keepdims=True) > floor + 10).any():
        padded = np.pad(lows, ((0,0), (span-1,span-1)), mode='edge')
        floor = np.maximum(floor, sliding_window_view(padded, span, axis=1).max(-1))
    # Limit gain on almost-white rows so compression noise stays dim.
    ink = (pixels - floor) * 220 / np.maximum(white - floor, .33 * white)
    return Image.fromarray(np.clip(33 + ink, 33, 255).astype(np.uint8))


def _clear_hp_corner(bar, *, enemy):
    """Suppress isolated frame tips that OCR sees as a leading 卜 or trailing 」."""
    w,h = bar.size
    if w < 50 or h < 10:
        return
    pixels = np.asarray(bar)
    # Inspect both sides with the frame tip on the right. Tiny percentages
    # have lower contrast after the decimal-preserving transform below.
    if enemy:
        pixels = pixels[:,::-1]
    threshold = 125 if enemy and h < 24 else 165
    rim = pixels[:round(.22*h)]
    if rim.mean(axis=1).max() <= threshold:
        return
    if h < 17:
        # At small scales a bright rim can merge with the first row of digits.
        for y, row in enumerate(rim):
            if (row > .7*threshold).mean() > .74:
                bar.paste(33, (0,y,w,y+1))
    # A horizontal border across the whole lower edge can hide the gap.
    # Exclude those rows only when checking separation from the first digit.
    bottom = round(.8*h)
    border = np.flatnonzero((pixels[bottom:] > .8*threshold).mean(axis=1) > .9)
    end = bottom + border[0] if border.size else h
    # Require a gap, a clear upper margin and a tip touching both edges.
    # Never trim the number itself or salvage a partial OCR string.
    body = pixels[round(.22*h):end]
    for edge in (round((.91 if enemy else .93)*w), round(.88*w)):
        if (body[:,edge-round(.05*w):edge].max() < .8*threshold
                and pixels[round(.22*h):round(.8*h),-1].max() > threshold
                and pixels[round(.8*h):,edge:].max() > threshold
                and pixels[round(.22*h):round(.35*h),edge:].max() < threshold):
            bar.paste(33,(0,0,w-edge,h) if enemy else (edge,0,w,h))
            break


def _visible_decimal(bar):
    """Veto integer OCR if ink shows a detached low dot between digits."""
    h = bar.height
    if h < 10:
        return False
    ink = np.asarray(bar)[round(.18*h):round(.9*h)] > 145
    cols = ink.any(axis=0)
    edges = np.flatnonzero(np.diff(cols, prepend=False, append=False))
    for left, right in edges.reshape(-1, 2):
        if right-left > .25*h or left < .26*h or ink[:round(.39*h),left:right].any():
            continue
        # At least a vertical stroke on the left and a digit plus % on the right.
        if ink[:,:left].sum(axis=0).max() >= .27*h and cols[right:].sum() >= .78*h:
            return True
    return False


# A translucent dialog leaves white glyphs at about 40% brightness. HP
# already has a high-gain filter, so lift it less to keep the "/" and
# decimal point separate. Use fixed LUTs to avoid per-frame setup.
_DIM_TURN = [min(255, round(n * 2.5)) for n in range(256)]
_DIM_HP = [min(255, round(n * 1.85)) for n in range(256)]


def _restore_dim(mono, table):
    low, high = mono.getextrema()
    if 65 <= high <= 130 and low < .45 * high:
        return mono.point(table)
    return mono


def _contrast(tile,i):
    # White glyphs on red/orange HP bars are clearer in the weakest channel.
    if i == 4:
        return _restore_dim(tile.convert('L'), _DIM_TURN)
    if i >= 7 and i%2:
        return tile.convert('L')
    if i == 5:
        mono,base = tile.convert('L'),100
    else:
        r,g,b = tile.convert('RGB').split()
        mono = ImageChops.darker(ImageChops.darker(r,g),b)
        if i in (1,3):
            mono = _restore_dim(mono, _DIM_HP)
        if i in (0,2):
            enhanced = _name_strip(mono)
            if enhanced is not None:
                return enhanced
        base = {0:80,1:70,2:80,6:70}.get(i,40)
    # Tiny counters lose decimal points and the gap between "/" and
    # the adjacent digit if antialiased edge pixels saturate too early.
    gain = 1.4 if tile.height < 24 and (i == 3 or i >= 8 and not i % 2) else 3
    result = mono.point(lambda p:min(255,max(33,33+(p-base)*gain)))
    if i in (1,3):
        _clear_hp_corner(result,enemy=i == 3)
    return result


def _banner(tile, right):
    """Inspect the cyan underline at 480x270 replay scale, read the native title."""
    # replays/preview/vision.py locates the same strip on both sides.
    # Mirror the color probe only. The right-hand text reads left-to-right.
    probe = np.asarray(tile.resize((138,36), Image.Resampling.BILINEAR).convert('RGB'),dtype=np.float32)
    if right:
        probe = probe[:,::-1]
    r,g,b = np.moveaxis(probe[18:22,39:99],-1,0)
    cyan = (g-r > 29) & (b-r > 42) & (b > 149) & (g > 115)
    if cyan.mean() < .55:
        return None
    line = (.7*g+.3*b).mean(axis=0)
    above = probe[8:11,39:99,1:3].mean(axis=(0,2))
    below = probe[25:28,39:99,1:3].mean(axis=(0,2))
    if (np.clip(line-above,0,70).mean() < 20
            or np.clip(line-below,0,70).mean() < 15):
        return None
    # The icon ends at x32. Red separates the white glyphs from the blue bar.
    x0,x1 = (38,106) if right else (32,100)
    title = tile.crop((round(tile.width*x0/138),round(tile.height*9/36),
                       round(tile.width*x1/138),round(tile.height*21/36)))
    return title.getchannel(0).point(lambda p:min(255,max(33,33+(p-120)*2)))


def _regions(frame, with_damage=False, *, cache=None):
    scale = min(frame.width / 1680, frame.height / 945)
    left = (frame.width - 1680 * scale) / 2
    top = (frame.height - 945 * scale) / 2
    # A client rounded to whole pixels is still a full frame, not a 1px bar.
    left = 0 if left < 1 else left
    top = 0 if top < 1 else top

    def crop(x, y, w, h):
        return frame.crop((round(left + x * scale), round(top + y * scale),
                           round(left + (x + w) * scale), round(top + (y + h) * scale)))

    layout = _LOWER if _lower(crop) else _TILES
    # One entry per crop. Reuse only byte-identical source pixels, never
    # a previous reading based on similarity or on an unchanged portrait.
    def process(key, tile, fn):
        if cache is None:
            return fn(tile)
        previous = cache.get(key)
        if previous and previous[0] is layout and previous[1] == tile:
            return previous[2]
        result = fn(tile)
        cache[key] = layout, tile, result
        return result

    tiles = []
    for i,(x,y,w,h,*_) in enumerate(layout):
        tile = crop(x,y,w,h)
        if i in (0,2) or layout is _LOWER or (i in (1,3,4) and with_damage):
            tile = process(i, tile, lambda t: _contrast(t,i))
        tiles.append(tile.convert('L'))
    result = tiles, (crop(23, 13, 127, 127), crop(1533, 13, 127, 127))
    if with_damage:
        enemy, ambiguous = process('enemy', crop(1088, 379, 392, 174), popup.detect)
        me, _ = process('me', crop(200, 379, 392, 174), popup.detect)
        readings = [('enemy', *item) for item in enemy] + [('me', *item) for item in me]
        banners = {}
        for side,x in (('me',0),('enemy',1197)):
            title = process('banner_'+side,crop(x,252,483,126),
                            lambda t: _banner(t,side == 'enemy'))
            if title is not None:
                banners[side] = title
        return *result, layout, readings, ambiguous, banners
    return result


# Up to three signed lines per side. Keep the original first box, then use
# the empty column between skill names and PP. All share one worker call.
_DAMAGE_BOXES = [(683,208,405)] + [(429,y,205) for y in (326,446,528,610,692)]
_BANNER_BOXES = {'me': ((320,180,32),(390,165,30),(460,174,34)),
                 'enemy': ((548,180,32),(618,165,30),(688,174,34))}


def _pack(tiles, readings=(), layout=_TILES, banners=None):
    canvas = Image.new('L', (reader.WIDTH, reader.HEIGHT), 33)
    tiny = tiles[3].height < 17
    for i, (tile, (*_, x, y, w, h)) in enumerate(zip(tiles, layout)):
        # Avoid spreading 10-12px name glyphs across the whole box. Keep
        # narrow gaps in the strokes and the slash on small PP counters.
        tiny_name = tiny and i in (0,2)
        tiny_health = tiny and i == 1
        if tiny_name:
            w, h = 550, 48
        elif tiny_health:
            # Keep the slash and a leading 1 in the denominator separate.
            w, h = 320, 45
        tiny_pp = i >= 6 and not i % 2 and tile.height < 17
        # A blurred turn number discards otherwise readable banner frames.
        tiny_turn = i == 4 and tile.height < 27
        method = Image.Resampling.BICUBIC if tiny_name or tiny_pp or tiny_turn else Image.Resampling.BILINEAR
        if tiny_health:
            method = Image.Resampling.LANCZOS
        canvas.paste(tile.resize((w, h), method), (x, y))
    # Read the enemy counter at another aspect ratio in the same worker call.
    # The original turn crop ends at 235, damage starts at 683.
    # Keep small decimals separate from the following digit and percent sign.
    check_height = 52 if tiles[3].height < 16 else 55 if tiles[3].height < 24 else 62
    canvas.paste(tiles[3].resize((340,check_height),Image.Resampling.BILINEAR),(275,193))
    for (_,_,tile,_),(x,y,w) in zip(readings,_DAMAGE_BOXES):
        if tile is not None:
            if tile.width > w:
                tile = tile.resize((w,tile.height),Image.Resampling.BILINEAR)
            canvas.paste(tile,(x,y))
    # The PP column ends at x910. Read three sizes in the same worker call.
    for side,tile in (banners or {}).items():
        for y,w,h in _BANNER_BOXES[side]:
            canvas.paste(tile.resize((w,h),Image.Resampling.BICUBIC),(930,y))
    return canvas.tobytes()


def _decode(words, readings, ambiguous, visible_decimal, banners=()):
    # Keep popup tokens out of the regular fields, especially wrapped skills.
    groups = [[] for _ in readings]
    titles = {side:[[] for _ in _BANNER_BOXES[side]] for side in banners}
    hud = []
    for word in words:
        x = (word['x'] + word['w']*.5)*reader.WIDTH
        y = (word['y'] + word['h']*.5)*reader.HEIGHT
        if x >= 920 and y >= 300:
            for side,lines in titles.items():
                for group,(top,_,height) in zip(lines,_BANNER_BOXES[side]):
                    if abs(y-top-height/2) <= 28:
                        group.append(word)
            continue
        for group,(left,top,width) in zip(groups,_DAMAGE_BOXES):
            if left-10 <= x <= left+width+10 and abs(y-top-24) <= 36:
                group.append(word)
                break
        else:
            hud.append(word)
    result = reader.decode(hud,check_percent=True,visible_decimal=visible_decimal)
    for side,lines in titles.items():
        texts = [''.join(w['text'] for w in sorted(group,key=lambda w:w['x']))[:100] for group in lines]
        result['raw'].setdefault('banners',{})[side] = texts
        event = reader.read_banner(side,texts,result[side]['name'])
        if event:
            result.setdefault('banners',[]).append(event)
    for (side,kind,tile,glyph),group in zip(readings,groups):
        raw = ''.join(v['text'] for v in sorted(group,key=lambda v:v['x'])) if tile else ''
        if kind == 'heal':
            amount = popup.read_heal(raw,tile)
            if amount:
                result.setdefault('heals',[]).append(dict(side=side,amount=amount))
            continue
        amount = popup.read(raw)
        if side == 'enemy' and tile and not ambiguous:
            result['raw']['damage'] = raw
        if amount and glyph and amount != glyph:
            if side == 'enemy':
                ambiguous = True
            continue
        if amount or glyph:
            result.setdefault('popups',[]).append(dict(side=side,kind=kind,amount=amount or glyph))
            # Only one isolated opposing popup can support automatic inference.
            if side == 'enemy' and not ambiguous:
                result['damage'] = amount or glyph
                result['damage_method'] = 'both' if amount and glyph else 'ocr' if amount else 'glyph'
    if ambiguous:
        result['damage_ambiguous'] = True
    return result


def _exchange(proc, payload):
    proc.stdin.write(payload)
    proc.stdin.flush()
    line = proc.stdout.readline(4 * 1024 * 1024)
    if not line.endswith(b'\n'):
        raise OSError('OCR worker stopped')
    return json.loads(line)


class FastOCR:
    def __init__(self):
        here = Path(__file__).resolve().parent
        folder = here if getattr(sys, 'frozen', False) else here.parent / 'build' / 'ocr'
        self.helper = folder / 'WindowsOCR.exe'
        self._pool = ThreadPoolExecutor(max_workers=1)
        self._proc = None
        self._last = self._result = None
        self._crops = {}
        self.cache_hit = False
        self.ms = 0

    def _stop(self, abort=False):
        proc, self._proc = self._proc, None
        if proc is None:
            return
        if abort and proc.poll() is None:
            proc.kill()  # Unblock an incomplete pipe read/write before closing the handles.
        try:
            proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=1)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        proc.stdout.close()

    def close(self):
        self._stop()
        self._pool.shutdown()
        self._last = self._result = None
        self._crops.clear()

    def _recognize(self, payload):
        if not self.helper.is_file():
            raise RuntimeError('未找到 WindowsOCR.exe，请重新构建 Windows OCR 组件。')
        for attempt in range(2):
            try:
                if self._proc is None:
                    self._proc = subprocess.Popen(
                        [str(self.helper), '--stream'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                return self._pool.submit(_exchange, self._proc, payload).result(timeout=5)
            except WorkerTimeout as error:
                self._stop(abort=True)
                raise RuntimeError('Windows OCR 超时，下一帧将重新启动。') from error
            except (OSError, ValueError) as error:
                self._stop(abort=True)
                if attempt:
                    raise RuntimeError('Windows OCR 不可用，请检查系统简体中文 OCR 语言包。') from error

    def read(self, frame, force=False):
        started = time.perf_counter()
        tiles, portraits, layout, readings, ambiguous, banners = _regions(
            frame, with_damage=True, cache=None if force else self._crops)
        # Exact comparison on OCR input pixels. Ignore animation outside the
        # tiles, but still return both portraits from the current frame.
        key = frame.size, layout is _LOWER, tiles, readings, ambiguous, banners
        self.cache_hit = not force and key == self._last
        if not self.cache_hit:
            words = self._recognize(_pack(tiles,readings,layout,banners))
            self._result = _decode(words,readings,ambiguous,_visible_decimal(tiles[3]),banners)
            self._last = key
        result = deepcopy(self._result)  # Caller may annotate a snapshot.
        self.ms = round((time.perf_counter() - started) * 1000, 2)
        return result, portraits
