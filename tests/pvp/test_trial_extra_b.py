"""B signatures and callback contracts, without changing the trial compiler."""
import unittest
from unittest.mock import patch

from tests.pvp.clause_fixture import clause_battle
from pvp import Battle
from pvp import trial_effects, trial_extra_b as extra
from pvp.catalog import DEFAULT, loadout, skill
from pvp.state import Cast
from pvp.terms import references, trial_table, trigger_tag


def cast(uid, sid, *, version=5):
    ids = [m.id for m in loadout(uid, experimental=True)]
    if sid not in ids:
        ids[4 if skill(uid, sid, experimental=True).fifth else 0] = sid
    owner = dict(uid=uid, panel={'hp': 1500}, moves=ids)
    foe = dict(uid=2724, panel={'hp': 1500})
    b = clause_battle([owner], [foe], seed=8, experimental=True, audit=True, rules_version=version)
    u = b.front(0)
    return b, Cast(u, b.front(1), u.skills[sid], True, power=u.skills[sid].power)


class TrialExtraBContract(unittest.TestCase):
    def test_1504_curse_reads_seed_presence_including_level_zero(self):
        for level, roll, expected in ((None, .399, True), (None, .4, False),
                                      (0, .799, True), (5, .8, False)):
            with self.subTest(level=level, roll=roll):
                b, c = cast(3941, 33697)
                c.user.memory['黑暗之种'] = 5
                c.target.memory['晦暗之因'] = 1
                if level is not None:
                    c.target.memory['黑暗之种'] = level
                with patch.object(b.rng, 'random', return_value=roll) as draw:
                    self.assertIs(extra.hit(b, c, 1504, ()), expected)
                draw.assert_called_once_with()
                self.assertEqual('诅咒' in c.target.status, expected)
                self.assertEqual(c.target.memory.get('黑暗之种'), level)

    def test_status_replaced_by_star_is_not_a_successful_infliction(self):
        for uid, sid, eid in ((3941, 33697, 1504), (3389, 13604, 20), (3954, 26948, 155), (3237, 16963, 181),
                              (4706, 37646, 640), (3532, 24507, 786), (4444, 24700, 771)):
            with self.subTest(eid=eid):
                b, c = cast(uid, sid)
                u, v = c.user, c.target
                recipient = u if eid in (20, 155) else v
                b.party[recipient.side]['星执者'] = 1
                args = tuple(dict(references()['skills'][str(sid)])[eid])
                with patch.object(b.rng, 'random', return_value=0):
                    if eid == 771:
                        self.assertTrue(extra.hit(b, c, eid, args))
                        b.turn = u.turn = v.turn = 2
                        follow = Cast(u, v, u.skills[38383], True)
                        result = extra.used(b, u, v, sid, eid, args, follow)
                    else:
                        result = extra.hit(b, c, eid, args)
                self.assertEqual(set(recipient.status), {'星赐'})
                self.assertFalse(result)

    def test_whitelist_uses_real_trial_slots_and_never_backports(self):
        moves = {sid for uid, pet in trial_table()['pets'].items() if int(uid) not in DEFAULT
                 for sid, *_ in pet['moves']}
        for eid, (tag, phase, sources) in extra._CLAUSES.items():
            self.assertEqual(tag, extra.TAGS[eid])
            self.assertEqual(tag, trigger_tag(eid))
            phases = (phase,) if isinstance(phase, str) else phase
            self.assertTrue(phases and len(phases) == len(set(phases)))
            if tag == 'iconHit':
                self.assertTrue(set(phases) & {'hit', 'prepare', 'verdict'})
            for name in phases:
                self.assertTrue(callable(getattr(extra, name)))
            for sid, args in sources.items():
                with self.subTest(eid=eid, sid=sid):
                    self.assertIn(sid, moves)
                    index = references()['skills'][str(sid)].index([eid, list(args)])
                    for version in range(1, 5):
                        self.assertFalse(trial_effects.covered(sid, rules_version=version)[index])
                    self.assertEqual(extra.compile_clause(sid, eid, args), phase)
                    complete = set(phases) <= trial_effects.EXTRA_EVENTS | {'hit', 'prepare', 'priority', 'verdict'}
                    self.assertEqual(trial_effects.covered(sid, rules_version=5)[index], complete)
                    self.assertIsNone(extra.compile_clause(-sid, eid, args))
                    self.assertIsNone(extra.compile_clause(sid, eid, args+(0,)))
                    self.assertIsNone(extra.compile_clause(sid, eid, list(args)))
                    if args:
                        self.assertIsNone(extra.compile_clause(sid, eid, (float(args[0]), *args[1:])))
                        self.assertIsNone(extra.compile_clause(sid, eid, (args[0]+1, *args[1:])))

    def test_no_cross_binding_or_coercion_and_no_partial_claims(self):
        for row in ((35810.0, 983, (1,)), (35810, 983.0, (1,)), (35810, 983, (True,)),
                    (35810, 983, None), (35810, [], (1,)), (35810, 1174, ()),
                    (33460, 831, (20,)), (38147, 831, (30,)),
                    (14486, 500, (50,)), (37118, 1538, (0,)), (16961, 714, (3,)),
                    (28739, 1028, (3, -2, 0, -2, 0, -2, -2, 2)),
                    (28881, 1911, (350,)), (38102, 1911, (240,)), (29268, 2415, ())):
            with self.subTest(row=row):
                self.assertIsNone(extra.compile_clause(*row))

    def test_only_compile_use_time_checks_with_the_required_hp_snapshot(self):
        # An on-use reaction may lower HP before hit.
        for eid, sid in ((1652, 37002), (1672, 28724), (1672, 34897),
                         (1672, 37642), (1762, 28935)):
            args = tuple(dict(references()['skills'][str(sid)])[eid])
            phase = 'prepare' if eid == 1652 else 'hit'
            ready = 'user_hp_at_use' in Cast.__dataclass_fields__
            self.assertEqual(extra.compile_clause(sid, eid, args), phase if ready else None)
            index = references()['skills'][str(sid)].index([eid, list(args)])
            self.assertEqual(trial_effects.covered(sid, rules_version=5)[index], ready)

    def test_rejects_standard_owner_or_unequipped_trial_move(self):
        move = skill(4921, 35392, experimental=True)
        for uid, trial in ((4422, False), (4422, True), (4921, True)):
            b = Battle([uid], [4422], experimental=trial, rules_version=5)
            c = Cast(b.front(0), b.front(1), move, True)
            self.assertNotIn(c.id, c.user.skills)
            before = b.snapshot(), b.rng.getstate()
            self.assertFalse(extra.hit(b, c, 1148, (150, 250)))
            self.assertEqual(before, (b.snapshot(), b.rng.getstate()))

    def test_wrong_target_entry_cannot_arm_or_consume_an_old_cast(self):
        for uid, sid, eid in ((3941, 33697, 1504), (13311, 16688, 609)):
            b, c = cast(uid, sid)
            c.target.status['疲惫'] = 2
            c.target_entry -= 1
            before = b.snapshot(), b.rng.getstate(), c.power
            args = tuple(dict(references()['skills'][str(sid)])[eid])
            phase = extra.prepare if eid == 609 else extra.hit
            self.assertFalse(phase(b, c, eid, args))
            self.assertEqual(before, (b.snapshot(), b.rng.getstate(), c.power))

    def test_ineligible_hits_do_not_roll_or_heal(self):
        for version in range(1, 6):
            b, c = cast(4921, 35392, version=version)
            c.user.hp = 600
            state = b.rng.getstate()
            for flag in ('invalid', 'missed', 'hit_muted'):
                setattr(c, flag, version == 5)
                self.assertIs(extra.hit(b, c, 1148, (150, 250)), False)
                setattr(c, flag, False)
            self.assertFalse(extra.hit(b, c, 1148, (150, 251)))
            self.assertEqual((c.user.hp, c.target.hp, b.rng.getstate()), (600, 1500, state))
        c.hit_muted = c.bypass = True
        self.assertTrue(extra.hit(b, c, 1148, (150, 250)))
        self.assertEqual(c.user.hp + c.target.hp, 2100)

    def test_prepare_uses_attack_gate_and_only_its_own_phase(self):
        b, c = cast(4358, 35810)
        self.assertFalse(extra.prepare(b, c, 983, (1,)))
        self.assertFalse(extra.hit(b, c, 983, (1,)))
        self.assertFalse(c.user.up)
        b, c = cast(13311, 16688)
        c.target.status['疲惫'] = 2
        for flag in ('missed', 'invalid'):
            setattr(c, flag, True)
            self.assertFalse(extra.prepare(b, c, 609, (7,)))
            setattr(c, flag, False)
        c.hit_muted = True
        self.assertFalse(extra.prepare(b, c, 609, (7,)))
        self.assertEqual(c.power, 150)
        c.bypass = True
        self.assertTrue(extra.prepare(b, c, 609, (7,)))
        self.assertEqual(c.power, 300)


