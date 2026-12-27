"""Direct rule-five callbacks for the 3507–3550 trial owners."""
import unittest
from unittest.mock import patch

from pvp import Battle, soul_group_a as group, soul_group_a_late as souls, trial_souls
from pvp.state import Cast


def battle(mark, *, allies=(), foes=(), seed=1):
    # Keep opening effects isolated even after central registration.
    uid = souls.MARKS[mark][0]
    left = [dict(uid=uid, soul=mark, panel={'hp': 900})]
    right = [dict(uid=2724, panel={'hp': 900})]
    for team, bench in ((left, allies), (right, foes)):
        team.extend(dict(uid=i, panel={'hp': 900}) for i in bench)
    b = Battle(left, right, seed=seed, experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def cast(u, v, attack=True, **kwargs):
    move = next(m for m in u.skills.values() if bool(m.attack) == attack)
    return Cast(u, v, move, True, power=move.power, **kwargs)


class MoonShadow(unittest.TestCase):
    def test_priority_sampled_at_start_for_every_skill(self):
        for mark in (817, 1718):
            with self.subTest(mark=mark):
                b, u, v = battle(mark)
                souls.start(b, u, v)
                v.status['冰封'] = v.turn + 2
                for mid in u.skills:
                    self.assertEqual(souls.priority_bonus(b, u, mid), 1)
                b.turn += 1
                u.turn = v.turn = b.turn
                u.reset_turn()
                souls.start(b, u, v)
                v.status.clear()
                for mid in u.skills:
                    self.assertEqual(souls.priority_bonus(b, u, mid), 0)

    def test_landed_hit_includes_status_skills_and_zero_red_damage(self):
        for mark in (817, 1718):
            for attack in (False, True):
                with self.subTest(mark=mark, attack=attack):
                    b, u, v = battle(mark)  # first roll < .5
                    v.give('必中', 2)
                    u.hp = 100
                    souls.used(b, cast(u, v, attack))
                    self.assertIn('冰封', v.status)
                    self.assertTrue(v.value('必中'))
                    self.assertEqual((u.hp, v.hp), (100, 600 if attack else 900))

    def test_failed_freeze_purges_then_only_advanced_drains(self):
        for mark in (817, 1718):
            for failure in ('免异常', '转化', '概率'):
                with self.subTest(mark=mark, failure=failure):
                    b, u, v = battle(mark, seed=2 if failure == '概率' else 1)
                    v.give('必中', 2)
                    if failure == '免异常':
                        v.give('免异常', 2)
                    elif failure == '转化':
                        b.party[v.side]['星执'] = '冰封'
                    u.hp, v.cover = 100, 75
                    souls.used(b, cast(u, v))
                    self.assertNotIn('冰封', v.status)
                    self.assertFalse(v.value('必中'))
                    self.assertEqual((u.hp, v.hp), (325, 675) if mark == 1718 else (100, 900))

    def test_trigger_failure_does_not_cancel_independent_frozen_check(self):
        b, u, v = battle(817, seed=2)
        v.status['冰封'] = v.turn + 3
        v.give('先制', 2)
        souls.used(b, cast(u, v))
        self.assertEqual(v.hp, 600)
        self.assertFalse(v.value('先制'))

    def test_unconfirmed_cases_do_not_draw_or_attack_a_stale_target(self):
        for mark in (817, 1718):
            b, u, v = battle(mark)
            before = b.rng.getstate()
            for flag in ('missed', 'invalid', 'hit_muted'):
                souls.used(b, cast(u, v, **{flag: True}))
            c = cast(u, v)
            v.entries += 1
            souls.used(b, c)
            v.hp = 0
            souls.used(b, cast(u, v))
            self.assertEqual(b.rng.getstate(), before)
            self.assertFalse(v.status)


class Reinhardt(unittest.TestCase):
    def test_start_boost_grants_shield_without_deferred_drain(self):
        for mark, amount in ((828, 300), (1985, 400)):
            with self.subTest(mark=mark):
                b, u, v = battle(mark)
                u.shield = 400
                b.change(u, 1, ('acc',))
                souls.start(b, u, v)
                # Losing the stage by a debuff isn't a clear/steal event.
                b.change(u, -1, ('acc',))
                souls.finish(b, u, v)
                self.assertEqual((u.shield, v.hp), (400 + amount, 900))
                self.assertEqual(v.memory['留魂之蛊'], int(mark == 1985))

    def test_deferred_drain_uses_damage_after_cover_and_never_deletes_shield(self):
        for mark in (828, 1985):
            for shield, expected in ((0, 250), (200, 400), (700, 700)):
                with self.subTest(mark=mark, shield=shield):
                    b, u, v = battle(mark)
                    u.hp, u.shield, v.cover = 100, shield, 50
                    souls.start(b, u, v)
                    b.change(u, 1)
                    b.purge(u)
                    souls.finish(b, u, v)
                    self.assertEqual((u.hp, v.hp, u.shield), (350, 650, expected))
                    self.assertEqual(v.memory['留魂之蛊'], int(mark == 1985 and expected == 400))

    def test_no_stale_drain_on_return_or_on_a_fallen_opponent(self):
        for mark in (828, 1985):
            b, u, v = battle(mark)
            souls.start(b, u, v)
            u.reset_field()
            u.entries += 1
            souls.finish(b, u, v)
            self.assertEqual((u.shield, v.hp), (0, 900))
            souls.start(b, u, v)
            u.shield, v.hp = 400, 0
            souls.finish(b, u, v)
            self.assertEqual((u.shield, v.memory['留魂之蛊']), (400, 0))

    def test_positive_multiple_and_persistent_cap_only(self):
        b, u, v = battle(1985)
        souls.finish(b, u, v)
        self.assertFalse(v.memory['留魂之蛊'])
        v.memory['留魂之蛊'] = 3
        u.shield = 800
        souls.finish(b, u, v)
        v.reset_field()
        souls.finish(b, u, v)
        self.assertEqual(v.memory['留魂之蛊'], 4)

    def test_reflected_drain_cannot_plant_after_death(self):
        b, u, v = battle(1985)
        u.hp, u.shield = 200, 400
        v.give('弹粉', 1)
        souls.start(b, u, v)
        souls.finish(b, u, v)
        self.assertEqual((u.hp, u.shield, v.hp, v.memory['留魂之蛊']), (0, 400, 900, 0))

    def test_original_break_waits_for_end_of_enemy_use_then_reduces_whole_turn(self):
        b, u, v = battle(828)
        u.shield = 5
        c = cast(v, u)
        group.opponent_use(b, u, v, c)
        b.damage(v, u, 5, '攻击', cast=c)
        self.assertEqual((u.shield, v.hp), (0, 900))
        self.assertEqual(b.damage(v, u, 10, '攻击', cast=cast(v, u)), 10)
        b.trigger('opponent_used', u, c)
        self.assertEqual(v.hp, 600)
        u.reset_turn()
        group.opponent_use(b, u, v, cast(v, u, attack=False))
        group.opponent_use(b, u, v, cast(v, u, bonus=True))
        self.assertEqual(b.damage(v, u, 100, '攻击'), 100)
        # Glossary 476: the next use counts even if invalidated later.
        group.opponent_use(b, u, v, cast(v, u, invalid=True))
        u.give('减伤', 1, .25)
        for _ in range(2):
            self.assertEqual(b.damage(v, u, 100, '攻击'), 25)
        u.turn += 1
        u.reset_turn()
        group.opponent_use(b, u, v, cast(v, u))
        self.assertEqual(b.damage(v, u, 100, '攻击'), 100)

    def test_original_no_shield_no_loss_replenished_or_new_entry(self):
        for shield, left, reenter in ((0, 0, False), (300, 1, False), (10, 0, True)):
            with self.subTest(shield=shield, left=left, reenter=reenter):
                b, u, v = battle(828)
                u.shield = shield
                c = cast(v, u)
                group.opponent_use(b, u, v, c)
                u.shield = left
                u.entries += int(reenter)
                b.trigger('opponent_used', u, c)
                group.opponent_use(b, u, v, cast(v, u))
                self.assertEqual((v.hp, b.damage(v, u, 100, '攻击')), (900, 100-left))

    def test_advanced_break_is_immediate_but_reduction_waits_for_next_landed_attack(self):
        b, u, v = battle(1985)
        c = cast(v, u)
        group.opponent_use(b, u, v, c)
        group.shield_broken(b, u, v, '罩')
        self.assertEqual(v.hp, 900)
        group.shield_broken(b, u, v, '盾')
        self.assertEqual(v.hp, 600)
        self.assertIsNone(group.incoming_damage(b, u, v, '攻击', 100, cast(v, u)))
        group.on_attack(b, u, v, c)
        b.trigger('opponent_used', u, c)
        self.assertEqual(v.hp, 600)
        for opts in ({'invalid': True}, {'missed': True}, {'attack': False}, {'bonus': True}):
            c = cast(v, u, **opts)
            group.opponent_use(b, u, v, c)
            self.assertIsNone(group.incoming_damage(b, u, v, '攻击', 100, c))
            group.on_attack(b, u, v, c)
        u.reset_turn()
        c = cast(v, u)
        group.opponent_use(b, u, v, c)
        self.assertIsNone(group.incoming_damage(b, u, v, '百分比', 101, c))
        for segment in (c, cast(v, u)):
            self.assertEqual(group.incoming_damage(b, u, v, '攻击', 101, segment), 50)
        c.ignore_reduction = 1
        self.assertEqual(group.incoming_damage(b, u, v, '攻击', 101, c), 101)
        c.ignore_reduction = 0
        v.temp['减伤上限'] = 1
        self.assertEqual(group.incoming_damage(b, u, v, '攻击', 100, c), 70)
        group.on_attack(b, u, v, c)  # 466: a zero-loss attack counts.
        group.opponent_use(b, u, v, c)
        self.assertIsNone(group.incoming_damage(b, u, v, '攻击', 100, c))

    def test_rebreak_refreshes_next_attack_but_departure_drops_it(self):
        b, u, v = battle(1985)
        group.shield_broken(b, u, v, '盾')
        c = cast(v, u)
        group.opponent_use(b, u, v, c)
        group.shield_broken(b, u, v, '盾')
        group.on_attack(b, u, v, c)
        group.opponent_use(b, u, v, c)
        self.assertEqual(group.incoming_damage(b, u, v, '攻击', 100, c), 50)
        u.reset_field()
        b.enter(u)
        self.assertIsNone(group.incoming_damage(b, u, v, '攻击', 100, cast(v, u)))

    def test_one_barrier_per_clear_capped_and_persistent_compares_only_shields(self):
        b, u, v = battle(1985)
        group.boosts_cleared(b, u, v, {'acc': -1})
        self.assertEqual(u.shield, 0)
        for _ in range(5):
            group.boosts_cleared(b, u, v, {'acc': 1, 'spe': 2})
        self.assertEqual((u.shield, u.memory['封邪之嶂']), (2000, 4))
        u.reset_field()
        b.enter(u)
        u.shield, v.shield, v.cover = 50, 50, 70
        group.on_attack(b, u, v, cast(v, u))
        self.assertEqual(v.shield, 50)
        v.shield += 1
        group.on_attack(b, u, v, cast(v, u, missed=True))
        self.assertEqual(v.shield, 51)
        group.on_attack(b, u, v, cast(v, u))
        self.assertEqual((v.shield, v.cover), (0, 70))

    def test_after_extra_damage_strict_actual_loss_and_no_revive(self):
        for mark in (828, 1985):
            for kind in ('固定', '百分比', '真实'):
                with self.subTest(mark=mark, kind=kind):
                    b, u, v = battle(mark)
                    u.shield = 100
                    u.cover = 1 if kind != '真实' else 0
                    self.assertEqual(b.damage(v, u, 300+u.cover, kind), 300)
                    self.assertEqual(u.hp, 600)
                    self.assertEqual(b.damage(v, u, 301, kind), 301)
                    self.assertEqual(u.hp, 399 if mark == 1985 and kind != '真实' else 299)
                    b.damage(v, u, 900, kind)
                    self.assertEqual(u.hp, 0)

    def test_final_defeat_reduces_all_parasites_once_before_replacement(self):
        b, u, v = battle(1985, allies=(3507,), foes=(3541, 3507))
        p, q = b.teams[1][1:]
        v.memory['留魂之蛊'], p.memory['留魂之蛊'] = 1, 4
        u.hp = 0
        b.resolve_ko()
        self.assertEqual(b.front(0).uid, 3507)
        self.assertEqual([x.memory['留魂之蛊'] for x in (v, p, q)], [0, 3, 0])

    def test_1985_defeat_ignores_vanished_slots_but_keeps_fallen_units(self):
        b, u, v = battle(1985, allies=(3507,), foes=(3541, 3507))
        fallen, gone = b.teams[1][1:]
        for p in (fallen, gone):
            p.hp, p.out, p.memory['留魂之蛊'] = 0, True, 3
        gone.memory['消逝'] = 1
        b.limit_hp(gone, 0)
        u.hp = 0
        b.resolve_ko()
        self.assertEqual([p.memory['留魂之蛊'] for p in (fallen, gone)], [2, 3])


class SpiritKing(unittest.TestCase):
    def test_first_entry_purge_then_fear_and_single_attack_seal(self):
        b, u, v = battle(847)
        v.give('必中', 2)
        souls.enter(b, u, v)
        self.assertNotIn('害怕', v.status)
        self.assertNotIn('必中', v.effects)
        souls.start(b, u, v)
        self.assertIn('害怕', v.status)
        v.status.clear()
        self.assertTrue(b.execute(v, cast(v, u).id, True).invalid)
        self.assertFalse(v.charges['封攻'])
        v.give('必中', 2)
        u.entries += 1
        souls.enter(b, u, v)
        self.assertTrue(v.value('必中'))
        self.assertFalse(v.charges['封攻'])

    def test_no_fear_without_purge_or_if_same_turn_start_has_passed(self):
        for late in (False, True):
            b, u, v = battle(847)
            if late:
                v.give('必中', 2)
            v.charges['封攻'] = 2
            souls.enter(b, u, v)
            self.assertEqual(v.charges['封攻'], 2)
            if late:
                u.turn += 1
                u.reset_turn()
            souls.start(b, u, v)
            self.assertNotIn('害怕', v.status)

    def test_strict_half_and_delayed_heal(self):
        for hp in (449, 450, 451):
            with self.subTest(hp=hp):
                b, u, v = battle(847)
                u.hp = hp
                u.give('必中', 3)
                souls.start(b, u, v)
                self.assertEqual(b.purge(u), hp <= 450)
                self.assertEqual(bool(u.value('必中')), hp > 450)
                u.hp = 500
                for mid in u.skills:
                    self.assertEqual(souls.priority_bonus(b, u, mid), int(hp < 450))
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 800 if hp < 450 else 500)


