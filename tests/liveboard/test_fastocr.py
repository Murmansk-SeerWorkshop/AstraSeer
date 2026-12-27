"""Synthetic frames only. No game or desktop capture is required."""
import io
import json
import subprocess
import sys
import unittest
from unittest.mock import patch

try:
    from PIL import Image
except ImportError:
    raise unittest.SkipTest('Pillow is needed for native frame tests')

from liveboard import fastocr


def banner(frame, side, name, *, strip=True):
    """Synthetic icon, white title and cyan underline at the replay coordinates."""
    from PIL import ImageDraw, ImageFont
    draw = ImageDraw.Draw(frame)
    font = ImageFont.truetype('C:/Windows/Fonts/msyhbd.ttc', 28)
    left = side == 'me'
    def box(a, b, y, h, color):
        x = a if left else 1680-b
        draw.rectangle((x,y,x+b-a-1,y+h-1),fill=color)
    box(29,365,279,54,'#111c38')
    box(45,102,284,46,'#cdf8ff')
    if strip:
        box(113,363,309,22,'#53bce5')
    x = 120 if left else 1560 - round(draw.textlength(name,font=font))
    draw.text((x,289),name,font=font,anchor='lt',fill='white',stroke_width=1,stroke_fill='#172440')


def popup(frame, text='-250', color='#f34432', x=1220, y=441):
    from PIL import ImageDraw, ImageFont
    from pathlib import Path
    font = 'C:/Windows/Fonts/arialbd.ttf'
    if not Path(font).is_file():
        raise unittest.SkipTest('Synthetic font not installed')
    paint = ImageDraw.Draw(frame)
    paint.text((x,y),text,fill=color,font=ImageFont.truetype(font,52),
               stroke_width=2,stroke_fill='#fff3bb')


