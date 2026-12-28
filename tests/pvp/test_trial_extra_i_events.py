"""Actual casts and turns for trial reactions, including other owners' effects."""
import unittest
from unittest.mock import patch

from pvp import Battle, trial_effects, trial_extra_i
from pvp.trial_extra_b_middle import _STATUS_POOL
from pvp.trial_extra_i_common import key
from tests.pvp.test_trial_extra_i import fixture
from tests.pvp.test_trial_extra_i_barrier import duel, segments


def events(b, eid):
    return [row for row in b.ledger.report(b)['rules']
            if any(detail['effect_id'] == eid for detail in row.get('seerapi', ()))]


class AttackResponse(unittest.TestCase):
    def test_1228_attempts_both_on_the_attacker_and_only_purges_if_both_fail(self):
        for immune in (0, 1, 2):
            with self.subTest(immune=immune):
                b, source = fixture(4749, 29026, hp=7000, foe_hp=7000)
                u, v = source.user, source.target
                b.execute(u, source.id, True)
                v.give('先制', 3)
                v.charges['免异常'] = immune
                with patch.object(b.rng, 'sample', return_value=['中毒', '疲惫']) as sample:
                    b.execute(v, 12011, False)
                    sample.assert_called_once_with(_STATUS_POOL, 2)
                self.assertEqual(u.attempts[-2:], [('中毒', 1), ('疲惫', 1)])
                self.assertFalse(u.status)
                self.assertEqual(list(v.status), ['中毒', '疲惫'][immune:])
                self.assertEqual(bool(v.value('先制')), immune < 2)
                self.assertEqual(events(b, 1228)[-1]['source_skill'], 29026)

    def test_1228_requires_an_active_marker_and_an_actual_attack_use(self):
        for invalid in (True, False):
            b, source = fixture(4749, 29026, hp=7000, foe_hp=7000)
            u, v = source.user, source.target
            v.acted = True
            b.execute(u, source.id, False)
            marker = u.effects[key(source.id, 1228)]
            self.assertEqual((marker.start, marker.stop), (2, 5))
            with patch.object(b.rng, 'sample', return_value=['中毒', '疲惫']) as sample:
                b.execute(v, 12011, True)
                u.turn = v.turn = b.turn = 2
                b.execute(v, next(mid for mid, m in v.skills.items() if not m.attack), True)
                sample.assert_not_called()
                if invalid:
                    v.give('技能无效', 1)
                else:
                    u.give('闪避攻击', 1)
                result = b.execute(v, 17226, True)
                self.assertEqual((result.invalid, result.missed), (invalid, not invalid))
                sample.assert_called_once_with(_STATUS_POOL, 2)
                u.turn = v.turn = b.turn = 5
                b.execute(v, 12011, True)
                self.assertEqual(sample.call_count, 1)

    def test_1089_control_and_periodic_effect_use_different_clocks(self):
        # After the opponent acts, our own action can still tick poison this turn.
        for already_started in (False, True):
            b, source = fixture(4125, 27345)
            u, v = source.user, source.target
            b.execute(u, source.id, True)
            u.temp['行动开始'] = int(already_started)
            with patch.object(b.rng, 'sample', return_value=['中毒', '麻痹']):
                b.execute(v, 12011, False)
            self.assertEqual(v.status, {'中毒': v.turn+1+int(already_started), '麻痹': v.turn+2})

    def test_1089_direct_late_cast_counts_the_next_three_turns(self):
        b, source = fixture(4125, 27345, hp=4000, foe_hp=4000)
        u, v = source.user, source.target
        b.execute(v, 12011, True)
        b.execute(u, source.id, False)
        marker = u.effects[key(source.id, 1089)]
        self.assertEqual((marker.start, marker.stop), (2, 5))

    def test_1089_real_use_is_enough_even_if_the_attack_fails(self):
        for uid, sid in ((3407, 25584), (4125, 27345)):
            for kind in ('normal', 'missed', 'invalid'):
                with self.subTest(sid=sid, kind=kind):
                    b, source = fixture(uid, sid, hp=4000, foe_hp=4000)
                    u, v = source.user, source.target
                    b.execute(u, sid, True)
                    if kind == 'missed':
                        u.give('闪避攻击', 1)
                    if kind == 'invalid':
                        v.give('技能无效', 1)
                    v.charges['免异常'] = 1
                    with patch.object(b.rng, 'sample', return_value=['中毒', '疲惫']) as sample:
                        c = b.execute(v, 12011 if kind == 'normal' else 17226, False)
                        sample.assert_called_once_with(_STATUS_POOL, 2)
                    self.assertEqual((c.missed, c.invalid), (kind == 'missed', kind == 'invalid'))
                    self.assertEqual(v.status, {'疲惫': v.turn+2})
                    self.assertEqual(u.attempts[-2:], [('中毒', 1), ('疲惫', 1)])
                    self.assertEqual(events(b, 1089)[-1]['source_skill'], sid)
                    self.assertEqual(bool(v.value('属性命中失效') or '属性命中失效' in v.effects), sid == 25584)

    def test_1089_expiry_and_immune_target_never_request_an_extra_draw(self):
        b, source = fixture(4125, 27345, hp=4000, foe_hp=4000)
        u, v = source.user, source.target
        v.acted = True
        b.execute(u, source.id, False)
        v.give('免异常', 5)
        with patch.object(b.rng, 'sample', return_value=['失明', '中毒']) as sample:
            for delta, count in ((0, 0), (1, 1), (3, 2), (4, 2)):
                u.turn = v.turn = b.turn = 1+delta
                b.execute(v, 12011, True)
                self.assertEqual(sample.call_count, count)
        self.assertFalse(v.status)
        self.assertEqual(len(events(b, 1089)), 1)

    def test_1089_purged_by_the_attack_before_its_response(self):
        b, source = fixture(4125, 27345)
        u, v = source.user, source.target
        b.execute(u, source.id, True)
        with patch.object(b.rng, 'sample') as sample:
            b.execute(v, 17226, False)  # 180 clears the listener before opponent_used.
            b.execute(v, 12011, False)
            sample.assert_not_called()
        self.assertEqual(len(events(b, 1089)), 1)

    def test_1089_cannot_arm_on_suppressed_or_old_use(self):
        for version, key in ((4, None), (5, '技能无效'), (5, '属性命中失效')):
            b, source = fixture(4125, 27345, version=version)
            if key:
                source.user.give(key, 1)
            with patch.object(b.rng, 'sample') as sample:
                b.execute(source.user, source.id, True)
                b.execute(source.target, 17226, False)
                sample.assert_not_called()
            self.assertFalse(events(b, 1089))


