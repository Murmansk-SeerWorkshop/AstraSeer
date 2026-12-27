"""Regression tests for native confirmation, name-based slots and export."""
import json
import unittest

from liveboard.session import Session
from liveboard.reader import read_pet


def frame(turn=3, name='帝皇之戎', hp=400, skill='技能甲', pp=5):
    return dict(turn=turn, usable=True, status='unknown', observed=7, total=15,
                me=dict(name=name, hp=hp, max=800, pct=hp / 8 if hp is not None else None),
                enemy=dict(name='对手', pct=100., digits=1),
                skills=[dict(slot=5, name=skill, raw_name=skill, pp=pp,
                             max_pp=5 if pp is not None else None, priority=2, power=120)])


def hud(turn, raw, hp=1425, cap=1425):
    row = frame(turn, hp=hp)
    row['me'].update(read_pet(raw), max=cap, pct=round(hp*100/cap, 3))
    row['enemy'].update(read_pet('Lv.100无极圣武'), pct=73.9)
    return row


class TestSession(unittest.TestCase):
    def setUp(self):
        self.s = Session()
        # Deliberately not serializable. These stand in for in-memory photos.
        self.pics = (object(), object())

    def push(self, data, state):
        self.assertEqual(self.s.push(data, self.pics), state)

    def confirm(self, data):
        self.push(data, 'pending')
        self.push(data, 'added')

    def test_interrupt_and_invalid_break_confirmation(self):
        self.push(frame(), 'pending')
        self.push(None, 'invalid')
        self.push(frame(), 'pending')
        self.push(dict(frame(), usable=False), 'invalid')
        self.push(frame(), 'pending')
        self.s.interrupt()
        self.confirm(frame())
        self.s.interrupt()
        self.assertEqual(len(self.s.rows), 1)
        self.push(frame(), 'pending')
        self.push(frame(), 'same')
        self.s.clear()
        self.assertIsNone(self.s.last)
        self.assertEqual(self.s.teams, {'me': {}, 'enemy': {}})
        self.push(frame(), 'pending')

    def test_hp_and_identity_must_stabilize_without_backfill(self):
        self.confirm(frame())
        self.push(frame(hp=200), 'pending')
        self.push(frame(hp=200, name='其他'), 'pending')
        self.confirm(frame(hp=0))
        self.assertIn('-400', self.s.last['summary'])
        self.confirm(frame(hp=None))
        self.assertIsNone(self.s.last['me']['hp'])
        self.assertEqual(self.s.last['observed'], 6)
        self.assertEqual(len(self.s.rows), 3)

    def test_unstable_skill_does_not_block_turn_or_other_fields(self):
        self.push(frame(pp=5), 'pending')
        self.push(frame(pp=4), 'added')
        self.assertEqual(self.s.last['me']['hp'], 400)
        self.assertIsNone(self.s.last['skills'][0]['pp'])
        self.assertEqual(self.s.last['skills'][0]['name'], '技能甲')
        self.push(frame(pp=4), 'added')
        self.push(frame(pp=0), 'pending')
        self.push(frame(pp=4), 'same')
        self.assertEqual(len(self.s.rows), 2)
        self.push(frame(turn=4, skill='闪动'), 'pending')
        self.push(frame(turn=4), 'added')
        slot = self.s.last['skills'][0]
        self.assertEqual((slot['name'], slot['priority'], slot['pp']), (None, None, 5))
        self.push(frame(turn=4), 'added')
        self.confirm(frame(turn=4, pp=0))
        self.assertEqual(self.s.last['skills'][0]['pp'],0)
        self.assertNotIn('PP', self.s.last['summary'])
        self.confirm(frame(turn=4, pp=None))
        self.assertIsNone(self.s.last['skills'][0]['pp'])

    def test_name_only_identity_and_latest_photo(self):
        data = frame()
        self.push(data, 'pending')
        for i in range(3):
            replacement = (object(), object())
            self.assertEqual(self.s.push(data, replacement), 'added' if i == 0 else 'same')
            self.assertEqual(self.s.teams['me'], {'帝皇之戎': replacement[0]})
        self.push(data, 'same')
        self.assertEqual(self.s.teams['me'], {'帝皇之戎': self.pics[0]})
        self.assertEqual(len(self.s.rows), 1)
        data['me']['name'] = '修改输入'
        exported = json.loads(json.dumps(self.s.rows, allow_nan=False))
        self.assertEqual(exported[-1]['me']['name'], '帝皇之戎')
        self.assertEqual(exported[-1]['source'], 'live')
        self.assertTrue(exported[-1]['at'])

    def test_typed_name_without_separator_reuses_same_side_slot_on_reentry(self):
        name = '天奔流·东辉'
        first = hud(1,name)
        first['enemy'].update(read_pet(name))
        self.confirm(first)
        obscured = hud(2,'无')
        obscured['enemy'].update(read_pet('无'))
        self.confirm(obscured)
        for side in ('me','enemy'):
            self.assertTrue(self.s.correct(side,'天奔流东辉'))
            self.assertEqual(self.s.last[side]['slot'],1)
            self.assertEqual(self.s.last[side]['id'],first[side]['id'])
            self.assertEqual(self.s.last[side]['raw_name'],'无')
            self.assertNotIn('换上',self.s.last['events'][side])
        self.confirm(hud(3,'帝皇之戎'))
        self.confirm(dict(first,turn=4))
        for side in ('me','enemy'):
            self.assertEqual(self.s.last[side]['slot'],1)
            self.assertEqual(self.s.last['events'][side],'换上 '+name)
            self.assertEqual(len(self.s.teams[side]),2)
        self.assertIs(self.s.teams['me'][name],self.pics[0])
        self.assertIs(self.s.teams['enemy'][name],self.pics[1])

    def test_name_correction_is_local_and_preserves_original(self):
        data = frame(name='误读')
        data['enemy']['name'] = '误读'
        self.confirm(data)
        self.s.correct('me', '帝皇之戎')
        self.assertEqual(self.s.last['me']['id'], 4950)
        self.assertEqual(self.s.last['me']['original_name'], '误读')
        self.assertEqual(self.s.last['enemy']['name'], '误读')
        self.assertEqual(list(self.s.teams['me']), ['帝皇之戎'])
        self.push(data, 'pending')
        self.push(data, 'same')
        self.s.clear()
        self.confirm(data)
        self.assertEqual(self.s.last['me']['name'], '误读')

    def test_one_shot_and_backwards_turn(self):
        self.assertEqual(self.s.push(frame(), self.pics, 'image'), 'added')
        self.assertEqual(self.s.last['source'], 'image')
        self.assertEqual(self.s.push(frame(), (object(), object()), 'image'), 'same')
        self.assertEqual(self.s.push(frame(turn=0), self.pics, 'manual'), 'invalid')
        self.assertEqual(self.s.push(frame(name='后备'), self.pics, 'manual'), 'added')
        self.assertIn('换上后备', self.s.last['summary'])
        self.push(frame(turn=2), 'pending')
        self.push(frame(turn=2), 'restart')
        self.assertEqual(self.s.push(frame(turn=2), self.pics, 'image'), 'restart')
        self.assertEqual(len(self.s.rows), 2)
        self.assertEqual(self.s.last['source'], 'manual')

    def test_fixed_six_slots_stable_on_reentry_and_overflow(self):
        self.assertEqual(self.s.slots, {k: [None]*6 for k in ('me', 'enemy')})
        for n in range(7):
            data = frame(turn=n+1, name='精灵'+str(n))
            data['enemy']['name'] = '精灵'+str(6-n)
            self.s.push(data, (None, None), 'image')
        self.assertEqual([p['name'] for p in self.s.slots['me']], ['精灵'+str(n) for n in range(6)])
        self.assertEqual(len(self.s.teams['enemy']),6)
        self.assertIsNone(self.s.last['enemy']['slot'])
        self.s.push(frame(8,'精灵1',0),self.pics,'image')
        self.assertEqual(self.s.last['me']['slot'],2)
        self.assertEqual(self.s.slots['me'][1]['hp'],0)
        self.assertEqual(self.s.slots['enemy'][1]['name'],'精灵5')
        self.assertIs(self.s.teams['me']['精灵1'],self.pics[0])
        self.s.clear()
        self.assertEqual(self.s.slots['enemy'],[None]*6)

    def test_ocr_spelling_and_skin_do_not_burn_extra_slots(self):
        for i,(name,uid,source) in enumerate([
            ('帝皇之戎',4950,'ocr'), ('帝 皇·之戎',None,'unverified'),
            ('帝皇之戌',None,'unverified'), ('帝皇新装',4950,'ocr'),
            ('帝皇之甲',9400,'ocr')]):
            data = frame(turn=i+1,name=name)
            data['me'].update(id=uid,source=source,raw_name=name)
            self.s.push(data,self.pics,'image')
        self.assertEqual([r['me']['slot'] for r in self.s.rows],[1,1,1,1,2])
        self.assertEqual(list(self.s.teams['me']),['帝皇之戎','帝皇之甲'])
        self.assertEqual(self.s.rows[2]['me']['raw_name'],'帝皇之戌')
        self.assertEqual(self.s.rows[2]['me']['source'],'matched')
        self.assertIn('帝皇之戎',self.s.teams['me'])
        self.assertNotIn('帝皇之戎',self.s.teams['enemy'])

    def test_noisy_hud_leaves_room_for_every_real_switch(self):
        observations = [
            (1,'圣光格劳瑞',0,1009), (2,'Lv.100无极圣武'),
            (2,'L100无圣武'), (2,'fr无圣武'), (2,'羌圣武'), (2,'无'),
            (3,'无极圣武',0), (4,'帝皇之戎',900,1177),
            (14,'100万霆神律雷伊',900,1040), (16,'Lvh00万霆神律·雷伊',500,1040),
            (16,'0万霆神律雷伊',500,1040), (17,'万霆神律雷伊区',0,1040),
            (18,'不灭战魂·盖亚',0,1129), (18,'L归00圣光莫妮卡',600,1078),
            (19,'圣光莫妮卡',522,1078)]
        for args in observations:
            for _ in range(2):
                self.s.push(hud(*args),self.pics)
        self.assertEqual([p and p['name'] for p in self.s.slots['me']],
                         ['圣光格劳瑞','无极圣武','帝皇之戎','万霆神律·雷伊','不灭战魂·盖亚','圣光莫妮卡'])
        self.assertEqual(len(self.s.teams['me']),6)
        self.assertEqual(self.s.slots['me'][1]['hp'],0)
        self.assertEqual((self.s.last['me']['slot'], self.s.last['me']['hp']),(6,522))
        self.assertEqual(list(self.s.teams['enemy']), ['无极圣武'])
        self.assertEqual(self.s.slots['enemy'][0]['pct'],73.9)
        switches = [r['events']['me'] for r in self.s.rows if r['events']['me'].startswith('换上')]
        self.assertEqual(switches, ['换上 无极圣武','换上 帝皇之戎','换上 万霆神律·雷伊',
                                   '换上 不灭战魂·盖亚','换上 圣光莫妮卡'])
        self.assertFalse(any('换上' in r['summary'] for r in self.s.rows if r['me'].get('slot') is None))

    def test_weak_then_strong_read_upgrades_the_first_slot(self):
        for second in ('无极圣牛','无极圣'):
            with self.subTest(second=second):
                self.s.clear()
                for i,raw in enumerate(('无极圣五',second,'无极圣武'),1):
                    self.confirm(hud(i,raw))
                self.assertEqual([r['me']['slot'] for r in self.s.rows],[1,1,1])
                self.assertEqual(list(self.s.teams['me']),['无极圣武'])
                self.assertEqual(self.s.rows[0]['me']['raw_name'],'无极圣五')
                self.assertFalse(any('换上' in r['summary'] for r in self.s.rows))

    def test_ambiguous_text_does_not_take_a_slot_or_change_health(self):
        self.confirm(hud(1,'无极圣武',0))
        self.confirm(hud(2,'羌圣武'))
        self.assertEqual(self.s.slots['me'][0]['hp'],0)
        self.assertIsNone(self.s.last['me']['slot'])
        self.assertEqual(self.s.last['me']['raw_name'],'羌圣武')
        self.confirm(hud(3,'无极圣武',0))
        self.assertNotIn('出战', self.s.last['events']['me'])
        self.assertNotIn('换上', self.s.last['events']['me'])
        self.assertNotIn('换上', self.s.last['summary'])
        self.confirm(hud(4,'无'))
        self.s.correct('me','无极圣武')
        self.assertEqual(self.s.last['me']['source'],'manual')
        self.assertEqual(list(self.s.teams['me']),['无极圣武'])

    def test_enemy_junk_does_not_consume_slots_or_overwrite_ko(self):
        for turn,(name,pct) in enumerate([
                ('无极圣武',100),('L100无圣武',73.9),('无极圣武',0),
                ('无',100),('羌圣武',100),('无级圣五',100),('无极圣五',100),
                ('天启帝君',100),('帝皇之戎',100),('星辰万象·天启星魂',0),
                ('帝皇铠甲',48.3),('圣光莫妮卡',100),('天启帝君',43.7)],1):
            data = hud(turn,'无极圣武')
            data['enemy'].update(read_pet(name),pct=pct)
            self.confirm(data)
        self.assertEqual([p and p['name'] for p in self.s.slots['enemy']],
                         ['无极圣武','天启帝君','帝皇之戎','星辰万象·天启星魂','帝皇铠甲','圣光莫妮卡'])
        self.assertEqual(self.s.slots['enemy'][0]['pct'],0)
        self.assertEqual(self.s.last['enemy']['slot'],2)
        self.assertEqual(self.s.last['enemy']['pct'],43.7)
        self.assertEqual(list(self.s.teams['me']),['无极圣武'])
        for r in self.s.rows[3:7]:
            self.assertIsNone(r['enemy']['slot'])
            self.assertNotIn('换上',r['summary'])
            self.assertEqual(r['events']['enemy'],'')

    def test_two_uncertain_names_are_corrected_with_their_own_latest_photos(self):
        data = hud(1,'无')
        data['enemy'].update(read_pet('无'))
        self.confirm(data)
        latest = (object(),object())
        self.assertEqual(self.s.push(data,latest),'same')
        self.assertEqual(self.s.teams,{'me':{},'enemy':{}})
        self.s.correct('enemy','圣光莫妮卡')
        self.s.correct('me','无极圣武')
        self.assertIs(self.s.teams['me']['无极圣武'],latest[0])
        self.assertIs(self.s.teams['enemy']['圣光莫妮卡'],latest[1])
        self.assertEqual(self.s.last['enemy']['raw_name'],'无')
        self.s.clear()
        self.confirm(data)
        self.assertEqual(self.s.teams,{'me':{},'enemy':{}})

    def test_enemy_outside_book_can_be_confirmed_without_changing_text(self):
        data = hud(1,'迹')
        data['enemy'].update(read_pet('Lv.100新的对手'))
        self.confirm(data)
        self.assertTrue(self.s.last['enemy'].get('slot_pending'))
        self.s.correct('enemy','新的对手')
        data['turn'] = 2
        self.confirm(data)
        self.assertEqual(self.s.last['enemy']['source'],'manual')
        self.assertEqual(self.s.last['enemy']['slot'],1)

    def test_same_hp_cap_and_similar_verified_names_are_not_identity(self):
        for turn,raw in enumerate(('迹','帝皇之御','帝皇之戎','圣光灵神','圣光灵神SP','极渊DS-001','迹'),1):
            self.confirm(hud(turn,raw))
        self.assertEqual([r['me']['slot'] for r in self.s.rows], [1,2,3,4,5,6,1])

    def test_a_long_name_with_a_typo_does_not_summon_the_short_form(self):
        for name,typo,other in [('圣光灵神SP','圣光灵神5P','圣光灵神'),
                                ('星光·艾欧丽娅','星先·艾欧丽娅','艾欧丽娅')]:
            with self.subTest(name=name):
                self.s.clear()
                for turn,raw in enumerate((name,typo,name,other),1):
                    self.confirm(hud(turn,raw))
                self.assertEqual([r['me']['slot'] for r in self.s.rows],[1,1,1,2])

    def test_corrupt_level_then_missing_hp_does_not_admit_another_alias(self):
        self.confirm(hud(1,'妩100无极圣五'))
        self.confirm(hud(2,'无极圣武'))
        gap = hud(3,'无极圣武')
        gap['me'].update(hp=None,max=None,pct=None)
        self.confirm(gap)
        self.confirm(hud(4,'无级圣五'))
        self.assertEqual(list(self.s.teams['me']),['无极圣武'])
        self.assertIsNone(self.s.slots['me'][0]['max'])
        self.assertIsNone(self.s.slots['me'][0]['hp'])
        self.assertEqual(self.s.rows[0]['me']['raw_name'],'妩100无极圣五')

    def test_first_read_with_two_bad_glyphs_then_clear_name(self):
        for wrong,real in [('无级圣五','无极圣武'),('Lv.100羌圣武','无极圣武'),
                           ('万霆种律电伊','万霆神律·雷伊'),('圣光莫呢咔','圣光莫妮卡')]:
            with self.subTest(raw=wrong):
                self.s.clear()
                self.confirm(hud(1,wrong))
                self.confirm(hud(1,real))
                self.assertEqual(list(self.s.teams['me']),[real])
                self.assertEqual(self.s.rows[0]['me']['raw_name'],wrong)
                self.assertNotIn('换上',self.s.last['events']['me'])

    def test_unrelated_unlisted_pet_is_not_merged_on_identical_bars(self):
        for unlisted,known in [('新的对手','无极圣武'),('雷伊','圣霆雷伊'),('莫妮卡','圣光莫妮卡')]:
            with self.subTest(name=unlisted):
                self.s.clear()
                self.confirm(hud(1,'Lv.100'+unlisted))
                self.confirm(hud(1,known))
                self.assertEqual(list(self.s.teams['me']),[unlisted,known])

    def test_clear_level_allows_a_short_unlisted_pet_with_a_new_cap(self):
        self.confirm(hud(1,'Lv.100雷伊',755,1024))
        self.assertEqual(self.s.last['me']['slot'],1)
        self.assertEqual(self.s.last['me']['source'],'unverified')
        self.confirm(hud(2,'Lv.100无极圣武'))
        self.assertEqual(self.s.last['me']['slot'],2)

    def test_marking_status_after_ocr_gap_does_not_recreate_switch(self):
        self.confirm(hud(1,'无极圣武'))
        self.confirm(hud(2,'无'))
        self.confirm(hud(2,'无极圣武',840))
        self.assertTrue(self.s.mark_state('me','immune'))
        self.assertEqual(self.s.last['events']['me'],'免控')
        self.assertNotIn('我方体力',self.s.last['summary'])

    def test_manual_confirmation_of_unresolved_pet_keeps_its_picture(self):
        self.confirm(hud(1,'无'))
        self.assertEqual(self.s.teams['me'],{})
        self.s.correct('me','无极圣武')
        self.assertIs(self.s.teams['me']['无极圣武'],self.pics[0])
        self.assertEqual(self.s.last['me']['slot'],1)
        self.assertNotIn('slot_pending', self.s.last['me'])
        json.dumps(self.s.rows,allow_nan=False)

    def test_video_caption_is_not_a_pet_and_corrupt_level_prefix_is_retained_as_raw(self):
        from liveboard.reader import read_pet
        self.assertIsNone(read_pet('历0号史上首个ai百星圣皇')['name'])
        self.assertIsNone(read_pet('直播无极圣武')['name'])
        foe = read_pet('妩100艾夏拉')
        self.assertEqual(foe['name'],'艾夏拉')
        self.assertEqual(foe['source'],'matched')
        self.assertEqual(foe['raw_name'],'妩100艾夏拉')

    def test_manual_merge_preserves_holes_and_refills_first_free(self):
        for i,name in enumerate(('帝皇之戎','错误名称','下一只','错误名称')):
            self.s.push(frame(i+1,name),self.pics,'image')
        self.s.correct('me','帝皇之戎')
        self.assertEqual([r['me']['slot'] for r in self.s.rows],[1,1,3,1])
        self.assertIsNone(self.s.slots['me'][1])
        self.s.push(frame(5,'新成员'),self.pics,'image')
        self.assertEqual(self.s.last['me']['slot'],2)
        self.assertEqual(self.s.slots['me'][2]['name'],'下一只')
        json.dumps(self.s.rows,allow_nan=False)

    def test_verified_name_supersedes_earlier_misread_without_moving(self):
        row = frame(name='帝皇之戌')
        row['me'].update(source='unverified',raw_name='帝皇之戌')
        self.s.push(row,self.pics,'image')
        row = frame(4)
        row['me'].update(source='ocr', id=4950)
        self.s.push(row,self.pics,'image')
        self.assertEqual(self.s.last['me']['slot'],1)
        self.assertEqual(list(self.s.teams['me']),['帝皇之戎'])
        self.assertEqual(self.s.rows[0]['me']['name'],'帝皇之戎')
        self.assertEqual(self.s.rows[0]['me']['source'],'matched')

    def test_compact_events_keep_detailed_export_only(self):
        self.confirm(frame())
        self.confirm(frame(turn=4,hp=357,pp=4))
        self.assertEqual(self.s.last['skills'][0]['pp'],4)
        self.assertNotIn('PP',self.s.last['summary'])
        self.assertNotIn('PP',str(self.s.last['events']))
        self.assertNotIn('357',str(self.s.last['events']))
        self.assertIn('受伤',self.s.last['events']['me'])
        self.assertNotIn('技能甲',self.s.last['events']['me'])

    def test_late_damage_and_skill_change_confirm_on_same_frame(self):
        self.confirm(frame())
        drop = frame()
        drop['enemy']['pct'] = 75.
        self.confirm(drop)
        evidence = self.s.last
        simultaneously = dict(frame(pp=4),damage=250)
        simultaneously['enemy']['pct'] = 75.
        self.confirm(simultaneously)
        self.assertEqual(evidence['enemy_drop']['loss'],250)
        self.assertEqual(evidence['skills'][0]['pp'],5)
        self.assertNotIn('enemy_drop',self.s.last)
        self.assertEqual(self.s.last['enemy']['estimate']['samples'],1)
        self.assertEqual(self.s.last['skills'][0]['pp'],4)
        self.assertNotIn('PP',self.s.last['summary'])
        self.assertNotIn('skill_events',self.s.last)
        self.push(simultaneously,'same')

    def test_pp_settling_after_turn_change_keeps_gap_without_reporting_a_move(self):
        self.confirm(frame())
        self.push(frame(turn=4),'pending')
        self.push(frame(turn=4,pp=4),'added')
        gap = self.s.last
        self.push(frame(turn=4,pp=4),'added')
        self.assertIsNone(gap['skills'][0]['pp'])
        self.assertNotIn('PP',gap['summary'])
        self.assertEqual(self.s.last['skills'][0]['pp'],4)
        self.assertNotIn('PP',self.s.last['summary'])
        self.assertEqual(self.s.last['events']['me'],'')
        self.push(frame(turn=4,pp=4),'same')
        self.assertEqual(len(self.s.rows),3)

    def test_pp_comparison_cannot_bridge_switch_skill_change_or_missing_name(self):
        for middle in (frame(turn=4,name='替补',pp=None), frame(turn=4,name=None,pp=None),
                       frame(turn=4,skill='技能乙',pp=None), frame(turn=4,skill=None,pp=None)):
            with self.subTest(middle=middle):
                self.s.clear()
                self.confirm(frame())
                self.confirm(middle)
                self.confirm(frame(turn=4,pp=4))
                self.assertNotIn('PP',self.s.last['summary'])
                self.assertNotIn('次数',self.s.last['events']['me'])

    def test_five_observed_pp_counters_export_but_never_imply_a_move(self):
        for pp in (5,4,0,3):
            data = frame(pp=pp)
            data['skills'] = [dict(data['skills'][0],slot=i,source=source)
                              for i,source in enumerate(('ocr','matched','candidate','unverified','ocr'),1)]
            self.confirm(data)
        rows = json.loads(json.dumps(self.s.rows))
        self.assertEqual([[s['pp'] for s in row['skills']] for row in rows],[[n]*5 for n in (5,4,0,3)])
        for row in rows:
            self.assertNotIn('skill_events',row)
            self.assertNotRegex(row['summary']+str(row['events']),'技能|次数|PP')

    def test_several_counters_cleared_while_healing_only_reports_health(self):
        for turn, hp, pp in ((3,400,5),(4,450,0)):
            data = frame(turn=turn,hp=hp,pp=pp)
            data['skills'].append(dict(data['skills'][0],slot=1,name='技能乙'))
            self.confirm(data)
        self.assertIn('回复',self.s.last['events']['me'])
        self.assertNotRegex(self.s.last['summary']+str(self.s.last['events']),'技能|次数|PP')
        self.assertEqual([s['pp'] for s in self.s.last['skills']],[0,0])

    def test_manual_conditions_are_per_visible_member_and_current_turn_only(self):
        self.assertFalse(self.s.mark_state('me','immune'))
        self.confirm(frame())
        self.assertTrue(self.s.mark_state('me','controlled'))
        self.assertTrue(self.s.mark_state('enemy','immune'))
        self.assertFalse(self.s.mark_state('enemy','mystery'))
        self.push(frame(),'same')
        self.assertEqual(len(self.s.rows),1)
        self.assertEqual(self.s.last['status'],'controlled')
        self.assertEqual(self.s.last['enemy']['condition'],'immune')
        self.assertIn('受控',self.s.last['events']['me'])
        self.confirm(frame(hp=317))
        self.assertEqual(self.s.last['me']['condition_source'],'manual')
        self.assertEqual(self.s.last['enemy']['condition'],'immune')
        self.confirm(frame(name='换人'))
        self.assertEqual(self.s.last['status'],'unknown')
        self.assertEqual(self.s.last['enemy']['condition'],'immune')
        self.assertTrue(self.s.mark_state('enemy','unknown'))
        self.assertNotIn('condition',self.s.last['enemy'])
        self.assertEqual(self.s.rows[0]['enemy']['condition'],'immune')
        self.s.mark_state('enemy','normal')
        self.confirm(frame(turn=4))
        self.assertNotIn('condition', self.s.last['enemy'])
        self.confirm(frame(turn=4,hp=0))
        self.assertFalse(self.s.mark_state('me','controlled'))
        self.s.clear()
        self.confirm(frame())
        self.assertEqual(self.s.last['status'],'unknown')

    def test_readiness_requires_both_bars_and_all_five_visible_counters(self):
        from liveboard.session import readiness
        data = frame(hp=0)
        for s in ('me','enemy'):
            data[s].update(slot=1,source='ocr')
        self.assertEqual(readiness(data),(True, True, False))
        data['skills'] = [dict(data['skills'][0],slot=i,pp=0) for i in range(1,6)]
        self.assertEqual(readiness(data),(True,True,True))
        data['skills'][1]['pp'] = None
        data['enemy'].update(source='matched',pct=None)
        self.assertEqual(readiness(data),(False,False,False))
        data['skills'][1]['pp'] = 7
        self.assertFalse(readiness(data)[2])
        data['skills'][1].update(slot=1,pp=4)
        self.assertFalse(readiness(data)[2])


