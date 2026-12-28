"""Rule-5 trial group J binding, cast identity and effect order."""
import unittest
from unittest.mock import patch

from pvp import Battle, registry, trial_effects, trial_extra_j as extra
from pvp.attack_rules import crit_rate
from pvp.catalog import DEFAULT, STAGES, effectiveness, skill
from pvp.state import Cast
from pvp.terms import references, trial_table, trigger_tag
from tests.pvp.test_trial_extra_d import bound, fixture
from tests.pvp.test_trial_extra_d_early import member
from tests.pvp.test_trial_extra_d_late import battle


class Bindings(unittest.TestCase):
    def test_exact_trial_tuples_and_complete_callbacks(self):
        trial_moves = {sid for uid, pet in trial_table()['pets'].items() if int(uid) not in DEFAULT
                       for sid, *_ in pet['moves']}
        self.assertEqual((len(extra.CLAUSES), len(extra.TAGS)), (59, 39))
        self.assertEqual(set(extra.TAGS), {eid for _, eid, _ in extra.CLAUSES})
        for (sid, eid, args), plan in extra.CLAUSES.items():
            with self.subTest(sid=sid, eid=eid):
                self.assertIn(sid, trial_moves)
                index = references()['skills'][str(sid)].index([eid, list(args)])
                self.assertEqual(extra.TAGS[eid], trigger_tag(eid))
                self.assertTrue(trial_effects.covered(sid, rules_version=5)[index])
                self.assertEqual(extra.compile_clause(sid, eid, args), plan)
                phases = (plan,) if isinstance(plan, str) else plan
                self.assertIsInstance(phases, tuple)
                self.assertTrue(phases)
                self.assertEqual(len(set(phases)), len(phases))
                for phase in phases:
                    self.assertTrue(callable(getattr(extra, phase)))
                if extra.TAGS[eid] == 'iconHit':
                    self.assertTrue(set(phases) & {'hit', 'prepare', 'verdict'})
                else:
                    self.assertEqual(extra.TAGS[eid], 'iconInherent')
                    self.assertLessEqual(set(phases), {'priority', 'invalid', 'prepare', 'used',
                                                        'missed', 'damage_bonus', 'enter', 'sure_hit'})
                for version in range(1, 5):
                    self.assertFalse(trial_effects.covered(sid, rules_version=version)[index])
                for bad in ((-1, eid, args), (sid, -1, args), (sid, eid, args + (1,)),
                            (float(sid), eid, args), (sid, float(eid), args), (sid, eid, list(args))):
                    self.assertIsNone(extra.compile_clause(*bad))
                if args:
                    self.assertIsNone(extra.compile_clause(sid, eid, (float(args[0]),) + args[1:]))

    def test_unresolved_sources_wrong_skill_and_parameter_substitutions(self):
        for triple in ((37087, 2079, ()), (38549, 2157, ()), (38549, 2422, ()),
                       (38148, 2359, ()), (38676, 2635, ()), (29539, 2637, (1, 2)),
                       (38678, 2639, ()), (38677, 2654, (2, 2)), (29539, 2655, (1, 2, 1)),
                       (38118, 2352, (100,)), (38372, 2459, (True, 150)), (38677, 2653, ())):
            self.assertIsNone(extra.compile_clause(*triple))

    def test_no_effect_on_standard_owners_or_old_listener_versions(self):
        b = Battle([3311], [3613], rules_version=5)
        u, v = b.front(0), b.front(1)
        u.give('受伤减半', 2, 17226)
        self.assertEqual(extra.incoming_damage(b, u, v, 17226, 127, (100, 2), '攻击', 90, None), 90)
        for version in range(1, 5):
            b, c, args = bound(3378, 25501, 850, version=version)
            u, v = c.user, c.target
            u.give('源生战力', 3, c.id)
            with patch.object(b, 'chance') as roll:
                self.assertFalse(extra.start(b, u, v, c.id, 850, args))
                roll.assert_not_called()
            u.temp['源生免伤'] = True
            self.assertEqual(extra.incoming_damage(b, u, v, c.id, 850, args, '攻击', 90, None), 90)


