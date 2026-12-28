"""Rule-5 D clauses through the same entry points used by the trial compiler."""
import unittest
from unittest.mock import patch

from tests.pvp.clause_fixture import clause_battle
from pvp import registry, trial_effects, trial_extra_d as extra
from pvp.attack_rules import crit_rate
from pvp.catalog import DEFAULT, loadout, skill
from pvp.state import Cast
from pvp.terms import references, trial_table, trigger_tag


def fixture(uid, sid, *, first=True, version=5, foe_hp=1200, **options):
    moves = [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[4 if skill(uid, sid, experimental=True).fifth else 0] = sid
    owner = dict(uid=uid, moves=moves, panel={'hp': 1200})
    b = clause_battle([owner], [dict(uid=2724, panel={'hp': foe_hp})], experimental=True,
               rules_version=version, audit=True)
    u, v = b.front(0), b.front(1)
    v.acted = not first
    return b, Cast(u, v, u.skills[sid], first, power=u.skills[sid].power, **options)


def bound(uid, sid, eid, **options):
    b, c = fixture(uid, sid, **options)
    args, = (tuple(a) for code, a in references()['skills'][str(sid)] if code == eid)
    return b, c, args


class ClauseBindings(unittest.TestCase):
    def test_only_reviewed_trial_rows_compile_and_old_versions_stay_missing(self):
        trial_moves = {sid for uid, pet in trial_table()['pets'].items() if int(uid) not in DEFAULT
                       for sid, *_ in pet['moves']}
        self.assertEqual((len(extra.CLAUSES), len(extra.TAGS)), (76, 59))
        self.assertEqual(set(extra.TAGS), {eid for _, eid, _ in extra.CLAUSES})
        for (sid, eid, args), phase in extra.CLAUSES.items():
            with self.subTest(sid=sid, eid=eid):
                self.assertIn(sid, trial_moves)
                i = references()['skills'][str(sid)].index([eid, list(args)])
                self.assertEqual(extra.TAGS[eid], trigger_tag(eid))
                phases = (phase,) if isinstance(phase, str) else phase
                primary = ('priority' if eid in (1243, 1807) else
                           'verdict' if eid in (650, 672, 1663) else
                           'prepare' if eid in (9, 96, 118, 604, 818, 1152, 1315, 1581, 1685, 1718)
                           else 'hit')
                self.assertEqual(phases[0], primary)
                self.assertEqual(len(set(phases)), len(phases))
                self.assertTrue(all(callable(getattr(extra, p)) for p in phases))
                self.assertTrue(trial_effects.covered(sid, rules_version=5)[i])
                self.assertEqual(extra.compile_clause(sid, eid, args), phase)
                for v in range(1, 5):
                    self.assertFalse(trial_effects.covered(sid, rules_version=v)[i])
                for bad in ((-1, eid, args), (sid, -1, args), (sid, eid, args + (1,)),
                            (float(sid), eid, args), (sid, float(eid), args), (sid, eid, list(args))):
                    self.assertIsNone(extra.compile_clause(*bad))
                if args:
                    self.assertIsNone(extra.compile_clause(sid, eid, (float(args[0]),) + args[1:]))

    def test_no_guess_for_mixed_tags_cross_phase_or_wrong_skill_parameters(self):
        for sid, eid, args in ((35741, 1429, (50, 22)), (31537, 1282, (501,)),
                               (32672, 1412, ()), (38101, 1663, (4,)), (28881, 1937, (350,)),
                               (12010, 9, (10, 40)), (10074, 9, (20, 150)),
                               (14482, 430, (False, True)), (35646, 1362, (201,))):
            self.assertIsNone(extra.compile_clause(sid, eid, args))

    def test_wrong_version_phase_and_suppression_have_no_side_effects(self):
        for version in range(1, 6):
            b, c = fixture(4800, 38100, version=version)
            c.hit_muted = version == 5
            before = b.rng.getstate()
            self.assertFalse(extra.prepare(b, c, 1685, (10, 15, 20)))
            self.assertEqual((c.hits, b.rng.getstate()), (1, before))
            b, c = fixture(4866, 35646, version=version)
            c.missed = version == 5
            self.assertFalse(extra.hit(b, c, 1362, (200,)))
            self.assertEqual(c.target.hp, c.target.maxhp)
        c.missed, c.invalid = False, True
        self.assertFalse(extra.hit(b, c, 1362, (200,)))
        c.invalid, c.hit_muted = False, True
        self.assertFalse(extra.hit(b, c, 1362, (200,)))
        c.bypass = True
        self.assertFalse(extra.hit(b, c, 1362, (201,)))
        self.assertFalse(extra.prepare(b, c, 1362, (200,)))
        self.assertTrue(extra.hit(b, c, 1362, (200,)))

    def test_23771_only_dispatches_to_trial_owner_even_in_mixed_pool(self):
        for uid, active in ((3311, False), (13311, True)):
            b, c = fixture(uid, 23771)
            opening = list(b.ledger.report(b)['rules'])
            self.assertEqual(extra.hit(b, c, 491, (2, 50)), active)
            self.assertEqual(c.target.value('输出降低'), .5 if active else 0)
            self.assertEqual(b.ledger.report(b)['rules'], opening)  # Recorded by the caller only.

    def test_priority_and_verdict_respect_old_rules_and_muted_hit(self):
        for version in range(1, 6):
            b, c = fixture(4633, 37302, version=version)
            c.user.stages['spe'] = -1
            self.assertEqual(extra.priority(b, c.user, c.id, 1807, ()), 2 if version == 5 else 0)
            b, c = fixture(4186, 19291, version=version, hit_muted=version == 5)
            c.user.hp, c.target.hp = 1, 0
            self.assertFalse(extra.verdict(b, c, 672, (), True))
            self.assertEqual(c.user.hp, 1)


class TrialPowerAndHit(unittest.TestCase):
    def test_9_uses_consecutive_count_including_the_current_cast(self):
        for uid, sid, cap in ((4421, 10074, 80), (4649, 10817, 150), (4288, 16400, 210)):
            with self.subTest(sid=sid):
                b, c = fixture(uid, sid)
                base = c.power
                c.user.uses[sid] = 12
                for streak, power in ((1, base), (2, base + 20), (10, cap), (1, base)):
                    c.power, c.user.streak = base, streak
                    self.assertEqual(extra.prepare(b, c, 9, (20, cap)), power != base)
                    self.assertEqual(c.power, power)

    def test_96_requires_target_burn_and_only_modifies_power(self):
        for uid, sid in ((3467, 12359), (4219, 35068)):
            b, c = fixture(uid, sid)
            c.user.status['烧伤'] = c.target.status['冻伤'] = 3
            self.assertFalse(extra.prepare(b, c, 96, ()))
            c.target.status['烧伤'] = 3
            self.assertTrue(extra.prepare(b, c, 96, ()))
            self.assertEqual((c.power, c.multiplier), (2 * c.move.power, 1))

    def test_118_zero_base_special_attack_rolls_once_including_boundaries(self):
        for rolled in (0, 153, 255):
            b, c = fixture(4861, 38237)
            self.assertTrue(c.move.attack and c.move.special)
            with patch.object(b.rng, 'randint', return_value=rolled) as draw:
                self.assertTrue(extra.prepare(b, c, 118, (0, 255)))
                draw.assert_called_once_with(0, 255)
            self.assertEqual((c.power, c.move.power), (rolled, 0))
            self.assertFalse(extra.hit(b, c, 118, (0, 255)))
            b.strike(c)
            self.assertEqual(c.damage > 0, rolled > 0)

    def test_32_starts_next_turn_and_is_removable(self):
        for uid, sid, n in ((3407, 11222, 5), (3467, 11222, 5), (4288, 13116, 3),
                            (4355, 16768, 3), (4861, 20083, 5), (4995, 20566, 5)):
            with self.subTest(uid=uid, sid=sid):
                b, c = fixture(uid, sid)
                u = c.user
                self.assertTrue(extra.hit(b, c, 32, (n,)))
                attack = next(m for m in u.skills.values() if m.attack)
                follow = Cast(u, c.target, attack, False)
                self.assertEqual(crit_rate(follow), attack.crit)
                for _ in range(n):
                    u.turn += 1
                    self.assertEqual(crit_rate(follow), attack.crit + 1 / 16)
                u.turn += 1
                self.assertEqual(crit_rate(follow), attack.crit)
                extra.hit(b, c, 32, (n,))
                self.assertTrue(b.purge(u))
                u.turn += 1
                self.assertEqual(crit_rate(follow), attack.crit)

    def test_133_burn_uses_fixed_damage_resistance_and_cover(self):
        b, c = fixture(4344, 14903)
        v = c.target
        v.resist['固定'], v.cover = 20, 30
        self.assertFalse(extra.hit(b, c, 133, (100,)))
        v.status['烧伤'] = 3
        self.assertTrue(extra.hit(b, c, 133, (100,)))
        self.assertEqual((v.hp, v.cover), (1150, 0))
        v.give('免固定', 1)
        self.assertFalse(extra.hit(b, c, 133, (100,)))

    def test_147_sleep_only_after_foe_action_and_449_requires_debuff(self):
        for uid, sid, eid, code, name in ((4364, 35844, 147, 8, '睡眠'),
                                           (4600, 28603, 449, 5, '冻伤')):
            with self.subTest(sid=sid):
                b, c = fixture(uid, sid)
                v = c.target
                v.stages['atk'] = 2
                self.assertFalse(extra.hit(b, c, eid, (100, code)))
                self.assertFalse(c.user.attempts)
                if eid == 147:
                    c.first, v.acted = False, True
                else:
                    v.stages['def'] = -1
                v.give('免异常', 1)
                self.assertFalse(extra.hit(b, c, eid, (100, code)))
                b.purge(v)
                self.assertTrue(extra.hit(b, c, eid, (100, code)))
                self.assertEqual(v.status[name], v.turn + 1 + int(v.acted))

    def test_194_frostbite_changes_divisor_on_applied_damage_only(self):
        b, c = fixture(4942, 13177)
        c.user.hp, c.raw, c.damage = 500, 420, 125
        self.assertTrue(extra.hit(b, c, 194, (6, 5, 3)))
        self.assertEqual(c.user.hp, 520)
        c.target.status['冻伤'] = 3
        self.assertTrue(extra.hit(b, c, 194, (6, 5, 3)))
        self.assertEqual(c.user.hp, 561)
        c.damage = 0
        self.assertFalse(extra.hit(b, c, 194, (6, 5, 3)))

    def test_430_clears_only_positive_stages_before_granting_attack_once(self):
        b, c = fixture(3237, 14482)
        u, v = c.user, c.target
        v.stages.update(atk=2, spa=3, spe=-1)
        v.give('锁强化', 1)
        self.assertFalse(extra.hit(b, c, 430, (0, 1)))
        self.assertEqual((v.up, u.up), (2, 0))
        b.purge(v)
        self.assertTrue(extra.hit(b, c, 430, (0, 1)))
        self.assertFalse(extra.hit(b, c, 430, (0, 1)))
        self.assertEqual((v.up, v.down, u.up, u.stages['atk']), (0, 1, 1, 1))

    def test_466_fixed_heal_respects_block_and_cap(self):
        for uid, sid in ((3940, 19269), (4421, 36128)):
            b, c = fixture(uid, sid)
            u = c.user
            u.hp = 900
            u.give('禁疗', 1)
            self.assertFalse(extra.hit(b, c, 466, (200,)))
            b.purge(u)
            for expected in (1100, 1200):
                self.assertTrue(extra.hit(b, c, 466, (200,)))
                self.assertEqual(u.hp, expected)
            self.assertFalse(extra.hit(b, c, 466, (200,)))

    def test_491_reduces_foe_output_for_two_available_turns(self):
        for acted in (False, True):
            b, c = fixture(13311, 23771)
            v = c.target
            v.acted = acted
            self.assertTrue(extra.hit(b, c, 491, (2, 50)))
            self.assertEqual(c.user.value('输出降低'), 0)
            move = next(m for m in v.skills.values() if m.attack)
            for multiplier in ([1] if acted else []) + [.5, .5, 1]:
                reply = Cast(v, c.user, move, False, power=move.power, checked_crit=True)
                b.strike(reply)
                self.assertEqual(reply.multiplier, multiplier)
                v.turn += 1


class TrialStagesAndVerdict(unittest.TestCase):
    def test_544_only_cleanses_three_personal_ailments(self):
        b, c, args = bound(3954, 33754, 544)
        c.user.status.update(dict.fromkeys(('烧伤', '中毒', '冻伤', '流血', '寄生'), 3))
        c.target.status['中毒'] = 3
        self.assertTrue(extra.hit(b, c, 544, args))
        self.assertEqual(c.user.status, {'流血': 3, '寄生': 3})
        self.assertEqual(c.target.status, {'中毒': 3})
        self.assertFalse(extra.hit(b, c, 544, args))

    def test_577_requires_a_positive_stage_and_only_reduces_accuracy(self):
        b, c, args = bound(4163, 34776, 577)
        c.user.stages['spe'] = -2
        self.assertFalse(extra.hit(b, c, 577, args))
        c.user.stages['atk'] = 1
        self.assertTrue(extra.hit(b, c, 577, args))
        self.assertEqual(tuple(c.target.stages.values()), (0, 0, 0, 0, 0, -2))
        c.target.give('免弱化', 1)
        self.assertFalse(extra.hit(b, c, 577, args))
        self.assertEqual(c.target.stages['acc'], -2)

    def test_590_rolls_once_for_all_six_stats(self):
        for uid, sid in ((3532, 24507), (3237, 30132)):
            for roll, change in ((.499, -2), (.5, -1)):
                with self.subTest(sid=sid, roll=roll):
                    b, c, args = bound(uid, sid, 590)
                    with patch.object(b.rng, 'random', return_value=roll) as draw:
                        self.assertTrue(extra.hit(b, c, 590, args))
                        draw.assert_called_once_with()
                    self.assertEqual(set(c.target.stages.values()), {change})
                    c.user.temp['限制攻效'] = True
                    self.assertFalse(extra.hit(b, c, 590, args))
                    self.assertEqual(set(c.target.stages.values()), {change})

    def test_604_rolls_base_then_adds_capped_consecutive_bonus(self):
        for uid, sid in ((3724, 32589), (3724, 36744), (4599, 37131)):
            with self.subTest(sid=sid):
                b, c, args = bound(uid, sid, 604)
                self.assertTrue(c.move.attack)
                self.assertEqual(c.move.power, 0)
                low, high, step, cap = args
                c.user.uses[sid] = 8
                for streak, roll, expected in ((1, low, low), (2, low, low+step),
                                               (2, high, cap), (8, low, cap)):
                    c.user.streak = streak
                    with patch.object(b.rng, 'randint', return_value=roll) as draw:
                        self.assertTrue(extra.prepare(b, c, 604, args))
                        draw.assert_called_once_with(low, high)
                    self.assertEqual(c.power, expected)
                self.assertEqual(c.move.power, 0)

    def test_628_uses_actual_attack_damage_only_if_foe_is_weakened(self):
        b, c, args = bound(4649, 37390, 628, damage=175, raw=900)
        c.user.hp = 400
        self.assertFalse(extra.hit(b, c, 628, args))
        c.target.stages['spd'] = -1
        self.assertTrue(extra.hit(b, c, 628, args))
        self.assertEqual(c.user.hp, 575)
        c.user.give('禁疗', 1)
        self.assertFalse(extra.hit(b, c, 628, args))
        self.assertEqual(c.user.hp, 575)

    def test_650_and_672_use_final_verdict_and_obey_stage_or_healing_limits(self):
        b, c, args = bound(3532, 18197, 650)
        c.target.hp = 0
        self.assertFalse(extra.verdict(b, c, 650, args, False))
        self.assertTrue(extra.verdict(b, c, 650, args, True))
        self.assertEqual(tuple(c.user.stages.values()), (2, 0, 0, 0, 0, 0))
        c.user.stages['atk'] = 6
        self.assertFalse(extra.verdict(b, c, 650, args, True))
        for uid, sid in ((4186, 19291), (3724, 32590)):
            with self.subTest(sid=sid):
                b, c, args = bound(uid, sid, 672)
                c.user.hp, c.target.hp = 1, 0
                self.assertFalse(extra.verdict(b, c, 672, args, False))
                c.user.give('禁疗', 1)
                self.assertFalse(extra.verdict(b, c, 672, args, True))
                self.assertEqual(c.user.hp, 1)
                b.purge(c.user)
                self.assertTrue(extra.verdict(b, c, 672, args, True))
                self.assertEqual(c.user.hp, c.user.maxhp)

    def test_710_requires_actual_removal_then_grants_four_turns(self):
        for first in (False, True):
            b, c, args = bound(4358, 27932, 710, first=first)
            u = c.user
            self.assertFalse(extra.hit(b, c, 710, args))
            u.stages.update(spe=-1, atk=1)
            u.give('锁弱化', 1)
            self.assertFalse(extra.hit(b, c, 710, args))
            self.assertNotIn('免弱化', u.effects)
            b.purge(u)
            self.assertTrue(extra.hit(b, c, 710, args))
            self.assertEqual((u.down, u.up), (0, 1))
            self.assertEqual(bool(u.value('免弱化')), first)
            u.turn += int(not first) + 3
            self.assertFalse(b.change(u, -1))
            u.turn += 1
            self.assertTrue(b.change(u, -1))

    def test_751_uses_remaining_hp_then_percentage_resistance_and_cover(self):
        b, c, args = bound(4586, 37001, 751, damage=397)
        v = c.target
        v.hp, v.cover, v.resist['百分比'] = 803, 50, 25
        self.assertTrue(extra.hit(b, c, 751, args))
        self.assertEqual((v.hp, v.cover), (613, 0))
        v.hp = 2
        self.assertFalse(extra.hit(b, c, 751, args))
        self.assertEqual(v.hp, 2)

    def test_765_forbids_new_boosts_on_the_foes_action_window(self):
        for uid, sid in ((3986, 27018), (4125, 34591)):
            for first in (False, True):
                with self.subTest(sid=sid, first=first):
                    b, c, args = bound(uid, sid, 765, first=first)
                    v = c.target
                    self.assertTrue(extra.hit(b, c, 765, args))
                    self.assertEqual(bool(v.value('禁止强化')), first)
                    self.assertTrue(b.change(c.user, 1))
                    v.turn += int(not first) + 2
                    self.assertFalse(b.change(v, 1))
                    v.turn += 1
                    self.assertTrue(b.change(v, 1))

    def test_790_pierces_caps_for_next_three_turns_but_leaves_shield(self):
        b, c, args = bound(3940, 24729, 790)
        u, v = c.user, c.target
        v.give('承伤上限', 5, 40)
        self.assertTrue(extra.hit(b, c, 790, args))
        self.assertEqual(b.damage(u, v, 100, '攻击'), 40)
        u.turn += 1
        v.shield = 10
        self.assertEqual(b.damage(u, v, 100, '攻击'), 90)
        u.turn += 2
        self.assertEqual(b.damage(u, v, 100, '攻击'), 100)
        u.turn += 1
        self.assertEqual(b.damage(u, v, 100, '攻击'), 40)
        self.assertTrue(extra.hit(b, c, 790, args))
        self.assertTrue(b.purge(u))
        self.assertNotIn('穿限', u.effects)


class TrialConditionalEffects(unittest.TestCase):
    def test_844_noncrit_drains_only_health_lost_after_cover(self):
        for crit, cover, loss in ((True, 0, 0), (False, 0, 500), (False, 275, 225), (False, 500, 0)):
            b, c, a = bound(4329, 35665, 844, foe_hp=1500, crit=crit)
            c.user.hp, c.target.cover = 400, cover
            self.assertIs(extra.hit(b, c, 844, a), bool(loss))
            self.assertEqual((c.user.hp, c.target.hp), (400+loss, 1500-loss))

    def test_896_only_doubles_reversed_debuffs_and_respects_stage_limits(self):
        b, c, a = bound(3378, 30788, 896, foe_hp=1500)
        u = c.user
        u.stages.update(atk=1, spa=-4, acc=-2)
        u.give('锁弱化', 1)
        self.assertFalse(extra.hit(b, c, 896, a))
        self.assertEqual(u.stages['spa'], -4)
        u.turn += 1
        self.assertTrue(extra.hit(b, c, 896, a))
        self.assertEqual((u.stages['atk'], u.stages['spa'], u.stages['acc']), (1, 6, 4))
        self.assertFalse(extra.hit(b, c, 896, a))

    def test_917_fallback_uses_user_hp_on_immunity_or_conversion(self):
        for block in ('', '免异常', '星执', '免百分比'):
            with self.subTest(block=block):
                b, c, a = bound(4647, 37377, 917, foe_hp=1500)
                v = c.target
                if block == '星执':
                    b.party[v.side][block] = '寄生'
                elif block:
                    v.give('免异常', 1)
                    v.give(block, 1)
                self.assertIs(extra.hit(b, c, 917, a), block != '免百分比')
                self.assertEqual(c.user.attempts, [('寄生', 1)])
                self.assertEqual('寄生' in v.status, not block)
                self.assertEqual('星赐' in v.status, block == '星执')
                self.assertEqual(v.hp, 1200 if block in ('免异常', '星执') else 1500)

    def test_968_doubles_35_percent_only_when_first(self):
        for first, threshold in ((False, .35), (True, .70)):
            for roll, success in ((threshold-.001, True), (threshold, False)):
                b, c, a = bound(4004, 33991, 968, foe_hp=1500, first=first)
                with patch.object(b.rng, 'random', return_value=roll) as draw:
                    self.assertIs(extra.hit(b, c, 968, a), success)
                    draw.assert_called_once_with()
                self.assertEqual('麻痹' in c.target.status, success)

    def test_1009_clear_before_all_six_drops_and_require_clear_success(self):
        for boost, lock, immune in ((0, False, False), (2, True, False),
                                    (2, False, True), (2, False, False)):
            b, c, a = bound(4468, 28210, 1009, foe_hp=1500)
            v = c.target
            v.stages.update(atk=boost, acc=-2)
            if lock:
                v.give('锁强化', 1)
            if immune:
                v.give('免弱化', 1)
            cleared = bool(boost and not lock)
            self.assertIs(extra.hit(b, c, 1009, a), cleared)
            n = -int(cleared and not immune)
            self.assertEqual(tuple(v.stages.values()), (boost if lock else n, n, n, n, n, -2+n))

    def test_1046_percent_damage_requires_absence_of_status(self):
        b, c, a = bound(4633, 37301, 1046, foe_hp=1500)
        v = c.target
        v.status['中毒'] = v.turn+1
        self.assertFalse(extra.hit(b, c, 1046, a))
        v.status.clear()
        v.resist['百分比'] = 20
        self.assertTrue(extra.hit(b, c, 1046, a))
        self.assertEqual(v.hp, 1100)
        v.give('免百分比', 1)
        self.assertFalse(extra.hit(b, c, 1046, a))

    def test_1132_heal_selects_a_single_range_with_or_without_boosts(self):
        for stage, bounds in ((1, (100, 300)), (0, (200, 400)), (-1, (200, 400))):
            b, c, a = bound(4125, 34592, 1132, foe_hp=1500)
            c.user.stages['def'] = stage
            c.user.hp = 500
            with patch.object(b.rng, 'randint', return_value=bounds[1]) as draw:
                self.assertTrue(extra.hit(b, c, 1132, a))
                draw.assert_called_once_with(*bounds)
            self.assertEqual(c.user.hp, 500+bounds[1])
            c.user.give('禁疗', 1)
            self.assertFalse(extra.hit(b, c, 1132, a))

    def test_1152_ordinary_damage_adds_to_star_bonus_and_expires(self):
        for stage, increase in ((0, .5), (1, 0), (-1, .5)):
            b, c, a = bound(4258, 35283, 1152, foe_hp=1500)
            u = c.user
            u.stages['acc'] = stage
            u.status['星赐'] = u.turn+1
            self.assertIs(extra.prepare(b, c, 1152, a), bool(increase))
            b.strike(c)
            self.assertAlmostEqual(c.multiplier, 1.3+increase)
            u.reset_turn()
            self.assertFalse(u.temp['增伤'])

    def test_ordinary_increase_is_pure_and_only_valid_for_the_prepared_cast(self):
        for uid, sid, eid, rate in ((4258, 35283, 1152, .5), (4599, 37084, 1581, 2),
                                    (4258, 35288, 1718, 1)):
            with self.subTest(eid=eid):
                b, c, args = bound(uid, sid, eid, first=False, foe_hp=9000)
                u, v = c.user, c.target
                v.hp = 4000
                self.assertEqual(registry.damage_bonus(b, c), 0)
                self.assertTrue(extra.prepare(b, c, eid, args))
                self.assertFalse(u.temp['增伤'])
                before = b.snapshot(), b.rng.getstate(), vars(c).copy(), b.ledger.report(b)['rules'][:]
                for _ in range(2):
                    self.assertEqual(registry.damage_bonus(b, c), rate)
                self.assertEqual(before, (b.snapshot(), b.rng.getstate(), vars(c), b.ledger.report(b)['rules']))
                other = Cast(u, v, c.move, True, power=50)
                b.strike(other)
                self.assertEqual(other.multiplier, 1)
                self.assertEqual(c.multiplier, 1.5 if eid == 1718 else 1)
                for flag in ('hit_muted', 'invalid', 'missed', 'bonus'):
                    setattr(c, flag, True)
                    self.assertEqual(registry.damage_bonus(b, c), 0)
                    setattr(c, flag, False)
                u.turn += 1
                self.assertEqual(registry.damage_bonus(b, c), 0)

    def test_1224_only_successful_purge_grants_next_two_turns(self):
        for active, locked in ((True, False), (True, True), (False, False)):
            b, c, a = bound(3994, 33953, 1224, foe_hp=1500)
            u, v = c.user, c.target
            v.give('停动', 1, removable=False)
            if active:
                v.give('先制', 2)
            if locked:
                v.give('锁回合', 1)
            ok = active and not locked
            self.assertIs(extra.hit(b, c, 1224, a), ok)
            self.assertEqual(bool(v.value('先制')), locked)
            self.assertTrue(v.value('停动'))
            for expected in (False, ok, ok, False):
                self.assertEqual(bool(u.value('必暴')), expected)
                u.turn += 1

    def test_1243_is_a_pure_single_priority_bonus(self):
        b, c, a = bound(4358, 35814, 1243, foe_hp=1500)
        for level, bonus in ((1, 0), (0, 0), (-2, 1)):
            c.target.stages.update(atk=level, acc=level)
            before = b.snapshot(), b.rng.getstate(), list(b.log)
            for _ in range(2):
                self.assertEqual(extra.priority(b, c.user, c.id, 1243, a), bonus)
            self.assertEqual((b.snapshot(), b.rng.getstate(), b.log), before)

    def test_1315_inherent_roll_keeps_base_crit_and_guaranteed_crit(self):
        for rolls, success, crit in (((.499,), True, True), ((.5, .06), False, True),
                                     ((.5, .0625), False, False)):
            b, c, a = bound(3550, 31579, 1315, foe_hp=1500, hit_muted=True)
            self.assertEqual(c.move.crit, .0625)
            with patch.object(b.rng, 'random', side_effect=rolls) as draw:
                self.assertIs(extra.prepare(b, c, 1315, a), success)
                b.strike(c)
                self.assertEqual(draw.call_count, len(rolls))
            self.assertIs(c.crit, crit)
        b, c, a = bound(3550, 31579, 1315, foe_hp=1500)
        c.user.give('必暴', 1)
        with patch.object(b.rng, 'random') as draw:
            self.assertFalse(extra.prepare(b, c, 1315, a))
            b.strike(c)
            draw.assert_not_called()
        self.assertTrue(c.crit)


class TrialOrderAndHealth(unittest.TestCase):
    def test_1362_first_only_drains_actual_fixed_damage_after_cover(self):
        b, c = fixture(4866, 35646, first=False, foe_hp=1800)
        u, v = c.user, c.target
        u.hp, v.cover, v.shield = 100, 30, 400
        v.resist['固定'] = 25
        self.assertFalse(extra.hit(b, c, 1362, (200,)))
        self.assertEqual((u.hp, v.hp, v.cover), (100, 1800, 30))
        c.first = True
        self.assertTrue(extra.hit(b, c, 1362, (200,)))
        self.assertEqual((u.hp, v.hp, v.cover, v.shield), (220, 1680, 0, 400))
        u.give('禁疗', 1)
        self.assertTrue(extra.hit(b, c, 1362, (200,)))
        self.assertEqual((u.hp, v.hp), (220, 1530))

    def test_1581_strict_threshold_and_ordinary_bonus_stacks_additively(self):
        for hp in (899, 900, 901):
            b, c = fixture(4599, 37084, foe_hp=1800)
            c.target.hp = hp
            c.user.give('增伤', 1, .5)
            self.assertEqual(extra.prepare(b, c, 1581, (2, 200)), hp < 900)
            b.strike(c)
            self.assertEqual(c.multiplier, 3.5 if hp < 900 else 1.5)
            c.user.reset_turn()
            self.assertFalse(c.user.temp['增伤'])

    def test_1633_swap_from_original_fractions_before_checking_silence(self):
        for mine, theirs, after, silent in (
                (300, 1350, (900, 450), True), (900, 450, (300, 1350), False),
                (600, 900, (600, 900), False), (1, 1, (1, 1), True)):
            with self.subTest(mine=mine, theirs=theirs):
                b, c = fixture(4633, 37303, foe_hp=1800)
                u, v = c.user, c.target
                b.set_hp(u, mine, '测试')
                b.set_hp(v, theirs, '测试')
                u.give('禁疗', 1)
                v.shield = 100
                extra.hit(b, c, 1633, (100, 30))
                self.assertEqual((u.hp, v.hp), after)
                self.assertEqual('沉默' in v.status, silent)
                self.assertEqual(v.shield, 100)
                self.assertFalse(any(row['residual'] for row in b.ledger.report(b)['net']))

    def test_1633_immunity_does_not_undo_swap_or_revive_fallen_target(self):
        b, c = fixture(4633, 37303, foe_hp=1800)
        u, v = c.user, c.target
        u.hp = 300
        v.give('免异常', 1)
        self.assertTrue(extra.hit(b, c, 1633, (100, 30)))
        self.assertEqual((u.hp, v.hp, v.status), (1200, 450, {}))
        v.hp = 0
        self.assertFalse(extra.hit(b, c, 1633, (100, 30)))
        self.assertEqual((u.hp, v.hp), (1200, 0))

    def test_1685_rolls_once_and_only_status_changes_ceiling(self):
        for status, high in ((None, 15), ('睡眠', 20), ('狂暴', 20)):
            b, c = fixture(4800, 38100)
            c.target.status.clear()  # 2009 may apply 砥砺 during the opening.
            c.target.stages['spe'] = -1
            if status:
                c.target.status[status] = 2
            with patch.object(b.rng, 'randint', return_value=high) as roll:
                self.assertTrue(extra.prepare(b, c, 1685, (10, 15, 20)))
                roll.assert_called_once_with(10, high)
                self.assertEqual(c.hits, high)

    def test_1718_second_only_extra_factor_depends_on_strict_absolute_hp(self):
        for first, hp, expected in ((True, 1201, 1.5), (False, 1200, 2.5),
                                    (False, 1201, 3.75), (False, 1199, 2.5)):
            b, c = fixture(4258, 35288, first=first, foe_hp=1800)
            c.target.hp = hp
            c.user.give('增伤', 1, .5)
            self.assertEqual(extra.prepare(b, c, 1718, (100, 50)), not first)
            b.strike(c)
            self.assertEqual(c.multiplier, expected)

    def test_1807_is_pure_and_independent_of_opponent_boost_779(self):
        b, c = fixture(4633, 37302)
        u = c.user
        c.target.stages['atk'] = 2
        self.assertEqual(extra.priority(b, u, c.id, 1807, ()), 0)
        u.stages['def'] = -1
        u.stages['atk'] = 2
        before = b.snapshot(), b.rng.getstate(), b.log[:], u.temp.copy()
        for _ in range(2):
            self.assertEqual(extra.priority(b, u, c.id, 1807, ()), 2)
            self.assertEqual(extra.priority(b, u, c.id, 1807, (1,)), 0)
        self.assertEqual((b.snapshot(), b.rng.getstate(), b.log, u.temp), before)

    def test_2026_checks_foe_but_puts_user_to_sleep(self):
        b, c = fixture(3954, 36669)
        u, v = c.user, c.target
        v.status['烧伤'] = 2
        self.assertFalse(extra.hit(b, c, 2026, (100, 8)))
        self.assertFalse(u.status)
        v.status.clear()
        v.give('弹控', 2)
        self.assertTrue(extra.hit(b, c, 2026, (100, 8)))
        self.assertIn('睡眠', u.status)
        self.assertFalse(v.status)
        self.assertFalse(u.attempts)

    def test_2361_requires_successful_steal_including_at_stage_cap(self):
        for key in ('锁强化', '禁止强化', None):
            b, c = fixture(4186, 38147)
            u, v = c.user, c.target
            self.assertFalse(extra.hit(b, c, 2361, (14,)))
            u.stages['atk'], v.stages['atk'] = 6, 2
            if key:
                (u if key == '禁止强化' else v).give(key, 1)
            self.assertEqual(extra.hit(b, c, 2361, (14,)), key is None)
            self.assertEqual('狂暴' in u.status, key is None)
            self.assertEqual((u.stages['atk'], v.stages['atk']), (6, 2 if key else 0))
