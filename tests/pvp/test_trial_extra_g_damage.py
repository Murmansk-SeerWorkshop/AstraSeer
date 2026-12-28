"""G damage callbacks with the actual four preset moves and SeerAPI arguments."""
import unittest

from pvp import trial_extra_g as extra
from pvp.state import Cast
from pvp.terms import skill_args
from tests.pvp.test_trial_extra_a import fixture


def before(b, c, eid):
    args = skill_args(c.id, eid, 1)
    return extra.before_damage(b, c.user, c.target, c.id, eid, args, c)


class GDamage(unittest.TestCase):
    def test_2240_one_power_boost_for_any_number_of_own_statuses(self):
        for uid, sid, boosted in ((4717, 37751, 225), (4258, 38515, 224)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            u.stages['spa'] = -2
            v.status['烧伤'] = 2
            c.multiplier = 1.25
            rng = b.rng.getstate()
            self.assertFalse(before(b, c, 2240))
            self.assertEqual(c.power, c.move.power)
            u.status.update(烧伤=2, 中毒=3)
            self.assertTrue(before(b, c, 2240))
            self.assertEqual((u.status, v.status, u.stages['spa']), ({}, {'烧伤': 2}, -2))
            self.assertFalse(before(b, c, 2240))
            self.assertEqual((c.power, c.multiplier, b.rng.getstate()), (boosted, 1.25, rng))

    def test_2336_counts_successful_sides_not_entries_and_honors_each_lock(self):
        for left, right, multiplier in ((False, False, 3), (True, False, 2),
                                        (False, True, 2), (True, True, 1)):
            b, c = fixture(3532, 38064)
            c.multiplier = 1.25
            sides = ((c.user, left), (c.target, right))
            for unit, locked in sides:
                unit.give('免异常', 2, removable=False)
                unit.give('先制', 1)
                unit.give('封属', 1, later=True)
                if locked:
                    unit.give('锁回合', 1)
            self.assertIs(before(b, c, 2336), multiplier > 1)
            self.assertFalse(before(b, c, 2336))
            self.assertEqual((c.power, c.multiplier), (120, 1.25 * multiplier))
            for unit, locked in sides:
                self.assertTrue(unit.value('免异常'))
                self.assertEqual(('先制' in unit.effects, '封属' in unit.effects), (locked, locked))

    def test_before_damage_requires_the_same_equipped_cast(self):
        b, c = fixture(3532, 38064)
        u, v = c.user, c.target
        u.give('先制', 1)
        other = Cast(u, v, u.skills[31616], True)
        source = b, u, v, c.id, 2336, (100,)
        self.assertFalse(extra.before_damage(*source, other))
        self.assertFalse(extra.before_damage(b, v, u, c.id, 2336, (100,), c))
        self.assertFalse(extra.before_damage(b, u, v, c.id, 2336, (50,), c))
        v.entries += 1
        self.assertFalse(extra.before_damage(*source, c))
        self.assertTrue(u.value('先制'))

    def test_later_segments_do_not_clear_a_new_status_or_timer(self):
        for uid, sid, eid in ((4717, 37751, 2240), (3532, 38064, 2336)):
            b, c = fixture(uid, sid)
            c.segment = 1
            c.user.status['烧伤'] = 2
            c.target.give('先制', 2)
            state = b.snapshot(), b.rng.getstate()
            self.assertFalse(before(b, c, eid))
            self.assertEqual((c.power, c.multiplier), (c.move.power, 1))
            self.assertEqual((b.snapshot(), b.rng.getstate()), state)

    def test_damage_callbacks_skip_suppression_misses_and_extra_actions(self):
        for flag in ('hit_muted', 'invalid', 'missed', 'bonus'):
            for uid, sid, eid in ((4717, 37751, 2240), (3532, 38064, 2336), (4599, 37087, 1952)):
                b, c = fixture(uid, sid)
                c.user.give('先制', 1)
                c.user.status['烧伤'] = 2
                setattr(c, flag, True)
                if eid == 1952:
                    self.assertFalse(extra.prepare(b, c, eid, (100, 30)))
                    self.assertFalse(getattr(c, 'ignore_positive_defense', False))
                else:
                    self.assertFalse(before(b, c, eid))
                self.assertTrue(c.user.value('先制') and c.user.status)
                self.assertEqual((c.power, c.multiplier), (c.move.power, 1))

    def test_1952_requires_a_formula_confirmation_on_this_cast(self):
        b, c = fixture(4599, 37087)
        u, v = c.user, c.target
        args = skill_args(c.id, 1952, 2)
        self.assertTrue(extra.prepare(b, c, 1952, args))
        self.assertTrue(c.ignore_positive_defense)
        for stage in (-2, 0, 2):
            v.stages.update(atk=3, spd=stage)
            self.assertFalse(extra.hit(b, c, 1952, args))
        self.assertFalse(u.attempts)
        # The engine can clear the positive stage on a critical hit.
        c.ignored_positive_defense = c.crit = True
        v.stages['spd'] = 0
        self.assertTrue(extra.hit(b, c, 1952, args))
        self.assertEqual(v.status, {'沉默': v.turn + 1})
        fresh = Cast(u, v, c.move, False)
        self.assertTrue(extra.prepare(b, fresh, 1952, args))
        self.assertFalse(extra.hit(b, fresh, 1952, args))
        self.assertEqual(u.attempts, [('沉默', 1)])

    def test_1952_immunity_reflection_and_last_critical_veto(self):
        for guard in ('免异常', '反弹异常', '抵暴'):
            b, c = fixture(4599, 37087)
            u, v = c.user, c.target
            args = skill_args(c.id, 1952, 2)
            v.charges[guard] = 1
            v.stages['spd'] = 2
            self.assertTrue(extra.prepare(b, c, 1952, args))
            c.ignored_positive_defense = True
            if guard == '抵暴':
                c.crit = c.bypass = True
                b.strike(c)
                self.assertTrue(c.invalid and c.blocked)
            self.assertFalse(extra.hit(b, c, 1952, args))
            self.assertEqual(bool(u.attempts), guard != '抵暴')
            self.assertEqual('沉默' in u.status, guard == '反弹异常')
            self.assertFalse(v.status or v.charges[guard])

    def test_old_rules_and_other_ignore_sources_cannot_activate(self):
        for version in range(1, 5):
            b, c = fixture(4599, 37087, version=version)
            self.assertFalse(extra.prepare(b, c, 1952, (100, 30)))
            b, c = fixture(4258, 38515, version=version)
            c.user.status['烧伤'] = 2
            self.assertFalse(before(b, c, 2240))
            self.assertIn('烧伤', c.user.status)
        b, c = fixture(4258, 35288)  # Inherent 494.
        c.ignored_positive_defense = c.ignore_positive_defense = True
        self.assertFalse(extra.hit(b, c, 1952, (100, 30)))
        self.assertFalse(c.user.attempts)
