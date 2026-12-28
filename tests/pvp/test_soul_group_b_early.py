"""Direct, offline rule-5 probes for the nine soulmarks on owners 3741–3940."""
import unittest
from unittest.mock import patch

from pvp import Battle
from pvp import attack_rules, registry, soul_group_b as group, trial_souls
from pvp import soul_group_b_early as souls
from pvp.soul_terms import _verified
from pvp.state import Cast


def duel(soul, seed=1):
    # Keep the direct probes independent of automatically dispatched rule-5
    # opening effects, including the opponent's opening status immunity.
    uid = souls.MARKS[soul][0]
    b = Battle([dict(uid=uid, soul=soul, panel={'hp': 1200}), 2724],
               [dict(uid=2724, panel={'hp': 1200}), 3741], seed=seed,
               audit=True, experimental=True, rules_version=4)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def cast(u, v, attack=True, **kwargs):
    move = next(m for m in u.skills.values() if m.attack == attack)
    return Cast(u, v, move, True, power=move.power, **kwargs)


def incoming(b, u, amount, *, kind='攻击', c=None):
    # Run the actual trial dispatcher at the packet boundary. The engine
    # keeps the original amount when no listener adjusts this packet.
    value = registry.trial_event(b, u, 'incoming_damage', kind, amount, c)
    return amount if value is None else value


def advance(b, u, v):
    b.turn += 1
    for p in (u, v):
        p.turn = b.turn
        p.reset_turn()
    souls.start(b, u, v)