class Majesty(unittest.TestCase):
    def test_29149_shared_mark_survives_purge_and_feeds_the_fifth_once(self):
        b = Battle([dict(uid=4800, panel=dict(hp=7000, spe=500))],
                   [dict(uid=2724, panel=dict(hp=4500, spe=180))],
                   experimental=True, rules_version=5, audit=True, seed=19)
        v = b.front(1)
        if not trial_effects.covered(29149, rules_version=5)[3]:
            # 93460fd predates the native setter. Preserve its exact contract
            # during isolated checks. On integrated branches use 2348 itself.
            v.give('威怯', 3, removable=False)
        b.step(29149, 12011)
        self.assertTrue(v.value('威怯'))
        self.assertFalse(v.effects['威怯'].removable)
        b.step(38088, 12011)
        self.assertTrue(events(b, 2343)[0]['triggered'])
        self.assertEqual((v.effects['技能无效'].start, v.effects['技能无效'].stop), (2, 4))
        self.assertTrue(b.purge(v))
        self.assertTrue(v.value('威怯'))
        self.assertFalse(v.value('技能无效'))
        self.assertFalse(b.execute(v, 12011, True).invalid)

    def test_2343_counts_only_remaining_active_turns_at_the_real_fifth(self):
        for late in (False, True):
            b, source = fixture(4800, 38088, first=not late, hp=8000, foe_hp=8000)
            u, v = source.user, source.target
            v.give('威怯', 3, removable=False)
            u.turn = v.turn = b.turn = 2
            v.acted = late
            c = b.execute(u, source.id, not late)
            self.assertTrue(c.move.fifth)
            self.assertTrue(events(b, 2343)[0]['triggered'])
            self.assertEqual(v.value('技能无效'), int(not late))
            v.turn += int(late)
            for expected in (True, True, False):
                self.assertIs(b.execute(v, 17226, False).invalid, expected)
                v.turn += 1

    def test_2343_ignores_absent_future_expired_and_suppressed_marks(self):
        for state in ('absent', 'future', 'expired', 'muted', 'legacy'):
            with self.subTest(state=state):
                b, source = fixture(4800, 38088, version=4 if state == 'legacy' else 5)
                u, v = source.user, source.target
                if state != 'absent':
                    v.give('威怯', 1, later=state == 'future', removable=False)
                if state == 'expired':
                    v.turn += 1
                if state == 'muted':
                    u.charges['命中失效'] = 1
                b.execute(u, source.id, True)
                self.assertNotIn('技能无效', v.effects)
                self.assertFalse(any(row['triggered'] for row in events(b, 2343)))


