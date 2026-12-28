"""Direct rule-5 callback probes. The opening uses v4 to bypass central dispatch."""
import unittest
from unittest.mock import patch

from pvp import Battle, attack_rules, registry, soul_group_a_middle as souls, trial_souls
from pvp.soul_terms import _verified
from pvp.state import Cast


def battle(mark, *, seed=1):
    uid = souls.MARKS[mark][0]
    b = Battle([dict(uid=uid, soul=mark, panel={'hp': 1200}), 2724],
               [dict(uid=2724, panel={'hp': 1200}), 2987],
               seed=seed, experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def cast(u, v, *, attack=True, **kwargs):
    move = next(m for m in u.skills.values() if m.attack == attack)
    return Cast(u, v, move, first=True, power=move.power, **kwargs)


class MiddleMarks(unittest.TestCase):
    def test_bindings(self):
        self.assertEqual(set(souls.MARKS), {718, 722, 2093, 752, 1209, 782, 804, 1736})
        for mark, (owner, eid, args, active, missing) in souls.MARKS.items():
            with self.subTest(mark=mark):
                b, u, v = battle(mark)
                self.assertEqual((u.uid, u.soul_eid), (owner, eid))
                self.assertEqual(_verified(mark, eid, args), args)
                self.assertTrue(active and missing)
                self.assertEqual(souls.priority_bonus(b, u, -1), 0)

    def test_718_counts_kinds_at_start_and_only_positive_attacks(self):
        b, u, v = battle(718)
        v.stages.update(atk=4, spe=1, acc=-1)
        souls.start(b, u, v)
        b.clear_stages(v)
        c = cast(u, v)
        self.assertEqual(souls.priority_bonus(b, u, c.id), 0)
        souls.after_attack(b, c)
        souls.after_attack(b, cast(u, v, attack=False, damage=60))
        self.assertEqual(v.hp, 1200)
        souls.after_attack(b, cast(u, v, damage=1))
        self.assertEqual(v.hp, 1070)
        self.assertFalse(v.status)
        b.switch(0, 1)
        b.switch(0, 0)
        souls.after_attack(b, cast(u, v, damage=1))
        self.assertEqual(v.hp, 1070)

    def test_718_unboosted_priority_and_paralysis_probability(self):
        for seed, expected in ((1, True), (2, False)):
            b, u, v = battle(718, seed=seed)
            souls.start(b, u, v)
            v.hp = 600
            v.stages['spe'] = 2
            c = cast(u, v, damage=1)
            self.assertEqual(souls.priority_bonus(b, u, c.id), 1)
            self.assertEqual(souls.priority_bonus(b, u, cast(u, v, attack=False).id), 0)
            souls.after_attack(b, c)
            self.assertEqual('麻痹' in v.status, expected)
            self.assertEqual(v.hp, 600)

    def test_718_rescue_once_both_thresholds_and_three_casts_across_switch(self):
        b, u, v = battle(718)
        u.hp = 400
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 400)
        u.hp = v.hp = 399
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 399)
        v.hp = 400
        u.stages.update(atk=-2, spa=2)
        b.inflict(v, u, '中毒')
        v.shield, v.cover = 100, 20
        v.give('先制', 2)
        v.give('必暴', 2, removable=False)
        souls.finish(b, u, v)
        self.assertEqual((u.hp, u.up, u.down, u.status), (1200, 1, 0, {}))
        self.assertEqual((v.shield, v.cover, v.value('先制'), v.value('必暴')), (0, 20, 0, 1))
        b.switch(0, 1)
        b.switch(0, 0)
        for i in range(4):
            c = cast(u, v, attack=i != 1)
            for _ in range(2):
                self.assertEqual(souls.priority_bonus(b, u, c.id), 3 if i < 3 else 0)
            souls.prepare(b, c)
            self.assertEqual(c.multiplier, 2 if i in (0, 2) else 1)
            souls.used(b, c)
        u.hp = 1
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 1)

    def test_722_snapshot_and_healing_uses_actual_gain(self):
        b, u, v = battle(722)
        v.hp = 1100
        b.inflict(u, v, '中毒')
        souls.start(b, u, v)
        b.cleanse(v)
        u.hp = 1099
        c = cast(u, v)
        self.assertEqual(souls.priority_bonus(b, u, c.id), 1)
        self.assertEqual(souls.priority_bonus(b, u, cast(u, v, attack=False).id), 0)
        souls.prepare(b, c)
        self.assertEqual(u.temp['增伤'], .5)
        souls.used(b, c)
        souls.finish(b, u, v)
        self.assertEqual((u.hp, v.hp), (1200, 999))
        self.assertEqual(v.status, {'麻痹': 4, '烧伤': 5})

    def test_722_2093_equal_hp_no_start_or_finish_bonus(self):
        for mark in (722, 2093):
            b, u, v = battle(mark)
            souls.start(b, u, v)
            c = cast(u, v)
            self.assertEqual(souls.priority_bonus(b, u, c.id), 0)
            souls.prepare(b, c)
            self.assertEqual(u.temp['增伤'], 0)
            souls.finish(b, u, v)
            self.assertFalse(u.status or v.status or u.charges)

    def test_722_paralysis_conversion_counts_as_failure_and_attack_charge(self):
        b, u, v = battle(722)
        u.hp = 500
        b.party[v.side]['星执'] = '麻痹'
        souls.start(b, u, v)
        souls.finish(b, u, v)
        self.assertIn('星赐', v.status)
        self.assertNotIn('烧伤', v.status)
        self.assertEqual((u.hp, v.hp), (500, 1200))
        for attack, priority in ((False, 0), (True, 2), (True, 2), (True, 0)):
            c = cast(u, v, attack=attack)
            self.assertEqual(souls.priority_bonus(b, u, c.id), priority)
            souls.used(b, c)

    def test_2093_thunder_success_failure_and_conversion(self):
        b, u, v = battle(2093)
        v.hp = 1000
        souls.start(b, u, v)
        c = cast(u, v)
        self.assertEqual(souls.priority_bonus(b, u, c.id), 1)
        souls.prepare(b, cast(u, v, attack=False))
        self.assertFalse(u.status)
        souls.prepare(b, c)
        self.assertEqual((u.status['雷解'], u.charges['九劫之痕']), (4, 1))
        souls.prepare(b, cast(u, v))
        self.assertEqual((v.status['焚烬'], u.charges['九劫之痕']), (4, 1))
        u.status.update(中毒=2, 烧伤=4, 麻痹=2)
        souls.turn_end(b, u, v)
        self.assertEqual(u.status, {'雷解': 5, '麻痹': 2})

    def test_2093_paralysis_failure_grants_capped_flame_and_converts_attached(self):
        b, u, v = battle(2093)
        u.hp = 200
        v.give('免异常', 1)
        v.status.update(星赐=7, 冰封=2)
        for _ in range(4):
            souls.finish(b, u, v)
        self.assertEqual(u.charges['百炼之炎'], 3)
        self.assertNotIn('烧伤', v.status)
        souls.turn_end(b, u, v)
        self.assertEqual(v.status, {'烧伤': 5, '冰封': 2})
        souls.after_turn(b, u, v)
        self.assertEqual(u.hp, 600)
        self.assertEqual(souls.priority_bonus(b, u, cast(u, v).id), 0)

    def test_2093_after_turn_no_burn_grants_two_attack_uses(self):
        b, u, v = battle(2093)
        u.hp = 300
        souls.after_turn(b, u, v)
        self.assertEqual(u.hp, 300)
        for attack, expected in ((False, 0), (True, 2), (True, 2), (True, 0)):
            c = cast(u, v, attack=attack)
            self.assertEqual(souls.priority_bonus(b, u, c.id), expected)
            souls.used(b, c)
            self.assertEqual('焚烬' in v.status, bool(expected))
            b.cleanse(v)
        souls.finish(b, u, v)
        self.assertEqual(v.status, {'麻痹': 5, '烧伤': 5})

    def test_752_1209_ordinary_and_extra_bonus_ignore_is_removable(self):
        for mark, increase in ((752, .5), (1209, .6)):
            for hp, extra in ((1200, 1), (1199, 1.25)):
                with self.subTest(mark=mark, hp=hp):
                    b, u, v = battle(mark)
                    u.hp = hp
                    u.temp['增伤'] = .25
                    souls.prepare(b, cast(u, v, attack=False))
                    souls.prepare(b, cast(u, v, missed=True))
                    self.assertEqual((u.temp['增伤'], u.value('无视强化')), (.25, 0))
                    c = cast(u, v)
                    v.stages['def'] = 3
                    souls.prepare(b, c)
                    self.assertEqual(u.temp['增伤'], .25 + increase)
                    self.assertEqual(c.multiplier, extra)
                    self.assertEqual(attack_rules.stats(c, 'atk', 'def')[1], v.base['def'])
                    self.assertTrue(b.purge(u))
                    self.assertGreater(attack_rules.stats(c, 'atk', 'def')[1], v.base['def'])
                    self.assertEqual(v.stages['def'], 3)
                    souls.used(b, c)
                    self.assertEqual(u.temp['增伤'], .25)

    def test_752_1209_probabilities_total_damage_and_stale_cast(self):
        # The first draw with seed 10 is between 50% and 60%.
        for mark, seed, loss in ((752, 1, 50), (752, 10, 0), (1209, 10, 50), (1209, 2, 0)):
            b, u, v = battle(mark, seed=seed)
            before = b.rng.getstate()
            souls.after_attack(b, cast(u, v, damage=0))
            souls.after_attack(b, cast(u, v, invalid=True, damage=101))
            self.assertEqual(before, b.rng.getstate())
            c = cast(u, v, damage=101)
            souls.after_attack(b, c)
            self.assertEqual(v.hp, 1200-loss)
            b.switch(1, 1)
            b.switch(1, 0)
            before = b.rng.getstate()
            souls.after_attack(b, c)
            self.assertEqual(before, b.rng.getstate())

    def test_782_recovers_half_lost_only_at_finish(self):
        b, u, v = battle(782)
        u.hp = v.hp = 401
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 401)
        v.hp += 1
        u.give('禁疗', 1)
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 800)

    def test_804_1736_strict_thresholds_and_attack_reduction(self):
        for mark, upper in ((804, 600), (1736, 400)):
            for hp in {400, upper, upper + 1}:
                with self.subTest(mark=mark, hp=hp):
                    b, u, v = battle(mark)
                    u.hp = hp
                    souls.start(b, u, v)
                    self.assertFalse(u.value('免攻'))
                    self.assertEqual(b.damage(v, u, 100, '攻击'), 25 if hp > upper else 100)
                    self.assertEqual(b.damage(v, u, 90, '固定'), 90)
                    before = u.hp, v.hp
                    souls.finish(b, u, v)
                    self.assertEqual((u.hp, v.hp), before)

    def test_804_1736_low_hp_guard_and_distinct_finish_effects(self):
        for mark, gain, loss in ((804, 250, 0), (1736, 150, 150)):
            b, u, v = battle(mark)
            u.hp = 399
            v.resist['固定'] = 50
            souls.start(b, u, v)
            b.purge(u)
            mid = cast(v, u).id
            self.assertTrue(b.execute(v, mid, True).invalid)
            u.hp = 650
            souls.finish(b, u, v)
            self.assertEqual((u.hp, v.hp), (650+gain, 1200-loss))
            b.switch(0, 1)
            b.switch(0, 0)
            souls.finish(b, u, v)
            self.assertEqual((u.hp, v.hp), (650+gain, 1200-loss))
            self.assertFalse(u.value('免攻'))

    def test_804_1736_preserve_599_and_clear_turn_reduction_on_reentry(self):
        for mark in (804, 1736):
            b, u, v = battle(mark)
            u.give('减伤', 3, .6)
            souls.start(b, u, v)
            self.assertEqual(b.damage(v, u, 100, '攻击'), 0)
            self.assertEqual(u.value('减伤'), .6)
            self.assertTrue(b.purge(u))
            self.assertEqual(b.damage(v, u, 100, '攻击'), 25)
            b.switch(0, 1)
            b.switch(0, 0)
            souls.enter(b, u, v)
            self.assertEqual(b.damage(v, u, 100, '攻击'), 100)

    def test_804_1736_high_and_low_states_both_expire_next_turn(self):
        for mark in (804, 1736):
            for hp in (399, 1200):
                with self.subTest(mark=mark, hp=hp):
                    b, u, v = battle(mark)
                    u.hp = hp
                    souls.start(b, u, v)
                    u.hp = 400
                    b.turn += 1
                    u.turn = b.turn
                    u.reset_turn()
                    souls.start(b, u, v)
                    self.assertFalse(u.value('免攻'))
                    self.assertEqual(b.damage(v, u, 100, '攻击'), 100)
                    souls.finish(b, u, v)
                    self.assertEqual((u.hp, v.hp), (300, 1200))

    def test_dead_target_no_drain_no_attempt_no_draw(self):
        for mark in (718, 722, 2093, 752, 1209, 782, 1736):
            b, u, v = battle(mark)
            u.hp = 300
            souls.start(b, u, v)
            c = cast(u, v, damage=1200)
            v.hp = 0
            before = b.rng.getstate()
            souls.after_attack(b, c)
            souls.finish(b, u, v)
            self.assertEqual((u.hp, v.hp, v.status, u.attempts), (300, 0, {}, []))
            self.assertEqual(before, b.rng.getstate())


