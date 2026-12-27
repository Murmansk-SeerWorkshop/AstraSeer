"""Offline report inputs. Synthetic text and HUD tokens, no player captures."""
from copy import deepcopy
import unittest

from liveboard.battle_report import BattleReport, parse_report, parse_row
from liveboard.reader import read_banner, read_pet, read_skill
from liveboard.session import Session


def screen():
    return dict(turn=4, usable=True, status='unknown',
                me=dict(read_pet('帝皇之戎'), hp=653, max=957, pct=68.234),
                enemy=dict(read_pet('天奔流·东辉'), pct=99.8, digits=1),
                skills=[read_skill(1, '宇·列卿如阳', '3/5', '帝皇之戎'),
                        read_skill(5, '', '0/5', '帝皇之戎')])


def select(events, kind):
    return [e for e in events if e['kind'] == kind]


class ReportText(unittest.TestCase):
    def test_labelled_sides_and_turn_headers(self):
        events = parse_report('第４回合 对方释放静默，我方受到红伤−２０４\n'
                              '我方帝皇之戎使用了「宇·列卿如阳」；我方技能5 PP ０／５\n'
                              '5回合 对方换上无极圣武；我方未受控；敌方免控', source='ocr')
        self.assertEqual([(e['turn'], e['side'], e['kind']) for e in events], [
            (4, 'enemy', 'skill'), (4, 'me', 'damage'), (4, 'me', 'skill'), (4, 'me', 'pp'),
            (5, 'enemy', 'switch'), (5, 'me', 'condition'), (5, 'enemy', 'condition')])
        self.assertTrue(all(e['source'] == 'ocr' and e['confidence'] == 'observed' for e in events))
        foe, hit, move, pp, switch, me, enemy = events
        self.assertEqual((foe['name'], hit['color'], hit['amount']), ('静默', 'red', 204))
        self.assertEqual((move['owner'], move['name']), ('帝皇之戎', '宇·列卿如阳'))
        self.assertEqual((pp['slot'], pp['pp'], pp['max_pp']), (5, 0, 5))
        self.assertEqual(switch['name'], '无极圣武')
        self.assertEqual((me['condition'], enemy['condition']), ('normal', 'immune'))

    def test_four_items_by_label_alias_and_id_do_not_imply_healing(self):
        for uid, label, alias in [(300701, '全能恢复药剂', '全能恢复'), (300749, '修的神奇药水', '修'),
                                  (300750, '龙的振奋药水', '龙'), (300751, '雷诺的急救包', '雷诺')]:
            for text in (label, alias, str(uid)):
                with self.subTest(text=text):
                    item, = parse_report('对方使用了' + text, turn=3)
                    self.assertEqual((item['kind'], item['side'], item['item_id'], item['name']),
                                     ('item', 'enemy', uid, label))

    def test_clipping_denials_and_intentions_are_not_actions(self):
        self.assertEqual(parse_report('我方使用修'), [])
        for text in ('释放静默', '第1?9回合\n我方使用修', '我方打算使用修', '敌方未使用修的神奇药水',
                     '我方使用300752', '我方释放静默吗', '我方受到红伤?04', '对方体力 -204',
                     '我方技能1 PP 9/5', '我方技能6 PP 3/5', '我方技能1 PP ?/5'):
            with self.subTest(text=text):
                self.assertEqual(parse_report(text, turn=4), [])

    def test_pending_and_observed_conditions_stay_separate(self):
        events = parse_report('我方疑似受控；对方释放静默（待核）；对方受控', turn=2)
        self.assertEqual([(e['kind'], e['confidence']) for e in events],
                         [('condition', 'candidate'), ('skill', 'candidate'), ('condition', 'observed')])

    def test_damage_belongs_to_target_and_missing_pp_cap_is_not_filled(self):
        hit, pp = parse_report('对方对我方造成0点红伤；我方瀚·星火灼夜 PP 4', turn=8)
        self.assertEqual((hit['kind'], hit['side'], hit['amount']), ('damage', 'me', 0))
        self.assertEqual((pp['kind'], pp['name'], pp['pp']), ('pp', '瀚·星火灼夜', 4))
        self.assertIsNone(pp.get('max_pp'))