class BannerLog(unittest.TestCase):
    ours = dict(side='me',name='撞击',raw_name='撞击',source='ocr',owner='圣光莫妮卡')
    theirs = dict(side='enemy',name='问剑',raw_name='同剑',source='matched',owner='无极圣武')

    def setUp(self):
        self.s = Session()

    def push(self, *banners, turn=3, name='圣光莫妮卡', hp=1078, source='live', **fields):
        data = dict(hud(turn,name,hp,1078),banners=list(banners),**fields)
        return self.s.push(data,(None,None),source)

    def events(self):
        return [event for row in self.s.rows for event in row.get('skill_events',[])]

    def test_sides_confirm_in_order_without_pp_or_health_changes(self):
        self.assertEqual(self.push(self.theirs),'pending')
        self.assertEqual(self.events(),[])
        self.assertEqual(self.push(self.ours,self.theirs),'added')
        self.assertEqual(self.events(),[self.theirs])
        self.assertEqual(self.push(self.ours,self.theirs),'updated')
        self.assertEqual(self.events(),[self.theirs,self.ours])
        self.assertEqual(self.push(self.theirs,self.ours),'same')
        self.assertEqual(len(self.s.rows),1)
        row = self.s.last
        self.assertNotIn('banners',row)
        self.assertNotRegex(str(row['events']),'撞击|问剑')
        self.assertIn('问剑（待核）',row['summary'])
        self.assertIn('撞击',row['summary'])
        self.assertTrue(self.s.mark_state('me','immune'))
        self.assertEqual(self.events(),[self.theirs,self.ours])

    def test_unreadable_slots_do_not_block_banner_or_upgrade_a_near_match(self):
        exact = dict(self.theirs,source='ocr',raw_name=self.theirs['name'])
        self.push(self.theirs,skills=[])
        self.push(exact)
        self.assertEqual(self.events(),[self.theirs])
        self.assertIsNone(self.s.last['skills'][0]['pp'])
        self.push(exact)
        self.assertEqual(self.s.last['skills'][0]['pp'],5)
        self.assertEqual(self.events(),[self.theirs])

    def test_mirrored_pets_can_show_the_same_banner_on_both_sides(self):
        foe = dict(read_pet(self.ours['owner']),pct=100.,digits=1)
        theirs = dict(self.ours,side='enemy')
        for _ in range(2):
            self.push(theirs,self.ours,enemy=foe)
        self.assertEqual(self.events(),[theirs,self.ours])
        self.assertTrue(self.s.correct('me','圣光莫妮卡'))
        self.assertEqual(self.events(),[theirs,self.ours])

    def test_lingering_banner_survives_switch_interruption_and_turn_without_replay(self):
        for _ in range(2):
            self.push(self.ours)
        self.push()
        self.s.interrupt()
        for _ in range(2):
            self.push(self.ours,turn=4)
            self.push(turn=4,name='无')
        switched = dict(self.ours,owner='帝皇之御')
        for _ in range(2):
            self.push(switched,turn=4,name='帝皇之御')
        self.assertEqual(self.events(),[self.ours])
        for _ in range(2):
            self.push(turn=4,name='帝皇之御')
        for _ in range(2):
            self.push(switched,turn=4,name='帝皇之御')
        self.assertEqual(self.events(),[self.ours,switched])
        self.assertEqual(self.s.last['skill_events'],[switched])

    def test_banner_must_agree_with_owner_and_must_not_follow_name_correction(self):
        wrong = dict(self.ours,owner='帝皇之御')
        self.push(wrong)
        self.push(wrong)
        self.assertEqual(self.events(),[])
        self.s.clear()
        self.push(self.ours,self.theirs,source='image')
        self.push(self.ours,self.theirs,source='image')
        self.assertEqual(self.events(),[self.ours,self.theirs])
        self.assertTrue(self.s.correct('me','帝皇之御'))
        self.assertEqual(self.events(),[self.theirs])
        self.assertNotIn('撞击',self.s.last['summary'])
        self.assertIn('问剑',self.s.last['summary'])

    def test_no_pending_banner_spans_ambiguous_actor_or_changed_turn(self):
        self.push(self.ours,self.theirs)
        for _ in range(2):
            self.push(self.ours,self.theirs,turn=4)
        self.assertEqual(self.events(),[])
        self.s.clear()
        for _ in range(2):
            self.push(self.ours,self.theirs,name='圣光莫你卡')
        self.push(self.ours)
        self.push(self.ours)
        self.assertEqual(self.events(),[self.theirs])

    def test_independent_confirmation_during_changing_bar_and_popup(self):
        self.push()
        self.push()
        white = dict(side='me',kind='true',amount=100)
        self.push(self.ours,popups=[white])
        self.assertEqual(self.push(self.ours,hp=978,popups=[white]),'updated')
        self.assertEqual(self.s.last['me']['hp'],1078)
        self.assertEqual(self.s.last['damage_events'],[white])
        self.assertEqual(self.events(),[self.ours])
        self.assertEqual(self.push(self.ours,hp=978,popups=[white]),'added')
        self.assertNotIn('skill_events',self.s.last)
        self.assertNotIn('damage_events',self.s.last)

    def test_malformed_or_unconfirmed_text_never_enters_the_log(self):
        for bad in (None,{},dict(self.ours,side='other'),dict(self.ours,name=''),
                    dict(self.ours,raw_name=None),dict(self.ours,source='candidate')):
            self.push(bad)
            self.push(bad)
        self.push(self.ours)
        self.push()
        self.assertEqual(self.events(),[])
        self.assertNotIn('banners',self.s.last)

    def test_two_conflicting_titles_on_one_side_do_not_suppress_the_other_side(self):
        other = dict(self.ours,name='念动力',raw_name='念动力')
        for _ in range(2):
            self.push(self.ours,other,self.theirs)
        self.assertEqual(self.events(),[self.theirs])

    def test_unreadable_title_with_visible_strip_does_not_rearm_the_same_banner(self):
        self.push()
        self.push()
        self.assertEqual(self.push(self.ours),'pending')
        self.push(self.ours)
        for _ in range(3):
            self.push(raw={'banners':{'me':['','未读清']}})
        self.push(self.ours)
        self.push(self.ours)
        self.assertEqual(self.events(),[self.ours])
        self.push()
        self.push()
        self.push(self.ours)
        self.push(self.ours)
        self.assertEqual(self.events(),[self.ours,self.ours])

    def test_corrected_name_can_validate_subsequent_titles_from_the_same_side(self):
        self.push(name='莫妮卡',source='image')
        self.assertTrue(self.s.correct('me','圣光莫妮卡'))
        for _ in range(2):
            self.push(name='莫妮卡',raw={'banners':{'me':['神灵涤荡','']}})
        self.assertEqual([event['name'] for event in self.events()],['神灵涤荡'])

    def test_exact_distinctive_banner_with_matched_actor_stays_flagged_and_cannot_confirm_damage(self):
        enemy = dict(read_pet('夭奔流·东辉'),pct=100.,digits=1)
        self.assertEqual(enemy['source'],'matched')
        event = dict(side='enemy',owner='天奔流·东辉',name='狂浪之心',raw_name='狂浪之心',source='ocr')
        hit = dict(side='enemy',kind='red',amount=100)
        for _ in range(2):
            self.push(event,enemy=enemy,raw={'banners':{'enemy':['狂浪之心','狂浪之心','']}},
                      popups=[hit])
        self.assertEqual(self.events(),[dict(event,owner_pending=True)])
        self.assertIn('精灵待核',self.s.last['summary'])
        self.assertNotIn('damage_events',self.s.last)
        self.assertEqual(self.s.last['enemy']['source'],'matched')
        self.assertTrue(self.s.correct('enemy','天奔流·东辉'))
        self.assertEqual(self.events(),[event])
        self.assertNotIn('精灵待核',self.s.last['summary'])
        self.assertTrue(self.s.correct('enemy','无极圣武'))
        self.assertEqual(self.events(),[])

    def test_uncertain_owner_rejects_shared_titles_and_single_or_inexact_read(self):
        for title,texts in [('撞击',['撞击','撞击']),('神灵涤荡',['神灵涤荡','']),
                            ('神灵涤荡',['神另涤荡','神另涤荡'])]:
            self.s.clear()
            for _ in range(2):
                self.push(dict(self.ours,name=title,raw_name=texts[0]),name='圣光莫你卡',
                          raw={'banners':{'me':texts}})
            self.assertEqual(self.events(),[])


