"""Source snapshots and field lifetime for 3994's real moves."""
import unittest

from pvp import Battle, trial_extra_j as rage
from pvp.state import Cast
from tests.pvp.test_trial_extra_d import bound
from tests.pvp.test_trial_extra_d_early import member
from tests.pvp.test_trial_extra_d_late import battle


def attack(c, count, *, rage_source=True, sid=38677, **flags):
    u, v = c.user, c.target
    cast = Cast(u, v, u.skills[sid], c.first, **flags)
    cast._rage_triple = count >= 3
    cast._rage_source = rage_source
    return cast


def lightning(soul, side=0, version=5, audit=True):
    owner = dict(member(3994, 38677, 29539, 38676), soul=soul)
    teams = [owner, 4422], [dict(uid=3378, panel={'hp': 60000})]
    b = Battle(teams[side], teams[1-side], rules_version=version, experimental=True, audit=audit, seed=4)
    return b, b.front(side), b.front(1-side)


class RageClauses(unittest.TestCase):
    def test_2654_each_pair_uses_independent_guarantees_before_their_consumption(self):
        for soul, initial in ((1253, 1), (2176, 2)):
            for side in (0, 1):
                for additional in range(5):
                    b, u, v = lightning(soul, side, audit=bool(side))
                    if additional >= 1:
                        u.give('必暴', 1)
                    if additional >= 2:
                        u.give('觉醒', 1)
                    if additional >= 3:
                        b.party[side]['辛之印记'] = 1
                    if additional >= 4:
                        b.party[side]['下次命中必暴'] = True
                    self.assertTrue(b.execute(u, 38677, True).crit)
                    count = (initial + additional) // 2
                    self.assertEqual(u.charges['免异常'], count)
                    self.assertNotIn('下次命中必暴', b.party[side])
                    if not u.value('觉醒'):
                        for _ in range(count):
                            self.assertFalse(b.inflict(v, u, '害怕'))
                        self.assertTrue(b.inflict(v, u, '害怕'))

    def test_2654_invalid_missed_and_muted_attacks_spend_the_soul_not_the_immunity(self):
        for mode in ('invalid', 'missed', 'muted'):
            b, u, v = lightning(2176)
            if mode == 'missed':
                v.temp['闪避'] = 1
            elif mode == 'invalid':
                u.charges['技能无效'] = 1
            else:
                u.charges['命中失效'] = 1
            b.execute(u, 38676 if mode == 'missed' else 38677, True)
            self.assertEqual((u.charges['狂怒必暴'], u.charges['免异常']), (0, 0))
            u.give('必暴', 1)
            self.assertTrue(b.execute(u, 38677, True).crit)
            self.assertEqual(u.charges['免异常'], 0)  # Only one guarantee on this attack.
            b.switch(0, 1)
            b.switch(0, 0)
            b.execute(u, 38677, True)
            self.assertEqual(u.charges['免异常'], 1)

    def test_2654_does_not_grant_on_crit_block_or_old_rules(self):
        for version in (4, 5):
            b, u, v = lightning(2176, version=version)
            if version == 5:
                v.give('免暴', 1)
            c = b.execute(u, 38677, True)
            self.assertEqual(c.invalid, version == 5)
            self.assertFalse(u.charges['免异常'])

    def test_2655_uses_observed_sources_before_the_seal_and_not_an_actual_crit(self):
        for side in (0, 1):
            for mode in ('hit', 'missed', 'invalid', 'muted'):
                for triple in (False, True):
                    b, u, v = battle(3994, 29539, foe=2724, side=side)
                    if triple:
                        u.give('必暴', 1)
                    if mode == 'missed':
                        v.temp['闪避'] = 1
                    if mode == 'invalid':
                        u.charges['技能无效'] = 1
                    if mode == 'muted':
                        u.charges['命中失效'] = 1
                    c = b.execute(u, 38676, True)
                    self.assertEqual((c.missed, c.invalid, c.hit_muted),
                                     (mode == 'missed', mode == 'invalid', mode == 'muted'))
                    self.assertNotIn('封属', v.effects)
                    b.turn += 1
                    b.start()
                    b.execute(u, 29539, True)
                    seal = v.effects['封属']
                    self.assertEqual((seal.start, seal.stop), (2, 3 + int(triple)))
                    self.assertTrue(b.execute(v, 23977, False).invalid)

    def test_2655_muted_source_move_old_rules_and_reentry_do_not_seal(self):
        for mode in ('muted', 'invalid', 'legacy', 'leave', 'other_attack'):
            b, u, v = battle(3994, 29539, foe=2724, allies=(4421,), version=4 if mode == 'legacy' else 5)
            b.execute(u, 38677, True)
            if mode == 'muted':
                u.give('属性命中失效', 1)
            if mode == 'invalid':
                u.charges['技能无效'] = 1
            if mode == 'leave':
                b.switch(0, 1)
                b.switch(0, 0)
            if mode == 'other_attack':
                b.execute(u, 38677, True)  # The battle type was already spent.
            b.execute(u, 29539, True)
            self.assertNotIn('封属', v.effects, mode)

    def test_2655_previous_attack_includes_missed_and_invalid_uses(self):
        for first in (True, False):
            for count, flags in ((2, {}), (3, {'missed': True}), (4, {'invalid': True})):
                b, c, args = bound(3994, 29539, 2655, first=first)
                u, v = c.user, c.target
                key = b, u, v, c.id, 2655, args
                self.assertFalse(rage.hit(b, c, 2655, args))
                prior = attack(c, count, sid=38676, crit=False, **flags)
                self.assertFalse(rage.used(*key, prior))
                self.assertNotIn('封属', v.effects)
                # An intervening status move never replaces the previous attack.
                self.assertFalse(rage.used(*key, c))
                self.assertTrue(rage.hit(b, c, 2655, args))
                seal = v.effects['封属']
                self.assertEqual(seal.start, v.turn + int(not first))
                self.assertEqual(seal.stop - seal.start, 1 + int(count >= 3))
                self.assertEqual(b.execute(v, 23977, not first).invalid, first)

    def test_2655_new_attack_overwrites_but_bonus_or_stale_cast_does_not(self):
        b, c, args = bound(3994, 29539, 2655)
        u, v = c.user, c.target
        key = b, u, v, c.id, 2655, args
        rage.used(*key, attack(c, 3))
        stale = attack(c, 1, rage_source=False)
        stale.target_entry -= 1
        for other in (stale, attack(c, 1, bonus=True), Cast(v, u, v.skills[12011], False)):
            self.assertFalse(rage.used(*key, other))
        self.assertTrue(rage.hit(b, c, 2655, args))
        self.assertEqual(v.effects['封属'].stop, 3)
        b.purge(v)
        rage.used(*key, attack(c, 4, rage_source=False, crit=True))
        self.assertFalse(rage.hit(b, c, 2655, args))
        rage.used(*key, attack(c, 2))
        rage.used(*key, Cast(u, v, u.skills[38678], True))
        self.assertFalse(rage.hit(b, c, 2655, args))
        rage.used(*key, attack(c, 2))
        u.reset_field()
        self.assertFalse(rage.hit(b, c, 2655, args))