class ScreenRow(unittest.TestCase):
    def test_session_observations_keep_sides_and_independent_pp(self):
        session = Session()
        data = screen()
        data.update(banners=[read_banner('enemy', ['静默'], '天奔流·东辉'),
                             read_banner('me', ['宇·列卿如扬'], '帝皇之戎')],
                    popups=[dict(side='me', kind='red', amount=204)] * 2,
                    heals=[dict(side='enemy', amount=50)])
        self.assertEqual(session.push(data, (None, None), 'image'), 'added')
        self.assertTrue(session.mark_state('enemy', 'immune'))
        before = deepcopy(session.last)
        events = parse_row(session.last)
        self.assertEqual(session.last, before)
        self.assertCountEqual([(e['side'], e['name']) for e in select(events, 'active')],
                              [('me', '帝皇之戎'), ('enemy', '天奔流·东辉')])
        bars = {e['side']: e for e in select(events, 'hp')}
        self.assertEqual((bars['me']['hp'], bars['me']['max_hp']), (653, 957))
        self.assertEqual((bars['enemy']['pct'], bars['enemy']['digits']), (99.8, 1))
        self.assertCountEqual([(e['slot'], e['pp']) for e in select(events, 'pp')], [(1, 3), (5, 0)])
        foe, mine = select(events, 'skill')
        self.assertEqual((foe['side'], foe['skill_id'], foe['confidence']), ('enemy', 36141, 'observed'))
        self.assertEqual((mine['side'], mine['name'], mine['confidence']), ('me', '宇·列卿如阳', 'candidate'))
        self.assertEqual([(e['side'], e['color'], e['amount']) for e in select(events, 'damage')],
                         [('me', 'red', 204)] * 2)
        heal, = select(events, 'heal')
        self.assertEqual((heal['side'], heal['amount']), ('enemy', 50))
        state, = select(events, 'condition')
        self.assertEqual((state['side'], state['condition'], state['source']), ('enemy', 'immune', 'manual'))

    def test_web_hints_estimates_and_summary_are_not_confirmed_observations(self):
        row = dict(screen(), schema='battle-screen-v1', source='video', status_hint='controlled',
                   enemy_hp_estimate={'hp': 998, 'max': 1000}, enemy_drop={'loss': 12},
                   events=[{'text': '我方释放', 'value': '静默'}], summary='对方使用修')
        row['enemy'].update(hp=998, max=1000)
        row['skills'][0].update(pp=None, max_pp=None)
        events = parse_row(row)
        self.assertFalse({'damage', 'skill', 'item'} & {e['kind'] for e in events})
        self.assertFalse(any(e['confidence'] == 'observed' for e in select(events, 'condition')))
        self.assertEqual([e['slot'] for e in select(events, 'pp')], [5])
        enemy, = [e for e in select(events, 'hp') if e['side'] == 'enemy']
        self.assertEqual(enemy['pct'], 99.8)
        self.assertIsNone(enemy.get('hp'))
        self.assertIsNone(enemy.get('max_hp'))

    def test_pending_owner_and_ambiguous_skill_ids(self):
        row = screen()
        row['skill_events'] = [dict(read_banner('enemy', ['静默'], '天奔流·东辉'), owner_pending=True)]
        pending, = select(parse_row(row), 'skill')
        self.assertEqual(pending['confidence'], 'candidate')
        row['enemy'] = read_pet('涂蝶')
        row['skill_events'] = [dict(side='enemy', name='混色', owner='涂蝶', source='ocr', raw_name='混色')]
        ambiguous, = select(parse_row(row), 'skill')
        self.assertIsNone(ambiguous.get('skill_id'))  # 38236 / 38237

    def test_explicit_zero_differs_from_missing_or_invalid_numbers(self):
        row = screen()
        row['me']['hp'] = 1000
        row['enemy']['pct'] = float('nan')
        row['skills'] = [dict(slot=1, pp=False, max_pp=5), dict(slot=2, pp=6, max_pp=5)]
        row['damage_events'] = [dict(side='me', kind='red', amount=x) for x in (0, None, False, -5)]
        events = parse_row(row)
        self.assertFalse(select(events, 'pp') or select(events, 'hp'))
        hit, = select(events, 'damage')
        self.assertEqual(hit['amount'], 0)
        self.assertIs(type(hit['amount']), int)