def sign_demo(num='412', prefix=False, white=False, sign='-'):
    from PIL import ImageDraw, ImageFont
    rgb = Image.new('RGB',(392,174),'#523277')
    draw = ImageDraw.Draw(rgb)
    try:
        font = ImageFont.truetype('arialbd.ttf',62)
    except OSError:
        raise unittest.SkipTest('Synthetic font not installed')
    x = 198-20*len(num)+65*prefix
    dark = '#fffef9' if white else '#9a240d'
    rim = '#20102b' if white else '#ffca80'
    if sign:
        draw.rectangle((x-14,85,x+14,99),rim)
        draw.rectangle((x-11,89,x+11,95),dark)
        if sign == '+':
            draw.rectangle((x-3,80,x+3,104),dark)
    if prefix:
        draw.rectangle((x-130,69,x-25,109),'#e78113')
    for k,c in enumerate(num):
        a,b,r,d = font.getbbox(c)
        left = x+35+k*40
        draw.text((left-(a+r)//2,89-(b+d)//2),c,fill=dark,stroke_width=3,stroke_fill=rim,font=font)
    return rgb


class NativeHUD(unittest.TestCase):
    def setUp(self):
        self.ocr = fastocr.FastOCR()
        self.addCleanup(self.ocr.close)
        self.frame = Image.new('RGB', (1680, 945), 'black')

    def test_pillarbox_and_letterbox(self):
        for dx, dy in [(112, 0), (0, 69)]:
            frame = Image.new('RGB', (1680 + 2 * dx, 945 + 2 * dy), 'black')
            frame.paste('red', (23 + dx, 13 + dy, 150 + dx, 140 + dy))
            frame.paste('blue', (1533 + dx, 13 + dy, 1660 + dx, 140 + dy))
            frame.paste('white', (780 + dx, 72 + dy, 900 + dx, 122 + dy))
            tiles, (me, enemy) = fastocr._regions(frame)
            self.assertEqual(me.getpixel((0, 0)), (255, 0, 0))
            self.assertEqual(enemy.getpixel((126, 126)), (0, 0, 255))
            raw = fastocr._pack(tiles)
            self.assertEqual(len(raw), 1120 * 760)
            self.assertEqual(raw[232 * 1120 + 100], 255)
            self.assertEqual(raw[355 * 1120 + 100], 0)

    def test_name_strips_suppress_bright_bands_without_changing_the_other_side(self):
        from PIL import ImageDraw
        draw = ImageDraw.Draw(self.frame)
        for lower in (False,True):
            for side in (0,2):
                with self.subTest(lower=lower,side=side), patch.object(fastocr,'_lower',return_value=lower):
                    draw.rectangle((0,0,1679,944),fill='#172039')
                    draw.rectangle((222,10,282,25),fill='#c0d0e0')
                    draw.rectangle((1250,10,1310,25),fill='#c0d0e0')
                    plain = fastocr._regions(self.frame,True)[0]
                    x = fastocr._TILES[side][0]
                    for y,shade in ((12,'#a480b6'),(21,'#f8ce91'),(26,'#bac4d6')):
                        draw.line((x,y,x+395,y),fill=shade)
                        draw.line((x+80,y,x+83,y),fill='#f3f7f8')
                    tiles,_,layout = fastocr._regions(self.frame,True)[:3]
                    for y in (12,21,26):
                        row = y-layout[side][1]
                        self.assertLess(tiles[side].getpixel((10,row)),50)
                        self.assertGreater(tiles[side].getpixel((81,row)),180)
                    for i,other in enumerate(plain):
                        if i!=side:
                            self.assertEqual(tiles[i].tobytes(),other.tobytes(),i)

    def test_dim_white_letters_do_not_vanish_under_a_dialog(self):
        from PIL import ImageDraw
        plate = Image.new('RGB',(400,32),'#10141e')
        ImageDraw.Draw(plate).rectangle((210,8,235,24),fill='#606266')
        for side in (0,2):
            tile = fastocr._contrast(plate,side)
            self.assertGreater(tile.getpixel((220,10)),220)
            self.assertLess(tile.getpixel((60,10)),50)

    def test_dialog_dimmed_health_and_turn_recover_white_strokes_in_both_layouts(self):
        from PIL import ImageDraw
        for lower in (False, True):
            with self.subTest(lower=lower), patch.object(fastocr, '_lower', return_value=lower):
                frame = Image.new('RGB', (1680, 945), (9, 9, 9))
                draw = ImageDraw.Draw(frame)
                for x, y in ((560, 42), (1100, 42), (820, 90)):
                    draw.rectangle((x, y, x+5, y+12), fill=(98, 98, 98))
                tiles = fastocr._regions(frame, with_damage=True)[0]
                for i in (1, 3, 4):
                    self.assertGreater(tiles[i].getextrema()[1], 200)
                    self.assertLess(tiles[i].getextrema()[0], 35)
        for level in (25, 100, 211):
            flat = Image.new('RGB', (120, 50), (level,)*3)
            self.assertEqual(fastocr._contrast(flat, 4).getextrema(), (level, level))

    def test_hp_corner_decoration_requires_a_bright_rim_and_clear_gap(self):
        from PIL import ImageDraw
        bar = Image.new('RGB',(169,30),'#ca491c')
        draw = ImageDraw.Draw(bar)
        draw.rectangle((138,7,144,23),fill='white')
        draw.polygon([(168,13),(158,28),(168,28)],fill='white')
        self.assertEqual(fastocr._contrast(bar,1).getpixel((166,22)),255)
        draw.rectangle((0,0,168,2),fill='white')
        clean = fastocr._contrast(bar,1)
        self.assertEqual(clean.getpixel((166,22)),33)
        self.assertEqual(clean.getpixel((142,22)),255)
        # A long HP label extending into the margin must not lose digits.
        draw.rectangle((154,7,166,23),fill='white')
        self.assertEqual(fastocr._contrast(bar,1).getpixel((166,22)),255)

    def test_percent_corner_keeps_the_leading_digit(self):
        from PIL import ImageDraw
        for w,h in ((135,30),(90,20)):
            bar = Image.new('RGB',(w,h),'#ca491c')
            draw = ImageDraw.Draw(bar)
            draw.rectangle((0,0,w,1),fill='white')
            draw.polygon([(0,h//2),(w//16,h-1),(0,h-1)],fill='white')
            draw.rectangle((w//5,h//4,w//4,3*h//4),fill='white')
            clean = fastocr._contrast(bar,3)
            self.assertEqual(clean.getpixel((0,h-2)),33)
            self.assertGreater(clean.getpixel((w//5,h//2)),180)
            draw.rectangle((w//16,h//4,w//8,3*h//4),fill='white')
            self.assertGreater(fastocr._contrast(bar,3).getpixel((w//16,h//2)),180)

    def test_bottom_rim_must_not_connect_a_frame_tip_to_the_percent_label(self):
        from PIL import ImageDraw
        bar = Image.new('RGB', (124, 28), '#ca491c')
        draw = ImageDraw.Draw(bar)
        for top in (0, 25):
            draw.rectangle((0, top, 123, top+2), fill='white')
        draw.polygon([(0, 10), (7, 25), (0, 25)], fill='white')
        draw.rectangle((25, 8, 29, 20), fill='white')
        clean = fastocr._contrast(bar, 3)
        self.assertEqual(clean.getpixel((1, 19)), 33)
        self.assertEqual(clean.getpixel((27, 19)), 255)
        # A connected leading digit must still be preserved.
        draw.rectangle((3, 8, 18, 19), fill='white')
        self.assertEqual(fastocr._contrast(bar, 3).getpixel((4, 19)), 255)

    def decorated(self, width=1680, phase=None, *, swapped=False, covered=False, turn=19, pp=5):
        from PIL import ImageDraw, ImageFont
        if not self.ocr.helper.is_file():
            self.skipTest('Build WindowsOCR.exe first')
        frame = Image.new('RGB', (1680, 945), '#121827')
        draw = ImageDraw.Draw(frame)
        def put(x,y,text,size):
            draw.text((x,y),text,fill='#f3f7f8',font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',size))
        for x,w in ((197,417),(1100,404)):
            draw.rectangle((x,0,x+w,33),fill='#8177aa')
            draw.rectangle((x,22,x+w,33),fill='#daa44a')
            draw.line((x,22,x+w,22),fill='#ffcf68')
            draw.line((x,32,x+w,32),fill='#ffe19b',width=2)
            if phase is not None:
                left = x + (phase*21 if x == 197 else 175-phase*21)
                y = 6+phase*3
                draw.rectangle((left,y,left+215,y+3),fill='#ffe2a8')
        draw.rectangle((190,34,670,65),fill='#ca491c')
        draw.rectangle((1043,34,1500,65),fill='#ca491c')
        if phase is not None:
            for x in (190,1043):
                draw.rectangle((x,34,x+440,36),fill='#ffe8bf')
            draw.polygon([(648,46),(638-phase,62),(648,62)],fill='#ffefd4')
            draw.polygon([(1033,46),(1041+phase,62),(1033,62)],fill='#ffefd4')
        put(490,31,'1078/1078',25)
        put(1060,31,'100.0%',26)
        put(788,73,f'第{turn}回合',22)
        put(204,1,'Lv.100   '+('无极圣武' if swapped else '圣光莫妮卡'),23)
        name = 'Lv.100   '+('圣光莫妮卡' if swapped else '混沌地王莱茵哈特')
        font = ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',23)
        put(1482-int(draw.textlength(name,font=font)),1,name,23)
        if covered:
            draw.rectangle((197,0,615,33),fill='#182135')
            draw.rectangle((1100,0,1504,33),fill='#182135')
        for i,x in enumerate((405,674,944,1215)):
            draw.rectangle((x-85,757,x+105,857),fill='#184271')
            put(x-36,776,'神灵涤荡' if i == 0 and not swapped else '神泣',25)
            put(x+39,823,str(pp if i == 0 else i+1)+'/5',24)
        return frame if width == 1680 else frame.resize((width,round(width*9/16)))

    @unittest.skipUnless(sys.platform=='win32','Windows OCR only')
    def test_dimmed_dialog_keeps_two_digit_turn_and_fraction_at_small_sizes(self):
        from PIL import ImageDraw, ImageFont
        frame = self.decorated()
        draw = ImageDraw.Draw(frame)
        draw.rectangle((480, 34, 648, 63), fill='#122239')
        draw.rectangle((1043, 34, 1210, 65), fill='#ca491c')
        font = ImageFont.truetype('C:/Windows/Fonts/msyhbd.ttc', 21)
        draw.text((519, 33), '522/1078', font=font, fill='white')
        draw.text((1057, 33), '73.9%', font=font, fill='white')
        dimmed = frame.point(lambda v: round(v * .4))
        for width in (1440, 1024, 960, 896):
            with self.subTest(width=width):
                data, _ = self.ocr.read(dimmed.resize((width, round(width*9/16))))
                self.assertEqual((data['turn'], data['me']['hp'], data['me']['max'], data['enemy']['pct']),
                                 (19, 522, 1078, 73.9), data['raw'])

    @unittest.skipUnless(sys.platform=='win32','Windows OCR only')
    def test_real_ocr_recognizes_both_names_on_decorated_bars_in_one_pass(self):
        from liveboard.session import Session
        frame = self.decorated(pp=1)
        session = Session()
        with patch.object(self.ocr,'_recognize',wraps=self.ocr._recognize) as worker:
            for _ in range(2):
                session.push(*self.ocr.read(frame))
            self.assertEqual(worker.call_count,1)
        row = session.last
        self.assertIsNotNone(row)
        self.assertEqual((row['me']['id'],row['enemy']['id']),(3711,3516),row['raw'])
        self.assertEqual((row['me']['source'],row['enemy']['source']),('ocr','ocr'))
        self.assertEqual((row['me']['hp'],row['enemy']['pct'],row['turn']),(1078,100.,19))
        self.assertEqual([s['pp'] for s in row['skills'][1:]],[1,2,3,4])

    @unittest.skipUnless(sys.platform=='win32','Windows OCR only')
    def test_moving_rims_resize_interruption_switch_and_return(self):
        from liveboard.session import Session
        session = Session()

        def observe(width, phase, **kw):
            data, pics = self.ocr.read(self.decorated(width, phase, **kw))
            if not kw.get('covered'):
                ids = data['me']['id'], data['enemy']['id']
                self.assertEqual(ids, (4800, 3711) if kw.get('swapped') else (3711, 3516), data['raw'])
                self.assertEqual((data['me']['hp'], data['enemy']['pct']), (1078, 100.), data['raw'])
            return session.push(data, pics)

        self.assertEqual(observe(1680, 0), 'pending')
        self.assertEqual(observe(1680, 1), 'added')
        self.assertEqual(observe(1280, 2, covered=True), 'invalid')
        self.assertEqual(observe(1280, 3, pp=4), 'pending')
        self.assertEqual(observe(1280, 4, pp=4), 'added')
        self.assertEqual(session.last['skills'][1]['pp'],4)
        self.assertNotIn('PP',session.last['summary'])
        self.assertNotIn('skill_events',session.last)
        self.assertEqual(observe(960, 5, turn=20, swapped=True), 'pending')
        self.assertEqual(observe(960, 6, turn=20, swapped=True), 'added')
        self.assertEqual(session.last['events'], {'me':'换上 无极圣武','enemy':'换上 圣光莫妮卡'})
        self.assertEqual(observe(1680, 7, turn=21, pp=4), 'pending')
        self.assertEqual(observe(1680, 0, turn=21, pp=4), 'added')
        for side in ('me', 'enemy'):
            self.assertEqual([r[side]['slot'] for r in session.rows], [1, 1, 2, 1])
            self.assertEqual(len(session.teams[side]), 2)
        self.assertFalse(any('enemy_drop' in r for r in session.rows))

    @unittest.skipUnless(sys.platform=='win32','Windows OCR only')
    def test_banners_alone_confirm_enemy_first_then_me_in_one_ocr_pass_per_change(self):
        from liveboard.session import Session
        session = Session()
        def hold(frame):
            for _ in range(3):
                data, pics = self.ocr.read(frame)
                session.push(data,pics)
            return data

        with patch.object(self.ocr,'_recognize',wraps=self.ocr._recognize) as worker:
            baseline = hold(self.decorated(pp=5))
            drained = hold(self.decorated(pp=0))
            self.assertFalse(any(row.get('skill_events') for row in session.rows))
            right = self.decorated(pp=0)
            banner(right,'enemy','亡灵律动')
            first = hold(right)
            self.assertEqual(first['skills'],drained['skills'])
            self.assertEqual([e['name'] for e in first.get('banners',[])],['亡灵律动'],first['raw'])
            both = right.copy()
            banner(both,'me','王·再见桃花源')
            second = hold(both)
            self.assertEqual(second['skills'],drained['skills'])
            self.assertEqual(len(second.get('banners',[])),2,second['raw'])
            self.assertFalse(hold(self.decorated(pp=5)).get('banners'))
            self.assertEqual(worker.call_count,5)
        self.assertNotEqual(baseline['skills'][1]['pp'],drained['skills'][1]['pp'])
        self.assertEqual([(e['side'],e['owner'],e['name']) for r in session.rows
                          for e in r.get('skill_events',[])],
                         [('enemy','混沌地王莱茵哈特','亡灵律动'),('me','圣光莫妮卡','王·再见桃花源')])

    @unittest.skipUnless(sys.platform=='win32','Windows OCR only')
    def test_banner_needs_its_own_strip_and_actor_but_no_skill_bar(self):
        frame = self.decorated()
        frame.paste('#121827',(0,700,1680,945))
        banner(frame,'me','神灵涤荡',strip=False)
        banner(frame,'enemy','神灵涤荡')
        data,_ = self.ocr.read(frame)
        self.assertNotIn('me',data['raw']['banners'])
        self.assertTrue(any(data['raw']['banners']['enemy']))
        self.assertNotIn('banners',data)
        banner(frame,'me','神灵涤荡')
        for dx,dy in [(102,0),(0,52)]:
            padded = Image.new('RGB',(1680+2*dx,945+2*dy))
            padded.paste(frame,(dx,dy))
            data,_ = self.ocr.read(padded)
            self.assertTrue(all(s['pp'] is None and s['name'] is None for s in data['skills']))
            self.assertEqual([(v['side'],v['name']) for v in data.get('banners',[])],
                             [('me','神灵涤荡')],data['raw'])

    def test_cyan_scene_does_not_become_a_banner_or_invalidate_a_cached_read(self):
        with patch.object(self.ocr,'_recognize',return_value=[]) as worker:
            self.ocr.read(self.frame)
            self.frame.paste('#53bce5',(0,252,1680,378))
            result,_ = self.ocr.read(self.frame)
            self.assertNotIn('banners',result['raw'])
            worker.assert_called_once()

    @unittest.skipUnless(sys.platform=='win32','Windows OCR only')
    def test_hiding_bottom_panel_does_not_change_actor_or_lose_enemy_banner(self):
        from liveboard.session import Session
        s = Session()
        for phase in (0,1):
            s.push(*self.ocr.read(self.decorated(phase=phase)))
        for phase in (2,3):
            frame = self.decorated(phase=phase)
            frame.paste('#121827',(0,700,1680,945))
            banner(frame,'enemy','亡灵律动')
            data,pics = self.ocr.read(frame)
            self.assertEqual(data['enemy']['id'],3516,data['raw'])
            self.assertEqual(data['enemy']['source'],'ocr')
            s.push(data,pics)
        self.assertEqual(s.last['enemy']['slot'],1)
        self.assertEqual([e['name'] for e in s.last['skill_events']],['亡灵律动'])

    @unittest.skipUnless(sys.platform=='win32','Windows OCR only')
    def test_small_turn_label_during_opposing_banner(self):
        from liveboard.session import Session
        s = Session()
        for phase in (0,1):
            frame = self.decorated(phase=phase,turn=7,swapped=True)
            banner(frame,'enemy','神灵涤荡')
            data,pics = self.ocr.read(frame.resize((800,450)))
            self.assertEqual(data['turn'],7,data['raw'])
            s.push(data,pics)
        self.assertEqual([(v['side'],v['name']) for v in s.last['skill_events']],
                         [('enemy','神灵涤荡')])

    @unittest.skipUnless(sys.platform=='win32','Windows OCR only')
    def test_small_window_wide_tip_does_not_leave_a_trailing_mark(self):
        for phase in (6,7):
            data,_ = self.ocr.read(self.decorated(800,phase))
            self.assertEqual((data['me']['hp'],data['me']['max']), (1078,1078), data['raw'])
            self.assertEqual(data['enemy']['pct'], 100.)

    def test_visible_decimal_vetoes_two_identical_integer_reads(self):
        from PIL import ImageDraw
        draw = ImageDraw.Draw(self.frame)
        # Tall strokes on either side of a small, low, detached decimal point.
        for x in (1061, 1082, 1104, 1124):
            draw.rectangle((x,40,x+12,58), fill='white')
        for text in ('3%', '33%'):
            words = [dict(text=text,x=.63,y=.14,w=.06,h=.04),
                     dict(text=text,x=.31,y=.28,w=.06,h=.04)]
            with patch.object(self.ocr, '_recognize', return_value=words):
                draw.rectangle((1076,56,1078,58), fill='black')
                got, _ = self.ocr.read(self.frame)
                self.assertEqual(got['enemy']['pct'], float(text[:-1]))
                draw.rectangle((1076,56,1078,58), fill='white')
                got, _ = self.ocr.read(self.frame)
                self.assertIsNone(got['enemy']['pct'])
                self.assertIsNone(got['enemy']['digits'])
                self.assertTrue(got['enemy']['percent_conflict'])
                self.assertEqual(got['raw']['percent_check'], text)

    def test_cache_uses_all_hud_tiles_but_refreshes_portraits(self):
        with patch.object(self.ocr, '_recognize', return_value=[]) as read:
            first, _ = self.ocr.read(self.frame)
            first['me']['name'] = 'edited'
            self.frame.putpixel((850, 445), (255, 0, 0))
            self.frame.putpixel((23, 13), (255, 0, 0))
            second, (me, _) = self.ocr.read(self.frame)
            self.assertTrue(self.ocr.cache_hit)
            self.assertIsNone(second['me']['name'])
            self.assertEqual(me.getpixel((0, 0)), (255, 0, 0))
            self.assertEqual(read.call_count, 1)
            for x, y, *_ in fastocr._TILES:
                self.frame.putpixel((x, y), (230, 230, 230))
                self.ocr.read(self.frame)
                self.assertFalse(self.ocr.cache_hit)
            self.ocr.read(self.frame, force=True)
            self.assertEqual(read.call_count, 2 + len(fastocr._TILES))

    def test_both_sides_invalidate_cache_but_only_enemy_damage_can_inform_hp(self):
        with patch.object(self.ocr, '_recognize', return_value=[
                dict(text='一250',x=.72,y=.27,w=.1,h=.055)]) as engine:
            first,_ = self.ocr.read(self.frame)
            self.assertFalse(first.get('damage'))
            popup(self.frame,x=340)
            ours,_ = self.ocr.read(self.frame)
            self.assertFalse(self.ocr.cache_hit)
            self.assertEqual(ours['popups'], [dict(side='me',kind='red',amount=250)])
            self.assertNotIn('damage',ours)
            popup(self.frame)
            got,_ = self.ocr.read(self.frame)
            self.assertFalse(self.ocr.cache_hit)
            self.assertEqual(got['damage'],250)
            self.assertIsNone(got['skills'][0]['pp'])
            self.ocr.read(self.frame)
            self.assertTrue(self.ocr.cache_hit)
            self.assertEqual(engine.call_count,3)

    def test_identical_number_different_color_and_unchanged_frame_preprocessing(self):
        from liveboard import popup as numbers
        with patch.object(numbers,'detect',wraps=numbers.detect) as scan, \
                patch.object(self.ocr,'_recognize',return_value=[
                    dict(text='250',x=.72,y=.27,w=.1,h=.055)]):
            for color,kind in [('#f34432','red'),('#fa63ca','pink'),('#ffffff','true')]:
                frame = self.frame.copy()
                popup(frame,color=color)
                data,_ = self.ocr.read(frame)
                self.assertFalse(self.ocr.cache_hit)
                self.assertEqual(data['popups'], [dict(side='enemy',kind=kind,amount=250)])
                calls = scan.call_count
                self.ocr.read(frame)
                self.assertTrue(self.ocr.cache_hit)
                self.assertEqual(scan.call_count,calls)

    @unittest.skipUnless(sys.platform=='win32','Windows OCR only')
    def test_simultaneous_colors_on_both_sides_keep_pp_and_net_loss_separate(self):
        for width in (1680,1280,960):
            frame = self.decorated()
            popup(frame,'-250','#f34432',y=385)
            popup(frame,'-192','#fa63ca',y=441)
            frame.paste(sign_demo('185',white=True),(200,379))
            with patch.object(self.ocr,'_recognize',wraps=self.ocr._recognize) as worker:
                data,_ = self.ocr.read(frame.resize((width,round(width*9/16))))
                worker.assert_called_once()
            self.assertCountEqual(data['popups'], [
                dict(side='enemy',kind='red',amount=250),
                dict(side='enemy',kind='pink',amount=192),
                dict(side='me',kind='true',amount=185),
            ], (width,data['raw']))
            self.assertTrue(data.get('damage_ambiguous'))
            self.assertNotIn('damage',data)
            self.assertEqual([s['pp'] for s in data['skills'][1:]], [5,2,3,4])
            self.assertEqual(data['turn'],19)

    @unittest.skipUnless(sys.platform=='win32','Windows OCR only')
    def test_six_persistent_lines_across_resizes_count_once_and_do_not_replace_skills(self):
        from liveboard.session import Session
        session = Session()
        frame = self.decorated()
        banner(frame,'me','神灵涤荡')
        banner(frame,'enemy','亡灵律动')
        lines = [(380,250,'red','#f34432'), (435,192,'pink','#fa63ca'), (488,185,'true','#ffffff')]
        expected = []
        for x,side in [(340,'me'), (1220,'enemy')]:
            for y,amount,kind,color in lines:
                popup(frame,'-'+str(amount),color,x=x,y=y)
                expected.append(dict(side=side,kind=kind,amount=amount))
        for size in [(1680,945),(1280,720),(960,540),(800,450)]:
            image = frame.resize(size)
            for _ in range(2):
                data,pics = self.ocr.read(image)
                self.assertCountEqual(data.get('popups',[]), expected, size)
                self.assertEqual(data['skills'][1]['name'], '神灵涤荡')
                self.assertEqual([s['pp'] for s in data['skills'][1:]], [5,2,3,4])
                self.assertEqual(data['enemy']['pct'],100., (size,data['raw']))
                session.push(data,pics)
        events = [e for row in session.rows for e in row.get('damage_events',[])]
        self.assertCountEqual(events,expected)
        self.assertCountEqual([(e['side'],e['name']) for row in session.rows for e in row.get('skill_events',[])],
                              [('me','神灵涤荡'),('enemy','亡灵律动')])
        self.assertFalse(any('enemy_drop' in row for row in session.rows))

    def test_mixed_loss_or_heal_block_inference(self):
        for text,color in [('-221','#fa63ca'),('+125','#69ff00')]:
            frame = self.frame.copy()
            popup(frame)
            popup(frame,text,color,y=385)
            with patch.object(self.ocr,'_recognize',return_value=[]):
                got,_=self.ocr.read(frame,force=True)
                self.assertTrue(got.get('damage_ambiguous'))
                self.assertFalse(got.get('damage'))

    @unittest.skipUnless(sys.platform=='win32','Windows OCR only')
    def test_green_plus_and_damage_on_both_sides_share_the_hud_read(self):
        frame = self.decorated()
        banner(frame,'me','神灵涤荡')
        popup(frame,'+125','#69ff00',y=385)
        popup(frame,'-250','#f34432',y=441)
        popup(frame,'+300','#43ef16',x=340)
        for size in ((1680,945),(1280,720),(960,540),(800,450)):
            with self.subTest(size=size), patch.object(self.ocr,'_recognize',wraps=self.ocr._recognize) as worker:
                image = frame.resize(size)
                data,_ = self.ocr.read(image)
                self.assertCountEqual(data.get('heals',[]),
                                      [dict(side='enemy',amount=125),dict(side='me',amount=300)])
                self.assertEqual(data.get('popups'),[dict(side='enemy',kind='red',amount=250)])
                self.assertTrue(data.get('damage_ambiguous'))
                self.assertNotIn('damage',data)
                self.assertEqual([s['pp'] for s in data['skills'][1:]], [5,2,3,4])
                self.assertEqual(data['banners'][0]['name'],'神灵涤荡')
                self.assertEqual(self.ocr.read(image)[0]['heals'],data['heals'])
                worker.assert_called_once()

    def test_green_heal_cannot_be_a_damage_or_change_enemy_loss_on_the_other_side(self):
        def word(text,x,y):
            return dict(text=text,x=x/1120,y=y/760,w=.05,h=.04)
        popup(self.frame,'+125','#69ff00',x=340)
        with patch.object(self.ocr,'_recognize',return_value=[word('125',710,212)]):
            data,_ = self.ocr.read(self.frame)
        self.assertEqual(data.get('heals'), [dict(side='me',amount=125)])
        self.assertFalse(data.get('popups'))
        self.assertNotIn('damage',data)
        popup(self.frame)
        with patch.object(self.ocr,'_recognize',return_value=[word('250',710,212),word('125',460,330)]):
            data,_ = self.ocr.read(self.frame)
        self.assertEqual(data.get('heals'), [dict(side='me',amount=125)])
        self.assertEqual(data.get('damage'),250)
        self.assertEqual(data['popups'],[dict(side='enemy',kind='red',amount=250)])

    def test_green_plus_requires_complete_cross_and_clear_separate_line(self):
        for text,color in [('-125','#69ff00'),('125','#69ff00'),('4125','#69ff00'),
                           ('x125','#69ff00'),('+125','#f34432'),('+125','#ffffff'),
                           ('+125','#fa63ca'),('+125','#1ccfff')]:
            frame = self.frame.copy()
            popup(frame,text,color)
            with self.subTest(text=text,color=color):
                readings = fastocr._regions(frame,True)[3]
                self.assertFalse(readings)
        for offset in (0,12,25):
            frame = self.frame.copy()
            popup(frame,'+125','#69ff00')
            popup(frame,'-250','#f34432',y=441+offset)
            readings = fastocr._regions(frame,True)[3]
            self.assertFalse(any(kind == 'heal' for _,kind,_,_ in readings),offset)
        # Drawing the plus last can leave the crossing number without a
        # readable sign, so checking only the detected lines is insufficient.
        for text,color,x in (('-250','#f34432',1220),('-250','#ffffff',1220),('+250','#69ff00',1264)):
            frame = self.frame.copy()
            popup(frame,text,color,x=x,y=433)
            popup(frame,'+125','#69ff00')
            readings = fastocr._regions(frame,True)[3]
            self.assertFalse(any(kind == 'heal' for _,kind,_,_ in readings),color)

    def test_negative_or_malformed_ocr_cannot_override_a_green_plus(self):
        popup(self.frame,'+125','#69ff00')
        for raw in ('125','+125','-125','25','1250','0','12/5','123456'):
            with patch.object(self.ocr,'_recognize',return_value=[
                    dict(text=raw,x=.72,y=.27,w=.1,h=.055)]):
                data,_ = self.ocr.read(self.frame,force=True)
            self.assertEqual(data.get('heals',[]),
                             [dict(side='enemy',amount=125)] if raw in ('125','+125') else [])
            self.assertFalse(data.get('popups'))
            self.assertNotIn('damage',data)

    def test_isolated_white_and_captioned_outlined_damage(self):
        for value,prefix,white in [('185',False,True),('250',False,False),('305',True,False)]:
            frame = self.frame.copy()
            frame.paste(sign_demo(value,prefix,white),(1088,379))
            with patch.object(self.ocr,'_recognize',return_value=[]):
                got,_ = self.ocr.read(frame)
            self.assertEqual(got.get('damage'),int(value),value)
            self.assertEqual(got['popups'],[dict(side='enemy',kind='true' if white else 'red',amount=int(value))])
            self.assertEqual(got.get('damage_method'),'glyph')
            self.assertFalse(got['raw'].get('damage'))
            self.assertIsNone(got['skills'][0]['pp'])

    def test_damage_readers_in_disagreement_are_never_averaged(self):
        from liveboard import popup as numbers
        readings = [('red',Image.new('L',(75,48)),170)]
        with patch.object(numbers,'detect',side_effect=[(readings,False),([],False)]), \
                patch.object(self.ocr,'_recognize',return_value=[
                    dict(text='110',x=.72,y=.27,w=.1,h=.055)]):
            got,_ = self.ocr.read(self.frame)
        self.assertTrue(got.get('damage_ambiguous'))
        self.assertFalse(got.get('damage'))
        self.assertFalse(got.get('popups'))
        self.assertEqual(got['raw']['damage'],'110')

    def test_missing_minus_or_intersecting_heal_does_not_count(self):
        from PIL import ImageDraw
        for sign in ('','+','-'):
            frame = self.frame.copy()
            patch_image = sign_demo('185',white=True,sign=sign)
            if sign == '-':
                ImageDraw.Draw(patch_image).rectangle((120,15,280,42),'#43f700')
            frame.paste(patch_image,(1088,379))
            with patch.object(self.ocr,'_recognize',return_value=[]):
                got,_ = self.ocr.read(frame,force=True)
            self.assertFalse(got.get('damage'))
            if sign == '-':
                self.assertTrue(got.get('damage_ambiguous'))

    def test_percent_reread_repairs_incomplete_text_but_rejects_disagreement(self):
        def part(text,x,y):
            return dict(text=text,x=x/1120,y=y/760,w=.06,h=.04)
        for raw,backup,value in [('5&8%','58.8%',58.8),('58.8%','58·8%',58.8),
                                 ('8.0%','58.8%',None),('8%','',8.),('','58·8%',58.8),
                                 ('5&8%','5&8%',None),('75、0%','75.0%',75.),
                                 ('44.3%','.3%',44.3), ('3%','3.0%',3.)]:
            words=[part(raw,710,109),part(backup,335,213),part('第17回合',40,213)]
            with patch.object(self.ocr,'_recognize',return_value=words) as read:
                got,_=self.ocr.read(self.frame,force=True)
                self.assertEqual(read.call_count,1)
            self.assertEqual(got['turn'],17)
            self.assertEqual(got['raw']['turn'],'第17回合')
            self.assertEqual(got['raw']['percent'],raw)
            self.assertEqual(got['raw']['percent_check'],backup)
            self.assertEqual(got['enemy']['pct'],value)
            if value is None:
                self.assertIsNone(got['enemy']['digits'])

    def test_truncated_decimal_cannot_confirm_an_integer_suffix(self):
        # At 1680x945 two reads of 44.3% once yielded "3%" and ".3%".
        for full, fragment in [('3%', '.3%'), ('0%', '·0%'), ('12%', ',12%'),
                               ('8%', '5&8%'), ('23%', '4?23%'), ('3%', '44.3'),
                               ('3%', '剩余．３％'), ('3.0%', '.3%')]:
            for primary, check in ((full, fragment), (fragment, full)):
                with self.subTest(primary=primary, check=check):
                    words = [dict(text=primary,x=.63,y=.14,w=.06,h=.04),
                             dict(text=check,x=.31,y=.28,w=.06,h=.04)]
                    with patch.object(self.ocr, '_recognize', return_value=words):
                        got, _ = self.ocr.read(self.frame, force=True)
                    self.assertIsNone(got['enemy']['pct'])
                    self.assertIsNone(got['enemy']['digits'])
                    self.assertTrue(got['enemy']['percent_conflict'])
                    self.assertTrue(got['raw']['percent'])
                    self.assertTrue(got['raw']['percent_check'])

    def test_real_windows_ocr_damage_at_different_sizes(self):
        if not self.ocr.helper.is_file() or sys.platform != 'win32':
            self.skipTest('Build WindowsOCR.exe first')
        for value,color in [(250,'#f34432'), (192,'#fa63ca'),(425,'#a12b11')]:
            frame = self.frame.copy()
            popup(frame,'-'+str(value),color)
            for wh in [(1680,945),(1280,720),(960,540)]:
                got,_ = self.ocr.read(frame.resize(wh))
                self.assertEqual(got.get('damage'),value,(value,wh,got.get('raw')))
        for text,color in [('+300','#43ef16'),('300','#f34432'),('3/5','#f34432'),
                           ('+185','#ffffff'),('185','#ffffff'),('+192','#fa63ca')]:
            frame = self.frame.copy()
            popup(frame,text,color)
            data,_ = self.ocr.read(frame)
            self.assertFalse(data.get('damage'))
            self.assertFalse(data.get('popups'))

    def test_lower_skill_layout_and_contrast_on_colored_bars(self):
        from PIL import ImageDraw, ImageFont
        if not self.ocr.helper.is_file() or sys.platform != 'win32':
            self.skipTest('Build WindowsOCR.exe first')
        draw = ImageDraw.Draw(self.frame)
        def put(x,y,value,size):
            draw.text((x,y),value,fill='#d0d0d0',font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',size))
        draw.rectangle((190,34,670,65),fill='#ca491c')
        draw.rectangle((1050,34,1500,65),fill='#ca491c')
        put(490,31,'940/1013',25)
        put(1060,31,'100.0%',26)
        put(788,73,'第38回合',22)
        put(210,0,'帝皇之戎',27)
        put(1300,0,'艾夏拉',27)
        for i,x in enumerate((405,674,944,1215)):
            draw.rectangle((x-85,757,x+105,857),fill='#184271')
            put(x-36,776,'神泣',25)
            put(x+39,823,str(i+1)+'/5',24)
        got,_ = self.ocr.read(self.frame)
        self.assertEqual((got['turn'],got['enemy']['pct'],got['me']['hp'],got['me']['max']),
                         (38,100.,940,1013))
        self.assertEqual([s['pp'] for s in got['skills'][1:]],[1,2,3,4])
        for size in ((1280,720), (960,540)):
            small, _ = self.ocr.read(self.frame.resize(size))
            self.assertEqual(small['enemy']['pct'], 100., (size, small['raw']))
            self.assertEqual([s['pp'] for s in small['skills'][1:]], [1,2,3,4], size)
        from liveboard.session import Session
        session = Session()
        for _ in range(2):
            session.push(*self.ocr.read(self.frame))
        self.assertEqual(session.last['enemy']['name'],'艾夏拉')
        draw.rectangle((1050,34,1500,65),fill='#ca491c')
        put(1060,31,'75.0%',26)
        popup(self.frame)
        for _ in range(2):
            session.push(*self.ocr.read(self.frame))
        self.assertEqual(len(session.rows),2)
        self.assertEqual(session.last['enemy']['estimate']['current'],750)
        self.assertEqual(session.last['enemy_drop']['source'],'ocr')
        self.assertEqual(len(session.teams['enemy']),1)
        # The standard size alone can turn a compressed decimal into '5&8%'.
        draw.rectangle((1050,34,1500,65),fill='#ca491c')
        put(1060,31,'58.8%',26)
        self.assertEqual(self.ocr.read(self.frame)[0]['enemy']['pct'],58.8)
        draw.rectangle((1050,34,1500,65),fill='#ca491c')
        put(1060,31,'44.3%',26)
        for size in ((1680,945), (1280,720), (960,540)):
            partial, _ = self.ocr.read(self.frame.resize(size))
            self.assertIn(partial['enemy']['pct'], (44.3, None), partial['raw'])

    @patch.object(fastocr.Path, 'is_file', return_value=True)
    @patch.object(fastocr.subprocess, 'Popen')
    def test_restarts_worker_on_broken_pipe(self, launch, _):
        with patch.object(fastocr, '_exchange', side_effect=[BrokenPipeError(), []]):
            result, _ = self.ocr.read(self.frame)
            self.assertFalse(result['usable'])
            self.assertEqual(launch.call_count, 2)

    @patch.object(fastocr.Path, 'is_file', return_value=True)
    @patch.object(fastocr.subprocess, 'Popen')
    def test_timeout_discards_failed_request(self, launch, _):
        launch.return_value.poll.return_value = None
        with patch.object(fastocr, '_exchange', side_effect=[fastocr.WorkerTimeout(), []]):
            with self.assertRaisesRegex(RuntimeError, '超时'):
                self.ocr.read(self.frame)
            launch.return_value.kill.assert_called_once()
            self.ocr.read(self.frame)
            self.assertFalse(self.ocr.cache_hit)
            self.assertEqual(launch.call_count, 2)

    @unittest.skipUnless(sys.platform == 'win32', 'Windows OCR only')
    def test_stream_worker_and_single_frame_compatibility(self):
        if not self.ocr.helper.is_file():
            self.skipTest('Build WindowsOCR.exe first')
        check = subprocess.run([self.ocr.helper, '--check'], timeout=5,
                               creationflags=subprocess.CREATE_NO_WINDOW)
        if check.returncode:
            self.skipTest('Windows Simplified Chinese OCR unavailable')
        png = io.BytesIO()
        Image.new('RGB', (1120, 760), 'black').save(png, format='PNG')
        raw = subprocess.check_output([self.ocr.helper], input=png.getvalue(), timeout=5,
                                      creationflags=subprocess.CREATE_NO_WINDOW)
        self.assertEqual(json.loads(raw), [])
        one, _ = self.ocr.read(self.frame)
        proc = self.ocr._proc
        two, _ = self.ocr.read(self.frame, force=True)
        self.assertIs(self.ocr._proc, proc)
        self.assertEqual(one, two)
        self.assertFalse(one['usable'])
        self.ocr.close()
        self.assertEqual(proc.returncode, 0)


if __name__ == '__main__':
    unittest.main()
