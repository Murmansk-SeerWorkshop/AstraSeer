"""Direct rule-5 branches, isolated from both old and future trial dispatch."""
import unittest
from unittest.mock import patch

from pvp.engine import Battle
from pvp.state import CONTROL, WEAK, Cast
from pvp import registry, trial_effects, soul_group_a as hooks, soul_group_a_tail as group
from pvp.trial_souls import get_hook


def battle(mark, *, enemies=(2724,)):
    uid = group.MARKS[mark][0]
    b = Battle([dict(uid=uid, soul=mark, panel={'hp': 901}), 3022],
               [dict(uid=i, panel={'hp': 1200}) for i in enemies],
               experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def cast(u, v, *, attack=True, **options):
    move = next(m for m in u.skills.values() if m.attack == attack)
    return Cast(u, v, move, True, **options)


class Sarika(unittest.TestCase):
    @unittest.skipUnless(hasattr(trial_effects, 'events'), '当前引擎尚无受击事件')
    def test_15966_real_segments_compare_the_sum_once_including_exact_thresholds(self):
        for sid, limit in ((928, 350), (1474, 340)):
            for stat, red in ((1100, 337), (1110, 340), (1145, 350), (1160, 354)):
                with self.subTest(mark=sid, attack=stat):
                    b = Battle([dict(uid=3637, soul=sid, panel={'hp': 5000})],
                               [dict(uid=3056, panel={'hp': 5000, 'atk': stat, 'spa': stat},
                                     moves=[15966, 24779, 24780, 19368])],
                               experimental=True, rules_version=4, audit=True, seed=1)
                    b.rules_version = 5  # Isolate the reaction from opening stat changes.
                    u, v = b.front(0), b.front(1)
                    v.give('必中', 1)
                    c = b.execute(v, 15966, True)
                    self.assertEqual((c.hits, c.damage), (3, red))
                    tail = ['恢复'] if red > limit else ['百分比'] if red < limit else []
                    report = b.ledger.report(b)
                    self.assertEqual([e['kind'] for e in report['events']], ['攻击']*3+tail)
                    self.assertTrue(all(e['loss'] < limit for e in report['events'][:3]))
                    self.assertEqual(u.hp, u.maxhp if red > limit else u.maxhp-red)
                    self.assertEqual(v.hp, v.maxhp-red//2 if red < limit else v.maxhp)
                    self.assertTrue(all(row['residual'] == 0 for row in report['net']))

    def test_whole_hit_threshold_and_exact_half_against_resistance(self):
        for sid, threshold in ((928, 350), (1474, 340)):
            for delta in (-1, 0, 1):
                with self.subTest(sid=sid, delta=delta):
                    b, u, v = battle(sid)
                    b.set_hp(u, 300, '消耗')
                    u.give('禁疗', 1)
                    v.resist.update({'固定': 100, '百分比': 20})
                    hit = cast(v, u, damage=threshold+delta, hits=3, raw=700)
                    get_hook(b, u, 'on_attack')(b, u, v, hit)
                    loss = (threshold-1)//2 * 80//100 if delta < 0 else 0
                    self.assertEqual((u.hp, v.hp), (901 if delta > 0 else 300, 1200-loss))
                    report = b.ledger.report(b)
                    self.assertTrue(all(n['residual'] == 0 for n in report['net']))
                    self.assertEqual(len(report['events']), 1+int(delta != 0))

    def test_reduced_healing_and_no_counter_for_invalid_bonus_stale_or_lethal_hits(self):
        b, u, v = battle(1474)
        u.hp = 200
        u.give('受疗降低', 1, 50)
        hooks.on_attack(b, u, v, cast(v, u, damage=341))
        self.assertEqual(u.hp, 200+u.maxhp//2)
        for fields in (dict(bonus=True), dict(attack=False), dict(invalid=True), dict(missed=True)):
            hooks.on_attack(b, u, v, cast(v, u, damage=250, **fields))
        hooks.on_attack(b, u, v, cast(v, u, damage=0))
        stale = cast(v, u, damage=250)
        v.entries += 1
        hooks.on_attack(b, u, v, stale)
        u.hp = 0
        hooks.on_attack(b, u, v, cast(v, u, damage=500))
        hooks.on_attack(b, u, v, cast(v, u, damage=250))
        self.assertEqual((u.hp, v.hp), (0, 1200))

    def test_defenses_and_speed_only(self):
        for mark in (928, 1474):
            with self.subTest(mark=mark):
                b, u, v = battle(mark)
                group.start(b, u, v)
                for key in u.stages:
                    amount = int(key in ('def', 'spd', 'spe'))
                    self.assertEqual((u.stages[key], v.stages[key]), (amount, -amount))

    def test_immunity_and_stage_caps_are_independent(self):
        for mark in (928, 1474):
            with self.subTest(mark=mark):
                b, u, v = battle(mark)
                u.stages['def'] = 6
                v.give('免弱化', 1)
                group.start(b, u, v)
                self.assertEqual((u.stages['def'], u.stages['spd'], v.down), (6, 1, 0))
                v.effects.clear()
                v.hp = 0
                group.start(b, u, v)
                self.assertEqual((u.stages['spd'], v.down), (2, 0))


class Demon(unittest.TestCase):
    def test_zero_red_damage_on_actual_use_includes_invalid_miss_and_absorbed(self):
        for case in ('封攻', '未中', '护盾', '属性', '停动'):
            with self.subTest(case=case):
                b = Battle([3683], [3389], experimental=True, rules_version=5, seed=2, audit=True)
                u, v = b.front(0), b.front(1)
                v.status.clear()
                if case == '未中':
                    v.temp['闪避'] = 1
                elif case == '护盾':
                    v.shield = 9000
                elif case != '属性':
                    u.give(case, 1)
                mid = (next(m.id for m in u.skills.values() if m.attack and not m.sure)
                       if case == '未中' else 26302 if case == '属性' else 32393)
                c = b.execute(u, mid, True)
                if case == '停动':
                    self.assertIsNone(c)
                else:
                    self.assertEqual(c.damage, 0)
                    self.assertEqual((c.invalid, c.missed), (case == '封攻', case == '未中'))
                self.assertFalse(u.value('魔尊强攻'))
                u.turn += 1
                self.assertEqual(u.value('魔尊强攻'), int(case not in ('属性', '停动')))

    def test_positive_multihit_does_not_repeat_low_damage_branch_in_used(self):
        b, u, v = battle(968)
        b.after_use(cast(u, v, damage=279, hits=3))
        rules = b.ledger.report(b)['rules']
        self.assertEqual(sum(r['name'] == '试验·魂印·下回合攻击先制与必暴' for r in rules), 1)

    def test_first_control_later_random_and_immunity(self):
        b, u, v = battle(968)
        with patch.object(b.rng, 'choice', side_effect=('疲惫', '中毒', '烧伤')) as choose:
            group.enter(b, u, v)
            choose.assert_called_once_with(CONTROL)
            self.assertEqual(v.status, {'疲惫': 2})
            u.entries = 2
            group.enter(b, u, v)
            self.assertEqual(tuple(choose.call_args.args[0]), (*CONTROL, *sorted(WEAK)))
            self.assertEqual(v.status['中毒'], 2)
            v.give('免异常', 1)
            group.after_attack(b, cast(u, v, damage=281))
            self.assertNotIn('烧伤', v.status)
            self.assertEqual(choose.call_count, 3)
            v.hp = 0
            group.enter(b, u, v)
            group.after_attack(b, cast(u, v, damage=281))
            self.assertEqual(choose.call_count, 3)

    def test_above_but_not_at_threshold_attempts_an_ailment(self):
        b, u, v = battle(968)
        state = b.rng.getstate()
        for fields in (dict(damage=0), dict(damage=280), dict(damage=281, invalid=True),
                       dict(damage=279, missed=True), dict(damage=281, attack=False)):
            group.after_attack(b, cast(u, v, **fields))
        self.assertEqual((u.effects, v.status, b.rng.getstate()), ({}, {}, state))
        group.after_attack(b, cast(u, v, damage=281))
        self.assertEqual(len(v.status), 1)
        self.assertIn(next(iter(v.status)), set(CONTROL) | WEAK)

    def test_one_turn_attack_priority_and_crit_pure_preview(self):
        b, u, v = battle(968)
        group.after_attack(b, cast(u, v, damage=279))
        for turn, expected in ((1, 0), (2, 1), (3, 0)):
            b.turn = u.turn = turn
            u.reset_turn()
            for attack in (False, True):
                c = cast(u, v, attack=attack)
                before = b.snapshot(), b.rng.getstate()
                value = expected if attack else 0
                for _ in range(2):
                    self.assertEqual(group.priority_bonus(b, u, c.id), value)
                self.assertEqual((b.snapshot(), b.rng.getstate()), before)
                group.prepare(b, c)
                self.assertEqual(c.crit, bool(value))


class Hakensa(unittest.TestCase):
    @unittest.skipUnless(hasattr(trial_effects, 'events'), '当前引擎尚无攻击增伤查询')
    def test_1756_actual_formula_and_repeated_previews_share_only_the_current_attack(self):
        for mark, rate in ((999, 0), (1756, .2)):
            with self.subTest(mark=mark):
                b = Battle([dict(uid=3724, soul=mark)], [dict(uid=3022, panel={'hp': 10000})],
                           experimental=True, rules_version=5, audit=True, seed=4)
                u, v = b.front(0), b.front(1)
                c = Cast(u, v, u.skills[32587], True)
                before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
                for _ in range(3):
                    self.assertEqual(registry.damage_bonus(b, c), rate)
                self.assertEqual((b.snapshot(), b.rng.getstate(), b.ledger.report(b)), before)
                result = b.execute(u, c.id, True)
                self.assertAlmostEqual(result.multiplier, 1+rate)
                self.assertEqual(u.temp['增伤'], 0)
                self.assertEqual(registry.damage_bonus(b, Cast(u, v, c.move, True, bonus=True)), 0)

    def test_1756_first_entry_after_37460_ignores_vanished_dragon_and_non_dragon(self):
        for uid in (3524, 4500):
            with self.subTest(uid=uid):
                b = Battle([4661, 3724], [dict(uid=uid, panel={'hp': 100}), 3637],
                           experimental=True, rules_version=5, seed=1, audit=True,
                           inventory=[{}, {300751: 1}])
                gone = b.front(1)
                b.step(37460, 'item:300751')
                self.assertEqual((gone.memory['消逝'], gone.hp, gone.maxhp), (1, 0, 0))
                self.assertEqual(b.front(1).uid, 3637)
                b.step('switch:1', 32175)
                u = b.front(0)
                self.assertEqual((u.soul, u.entries, u.memory['黯龙余恨']), (1756, 1, 0))
                self.assertEqual(u.memory['堕龙残怨'], 3)
                self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_1756_vanished_slot_cannot_double_a_remaining_dragon(self):
        b, u, v = battle(1756, enemies=(3022, 3724, 2724))
        gone = b.teams[1][1]
        # 3809 is outside the trial roster. Isolate its exceptional multiplier.
        gone.uid, gone.out, gone.memory['消逝'] = 3809, True, 1
        b.limit_hp(gone, 0)
        group.enter(b, u, v)
        self.assertEqual(u.memory['黯龙余恨'], 10)

    def test_use_deals_fixed_damage_before_accuracy_once_for_whole_attack(self):
        for sid, layers, expected in ((999, 0, 72), (1756, 3, 60), (1756, 0, 0)):
            with self.subTest(sid=sid, layers=layers):
                b, u, v = battle(sid)
                b.turn = u.turn = v.turn = 4
                u.memory['堕龙残怨'] = layers
                v.resist['固定'] = 25
                v.cover = 10
                u.give('封攻', 1)
                use = get_hook(b, u, 'use')
                use(b, u, v, cast(u, v, attack=False))
                use(b, u, v, cast(u, v, bonus=True))
                stale = cast(u, v)
                v.entries += 1
                use(b, u, v, stale)
                self.assertEqual((v.hp, v.cover), (1200, 10))
                c = cast(u, v, hits=3)
                use(b, u, v, c)
                c.invalid = True
                b.after_use(c)
                self.assertEqual(v.hp, 1200-max(0, expected*75//100-10))
                fixed = [r for r in b.ledger.report(b)['events'] if r['kind'] == '固定']
                self.assertEqual([r['raw'] for r in fixed], [expected] if expected else [])

    def test_skill_2056_owns_fifth_ko_and_soul_observes_shared_layers_once(self):
        b, u, v = battle(1756)
        # The skill handler has awarded six layers, leaving two free slots.
        # A second soul-level verdict must not pay the heal or reward again.
        u.memory.update(黯龙余恨=42, 堕龙残怨=6)
        u.hp, v.hp = 200, 0
        hooks.verdict(b, Cast(u, v, u.skills[36745], True), True)
        self.assertEqual((u.hp, u.memory['黯龙余恨']), (200, 42))
        b.turn = 15
        group.start(b, u, v)
        self.assertEqual(u.memory['堕龙残怨'], 8)
        u.reset_field()
        self.assertEqual(u.memory['黯龙余恨'], 42)

    def test_first_entry_counts_both_dragon_types_and_fallen_slots_once(self):
        b, u, v = battle(1756, enemies=(2724, 3022, 3724))
        b.teams[1][1].hp = 0
        b.teams[1][1].out = True
        group.enter(b, u, v)
        self.assertEqual(u.memory['黯龙余恨'], 20)
        b.turn = 8
        group.start(b, u, v)
        self.assertEqual(u.memory['堕龙残怨'], 8)
        u.reset_field()
        u.entries += 1
        group.enter(b, u, v)
        self.assertEqual((u.memory['黯龙余恨'], u.memory['堕龙残怨']), (20, 8))
        b.turn = 45
        group.start(b, u, v)
        self.assertEqual((u.memory['黯龙余恨'], u.memory['堕龙残怨']), (20, 30))

    def test_dragon_cap_and_ordinary_damage_bonus_per_segment(self):
        b, u, v = battle(1756, enemies=(3022, 3724, 4186, 4288, 4618, 4712))
        group.enter(b, u, v)
        group.start(b, u, v)
        self.assertEqual((u.memory['黯龙余恨'], u.memory['堕龙残怨']), (50, 0))
        u.temp['增伤'] = .25
        group.prepare(b, cast(u, v, attack=False))
        group.prepare(b, cast(u, v, invalid=True))
        self.assertEqual(u.temp['增伤'], .25)
        c = cast(u, v)
        hooks.prepare(b, c)
        hooks.used(b, c)
        self.assertEqual(u.temp['增伤'], .25)
        read = get_hook(b, u, 'damage_bonus')
        before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
        for _ in range(3):
            self.assertEqual(read(b, u, v, c), 1)
            self.assertEqual(read(b, u, v, cast(u, v)), 1)
        self.assertEqual((b.snapshot(), b.rng.getstate(), b.ledger.report(b)), before)
        for flags in (dict(invalid=True), dict(missed=True), dict(bonus=True), dict(attack=False)):
            self.assertIsNone(read(b, u, v, cast(u, v, **flags)))
        v.entries += 1
        self.assertIsNone(read(b, u, v, c))
        u.memory['黯龙余恨'] = 17
        self.assertAlmostEqual(read(b, u, v, cast(u, v)), .34)
        for version in range(1, 5):
            b.rules_version = version
            self.assertIsNone(read(b, u, v, cast(u, v)))
        b, u, v = battle(999, enemies=(3022,))
        group.enter(b, u, v)
        group.start(b, u, v)
        group.prepare(b, cast(u, v))
        self.assertIsNone(hooks.damage_bonus(b, u, v, cast(u, v)))
        self.assertEqual((u.memory['黯龙余恨'], u.memory['堕龙残怨'], u.temp['增伤']), (0, 0, 0))

    def test_heal_and_percentage_based_on_actual_gain(self):
        for mark in (999, 1756):
            with self.subTest(mark=mark):
                b, u, v = battle(mark)
                b.set_hp(u, 800, '消耗')
                u.give('禁疗', 1)  # Only skill healing is blocked.
                v.resist['百分比'] = 10
                group.finish(b, u, v)
                self.assertEqual((u.hp, v.hp), (901, 1110))
                report = b.ledger.report(b)
                self.assertEqual(report['events'][-1]['raw'], 101)
                self.assertTrue(all(n['residual'] == 0 for n in report['net']))
                b.set_hp(u, 400, '消耗')
                u.give('受疗降低', 1, 50)
                group.finish(b, u, v)
                self.assertEqual((u.hp, v.hp), (550, 975))

    def test_equal_hp_strict_threshold_and_next_turn_priority(self):
        for mark, layers, gain, priority in (
                (999, 0, 0, 1), (1756, 30, 0, 1), (1756, 31, 300, 2)):
            for equal in (True, False):
                with self.subTest(mark=mark, layers=layers, equal=equal):
                    b, u, v = battle(mark)
                    u.hp, v.hp = 500, 500 if equal else 400
                    if layers:
                        u.memory['黯龙余恨'] = 20
                        u.memory['堕龙残怨'] = layers-20
                    group.finish(b, u, v)
                    self.assertEqual((u.hp, v.hp), (500+gain, (500 if equal else 400)-gain))
                    for turn in (1, 2, 3):
                        b.turn = u.turn = turn
                        u.reset_turn()
                        for mid in u.skills:
                            self.assertEqual(group.priority_bonus(b, u, mid),
                                             priority if turn == 2 and not equal else 0)

    def test_no_new_priority_after_heal_crosses_foe_and_no_dead_target_damage(self):
        b, u, v = battle(1756)
        u.memory['堕龙残怨'] = 31
        u.hp, v.hp = 400, 401
        group.finish(b, u, v)
        self.assertEqual((u.hp, v.hp), (700, 101))
        b.turn = u.turn = 2
        self.assertEqual(group.priority_bonus(b, u, 32587), 0)
        v.hp = 0
        group.finish(b, u, v)
        self.assertEqual((u.hp, v.hp), (901, 0))
        self.assertEqual(b.ledger.report(b)['events'][-1]['kind'], '恢复')