class ReportUpdates(unittest.TestCase):
    def test_scroll_order_and_new_game(self):
        report = BattleReport()
        self.assertEqual(len(report.push_text('对方释放静默', turn=4, seq=10)), 1)
        self.assertEqual(report.push_text('对方释放静默', turn=4, seq=11), [])
        self.assertEqual(report.push_text('我方使用龙', turn=5, seq=9), [])
        self.assertEqual(report.push_text('我方使用修', turn=3, seq=12), [])
        hit, = report.push_text('对方释放静默\n我方受到红伤204', turn=4, seq=13)
        self.assertEqual(hit['kind'], 'damage')
        self.assertEqual(report.push_text('我方受控', seq=14), [])
        again, = report.push_text('对方释放静默', turn=5, seq=15)
        self.assertEqual((again['turn'], again['name']), (5, '静默'))
        report.reset()
        self.assertEqual(len(report.push_text('对方释放静默', turn=1, seq=1)), 1)

    def test_later_confirmation_replaces_the_candidate(self):
        report = BattleReport()
        pending, = report.push_text('对方释放静默（待核）', turn=4)
        confirmed, = report.push_text('对方释放静默', turn=4)
        self.assertEqual(pending['event_id'], confirmed['event_id'])
        self.assertEqual((pending['confidence'], confirmed['confidence']), ('candidate', 'observed'))

    def test_same_row_can_gain_identical_hits_without_replaying_the_first(self):
        report = BattleReport()
        session = Session()
        data = screen()
        data['popups'] = [dict(side='me', kind='red', amount=204)]
        self.assertEqual(session.push(data, (None, None), 'image'), 'added')
        first, = select(report.push_row(session.last, row_id=0), 'damage')
        self.assertEqual(report.push_row(deepcopy(session.last), row_id=0), [])
        data['popups'] *= 2
        self.assertEqual(session.push(data, (None, None), 'image'), 'updated')
        second, = report.push_row(session.last, row_id=0)
        self.assertEqual((second['kind'], second['amount']), ('damage', 204))
        self.assertNotEqual(first['event_id'], second['event_id'])
        self.assertEqual(report.push_row(session.last, row_id=0), [])

    def test_pp_changes_do_not_create_actions(self):
        report = BattleReport()
        row = screen()
        values = []
        for seq, value in [(1, 5), (3, 0), (2, 4), (4, 5)]:
            row['skills'][1]['pp'] = value
            events = report.push_row(row, seq=seq)
            self.assertFalse(select(events, 'skill') or select(events, 'item'))
            values.extend(e['pp'] for e in select(events, 'pp') if e['slot'] == 5)
        self.assertEqual(values, [5, 0, 5])

    def test_scrolling_text_does_not_replay_overlapping_pp_changes(self):
        report = BattleReport()
        lines = [f'我方技能1 PP {n}/5' for n in (4, 3, 2, 1)]
        first = report.push_text('\n'.join(lines[:3]), turn=4)
        self.assertEqual([e['pp'] for e in first], [4, 3, 2])
        second = report.push_text('\n'.join(lines[1:]), turn=4)
        self.assertEqual([e['pp'] for e in second], [1])
        following, = report.push_text('\n'.join(lines[1:] + ['第5回合 对方受控']), turn=4)
        self.assertEqual((following['turn'], following['kind']), (5, 'condition'))

    def test_same_turn_reentry_is_a_new_active_observation(self):
        report = BattleReport()
        for i, (slot, name) in enumerate([(1, '天奔流·东辉'), (2, '无极圣武'), (1, '天奔流·东辉')]):
            row = screen()
            row['enemy'].update(read_pet(name), slot=slot)
            events = report.push_row(row, row_id=i)
            self.assertEqual([e['name'] for e in select(events, 'active') if e['side'] == 'enemy'], [name])

    def test_unusable_future_reading_cannot_lock_out_the_match(self):
        report = BattleReport()
        self.assertEqual(report.push_row(dict(screen(), turn=888, usable=False)), [])
        self.assertTrue(report.push_row(screen()))
        self.assertEqual(report.turn, 4)

    def test_malformed_frame_neither_crashes_nor_confirms(self):
        for fields in ({'skills': [None]}, {'skills': [{}]}, {'raw': None}):
            with self.subTest(fields=fields):
                report = BattleReport()
                self.assertEqual(report.push_frame(dict(screen(), **fields)), [])
                self.assertEqual(report.push_frame(screen()), [])
                self.assertTrue(report.push_frame(screen()))


