"""Synthetic scores exercise the limits of inferring HP from rounded percentages."""
import json
import unittest
from unittest.mock import patch

from liveboard import health
from liveboard.reader import read_pet
from liveboard.session import Session
from tests.liveboard.test_session import frame


def shot(pct, turn=1, loss=None, name='天奔流·东辉', digits=1):
    data = frame(turn)
    data['enemy'].update(name=name, pct=pct, digits=digits, source='ocr')
    if loss is not None:
        data['damage'] = loss
    return data


class Inference(unittest.TestCase):
    def test_rail_uses_measured_gain_only_for_matching_health_bars(self):
        old,new = frame(hp=310),frame(turn=4,hp=460)
        old['me']['slot'] = new['me']['slot'] = 1
        self.assertEqual(health.bar_change(old,new,'me'),('gain',150))
        for fields in (dict(slot=2),dict(name='替补'),dict(max=1000),dict(source='matched'),
                       dict(slot=None),dict(percent_conflict=True)):
            with self.subTest(fields=fields):
                self.assertIsNone(health.bar_change(old,dict(new,me=dict(new['me'],**fields)),'me'))
        self.assertIsNone(health.bar_change(old,dict(new,turn=5),'me'))

    def test_percentage_change_is_not_an_exact_gain_or_a_precision_change(self):
        for a,b,expected in [((75,0),(75.4,1),None),((74.9,1),(75,0),None),
                             ((75,1),(75.1,1),('gain',None)),((75,0),(76,0),('gain',None)),
                             ((75,1),(81,None),None),((75,1),(72.3,1),('loss',None))]:
            old,new = shot(a[0],digits=a[1]),shot(b[0],digits=b[1])
            for row in (old,new):
                row['enemy'].update(slot=1,estimate=dict(current=10*row['enemy']['pct'],capacity=1000))
            self.assertEqual(health.bar_change(old,new,'enemy'),expected,(a,b))

    def test_integer_endpoint_solver_matches_exhaustive_small_health(self):
        for before,after,digits,loss in [(100,75,0,30),(91.7,66.7,1,30),
                                          (75,50.83,2,29),(65,41,0,31)]:
            sample = dict(before=before,after=after,from_digits=digits,to_digits=digits,loss=loss)
            actual = health.possible(sample)
            for mode in ('floor','round'):
                def display(h,m):
                    scale=10**digits
                    return (200*h*scale+(m if mode=='round' else 0))//(2*m)/scale
                valid = {m for m in range(1,221)
                         if any(display(h,m)==before and display(h-loss,m)==after
                                for h in range(loss,m+1))}
                self.assertEqual({m for k,m in actual if m<=220 and k==mode},valid)

    def test_ill_formed_samples_and_knockouts_are_not_fitted(self):
        sample = dict(before=100,after=75,from_digits=1,to_digits=1,loss=250)
        for change in (dict(after=0),dict(before=70),dict(loss=0),dict(loss=True),dict(loss=7.8),
                       dict(loss=100000),dict(to_digits=-1),dict(before=float('nan')),dict(after=None)):
            self.assertFalse(health.possible(dict(sample,**change)))

    def test_mixed_precision_keeps_both_display_rules_even_for_wide_ranges(self):
        sample = dict(before=75,after=74.4,from_digits=0,to_digits=1,loss=4)
        choices = health.possible(sample)
        self.assertIn(('round',1000),choices)  # 748 -> 744
        self.assertIn(('floor',720),choices)   # 540 -> 536
        self.assertNotIn(('floor',1000),choices)

    def test_interval_estimate_keeps_only_compatible_hp_within_each_maximum(self):
        # The two display rules overlap on some maxima. Count each once.
        row = dict(enemy=dict(slot=1,pct=60,digits=1),
                   enemy_drop=dict(before=80,after=60,from_digits=1,to_digits=1,loss=240))
        health.Estimates().apply(row)
        self.assertEqual(row['enemy']['estimate'],
                         dict(current=720,capacity=1200,min=1195,max=1205,
                              low=717,high=724,candidates=10,samples=1))