class AttackBoosts(unittest.TestCase):
    def test_full_health_or_ailment_at_direct_attack_calculation(self):
        for uid, sid, eid, args, expected in (
                (4186, 38148, 2222, (20,), .2), (3683, 38526, 2352, (100,), 1)):
            with self.subTest(sid=sid):
                b, c = fixture(uid, sid)
                u, v = c.user, c.target
                v.stages['spe'] = 2
                self.assertEqual(extra.compile_clause(sid, eid, args), ('prepare', 'damage_bonus'))
                self.assertEqual(extra.damage_bonus(b, u, v, sid, eid, args, c), 0)
                self.assertTrue(extra.prepare(b, c, eid, args))
                before = (u.info(), v.info(), vars(c).copy(), b.rng.getstate())
                for _ in range(2):
                    self.assertEqual(extra.damage_bonus(b, u, v, sid, eid, args, c), expected)
                self.assertEqual((u.info(), v.info(), vars(c), b.rng.getstate()), before)
                v.hp -= 1
                v.status['中毒'] = v.turn + 1
                c = Cast(u, v, c.move, True)
                self.assertEqual(extra.prepare(b, c, eid, args), eid == 2352)
                self.assertEqual(extra.damage_bonus(b, u, v, sid, eid, args, c), 2 if eid == 2352 else 0)

    def test_only_this_user_target_move_and_cast(self):
        b, c = fixture(3683, 38526)
        u, v = c.user, c.target
        self.assertTrue(extra.prepare(b, c, 2352, (100,)))
        for src, dst, sid, cast in ((v, u, c.id, c), (u, u, c.id, c), (u, v, 32393, c),
                                    (u, v, c.id, Cast(u, v, c.move, True)), (u, v, c.id, None)):
            self.assertEqual(extra.damage_bonus(b, src, dst, sid, 2352, (100,), cast), 0)
        v.entries += 1
        self.assertEqual(extra.damage_bonus(b, u, v, c.id, 2352, (100,), c), 0)

    def test_suppression_and_legacy(self):
        for options in ({'version': 4}, {'invalid': True}, {'missed': True}, {'hit_muted': True}):
            b, c = fixture(4186, 38148, **options)
            self.assertFalse(extra.prepare(b, c, 2222, (20,)))
            self.assertEqual(extra.damage_bonus(b, c.user, c.target, c.id, 2222, (20,), c), 0)
        b, c = fixture(4186, 38148, hit_muted=True, bypass=True)
        self.assertTrue(extra.prepare(b, c, 2222, (20,)))
        self.assertEqual(extra.damage_bonus(b, c.user, c.target, c.id, 2222, (20,), c), .2)
        c.user.turn += 1
        self.assertEqual(extra.damage_bonus(b, c.user, c.target, c.id, 2222, (20,), c), 0)

    def test_weak_matchup_uses_actual_coefficient_before_percentage_clause(self):
        for element, law, factor in (('暗影', 0, 1.5), ('普通', 0, 1), ('机械地面', 0, .75),
                                     ('机械地面', 5, .5)):
            b, c = fixture(3541, 38372, hit_muted=True, foe_hp=12000)
            u, v = c.user, c.target
            v.element = element
            v.memory['宁界之律'] = law
            self.assertEqual(extra.prepare(b, c, 2458, ()), factor < 1)
            b.strike(c)
            self.assertEqual(c.factor, factor)
            for kind in ('百分比', '固定'):
                self.assertEqual(b.damage(u, v, 100, kind), int(100 * (1 + max(0, 1 - factor))))
            self.assertEqual(b.damage(u, v, 100, '攻击'), 100)
            self.assertEqual(b.damage(u, v, 100, '真实'), 100)
            u.turn += 1
            self.assertEqual(b.damage(u, v, 100, '固定'), 100)

    def test_weak_matchup_rollback_only_for_the_late_blocked_cast(self):
        b, c = fixture(3541, 38372, crit=True)
        u, v = c.user, c.target
        v.element = '机械'
        v.give('免暴', 1)
        self.assertTrue(extra.prepare(b, c, 2458, ()))
        b.strike(c)
        self.assertTrue(c.invalid)
        other = Cast(u, v, c.move, True, invalid=True)
        self.assertFalse(extra.invalid(b, other, 2458, ()))
        self.assertTrue(extra.invalid(b, c, 2458, ()))
        self.assertFalse(extra.invalid(b, c, 2458, ()))
        self.assertEqual(b.damage(u, v, 100, '固定'), 100)