class Integration(unittest.TestCase):
    def test_preview_cannot_confirm_live_frame(self):
        report = BattleReport()
        preview = dict(screen(), source='demo')
        self.assertTrue(all(e['confidence'] == 'candidate' for e in parse_row(preview)))
        self.assertEqual(report.push_frame(preview), [])
        self.assertEqual(report.push_frame(screen()), [])
        self.assertTrue(report.push_frame(screen()))
        self.assertFalse(report.push_frame(dict(screen(), confidence='candidate'), source='image'))
        self.assertEqual(report.visible, [])

    def test_incomplete_or_doubtful_turn_does_not_leak_to_next_line(self):
        for header in ('第1?9回合', '第4回合（待核）', '推测第4回合', '第4回合?'):
            self.assertEqual(parse_report(header + '\n我方使用了龙', turn=1), [])
        self.assertEqual(parse_report('第1回合 我方换上了'), [])
        self.assertEqual(parse_report('第1回合 我方使用修(300750)'), [])
        item, = parse_report('第1回合 我方使用修(300749)')
        self.assertEqual(item['item_id'], 300749)
        event, = parse_report('推测对方被控', turn=4)
        self.assertEqual(event['confidence'], 'candidate')

    def test_real_decoder_tokens_and_missing_fields(self):
        from liveboard.reader import decode
        from tests.liveboard.test_liveboard import fixture
        report = BattleReport()
        data = decode(fixture())
        self.assertEqual(report.push_frame(data, seq=0), [])
        self.assertEqual(report.push_frame(data, seq=0), [])  # not a second frame
        self.assertEqual(report.visible, [])
        events = report.push_frame(data, seq=1)
        self.assertEqual([e['pp'] for e in select(events, 'pp')], [5, 5, 20, 5, 5])
        self.assertNotIn('name', select(events, 'pp')[0])  # fuzzy fifth title
        self.assertFalse(select(events, 'skill'))
        self.assertEqual(report.push_frame(None, seq=2), [])
        self.assertEqual(report.visible, [])
        self.assertEqual(report.events, events)
        partial = decode([w for w in fixture() if '次数' not in w['text']])
        report.push_frame(partial, seq=3)
        report.push_frame(partial, seq=4)
        self.assertNotIn(2, [e['slot'] for e in select(report.visible, 'pp')])

    def test_held_overlays_repeat_only_after_two_clear_frames(self):
        report = BattleReport()
        blank = screen()
        data = dict(blank, banners=[read_banner('enemy', ['静默'], '天奔流·东辉')],
                    popups=[dict(side='me', amount=204, kind='red')])
        for f in [data, data, data, blank, data, data]:
            report.push_frame(f)
        self.assertEqual(len(select(report.events, 'damage')), 1)
        self.assertEqual(len(select(report.events, 'skill')), 1)
        for f in [blank, blank, data, data]:
            report.push_frame(f)
        self.assertEqual(len(select(report.events, 'damage')), 2)
        self.assertEqual(len(select(report.events, 'skill')), 2)
        for _ in range(2):
            report.push_frame(dict(data, turn=5))
        self.assertEqual(len(select(report.events, 'damage')), 2)
        self.assertEqual(len(select(report.events, 'skill')), 2)

    def test_timestamp_rewind_and_distinct_row_occurrences(self):
        report = BattleReport()
        hit = dict(turn=1, damage_events=[dict(side='enemy', amount=77, kind='red')])
        older = dict(hit, at='2026-12-27T00:00:00Z')
        newer = dict(hit, at='2026-12-27T08:00:01+08:00')
        self.assertEqual(len(report.push_row(newer)), 1)
        self.assertEqual(report.push_row(older), [])
        self.assertEqual(report.push_row(newer), [])
        self.assertEqual(len(report.push_row(dict(hit, at='2026-12-27T00:00:02Z'))), 1)
        report.reset()
        self.assertEqual(len(report.push_row(older, row_id=1)), 1)
        self.assertEqual(len(report.push_row(older, row_id=2)), 1)
        self.assertEqual(report.push_row(newer, row_id=1), [])
        report.reset()
        self.assertTrue(report.push_row(dict(hit, source='video', media_time=16), row_id=0))
        self.assertFalse(report.push_row(dict(hit, source='video', media_time=15), row_id=1))

    def test_two_sources_can_confirm_one_action_without_double_counting(self):
        report = BattleReport()
        pending, hit = report.push_text('第4回合 对方疑似释放静默，我方红伤204')
        self.assertEqual(pending['confidence'], 'candidate')
        data = dict(screen(), banners=[read_banner('enemy', ['静默'], '天奔流·东辉')],
                    popups=[dict(side='me', amount=204, kind='red')])
        delta = report.push_frame(data, source='image')
        self.assertFalse(select(delta, 'damage'))
        confirmed, = select(delta, 'skill')
        self.assertEqual((confirmed['skill_id'], confirmed['event_id']), (36141, pending['event_id']))
        self.assertEqual(len(select(report.events, 'skill')), 1)
        hit['amount'] = 88
        report.visible[0]['side'] = 'enemy'
        self.assertEqual(select(report.events, 'damage')[0]['amount'], 204)
        self.assertEqual(report.visible[0]['side'], 'me')
