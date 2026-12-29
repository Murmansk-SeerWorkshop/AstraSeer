"""Real trial loadouts for the A clauses. The shared dispatcher owns rule logs."""
from collections import Counter
import unittest
from unittest.mock import patch

from tests.pvp.clause_fixture import clause_battle
from pvp import trial_extra_a as extra
from pvp.catalog import DEFAULT, loadout, skill
from pvp.state import Cast
from pvp.terms import references, skill_args, trial_table, trigger_tag


def fixture(uid, sid, enemy=4732, bench=(), *, version=5, audit=True):
    moves = [s.id for s in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[4 if skill(uid, sid, experimental=True).fifth else 0] = sid
    owner = dict(uid=uid, moves=moves, panel={'hp': 1200})
    b = clause_battle([owner, *bench], [dict(uid=enemy, panel={'hp': 3000})],
               experimental=True, audit=audit, rules_version=version)
    u = b.front(0)
    return b, Cast(u, b.front(1), u.skills[sid], True, power=u.skills[sid].power)


def hit(b, c, eid, size):
    return extra.hit(b, c, eid, skill_args(c.id, eid, size))


class ClauseContract(unittest.TestCase):
    def test_only_known_signatures_and_tags_in_trial_learnsets(self):
        moves = {sid for uid, pet in trial_table(ranked_only=True)['pets'].items() if int(uid) not in DEFAULT
                 for sid, *_ in pet['moves']}
        stages = Counter()
        bindings = set()
        for key, rows in references()['skills'].items():
            sid = int(key)
            for eid, values in rows:
                args = tuple(values)
                stage = extra.compile_clause(sid, eid, args)
                if sid not in moves or eid not in extra.TAGS:
                    self.assertIsNone(stage, (sid, eid))
                    continue
                self.assertEqual(extra.TAGS[eid], trigger_tag(eid))
                phases = (stage,) if isinstance(stage, str) else stage
                self.assertTrue(phases and len(set(phases)) == len(phases), (sid, eid))
                for name in phases:
                    self.assertTrue(callable(getattr(extra, name)))
                    self.assertTrue(callable(getattr(extra._HANDLERS[sid, eid], name)))
                self.assertIsNone(extra.compile_clause(sid, eid, args + (0,)))
                self.assertIsNone(extra.compile_clause(-1, eid, args))
                self.assertIsNone(extra.compile_clause(sid, eid, values))
                if values:
                    self.assertIsNone(extra.compile_clause(sid, eid, (float(args[0]), *args[1:])))
                bindings.add((sid, eid))
                stages.update(phases)
        self.assertEqual(stages, dict(hit=70, prepare=4, priority=2, verdict=4, start=2,
                                     before_guard=2, incoming_damage=1, opponent_use=3, on_attack=1,
                                     used=2, after_turn=1, leave=2, damage_bonus=1))
        self.assertEqual({eid for _, eid in bindings}, set(extra.TAGS))
        self.assertEqual((len(bindings), len(extra.TAGS), len({sid for sid, _ in bindings})),
                         (80, 62, 77))

    def test_malformed_values_wrong_skill_or_swapped_variants_do_not_compile(self):
        for sid, eid, args in ((37201, 1419, (True, 2)), (37201., 1419, (1, 2)),
                               (37201, 1419., (1, 2)), (37201, 1419, None),
                               (37378, 6, (4,)), (10038, 6, (2,)), (29196, 2371, (100, 37, 1)),
                               (28091, 1419, (1, 2)), (38104, 525, (2, 100)),
                               (37740, 62, (7,)), (35914, 1812, (1,)),
                               (35072, 1204, (1,)), (38209, 1690, (1,))):
            self.assertIsNone(extra.compile_clause(sid, eid, args), (sid, eid, args))

    def test_legacy_rules_and_standard_owner_even_in_trial_battles_are_untouched(self):
        for version in range(1, 5):
            b, c = fixture(13311, 23800, version=version)
            before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
            self.assertFalse(extra.hit(b, c, 198, (2, 2)))
            self.assertFalse(extra.hit(b, c, 432, (2,)))
            self.assertEqual((b.snapshot(), b.rng.getstate(), b.ledger.report(b)), before)
            b, c = fixture(4861, 38235, version=version)
            c.user.streak = 3
            self.assertFalse(extra.prepare(b, c, 1443, (100, 400)))
            self.assertEqual(c.power, c.move.power)
            b, c = fixture(4800, 38099, version=version)
            c.user.hp = 1
            self.assertEqual(extra.priority(b, c.user, c.id, 1193, (2, 2)), 0)
            b, c = fixture(4532, 36570, version=version)
            c.user.hp = 1
            self.assertFalse(extra.verdict(b, c, 579, (3,), False))
            self.assertEqual(c.user.hp, 1)
        # 23800 is also learned by 3311, whose kit owns the standard effect.
        b, c = fixture(3311, 23800)
        self.assertFalse(extra.hit(b, c, 198, (2, 2)))
        self.assertFalse(extra.hit(b, c, 432, (2,)))
        self.assertFalse(c.target.down)

    def test_muted_missed_invalid_and_wrong_phase_are_side_effect_free(self):
        for flag in ('hit_muted', 'missed', 'invalid'):
            b, c = fixture(3378, 30789)
            setattr(c, flag, True)
            before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
            self.assertFalse(extra.hit(b, c, 904, (1, 500, 3)))
            self.assertEqual((b.snapshot(), b.rng.getstate(), b.ledger.report(b)), before)
            b, c = fixture(3491, 14770)
            setattr(c, flag, True)
            self.assertFalse(extra.prepare(b, c, 135, (150,)))
            self.assertEqual(c.floor, 0)
            b, c = fixture(4532, 36570)
            c.user.hp = 1
            setattr(c, flag, True)
            self.assertFalse(extra.verdict(b, c, 579, (3,), False))
            self.assertFalse(extra.hit(b, c, 579, (3,)))
            self.assertEqual(c.user.hp, 1)
        b, c = fixture(3986, 33888)
        self.assertFalse(extra.hit(b, c, 1528, (51,)))
        self.assertFalse(extra.prepare(b, c, 1528, (50,)))
        c.hit_muted = c.bypass = True
        self.assertTrue(extra.hit(b, c, 1528, (50,)))
        self.assertEqual(c.target.hp, c.target.maxhp - 50)


class HighTrialClauses(unittest.TestCase):
    def test_1419_clears_both_even_when_first_suffices_and_rewards_once(self):
        for owner, sid in ((4618, 37201), (4644, 37356)):
            for mine, theirs, locked in ((0, 0, False), (1, 0, False), (0, 2, False),
                                         (1, 2, False), (0, 2, True), (1, 2, True)):
                with self.subTest(sid=sid, mine=mine, theirs=theirs, locked=locked):
                    b, c = fixture(owner, sid)
                    u, v = c.user, c.target
                    u.stages.update(atk=mine, spe=-1)
                    v.stages.update(spa=theirs, acc=-2)
                    if locked:
                        v.give('锁强化', 1)
                    ok = bool(mine or (theirs and not locked))
                    before = b.rng.getstate()
                    self.assertIs(hit(b, c, 1419, 2), ok)
                    self.assertEqual((u.up, v.up, u.down, v.down), (0, int(locked), 1, 1))
                    self.assertEqual((u.charges['免异常'], list(v.pp.values()).count(0)),
                                     (int(ok), 2 if ok else 0))
                    self.assertEqual(before == b.rng.getstate(), not ok)
                    self.assertEqual(b.inflict(v, u, '烧伤'), not ok)
                    self.assertTrue(b.inflict(v, u, '冻伤'))

    def test_1443_power_uses_streak_including_current_cast_and_caps_increase(self):
        for uid, sid, args, expected in ((4186, 34899, (25, 100), (85, 106, 127, 170, 170)),
                                         (4861, 38235, (100, 400), (100, 200, 300, 500, 500))):
            for n, power in zip((1, 2, 3, 5, 6), expected):
                b, c = fixture(uid, sid)
                c.user.streak, c.user.uses[sid] = n, 9
                self.assertIs(extra.prepare(b, c, 1443, args), n > 1)
                self.assertEqual((c.power, c.multiplier), (power, 1))

    def test_1489_requires_counter_then_distinguishes_resist_conversion_and_success(self):
        for uid in (4532, 4502):
            b, c = fixture(uid, 36569, 3541)
            old = b.rng.getstate()
            self.assertFalse(hit(b, c, 1489, 4))
            self.assertEqual((c.user.attempts, c.user.value('闪避攻击'), b.rng.getstate()), ([], 0, old))
        for roll, lands in ((.499, True), (.5, False)):
            b, c = fixture(4502, 36569, 3886)
            with patch.object(b.rng, 'random', return_value=roll) as draw:
                self.assertTrue(hit(b, c, 1489, 4))
                draw.assert_called_once_with()
            self.assertEqual('疲惫' in c.target.status, lands)
            self.assertEqual(c.user.value('闪避攻击'), int(not lands))
        for converted in (False, True):
            b, c = fixture(4532, 36746, 3886)
            v = c.target
            v.acted = True
            if converted:
                b.party[v.side]['星执'] = '疲惫'
            else:
                v.resist['疲惫'] = 100
            self.assertTrue(hit(b, c, 1489, 4))
            self.assertEqual('星赐' in v.status, converted)
            self.assertNotIn('疲惫', v.status)
            self.assertEqual(c.user.value('闪避攻击'), 0)
            c.user.turn += 2
            self.assertEqual(c.user.value('闪避攻击'), 1)
            c.user.turn += 1
            self.assertEqual(c.user.value('闪避攻击'), 0)

    def test_1528_true_damage_ignores_cover_and_resistance_but_not_global_block(self):
        for blocked in (False, True):
            b, c = fixture(3986, 33888)
            v = c.target
            v.resist.update(固定=100, 百分比=100)
            v.cover = v.shield = 100
            if blocked:
                b.party[0]['圣语空心'] = b.turn
            self.assertIs(hit(b, c, 1528, 1), not blocked)
            self.assertEqual((v.hp, v.shield, v.cover), (3000 if blocked else 2950, 100, 100))

    def test_1553_strict_half_hp_credits_actual_hit_then_uses_percentage_cover(self):
        for hp, loss, extra_loss in ((600, 201, 0), (601, 0, 0), (601, 203, 25)):
            b, c = fixture(4618, 37200)
            c.user.hp, c.damage, c.raw = hp, loss, 700
            c.target.resist['百分比'], c.target.cover = 50, 5
            self.assertIs(hit(b, c, 1553, 2), bool(extra_loss))
            self.assertEqual(c.target.hp, 3000-extra_loss)
            self.assertEqual(c.target.cover, 0 if extra_loss else 5)

    def test_1589_random_slots_require_status_and_only_clear_three(self):
        for audit in (False, True):
            b, c = fixture(4633, 37301, audit=audit)
            state = b.rng.getstate()
            self.assertFalse(hit(b, c, 1589, 1))
            self.assertEqual(b.rng.getstate(), state)
            c.target.status['中毒'] = 3
            self.assertTrue(hit(b, c, 1589, 1))
            self.assertEqual(list(c.target.pp.values()).count(0), 3)

    def test_1621_full_hp_doubles_loss_including_fifth_and_clamps_at_zero(self):
        for full in (False, True):
            b, c = fixture(4125, 34590, 3541)
            c.user.hp -= int(not full)
            c.target.pp[31661] = 1
            before = dict(c.target.pp)
            state = b.rng.getstate()
            self.assertTrue(hit(b, c, 1621, 2))
            self.assertEqual(c.target.pp, {sid: max(0, n-1-int(full)) for sid, n in before.items()})
            self.assertEqual(b.rng.getstate(), state)

    def test_1670_single_roll_counter_bonus_and_purge_only_on_failed_fatigue(self):
        for foe, chance in ((3886, .5), (4586, .8)):
            for roll, immune, locked in ((chance-.001, False, False), (chance, False, False),
                                         (0, True, False), (0, True, True)):
                b, c = fixture(4186, 34900, foe)
                v = c.target
                v.give('先制', 2)
                if immune:
                    v.give('免异常', 2)
                if locked:
                    v.give('锁回合', 2)
                with patch.object(b.rng, 'random', return_value=roll) as draw:
                    self.assertIs(hit(b, c, 1670, 3), not locked)
                    draw.assert_called_once_with()
                landed = roll < chance and not immune
                self.assertEqual('疲惫' in v.status, landed)
                self.assertEqual(bool(v.value('先制')), landed or locked)

    def test_1980_reflects_only_below_threshold_with_action_aware_duration(self):
        for damage, acted in ((280, False), (279, False), (0, True)):
            b, c = fixture(3507, 36574)
            u, v = c.user, c.target
            c.damage, v.acted = damage, acted
            active = damage < 280
            self.assertIs(hit(b, c, 1980, 2), active)
            self.assertEqual(bool(u.value('弹控')), active and not acted)
            u.turn += int(acted)+1
            self.assertIs(b.inflict(v, u, '烧伤'), not active)
            self.assertEqual('烧伤' in v.status, active)
            u.turn += 1
            self.assertFalse(u.value('弹控'))

    def test_2055_purges_only_when_opponent_counters_the_user(self):
        for foe, locked, removed in ((3886, False, False), (4586, True, False), (4586, False, True)):
            b, c = fixture(3724, 36744, foe)
            c.target.give('先制', 1)
            if locked:
                c.target.give('锁回合', 1)
            self.assertIs(hit(b, c, 2055, 0), removed)
            self.assertEqual(bool(c.target.value('先制')), not removed)

    def test_2272_ordinary_bonus_adds_once_excludes_vanished_and_counts_live_reserve(self):
        for bench, hp, vanished, active in (((), 0, False, False), ((3886,), 0, False, False),
                                            ((3886,), 1, True, False), ((4950,), 0, False, True),
                                            ((3886, 4586), 1, False, True)):
            b, c = fixture(4706, 37835, bench=bench)
            if bench:
                p = b.teams[0][1]
                p.hp, p.memory['消逝'] = hp, int(vanished)
            c.user.give('增伤', 2, .25)
            self.assertIs(extra.prepare(b, c, 2272, (50,)), active)
            self.assertEqual(c.user.temp['增伤'], 0)
            other = Cast(c.user, c.target, c.move, True)
            for attack, expected in ((other, 0), (c, .5 if active else 0)):
                before = b.snapshot(), b.rng.getstate(), vars(attack).copy()
                for _ in range(2):
                    self.assertEqual(extra.damage_bonus(b, c.user, c.target, c.id, 2272,
                                                        (50,), attack), expected)
                self.assertEqual((b.snapshot(), b.rng.getstate(), vars(attack)), before)
            b.strike(c)
            self.assertEqual(c.multiplier, 1.75 if active else 1.25)
            b.strike(other)
            self.assertEqual(other.multiplier, 1.25)
            c.user.reset_turn()
            self.assertEqual(c.user.temp['增伤'], 0)

    def test_2371_self_infliction_must_succeed_before_single_whole_attack_immunity(self):
        for uid, sid, name in ((4840, 29196, '睡眠'), (4853, 38213, '砥砺')):
            b, c = fixture(uid, sid, 3541)
            u, v = c.user, c.target
            self.assertTrue(hit(b, c, 2371, 3))
            self.assertIn(name, u.status)
            self.assertNotIn(name, v.status)
            self.assertTrue(b.execute(v, 31663, False).invalid)
            self.assertEqual(u.charges['免攻'], 0)
            self.assertFalse(hit(b, c, 2371, 3))
            self.assertFalse(b.execute(v, 31663, False).invalid)
            self.assertNotIn('睡眠', u.status)
        b, c = fixture(4840, 29196)
        b.party[0]['星执'] = '睡眠'
        self.assertFalse(hit(b, c, 2371, 3))
        self.assertIn('星赐', c.user.status)
        self.assertFalse(c.user.charges['免攻'])

    def test_2371_sleep_covers_next_action_and_dili_uses_existing_true_damage_response(self):
        b, c = fixture(4840, 29196)
        self.assertTrue(hit(b, c, 2371, 3))
        b.end_phase()
        b._finish_turn()
        self.assertIn('睡眠', c.user.status)
        self.assertIsNone(b.execute(c.user, c.id, True))
        b.end_phase()
        b._finish_turn()
        self.assertNotIn('睡眠', c.user.status)

        b, c = fixture(4853, 38213)
        self.assertTrue(hit(b, c, 2371, 3))
        b.damage(c.target, c.user, 100, '真实')
        self.assertEqual(c.user.hp, 1180)
        b.inflict(c.user, c.target, '疲惫')
        b.damage(c.target, c.user, 100, '真实')
        self.assertEqual(c.user.hp, 1080)