class Emperor(unittest.TestCase):
    def test_initialization_protects_against_faster_enemy_entry_without_granting_priority(self):
        for initialize in (False, True):
            with self.subTest(initialize=initialize):
                b = Battle([3683], [3550], experimental=True, rules_version=4, audit=True)
                b.rules_version = 5
                u, v = b.front(1), b.front(0)
                u.entries = 0
                if initialize:
                    group.initialize(b, u, v)
                b.trigger('enter', v)  # 968 attempts one control before 849 enters.
                self.assertEqual(len(v.attempts), 1)
                self.assertEqual(bool(u.status), not initialize)
                self.assertFalse(u.value('帝君之援'))
                b.enter(u)
                self.assertTrue(u.value('帝君之援'))
                self.assertFalse(b.inflict(v, u, '中毒'))

    def test_initialization_also_covers_never_deployed_reserves_and_preserves_panel(self):
        b = Battle([3507, dict(uid=3550, resist={'固定': 11, '百分比': 20})], [2724],
                   experimental=True, rules_version=4)
        p, v = b.teams[0][1], b.front(1)
        group.initialize(b, p, v)
        self.assertFalse(b.immune(p, '异常'))
        b.rules_version = 5
        panel, resist = dict(p.base), dict(p.resist)
        group.initialize(b, p, v)
        self.assertFalse(b.inflict(v, p, '中毒'))
        for kind in ('固定', '百分比'):
            self.assertEqual(b.damage(v, p, 100, kind), 0)
        self.assertEqual(b.damage(v, p, 1, '真实'), 1)
        self.assertEqual((p.base, p.resist, p.entries), (panel, resist, 0))
        b.switch(0, 1)
        b.switch(0, 0)
        group.initialize(b, p, v)
        self.assertFalse(b.immune(p, '异常'))

    def test_entry_ward_survives_purge_and_only_blocks_named_kinds(self):
        b, u, v = battle(849, allies=(3541,))
        self.assertFalse(b.immune(u, '固定'))
        souls.enter(b, u, v)
        u.give('必中', 2)
        self.assertTrue(b.purge(u))
        self.assertFalse(b.inflict(v, u, '麻痹'))
        for kind in ('固定', '百分比'):
            self.assertEqual(b.damage(v, u, 100, kind), 0)
        for kind in ('真实', '攻击'):
            self.assertEqual(b.damage(v, u, 100, kind), 100)
        self.assertTrue(b.change(u, -1, ('spe',)))
        u.reset_field()
        self.assertFalse(b.immune(u, '百分比'))
        u.entries += 1
        souls.enter(b, u, v)
        self.assertTrue(b.immune(u, '百分比'))

    def test_enter_rates_bench_only_and_true_damage_floor(self):
        b, u, v = battle(849, allies=(3541, 3507), foes=(3541, 3507, 3516))
        _, ally, fallen = b.teams[0]
        _, foe, low, dead = b.teams[1]
        ally.hp, fallen.hp, low.hp, dead.hp = 100, 0, 10, 0
        souls.enter(b, u, v)
        self.assertEqual((ally.hp, fallen.hp, foe.hp, low.hp, dead.hp), (400, 0, 600, 1, 0))
        self.assertEqual((u.hp, v.hp), (900, 900))
        u.hp = 500
        self.assertEqual(souls.priority_bonus(b, u, cast(u, v).id), 1)
        u.reset_field()
        u.entries += 1
        souls.enter(b, u, v)
        self.assertEqual((ally.hp, foe.hp), (500, 500))
        self.assertEqual(souls.priority_bonus(b, u, cast(u, v).id), 0)

    def test_fallen_bonus_ignores_vanished_and_does_not_stack_per_cast(self):
        b, u, v = battle(849, allies=(3541, 3507, 3516))
        _, fallen, vanished, living = b.teams[0]
        fallen.hp = vanished.hp = 0
        fallen.out = vanished.out = True
        vanished.memory['消逝'] = 1
        u.temp['增伤'] = .25
        souls.prepare(b, cast(u, v, attack=False))
        self.assertEqual(u.temp['增伤'], .25)
        for _ in range(2):
            souls.prepare(b, cast(u, v))
            self.assertAlmostEqual(u.temp['增伤'], .35)
        living.hp, living.out = 0, True
        souls.prepare(b, cast(u, v))
        self.assertAlmostEqual(u.temp['增伤'], .45)

    def test_used_counts_live_opposing_bench_and_deals_actual_healing(self):
        b, u, v = battle(849, foes=(3541, 3507, 3516))
        b.teams[1][1].hp = 0
        u.hp = 680
        souls.used(b, cast(u, v, attack=False))
        self.assertEqual((u.hp, v.hp), (860, 720))
        souls.used(b, cast(u, v))
        self.assertEqual((u.hp, v.hp), (900, 680))
        souls.used(b, cast(u, v))
        self.assertEqual((u.hp, v.hp), (900, 680))
        u.hp = 600
        for p in b.teams[1][1:]:
            p.hp = 0
        souls.used(b, cast(u, v))
        self.assertEqual((u.hp, v.hp), (600, 680))

    def test_fallen_ordinary_reduction_and_final_survivor_lock(self):
        b, u, v = battle(849, allies=(3507, 3541, 3516))
        _, fallen, vanished, live = b.teams[0]
        fallen.hp = vanished.hp = 0
        fallen.out = vanished.out = True
        vanished.memory['消逝'] = 1
        b.trigger('start', u)
        u.give('必中', 1)
        self.assertTrue(b.purge(u))
        u.give('减伤', 1, .15)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 75)
        self.assertEqual(b.damage(v, u, 100, '真实'), 100)
        live.hp, live.out = 0, True
        for _ in range(2):
            group.opponent_use(b, u, v, cast(v, u))
        self.assertEqual(b.damage(v, u, 100, '攻击'), 65)
        u.give('必中', 1)
        self.assertFalse(b.purge(u))
        self.assertTrue(u.value('必中'))
        u.turn += 1
        u.reset_turn()
        b.trigger('start', u)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 80)
        self.assertTrue(u.value('锁回合'))
        live.hp, live.out = 1, False
        group.opponent_use(b, u, v, cast(v, u))
        self.assertFalse(u.value('锁回合'))

    def test_revival_does_not_remove_independent_lock(self):
        b, u, v = battle(849, allies=(3507,))
        ally = b.teams[0][1]
        ally.hp, ally.out = 0, True
        b.trigger('start', u)
        u.give('锁回合', 3)
        ally.hp, ally.out = 1, False
        group.opponent_use(b, u, v, cast(v, u))
        self.assertTrue(u.value('锁回合'))
        self.assertEqual(u.effects['锁回合'].stop, u.turn+3)

    def test_fifth_knockout_restores_both_entry_effects_once(self):
        b, u, v = battle(849, allies=(3507,), foes=(3507, 3541))
        ally, foe = b.teams[0][1], b.teams[1][2]
        ally.hp = 100
        v.hp = 0
        b.verdict(Cast(u, v, u.skills[31582], True))
        b.switch(1, 1, replacement=True)
        for expected in ((400, 600), (500, 500)):
            b.switch(0, 1)
            b.switch(0, 0)
            self.assertEqual((ally.hp, foe.hp), expected)

    def test_fifth_requires_eligible_knockout_and_yields_to_skill_owner(self):
        for condition in ('bonus', 'invalid', 'missed', 'hit_muted', 'sacrifice', 'alive', 'other', 'stale', 'owned'):
            with self.subTest(condition=condition):
                b, u, v = battle(849, foes=(3507,))
                c = Cast(u, v, u.skills[31582], True)
                v.hp = 1 if condition == 'alive' else 0
                if condition == 'other':
                    c = cast(u, v)
                    self.assertNotEqual(c.id, 31582)
                elif condition == 'sacrifice':
                    v.sacrifice()
                elif condition == 'stale':
                    v.entries += 1
                elif condition in ('bonus', 'invalid', 'missed', 'hit_muted'):
                    setattr(c, condition, True)
                with patch('pvp.trial_effects.covered', return_value=(False, False, condition == 'owned')):
                    b.verdict(c)
                u.reset_field()
                b.enter(u)
                self.assertEqual(b.teams[1][1].hp, 800)

    def test_hit_mute_bypass_keeps_fifth_effect(self):
        b, u, v = battle(849, foes=(3507,))
        v.hp = 0
        b.verdict(Cast(u, v, u.skills[31582], True, hit_muted=True, bypass=True))
        u.reset_field()
        b.enter(u)
        self.assertEqual(b.teams[1][1].hp, 600)

    def test_defeat_random_bench_ko_avoids_front_and_filters_dead_or_vanished(self):
        for seed, hp in ((1, 0), (2, 900)):
            with self.subTest(seed=seed):
                b, u, v = battle(849, allies=(3507,), foes=(3541, 3507, 3516), seed=seed)
                _, dead, vanished, target = b.teams[1]
                dead.hp = 0
                vanished.memory['消逝'] = 1
                u.hp = 0
                b.resolve_ko()
                self.assertEqual((v.hp, dead.hp, vanished.hp, target.hp), (900, 0, 900, hp))
                self.assertEqual(target.out, not hp)
                self.assertEqual(b.front(0).uid, 3507)
                self.assertEqual(target.slot in b.choices(1), bool(hp))

    def test_bench_ko_respects_revival_and_leaves_paired_bodies_intact(self):
        for uid in (3507, 4950):
            with self.subTest(uid=uid):
                b, u, v = battle(849, foes=(uid,))
                p = b.teams[1][1]
                if uid == 3507:
                    p.temp['无圣显'] = 1
                else:
                    self.assertTrue(p.reserve)
                u.hp = 0
                b.resolve_ko()
                self.assertEqual((p.hp, p.out), (900, False))

    def test_no_defeat_draw_for_sacrifice_suppression_or_empty_bench(self):
        for condition in ('不触发遗愿', '消逝', '主动退场', 'empty'):
            with self.subTest(condition=condition):
                b, u, v = battle(849, foes=() if condition == 'empty' else (3507,))
                before = b.rng.getstate()
                u.hp = 0
                if condition == '消逝':
                    u.memory[condition] = 1
                elif condition != 'empty':
                    u.temp[condition] = 1
                b.resolve_ko()
                self.assertEqual(before, b.rng.getstate())
                self.assertTrue(all(p.hp for p in b.teams[1]))