class JointReactions(unittest.TestCase):
    def test_1011_on_either_side_precedes_the_attacks_own_purge(self):
        marker = key(29128, 1011)
        for fast in (0, 1):
            teams = [[dict(uid=4808, panel=dict(hp=4000, spe=600 if i == fast else 200)), 3056]
                     for i in (0, 1)]
            b = Battle(*teams, rules_version=5, experimental=True, audit=True)
            # Isolate the skill's purge from 1999's earlier soul purge, bleed and charm.
            # Use the fourth stay turn for the actual attacks and pin their order.
            for side in (0, 1):
                b.front(side).stay = 3
                b.front(side).give('免异常', 3, removable=False)
            b.front(fast).give('先制', 2, 6, removable=False)
            b.step(29128, 29128)
            for side in (0, 1):
                timer = b.front(side).effects[marker]
                start = 1 + int(side != fast)
                self.assertEqual((timer.start, timer.stop), (start, start+3))
            b.step(38053, 38053)
            self.assertEqual([r['source']['side'] for r in events(b, 1011)], [1-fast, fast])
            self.assertFalse(any(b.front(side).value(marker) for side in (0, 1)))
            self.assertFalse(any(r['residual'] for r in b.ledger.report(b)['net']))
            b.step(38053, 38053)
            self.assertFalse(events(b, 1011))

    def test_1999_purges_1011_before_either_attack_reaction_on_the_opening(self):
        teams = [[dict(uid=4808, panel=dict(hp=4000, spe=spe)), 3056] for spe in (600, 200)]
        b = Battle(*teams, rules_version=5, experimental=True, audit=True)
        b.step(29128, 29128)
        self.assertTrue(all(b.front(s).value(key(29128, 1011)) for s in (0, 1)))
        b.step(38053, 38053)
        self.assertTrue(any('使用攻击消回合' in line for line in b.log))
        self.assertFalse(events(b, 1011))

    def test_1011_exit_clears_the_timer_and_reentry_rejects_the_original_attack(self):
        b, u, v = duel(4808, reserve=True)
        b.execute(u, 29128, True)
        attack = b.execute(v, 11904, False)
        self.assertEqual(attack.damage, 0)
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertNotIn(key(29128, 1011), u.effects)
        b.step(29128, 11904)
        self.assertTrue(u.value(key(29128, 1011)))
        self.assertEqual(trial_extra_i.incoming_damage(
            b, u, v, 29128, 1011, (3, 100), '攻击', 100, attack), 100)

    def test_1784_noncritical_charge_guards_one_skill_including_all_its_segments(self):
        b, u, v = duel(3896)
        b.execute(u, 37872, True)
        attack = b.execute(v, 11904, False)
        self.assertGreater(attack.hits, 1)
        self.assertFalse(attack.crit)
        self.assertEqual(attack.damage, 0)
        self.assertTrue(all(e['raw'] > 0 and not e['adjusted'] for e in segments(b)))
        b.turn += 1
        b.start()
        self.assertGreater(b.execute(v, 11904, True).damage, 0)

    def test_2109_removes_2039_before_clearing_stages_and_2238_survives_as_charges(self):
        b = Battle([4706], [4600], rules_version=5, experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        b.execute(u, 28884, True)
        b.execute(v, 28586, False)
        u.stages['atk'] = 3
        self.assertFalse(b.inflict(u, v, '麻痹'))
        self.assertEqual((u.up, u.charges['免异常'], v.charges['免异常']), (0, 2, 0))
        self.assertNotIn(key(28586, 2109), v.charges)
        self.assertNotIn(key(28884, 2039), u.effects)
        self.assertEqual([r['source_skill'] for r in b.ledger.report(b)['rules']
                          if r.get('source_skill')], [28884, 28586])
        self.assertFalse(hasattr(b, '_trial_stack'))
