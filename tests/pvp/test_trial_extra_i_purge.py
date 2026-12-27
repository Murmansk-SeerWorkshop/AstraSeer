"""I-group reactions, with the event payloads supplied by the engine."""
import unittest
from unittest.mock import patch

from pvp import trial_extra_i as clauses
from pvp.terms import references
from pvp.trial_extra_i_common import key
from tests.pvp.test_trial_extra_i import apply, fixture


def react(b, c, eid, payload):
    args, = (tuple(a) for e, a in references()['skills'][str(c.id)] if e == eid)
    if eid == 2238:
        callback = clauses.purged
    elif eid == 2109:
        callback = clauses.status_immunity
    else:
        callback = clauses.boosts_cleared
    return callback(b, c.user, c.target, c.id, eid, args, payload)


class PurgeReactions(unittest.TestCase):
    def test_573_sleep_or_fatigue_once_per_clear_with_two_turn_duration(self):
        for uid, sid, ailment in ((3491, 24587, '睡眠'), (3847, 26688, '疲惫'),
                                  (4187, 27499, '疲惫')):
            with self.subTest(sid=sid):
                b, c = fixture(uid, sid)
                event = {'atk': 2, 'def': 3}
                self.assertFalse(react(b, c, 573, event))
                self.assertTrue(apply(b, c, 573))
                self.assertFalse(react(b, c, 573, {}))
                c.target.temp['行动开始'] = 1
                self.assertTrue(react(b, c, 573, event))
                self.assertEqual(c.user.attempts, [(ailment, 2)])
                self.assertEqual(c.target.status[ailment], c.target.turn+3)
                c.user.turn += 3
                self.assertFalse(react(b, c, 573, event))
                self.assertEqual(len(c.user.attempts), 1)

    def test_834_status_move_invalidation_starts_at_next_available_action(self):
        for acted in (False, True):
            b, c = fixture(4126, 27348)
            c.target.acted = acted
            self.assertTrue(apply(b, c, 834))
            self.assertFalse(react(b, c, 834, {}))
            self.assertEqual(react(b, c, 834, {'atk': 1}), not acted)
            c.user.turn += int(acted)
            c.target.turn += int(acted)
            c.target.acted = False
            c.target.temp['行动开始'] = 1
            self.assertTrue(react(b, c, 834, {'atk': 1}))
            self.assertFalse(c.target.value('封攻'))
            c.target.turn += 2
            self.assertTrue(c.target.value('封属'))
            c.target.turn += 1
            self.assertFalse(c.target.value('封属'))

    def test_1109_drains_once_using_foe_maximum_and_actual_loss(self):
        b, c = fixture(3940, 26920, foe_hp=1502)
        c.user.hp = 200
        c.target.hp, c.target.cover = 900, 80
        self.assertTrue(apply(b, c, 1109))
        self.assertTrue(react(b, c, 1109, {'atk': 2, 'spa': 1}))
        self.assertEqual((c.user.hp, c.target.hp), (620, 480))
        self.assertTrue(b.purge(c.user))
        self.assertFalse(react(b, c, 1109, {'atk': 1}))

    def test_1474_counts_removed_attributes_once_each_in_one_damage_event(self):
        b, c = fixture(3896, 26809)
        c.target.charges['粉减半'] = 1
        self.assertTrue(apply(b, c, 1474))
        self.assertFalse(react(b, c, 1474, {}))
        self.assertTrue(react(b, c, 1474, {'atk': 4, 'spe': 2}))
        self.assertEqual(c.target.hp, 1100)
        c.target.give('免固定', 1)
        self.assertFalse(react(b, c, 1474, {'acc': 1}))

    def test_malformed_events_cannot_deal_damage_or_spend_charges(self):
        b, c = fixture(3896, 26809)
        self.assertTrue(apply(b, c, 1474))
        for removed in (None, ['def'], {'def': 0}, {'def': True}, {'atk': -1},
                        {'atk': 7}, {'atk': 2, 'hp': 2}):
            self.assertFalse(react(b, c, 1474, removed))
        self.assertEqual(c.target.hp, c.target.maxhp)
        b, c = fixture(4706, 28884)
        for removed in (None, (1,), {key(c.id, 2238): float(c.id)}):
            self.assertFalse(react(b, c, 2238, removed))
        self.assertFalse(c.user.charges['免异常'])
        b, c = fixture(4600, 28586)
        self.assertTrue(apply(b, c, 2109))
        self.assertTrue(c.user.spend('免异常'))
        c.target.give('先制', 1)
        for status in ('', 1, None):
            self.assertFalse(react(b, c, 2109, status))
        self.assertTrue(react(b, c, 2109, '烧伤'))

    def test_2039_one_attack_immunity_only_on_failed_status(self):
        for uid, sid, name, duration in ((4706, 28884, '麻痹', 3), (4911, 29370, '冰封', 3),
                                         (4933, 29426, '衰弱', 4)):
            for mode in ('applied', 'immune', 'converted'):
                with self.subTest(sid=sid, mode=mode):
                    b, c = fixture(uid, sid)
                    self.assertTrue(apply(b, c, 2039))
                    if mode == 'immune':
                        c.target.give('免异常', 1)
                    if mode == 'converted':
                        b.party[c.target.side]['星执'] = name
                    c.user.turn += duration-1
                    self.assertTrue(react(b, c, 2039, {'def': 1, 'atk': 2}))
                    self.assertEqual(c.user.attempts, [(name, 1)])
                    self.assertEqual(name in c.target.status, mode == 'applied')
                    self.assertEqual('星赐' in c.target.status, mode == 'converted')
                    self.assertEqual(c.user.spend('免攻'), mode != 'applied')
                    self.assertFalse(c.user.spend('免攻'))
                    self.assertFalse(c.user.charges['免攻击'])
                    c.user.turn += 1
                    self.assertFalse(react(b, c, 2039, {'def': 2}))

    def test_2109_charge_spent_before_purge_can_reenter_response(self):
        b, c = fixture(4600, 28586)
        v = c.target
        v.stages.update(atk=1, spe=-2)
        v.give('先制', 2)
        self.assertFalse(react(b, c, 2109, '烧伤'))
        self.assertTrue(apply(b, c, 2109))
        self.assertTrue(apply(b, c, 2109))
        self.assertFalse(b.purge(c.user))
        self.assertFalse(react(b, c, 2109, '中毒'))
        self.assertEqual(c.user.charges['免异常'], 1)
        self.assertTrue(c.user.spend('免异常'))
        purge = b.purge

        def nested(target):
            self.assertFalse(react(b, c, 2109, '疲惫'))
            return purge(target)

        with patch.object(b, 'purge', side_effect=nested) as called:
            self.assertTrue(react(b, c, 2109, '烧伤'))
            called.assert_called_once_with(v)
        self.assertEqual((v.value('先制'), v.up, v.down), (0, 0, 1))
        self.assertFalse(react(b, c, 2109, '烧伤'))
        self.assertTrue(apply(b, c, 2109))
        self.assertTrue(c.user.spend('免异常'))
        self.assertFalse(react(b, c, 2109, '麻痹'))  # No effects left to clear.
        self.assertNotIn(key(c.id, 2109), c.user.charges)

    def test_2238_uses_removed_active_source_and_yields_two_immunities(self):
        for sid in (28884, 28989):
            b, c = fixture(4706, sid)
            u, v = c.user, c.target
            self.assertTrue(apply(b, c, 2238))
            marker = key(sid, 2238)
            removed = {marker: u.value(marker), '先制': 1}
            self.assertTrue(b.purge(u))
            self.assertFalse(react(b, c, 2238, {'先制': 1}))
            self.assertFalse(react(b, c, 2238, {marker: 1}))
            self.assertTrue(react(b, c, 2238, removed))
            self.assertFalse(b.inflict(v, u, '中毒'))
            self.assertFalse(b.inflict(v, u, '中毒'))
            self.assertTrue(b.inflict(v, u, '中毒'))

    def test_2260_excludes_silence_and_never_spends_the_timer(self):
        b, c = fixture(4866, 29256, first=False)
        c.target.acted = True
        self.assertTrue(apply(b, c, 2260))
        self.assertFalse(c.user.value('例外免异常'))
        c.user.turn += 1
        self.assertEqual(c.user.value('例外免异常'), 30)
        self.assertNotIn('免异常', c.user.effects)
        c.user.turn += 3
        self.assertEqual(c.user.value('例外免异常'), 30)
        c.user.turn += 1
        self.assertFalse(c.user.value('例外免异常'))
        c.target.acted = False
        self.assertTrue(apply(b, c, 2260))
        self.assertTrue(b.purge(c.user))
        self.assertFalse(c.user.value('例外免异常'))

    def test_2445_self_sleep_and_lock_only_after_failed_attempt(self):
        for boosted, converted in ((False, False), (True, False), (True, True)):
            b, c = fixture(3491, 29330)
            u = c.user
            u.stages['atk'] = int(boosted)
            if converted:
                b.party[u.side]['星执'] = '睡眠'
            self.assertEqual(apply(b, c, 2445), boosted)
            self.assertEqual('睡眠' in u.status, boosted and not converted)
            self.assertEqual('星赐' in u.status, converted)
            self.assertEqual(bool(u.value('锁强化')), converted)
            if converted:
                self.assertFalse(b.steal(c.target, u))
                self.assertFalse(b.clear_stages(u))
                u.turn += 3
                self.assertTrue(b.clear_stages(u))
