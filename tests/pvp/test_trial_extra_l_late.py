"""Group L, real cast arguments on the last four trial owners."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from pvp import Battle, trial_extra_l as extra
from pvp.catalog import effectiveness
from pvp.state import Cast
from pvp.terms import skill_args
from tests.pvp.test_trial_extra_l import isolated


class Forms(unittest.TestCase):
    def test_2409_requires_a_resolved_form_and_respects_immunity(self):
        for form, ailment in [('怀生菩怜态', '疲惫'), ('拒赦怒威态', '害怕')]:
            b, c = isolated(4872, 29269)
            u, v = c.user, c.target
            u.charges['百天浮世络'] = 1
            self.assertFalse(extra.hit(b, c, 2409, ()))
            del u.charges['百天浮世络']
            u.charges[form] = 1
            self.assertTrue(extra.hit(b, c, 2409, ()))
            self.assertEqual(set(v.status), {ailment})
            v.status.clear()
            v.give('固有免控', 1, removable=False)
            self.assertFalse(extra.hit(b, c, 2409, ()))
            self.assertFalse(v.status)

    def test_2410_converts_in_place_shield_gain_independent_of_conversion(self):
        b, c = isolated(4872, 38275)
        u, v = c.user, c.target
        u.shield, v.shield, v.cover = 20, 205, 301
        self.assertFalse(extra.hit(b, c, 2410, ()))
        u.charges['怀生菩怜态'] = 1
        self.assertTrue(extra.hit(b, c, 2410, ()))
        self.assertEqual((u.shield, v.shield, v.cover), (222, 205, 301))
        self.assertFalse(v.status)
        v.shield = 0
        v.status.update(烧伤=3, 害怕=2)
        v.give('固有免控', 1, removable=False)
        self.assertTrue(extra.hit(b, c, 2410, ()))
        self.assertEqual(set(v.status), {'疲惫'})
        self.assertFalse(v.value('受疗降低'))

    def test_2410_other_form_limits_recovery_on_cast_turn_only(self):
        b, c = isolated(4872, 38275)
        u, v = c.user, c.target
        u.charges['拒赦怒威态'] = 1
        v.shield, v.hp, v.acted = 200, 700, True
        v.status['中毒'] = 2
        self.assertTrue(extra.hit(b, c, 2410, ()))
        self.assertEqual((u.shield, set(v.status), b.heal(v, 200)), (0, {'害怕'}, 2))
        v.turn += 1
        self.assertEqual(b.heal(v, 200), 200)

    def test_2413_all_five_slots_including_the_used_move_must_be_below_max(self):
        b, c = isolated(4872, 38273)
        u, v = c.user, c.target
        full = u.pp.copy()
        for sid in u.pp:
            if sid != 38275:
                u.spend_pp(sid)
        self.assertFalse(extra.hit(b, c, 2413, (39,)))
        self.assertNotEqual(u.pp, full)
        self.assertFalse(v.status)
        u.pp[38275] = 0
        self.assertTrue(extra.hit(b, c, 2413, (39,)))
        self.assertEqual(u.pp, full)
        self.assertIn('神游', v.status)

    def test_2414_strict_attack_damage_gate_including_zero_not_raw_or_missing_hp(self):
        b, c = isolated(4872, 38273, raw=400)
        for damage, expected in ((0, 1486), (98, 1486), (99, 1)):
            c.user.hp, c.damage = 1, damage
            self.assertIs(extra.hit(b, c, 2414, (99, 99)), expected > 1)
            self.assertEqual(c.user.hp, expected)


class OtherOwners(unittest.TestCase):
    def test_2550_only_overflow_grants_crit_and_layers_survive_departure(self):
        b, c = isolated(4004, 29412)
        u, v = c.user, c.target
        v.memory['荣光之裁'] = 2
        self.assertTrue(extra.hit(b, c, 2550, (1, 2)))
        self.assertNotIn('必暴', u.effects)
        v.reset_field()
        self.assertEqual(v.memory['荣光之裁'], 3)
        self.assertTrue(extra.hit(b, c, 2550, (1, 2)))
        self.assertEqual(v.memory['荣光之裁'], 3)
        self.assertEqual([u.value('必暴') for u.turn in (1, 2, 3, 4)], [0, 1, 1, 0])

    def test_2565_matching_buffs_are_not_reversal_or_an_unconditional_purge(self):
        b, c = isolated(4258, 38515)
        u, v = c.user, c.target
        u.stages.update(atk=-2, spd=-5, spe=3)
        u.give('锁弱化', 2)
        v.give('增伤', 2, .5)
        self.assertTrue(extra.hit(b, c, 2565, ()))
        self.assertEqual((u.stages['atk'], u.stages['spd'], u.stages['spe']), (0, 0, 3))
        self.assertEqual(v.value('增伤'), .5)
        self.assertTrue(extra.hit(b, c, 2565, ()))
        self.assertFalse(v.value('增伤'))
        self.assertFalse(extra.hit(b, c, 2565, ()))

    def test_2625_reverse_before_1438_uses_new_drops_and_target_action_clock(self):
        b, c = isolated(4971, 38662)
        v = c.target
        v.acted = True
        v.stages['spe'] = 4
        v.give('增伤', 3)
        self.assertTrue(extra.hit(b, c, 2625, (2,)))
        self.assertEqual((v.stages['spe'], v.value('增伤'), v.charges['封攻']), (-4, 0, 0))
        self.assertTrue(extra.hit(b, c, 1438, (2,)))
        self.assertEqual([v.value('封属') for v.turn in (1, 2, 3, 4)], [0, 1, 1, 0])

    def test_2625_failed_reverse_only_seals_two_attacks_if_clear_succeeds(self):
        for lock in (True, False):
            b, c = isolated(4971, 38662)
            v = c.target
            v.give('免弱化', 3)
            self.assertFalse(extra.hit(b, c, 2625, (2,)))
            v.stages['spa'] = 2
            if lock:
                v.give('锁强化', 3)
            self.assertIs(extra.hit(b, c, 2625, (2,)), not lock)
            self.assertEqual(v.stages['spa'], 2 if lock else 0)
            self.assertTrue(v.value('免弱化'))
            self.assertEqual([v.spend('封攻') for _ in range(3)], [not lock, not lock, False])

    def test_2626_inherent_changes_type_before_formula_or_on_a_failed_use_only_once(self):
        for options in ({}, dict(hit_muted=True), dict(missed=True), dict(invalid=True)):
            b, c = isolated(4971, 38663, **options)
            u, v = c.user, c.target
            v.give('封属', 1)
            prepared = not (c.invalid or c.missed)
            with patch.object(b, 'override_element', wraps=b.override_element) as change:
                self.assertIs(extra.prepare(b, c, 2626, ()), prepared)
                self.assertIs(extra.used(b, u, v, c.id, 2626, (), c), not prepared)
                self.assertFalse(extra.used(b, u, v, c.id, 2626, (), c))
                change.assert_called_once_with(v, '暗影')

    def test_2626_use_snapshot_excludes_hit_suppression_future_or_new_seals_and_other_moves(self):
        b, c = isolated(4971, 38663)
        u, v = c.user, c.target
        v.give('封属', 2, later=True)
        v.give('属性命中失效', 1)
        v.give('封攻', 1)
        with patch.object(b, 'override_element', wraps=b.override_element) as change:
            self.assertFalse(extra.prepare(b, c, 2626, ()))
            v.charges['封属'] = 1
            self.assertFalse(extra.used(b, u, v, c.id, 2626, (), c))
            for user, target, move in ((u, v, u.skills[38662]), (v, u, u.skills[c.id])):
                other = Cast(user, target, move, True)
                self.assertFalse(extra.used(b, u, v, c.id, 2626, (), other))
            change.assert_not_called()
            self.assertTrue(extra.prepare(b, Cast(u, v, u.skills[c.id], True), 2626, ()))
            self.assertEqual(v.charges['封属'], 1)

    def test_2629_only_on_confirmed_ko_never_for_reserve_or_muted_cast(self):
        b, c = isolated(4971, 38664)
        u, v = c.user, c.target
        u.charges['洞天机'] = 3
        self.assertFalse(extra.verdict(b, c, 2629, (1,), False))
        v.hp = 0
        c.hit_muted = True
        self.assertFalse(extra.verdict(b, c, 2629, (1,), True))
        c.hit_muted = False
        self.assertFalse(extra.verdict(b, c, 2629, (1,), False))
        self.assertTrue(extra.verdict(b, c, 2629, (1,), True))
        self.assertEqual((u.charges['洞天机'], u.charges['天机']), (4, 0))

    def test_2630_scales_with_actual_heal_below_strict_threshold_and_uses_cover(self):
        for hp, blocked, expected in ((449, False, 409), (450, False, 450), (449, True, 449)):
            b, c = isolated(4971, 38663, damage=250)
            u, v = c.user, c.target
            u.hp, v.hp, v.cover = 1440, hp, 20
            if blocked:
                u.give('禁疗', 1)
            self.assertIs(extra.hit(b, c, 2630, skill_args(c.id, 2630, 3)), not blocked)
            self.assertEqual((u.hp, v.hp), (1440 if blocked else 1500, expected))
            self.assertEqual(v.cover, 0 if expected < hp else 20)
            self.assertFalse(extra.hit(b, c, 2630, (100, 30, 100)))
            self.assertEqual(v.hp, expected)


class Thunder(unittest.TestCase):
    def setUp(self):
        self.b = Battle([4004], [2724, 4422, 4468], experimental=True, rules_version=4)
        self.b.rules_version = 5
        self.u, v = self.b.front(0), self.b.front(1)
        self.c = Cast(self.u, v, self.u.skills[38473], True)
        self.u.charges['神圣之霆'] = 0
        self.u.memory['神圣之霆增量'] = 2
        self.source = (38473, 2551, ())

    def enter(self, slot):
        self.b.rules_version = 4
        self.b.switch(1, slot, replacement=True)
        self.b.rules_version = 5
        v = self.b.front(1)
        return extra.enemy_entry(self.b, self.u, v, *self.source)

    def use(self, mid):
        v = self.b.front(1)
        c = Cast(v, self.u, v.skills[mid], True)
        return extra.opponent_use(self.b, self.u, v, *self.source, c)

    def test_2551_no_effect_before_ko_or_with_muted_hit(self):
        self.assertFalse(extra.verdict(self.b, self.c, 2551, (), False))
        self.c.target.hp = 0
        self.c.hit_muted = True
        self.assertFalse(extra.verdict(self.b, self.c, 2551, (), True))
        self.assertFalse(self.enter(1))
        self.assertFalse(self.use(28090))
        self.assertFalse(self.u.charges['神圣之霆'])

    def test_2551_consumed_by_first_enemy_entry_only_and_ends_on_decrease(self):
        self.c.target.hp = 0
        self.assertTrue(extra.verdict(self.b, self.c, 2551, (), True))
        self.assertEqual(self.u.charges['神圣之霆'], 3)
        self.assertTrue(self.enter(1))
        v = self.b.front(1)
        self.assertFalse(self.use(36141))
        self.assertFalse(v.charges['首招附加失效'])
        self.assertTrue(self.use(28090))
        result = self.b.execute(v, 28090, True)
        self.assertTrue(result.hit_muted)
        self.assertFalse(result.invalid)
        self.assertFalse(v.charges['首招附加失效'])
        self.u.charges['神圣之霆'] = 2
        self.assertFalse(self.use(28091))
        self.assertFalse(v.charges['首招附加失效'])

    def test_2551_cap_and_reentry_do_not_follow_the_next_opponent(self):
        self.u.charges['神圣之霆'] = 5
        self.c.target.hp = 0
        self.assertTrue(extra.verdict(self.b, self.c, 2551, (), True))
        self.assertEqual(self.u.charges['神圣之霆'], 6)
        self.assertTrue(self.enter(1))
        self.assertFalse(self.enter(2))
        self.assertFalse(self.enter(1))
        self.assertFalse(self.use(28091))

    def test_2551_original_soul_with_advanced_fifth_spends_only_the_skill_grant(self):
        for soul in (1260, 2121):
            self.b = Battle([dict(uid=4004, soul=soul, advanced=True)], [2724, 4422],
                            experimental=True, rules_version=4)
            self.b.rules_version = 5
            self.u, foe = self.b.front(0), self.b.front(1)
            fifth = Cast(self.u, foe, self.u.skills[38473], True)
            attack = Cast(self.u, foe, self.u.skills[38471], False)
            self.assertFalse(extra.used(self.b, self.u, foe, *self.source, attack))
            foe.hp = 0
            self.u.memory['神圣之霆增量'] = 1
            self.assertTrue(extra.verdict(self.b, fifth, 2551, (), True))
            self.assertTrue(self.enter(1))
            v = self.b.front(1)
            attack = Cast(self.u, v, self.u.skills[38471], False, missed=True)
            self.assertFalse(extra.used(self.b, self.u, v, *self.source, attack))
            self.assertEqual(self.u.charges['神圣之霆'], 2)
            attack.missed = False
            triggered = extra.used(self.b, self.u, v, *self.source, attack)
            if soul == 1260:
                self.assertTrue(triggered)
                self.assertEqual(self.u.charges['神圣之霆'], 0)
                self.assertIn('麻痹', v.status)
                self.assertEqual(self.u.memory['神圣之霆增量'], 2)
                self.assertEqual(v.memory['荣光之裁'], 1)
                self.assertFalse(self.use(28090))
            else:
                # The 2121 callback consumes these. No duplicate paralysis here.
                self.assertFalse(triggered)
                self.assertEqual(self.u.charges['神圣之霆'], 2)
                self.assertFalse(v.status)


class JointCasts(unittest.TestCase):
    def test_three_turn_form_boundary_controls_both_skills_until_departure(self):
        for side in (0, 1):
            for loss, status, element in ((539, '疲惫', '光'), (540, '害怕', '混沌')):
                teams = [[dict(uid=4872, panel={'hp': 1000}), 4422], [dict(uid=4468, panel={'hp': 9000})]]
                b = Battle(teams[side], teams[1-side], experimental=True, rules_version=5, seed=2, audit=True)
                u, v = b.front(side), b.front(1-side)
                b.damage(v, u, loss, '真实')
                for left in (3, 2, 1):
                    self.assertEqual(u.charges['百天浮世络'], left)
                    u.give('技能无效', 1)
                    v.give('技能无效', 1)
                    b.step(*((28212, 29269) if side else (29269, 28212)))
                self.assertFalse(u.charges['百天浮世络'])
                b.execute(u, 29269, True)
                self.assertIn(status, v.status)
                v.status.clear()
                v.status['烧伤'] = b.turn + 2
                v.shield = 5000
                c = b.execute(u, 38275, True)
                self.assertEqual((c.move.element, c.damage, v.shield), (element, 0, 5000-c.raw))
                self.assertIn(status, v.status)
                self.assertNotIn('烧伤', v.status)
                self.assertEqual(u.shield, v.shield*99//100 if loss == 539 else 0)
                self.assertEqual(v.value('受疗降低'), 0 if loss == 539 else 99)
                b.switch(side, 1)
                b.switch(side, 0)
                self.assertEqual(u.charges['百天浮世络'], 3)
                self.assertFalse(u.charges['怀生菩怜态'] or u.charges['拒赦怒威态'])

    def test_2626_snapshot_precedes_the_formula_and_survives_failed_uses(self):
        for mode in ('hit', 'muted', 'invalid', 'miss', 'unsealed'):
            b = Battle([4971], [dict(uid=4422, panel={'hp': 4000}), 4468],
                       experimental=True, rules_version=5, audit=True)
            u, v = b.front(0), b.front(1)
            element = v.element
            if mode != 'unsealed':
                v.give('封属', 1)
            if mode == 'invalid':
                u.give('技能无效', 1)
            if mode == 'muted':
                u.charges['首招附加失效'] = 1
            if mode == 'miss':
                u.skills[38663] = replace(u.skills[38663], sure=False, accuracy=0)
            else:
                u.give('必中', 1)
            c = b.execute(u, 38663, True)
            self.assertEqual((c.invalid, c.missed, c.hit_muted),
                             (mode == 'invalid', mode == 'miss', mode == 'muted'))
            self.assertEqual(v.element, element if mode == 'unsealed' else '暗影')
            if not c.invalid and not c.missed:
                self.assertEqual(c.factor, effectiveness(c.move.element, v.element))
            b.switch(1, 1)
            b.switch(1, 0)
            self.assertEqual(v.element, element)

    def test_2551_ko_auto_replacement_and_layer_consumption_on_both_souls(self):
        for side in (0, 1):
            for soul in (1260, 2121):
                for amount in (0, 2, 5):
                    teams = [[dict(uid=4004, soul=soul, advanced=True, panel={'hp': 9000}), 4633],
                             [4422, dict(uid=4468, panel={'hp': 9000})]]
                    b = Battle(teams[side], teams[1-side], experimental=True, rules_version=5, seed=9, audit=True)
                    u, foe = b.front(side), b.front(1-side)
                    u.give('必中', 3)
                    u.give('必先', 1)
                    u.memory['神圣之霆增量'] = amount
                    foe.hp = 1
                    b.step(*((28090, 38473) if side else (38473, 28090)))
                    v = b.enemy(u)
                    self.assertEqual((b.turn, v.uid, u.charges['神圣之霆']), (2, 4468, amount+1))
                    v.give('必中', 2)
                    first = b.execute(v, 28212, True)
                    self.assertTrue(first.hit_muted and not first.invalid)
                    self.assertFalse(v.charges['首招附加失效'])
                    self.assertFalse(b.execute(u, 38471, False).invalid)
                    self.assertEqual(u.charges['神圣之霆'], 6 if amount == 5 else 0)
                    self.assertEqual(bool(u.charges['圣鸣净界来源']), amount == 5)
                    v.status.clear()
                    self.assertEqual(b.execute(v, 28212, False).hit_muted, amount == 5)
                    b.switch(side, 1)
                    b.switch(side, 0)
                    self.assertFalse(u.charges['圣鸣净界来源'])
                    self.assertFalse(b.execute(v, 28212, False).hit_muted)