class TrialExtraBEffects(unittest.TestCase):
    def test_983_uses_final_verdict_and_six_real_stages(self):
        b, c = cast(4358, 35810)
        self.assertFalse(extra.verdict(b, c, 983, (1,), True))
        c.hit_muted = True
        self.assertFalse(extra.verdict(b, c, 983, (1,), False))
        self.assertEqual(c.user.up, 0)
        c.hit_muted = False
        c.user.stages.update(spe=6, acc=-1)
        self.assertTrue(extra.verdict(b, c, 983, (1,), False))
        self.assertEqual(c.user.stages, {'atk': 1, 'def': 1, 'spa': 1, 'spd': 1, 'spe': 6, 'acc': 0})
        c.user.stages.update(dict.fromkeys(c.user.stages, 6))
        self.assertFalse(extra.verdict(b, c, 983, (1,), False))

    def test_1072_streak_not_total_uses_and_percent_not_fixed(self):
        b, c = cast(4600, 37120)
        u, v = c.user, c.target
        u.hp, u.uses[c.id] = 999, 12
        v.give('免固定', 2)
        for streak, amount in ((1, 199), (2, 249), (7, 499), (100, 499), (1, 199)):
            u.streak = streak
            v.hp = v.maxhp
            self.assertTrue(extra.hit(b, c, 1072, (20, 5, 50)))
            self.assertEqual(v.maxhp-v.hp, amount)
        v.give('免百分比', 1)
        self.assertFalse(extra.hit(b, c, 1072, (20, 5, 50)))

    def test_1148_and_1694_roll_once_in_the_selected_range_and_use_actual_loss(self):
        for uid, sid, eid, args, up, bounds in (
                (4921, 35392, 1148, (150, 250), 1, (150, 250)),
                (4219, 35072, 1694, (200, 300, 300, 400), 0, (200, 300)),
                (4219, 35072, 1694, (200, 300, 300, 400), 1, (300, 400))):
            for roll in bounds:
                b, c = cast(uid, sid)
                u, v = c.user, c.target
                u.hp, v.cover, u.stages['spe'] = 400, 30, up
                with patch.object(b.rng, 'randint', return_value=roll) as draw:
                    self.assertIs(extra.hit(b, c, eid, args), True)
                    draw.assert_called_once_with(*bounds)
                self.assertEqual((u.hp, v.hp), (400+roll-30, 1500-roll+30))
                v.give('免固定', 1)
                self.assertFalse(extra.hit(b, c, eid, args))

    def test_35072_slot_two_reversal_selects_slot_three_drain_range(self):
        b, c = cast(4219, 35072)
        c.user.stages['spe'] = -1
        with patch.object(b.rng, 'randint', return_value=375) as draw:
            trial_effects.hit(b, c)
            # Before registration the native compiler only runs 1221.
            if not trial_effects.covered(c.id, rules_version=5)[2]:
                extra.hit(b, c, 1694, (200, 300, 300, 400))
            draw.assert_called_once_with(300, 400)
        self.assertEqual((c.user.stages['spe'], c.target.hp), (1, 1125))

    def test_1174_is_a_pure_bonus_independent_of_target(self):
        b, c = cast(4358, 35811)
        u, v = c.user, c.target
        u.stages['spe'], v.stages['spe'] = -1, 1
        self.assertEqual(extra.priority(b, u, c.id, 1174, ()), 0)
        u.stages['acc'] = 1
        before = b.snapshot(), b.rng.getstate(), b.log[:]
        for _ in range(2):
            self.assertEqual(extra.priority(b, u, c.id, 1174, ()), 2)
        self.assertEqual(before, (b.snapshot(), b.rng.getstate(), b.log))

    def test_2022_only_burnout_mutes_status_hits_for_two_actions(self):
        for acted in (False, True):
            b, c = cast(4853, 38207)
            v = c.target
            v.acted = acted
            v.status['烧伤'] = v.turn+2
            self.assertFalse(extra.hit(b, c, 2022, (22, 2)))
            v.status['焚烬'] = v.turn+2
            self.assertTrue(extra.hit(b, c, 2022, (22, 2)))
            self.assertEqual(v.value('属性命中失效'), int(not acted))
            self.assertFalse(v.value('封属'))
            v.turn += int(acted)+1
            self.assertEqual(v.value('属性命中失效'), 1)
            v.turn += 1
            self.assertFalse(v.value('属性命中失效'))

    def test_2171_real_negative_levels_with_1874_and_opponent_boosts(self):
        b, c = cast(4633, 37302)
        u, v = c.user, c.target
        self.assertTrue(trial_effects.has(c.id, 1874, rules_version=5))
        self.assertFalse(extra.hit(b, c, 2171, (66,)))
        u.hp = 100
        u.stages.update(atk=-2, acc=-1, spe=3)
        v.stages.update(atk=2, spe=1)
        self.assertTrue(extra.hit(b, c, 2171, (66,)))
        self.assertEqual((u.hp, v.hp), (496, 1104))
        v.stages.update(atk=0, spe=0)
        self.assertTrue(extra.hit(b, c, 2171, (66,)))
        self.assertEqual((u.hp, v.hp, u.stages['atk']), (694, 906, -2))
