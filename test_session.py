"""Regression tests for native confirmation, name-based slots and export."""
import json
import unittest

from liveboard.session import Session


def frame(turn=3, name='帝皇之戎', hp=400, skill='技能甲', pp=5):
    return dict(turn=turn, usable=True, status='unknown', observed=7, total=15,
                me=dict(name=name, hp=hp, max=800, pct=hp / 8 if hp is not None else None),
                enemy=dict(name='对手', pct=100., digits=1),
                skills=[dict(slot=5, name=skill, raw_name=skill, pp=pp,
                             max_pp=5 if pp is not None else None, priority=2, power=120)])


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
        self.assertIn('技能甲 PP -5', self.s.last['summary'])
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

    def test_video_caption_is_not_a_pet_and_corrupt_level_prefix_is_retained_as_raw(self):
        from liveboard.reader import read_pet
        self.assertIsNone(read_pet('历0号史上首个ai百星圣皇')['name'])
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
        self.assertIn('PP -1',self.s.last['summary'])
        self.assertNotIn('PP',str(self.s.last['events']))
        self.assertNotIn('357',str(self.s.last['events']))
        self.assertIn('技能甲',self.s.last['events']['me'])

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


if __name__ == '__main__':
    unittest.main()
