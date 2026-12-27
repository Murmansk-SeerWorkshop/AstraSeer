"""Local Windows HUD reader. One caller, one in-flight request, no frame backlog."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError as WorkerTimeout
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import time

import numpy as np
from PIL import Image, ImageChops

from . import popup, reader


# Same source and montage coordinates as web/vision.js, at 1680 x 945.
_TILES = [
    (197, 0, 417, 36, 10, 10, 615, 53),
    (480, 34, 169, 30, 690, 8, 350, 62),
    (1100, 0, 404, 36, 10, 100, 615, 54),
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
    (197, 2, 417, 31, 10, 10, 615, 53),
    _TILES[1],
    (1100, 2, 392, 31, 10, 100, 607, 54),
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
    # A translucent dialog dims even white strokes below the fixed threshold.
    dim = 75 < white < 150
    if not dim and background.max() < .35 * white:
        return None  # Keep the original OCR input on ordinary dark nameplates.
    floor = np.maximum(background.astype(np.float32), .45 * white)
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
    if pixels[:round(.22*h)].mean(axis=1).max() <= threshold:
        return
    # Require a gap, a clear upper margin and a tip touching both edges.
    # Never trim the number itself or salvage a partial OCR string.
    edge = round((.91 if enemy else .93)*w)
    body = pixels[round(.22*h):round(.8*h)]
    if (body[:,edge-round(.05*w):edge].max() < .8*threshold
            and body[:,-1].max() > threshold and pixels[round(.8*h):,edge:].max() > threshold
            and pixels[round(.22*h):round(.35*h),edge:].max() < threshold):
        bar.paste(33,(0,0,w-edge,h) if enemy else (edge,0,w,h))


def _contrast(tile,i, *, lower=True):
    # White glyphs on red/orange HP bars are clearer in the weakest channel.
    if i == 4 or i >= 7 and i%2:
        return tile.convert('L')
    if i == 5:
        mono,base = tile.convert('L'),100
    else:
        r,g,b = tile.convert('RGB').split()
        mono = ImageChops.darker(ImageChops.darker(r,g),b)
        if i in (0,2):
            enhanced = _name_strip(mono)
            if enhanced is not None:
                return enhanced
            if not lower:
                return tile.convert('L')
        base = {0:80,1:70,2:80,6:70}.get(i,40)
    # Tiny counters lose decimal points and the gap between "/" and
    # the adjacent digit if antialiased edge pixels saturate too early.
    gain = 1.4 if tile.height < 24 and (i == 3 or i >= 8 and not i % 2) else 3
    result = mono.point(lambda p:min(255,max(33,33+(p-base)*gain)))
    if i in (1,3):
        _clear_hp_corner(result,enemy=i == 3)
    return result


def _regions(frame, with_damage=False):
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
    tiles = []
    for i,(x,y,w,h,*_) in enumerate(layout):
        tile = crop(x,y,w,h)
        if i in (0,2) or layout is _LOWER or (i in (1,3) and with_damage):
            tile = _contrast(tile,i,lower=layout is _LOWER)
        tiles.append(tile.convert('L'))
    result = tiles, (crop(23, 13, 127, 127), crop(1533, 13, 127, 127))
    if with_damage:
        return *result, layout, popup.detect(crop(1088, 379, 392, 174))
    return result


def _pack(tiles, damage=None, layout=_TILES):
    canvas = Image.new('L', (reader.WIDTH, reader.HEIGHT), 33)
    for tile, (*_, x, y, w, h) in zip(tiles, layout):
        canvas.paste(tile.resize((w, h), Image.Resampling.BILINEAR), (x, y))
    # Read the enemy counter at another aspect ratio in the same worker call.
    # The original turn crop ends at 235, damage starts at 683.
    canvas.paste(tiles[3].resize((340,62),Image.Resampling.BILINEAR),(275,193))
    if damage is not None:
        canvas.paste(damage,(683,208))
    return canvas.tobytes()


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
        tiles, portraits, layout, (damage,ambiguous,glyph) = _regions(frame, with_damage=True)
        # Exact comparison on OCR input pixels. Ignore animation outside the
        # tiles, but still return both portraits from the current frame.
        key = (frame.size, layout is _LOWER, tuple(tile.tobytes() for tile in tiles),
               damage.tobytes() if damage else None, ambiguous, glyph)
        self.cache_hit = not force and key == self._last
        if not self.cache_hit:
            words = self._recognize(_pack(tiles,damage,layout))
            self._result = reader.decode(words,check_percent=True)
            amount = None
            if damage:
                region = [word for word in words if (word['x']+word['w']*.5)*reader.WIDTH > 644
                          and abs((word['y']+word['h']*.5)*reader.HEIGHT-232) <= 42]
                raw = ''.join(v['text'] for v in sorted(region,key=lambda v:v['x']))
                self._result['raw']['damage'] = raw
                amount = popup.read(raw)
            if ambiguous or (amount and glyph and amount != glyph):
                self._result['damage_ambiguous'] = True
            elif amount or glyph:
                self._result['damage'] = amount or glyph
                self._result['damage_method'] = 'both' if amount and glyph else 'ocr' if amount else 'glyph'
            self._last = key
        result = deepcopy(self._result)  # Caller may annotate a snapshot.
        self.ms = round((time.perf_counter() - started) * 1000, 2)
        return result, portraits