class Exchange(unittest.TestCase):
    def test_real_opening_then_swap_then_native_percentage_damage(self):
        # Use both opening souls here. The isolated callback fixtures above
        # deliberately suppress their modifiers in the integrated engine.
        for version in (4, 5):
            b = Battle([3541], [dict(uid=3389, panel={'hp': 9000})], seed=427, audit=True,
                       experimental=True, rules_version=version)
            u, v = b.front(0), b.front(1)
            v.stages['spa'] = 1
            c = b.execute(u, 38372, True)
            self.assertEqual(c.factor, .5)
            enabled = version == 5 and extra in getattr(trial_effects, 'EXTRAS', ())
            self.assertEqual((u.stages['spa'], v.stages['spa']), (1, 0) if enabled else (0, 1))
            report = b.ledger.report(b)
            ids = [t['effect_id'] for r in report['rules'] if r['skill'] == 38372
                   for t in r.get('seerapi', ()) if t['effect_id'] in (2458, 2459, 1163)]
            self.assertEqual(ids, [2458, 2459, 1163] if enabled else [1163])
            pct, = (e for e in report['events'] if e['kind'] == '百分比')
            self.assertEqual(pct['raw'], (u.stat('spa') + u.stat('spe')) // 4)
            self.assertEqual(pct['loss'], pct['raw'] * 3 // 2 if enabled else pct['raw'])

    def test_only_lower_stages_then_both_branches_on_new_state(self):
        b, c = fixture(3541, 38372)
        u, v = c.user, c.target
        u.stages.update(zip(STAGES, (-1, -4, 0, -1, 0, -2), strict=True))
        v.stages.update(zip(STAGES, (3, 0, 0, 1, 2, 4), strict=True))
        self.assertTrue(extra.hit(b, c, 2459, (1, 150)))
        self.assertEqual(tuple(u.stages.values()), (3, 0, 0, 1, 2, 4))
        self.assertEqual(tuple(v.stages.values()), (-1, -4, 0, -1, 0, -2))
        self.assertEqual(u.value('增伤'), 0)
        self.assertEqual(u.charges['免攻'], 1)
        self.assertTrue(b.execute(v, 17226, False).invalid)
        self.assertFalse(u.charges['免攻'])
        u.turn += 1
        self.assertEqual(u.value('增伤'), 1.5)
        u.turn += 1
        self.assertEqual(u.value('增伤'), 0)

    def test_then_is_independent_of_swapping_and_each_other(self):
        for mine, theirs in ((0, 0), (2, 0), (0, -1), (1, -1)):
            b, c = fixture(3541, 38372)
            u, v = c.user, c.target
            u.stages['acc'], v.stages['acc'] = mine, theirs
            self.assertEqual(extra.hit(b, c, 2459, (1, 150)), bool(mine or theirs))
            self.assertEqual((u.stages['acc'], v.stages['acc']), (mine, theirs))
            self.assertEqual(u.charges['免攻'], int(theirs < 0))
            u.turn += 1
            self.assertEqual(u.value('增伤'), 1.5 if mine else 0)

    def test_suppressed_swap_and_larger_outstanding_guard(self):
        b, c = fixture(3541, 38372, hit_muted=True)
        u, v = c.user, c.target
        u.stages['spa'], v.stages['spa'] = -1, 1
        u.charges['免攻'] = 2
        self.assertFalse(extra.hit(b, c, 2459, (1, 150)))
        self.assertEqual((u.stages['spa'], v.stages['spa']), (-1, 1))
        self.assertNotIn('增伤', u.effects)
        c.hit_muted = False
        self.assertTrue(extra.hit(b, c, 2459, (1, 150)))
        self.assertEqual(u.charges['免攻'], 2)
        self.assertTrue(b.purge(u))
        self.assertEqual(u.charges['免攻'], 2)


class PriorityAndPurge(unittest.TestCase):
    def test_maximum_against_current_strictly_and_without_writes(self):
        b, c = fixture(3994, 38677)
        u, v = c.user, c.target
        u.hp = 1
        self.assertEqual(extra.priority(b, u, c.id, 2638, ()), 0)
        v.hp -= 1
        before = (u.info(), v.info(), b.rng.getstate())
        for _ in range(2):
            self.assertEqual(extra.priority(b, u, c.id, 2638, ()), 1)
        self.assertEqual(extra.priority(b, u, 38678, 2638, ()), 0)
        self.assertEqual((u.info(), v.info(), b.rng.getstate()), before)
        for version in range(1, 5):
            b, c = fixture(3994, 38677, version=version)
            c.target.hp -= 1
            self.assertEqual(extra.priority(b, c.user, c.id, 2638, ()), 0)

    def test_successful_purge_refills_each_slot_including_fifth(self):
        b, c = fixture(3994, 38678)
        u, v = c.user, c.target
        u.pp.update(dict.fromkeys(u.pp, 0))
        v.give('不可消除', 2, removable=False)
        self.assertFalse(extra.hit(b, c, 2653, ()))
        v.give('增伤', 1, .2)
        v.give('锁回合', 1, removable=False)
        self.assertFalse(extra.hit(b, c, 2653, ()))
        self.assertEqual(sum(u.pp.values()), 0)
        del v.effects['锁回合']
        self.assertTrue(extra.hit(b, c, 2653, ()))
        self.assertEqual(set(v.effects), {'不可消除'})
        self.assertEqual(u.pp, {m.id: m.pp for m in u.skills.values()})
        v.give('增伤', 1, .2)
        self.assertTrue(extra.hit(b, c, 2653, ()))

    def test_no_purge_or_refill_on_failed_hit_and_old_rules(self):
        for options in ({'version': 4}, {'missed': True}, {'invalid': True}, {'hit_muted': True}):
            b, c = fixture(3994, 38678, **options)
            c.user.pp[c.id] = 0
            c.target.give('免攻', 1)
            self.assertFalse(extra.hit(b, c, 2653, ()))
            self.assertEqual(c.user.pp[c.id], 0)
            self.assertEqual(c.target.value('免攻'), 1)


def advance(u):
    u.turn += 1
    u.reset_turn()


class EarlyTrialClauses(unittest.TestCase):
    def test_attack_accuracy_is_separate_from_sure_status_moves(self):
        for uid, sid in ((3512, 24184), (4600, 28587)):
            for mid, *_ in trial_table()['pets'][str(uid)]['moves']:
                m = skill(uid, mid, experimental=True)
                self.assertTrue(m.attack or m.sure, (uid, mid))
            b, c, args = bound(uid, sid, 81)
            u, v = c.user, c.target
            self.assertTrue(extra.hit(b, c, 81, args))
            self.assertFalse(u.value('必中'))
            self.assertFalse(u.value('攻击必中'))
            attack = next(m.id for m in u.skills.values() if m.attack and not m.sure)
            advance(u)
            v.temp['闪避'] = 1
            self.assertTrue(u.value('攻击必中'))
            self.assertFalse(b.execute(u, attack, True).missed)
            u.turn += args[0]
            self.assertFalse(u.value('攻击必中'))
            self.assertTrue(b.execute(u, attack, True).missed)

    def test_half_damage_ignores_true_expires_and_requires_its_source(self):
        for uid, sid, first in ((2724, 17226, True), (4377, 27981, False)):
            b, c, args = bound(uid, sid, 127, first=first)
            u, v = c.user, c.target

            def received(kind='攻击', source=sid):
                return extra.incoming_damage(b, u, v, source, 127, args, kind, 101, None)

            self.assertEqual(received(), 101)
            before = b.rng.getstate()
            self.assertTrue(extra.hit(b, c, 127, args))
            self.assertEqual(before, b.rng.getstate())  # Both real rolls are 100%.
            if not first:
                self.assertEqual(received(), 101)
                advance(u)
            for _ in range(args[1]):
                for kind in ('攻击', '百分比', '固定'):
                    self.assertEqual(received(kind), 50)
                self.assertEqual(received('真实'), 101)
                self.assertEqual(received(source=-1), 101)
                advance(u)
            self.assertEqual(received(), 101)

    def test_low_damage_threshold_is_strict_and_attack_only(self):
        for uid, sid in ((3532, 24506), (4219, 27579)):
            b, c, args = bound(uid, sid, 576)
            u, v = c.user, c.target
            self.assertTrue(extra.hit(b, c, 576, args))
            self.assertEqual(u.effects['免小伤'].stop, u.turn + args[0])
            self.assertEqual(b.damage(v, u, 299, '攻击'), 0)
            self.assertEqual(b.damage(v, u, 300, '攻击'), 300)
            self.assertEqual(b.damage(v, u, 43, '固定'), 43)
            v.give('穿限', 1)
            self.assertEqual(b.damage(v, u, 299, '攻击'), 299)

    def test_reduction_depends_on_actually_clearing_positive_stages(self):
        b, c, args = bound(4732, 37812, 624, first=False)
        u, v = c.user, c.target
        v.stages['def'] = -2
        self.assertFalse(extra.hit(b, c, 624, args))
        v.stages['atk'] = 3
        v.give('锁强化', 1)
        self.assertFalse(extra.hit(b, c, 624, args))
        self.assertNotIn('抵减', u.effects)
        advance(v)
        v.acted = True
        self.assertTrue(extra.hit(b, c, 624, args))
        self.assertEqual((v.stages['atk'], v.stages['def']), (0, -2))
        self.assertEqual(u.value('抵减'), 0)
        for _ in range(2):
            advance(u)
            self.assertEqual(b.damage(v, u, 251, '固定'), 251)
            self.assertEqual(b.damage(v, u, 251, '攻击'), 51)
        advance(u)
        self.assertEqual(b.damage(v, u, 251, '固定'), 251)

    def test_crit_curve_is_local_to_the_cast_and_uses_the_real_cap(self):
        for uid, sid in ((3425, 31057), (4163, 34778)):
            b, c, args = bound(uid, sid, 696)
            u, v, panel = c.user, c.target, c.move
            u.give('暴击率', 2, .125)
            baseline = crit_rate(c)
            for count, bonus in ((1, args[0]), (2, args[0] + args[1]), (20, 100)):
                cast = Cast(u, v, panel, True)
                u.uses[sid] = count
                self.assertTrue(extra.prepare(b, cast, 696, args))
                self.assertAlmostEqual(crit_rate(cast), baseline + bonus / 100)
                self.assertEqual(crit_rate(c), baseline)
                self.assertIs(u.skills[sid], panel)

    def test_control_immunity_is_not_cleanse_or_blanket_immunity(self):
        for first in (True, False):
            b, c, args = bound(4677, 37513, 802, first=first)
            u = c.user
            u.status['睡眠'] = u.turn + 1
            self.assertTrue(extra.hit(b, c, 802, args))
            self.assertIn('睡眠', u.status)
            self.assertEqual(bool(u.value('免控制类异常')), first)
            u.turn += int(not first)
            self.assertEqual(u.effects['免控制类异常'].stop, u.turn + 5)
            self.assertEqual(u.value('免控制类异常'), 1)
            self.assertFalse(b.immune(u, '异常'))
            self.assertTrue(b.purge(u))
            self.assertFalse(u.value('免控制类异常'))

    def test_power_loss_counts_prior_hits_including_zero_damage_not_uses(self):
        b, c, args = bound(4126, 34596, 810)
        u, v, panel = c.user, c.target, c.move
        initial = dict(u.effects)
        u.uses[c.id] = 4
        self.assertFalse(extra.prepare(b, c, 810, args))
        self.assertTrue(extra.hit(b, c, 810, args))
        self.assertEqual((c.power, c.damage), (200, 0))
        for expected in (180, 160):
            nxt = Cast(u, v, panel, True, power=panel.power)
            self.assertTrue(extra.prepare(b, nxt, 810, args))
            self.assertEqual(nxt.power, expected)
            self.assertTrue(extra.hit(b, nxt, 810, args))
        self.assertEqual(panel.power, 200)
        self.assertEqual(u.effects, initial)

    def test_next_damage_snapshots_attack_loss_only_and_survives_other_packets(self):
        b, c, args = bound(4995, 38549, 811)
        u, v = c.user, c.target
        self.assertFalse(extra.hit(b, c, 811, args))
        b.damage(u, v, 50, '固定')
        b.damage(u, v, 70, '攻击')
        self.assertTrue(extra.hit(b, c, 811, args))
        b.damage(u, v, 19, '真实')
        self.assertEqual(b.damage(v, u, 20, '真实'), 20)
        self.assertEqual(b.damage(v, u, 155, '百分比'), 155)
        self.assertEqual(b.damage(v, u, 155, '固定'), 155)
        self.assertEqual(b.damage(v, u, 155, '攻击'), 85)
        self.assertEqual(b.damage(v, u, 155, '攻击'), 155)

    def test_one_guard_roll_per_active_turn_even_with_multiple_damage_segments(self):
        for first in (True, False):
            b, c, args = bound(3378, 25501, 850, first=first)
            u, v = c.user, c.target
            event = (b, u, v, c.id, 850, args)

            def receive(kind='攻击'):
                return extra.incoming_damage(*event, kind, 100, None)

            with patch.object(b, 'chance', side_effect=[False, True, True]) as roll:
                self.assertFalse(extra.start(*event))
                self.assertEqual(receive(), 100)
                initial = set(u.effects)
                self.assertTrue(extra.hit(b, c, 850, args))
                self.assertEqual(u.effects['源生战力'].stop, u.turn + 3 + int(not first))
                if not first:
                    roll.assert_not_called()
                    advance(u)
                    self.assertFalse(extra.start(*event))
                self.assertEqual((receive(), receive()), (100, 100))
                roll.assert_called_once_with(.5)
                advance(u)
                self.assertTrue(extra.start(*event))
                self.assertFalse(extra.start(*event))
                self.assertEqual(set(u.effects) - initial, {'源生战力'})
                self.assertEqual((receive(), receive(), receive('固定')), (0, 0, 100))
                advance(u)
                self.assertTrue(extra.start(*event))
                self.assertEqual(roll.call_count, 3)
                b.purge(u)
                self.assertEqual(receive(), 100)
                advance(u)
                self.assertFalse(extra.start(*event))


class DamageClauses(unittest.TestCase):
    def test_floor_starts_next_turn_and_precedes_shield(self):
        for uid, sid in ((4444, 29345), (3637, 32177)):
            b, c, args = bound(uid, sid, 871)
            u, v = c.user, c.target
            turns, floor = args
            self.assertTrue(extra.hit(b, c, 871, args))
            self.assertFalse(u.value('最低伤害'))
            u.turn += turns
            weak = Cast(u, v, next(m for m in u.skills.values() if m.attack), True, power=1)
            v.shield = 50
            b.strike(weak)
            self.assertEqual((weak.raw, weak.damage), (floor, floor-50))
            u.turn += 1
            self.assertFalse(u.value('最低伤害'))

    def test_conversion_requires_reversal_and_respects_action_order(self):
        for sid, first in ((31350, True), (38540, False)):
            b, c, args = bound(4947, sid, 1043, first=first)
            u, v = c.user, c.target
            self.assertFalse(extra.hit(b, c, 1043, args))
            u.stages['spe'] = -2
            u.give('锁弱化', 1)
            self.assertFalse(extra.hit(b, c, 1043, args))
            self.assertNotIn('转化', u.effects)
            del u.effects['锁弱化']
            self.assertTrue(extra.hit(b, c, 1043, args))
            self.assertEqual(u.stages['spe'], 2)
            self.assertEqual(bool(u.value('转化')), first)
            u.turn += int(not first)
            u.hp = 400
            for kind in ('固定', '百分比', '攻击'):
                self.assertEqual(b.damage(v, u, 50, kind), 0)
            self.assertEqual(u.hp, 550)
            self.assertEqual(b.damage(v, u, 50, '真实'), 50)
            u.turn += args[0]
            self.assertEqual(b.damage(v, u, 50, '攻击'), 50)

    def test_multiplier_uses_one_roll_per_valid_cast_and_nonstacking_retry(self):
        for uid, sid, p, base, boosted in ((3437, 31116, .35, 5, 6), (3896, 33462, .30, 2, 3)):
            b, c, args = bound(uid, sid, 1242)
            u, v = c.user, c.target
            with patch.object(b, 'chance', side_effect=[False, False, True, True]) as roll:
                for prob, multiple in ((.2, 1), (p, 1), (p, boosted), (.2, base)):
                    c = Cast(u, v, c.move, True)
                    self.assertEqual(extra.prepare(b, c, 1242, args), multiple > 1)
                    roll.assert_called_with(prob)
                    self.assertEqual(c.multiplier, multiple)
                    extra.hit(b, c, 1242, args)
                    for flag in ('hit_muted', 'invalid', 'missed'):
                        blocked = Cast(u, v, c.move, True, **{flag: True})
                        self.assertFalse(extra.prepare(b, blocked, 1242, args))
                        self.assertFalse(extra.hit(b, blocked, 1242, args))
                self.assertEqual(roll.call_count, 4)

    def test_no_retry_without_a_roll_on_the_same_attack_and_turn(self):
        b, c, args = bound(3437, 31116, 1242)
        self.assertFalse(extra.hit(b, c, 1242, args))
        with patch.object(b, 'chance', return_value=False):
            self.assertFalse(extra.prepare(b, c, 1242, args))
        c.user.turn += 1
        self.assertFalse(extra.hit(b, c, 1242, args))
        self.assertFalse(c.user.charges['31116·下次翻倍提升'])

    def test_charge_only_halves_one_attack_and_steal_must_succeed(self):
        rows = ((4258, 27637, 1265), (4947, 31346, 1265),
                (4947, 38539, 1265), (4622, 37218, 1287))
        for uid, sid, eid in rows:
            b, c, args = bound(uid, sid, eid)
            u, v = c.user, c.target
            if eid == 1287:
                self.assertFalse(extra.hit(b, c, eid, args))
                v.stages['spe'] = 2
                u.give('禁止强化', 1)
                self.assertFalse(extra.hit(b, c, eid, args))
                self.assertFalse(u.charges['下次攻击减伤'])
                del u.effects['禁止强化']
            self.assertTrue(extra.hit(b, c, eid, args))
            self.assertEqual((u.charges['下次攻击减伤'], u.charges['减半']), (1, 0))
            if eid == 1287:
                self.assertEqual((u.stages['spe'], v.stages['spe']), (2, 0))
            b.purge(u)
            self.assertEqual([b.damage(v, u, 101, kind) for kind in ('固定', '百分比', '攻击', '攻击')],
                             [101, 101, 50, 101])

    def test_1265_and_1287_add_to_ordinary_reduction_for_exactly_one_multihit_attack(self):
        for uid, sid in ((4258, 27637), (4947, 31346), (4947, 38539), (4622, 37218)):
            for side in (0, 1):
                b, u, v = battle(uid, sid, foe=4422, side=side)
                v.stages['spa'] = 1
                u.give('必中', 1)
                b.execute(u, sid, True)
                u.give('减伤', 1, .25)
                v.give('必中', 1)
                self.assertEqual(b.damage(v, u, 0, '攻击'), 0)
                self.assertEqual(u.charges['下次攻击减伤'], 1)
                start = len(b.ledger.report(b)['events'])
                c = b.execute(v, 36147, False)
                hits = [e for e in b.ledger.report(b)['events'][start:] if e['kind'] == '攻击']
                self.assertEqual((c.hits, len(hits)), (14, 14))
                self.assertEqual([e['adjusted'] for e in hits], [e['raw'] // 4 for e in hits])
                self.assertEqual(u.charges['下次攻击减伤'], 0)
                self.assertEqual(b.damage(v, u, 400, '攻击'), 300)

    def test_extra_damage_is_immediate_and_removable(self):
        for uid, sid in ((4355, 27926), (4600, 28601), (4677, 28835)):
            b, c, args = bound(uid, sid, 1469)
            u, v = c.user, c.target
            self.assertTrue(extra.hit(b, c, 1469, args))
            self.assertEqual([b.damage(u, v, 100, kind) for kind in ('固定', '百分比', '攻击', '真实')],
                             [130, 130, 100, 100])
            self.assertTrue(b.purge(u))
            self.assertEqual(b.damage(u, v, 100, '固定'), 100)

    def test_crit_bonus_requires_this_cast_and_checks_crit_after_prepare(self):
        for uid, sid in ((3954, 36669), (13311, 38625)):
            b, c, args = bound(uid, sid, 1840)
            key = (b, c.user, c.target, sid, 1840, args)
            other = Cast(c.user, c.target, c.move, True, crit=True)
            self.assertTrue(extra.prepare(b, c, 1840, args))
            self.assertEqual(extra.damage_bonus(*key, c), 0)
            c.crit = True
            self.assertEqual(extra.damage_bonus(*key, c), 1)
            self.assertEqual(extra.damage_bonus(*key, c), 1)
            self.assertEqual(extra.damage_bonus(*key, other), 0)
            self.assertEqual(extra.damage_bonus(b, c.user, c.target, sid+1, 1840, args, c), 0)
            c.hit_muted = True
            self.assertEqual(extra.damage_bonus(*key, c), 0)

    def test_clear_success_no_boost_and_locked_boost_are_distinct(self):
        b, c, args = bound(4648, 37383, 1897)
        u, v = c.user, c.target
        v.stages['spe'] = 2
        v.give('锁强化', 1)
        self.assertFalse(extra.hit(b, c, 1897, args))
        self.assertNotIn('受疗降低', v.effects)
        del v.effects['锁强化']
        self.assertTrue(extra.hit(b, c, 1897, args))
        self.assertFalse(v.up)
        self.assertEqual(b.damage(v, u, 300, '攻击'), 200)
        self.assertEqual(b.damage(v, u, 300, '固定'), 300)
        self.assertNotIn('受疗降低', v.effects)
        v.acted = True
        self.assertTrue(extra.hit(b, c, 1897, args))
        v.hp = 400
        self.assertEqual(b.heal(v, 100), 100)
        v.turn += 1
        self.assertEqual(b.heal(v, 100, skill=False), 50)
        v.turn += 2
        self.assertEqual(b.heal(v, 100), 100)

    def test_independent_reduction_only_on_active_source_and_attack(self):
        for uid, sid, first in ((4800, 29158, True), (4861, 38225, False)):
            b, c, args = bound(uid, sid, 1984, first=first)
            u, v = c.user, c.target
            enemy = Cast(v, u, next(m for m in v.skills.values() if m.attack), True)
            key = (b, u, v, sid, 1984, args)
            self.assertEqual(extra.incoming_damage(*key, '攻击', 81, enemy), 81)
            self.assertTrue(extra.hit(b, c, 1984, args))
            if not first:
                self.assertEqual(extra.incoming_damage(*key, '攻击', 81, enemy), 81)
                u.turn += 1
            self.assertEqual(extra.incoming_damage(*key, '攻击', 81, None), 40)
            self.assertEqual(extra.incoming_damage(b, u, v, sid+1, 1984, args, '攻击', 81, enemy), 81)
            for kind in ('固定', '百分比', '真实'):
                self.assertEqual(extra.incoming_damage(*key, kind, 81, enemy), 81)
            enemy.ignore_reduction = .5
            self.assertEqual(extra.incoming_damage(*key, '攻击', 81, enemy), 60)
            self.assertEqual(extra.incoming_damage(*key, '攻击', 81, c), 81)
            enemy.ignore_reduction = 1
            self.assertEqual(extra.incoming_damage(*key, '攻击', 81, enemy), 81)
            enemy.ignore_reduction = 0
            v.temp['减伤上限'] = 1
            self.assertEqual(extra.incoming_damage(*key, '攻击', 81, enemy), 56)
            v.entries += 1
            self.assertEqual(extra.incoming_damage(*key, '攻击', 81, enemy), 81)
            u.turn += 2
            self.assertEqual(extra.incoming_damage(*key, '攻击', 81, None), 81)


def freeze_cast():
    b, c, args = bound(4911, 38419, 2505)
    # 2724's first-entry soul 128 protects it for the first two turns.
    b.turn = c.user.turn = c.target.turn = 3
    c.target.reset_turn()
    return b, c, args


class LateClauses(unittest.TestCase):
    def test_2492_equal_combined_amounts_and_order(self):
        for first in (True, False):
            b, c, args = bound(4000, 38420, 2492, first=first)
            u, v = c.user, c.target
            u.shield, v.shield, u.cover, v.cover = 100, 50, 30, 120
            v.charges['琼林'] = 1
            sid = next(iter(v.pp))
            v.pp[sid] = 0
            self.assertTrue(extra.hit(b, c, 2492, args))
            self.assertEqual((u.shield, v.shield, u.cover, v.cover), (0, 0, 0, 0))
            self.assertEqual(v.pp[sid], min(5, v.skills[sid].pp))
            self.assertNotIn('琼林', v.charges)
            self.assertFalse(u.effects)
            for offset in range(4):
                self.assertEqual(bool(v.value('禁换')), offset in (1, 2))
                self.assertEqual(bool(v.value('封属')), int(v.acted) <= offset < 2 + int(v.acted))
                v.turn += 1

    def test_2492_empty_unequal_or_one_kind_only(self):
        for shield, cover in ((0, 0), (100, 101), (100, 0), (0, 100)):
            b, c, args = bound(4000, 38420, 2492)
            u, v = c.user, c.target
            u.shield, v.cover = shield, cover
            self.assertEqual(extra.hit(b, c, 2492, args), bool(shield or cover))
            self.assertEqual((u.shield, v.cover), (0, 0))
            self.assertNotIn('禁换', v.effects)
            self.assertNotIn('封属', v.effects)

    def test_2492_emits_real_cover_break_events_on_both_sides(self):
        b, c, args = bound(4000, 38420, 2492)
        u, v = c.user, c.target
        u.shield, u.cover, v.cover = 80, 35, 45
        with patch.object(b, '_barrier_broken', wraps=b._barrier_broken) as broken:
            self.assertTrue(extra.hit(b, c, 2492, args))
        self.assertEqual([call.args for call in broken.call_args_list], [(u, '盾', '消除'), (u, '罩'), (v, '罩')])
        self.assertEqual(v.value('封属'), 1)

    def test_2500_best_matchup_retains_divine_stab_and_lasts_one_strike(self):
        for defense, best in (('光', '自然'), ('超能', '光'), ('次元', '冰'),
                              ('战斗', '超能'), ('冰', '神灵')):
            with self.subTest(defense=defense):
                b, c, args = bound(4000, 38423, 2500, hit_muted=True)
                u, v = c.user, c.target
                v.element = defense
                self.assertFalse(extra.used(b, u, v, c.id, 2500, args, c))
                self.assertTrue(extra.prepare(b, c, 2500, args))
                other = Cast(u, v, u.skills[38421], False, power=50)
                self.assertFalse(extra.used(b, u, v, c.id, 2500, args, other))
                b.strike(c)
                self.assertEqual(c.factor, effectiveness(best, defense))
                self.assertTrue(c._formula['stab'])
                self.assertIs(c.move, u.skills[c.id])
                self.assertNotIn('择系', u.charges)
                self.assertTrue(extra.used(b, u, v, c.id, 2500, args, c))
                self.assertNotIn('择系', u.marks)
                b.strike(other)
                self.assertEqual(other.factor, effectiveness('自然', defense))

    def test_2500_opposite_selector_uses_current_types(self):
        b, c, args = bound(4000, 38423, 2500)
        c.target.element = '超能战斗'
        c.target.memory['宁界之律'] = 5
        self.assertTrue(extra.prepare(b, c, 2500, args))
        b.strike(c)
        self.assertEqual(c.factor, effectiveness('神灵', c.target.element))

    def test_2500_previous_cast_cannot_disarm_a_new_turn(self):
        b, c, args = bound(4000, 38423, 2500, foe_hp=9000)
        u, v = c.user, c.target
        self.assertTrue(extra.prepare(b, c, 2500, args))
        b.strike(c)
        advance(u)
        nxt = Cast(u, v, c.move, True)
        self.assertTrue(extra.prepare(b, nxt, 2500, args))
        self.assertFalse(extra.used(b, u, v, c.id, 2500, args, c))
        self.assertEqual(u.charges['择系'], 1)
        self.assertTrue(extra.used(b, u, v, nxt.id, 2500, args, nxt))
        self.assertNotIn('择系', u.marks)

    def test_2501_invalid_recalculates_damage_only_using_current_spa(self):
        for spa, stage, expected in ((259, 0, 50), (260, 0, 100), (260, 2, 200)):
            b, c, args = bound(4000, 38421, 2501, invalid=True, first=False)
            u = c.user
            u.base['spa'], u.stages['spa'] = spa, stage
            before = dict(u.pp)
            self.assertTrue(extra.invalid(b, c, 2501, args))
            events = [e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击']
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0]['formula']['power'], expected)
            self.assertGreater(events[0]['loss'], 0)
            self.assertEqual((u.pp, u.uses[c.id], c.invalid, c.damage), (before, 0, True, 0))
            self.assertNotIn('先制', u.effects)

    def test_2501_no_retry_after_a_miss_or_reentry_and_no_defense_bypass(self):
        b, c, args = bound(4000, 38421, 2501, missed=True)
        u, v = c.user, c.target
        self.assertFalse(extra.invalid(b, c, 2501, args))
        c.missed, c.invalid = False, True
        u.give('必暴', 1)
        v.give('免暴', 1)
        self.assertTrue(extra.invalid(b, c, 2501, args))
        self.assertEqual(v.hp, v.maxhp)
        v.entries += 1
        self.assertFalse(extra.invalid(b, c, 2501, args))

    def test_2501_unrepresentable_custom_panel_fails_before_a_roll(self):
        b, c, args = bound(4000, 38421, 2501, invalid=True)
        c.user.base['spa'] = 10**50
        before = b.rng.getstate()
        self.assertFalse(extra.invalid(b, c, 2501, args))
        self.assertEqual((b.rng.getstate(), c.target.hp), (before, c.target.maxhp))

    def test_2505_speed_thresholds_reset_only_on_departure(self):
        b, c, args = freeze_cast()
        u, v = c.user, c.target
        u.base['spe'] = 169
        self.assertFalse(extra.hit(b, c, 2505, args))
        self.assertFalse(u.attempts)
        u.base['spe'] = 170
        self.assertTrue(extra.hit(b, c, 2505, args))
        self.assertIn('冰封', v.status)
        v.status.clear()
        u.reset_turn()
        self.assertFalse(extra.hit(b, c, 2505, args))
        u.stages['spe'] = 2
        self.assertEqual(u.stat('spe'), 340)
        self.assertTrue(extra.hit(b, c, 2505, args))
        v.status.clear()
        self.assertFalse(extra.hit(b, c, 2505, args))
        u.reset_field()
        self.assertTrue(extra.hit(b, c, 2505, args))

    def test_2505_immunity_consumes_one_attempt(self):
        b, c, args = freeze_cast()
        c.user.base['spe'] = 339
        c.target.charges['免异常'] = 1
        self.assertFalse(extra.hit(b, c, 2505, args))
        self.assertFalse(extra.hit(b, c, 2505, args))
        self.assertEqual(c.user.attempts, [('冰封', 1)])
        self.assertNotIn('免异常', c.target.charges)
        self.assertNotIn('冰封', c.target.status)

    def test_2604_unavailable_form_does_not_disable_independent_1840(self):
        b, c, args = bound(13311, 38625, 2604)
        u, v = c.user, c.target
        original = u.skills[c.id]
        self.assertIsNone(extra.compile_clause(c.id, 2604, args))
        u.element = '神灵'
        self.assertFalse(extra.prepare(b, c, 2604, args))
        self.assertEqual((c.move, c.ignore_reduction), (original, 0))
        self.assertTrue(extra.prepare(b, c, 1840, (100,)))
        c.crit = True
        self.assertEqual(extra.damage_bonus(b, u, v, c.id, 1840, (100,), c), 1)


class LiveEventOrder(unittest.TestCase):
    """Full dispatch, including opening passives and native effects in other slots."""

    def test_mirror_127_applies_before_the_second_180_removes_it(self):
        for side in (0, 1):
            b, u, v = battle(2724, 17226, foe=2724, side=side)
            u.give('必中', 1)
            v.give('必中', 1)
            b.step(17226, 17226)
            effects = [(rule['source']['side'], e['effect_id'])
                       for rule in b.ledger.report(b)['rules'] if rule['triggered']
                       for e in rule.get('seerapi', ()) if e['effect_id'] in (127, 180)]
            self.assertEqual(effects, [(side, 127), (side, 180), (side, 127),
                                       (1-side, 127), (1-side, 180)])
            self.assertFalse(u.value('受伤减半'))
            self.assertEqual((v.effects['受伤减半'].start, v.effects['受伤减半'].stop), (2, 4))
            v.cover = 30
            self.assertEqual(b.damage(u, v, 101, '固定'), 20)
            self.assertEqual(b.damage(v, u, 101, '百分比'), 101)
            self.assertEqual(b.damage(u, v, 101, '真实'), 101)

    def test_850_roll_covers_all_segments_and_only_the_current_entry(self):
        for seed, guarded in ((1, True), (5, False)):
            b, u, v = battle(3378, 25501, foe=member(4995, 10703), allies=(2724,), seed=seed)
            b.execute(u, 25501, True)
            v.give('必中', 1)
            c = b.execute(v, 10703, False)
            self.assertGreater(c.hits, 1)
            self.assertEqual(c.damage, 0 if guarded else c.raw)
            self.assertEqual(b.damage(v, u, 110, '百分比'), 110)
            b.switch(0, 1)
            b.switch(0, 0)
            self.assertEqual(b.damage(v, u, 101, '攻击'), 101)
            b.execute(u, 25501, True)
            self.assertEqual(u.temp['源生免伤入场'], u.entries)
            b.turn += 1
            b.start()
            self.assertEqual(u.temp['源生免伤入场'], u.entries)
            before = b.rng.getstate()
            registry.trial_event(b, u, 'start')
            self.assertEqual(b.rng.getstate(), before)
            b.purge(u)
            self.assertEqual(b.damage(v, u, 103, '攻击'), 103)

    def test_802_control_immunity_has_its_own_clock(self):
        b, u, v = battle(4677, 37513, foe=2724)
        b.execute(u, 37513, True)
        self.assertFalse(b.inflict(v, u, '麻痹'))
        self.assertTrue(b.inflict(v, u, '烧伤'))
        self.assertEqual(u.effects['免控制类异常'].stop, 6)
        b.purge(u)
        self.assertTrue(b.inflict(v, u, '麻痹'))

    def test_1984_follows_ordinary_reduction_before_shield(self):
        b, u, v = battle(4800, 29158, foe=2724)
        b.execute(u, 29158, True)
        v.effects.pop('威怯', None)  # Remove 2009's independent 60% output cut.
        u.give('减伤', 1, .25)
        u.shield = 25
        c = Cast(v, u, v.skills[12011], False)
        self.assertEqual(b.damage(v, u, 401, '攻击', cast=c), 125)
        self.assertEqual(b.damage(v, u, 401, '固定'), 401)
        # 2009 may also apply 威怯. Outgoing 401 -> 160, ordinary 120,
        # independent reduction to 60, then spend the 25-point shield.
        v.give('威怯', 1)
        u.shield = 25
        self.assertEqual(b.damage(v, u, 401, '攻击', cast=c), 35)
        self.assertEqual(b.damage(v, u, 401, '固定'), 160)
        for gate in ('invalid', 'missed', 'bonus'):
            other = Cast(v, u, v.skills[12011], False, **{gate: True})
            self.assertEqual(extra.incoming_damage(b, u, v, 29158, 1984, (2, 50),
                                                   '攻击', 301, other), 301)

    def test_1242_retry_needs_a_landed_failed_roll(self):
        for case in ('invalid', 'muted', 'missed', 'blocked', 'landed'):
            b, u, v = battle(3896, 33462, foe=2724)
            if case == 'blocked':
                u.give('必暴', 1)
                v.give('免暴', 1)
            elif case == 'invalid':
                u.charges['技能无效'] = 1
            elif case == 'muted':
                u.charges['命中失效'] = 1
            elif case == 'missed':
                v.temp['闪避'] = 1
            c = b.execute(u, 33462, True)
            self.assertEqual(hasattr(c, '_trial_1242'), case in ('blocked', 'landed'))
            self.assertEqual(u.charges['33462·下次翻倍提升'], int(case == 'landed'))

    def test_ordinary_bonuses_sum_with_native_effects_and_never_leak_to_another_cast(self):
        for uid, sid, rate in ((4258, 35283, .5), (4599, 37084, 2), (4258, 35288, 1),
                               (3954, 36669, 1), (13311, 38625, 1), (4186, 38148, .2),
                               (3683, 38526, 2)):
            for muted in (False, True):
                with self.subTest(sid=sid, muted=muted):
                    b, u, v = battle(uid, sid, foe=2724)
                    u.give('必中', 1)
                    u.give('必暴', 1)
                    u.give('增伤', 1, .25)
                    if sid == 35283:
                        v.stages['atk'] = 1  # Disable the independent native 1021.
                    if sid == 37084:
                        v.hp = 2000
                    if sid == 35288:
                        u.hp = 2000
                    if sid == 38526:
                        v.status['中毒'] = 2
                    u.charges['命中失效'] = int(muted)
                    c = b.execute(u, sid, sid != 35288)
                    # 4186 has a separate 30% increase. 1718 has an extra factor.
                    expected = 1.25 + .3 * (uid == 4186) + (0 if muted else rate)
                    if sid == 35288 and not muted:
                        expected *= 1.5
                    self.assertAlmostEqual(c.multiplier, expected)
                    self.assertEqual(registry.damage_bonus(b, c), 0 if muted else rate)
                    self.assertEqual(registry.damage_bonus(b, Cast(u, v, c.move, c.first)), 0)