class HealthLog(unittest.TestCase):
    def setUp(self):
        self.session=Session()
        self.pics=(None,None)

    def pair(self,*a,**kw):
        row = shot(*a,**kw)
        self.session.push(row,self.pics)
        self.session.push(row,self.pics)
        return self.session.last

    def read_enemy(self, name, pct, loss=None):
        data = shot(pct,loss=loss)
        data['enemy'].update(read_pet(name))
        for _ in range(2):
            self.session.push(data,self.pics)
        return self.session.last

    def test_uncertain_enemy_does_not_inherit_estimate_or_relabel_confirmed_enemy(self):
        self.read_enemy('帝皇之戎',100)
        first = self.read_enemy('帝皇之戎',75,250)
        weak = self.read_enemy('帝皇之',50,250)
        self.assertIsNone(weak['enemy']['slot'])
        self.assertNotIn('estimate', weak['enemy'])
        self.assertNotIn('enemy_drop',weak)
        self.session.correct('enemy','帝皇之御')
        self.assertEqual(first['enemy']['id'],4950)
        self.assertEqual(first['enemy']['estimate']['current'],750)
        self.assertEqual(weak['enemy']['id'],3512)
        self.assertNotIn('estimate', weak['enemy'])
        back = self.read_enemy('帝皇之戎',65)
        self.assertEqual(back['enemy']['slot'],1)
        self.assertEqual(back['enemy']['estimate']['current'],650)

    def test_confirmed_gap_opens_manual_drop_without_reusing_popup(self):
        self.read_enemy('无极圣武',100)
        first = self.read_enemy('无极圣武',75,250)
        weak = self.read_enemy('无级圣五',50,250)
        self.assertNotIn('enemy_drop',weak)
        self.session.correct('enemy','无极圣武')
        self.assertEqual(first['enemy_drop']['loss'],250)
        self.assertIsNone(weak['enemy_drop']['loss'])
        self.assertTrue(self.session.set_loss(weak,250))
        self.assertEqual(weak['enemy']['estimate']['samples'],2)
        self.assertEqual(weak['enemy']['estimate']['current'],500)

    def test_correct_fuzzy_alias_does_not_move_confirmed_name_damage_or_portrait(self):
        first_pic, other_pic = object(), object()
        self.pics = (None,first_pic)
        self.read_enemy('帝皇之戎',100)
        first = self.read_enemy('帝皇之戎',75,250)
        self.pics = (None,other_pic)
        weak = self.read_enemy('帝皇戎',55)
        self.assertEqual(weak['enemy']['source'],'matched')
        self.session.correct('enemy','帝皇之御')
        self.assertEqual((first['enemy']['id'],first['enemy']['slot']),(4950,1))
        self.assertEqual(first['enemy']['estimate']['current'],750)
        self.assertEqual((weak['enemy']['id'],weak['enemy']['slot']),(3512,2))
        self.assertNotIn('enemy_drop',weak)
        self.assertNotIn('estimate',weak['enemy'])
        self.assertEqual(self.session.teams['enemy'],{'帝皇之戎':first_pic,'帝皇之御':other_pic})
        self.assertEqual(self.read_enemy('帝皇之戎',70)['enemy']['slot'],1)
        self.assertEqual(self.read_enemy('帝皇戎',45)['enemy']['slot'],2)

    def test_continuous_popup_consumed_once_across_switch_or_ocr_gap(self):
        for raw in ('帝皇之戎','无级圣五','L100无圣武'):
            with self.subTest(raw=raw):
                self.session.clear()
                self.read_enemy('无极圣武',100)
                self.read_enemy('无极圣武',75,250)
                switched = raw=='帝皇之戎'
                target = raw if switched else '无极圣武'
                self.read_enemy(raw,100 if switched else 75,250)
                self.read_enemy(target,100 if switched else 75,250)
                step = self.read_enemy(target,75 if switched else 50,250)
                self.assertIsNone(step['enemy_drop']['loss'])
                self.read_enemy(target,75 if switched else 50)
                next_step = self.read_enemy(target,50 if switched else 25,250)
                self.assertEqual(next_step['enemy_drop']['loss'],250)

    def test_same_pet_only_infer_after_two_reads_and_keep_real_observations(self):
        self.assertNotIn('estimate',self.pair(100)['enemy'])
        self.session.push(shot(75,loss=250),self.pics)
        self.assertEqual(len(self.session.rows),1)
        self.session.push(shot(75,loss=250),self.pics)
        last=self.session.last
        self.assertEqual((last['enemy_drop']['source'],last['enemy_drop']['loss']),('ocr',250))
        est=last['enemy']['estimate']
        self.assertLessEqual(est['min'],1000)
        self.assertGreaterEqual(est['max'],1000)
        self.assertEqual((est['current'],est['capacity']),(750,1000))
        self.assertNotIn('hp',last['enemy'])
        self.assertEqual(last['enemy']['pct'],75)
        self.pair(75,loss=250)
        self.assertEqual(len(self.session.rows),2)
        self.assertEqual(self.session.slots['enemy'][0]['estimate'],est)
        self.assertNotIn('estimate',self.pair(63,2,name='萨特')['enemy'])
        again=self.pair(63,3)['enemy']['estimate']
        self.assertEqual(again['current'],630)
        self.assertEqual(again['samples'],1)
        json.dumps(self.session.rows,allow_nan=False)

    def test_donghui_switch_does_not_mix_bv12bs3zseg2_hits(self):
        from pvp.evidence import observations
        for row in observations():
            hit, t = row['hit'], row['turn']
            self.pair(hit['from_pct'], t)
            self.pair(hit['to_pct'], t, hit['damage'])
        est = self.pair(56.8,9)['enemy']['estimate']
        self.assertEqual((est['min'],est['max'],est['samples']), (1099,1100,3))
        switched = self.pair(55.2,9,483,name='墨影星魂')
        self.assertFalse(switched.get('enemy_drop'))
        self.assertNotIn('estimate', switched['enemy'])
        self.pair(68.1,10,name='墨影星魂')
        fresh = self.pair(32.7,10,382,name='墨影星魂')['enemy']['estimate']
        self.assertEqual((fresh['min'],fresh['max'],fresh['samples']), (1078,1081,1))

    def test_damage_visible_before_or_after_bar_updates(self):
        for early in (True,False):
            self.session.clear()
            self.pair(100)
            if early:
                self.pair(100,loss=180)
                self.pair(82)
            else:
                self.pair(82)
                self.pair(82,loss=180)
            row=self.session.last
            self.assertEqual(row['enemy_drop']['loss'],180)
            self.assertEqual(row['enemy']['estimate']['current'],820)
            self.assertEqual(len(self.session.rows),2)
            self.assertNotIn('estimate',self.pair(0,2,loss=180)['enemy'])

    def test_overlapping_popup_mixed_damage_healing_switch_and_turn_gap(self):
        for scenario in ('stack','switch','gap','heal','interrupt','stale','single','ambiguous'):
            self.session.clear()
            with patch('liveboard.health.monotonic',return_value=0.) as timer:
                self.pair(100)
                if scenario=='single':
                    self.session.push(shot(100,loss=250),self.pics)
                else:
                    self.pair(100,loss=250)
                if scenario=='stack':
                    self.pair(100,loss=170)
                elif scenario=='switch':
                    self.pair(100,name='另一只')
                elif scenario=='heal':
                    self.pair(99)
                    self.pair(100,loss=250)
                elif scenario=='interrupt':
                    self.session.interrupt()
                elif scenario=='stale':
                    timer.return_value=9.
                elif scenario=='ambiguous':
                    self.session.push(dict(shot(100),damage_ambiguous=True),self.pics)
                row=self.pair(75,4 if scenario=='gap' else 1)
                self.assertNotIn('estimate',row['enemy'],scenario)
                self.assertFalse(row.get('enemy_drop',{}).get('loss'),scenario)

    def test_manual_net_loss_two_samples_conflict_recovery_and_reset(self):
        self.pair(100)
        first=self.pair(75,2)
        self.assertFalse(first['enemy_drop'].get('loss'))
        self.assertTrue(self.session.set_loss(first,250))
        self.assertEqual(first['enemy_drop']['source'],'manual')
        second=self.pair(50,3)
        self.assertFalse(self.session.set_loss(second,350))
        self.assertNotIn('estimate',second['enemy'])
        self.assertEqual(second['enemy_drop']['state'],'conflict')
        self.assertTrue(self.session.set_loss(second,250))
        self.assertEqual(second['enemy']['estimate']['samples'],2)
        self.assertTrue(self.session.set_loss(first,None))
        self.assertEqual(second['enemy']['estimate']['samples'],1)
        self.assertTrue(self.session.set_loss(second,None))
        self.assertNotIn('estimate',second['enemy'])
        self.assertFalse(self.session.set_loss(first,-1))
        self.assertFalse(self.session.set_loss(first,0))
        self.session.clear()
        self.assertFalse(self.session.set_loss(first,250))
        self.assertNotIn('estimate',self.pair(50)['enemy'])

    def test_same_popup_cannot_pay_for_two_drops(self):
        self.pair(100)
        self.pair(75,loss=250)
        step=self.pair(50,2,loss=250)
        self.assertFalse(step['enemy_drop'].get('loss'))
        self.assertEqual(step['enemy']['estimate']['samples'],1)
        self.pair(50,2)
        self.pair(25,3,loss=250)
        self.assertEqual(self.session.last['enemy']['estimate']['samples'],2)

    def test_equal_damage_needs_same_enemy_color_even_if_our_popup_changes(self):
        colors = ('red','pink','true')
        for first in colors:
            for second in colors:
                with self.subTest(first=first,second=second):
                    self.session.clear()
                    self.pair(100)
                    for mine,theirs in (('pink',first),('red',second)):
                        data = shot(75,loss=250)
                        data['popups'] = [dict(side='me',kind=mine,amount=250),
                                          dict(side='enemy',kind=theirs,amount=250)]
                        self.session.push(data,self.pics)
                    row = self.session.last
                    self.assertEqual(row['enemy_drop']['loss'],250 if first == second else None)
                    self.assertEqual('estimate' in row['enemy'],first == second)

    def test_no_crossing_interrupt_and_late_damage_does_not_span_a_new_drop(self):
        self.pair(100)
        self.session.interrupt()
        self.pair(75,loss=250)
        self.pair(75,loss=250)
        self.assertNotIn('estimate',self.session.last['enemy'])
        self.pair(75)
        self.pair(50,2)
        self.pair(25,2,loss=250)
        self.assertNotIn('estimate',self.session.last['enemy'])

    def test_ambiguous_frames_can_recover_after_a_clean_read(self):
        with patch('liveboard.health.monotonic',return_value=0.) as timer:
            self.pair(100)
            self.session.push(dict(shot(100),damage_ambiguous=True),self.pics)
            self.pair(75,loss=250)
            self.assertNotIn('estimate',self.session.last['enemy'])
            self.pair(75)
            timer.return_value=1.
            self.pair(75)
            timer.return_value=2.
            self.pair(75)
            self.pair(50,2,loss=250)
            self.assertEqual(self.session.last['enemy']['estimate']['current'],500)

    def test_one_tenth_display_change_does_not_invent_a_health_cap(self):
        self.pair(100)
        self.pair(99.9,loss=1)
        self.assertNotIn('estimate',self.session.last['enemy'])
        self.pair(99.9)
        self.pair(74.9,2,loss=250)
        self.assertIn('estimate',self.session.last['enemy'])

    def test_mixed_precision_small_loss_checks_previous_fit_without_false_conflict(self):
        self.pair(100)
        self.pair(75,loss=252,digits=0)
        self.pair(75,digits=0)
        row = self.pair(74.4,loss=4)
        self.assertEqual(row['enemy_drop']['state'],'accepted')
        self.assertIn(('round',1000),self.session.estimates.fits[1][0])
        self.assertEqual(row['enemy']['estimate']['samples'],2)
        self.assertFalse(self.session.set_loss(row,80))
        self.assertEqual(row['enemy']['estimate_state'],'conflict')
        self.assertTrue(self.session.set_loss(row,4))

    def test_overly_broad_first_sample_does_not_poison_next_fit(self):
        self.pair(75,digits=0)
        row = self.pair(74.4,loss=4)
        self.assertEqual(row['enemy_drop']['state'],'weak')
        self.assertNotIn('estimate',row['enemy'])
        self.pair(74.4)
        fitted = self.pair(54.4,loss=200)['enemy']['estimate']
        self.assertEqual((fitted['current'],fitted['capacity']),(544,1000))

    def test_transient_drop_then_recovery_does_not_apply_full_popup_as_net_loss(self):
        self.pair(100)
        self.pair(75,loss=250)
        self.pair(75)
        self.session.push(shot(50,loss=250),self.pics)
        row = self.pair(55,loss=250)
        self.assertIsNone(row['enemy_drop']['loss'])
        self.assertEqual(row['enemy']['estimate']['samples'],1)
        self.assertTrue(self.session.set_loss(row,200))
        self.assertEqual(row['enemy']['estimate']['current'],550)

    def test_status_upgrade_enables_calibration_and_persists_raw_text(self):
        data = shot(100)
        data['enemy'].update(source='matched',raw_name='丢奔流')
        for _ in range(2):
            self.session.push(data,self.pics)
        self.pair(100)
        self.assertEqual(self.session.last['enemy']['source'],'ocr')
        self.assertEqual(self.session.rows[0]['enemy']['raw_name'],'丢奔流')
        self.pair(75,loss=250)
        self.assertIn('estimate',self.session.last['enemy'])

    def test_image_pairs_need_user_check_and_mismatched_ids_never_join(self):
        for row in (shot(100),shot(75,loss=250)):
            self.session.push(row,self.pics,'image')
        self.assertNotIn('estimate',self.session.last['enemy'])
        self.assertTrue(self.session.set_loss(self.session.last,250))
        self.assertNotIn('enemy_drop',self.pair(55,2,loss=200,name='替补'))
        self.assertNotIn('enemy_drop',self.pair(35,6,loss=200,name='替补'))
        self.assertNotIn('enemy_drop',self.pair(0,7,loss=300,name='替补'))


if __name__ == '__main__':
    unittest.main()