class MiddleAdditionalWindows(unittest.TestCase):
    def test_new_phases_outside_rules_five_are_inert(self):
        for mark in souls.MARKS:
            b, u, v = battle(mark)
            for version in range(1, 5):
                b.rules_version = version
                for name in ('use', 'on_attack', 'blocks_status', 'leave', 'lethal_damage'):
                    self.assertIsNone(trial_souls.get_hook(b, u, name))

    def test_718_zero_hp_loss_and_multi_segment_trigger_once(self):
        for loss, expected in ((0, 65), (100, 65)):
            b, u, v = battle(718)
            v.stages['spa'] = 4
            souls.start(b, u, v)
            c = cast(u, v, raw=320, damage=loss, hits=4)
            souls.after_attack(b, c)
            souls.used(b, c)
            self.assertEqual(v.hp, 1200 - expected)
            for flag in ('invalid', 'missed', 'bonus'):
                souls.used(b, cast(u, v, raw=320, **{flag: True}))
            self.assertEqual(v.hp, 1200 - expected)

    def test_722_failed_paralysis_next_two_attacks_roll_once_each(self):
        b, u, v = battle(722, seed=1)  # .134 succeeds, .847 fails.
        u.hp = 200
        v.resist['麻痹'] = 100
        souls.finish(b, u, v)
        souls.used(b, cast(u, v, attack=False))
        self.assertFalse(b.rng.draws)
        for index, expected in enumerate((True, False, False), 1):
            with self.subTest(index=index):
                souls.used(b, cast(u, v, hits=4, damage=80))
                self.assertEqual('焚烬' in v.status, expected)
                b.cleanse(v)
                self.assertEqual(len(b.rng.draws), min(2, index))

    def test_722_invalid_spends_priority_without_ailment_draw(self):
        b, u, v = battle(722)
        v.give('免异常', 1)
        u.hp = 10
        souls.finish(b, u, v)
        for flag in ('invalid', 'missed'):
            souls.used(b, cast(u, v, **{flag: True}))
        self.assertFalse(b.rng.draws)
        self.assertFalse(u.charges['格劳恩斯·攻击余次'])

    def test_2093_thunder_at_use_including_invalid_and_no_double_check(self):
        for flag in ({}, {'invalid': True}, {'missed': True}):
            b, u, v = battle(2093)
            v.hp = 1100
            souls.start(b, u, v)
            souls.use(b, u, v, cast(u, v, attack=False))
            self.assertFalse(u.status)
            c = cast(u, v, **flag)
            souls.use(b, u, v, c)
            self.assertEqual(u.status['雷解'], 4)
            self.assertTrue(souls.blocks_status(b, u, v, '麻痹'))
            self.assertFalse(souls.blocks_status(b, u, v, '焚烬'))
            souls.prepare(b, c)
            self.assertFalse(v.status)
            self.assertEqual(u.charges['九劫之痕'], 1)

    def test_2093_only_paired_layers_survive_switch(self):
        for reason in ('主动', '驱逐'):
            for thunder, flame in ((3, 1), (2, 3), (0, 1), (1, 0)):
                b, u, v = battle(2093)
                u.charges.update(九劫之痕=thunder, 百炼之炎=flame)
                self.assertEqual(souls.blocks_status(b, u, v, '焚烬'), bool(flame))
                self.assertFalse(souls.blocks_status(b, u, v, '烧伤'))
                souls.leave(b, u, v, reason)
                u.reset_field()
                u.entries += 1
                souls.enter(b, u, v)
                self.assertEqual((u.charges['九劫之痕'], u.charges['百炼之炎']),
                                 (min(thunder, flame),) * 2)

    def test_2093_immunity_queries_are_pure_and_deaths_do_not_store_layers(self):
        b, u, v = battle(2093)
        u.charges.update(九劫之痕=2, 百炼之炎=3)
        handler = trial_souls.get_hook(b, u, 'blocks_status')
        before = b.snapshot()
        for status in ('麻痹', '焚烬', '烧伤', '雷解', '睡眠'):
            self.assertEqual(handler(b, u, v, status), status in ('麻痹', '焚烬'))
        self.assertEqual(before, b.snapshot())
        self.assertFalse(b.rng.draws)
        u.hp = 0
        for reason in ('阵亡', '献祭'):
            souls.leave(b, u, v, reason)
        self.assertFalse(u.memory['格劳恩斯·保留组数'])
        self.assertFalse(handler(b, u, v, '麻痹'))

    def test_2093_weak_effect_is_one_true_packet_before_end_conversion(self):
        for weak in ('中毒', '流血', '沉默', '冻伤'):
            b, u, v = battle(2093)
            u.charges['九劫之痕'] = 3
            u.status.update({weak: 4, '烧伤': 2, '麻痹': 2})
            original = u.status.copy()
            v.cover, v.shield = 50, 60
            c = cast(u, v, damage=103, raw=400, hits=3, hit_muted=True)
            souls.after_attack(b, c)
            souls.after_attack(b, c)
            souls.used(b, c)
            self.assertEqual((v.hp, v.cover, v.shield), (1139, 50, 60))
            self.assertEqual(u.status, original)
            events = b.ledger.report(b)['events']
            self.assertEqual([(e['kind'], e['loss']) for e in events], [('真实', 61)])
            souls.turn_end(b, u, v)
            self.assertEqual(u.status, {'麻痹': 2, '雷解': 5})

    def test_2093_native_thunder_is_not_duplicated_and_no_layer_means_no_effect(self):
        for layers, status, loss in ((0, '中毒', 0), (1, '麻痹', 0), (1, '星哲', 0),
                                     (1, '雷解', 60), (1, '中毒', 60)):
            b, u, v = battle(2093)
            u.charges['九劫之痕'] = layers
            u.status[status] = 2
            if status == '雷解':
                u.status['中毒'] = 2
            b.after_use(cast(u, v, damage=100))
            self.assertEqual(v.hp, 1200-loss)

    def test_2093_weak_effect_checks_current_pair_and_ailment_at_attack_end(self):
        b, u, v = battle(2093)
        u.charges['九劫之痕'] = 1
        u.status['中毒'] = 2
        for flags in ({'missed': True}, {'invalid': True}, {'bonus': True}, {'attack': False}):
            souls.after_attack(b, cast(u, v, damage=100, **flags))
        souls.after_attack(b, cast(u, v, raw=100, damage=0))
        c = cast(u, v, damage=100)
        souls.prepare(b, c)
        b.cleanse(u)
        souls.after_attack(b, c)
        u.status['中毒'] = 2
        v.entries += 1
        souls.after_attack(b, c)
        c = cast(u, v, damage=100)
        v.hp = 0
        souls.after_attack(b, c)
        self.assertFalse(b.ledger.report(b)['events'])

    def test_2093_a_post_hit_reaction_cannot_grant_retroactive_thunder(self):
        for native, expected in ((True, 60), (False, 0)):
            b, u, v = battle(2093)
            u.charges['九劫之痕'] = 1
            if native:
                u.status.update(雷解=3, 中毒=2)
            c = cast(u, v, damage=100)
            souls.prepare(b, c)

            def react(*_):
                u.status.pop('雷解', None)
                u.status['中毒'] = 2

            with patch.object(b, 'on_attacked', side_effect=react):
                b.after_use(c)
            self.assertEqual(v.hp, 1200-expected)

    def test_2093_attribute_restriction_after_heal_refreshes_on_the_target(self):
        b, u, v = battle(2093)
        key = '格劳恩斯·属性限制'
        u.hp, v.hp = 500, 800
        v.status['麻痹'] = 3
        souls.after_turn(b, u, v)
        self.assertEqual((u.hp, v.charges[key], u.charges[key]), (900, 2, 0))
        self.assertFalse(u.charges['格劳恩斯·攻击余次'])
        for _ in range(2):
            souls.after_turn(b, u, v)
            self.assertEqual(v.charges[key], 2)
        v.spend(key)
        u.status['雷解'] = 4
        souls.after_turn(b, u, v)
        self.assertEqual(v.charges[key], 1)
        b.switch(0, 1)
        self.assertEqual(v.charges[key], 1)
        b.switch(1, 1)
        self.assertFalse(v.charges[key] or b.front(1).charges[key])

    def test_2093_restriction_ignores_tie_thunder_dead_and_displaced_foe(self):
        for case in ('tie', 'thunder', 'dead', 'displaced'):
            b, u, v = battle(2093)
            if case != 'tie':
                v.hp = 500
            if case == 'thunder':
                u.status['雷解'] = 3
            if case == 'dead':
                v.hp = 0
            if case == 'displaced':
                b.switch(1, 1)
            souls.after_turn(b, u, v)
            self.assertFalse(v.charges['格劳恩斯·属性限制'])
            self.assertFalse(b.front(1).charges['格劳恩斯·属性限制'])

    def test_2093_charges_do_not_require_enemy_use_or_consume_priority_on_preview(self):
        for used in (0, 1):
            b, u, v = battle(2093)
            v.temp['使用技能'] = used
            v.hp = 1100
            souls.start(b, u, v)
            c = cast(u, v)
            for _ in range(2):
                self.assertEqual(souls.priority_bonus(b, u, c.id), 1)
            self.assertFalse(u.charges)
            souls.use(b, u, v, c)
            self.assertEqual(u.charges['九劫之痕'], 1)
            u.hp = 500
            v.resist['麻痹'] = 100
            souls.finish(b, u, v)
            self.assertEqual(u.charges['百炼之炎'], 1)
            b.cleanse(u)
            u.hp = 1200
            souls.after_turn(b, u, v)
            self.assertEqual(v.charges['格劳恩斯·属性限制'], 2)
            self.assertEqual(v.temp['使用技能'], used)

    def test_722_752_1209_restore_prior_bonus_after_forced_return_before_used(self):
        for mark in (722, 752, 1209):
            b, u, v = battle(mark)
            v.hp = 900
            souls.start(b, u, v)
            u.temp['增伤'] = .25
            old = cast(u, v)
            souls.prepare(b, old)
            self.assertGreater(u.temp['增伤'], .25)
            b.switch(0, 1, entering=True)
            b.switch(0, 0, entering=True)
            souls.used(b, old)
            self.assertEqual(u.temp['增伤'], .25)

    def test_752_1209_use_snapshots_before_drain_without_overwriting_purge(self):
        for mark in (752, 1209):
            b, u, v = battle(mark)
            u.hp = 1199
            c = cast(u, v, hits=3)
            souls.use(b, u, v, c)
            self.assertEqual((u.hp, v.hp, u.value('无视强化')), (1200, 1000, 1))
            b.purge(u)
            souls.prepare(b, c)
            self.assertEqual((c.multiplier, v.hp, u.value('无视强化')), (1.25, 1000, 0))
            self.assertEqual(len([e for e in b.ledger.report(b)['events'] if e['kind'] == '固定']), 1)

    def test_752_1209_drain_on_status_miss_and_invalid_respects_fixed_cover(self):
        for mark in (752, 1209):
            for flags in ({'attack': False}, {'invalid': True}, {'missed': True}):
                b, u, v = battle(mark)
                v.resist['固定'] = 25
                v.cover = 20
                souls.use(b, u, v, cast(u, v, **flags))
                self.assertEqual((v.hp, v.cover), (1070, 0))
                self.assertEqual(bool(u.value('无视强化')), flags.get('attack', True))
                self.assertFalse(b.rng.draws)

    def test_752_1209_stale_bonus_and_ko_no_retarget(self):
        for mark in (752, 1209):
            b, u, v = battle(mark)
            old = cast(u, v)
            v.entries += 1
            souls.use(b, u, v, old)
            souls.use(b, u, v, cast(u, v, bonus=True))
            self.assertEqual(v.hp, 1200)
            u.hp, v.hp = 300, 50
            c = cast(u, v)
            souls.use(b, u, v, c)
            self.assertEqual((u.hp, v.hp), (350, 0))
            b.resolve_ko()
            spare = b.front(1)
            self.assertIsNot(spare, v)
            before = spare.hp
            souls.use(b, u, spare, c)
            souls.prepare(b, c)
            self.assertEqual((spare.hp, u.temp['增伤']), (before, 0))

    def test_782_on_attack_zero_damage_or_converted_status(self):
        for convert in (False, True):
            b, u, v = battle(782)
            v.hp -= 1
            v.give('先制', 2)
            if convert:
                b.party[v.side]['星执'] = '焚烬'
            souls.start(b, u, v)
            u.hp = 100
            souls.on_attack(b, u, v, cast(v, u, hits=3, raw=220))
            self.assertEqual(v.attempts, [])
            self.assertEqual(u.attempts, [('焚烬', 1)])
            self.assertEqual(v.value('先制'), int(not convert))
            self.assertEqual('焚烬' in v.status, not convert)
            self.assertEqual(v.status.get('焚烬'), None if convert else 3)

    def test_782_threshold_and_no_reaction_after_departure(self):
        b, u, v = battle(782)
        souls.start(b, u, v)
        souls.on_attack(b, u, v, cast(v, u))
        self.assertFalse(v.status)
        v.hp -= 1
        souls.start(b, u, v)
        c = cast(v, u)
        b.switch(0, 1)
        b.switch(0, 0)
        souls.on_attack(b, u, v, c)
        souls.on_attack(b, u, v, cast(v, u))
        self.assertFalse(v.status)

    def test_782_lethal_clamp_valid_for_residual_turn_once_only(self):
        for kind in ('攻击', '属性', '固定', '百分比', '真实'):
            b, u, v = battle(782)
            c = cast(v, u, attack=kind == '攻击') if kind in ('攻击', '属性') else None
            u.hp = 200
            for p in (u, v):
                p.give('先制', 3)
                p.give('必暴', 1, removable=False)
                p.stages.update(spa=2, atk=-1)
            v.temp['使用技能'] = 1
            self.assertIsNone(souls.lethal_damage(b, u, v, kind, 199, c))
            self.assertEqual(souls.lethal_damage(b, u, v, kind, 200, c), 199)
            self.assertEqual(v.status['烧伤'], 3)
            for p in (u, v):
                self.assertEqual((p.up, p.down, p.value('先制'), p.value('必暴')), (0, 1, 0, 1))
            u.hp = 1
            v.acted = True
            v.give('先制', 1)
            self.assertEqual(souls.lethal_damage(b, u, v, '真实', 999, None), 0)
            self.assertTrue(v.value('先制'))
            self.assertEqual(u.attempts, [('烧伤', 2)])
            u.turn += 1
            u.reset_turn()
            v.acted = False
            self.assertIsNone(souls.lethal_damage(b, u, v, kind, 1, c))

    def test_782_no_first_rescue_outside_enemy_use_or_on_bonus(self):
        b, u, v = battle(782)
        u.hp = 10
        self.assertIsNone(souls.lethal_damage(b, u, v, '固定', 100, None))
        v.temp['使用技能'] = 1
        v.acted = True
        self.assertIsNone(souls.lethal_damage(b, u, v, '真实', 100, None))
        v.acted = False
        self.assertIsNone(souls.lethal_damage(b, u, v, '攻击', 100, cast(v, u, bonus=True)))
        self.assertFalse(v.status)

    def test_782_stale_or_invalid_attack_cannot_consume_first_rescue(self):
        b, u, v = battle(782)
        old = cast(v, u)
        v.entries += 1
        v.temp['使用技能'] = 1
        for c in (old, cast(u, v), cast(v, u, missed=True), cast(v, u, invalid=True)):
            self.assertIsNone(souls.lethal_damage(b, u, v, '攻击', u.hp, c))
        self.assertFalse(u.memory['艾恩斯·已触发'])
        self.assertEqual(souls.lethal_damage(b, u, v, '攻击', u.hp, cast(v, u)), u.hp - 1)

    def test_782_attribute_hit_requires_current_cast_and_ignores_non_damage(self):
        b, u, v = battle(782)
        v.temp['使用技能'] = 1
        old = cast(v, u, attack=False)
        u.entries += 1
        for c in (old, cast(u, v, attack=False), cast(v, u, attack=False, invalid=True),
                  cast(v, u, attack=False, missed=True), cast(v, u, attack=False, bonus=True)):
            self.assertIsNone(souls.lethal_damage(b, u, v, '属性', 1400, c))
        for kind in ('消耗', '扣除体力', '直接击败'):
            self.assertIsNone(souls.lethal_damage(b, u, v, kind, 1400, None))
        self.assertFalse(u.memory['艾恩斯·已触发'])
        c = cast(v, u, attack=False)
        self.assertEqual(souls.lethal_damage(b, u, v, '属性', 1400, c), u.hp-1)

    def test_782_29246_attribute_damage_dispatch_not_an_attack_reaction(self):
        # 2388 adds attribute damage. This checks its final incoming packet,
        # separate from computing the attribute multiplier in the engine.
        b = Battle([3467], [3741], experimental=True, rules_version=4)
        u, v = b.front(0), b.front(1)
        c = Cast(v, u, v.skills[29246], first=True)
        self.assertFalse(c.move.attack)
        self.assertIsNone(trial_souls.get_hook(b, u, 'lethal_damage'))
        b.rules_version = 5
        v.temp['使用技能'] = 1
        u.hp = 100
        handler = trial_souls.get_hook(b, u, 'lethal_damage')
        self.assertEqual(handler(b, u, v, '属性', 100, c), 99)
        souls.on_attack(b, u, v, c)
        self.assertEqual(u.attempts, [('烧伤', 2)])

    def test_782_floor_applies_per_segment_with_single_retaliation_and_expires_on_leave(self):
        b, u, v = battle(782)
        u.hp, v.temp['使用技能'] = 70, 1
        for amount, expected in ((40, 40), (30, 29), (20, 0)):
            c = cast(v, u)
            adjusted = souls.lethal_damage(b, u, v, '攻击', amount, c)
            self.assertEqual(b.damage(v, u, amount if adjusted is None else adjusted, '攻击', cast=c),
                             expected)
        self.assertEqual((u.hp, u.attempts), (1, [('烧伤', 2)]))
        v.acted = True
        self.assertEqual(souls.lethal_damage(b, u, v, '真实', 500, None), 0)
        b.switch(0, 1)
        b.switch(0, 0)
        v.acted = False
        self.assertIsNone(souls.lethal_damage(b, u, v, '真实', 500, None))

    def test_804_1736_sleep_uses_whole_raw_before_reduction(self):
        for mark in (804, 1736):
            for raw in (299, 300, 301):
                b, u, v = battle(mark)
                souls.start(b, u, v)
                u.hp = 1
                souls.on_attack(b, u, v, cast(v, u, raw=raw, damage=0, hits=3))
                self.assertEqual(v.status.get('睡眠'), 3 if raw < 300 else None)
                self.assertEqual(len(u.attempts), int(raw < 300))

    def test_10713_landed_multi_hit_with_full_shield_dispatches_once(self):
        # Scope the existing attack event to this soul only. The real formula
        # rolls two hits below 300 together, or three totalling at least 300.
        for mark in (782, 804, 1736):
            for seed in (1, 5):
                owner = dict(uid=souls.MARKS[mark][0], soul=mark, panel={'hp': 1200})
                foe = dict(uid=4766, moves=[10713, 29045, 29046, 37910], panel={'hp': 1000})
                b = Battle([owner], [foe], seed=seed, rules_version=5, experimental=True)
                u, v = b.front(0), b.front(1)
                u.shield = 999
                hook = trial_souls.get_hook(b, u, 'on_attack')
                with patch.object(registry, 'on_attack', side_effect=lambda b, c: hook(b, u, v, c)) as on_hit:
                    c = b.execute(v, 10713, True)
                on_hit.assert_called_once_with(b, c)
                self.assertEqual((c.hits, c.damage), (2 if seed == 1 else 3, 0))
                self.assertEqual(c.raw < 300, seed == 1)
                expected = [('焚烬', 1)] if mark == 782 else ([('睡眠', 1)] if seed == 1 else [])
                self.assertEqual(u.attempts, expected)

    def test_no_on_attack_reaction_on_wrong_target_dead_invalid_miss_or_bonus(self):
        for mark in (782, 804, 1736):
            b, u, v = battle(mark)
            v.hp = 900
            souls.start(b, u, v)
            for flags in ({'invalid': True}, {'missed': True}, {'attack': False}, {'bonus': True}):
                souls.on_attack(b, u, v, cast(v, u, raw=10, **flags))
            souls.on_attack(b, u, v, cast(v, b.teams[0][1], raw=10))
            u.hp = 0
            souls.on_attack(b, u, v, cast(v, u, raw=10))
            self.assertFalse(u.attempts or v.status)