class PopupLog(unittest.TestCase):
    def test_green_amounts_confirm_by_side_without_becoming_damage(self):
        gain = dict(side='enemy',amount=125)
        ours = dict(side='me',amount=125)
        for _ in range(4):
            self.push(heals=[gain,gain,ours])
        self.assertEqual(self.s.last.get('heal_events'),[gain,gain,ours])
        self.assertNotIn('heals',self.s.last)
        self.assertNotIn('damage_events',self.s.last)
        self.assertNotIn('enemy_drop',self.s.last)
        for _ in range(2):
            self.push()
        for _ in range(2):
            self.push(heals=[ours])
        self.assertEqual(self.s.last['heal_events'],[gain,gain,ours,ours])

    def test_green_amounts_reject_bad_values_and_switch_during_confirmation(self):
        for _ in range(2):
            self.push(heals=[None,dict(side='me',amount=True),dict(side='me',amount=-50),
                             dict(side='other',amount=50),dict(side='me',amount=0)])
        gain = dict(side='me',amount=50)
        self.push(heals=[gain])
        for _ in range(3):
            self.push(heals=[gain],me=frame(name='替补')['me'])
        self.assertFalse(any(r.get('heal_events') for r in self.s.rows))

    def test_lingering_numbers_do_not_repeat_as_bar_changes_next_turn(self):
        for gain in (True,False):
            self.s.clear()
            data = (dict(heals=[dict(side='me',amount=50)]) if gain else
                    dict(popups=[dict(side='me',kind='true',amount=50)]))
            hp = 450 if gain else 350
            for turn,amount in [(3,400),(4,hp)]:
                for _ in range(2):
                    self.s.push(dict(frame(turn=turn,hp=amount),**data),(None,None))
            self.assertEqual(self.s.turns()[4]['changes']['me'],[])
            for _ in range(2):
                self.s.push(frame(turn=4,hp=hp),(None,None))
            for _ in range(2):
                self.s.push(frame(turn=4,hp=hp+(50 if gain else -50)),(None,None))
            self.assertEqual(self.s.turns()[4]['changes']['me'],[('gain' if gain else 'loss',50)])

    def test_carried_heal_only_suppresses_the_matching_side_until_it_clears(self):
        green = [dict(side='enemy',amount=50)]
        for turn,hp,pct,heals in [(3,400,75,green),(4,450,80,green),(4,450,80,[]),(4,450,85,green)]:
            data = dict(frame(turn=turn,hp=hp),heals=heals)
            data['enemy']['pct'] = pct
            for _ in range(2):
                self.s.push(data,(None,None))
            if hp == 450 and pct == 80:
                self.assertEqual(self.s.turns()[4]['changes'],{'me':[('gain',50)],'enemy':[]})
        self.assertEqual(self.s.turns()[3]['heals'],green)
        self.assertEqual(self.s.turns()[4]['heals'],green)

    red = dict(side='enemy',kind='red',amount=250)
    pink = dict(side='enemy',kind='pink',amount=50)
    white = dict(side='me',kind='true',amount=50)

    def setUp(self):
        self.s = Session()

    def push(self, *popups, source='live', **kwargs):
        row = dict(frame(),**kwargs,popups=list(popups))
        return self.s.push(row,(None,None),source)

    def events(self):
        return [p for row in self.s.rows for p in row.get('damage_events',[])]

    def test_first_visible_needs_two_reads_and_does_not_become_net_loss(self):
        items = (self.red,self.pink,self.white)
        self.assertEqual(self.push(*items,damage_ambiguous=True),'pending')
        self.assertEqual(self.events(),[])
        self.assertEqual(self.push(*items,damage_ambiguous=True),'added')
        self.assertEqual(self.events(),list(items))
        self.assertNotIn('popups',self.s.last)
        self.assertNotIn('250',str(self.s.last['events']))
        for _ in range(2):
            self.push(*items,enemy=dict(name='对手',pct=70.,digits=1))
        self.assertEqual(self.events(),list(items))
        self.assertFalse(self.s.last.get('damage_events'))
        self.assertIsNone(self.s.last['enemy_drop']['loss'])
        self.assertNotIn('estimate',self.s.last['enemy'])

    def test_same_amount_on_two_lines_and_repeated_hits_without_core_change(self):
        self.push()
        self.push()
        self.push(self.pink,self.pink)
        self.assertEqual(self.push(self.pink),'updated')
        self.assertEqual(self.events(),[self.pink])
        self.push(self.pink,self.pink)
        self.assertEqual(self.push(self.pink,self.pink),'updated')
        self.push(self.pink)
        self.push(self.pink,self.pink)
        self.assertEqual(self.push(self.pink,self.pink),'same')
        self.assertEqual(self.events(),[self.pink]*2)
        self.push()
        self.push()
        self.push(self.pink,self.pink)
        self.assertEqual(self.push(self.pink,self.pink),'updated')
        self.assertEqual(self.events(),[self.pink]*4)
        self.assertEqual(len(self.s.rows),1)
        self.s.mark_state('me','immune')
        self.s.correct('enemy','帝皇之御')
        self.assertEqual(self.events(),[self.pink]*4)
        json.dumps(self.s.rows,allow_nan=False)

    def test_multiple_readable_lines_can_change_while_net_loss_stays_ambiguous(self):
        for pair in ((self.red,self.pink),(self.pink,self.pink),(self.red,self.pink)):
            self.push(*pair,damage_ambiguous=True)
            self.push(*reversed(pair),damage_ambiguous=True)
        self.assertCountEqual(self.events(),[self.red,self.pink]*2)
        self.assertNotIn('estimate',self.s.last['enemy'])

    def test_persistent_hits_do_not_follow_switch_turn_or_interruption(self):
        for _ in range(2):
            self.push(self.red)
        self.push()
        self.push(self.red)
        self.s.interrupt()
        for _ in range(3):
            self.push(self.red,turn=4)
        self.s.push(None,(None,None))
        for _ in range(2):
            self.push(turn=4,enemy=dict(name=None,source='missing'))
        for _ in range(3):
            self.push(self.red,turn=4,enemy=dict(name='新对手'))
        self.assertEqual(self.events(),[self.red])
        self.assertFalse(self.s.last.get('damage_events'))
        self.s.clear()
        for _ in range(2):
            self.push(self.red)
        self.assertEqual(self.events(),[self.red])

    def test_occluded_or_switched_target_does_not_gain_a_pending_hit(self):
        self.push(self.red,self.white)
        other = dict(name='替补')
        for _ in range(2):
            self.push(self.red,self.white,enemy=other)
        self.assertEqual(self.events(),[self.white])
        for _ in range(2):
            self.push(self.pink,enemy=dict(name='替补',source='matched'))
        for _ in range(2):
            self.push(self.pink,enemy=other)
        self.assertEqual(self.events(),[self.white])

    def test_stable_number_survives_changing_bar_and_simultaneous_pp(self):
        self.push(self.red)
        changed = frame(hp=300,pp=4)
        self.push(self.red,**changed)
        self.assertEqual(self.push(**changed),'added')
        self.assertEqual(self.events(),[self.red])
        for _ in range(2):
            self.push(self.white,**frame(hp=300,pp=3))
        self.assertEqual(self.s.last['skills'][0]['pp'],3)
        self.assertEqual(self.s.last['damage_events'],[self.white])
        self.assertEqual(self.events(),[self.red,self.white])

    def test_turn_end_number_does_not_wait_for_an_unstable_bar(self):
        self.push()
        self.push()
        self.push(self.white)
        self.assertEqual(self.push(self.white,**frame(hp=350)),'updated')
        self.assertEqual(self.s.last['me']['hp'],400)
        self.assertEqual(self.s.last['damage_events'],[self.white])
        for _ in range(2):
            self.push(self.white,**frame(turn=4,hp=300))
        self.assertFalse(self.s.last.get('damage_events'))
        self.assertEqual(self.events(),[self.white])

    def test_still_image_only_records_valid_values_once(self):
        bad = [None,{},dict(self.red,kind='heal'),dict(self.red,side='other'),
               *(dict(self.red,amount=v) for v in (None,-1,0,True,1.2,'50'))]
        for _ in range(2):
            self.push(*bad,self.white,source='image')
        self.assertEqual(self.events(),[self.white])


if __name__ == '__main__':
    unittest.main()