class LateIsolation(unittest.TestCase):
    def test_old_rules_do_not_dispatch_any_of_the_six_marks(self):
        for version in range(1, 5):
            for sid, (uid, *_) in souls.MARKS.items():
                with self.subTest(version=version, soul=sid):
                    b = Battle([dict(uid=uid, soul=sid)], [2724, 3541],
                               rules_version=version, experimental=True)
                    u = b.front(0)
                    for phase in ('enter', 'start', 'opponent_use', 'shield_broken', 'boosts_cleared',
                                  'on_attack', 'after_extra_damage', 'incoming_damage', 'defeated', 'verdict'):
                        self.assertIsNone(trial_souls.get_hook(b, u, phase))
                    self.assertFalse(u.value('固有免控'))
                    self.assertFalse(b.front(1).charges['封攻'])
                    self.assertEqual(b.teams[1][1].hp, b.teams[1][1].maxhp)

    def test_stale_owners_wrong_eid_and_non_experimental_do_not_dispatch(self):
        b, u, v = battle(1985, allies=(3507,))
        for reason in ('experimental', 'eid', 'bench'):
            with self.subTest(reason=reason):
                b.experimental = reason != 'experimental'
                u.soul_eid = 1113 if reason == 'eid' else 2411
                b.index[0] = int(reason == 'bench')
                self.assertIsNone(trial_souls.get_hook(b, u, 'shield_broken'))
                group.shield_broken(b, u, v, '盾')
                self.assertEqual(v.hp, 900)