class EarlySoulMarks(unittest.TestCase):
    def test_all_bindings_and_unknown_owner_noop(self):
        self.assertEqual(set(souls.MARKS), {1016, 1120, 1620, 1155, 1971, 1165, 1959, 1203, 1241})
        for sid, (owner, eid, args, active, missing) in souls.MARKS.items():
            with self.subTest(soul=sid):
                b, u, v = duel(sid)
                self.assertEqual((u.uid, u.soul_eid), (owner, eid))
                self.assertEqual(_verified(sid, eid, args), args)
                self.assertTrue(active and missing)
                self.assertEqual(souls.priority_bonus(b, u, -1), 0)
        before = b.snapshot()
        souls.enter(b, v, u)
        souls.start(b, v, u)
        c = cast(v, u, damage=200)
        souls.prepare(b, c)
        souls.after_attack(b, c)
        souls.used(b, c)
        souls.opponent_used(b, v, cast(u, v, damage=400))
        souls.finish(b, v, u)
        self.assertEqual(b.snapshot(), before)
        self.assertEqual(souls.priority_bonus(b, v, c.id), 0)

    def test_1016_strict_comparison_ordinary_boost_and_field_reset(self):
        b, u, v = duel(1016)
        souls.start(b, u, v)
        c = cast(u, v)
        souls.prepare(b, c)
        self.assertFalse(u.temp['增伤'] or u.value('减伤'))
        b.set_hp(v, 1000, '测试')
        advance(b, u, v)
        b.set_hp(u, 600, '测试')
        u.temp['增伤'] += .25
        souls.prepare(b, c)
        self.assertEqual(attack_rules.damage_bonus(b, c, u.temp['增伤']), .75)
        self.assertEqual(u.temp['增伤'], .25)
        souls.used(b, c)
        self.assertEqual(u.temp['增伤'], .25)
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 600)
        advance(b, u, v)
        self.assertFalse(b.purge(u))
        self.assertEqual(b.damage(v, u, 101, '攻击'), 50)
        self.assertEqual(b.damage(v, u, 101, '固定'), 101)
        b.set_hp(v, 1, '测试')
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 449+234)  # randint(200, 400), seed 1.
        self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))
        u.reset_field()
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 683)

    def test_1016_pre_use_uses_opening_gate_current_lost_hp_and_one_roll_per_move(self):
        b, u, v = duel(1016)
        souls.start(b, u, v)
        b.set_hp(v, 1000, '测试')
        rng = b.rng.getstate()
        group.pre_use(b, u, v, cast(u, v))
        self.assertEqual(b.rng.getstate(), rng)
        advance(b, u, v)
        b.set_hp(u, 500, '测试')
        b.set_hp(v, 800, '测试')
        v.cover = 6
        c = cast(u, v, False)
        group.pre_use(b, u, v, c)
        self.assertEqual((v.hp, v.cover), (710, 0))  # 400 × 24%, then cover.
        c.invalid = True
        souls.used(b, c)
        self.assertEqual(v.hp, 710)
        c = cast(u, v)
        group.pre_use(b, u, v, c)
        c.missed = True
        souls.used(b, c)
        self.assertEqual(v.hp, 524)  # 490 × 38%, rounded down.
        self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_1959_pre_use_follows_current_absolute_hp_gap_and_only_an_attack(self):
        b, u, v = duel(1959)
        u.hp = 900
        souls.start(b, u, v)
        v.hp = 800
        v.cover = v.shield = 99
        group.pre_use(b, u, v, cast(u, v, False))
        self.assertEqual(v.hp, 800)
        c = cast(u, v)
        group.pre_use(b, u, v, c)
        self.assertEqual((v.hp, v.cover, v.shield), (730, 99, 99))
        c.invalid = True
        souls.used(b, c)
        self.assertEqual(v.hp, 730)
        advance(b, u, v)
        group.pre_use(b, u, v, cast(u, v))
        self.assertEqual(v.hp, 730)

    def test_1016_saves_only_direct_lethal_attack_when_ailment_at_start(self):
        b, u, v = duel(1016)
        u.status['中毒'] = 3
        souls.start(b, u, v)
        b.cleanse(u)
        u.status['麻痹'] = 4
        c = cast(v, u)
        b.set_hp(u, 0, '测试实扣')
        group.survive_damage(b, u, v, '百分比', 1200, None)
        group.survive_damage(b, u, v, '攻击', 0, c)
        group.survive_damage(b, u, v, '攻击', 1200, cast(v, u, bonus=True))
        self.assertEqual((u.hp, u.status), (0, {'麻痹': 4}))
        group.survive_damage(b, u, v, '攻击', 1200, c)
        self.assertEqual((u.hp, u.status), (1, {}))
        self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))
        advance(b, u, v)
        u.status['烧伤'] = 4
        u.hp = 0
        group.survive_damage(b, u, v, '攻击', 1, cast(v, u))
        self.assertEqual(u.hp, 0)
        self.assertIn('烧伤', u.status)

    def test_1959_lethal_at_one_hp_retains_only_overclock_even_on_repeat_and_true_damage(self):
        b, u, v = duel(1959)
        u.status.update(超频=4, 麻痹=5)
        for kind in ('攻击', '固定', '百分比', '真实'):
            u.status['中毒'] = 5
            u.hp = 0
            group.survive_damage(b, u, v, kind, 1, cast(v, u) if kind == '攻击' else None)
            self.assertEqual((u.hp, u.status), (1, {'超频': 4}))
        b.cleanse(u)
        u.hp = 0
        group.survive_damage(b, u, v, '真实', 1, None)
        self.assertEqual(u.hp, 0)

    def test_lethal_damage_returns_pending_amount_before_hp_loss_without_double_retention(self):
        for sid, kind in ((1016, '攻击'), (1959, '攻击'), (1959, '真实'), (1959, '属性'),
                          (1959, '固定'), (1959, '百分比')):
            with self.subTest(sid=sid, kind=kind):
                b, u, v = duel(sid)
                u.status.update(中毒=3, 超频=5)
                souls.start(b, u, v)
                c = cast(v, u) if kind == '攻击' else None
                hook = souls.lethal_damage
                self.assertIsNone(hook(b, u, v, kind, 1199, c))
                self.assertIsNone(hook(b, u, v, kind, 1200, cast(v, u, bonus=True)))
                self.assertEqual(u.status, {'中毒': 3, '超频': 5})
                self.assertEqual(hook(b, u, v, kind, 1300, c), 1199)
                self.assertEqual(u.hp, 1200)
                self.assertEqual(u.status, {} if sid == 1016 else {'超频': 5})
                u.hp = 1
                u.status['烧伤'] = 3
                self.assertEqual(hook(b, u, v, kind, 1, c), 0)
                self.assertNotIn('烧伤', u.status)
                u.status['中毒'] = 4
                group.survive_damage(b, u, v, kind, 1, c)
                self.assertIn('中毒', u.status)

    def test_1016_retention_rejects_non_attack_missing_opening_status_and_wrong_entry(self):
        b, u, v = duel(1016)
        hook = souls.lethal_damage
        souls.start(b, u, v)
        u.status['烧伤'] = 3
        self.assertIsNone(hook(b, u, v, '攻击', 1200, cast(v, u)))
        advance(b, u, v)
        for kind in ('真实', '属性', '百分比', '固定'):
            self.assertIsNone(hook(b, u, v, kind, 1200, None))
        c = cast(v, u)
        u.entries += 1
        self.assertIsNone(hook(b, u, v, '攻击', 1200, c))
        self.assertIn('烧伤', u.status)

    def test_pre_use_and_survival_ignore_historical_rules_and_invalid_entries(self):
        b, u, v = duel(1016)
        v.hp = 1
        u.status['烧伤'] = 4
        souls.start(b, u, v)
        before = b.rng.getstate()
        group.pre_use(b, u, v, cast(u, v, bonus=True))
        stale = cast(u, v)
        v.entries += 1
        group.pre_use(b, u, v, stale)
        for version in range(1, 5):
            b.rules_version = version
            group.pre_use(b, u, v, cast(u, v))
            u.hp = 0
            group.survive_damage(b, u, v, '攻击', 1200, cast(v, u))
            self.assertEqual(u.hp, 0)
            u.hp = 1200
        self.assertEqual((v.hp, b.rng.getstate()), (1, before))
        b.rules_version = 5
        group.pre_use(b, u, v, cast(u, v))
        self.assertEqual(v.hp, 0)
        after_ko = b.rng.getstate()
        group.pre_use(b, u, v, cast(u, v))
        self.assertEqual(b.rng.getstate(), after_ko)

    def test_1120_1620_drain_requires_start_ailment_and_landed_attack(self):
        for sid in (1120, 1620):
            with self.subTest(soul=sid):
                b, u, v = duel(sid)
                u.hp = 100
                souls.start(b, u, v)
                v.status['中毒'] = 4
                souls.used(b, cast(u, v, damage=100))
                self.assertEqual(v.hp, 1200)
                advance(b, u, v)
                b.cleanse(v)
                u.give('禁疗', 1)
                for c in (cast(u, v, invalid=True), cast(u, v, missed=True), cast(u, v, False)):
                    souls.used(b, c)
                self.assertEqual(v.hp, 1200)
                v.cover = 100
                souls.used(b, cast(u, v, damage=0))
                self.assertEqual((u.hp, v.hp, v.cover), (400, 900, 0))
                # The original target has been expelled by the skill itself.
                b.index[1] = 1
                souls.used(b, cast(u, v, damage=100))
                self.assertEqual(v.hp, 900)
                self.assertEqual(b.front(1).hp, b.front(1).maxhp)

    def test_1120_1620_opponent_use_threshold_and_reflection(self):
        for sid, ratio in ((1120, 80), (1620, 100)):
            with self.subTest(soul=sid):
                b, u, v = duel(sid)
                v.give('诱饵', 3)
                v.resist['百分比'] = 50
                souls.opponent_used(b, u, cast(v, u, False))
                souls.opponent_used(b, u, cast(v, u, damage=300))
                self.assertFalse(u.effects)
                self.assertEqual(v.hp, 1200)
                souls.opponent_used(b, u, cast(v, u, damage=301))
                self.assertEqual(bool(v.value('诱饵')), sid == 1120)
                self.assertEqual(v.hp, 1200-(301*ratio//100)//2)
                self.assertEqual(v.status['疲惫'], v.turn+2)
                self.assertFalse(u.effects)
                b, u, v = duel(sid, seed=2)
                souls.opponent_used(b, u, cast(v, u, damage=400))
                self.assertEqual('疲惫' in v.status, sid == 1620)

    def test_1620_reflection_is_not_reflected_again_and_ko_skips_fatigue(self):
        b, u, v = duel(1620)
        v.give('弹粉', 2, removable=False)
        souls.opponent_used(b, u, cast(v, u, damage=400))
        self.assertEqual((u.hp, v.hp), (1200, 1200))
        self.assertIn('疲惫', v.status)
        v.reset_field()
        v.hp = 350
        souls.opponent_used(b, u, cast(v, u, damage=400))
        self.assertEqual(v.hp, 0)
        self.assertFalse(v.status)

    def test_1120_1620_reflection_never_bounces_and_cannot_target_a_replacement(self):
        for sid, expected in ((1120, 320), (1620, 400)):
            with self.subTest(soul=sid):
                b, u, v = duel(sid)
                v.give('弹粉', 1, removable=False)
                souls.opponent_used(b, u, cast(v, u, hits=2, damage=400))
                hits = [e for e in b.ledger.report(b)['events'] if e['kind'] == '百分比']
                self.assertEqual([(e['raw'], e['loss']) for e in hits], [(expected, 0)])
                self.assertEqual((u.hp, v.hp), (1200, 1200))
                stale = cast(v, u, invalid=True)
                v.entries += 1
                souls.opponent_used(b, u, stale)
                souls.opponent_used(b, u, cast(v, u, bonus=True))
                advance(b, u, v)
                self.assertEqual(souls.priority_bonus(b, u, cast(u, v).id), 0)

    def test_1120_1620_below_threshold_includes_miss_and_invalid_attack(self):
        for sid, bonus in ((1120, .8), (1620, 1.)):
            for kwargs in ({'missed': True}, {'invalid': True}, {'damage': 0}, {'damage': 299}):
                with self.subTest(soul=sid, **kwargs):
                    b, u, v = duel(sid)
                    souls.opponent_used(b, u, cast(v, u, **kwargs))
                    self.assertFalse(b.purge(u))
                    c = cast(u, v)
                    self.assertEqual(souls.priority_bonus(b, u, c.id), 0)
                    advance(b, u, v)
                    for mid in u.skills:
                        self.assertEqual(souls.priority_bonus(b, u, mid), 1)
                    souls.prepare(b, c)
                    self.assertAlmostEqual(registry.damage_bonus(b, c), bonus)
                    souls.used(b, c)
                    advance(b, u, v)
                    self.assertEqual(souls.priority_bonus(b, u, c.id), 0)
                    self.assertEqual(registry.damage_bonus(b, c), 0)

    def test_1155_1971_ignore_positive_defense_only_then_freeze_remaining_boost(self):
        for sid in (1155, 1971):
            with self.subTest(soul=sid):
                b, u, v = duel(sid)
                c = cast(u, v, damage=40)
                v.stages['def'] = 3
                v.stages['spd'] = -2
                souls.prepare(b, c)
                self.assertEqual(attack_rules.stats(c, 'atk', 'def')[1], v.base['def'])
                self.assertEqual(attack_rules.stats(c, 'spa', 'spd')[1], v.stat('spd'))
                self.assertEqual(v.stages['def'], 3)
                for other in (cast(u, v, False), cast(u, v, invalid=True), cast(u, v, missed=True)):
                    souls.used(b, other)
                self.assertFalse(v.status)
                v.stages['def'] = 0
                souls.used(b, c)
                self.assertFalse(v.status)
                v.stages['spe'] = 1
                v.give('免异常', 1)
                souls.used(b, c)
                self.assertFalse(v.status)
                b.purge(v)
                souls.used(b, c)
                self.assertIn('冰封', v.status)

    def test_1971_does_not_freeze_reentry_or_muted_hit(self):
        b, u, v = duel(1971)
        v.stages['atk'] = 1
        c = cast(u, v, damage=40)
        v.entries += 1
        souls.used(b, c)
        souls.used(b, cast(u, v, hit_muted=True))
        self.assertFalse(v.status)
        souls.used(b, cast(u, v, hit_muted=True, bypass=True))
        self.assertIn('冰封', v.status)

    def test_muting_skill_effects_preserves_soul_on_proven_hit_even_if_shielded(self):
        for sid in (1120, 1620, 1155, 1971, 1165):
            with self.subTest(soul=sid):
                b, u, v = duel(sid)
                u.hp = 900
                v.status['中毒'] = 3
                v.stages['spe'] = 1
                souls.start(b, u, v)
                v.shield = 5000
                c = cast(u, v, hit_muted=True, checked_crit=True)
                b.strike(c)
                self.assertGreater(c.raw, 0)
                self.assertEqual(c.damage, 0)
                souls.used(b, c)
                if sid in (1155, 1971):
                    self.assertIn('冰封', v.status)
                else:
                    self.assertEqual(v.hp, 900 if sid == 1165 else 800)

    def test_1155_each_packet_checks_strict_half_hp_before_its_own_reduction(self):
        b, u, v = duel(1155)
        c = cast(v, u)
        self.assertEqual(incoming(b, u, 601, c=c), 240)
        self.assertEqual(incoming(b, u, 600, c=c), 600)
        self.assertEqual(v.hp, 1200)
        v.resist['百分比'] = 50
        v.cover = 5
        self.assertEqual(incoming(b, u, 599, c=c), 599)
        self.assertEqual((v.hp, v.cover), (1200, 5))
        souls.pending_damage(b, u, v, '攻击', 599, c)
        self.assertEqual((v.hp, v.cover), (906, 0))
        self.assertEqual(incoming(b, u, 200, c=c), 200)
        souls.pending_damage(b, u, v, '攻击', 200, c)
        self.assertEqual(v.hp, 806)
        self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_1155_low_packet_uses_only_unabsorbed_part_once_and_never_reclassifies_high(self):
        b, u, v = duel(1155)
        c = cast(v, u)
        incoming(b, u, 300, c=c)
        self.assertEqual(v.hp, 1200)
        souls.pending_damage(b, u, v, '攻击', 0, c)
        self.assertEqual(v.hp, 1200)
        c = cast(v, u)
        incoming(b, u, 300, c=c)
        souls.pending_damage(b, u, v, '攻击', 37, c)
        souls.pending_damage(b, u, v, '攻击', 37, c)
        self.assertEqual(v.hp, 1163)
        c = cast(v, u)
        self.assertEqual(incoming(b, u, 900, c=c), 360)
        souls.pending_damage(b, u, v, '攻击', 360, c)
        self.assertEqual(v.hp, 1163)
        c = cast(v, u)
        incoming(b, u, 300, c=c)
        u.entries += 1
        souls.pending_damage(b, u, v, '攻击', 300, c)
        self.assertEqual(v.hp, 1163)

    def test_1155_nested_percentage_reflection_can_end_original_packet_without_recursing(self):
        b, u, v = duel(1155)
        b.set_hp(u, 100, '测试')
        v.give('弹粉', 1)
        c = cast(v, u)
        incoming(b, u, 120, c=c)
        self.assertEqual(u.hp, 100)
        self.assertEqual(souls.pending_damage(b, u, v, '攻击', 120, c), 0)
        self.assertEqual((u.hp, v.hp), (0, 1200))
        report = b.ledger.report(b)
        self.assertEqual([e['loss'] for e in report['events'] if e['kind'] == '百分比'], [0, 100])
        self.assertTrue(all(row['residual'] == 0 for row in report['net']))

    def test_freeze_failure_on_boost_grants_1155_one_cap_respecting_bypass_and_leave(self):
        b, u, v = duel(1155)
        c = cast(u, v)
        souls.used(b, c)
        self.assertEqual(incoming(b, u, 600), 600)
        v.stages['atk'] = 1
        v.give('免异常', 1)
        souls.used(b, cast(u, v, missed=True))
        self.assertEqual(incoming(b, u, 600), 600)
        souls.used(b, c)
        v.give('穿限', 1)
        self.assertEqual(incoming(b, u, 600), 600)
        v.effects.pop('穿限')
        self.assertEqual(incoming(b, u, 0), 0)
        self.assertEqual(incoming(b, u, 600, kind='固定'), 600)
        self.assertEqual(incoming(b, u, 600), 200)
        self.assertEqual(incoming(b, u, 600), 600)
        souls.used(b, c)
        u.reset_field()
        self.assertEqual(incoming(b, u, 600), 600)
        b.purge(v)
        souls.used(b, c)
        self.assertIn('冰封', v.status)
        self.assertEqual(incoming(b, u, 600), 600)

    def test_1155_incoming_ignores_failed_stale_bonus_and_old_rule_packets(self):
        b, u, v = duel(1155)
        self.assertEqual(incoming(b, u, 800, c=cast(v, u, ignore_reduction=.5)), 560)
        v.temp['减伤上限'] = 1
        self.assertEqual(incoming(b, u, 800), 560)
        self.assertEqual(incoming(b, u, 800, c=cast(v, u, ignore_reduction=1)), 800)
        for bad in (cast(v, u, bonus=True), cast(v, u, invalid=True), cast(v, u, missed=True)):
            self.assertEqual(incoming(b, u, 800, c=bad), 800)
        stale = cast(v, u)
        v.entries += 1
        self.assertEqual(incoming(b, u, 400, c=stale), 400)
        for version in range(1, 5):
            b.rules_version = version
            self.assertEqual(incoming(b, u, 800), 800)
            self.assertEqual(incoming(b, u, 400), 400)
        self.assertEqual(v.hp, 1200)

    def test_1971_ignores_fixed_percentage_true_and_settles_each_small_saving_once(self):
        b, u, v = duel(1971)
        for kind in ('固定', '百分比', '真实'):
            self.assertEqual(incoming(b, u, 100, kind=kind), 100)
        # True damage observations are currently filtered by trial_hooks.
        # Start fresh so this red-damage check also works once they are routed.
        b, u, v = duel(1971)
        self.assertEqual(incoming(b, u, 100), 40)
        self.assertEqual(incoming(b, u, 105), 42)
        self.assertEqual(incoming(b, u, 333), 133)  # Exactly 200 saved.
        self.assertEqual(incoming(b, u, 334), 133)  # No soul yet.
        self.assertEqual(incoming(b, u, 100, c=cast(v, u, ignore_reduction=1)), 100)
        self.assertFalse(v.status)
        self.assertEqual((u.hp, v.hp), (1200, 1200))
        u.shield = v.cover = 200
        b.trigger('battle_end', u, v)
        b.trigger('battle_end', u, v)
        self.assertEqual((u.hp, v.hp, u.memory['寂杀之魄']), (1077, 1077, 2))
        self.assertEqual((u.shield, v.cover), (200, 200))
        report = b.ledger.report(b)
        self.assertEqual([e['loss'] for e in report['events'] if e['kind'] == '真实'], [60, 60, 63, 63])
        self.assertTrue(all(row['residual'] == 0 for row in report['net']))

    def test_1971_elemental_skill_damage_triggers_reduction_and_sanction_but_1155_does_not(self):
        b, u, v = duel(1971)
        souls.start(b, u, v)
        v.stages['spe'] = 2
        souls.used(b, cast(u, v))
        v.temp['减伤上限'] = 1  # Attack-specific modifiers do not apply.
        self.assertEqual(souls.incoming_damage(b, u, v, '属性', 100, None), 40)
        self.assertEqual(souls.incoming_damage(b, u, v, '属性', 600, None), 200)
        self.assertEqual(souls.incoming_damage(b, u, v, '属性', 600, None), 240)
        souls.finish(b, u, v)
        self.assertEqual((u.hp, v.hp), (1140, 1140))
        self.assertEqual(u.memory['寂杀之魄'], 1)
        self.assertIsNone(souls.incoming_damage(b, u, v, '属性', 100, cast(v, u, bonus=True)))
        b, u, v = duel(1155)
        self.assertIsNone(souls.incoming_damage(b, u, v, '属性', 700, None))
        self.assertIsNone(souls.incoming_damage(b, u, v, '属性', 100, None))
        self.assertEqual(v.hp, 1200)

    def test_1971_real_damage_observer_disregards_zero_stale_and_benched_packets(self):
        b, u, v = duel(1971)
        c = cast(v, u)
        u.entries += 1
        souls.incoming_damage(b, u, v, '真实', 30, c)
        souls.incoming_damage(b, u, v, '真实', 0, None)
        souls.incoming_damage(b, u, v, '真实', 30, cast(v, u, bonus=True))
        b.index[0] = 1
        souls.incoming_damage(b, u, v, '真实', 30, None)
        self.assertEqual(u.memory['寂杀之魄'], 0)

    def test_1971_positive_true_loss_stacks_to_three_and_over_200_freezes_only_with_souls(self):
        b, u, v = duel(1971)
        for _ in range(4):
            incoming(b, u, 100)
        b.trigger('battle_end', u, v)
        self.assertEqual(u.memory['寂杀之魄'], 3)
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual(u.memory['寂杀之魄'], 3)
        incoming(b, u, 333)
        self.assertFalse(v.status)
        incoming(b, u, 334)
        self.assertEqual(v.status['冻伤'], v.turn+3)
        b.cleanse(v)
        v.give('免异常', 1)
        incoming(b, u, 334)
        self.assertFalse(v.status)

    def test_1971_true_damage_listener_only_observes_positive_packets(self):
        b, u, v = duel(1971)
        self.assertIsNone(souls.incoming_damage(b, u, v, '真实', 0, None))
        self.assertEqual(u.memory['寂杀之魄'], 0)
        self.assertIsNone(souls.incoming_damage(b, u, v, '真实', 1, None))
        self.assertEqual(u.memory['寂杀之魄'], 1)
        self.assertEqual(u.hp, 1200)

    def test_1971_no_false_souls_on_blocked_true_damage_or_cancelled_finish(self):
        b, u, v = duel(1971)
        self.assertEqual(incoming(b, u, 100), 40)
        b.party[u.side]['圣语空心'] = b.turn
        b.trigger('battle_end', u, v)
        self.assertEqual((u.hp, u.memory['寂杀之魄']), (1200, 0))
        b.party[u.side].clear()
        before = (u.hp, v.hp)
        incoming(b, u, 100)
        b.switch(0, 1)
        b.switch(0, 0)
        b.trigger('battle_end', u, v)
        self.assertEqual((u.hp, v.hp), before)
        incoming(b, u, 100)
        advance(b, u, v)
        b.trigger('battle_end', u, v)
        self.assertEqual((u.hp, v.hp), before)

    def test_1971_sanction_uses_opening_soul_count_but_current_count_for_decay(self):
        b, u, v = duel(1971)
        souls.start(b, u, v)
        u.memory['寂杀之魄'] = 2
        v.stages['spe'] = 2
        souls.used(b, cast(u, v, damage=0))
        self.assertIn('冰封', v.status)
        self.assertEqual(incoming(b, u, 500), 200)  # No excess.
        self.assertEqual(incoming(b, u, 700, kind='百分比'), 700)
        self.assertEqual(incoming(b, u, 700, c=cast(v, u, bonus=True)), 700)
        v.give('穿限', 1)
        self.assertEqual(incoming(b, u, 700), 280)
        b.purge(v)
        self.assertEqual(incoming(b, u, 700), 200)
        self.assertEqual(incoming(b, u, 700), 100)
        self.assertEqual(incoming(b, u, 700), 280)

    def test_1971_with_opening_soul_needs_failed_freeze_on_boosted_enemy(self):
        b, u, v = duel(1971)
        u.memory['寂杀之魄'] = 1
        souls.start(b, u, v)
        souls.used(b, cast(u, v))
        self.assertEqual(incoming(b, u, 700), 280)
        v.stages['spe'] = 2
        souls.used(b, cast(u, v))
        self.assertIn('冰封', v.status)
        self.assertEqual(incoming(b, u, 700), 280)
        v.give('免异常', 1)
        for bad in (cast(u, v, missed=True), cast(u, v, invalid=True), cast(u, v, False)):
            souls.used(b, bad)
        self.assertEqual(incoming(b, u, 700), 280)
        souls.used(b, cast(u, v))
        souls.used(b, cast(u, v))
        self.assertEqual(incoming(b, u, 700), 200)
        self.assertEqual(incoming(b, u, 700), 50)
        self.assertEqual(incoming(b, u, 700), 280)

    def test_1971_sanction_decays_on_switch_clears_on_ko_and_holds_on_expulsion(self):
        for reason, expected in (('主动', 100), ('阵亡', 280), ('驱逐', 200)):
            with self.subTest(reason=reason):
                b, u, v = duel(1971)
                souls.start(b, u, v)
                v.stages['atk'] = 1
                souls.used(b, cast(u, v))
                u.memory['寂杀之魄'] = 2
                # Reproduce the post-arrival boundary. The older engine does
                # not yet emit enemy_entry automatically from switch().
                if reason == '阵亡':
                    v.hp = 0
                    v.out = True
                b.previous[1], b.index[1] = 0, 1
                new = b.front(1)
                new.entries += 1
                if reason == '主动':
                    new.temp['已切换'] = 1
                registry.trial_event(b, u, 'enemy_entry')
                self.assertEqual(incoming(b, u, 700), expected)
                b.switch(0, 1)
                b.switch(0, 0)
                self.assertEqual(incoming(b, u, 700), 100 if reason == '驱逐' else 280)

    def test_1971_team_cap_follows_restricted_party_without_bench_souls(self):
        for fallen in (False, True):
            b = Battle([dict(uid=3886, soul=1971), 4950], [4766], experimental=True, rules_version=4)
            b.rules_version = 5
            owner, src = b.front(0), b.front(1)
            owner.memory['寂杀之魄'] = 3
            b.party[1]['肃霜之禁'] = 200
            if fallen:
                owner.hp, owner.out = 0, True
            souls.leave(b, owner, src, '阵亡' if fallen else '主动')
            b.index[0] = 1
            dst = b.front(0)
            self.assertFalse(src.trial_only or dst.trial_only)
            c = cast(src, dst)
            self.assertEqual(souls.team_cap(b, src, dst, '攻击', 301, c), 200)
            self.assertNotIn('肃霜之禁', b.party[1])
            self.assertEqual(souls.team_cap(b, src, dst, '攻击', 301, c), 301)

    def test_1971_team_cap_filters_packets_and_keeps_elemental_separate(self):
        b, owner, src = duel(1971)
        b.party[1]['肃霜之禁'] = 200
        b.index[0] = 1
        dst = b.front(0)
        stale = cast(src, dst)
        dst.entries += 1
        for c in (stale, cast(src, dst, missed=True), cast(src, dst, invalid=True),
                  cast(src, dst, bonus=True), cast(src, dst, False)):
            self.assertEqual(souls.team_cap(b, src, dst, '攻击', 300, c), 300)
        for kind in ('固定', '百分比', '真实'):
            self.assertEqual(souls.team_cap(b, src, dst, kind, 300, None), 300)
        self.assertEqual(souls.team_cap(b, src, dst, '攻击', 200, None), 200)
        self.assertEqual(souls.team_cap(b, src, owner, '属性', 300, None), 300)
        self.assertEqual(souls.team_cap(b, src, src, '属性', 300, None), 300)
        self.assertEqual(souls.team_cap(b, b.teams[1][1], dst, '属性', 300, None), 300)
        src.give('穿限', 1)
        self.assertEqual(souls.team_cap(b, src, dst, '攻击', 300, cast(src, dst)), 300)
        self.assertEqual(souls.team_cap(b, src, dst, '属性', 300, None), 200)
        self.assertNotIn('肃霜之禁', b.party[1])

    def test_1971_team_cap_never_duplicates_native_limit_or_decay_on_entry(self):
        b, u, v = duel(1971)
        b.party[1]['肃霜之禁'] = 200
        u.memory['寂杀之魄'] = 3
        c = cast(v, u)
        amount = incoming(b, u, 700, c=c)
        self.assertEqual(souls.team_cap(b, v, u, '攻击', amount, c), 200)
        self.assertEqual(b.party[1]['肃霜之禁'], 150)
        souls.team_leave(b, v, '主动')
        souls.team_leave(b, v, '主动')
        self.assertEqual(b.party[1]['肃霜之禁'], 100)
        b.switch(1, 1)
        souls.enemy_entry(b, u, b.front(1))
        self.assertEqual(b.party[1]['肃霜之禁'], 100)
        souls.team_leave(b, b.front(1), '主动')
        self.assertEqual(b.party[1]['肃霜之禁'], 50)

    def test_1971_team_leave_requires_confirmed_departure_and_active_souls(self):
        b, u, v = duel(1971)
        u.memory['寂杀之魄'] = 3
        b.index[0] = 1
        b.party[1]['肃霜之禁'] = 200
        souls.team_leave(b, v, '驱逐')
        souls.team_leave(b, v, '阵亡')
        souls.team_leave(b, b.teams[1][1], '主动')
        self.assertEqual(b.party[1]['肃霜之禁'], 200)
        souls.team_leave(b, v, '主动')
        self.assertNotIn('肃霜之禁', b.party[1])
        b.party[1]['肃霜之禁'] = 200
        v.entries += 1
        v.hp = 0
        souls.team_leave(b, v, '阵亡')
        self.assertNotIn('肃霜之禁', b.party[1])
        b.party[1]['肃霜之禁'] = 200
        souls.team_leave(b, v, '阵亡')
        self.assertEqual(b.party[1]['肃霜之禁'], 200)

    def test_1971_team_helpers_require_rule_five_and_verified_nonvanished_owner(self):
        for invalid in ('version', 'pool', 'vanished', 'eid', 'uid', 'trial', 'soul'):
            b, owner, src = duel(1971)
            b.index[0] = 1
            b.party[1]['肃霜之禁'] = 200
            if invalid == 'version':
                b.rules_version = 4
            elif invalid == 'pool':
                b.experimental = False
            elif invalid == 'vanished':
                owner.memory['消逝'] = 1
            else:
                setattr(owner, {'eid': 'soul_eid', 'trial': 'trial_only'}.get(invalid, invalid), 0)
            self.assertEqual(souls.team_cap(b, src, b.front(0), '属性', 300, None), 300)
            souls.team_leave(b, src, '主动')
            self.assertEqual(b.party[1]['肃霜之禁'], 200)

    def test_1165_only_two_entries_and_critical_damage_immunity(self):
        b, u, v = duel(1165)
        for entry in (1, 2, 3):
            with self.subTest(entry=entry):
                u.reset_field()
                u.entries = entry
                souls.enter(b, u, v)
                self.assertEqual(b.change(u, -1, ('spe',)), entry == 3)
                c = cast(v, u, crit=True)
                b.strike(c)
                self.assertFalse(c.invalid)
                self.assertEqual(c.damage == 0, entry <= 2)
                advance(b, u, v)
                self.assertTrue(b.change(u, -1, ('spe',)))
                self.assertFalse(u.value('免暴伤'))

    def test_1959_immediate_block_cleanses_before_weakening_and_never_cleanses_twice(self):
        b, u, v = duel(1959)
        souls.enter(b, u, v)
        u.status['烧伤'] = 4
        c = cast(v, u, crit=True, blocked=True, invalid=True)
        # Unrelated immunity did not spend the charge.
        group.crit_blocked(b, u, v, c)
        self.assertEqual(u.status, {'烧伤': 4})
        self.assertTrue(u.spend('抵暴'))
        with patch.object(c, 'bonus', True):
            group.crit_blocked(b, u, v, c)
        with patch.object(c, 'target_entry', u.entries-1):
            group.crit_blocked(b, u, v, c)
        with patch.object(b, 'rules_version', 4):
            group.crit_blocked(b, u, v, c)
        self.assertEqual(u.status, {'烧伤': 4})
        group.crit_blocked(b, u, v, c)
        self.assertTrue(b.change(u, -1, ('atk',)))
        self.assertEqual(u.status, {'超频': u.turn+3})
        u.status['中毒'] = 7
        group.crit_blocked(b, u, v, c)
        group.opponent_used(b, u, c)
        self.assertEqual(u.status['中毒'], 7)

    def test_1959_first_critical_consumption_and_reentry(self):
        b, u, v = duel(1959)
        souls.enter(b, u, v)
        advance(b, u, v)
        self.assertFalse(b.change(u, -1))
        u.status['烧伤'] = 9
        souls.opponent_used(b, u, cast(v, u, crit=True, invalid=True, blocked=True))
        self.assertNotIn('超频', u.status)
        c = cast(v, u, crit=True)
        b.strike(c)
        self.assertTrue(c.invalid and c.blocked)
        souls.opponent_used(b, u, c)
        self.assertEqual(u.status, {'超频': u.turn+3})
        self.assertTrue(b.change(u, -1))
        c = cast(v, u, crit=True)
        b.strike(c)
        self.assertGreater(c.damage, 0)
        u.reset_field()
        u.entries += 1
        souls.enter(b, u, v)
        self.assertEqual(u.charges['抵暴'], 1)

    def test_1959_covers_opposing_opening_effect_before_own_start(self):
        b, u, v = duel(1959)
        souls.enter(b, u, v)
        b.turn += 1
        u.turn = b.turn
        u.reset_turn()
        # Host can weaken the target before its own start() callback.
        self.assertFalse(b.change(u, -1, ('spe',)))
        self.assertFalse(b.purge(u))
        c = cast(v, u, crit=True)
        b.strike(c)
        souls.opponent_used(b, u, c)
        self.assertTrue(b.change(u, -1, ('spe',)))

    def test_1959_rearms_only_on_proven_switch_restriction(self):
        for blocked, living in ((False, True), (True, True), (False, False), (True, False)):
            with self.subTest(blocked=blocked, living=living):
                b, u, v = duel(1959)
                if blocked:
                    u.give('禁换', 1)
                if not living:
                    b.teams[0][1].hp = 0
                souls.start(b, u, v)
                self.assertEqual(u.charges['抵暴'], int(blocked and living))

    def test_1959_cannot_switch_passes_remaining_status_then_cleanses_even_if_immune(self):
        for immune in (False, True):
            with self.subTest(immune=immune):
                b, u, v = duel(1959)
                u.status.update(凝滞=3, 中毒=5)
                if immune:
                    v.give('免异常', 1, later=True)
                advance(b, u, v)
                self.assertEqual(u.status, {})
                self.assertEqual(v.status, {} if immune else {'凝滞': 3, '中毒': 5})
                self.assertIn('switch:1', b.actions(0))
                self.assertFalse(b.change(u, -1))
        b, u, v = duel(1959)
        u.status['中毒'] = 3
        souls.start(b, u, v)
        self.assertEqual((u.status, v.status), ({'中毒': 3}, {}))

    def test_1959_blocked_second_critical_consumes_charge_once(self):
        b, u, v = duel(1959)
        souls.enter(b, u, v)
        u.status['中毒'] = 3
        first = cast(v, u, hits=2, checked_crit=True)
        b.strike(first)
        self.assertGreater(first.damage, 0)
        second = cast(v, u, crit=True)
        b.strike(second)
        self.assertTrue(second.blocked)
        # _execute ORs crit into the parent Cast, not blocked or invalid.
        first.crit |= second.crit
        souls.opponent_used(b, u, first)
        self.assertEqual(u.status, {'超频': u.turn+3})
        self.assertTrue(b.change(u, -1))
        u.status['中毒'] = 5
        souls.opponent_used(b, u, first)
        self.assertIn('中毒', u.status)

    def test_1959_blocked_middle_critical_grants_overclock_before_later_segment(self):
        b, u, v = duel(1959)
        souls.enter(b, u, v)
        u.status['烧伤'] = 5
        first = cast(v, u, hits=3, checked_crit=True)
        b.strike(first)
        self.assertGreater(first.damage, 0)
        self.assertNotIn('超频', u.status)
        second = cast(v, u, crit=True)
        b.strike(second)
        self.assertTrue(second.blocked)
        third = cast(v, u, checked_crit=True)
        self.assertEqual(incoming(b, u, 5000, c=third), 5000)
        self.assertEqual(u.status, {'超频': u.turn+3})
        self.assertEqual(souls.lethal_damage(b, u, v, '攻击', 5000, third), u.hp-1)
        self.assertTrue(b.change(u, -1))
        u.status['中毒'] = 3
        first.crit |= second.crit
        souls.opponent_used(b, u, first)
        self.assertIn('中毒', u.status)

    def test_1959_blocked_critical_before_unobserved_true_lethal_still_retains(self):
        b, u, v = duel(1959)
        souls.enter(b, u, v)
        b.strike(cast(v, u, crit=True))
        self.assertEqual(souls.lethal_damage(b, u, v, '真实', 1200, None), 1199)
        self.assertIn('超频', u.status)

    def test_1165_1959_priority_and_opening_hp_difference(self):
        for sid in (1165, 1959):
            with self.subTest(soul=sid):
                b, u, v = duel(sid)
                c = cast(u, v, damage=80)
                souls.start(b, u, v)
                self.assertEqual(souls.priority_bonus(b, u, c.id), 0)
                u.hp = 920
                advance(b, u, v)
                v.hp = 700
                for mid, m in u.skills.items():
                    self.assertEqual(souls.priority_bonus(b, u, mid), int(m.attack))
                souls.used(b, cast(u, v, False))
                souls.used(b, cast(u, v, missed=True))
                self.assertEqual(v.hp, 700)
                souls.used(b, c)
                self.assertEqual(v.hp, 420 if sid == 1165 else 700)
                self.assertFalse(v.status)
                advance(b, u, v)
                self.assertEqual(souls.priority_bonus(b, u, c.id), 0)
                souls.used(b, c)
                self.assertIn('害怕', v.status)

    def test_gamma_fear_failure_purges_once_and_respects_miss_condition(self):
        for sid in (1165, 1959):
            with self.subTest(soul=sid):
                b, u, v = duel(sid)
                v.hp = 500
                souls.start(b, u, v)
                v.give('免异常', 2)
                souls.used(b, cast(u, v, missed=True))
                self.assertEqual(bool(v.value('免异常')), sid == 1165)
                v.give('免异常', 2)
                souls.used(b, cast(u, v, damage=100))
                self.assertFalse(v.effects or v.status)

    def test_1959_converted_fear_purges_even_if_old_fear_was_present(self):
        b, u, v = duel(1959)
        v.hp = 500
        souls.start(b, u, v)
        v.status['害怕'] = v.turn+1
        v.give('诱饵', 2)
        b.party[v.side]['星执'] = '害怕'
        souls.used(b, cast(u, v, damage=20))
        self.assertIn('星赐', v.status)
        self.assertFalse(v.value('诱饵'))

    def test_1203_1241_start_hp_snapshot_guards_and_heal(self):
        for sid, recovered in ((1203, 50), (1241, 101)):
            with self.subTest(soul=sid):
                b, u, v = duel(sid)
                souls.start(b, u, v)
                u.hp = 500
                self.assertFalse(b.purge(u))
                self.assertFalse(b.inflict(v, u, '冰封') or b.change(u, -1))
                c = cast(u, v, damage=101)
                souls.prepare(b, c)
                self.assertTrue(c.crit)
                souls.after_attack(b, c)
                self.assertEqual(u.hp, 500)
                advance(b, u, v)
                self.assertTrue(b.inflict(v, u, '烧伤') and b.change(u, -1))
                u.give('禁疗', 1)
                for other in (cast(u, v, damage=0), cast(u, v, False), cast(u, v, missed=True)):
                    souls.after_attack(b, other)
                self.assertEqual(u.hp, 500)
                c = cast(u, v, damage=101)
                souls.prepare(b, c)
                self.assertFalse(c.crit)
                v.hp = 0
                souls.after_attack(b, c)
                self.assertEqual(u.hp, 500+recovered)

    def test_1203_1241_heal_on_whole_regular_attack_only_in_original_entry(self):
        for sid, expected in ((1203, 550), (1241, 601)):
            with self.subTest(soul=sid):
                b, u, v = duel(sid)
                u.hp = 500
                souls.start(b, u, v)
                stale = cast(u, v, damage=101)
                u.entries += 1
                souls.after_attack(b, stale)
                souls.after_attack(b, cast(u, v, bonus=True, damage=101))
                self.assertEqual(u.hp, 500)
                souls.after_attack(b, cast(u, v, hits=3, damage=101))
                self.assertEqual(u.hp, expected)

    def test_1203_1241_single_sweep_turns_vs_casts(self):
        for sid in (1203, 1241):
            with self.subTest(soul=sid):
                b, u, v = duel(sid)
                u.hp = 400
                u.stages.update(atk=2, spe=-2)
                u.status['麻痹'] = 7
                souls.finish(b, u, v)
                self.assertIn('麻痹', u.status)
                u.hp -= 1
                souls.finish(b, u, v)
                self.assertFalse(u.status or u.down)
                self.assertEqual(u.stages['atk'], 2)
                a, s = cast(u, v), cast(u, v, False)
                self.assertEqual(souls.priority_bonus(b, u, a.id), 0)
                for turn in range(1, 6):
                    advance(b, u, v)
                    active = turn <= (3 if sid == 1203 else 4)
                    before = b.snapshot()
                    self.assertEqual(souls.priority_bonus(b, u, a.id), 3 if active else 0)
                    self.assertEqual(souls.priority_bonus(b, u, s.id), 3 if active and sid == 1241 else 0)
                    self.assertEqual(before, b.snapshot())
                    if turn == 1:
                        continue  # No skill used, a round still passed.
                    if turn == 2:
                        souls.used(b, s)
                    elif turn == 3:
                        souls.used(b, cast(u, v, invalid=True))
                    else:
                        souls.prepare(b, a)
                        self.assertEqual(registry.damage_bonus(b, a), int(active))
                        souls.used(b, a)
                u.reset_field()
                u.status['麻痹'] = 10
                souls.finish(b, u, v)
                self.assertIn('麻痹', u.status)  # One use per battle, even after leaving.

    def test_sweep_boost_is_additive_and_expires_on_leave(self):
        for sid in (1203, 1241):
            with self.subTest(soul=sid):
                b, u, v = duel(sid)
                u.hp = 1
                souls.finish(b, u, v)
                advance(b, u, v)
                c = cast(u, v)
                u.temp['增伤'] = .1
                souls.prepare(b, c)
                self.assertEqual(attack_rules.damage_bonus(b, c, u.temp['增伤']), 1.1)
                b.index[1] = 1
                self.assertEqual(registry.damage_bonus(b, c), 0)
                souls.used(b, c)
                self.assertEqual(u.temp['增伤'], .1)
                if sid == 1241:
                    self.assertEqual(u.charges['横扫千军'], 2)
                u.reset_field()
                self.assertEqual(souls.priority_bonus(b, u, c.id), 0)
                self.assertTrue(u.memory['已触发横扫千军'])

    def test_1241_spends_on_paid_early_exit_and_keeps_last_attack_bonus_for_its_segments(self):
        b, u, v = duel(1241)
        u.hp = 100
        souls.finish(b, u, v)
        advance(b, u, v)
        interrupted = cast(u, v, False)
        u.uses[interrupted.id] += 1
        souls.pre_use(b, u, v, interrupted)
        # The opponent's on-use response can return before after_use().
        interrupted.invalid = True
        self.assertEqual(u.charges['横扫千军'], 2)
        advance(b, u, v)
        missed = cast(u, v)
        u.uses[missed.id] += 1
        souls.pre_use(b, u, v, missed)
        missed.missed = True
        souls.used(b, missed)
        self.assertEqual(u.charges['横扫千军'], 1)
        advance(b, u, v)
        last = cast(u, v, hits=2)
        self.assertEqual(souls.priority_bonus(b, u, last.id), 3)
        u.uses[last.id] += 1
        souls.pre_use(b, u, v, last)
        self.assertEqual(u.charges['横扫千军'], 0)
        self.assertEqual(registry.damage_bonus(b, last), 1)
        self.assertEqual(registry.damage_bonus(b, cast(u, v)), 1)
        self.assertEqual(registry.damage_bonus(b, cast(u, v, bonus=True)), 0)
        souls.used(b, last)
        self.assertEqual(registry.damage_bonus(b, cast(u, v)), 0)
        self.assertEqual(souls.priority_bonus(b, u, last.id), 0)

    def test_1241_interrupted_last_use_does_not_buff_another_paid_attack(self):
        b, u, v = duel(1241)
        u.charges['横扫千军'] = 1
        advance(b, u, v)
        first = cast(u, v)
        u.uses[first.id] += 1
        souls.pre_use(b, u, v, first)
        first.invalid = True
        next_move = cast(u, v)
        u.uses[next_move.id] += 1
        self.assertEqual(souls.priority_bonus(b, u, next_move.id), 0)
        souls.pre_use(b, u, v, next_move)
        self.assertEqual(registry.damage_bonus(b, next_move), 0)

    def test_bonus_query_is_repeatable_per_segment_and_ignores_bonus_actions_and_old_rules(self):
        b, u, v = duel(1016)
        v.hp -= 1
        souls.start(b, u, v)
        c = cast(u, v, hits=3)
        trial_souls.prepare(b, c)
        self.assertEqual(u.temp['增伤'], 0)
        before = b.snapshot(), b.log[:], b.rng.getstate(), dict(u.temp)
        for segment in (c, c, cast(u, v)):
            self.assertEqual(registry.damage_bonus(b, segment), .5)
        for other in (cast(u, v, False), cast(u, v, invalid=True), cast(u, v, bonus=True)):
            self.assertEqual(registry.damage_bonus(b, other), 0)
        self.assertEqual(before, (b.snapshot(), b.log, b.rng.getstate(), dict(u.temp)))
        for old in (1, 2, 3, 4):
            b.rules_version = old
            self.assertEqual(registry.damage_bonus(b, c), 0)
