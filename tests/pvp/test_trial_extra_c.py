"""Real opt-in move slots, original parameters and negative cases for C clauses."""
import unittest
from unittest.mock import patch

from tests.pvp.clause_fixture import clause_battle
from pvp import Battle
from pvp import trial_effects, trial_extra_c as clauses
from pvp.catalog import loadout, skill
from pvp.state import Cast
from pvp.terms import references, skill_args, trigger_tag


def fixture(uid, sid, foe=2724, *, first=True, version=5, hp=1200, foe_hp=1200):
    moves = [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[4 if skill(uid, sid, experimental=True).fifth else 0] = sid
    left = dict(uid=uid, moves=moves, panel={'hp': hp})
    right = dict(uid=foe, panel={'hp': foe_hp})
    b = clause_battle([left], [right], seed=11, experimental=True, audit=True, rules_version=version)
    u, v = b.front(0), b.front(1)
    return b, Cast(u, v, u.skills[sid], first, power=u.skills[sid].power)


def apply(b, c, eid):
    phase = clauses.RULES[eid][1]
    args = skill_args(c.id, eid, len(clauses.RULES[eid][2][c.id]))
    name = phase if isinstance(phase, str) else phase[0]
    if name == 'before_damage':
        return clauses.before_damage(b, c.user, c.target, c.id, eid, args, c)
    return getattr(clauses, name)(b, c, eid, args)


class ClauseDispatch(unittest.TestCase):
    def test_original_combinations_only_and_no_change_to_rules_one_to_four(self):
        self.assertEqual(set(clauses.TAGS), set(clauses.RULES))
        self.assertEqual(sum(len(row[2]) for row in clauses.RULES.values()), 65)
        for eid, (tag, phase, sources) in clauses.RULES.items():
            self.assertEqual(clauses.TAGS[eid], trigger_tag(eid))
            self.assertEqual(tag, 'iconInherent' if phase in ('priority', 'enter') else 'iconHit')
            names = (phase,) if isinstance(phase, str) else phase
            self.assertEqual(len(set(names)), len(names))
            for name in names:
                self.assertTrue(callable(getattr(clauses, name)))
            for sid, args in sources.items():
                with self.subTest(eid=eid, sid=sid):
                    slot = references()['skills'][str(sid)].index([eid, list(args)])
                    supported = eid != 2416 or clauses.lotus.available()
                    registered = 'before_damage' not in names or 'before_damage' in trial_effects.EXTRA_EVENTS
                    self.assertEqual(trial_effects.covered(sid, rules_version=5)[slot], supported and registered)
                    self.assertEqual(clauses.compile_clause(sid, eid, args), phase if supported else None)
                    for version in range(1, 5):
                        self.assertFalse(trial_effects.covered(sid, rules_version=version)[slot])
                    for wrong in (args + (0,), list(args), None, tuple(float(x) for x in args) or (False,)):
                        self.assertIsNone(clauses.compile_clause(sid, eid, wrong))
                    self.assertIsNone(clauses.compile_clause(-1, eid, args))
        for key in ((36669, 2025, (0,)), (36669, 1632, (200, 1, 200)), (36669, 1701, (50,)),
                    (37000.0, 1701, (50,)), (37000, 1701.0, (50,)), (35647, 1549, (True,)),
                    (28585, 464, (40,)), (28833, 533, ()), (34409, 533, (0,))):
            self.assertIsNone(clauses.compile_clause(*key))

    def test_pending_combinations_never_claim_partial_coverage(self):
        pending = (
            (10057, 8), (11000, 28), (12009, 112), (28883, 156), (35021, 421),
            (28585, 464), (34595, 482), (28833, 533), (24740, 658), (30749, 750),
            (37741, 1212), (37750, 1212), (33695, 1501), (33698, 1505),
            (36997, 1775),
            (37512, 2208), (38147, 2358),
        )
        for sid, eid in pending:
            with self.subTest(sid=sid, eid=eid):
                args, = (a for code, a in references()['skills'][str(sid)] if code == eid)
                self.assertIsNone(clauses.compile_clause(sid, eid, tuple(args)))

    def test_invalid_missed_suppressed_and_wrong_phase_do_not_roll_or_apply(self):
        for flag in ('invalid', 'missed', 'hit_muted'):
            for uid, sid, fn, args in (
                (4765, 37916, clauses.hit, (1468, (300, 1))),
                (4586, 37000, apply, (1701,)),
                (4126, 34598, clauses.verdict, (1607, (3,), False)),
            ):
                b, c = fixture(uid, sid)
                setattr(c, flag, True)
                c.user.shield = 10
                before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
                self.assertIs(fn(b, c, *args), False)
                self.assertEqual((b.snapshot(), b.rng.getstate(), b.ledger.report(b)), before)
        b, c = fixture(4586, 37000, first=False)
        self.assertIs(clauses.hit(b, c, 1701, (50,)), False)
        c.hit_muted = c.bypass = True
        self.assertIs(apply(b, c, 1701), True)

    def test_direct_calls_isolate_old_versions_and_standard_units(self):
        for version in range(1, 5):
            b, c = fixture(3954, 36669, version=version)
            self.assertEqual(clauses.priority(b, c.user, c.id, 2025, ()), 0)
            self.assertIs(clauses.hit(b, c, 1632, (200, 2, 200)), False)
            self.assertEqual(c.target.hp, c.target.maxhp)
        _, c = fixture(3954, 36669)
        standard = Battle([4422], [4422], experimental=True)
        u, v = standard.front(0), standard.front(1)
        self.assertEqual(clauses.priority(standard, u, c.id, 2025, ()), 0)
        self.assertIs(clauses.hit(standard, Cast(u, v, c.move, True), 1632, (200, 2, 200)), False)


class AttackAndRecovery(unittest.TestCase):
    def test_36_zeroes_hp_on_hit_without_rolling_again_or_bypassing_revival(self):
        b, c = fixture(4942, 10210)
        self.assertEqual(c.move.accuracy, .15)
        v = c.target
        v.shield = v.cover = 500
        v.temp['无圣显'] = 1
        with patch.object(b.rng, 'random') as draw:
            self.assertTrue(apply(b, c, 36))
            self.assertEqual(v.hp, v.maxhp)
            self.assertTrue(apply(b, c, 36))
            self.assertEqual((v.hp, v.shield, v.cover), (0, 500, 500))
            self.assertFalse(apply(b, c, 36))
            draw.assert_not_called()

    def test_53_double_next_two_turns_once_and_allow_purge(self):
        for uid, sid, attack in ((3407, 21305, 38408), (4618, 28647, 37202)):
            with self.subTest(sid=sid):
                b, c = fixture(uid, sid)
                u = c.user
                self.assertTrue(apply(b, c, 53))
                for offset, factor in enumerate((1, 2, 2, 1)):
                    u.turn = b.turn + offset
                    strike = Cast(u, c.target, u.skills[attack], True)
                    trial_effects.prepare(b, strike)
                    self.assertEqual(strike.multiplier, factor)
                apply(b, c, 53)
                self.assertTrue(b.purge(u))
                u.turn += 1
                self.assertFalse(u.value('攻击伤害翻倍'))

    def test_64_matching_user_ailments_double_once_and_keep_burn_power_penalty(self):
        for statuses, doubled in ((('烧伤',), True), (('冻伤',), True), (('中毒',), True),
                                  (('冻伤', '中毒'), True), (('冰封', '流血'), False)):
            with self.subTest(statuses=statuses):
                b, c = fixture(3986, 14623)
                c.user.status.update(dict.fromkeys(statuses, 3))
                c.target.status['中毒'] = 3
                self.assertIs(apply(b, c, 64), doubled)
                self.assertEqual(c.multiplier, 2 if doubled else 1)
                strike = Cast(c.user, c.target, c.move, True, power=c.move.power)
                b.strike(strike)
                formula = b.ledger.report(b)['events'][-1]['formula']
                self.assertEqual(formula['power'], 55 if '烧伤' in statuses else 110)

    def test_89_recover_fraction_of_attack_loss_after_setup_with_no_overrun(self):
        for uid, sid, attack, turns, gain in ((3512, 24184, 31504, 2, 33),
                                               (3437, 25572, 31117, 3, 50)):
            with self.subTest(sid=sid):
                b, c = fixture(uid, sid)
                u = c.user
                u.hp = 100
                self.assertTrue(apply(b, c, 89))
                for offset in range(turns+2):
                    u.turn = b.turn + offset
                    before = u.hp
                    b.after_use(Cast(u, c.target, u.skills[attack], True, damage=101, raw=900))
                    self.assertEqual(u.hp-before, gain if 1 <= offset <= turns else 0)
                apply(b, c, 89)
                self.assertTrue(b.purge(u))
                u.turn += 1
                self.assertFalse(u.value('吸血'))

    def test_131_uses_targets_gender_and_never_extends_the_current_turn(self):
        # Male (trial and standard), female, genderless. No invalidation.
        for foe, male in ((4586, True), (4422, True), (4853, False), (5000, False)):
            for first in (True, False):
                with self.subTest(foe=foe, first=first):
                    b, c = fixture(4853, 29231, foe, first=first)
                    u, v = c.user, c.target
                    v.acted = not first
                    self.assertIs(clauses.hit(b, c, 131, (1,)), male)
                    self.assertFalse(u.value('免攻'))
                    for kind in ('攻击', '固定', '百分比'):
                        self.assertEqual(b.damage(v, u, 20, kind), 0 if male else 20)
                    self.assertEqual(b.damage(v, u, 20, '真实'), 20)
                    u.turn += 1
                    self.assertEqual(b.damage(v, u, 20, '攻击'), 20)
        self.assertIsNone(clauses.compile_clause(29231, 131, (2,)))
        self.assertIsNone(clauses.compile_clause(21197, 131, (1,)))

    def test_137_cost_is_current_hp_rounded_down_and_independent_of_boost(self):
        b, c = fixture(4344, 22663)
        u = c.user
        u.hp, u.cover, u.stages['atk'] = 501, 300, 5
        self.assertTrue(apply(b, c, 137))
        self.assertEqual((u.hp, u.cover, u.stages['atk'], u.stages['spe'], u.up), (251, 300, 6, 2, 2))
        u.stages.update(atk=0, spe=0)
        u.give('禁止强化', 1)
        self.assertTrue(apply(b, c, 137))
        self.assertEqual((u.hp, u.up), (126, 0))
        u.hp = 1
        self.assertFalse(apply(b, c, 137))
        self.assertEqual(u.hp, 1)

    def test_193_target_must_have_frostbite_not_freeze(self):
        b, c = fixture(3886, 13154)
        c.user.status['冻伤'] = c.target.status['冰封'] = 2
        c.multiplier = 1.5
        self.assertFalse(apply(b, c, 193))
        self.assertEqual(c.multiplier, 1.5)
        c.target.status['冻伤'] = 2
        self.assertTrue(apply(b, c, 193))
        self.assertEqual((c.multiplier, c.power), (3, 100))

    def test_404_both_heal_attempts_obey_their_own_restrictions(self):
        b, c = fixture(4861, 21699)
        u, v = c.user, c.target
        u.hp, v.hp = 1, 50
        self.assertTrue(apply(b, c, 404))
        self.assertEqual((u.hp, v.hp), (1200, 1200))
        self.assertFalse(apply(b, c, 404))
        u.hp = v.hp = 10
        u.give('禁疗', 1)
        v.give('受疗降低', 1, 50)
        self.assertTrue(apply(b, c, 404))
        self.assertEqual((u.hp, v.hp), (10, 610))

    def test_436_own_missing_hp_only_then_percentage_resistance_and_cover(self):
        for uid, sid, loss in ((3741, 14104, 40), (4586, 37003, 90)):
            with self.subTest(sid=sid):
                b, c = fixture(uid, sid)
                u, v = c.user, c.target
                v.hp, v.cover, v.resist['百分比'] = 500, 10, 50
                self.assertFalse(apply(b, c, 436))
                u.hp = 699
                self.assertTrue(apply(b, c, 436))
                self.assertEqual((u.hp, v.hp, v.cover), (699, 500-loss, 0))

    def test_458_only_first_and_only_attack_damage(self):
        b, c = fixture(4853, 38213, first=False)
        c.user.hp, c.raw, c.damage = 300, 500, 230
        self.assertFalse(apply(b, c, 458))
        c.first = True
        self.assertTrue(apply(b, c, 458))
        self.assertEqual(c.user.hp, 530)
        c.damage = 0
        self.assertFalse(apply(b, c, 458))
        self.assertEqual(c.user.hp, 530)

    def test_581_same_element_only_and_fixed_resistance(self):
        for foe, loss in ((4648, 450), (4515, 0), (2724, 0)):
            b, c = fixture(3740, 32667, foe, hp=2000, foe_hp=2000)
            c.target.resist['固定'] = 25
            self.assertIs(apply(b, c, 581), bool(loss))
            self.assertEqual(c.target.hp, 2000-loss)

    def test_814_uses_current_defenses_and_percentage_resistance_when_first(self):
        b, c = fixture(4808, 32455, hp=2000, foe_hp=2000)
        c.user.base.update({'def': 101, 'spd': 202})
        c.user.stages['def'] = 2
        c.target.resist['百分比'] = 25
        c.target.cover = 20
        c.first = False
        self.assertIs(apply(b, c, 814), False)
        self.assertEqual((c.target.hp, c.target.cover), (2000, 20))
        c.first = True
        self.assertIs(apply(b, c, 814), True)
        # (202+202)*40% = 161 before resistance, 120 before cover.
        self.assertEqual((c.target.hp, c.target.cover), (1900, 0))

    def test_874_strict_attack_threshold_starts_on_opponent_action(self):
        for uid, sid, threshold in ((4808, 26331, 300), (4599, 37086, 350)):
            for acted in (False, True):
                b, c = fixture(uid, sid, first=not acted, hp=1201)
                u, v = c.user, c.target
                v.acted = acted
                self.assertTrue(apply(b, c, 874))
                self.assertEqual(u.value('免小伤'), 0 if acted else threshold)
                u.turn += int(acted)
                self.assertEqual(b.damage(v, u, threshold-1, '攻击'), 0)
                self.assertEqual(b.damage(v, u, threshold, '攻击'), threshold)
                self.assertEqual(b.damage(v, u, 10, '固定'), 10)
                u.turn += 2
                self.assertEqual(u.value('免小伤'), threshold)
                u.turn += 1
                self.assertFalse(u.value('免小伤'))

    def test_1131_exact_random_ranges_and_fixed_resistance(self):
        for stage, bounds in ((-1, (100, 300)), (0, (100, 300)), (1, (200, 400))):
            b, c = fixture(4125, 34592, hp=1201)
            c.user.stages['acc'] = stage
            c.target.resist['固定'] = 25
            with patch.object(b.rng, 'randint', return_value=bounds[1]) as draw:
                self.assertTrue(apply(b, c, 1131))
                draw.assert_called_once_with(*bounds)
            self.assertEqual(1200-c.target.hp, bounds[1]*3//4)

    def test_1281_consumes_only_shield_and_distinguishes_exactly_300(self):
        for shield in (0, 299, 300, 301):
            b, c = fixture(3516, 31529, hp=1201)
            u, v = c.user, c.target
            u.hp, u.shield, u.cover = 1150, shield, 20
            self.assertIs(apply(b, c, 1281), shield > 0)
            self.assertEqual((u.shield, u.cover), (0, 20))
            self.assertEqual(u.hp, 1201 if shield == 299 else 1150)
            self.assertEqual(1200-v.hp, shield + (400 if shield in (299, 301) else 0))
            events = [e['kind'] for e in b.ledger.report(b)['events']]
            self.assertEqual(events, {0: [], 299: ['固定', '恢复', '百分比'],
                                      300: ['固定'], 301: ['固定', '百分比']}[shield])

    def test_1574_uses_current_physical_attack_and_speed_and_caps_at_forty(self):
        for uses, loss in ((1, 30), (2, 75), (3, 121), (9, 121)):
            b, c = fixture(4644, 37356, foe=4586, hp=1202, foe_hp=1503)
            c.user.base.update(atk=101, spa=900, spe=101)
            c.user.stages['atk'] = 2
            c.user.uses[c.id] = uses
            self.assertIs(clauses.hit(b, c, 1574, (10, 15, 40)), True)
            self.assertEqual(c.target.maxhp-c.target.hp, loss)
            c.target.give('免百分比', 1)
            self.assertIs(clauses.hit(b, c, 1574, (10, 15, 40)), False)
            self.assertEqual(c.user.uses[c.id], uses)

    def test_1632_strict_pp_threshold_includes_fifth_and_two_distinct_drains(self):
        for pp, loss in ((2, 100), (1, 300), (0, 300)):
            b, c = fixture(3954, 36669, foe=4586, hp=1202, foe_hp=1503)
            u, v = c.user, c.target
            u.hp, v.pp[37005] = 100, pp
            v.charges['粉减半'] = 1
            self.assertIs(clauses.hit(b, c, 1632, (200, 2, 200)), True)
            self.assertEqual((u.hp-100, v.maxhp-v.hp), (loss, loss))
            events = b.ledger.report(b)['events']
            self.assertEqual([e['kind'] for e in events], ['固定', '恢复'] * (1 + (pp < 2)))
        b, c = fixture(3954, 36669, foe=4586, hp=1202, foe_hp=1503)
        c.target.give('免固定', 1)
        self.assertIs(clauses.hit(b, c, 1632, (200, 2, 200)), False)

    def test_1701_probability_doubles_only_when_last_and_scales_damage_once(self):
        for first, roll, success in ((True, .499, True), (True, .5, False), (False, .99, True)):
            b, c = fixture(4586, 37000, first=first, foe=4586, hp=1202, foe_hp=1503)
            c.multiplier, c.power = 1.5, 110
            with patch.object(b.rng, 'random', return_value=roll) as draw:
                self.assertIs(apply(b, c, 1701), success)
                self.assertEqual(draw.call_count, int(first))
            self.assertEqual((c.multiplier, c.power), (3 if success else 1.5, 110))

    def test_1925_uses_target_max_and_recovers_actual_percentage_loss(self):
        b, c = fixture(4586, 36995, foe=4586, hp=1202, foe_hp=1503)
        u, v = c.user, c.target
        u.hp, v.hp, v.cover = 100, 800, 25
        v.resist['百分比'] = 20
        self.assertIs(clauses.hit(b, c, 1925, (4,)), True)
        self.assertEqual((u.hp, v.hp), (375, 525))
        v.give('免百分比', 1)
        self.assertIs(clauses.hit(b, c, 1925, (4,)), False)
        self.assertEqual((u.hp, v.hp), (375, 525))


class StageChangesAndRemoval(unittest.TestCase):
    def test_186_only_roll_after_moving_second_and_use_param_2_stage_index(self):
        for uid, sid, stat in ((4288, 13118, 'def'), (4515, 14271, 'spe')):
            with self.subTest(sid=sid):
                b, c = fixture(uid, sid)
                with patch.object(b.rng, 'random', side_effect=[.5, .499]) as draw:
                    self.assertFalse(apply(b, c, 186))
                    draw.assert_not_called()
                    c.first = False
                    if sid == 13118:
                        self.assertFalse(apply(b, c, 186))
                    self.assertTrue(apply(b, c, 186))
                    self.assertEqual(draw.call_count, 2 if sid == 13118 else 0)
                self.assertEqual((c.user.stages[stat], c.user.up), (1, 1))

    def test_501_tests_attack_damage_strictly_below_threshold(self):
        for damage, blocked, expected in ((299, False, -2), (300, False, 0),
                                          (0, False, -2), (1, True, 0)):
            b, c = fixture(4765, 37916, hp=2000, foe_hp=2000)
            c.raw, c.damage = 450, damage
            if blocked:
                c.target.give('免弱化', 1)
            self.assertIs(apply(b, c, 501), bool(expected))
            self.assertEqual(c.target.stages['def'], expected)
            self.assertEqual(c.target.down, int(bool(expected)))

    def test_533_clears_both_signs_and_sides_respecting_separate_locks(self):
        b, c = fixture(4622, 34409, hp=2000, foe_hp=2000)
        u, v = c.user, c.target
        for p in (u, v):
            p.stages.update(atk=3, spe=-2)
        u.give('锁强化', 1)
        v.give('锁弱化', 1)
        self.assertIs(apply(b, c, 533), True)
        self.assertEqual((u.up, u.down, v.up, v.down), (1, 0, 0, 1))
        self.assertIs(apply(b, c, 533), False)
        u.turn += 1
        v.turn += 1
        self.assertIs(apply(b, c, 533), True)
        self.assertEqual((u.up, u.down, v.up, v.down), (0, 0, 0, 0))

    def test_622_one_probability_draw_for_all_six_stages(self):
        for roll, amount in ((.4999, 2), (.5, 1)):
            b, c = fixture(3940, 24731, hp=2000, foe_hp=2000)
            c.user.stages['spe'] = 5
            with patch.object(b.rng, 'random', return_value=roll) as draw:
                self.assertIs(apply(b, c, 622), True)
                draw.assert_called_once_with()
            self.assertEqual(tuple(c.user.stages.values()), (amount,)*4 + (6, amount))
        b, c = fixture(3940, 24731, hp=2000, foe_hp=2000)
        c.user.give('禁止强化', 1)
        self.assertIs(apply(b, c, 622), False)

    def test_646_checks_current_hp_and_applies_only_three_debuffs(self):
        for hp, immune, amount in ((1001, False, -2), (1000, False, 0),
                                   (999, False, 0), (1001, True, 0)):
            b, c = fixture(4706, 37640, hp=2000, foe_hp=2000)
            c.user.hp, c.target.hp = hp, 1000
            if immune:
                c.target.give('免弱化', 1)
            self.assertIs(apply(b, c, 646), bool(amount))
            self.assertEqual(tuple(c.target.stages.values()), (amount, 0)*3)

    def test_690_next_three_turns_require_cleared_boost_and_respect_purge(self):
        for uid, sid in ((13311, 23771), (4532, 28294), (4502, 28294)):
            for turn, acted, purge in ((1, False, False), (2, False, False), (4, True, False),
                                       (5, False, False), (2, False, True)):
                with self.subTest(uid=uid, turn=turn, acted=acted, purge=purge):
                    b, c = fixture(uid, sid)
                    u, v = c.user, c.target
                    self.assertIs(clauses.hit(b, c, 690, (3,)), True)
                    if purge:
                        self.assertTrue(b.purge(u))
                    u.turn = v.turn = turn
                    v.acted = acted
                    self.assertFalse(b.clear_stages(u))
                    self.assertNotIn('封属', v.effects)
                    u.stages['atk'] = 1
                    self.assertTrue(b.clear_stages(u))
                    active = not purge and 2 <= turn <= 4
                    self.assertEqual(v.value('封属'), int(active and not acted))
                    v.turn += 1
                    self.assertEqual(v.value('封属'), int(active and acted))

    def test_706_returns_all_removed_debuffs_doubled_and_capped(self):
        for locked, immune in ((False, False), (True, False), (False, True)):
            b, c = fixture(3237, 23837, hp=2000, foe_hp=2000)
            u, v = c.user, c.target
            u.stages.update(atk=-2, spe=-4, spd=3)
            if locked:
                u.give('锁弱化', 1)
            if immune:
                v.give('免弱化', 1)
            self.assertIs(apply(b, c, 706), not locked and not immune)
            self.assertEqual((u.up, u.down), (1, 2 if locked else 0))
            self.assertEqual((v.stages['atk'], v.stages['spe'], v.stages['spd']),
                             (0, 0, 0) if locked or immune else (-4, -6, 0))
            self.assertIs(apply(b, c, 706), False)

    def test_788_only_success_grants_one_round_and_delays_after_foe_acted(self):
        for boosted, locked, acted in ((False, False, False), (True, True, False),
                                       (True, False, False), (True, False, True)):
            b, c = fixture(3437, 30906, hp=2000, foe_hp=2000)
            u, v = c.user, c.target
            v.stages['atk'], v.acted = int(boosted), acted
            if locked:
                v.give('锁强化', 1)
            success = boosted and not locked
            self.assertIs(apply(b, c, 788), success)
            self.assertEqual(v.up, int(locked))
            self.assertEqual(b.immune(u, '异常'), success and not acted)
            u.turn += int(acted)
            self.assertEqual(b.inflict(v, u, '冻伤'), not success)
            u.turn += 1
            self.assertFalse(b.immune(u, '异常'))

    def test_1237_both_sides_all_slots_and_independent_protections(self):
        b, c = fixture(5000, 31141, hp=1201)
        u, v = c.user, c.target
        for p in (u, v):
            p.stages.update(atk=2, acc=-1)
            p.give('免攻击', 3)
            p.charges['免异常'] = 1
        v.give('锁强化', 1)
        v.memory['琼华之庇'] = 1
        self.assertTrue(apply(b, c, 1237))
        self.assertEqual(set(u.pp.values()), {0})
        self.assertEqual(sum(v.pp.values()), 1)
        self.assertEqual((u.up, u.down, v.up, v.down), (0, 0, 1, 0))
        for p in (u, v):
            self.assertNotIn('免攻击', p.effects)
            self.assertEqual(p.charges['免异常'], 1)
        self.assertTrue(u.value('失先'))
        self.assertTrue(apply(b, c, 1237))
        self.assertFalse(apply(b, c, 1237))

    def test_1352_requires_actual_cleanse_and_includes_accuracy(self):
        for uid, down, locked in ((4468, True, False), (4866, False, False), (4866, True, True)):
            b, c = fixture(uid, 28209, hp=1201)
            u = c.user
            u.stages.update(atk=6, spe=-3 if down else 0)
            if locked:
                u.give('锁弱化', 1)
            self.assertIs(apply(b, c, 1352), down and not locked)
            self.assertEqual(u.stages['atk'], 6)
            self.assertEqual(u.stages['spe'], -3 if locked else int(down))
            self.assertEqual(u.stages['acc'], int(down and not locked))
            self.assertEqual(u.up, 6 if down and not locked else 1)

    def test_1468_then_501_executes_in_data_order_without_replacing_attack_damage(self):
        b, c = fixture(4765, 37916, foe=4586, hp=1202, foe_hp=1503)
        u, v = c.user, c.target
        for unit in (u, v):
            unit.stages.update(atk=-1, spe=2)
            unit.shield = 25
            unit.cover = 30
            unit.give('锁回合', 1)
        c.damage = 299
        with patch.object(b.rng, 'sample', return_value=[37005]) as sample:
            for eid, args in references()['skills'][str(c.id)]:
                self.assertIs(clauses.hit(b, c, eid, tuple(args)), True)
            sample.assert_called_once_with(list(v.pp), 1)
        self.assertEqual((u.shield, v.shield, u.cover, v.cover), (0, 0, 30, 0))
        self.assertEqual((u.up, u.down, v.up, v.down, v.stages['def']), (0, 0, 0, 1, -2))
        self.assertEqual((c.damage, v.maxhp-v.hp, v.pp[37005]), (299, 270, 0))
        self.assertEqual((u.value('锁回合'), v.value('锁回合')), (1, 1))
        report = b.ledger.report(b)
        self.assertEqual(report['rules'], [])
        self.assertEqual(report['pp'][0]['after_event'], 1)
        self.assertFalse(any(n['residual'] for n in report['net']))

    def test_1468_shield_alone_suffices_and_fixed_immunity_does_not_cancel_pp(self):
        b, c = fixture(4765, 37916, foe=4586, hp=1202, foe_hp=1503)
        u, v = c.user, c.target
        u.stages['spe'] = 1
        u.give('锁强化', 1)
        v.give('免固定', 1)
        before = b.rng.getstate()
        self.assertIs(clauses.hit(b, c, 1468, (300, 1)), False)
        self.assertEqual(b.rng.getstate(), before)
        v.shield = 1
        self.assertIs(clauses.hit(b, c, 1468, (300, 1)), True)
        self.assertEqual((v.hp, u.up, v.shield, list(v.pp.values()).count(0)), (1503, 1, 0, 1))


class StatusAndFallback(unittest.TestCase):
    def test_782_uses_include_this_cast_and_probability_caps_without_draw(self):
        for uses, roll, burns in ((1, .5, False), (2, .5, True), (5, .9, False),
                                  (6, .99, True), (8, .99, True)):
            b, c = fixture(3954, 33753, hp=2000, foe_hp=2000)
            c.user.uses[c.id] = uses
            with patch.object(b.rng, 'random', return_value=roll) as draw:
                self.assertIs(apply(b, c, 782), burns)
                self.assertEqual(draw.call_count, int(uses < 6))
            self.assertEqual('烧伤' in c.target.status, burns)
        b, c = fixture(3954, 33753, hp=2000, foe_hp=2000)
        c.user.uses[c.id] = 6
        c.target.give('免异常', 1)
        self.assertIs(apply(b, c, 782), False)
        self.assertFalse(c.target.status)

    def test_782_conversion_is_not_a_successful_burn(self):
        b, c = fixture(3954, 33753, hp=2000, foe_hp=2000)
        c.user.uses[c.id] = 6
        b.party[c.target.side]['星执'] = '烧伤'
        self.assertIs(apply(b, c, 782), False)
        self.assertEqual(set(c.target.status), {'星赐'})
        self.assertEqual(c.user.attempts, [('烧伤', 1)])

    def test_916_blind_or_full_heal_obeys_heal_block(self):
        for blocked, ban in ((False, False), (True, False), (True, True)):
            b, c = fixture(4853, 29232, hp=1201)
            c.user.hp = 52
            if ban:
                c.user.give('禁疗', 1)
            if blocked:
                c.target.give('免异常', 1)
            before = b.rng.getstate()
            self.assertIs(apply(b, c, 916), not ban)
            self.assertEqual('失明' in c.target.status, not blocked)
            self.assertEqual(c.user.hp, 1201 if blocked and not ban else 52)
            self.assertEqual(b.rng.getstate(), before)

    def test_1000_poison_failure_includes_conversion_and_cover(self):
        for mode in ('applied', 'converted', 'resisted'):
            b, c = fixture(4647, 37377, hp=1201)
            v = c.target
            if mode == 'converted':
                b.party[v.side]['星执'] = '中毒'
            if mode == 'resisted':
                v.resist['中毒'] = 100
            v.cover = 50
            self.assertTrue(apply(b, c, 1000))
            self.assertEqual('中毒' in v.status, mode == 'applied')
            self.assertEqual('星赐' in v.status, mode == 'converted')
            self.assertEqual(v.hp, 1200 if mode == 'applied' else 1050)
            self.assertEqual(c.user.attempts, [('中毒', 1)])

    def test_1201_first_only_including_probability_boundary_and_immunity(self):
        for first, immune, roll in ((False, False, .9), (True, True, .1),
                                    (True, False, .699), (True, False, .7)):
            b, c = fixture(4258, 35281, first=first, hp=1201)
            if immune:
                c.target.give('免异常', 1)
            with patch.object(b.rng, 'random', return_value=roll) as draw:
                self.assertIs(apply(b, c, 1201), first)
                self.assertEqual(draw.call_count, int(first))
            self.assertEqual('害怕' in c.target.status, first and not immune and roll < .7)
            self.assertFalse(c.user.value('先制'))
            c.user.turn += 1
            self.assertEqual(c.user.value('先制'), 2 if first and (immune or roll >= .7) else 0)
            c.user.turn += 1
            self.assertFalse(c.user.value('先制'))


class PriorityAndVerdict(unittest.TestCase):
    def test_610_priority_uses_enemy_against_user_and_is_pure(self):
        for foe, delta in ((4808, 1), (4515, 1), (5000, 0), (3740, 0)):
            b, c = fixture(5000, 24319, foe, hp=2000, foe_hp=2000)
            before = b.snapshot(), b.rng.getstate(), b.log[:]
            for _ in range(2):
                self.assertEqual(clauses.priority(b, c.user, c.id, 610, (1,)), delta)
            self.assertEqual((b.snapshot(), b.rng.getstate(), b.log), before)

    def test_838_pending_only_after_non_ko_and_only_one_turn(self):
        for ko, purge in ((False, False), (True, False), (False, True)):
            b, c = fixture(3532, 18197, hp=1201)
            args = skill_args(c.id, 838, 1)
            self.assertIs(clauses.verdict(b, c, 838, args, ko), not ko)
            self.assertEqual(c.target.hp, 1200)
            self.assertFalse(c.user.value('圣甲气魄'))
            if purge:
                self.assertTrue(b.purge(c.user))
            for turn in (2, 3):
                b.turn = turn
                b.start()
                b.end_phase()
                self.assertEqual(c.target.hp, 1200 if ko or purge else 1000)

    def test_1080_previous_move_only_without_mutating_streak_or_rng(self):
        b, c = fixture(4125, 34592, hp=1201)
        u = c.user
        for last in (0, c.id, next(sid for sid in u.skills if sid != c.id)):
            u.last_move, u.streak = last, 3 if last else 0
            before = (b.snapshot(), u.last_move, u.streak, b.rng.getstate())
            for _ in range(2):
                self.assertEqual(clauses.priority(b, u, c.id, 1080, ()), int(last == c.id))
            self.assertEqual((b.snapshot(), u.last_move, u.streak, b.rng.getstate()), before)

    def test_1549_only_next_turn_attack_skills_when_moving_last(self):
        b, c = fixture(4866, 35647, foe=4586, hp=1202, foe_hp=1503)
        u = c.user
        base = {mid: b.priority(0, mid) for mid in u.skills}
        self.assertIs(clauses.hit(b, c, 1549, (1,)), False)
        c.first = False
        self.assertIs(clauses.hit(b, c, 1549, (1,)), True)
        for turn in (1, 2, 3):
            u.turn = turn
            for mid, skill in u.skills.items():
                self.assertEqual(b.priority(0, mid)-base[mid], int(turn == 2 and skill.attack))

    def test_1607_uses_verdict_and_users_max_hp_even_after_target_revives(self):
        b, c = fixture(4126, 34598, foe=4586, hp=1202, foe_hp=1503)
        c.user.hp = 100
        self.assertIs(clauses.verdict(b, c, 1607, (3,), True), False)
        c.target.hp = 0
        self.assertIs(clauses.verdict(b, c, 1607, (3,), False), False)
        c.target.hp = 700
        c.target.cover = 30
        self.assertIs(clauses.verdict(b, c, 1607, (3,), False), True)
        self.assertEqual(c.target.hp, 330)
        self.assertEqual(b.ledger.report(b)['events'][-1]['kind'], '百分比')

    def test_2025_preview_is_pure_and_only_the_users_status_matters(self):
        b, c = fixture(3954, 36669, foe=4586, hp=1202, foe_hp=1503)
        c.target.status['中毒'] = 2
        for delta in (1, 0):
            before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
            for _ in range(2):
                self.assertEqual(clauses.priority(b, c.user, c.id, 2025, ()), delta)
            self.assertEqual((b.snapshot(), b.rng.getstate(), b.ledger.report(b)), before)
            c.user.status['冻伤'] = 2
