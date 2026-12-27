"""EID 2475 probes independent of the central trial registry."""
import unittest
from unittest.mock import patch

from pvp import Battle, soul_group_d_special as special
from pvp.ledger import Ledger
from pvp.soul_terms import _verified
from pvp.state import Cast
from pvp.trial import roster


def battle(soul=2052, *, right=(2724,), bench=(), version=5):
    team = [dict(uid=4866, soul=soul, panel={'hp': 10000}), *bench]
    b = Battle(team, list(right), experimental=True, rules_version=version, audit=True)
    return b, b.front(0), b.front(1)


def state(b):
    return (b.snapshot(), [dict(p.temp) for team in b.teams for p in team],
            b.rng.getstate(), list(b.log), b.ledger.report(b))


class SoulGroupDSpecial(unittest.TestCase):
    def test_live_engine_resistance_then_halves_then_cap_then_cover(self):
        for soul, kind in ((2052, '固定'), (2101, '百分比')):
            for version in range(1, 6):
                b, u, v = battle(soul, version=version)
                u.resist[kind] = 25
                u.give('粉伤上限', 1, 20)
                u.cover = 5
                b.pp(v, -1, [17226])
                self.assertEqual(b.damage(v, u, 64, kind), 15)
                self.assertEqual((v.pp[17226], u.pp[38250]),
                                 (20, 24) if version == 5 else (19, 25))
                self.assertEqual(b.damage(v, u, 32, kind), 12 if version == 5 else 20)
                self.assertEqual(u.temp['埃斯宾诺受伤次数'], 2 if version == 5 else 0)

    def test_live_engine_rechecks_actual_pp_after_cover_break(self):
        b, u, v = battle()
        b.pp(u, -5)
        b.pp(v, -1, [17226])
        self.assertEqual((sum(u.pp.values()), sum(v.pp.values())), (30, 30))
        u.cover = 5
        u.charges['琼林'] = 1
        self.assertEqual(b.damage(v, u, 100, '固定'), 45)
        self.assertEqual((sum(u.pp.values()), sum(v.pp.values())), (54, 31))
        self.assertEqual(v.hp, v.maxhp)

    def test_live_engine_excludes_bonus_true_conversion_bench_and_absorption(self):
        b, u, v = battle(2101, right=(3311,), bench=(3432,))
        c = Cast(v, u, v.skills[38633], True, bonus=True)
        self.assertEqual(b.damage(v, u, 100, '固定', cast=c), 100)
        u.cover = 50
        self.assertEqual(b.damage(v, u, 100, '百分比'), 0)
        v.element = '神灵'
        self.assertEqual(b.damage(v, u, 100, '固定'), 100)
        v.element = '圣灵'
        b.switch(0, 1)
        self.assertEqual(b.damage(v, u, 100, '固定'), 100)
        self.assertFalse(u.temp['埃斯宾诺受伤次数'])

    def test_live_mirrors_stop_at_mixed_limits_with_or_without_audit(self):
        for own, foe, hits in ((2052, 2052, (8, 8)), (2052, 2101, (8, 8)),
                               (2101, 2052, (9, 8)), (2101, 2101, (10, 10))):
            for zero in (True, False):
                outcomes = []
                for audit in (True, False):
                    left, right = [dict(uid=4866, soul=s, panel={'hp': 10000}) for s in (own, foe)]
                    b = Battle([left], [right], experimental=True, audit=audit, rules_version=5)
                    u, v = b.front(0), b.front(1)
                    if zero:
                        b.pp(u, -99)
                        b.pp(v, -99)
                    self.assertEqual(b.damage(v, u, 64, '固定'), 64 if zero else 32)
                    self.assertEqual(tuple(p.temp['埃斯宾诺受伤次数'] for p in (u, v)), hits)
                    if audit:
                        report = b.ledger.report(b)
                        self.assertEqual(len(report['events']), 1 + 2*sum(hits))
                        self.assertTrue(all(row['residual'] == 0 for row in report['net']))
                    outcomes.append((b.snapshot(), b.rng.getstate(), b.log))
                self.assertEqual(*outcomes)

    def test_pinned_owner_variants_and_flags(self):
        self.assertEqual(set(special.MARKS), {2052, 2101})
        for soul, args in ((2052, (0, 1, 1)), (2101, (1, 1, 1))):
            uid, eid, raw, active, missing = special.MARKS[soul]
            self.assertEqual((uid, eid, raw), (4866, 2475, args))
            self.assertEqual(_verified(soul, eid, raw), args)
            self.assertIn(soul, {m['id'] for m in roster()[uid]['souls']})
            self.assertTrue(active.strip() and missing.strip())

    def assert_ignored(self, b, u, v, kind='固定'):
        initial = state(b)
        self.assertEqual(special.before_extra_damage(b, u, v, kind, 64), 64)
        special.after_extra_damage(b, u, v, kind, 32)
        self.assertEqual(state(b), initial)

    def test_no_legacy_or_standard_dispatch(self):
        for soul in special.MARKS:
            for version in range(1, 5):
                self.assert_ignored(*battle(soul, version=version))
        b = Battle([4950], [3311], rules_version=5, audit=True)
        self.assert_ignored(b, b.front(0), b.front(1))

    def test_only_live_front_pair_matching_owner_and_both_ids(self):
        b, u, v = battle(2101, right=(2724, 3311), bench=(3432,))
        for obj, attr, wrong in ((b, 'experimental', False), (u, 'trial_only', False),
                                 (u, 'uid', 4861), (u, 'soul', 2046), (u, 'soul_eid', 2468),
                                 (u, 'hp', 0), (v, 'hp', 0)):
            old = getattr(obj, attr)
            setattr(obj, attr, wrong)
            self.assert_ignored(b, u, v)
            setattr(obj, attr, old)
        b.switch(1, 1)
        self.assert_ignored(b, u, v)
        b.switch(0, 1)
        self.assert_ignored(b, u, b.front(1))

    def test_unrelated_kinds_and_zero_loss_do_not_spend_first_response(self):
        for soul in special.MARKS:
            b, u, v = battle(soul)
            for kind in ('攻击', '真实', '消耗', '归零', '附加', '额外'):
                self.assert_ignored(b, u, v, kind)
            initial = state(b)
            self.assertEqual(special.before_extra_damage(b, u, v, '百分比', 0), 0)
            for loss in (0, -1):
                special.after_extra_damage(b, u, v, '固定', loss)
            self.assertEqual(state(b), initial)
            special.after_extra_damage(b, u, v, '固定', 1)
            self.assertEqual(u.temp['埃斯宾诺受伤次数'], 1)

    def test_pure_integer_reduction_uses_live_totals_and_eight_halvings_per_hit(self):
        for soul in special.MARKS:
            b, u, v = battle(soul)
            # Keep 20 PP on the opposing first skill. Vary the total on all five slots.
            b.pp(v, -20, list(v.skills)[1:])
            for total, expected in ((40, 100), (39, 201), (20, 201), (19, 403), (0, 403)):
                b.pp(u, -99)
                b.pp(u, min(25, total), [38250])
                b.pp(u, max(0, total-25), [38251])
                initial = state(b)
                for kind in ('固定', '百分比'):
                    result = special.before_extra_damage(b, u, v, kind, 403)
                    self.assertIs(type(result), int)
                    self.assertEqual(result, expected)
                self.assertEqual(state(b), initial)
            b.pp(u, 99)
            b.pp(v, -19)
            for _ in range(12):
                self.assertEqual(special.before_extra_damage(b, u, v, '固定', 512), 2)
                self.assertEqual(special.before_extra_damage(b, u, v, '百分比', 255), 0)

    def test_zero_denominator_skips_ratio_but_keeps_both_response_paths(self):
        for own in (True, False):
            b, u, v = battle()
            b.pp(v, -99)
            if not own:
                b.pp(u, -99)
            self.assertEqual(special.before_extra_damage(b, u, v, '固定', 512), 512)
            before = v.hp
            special.after_extra_damage(b, u, v, '固定', 1)
            self.assertEqual(sum(v.pp.values()), 31 if own else 0)
            self.assertEqual(before-v.hp, 0 if own else 240)

    def test_only_the_leading_body_counts(self):
        b, u, v = battle(2101, right=(4950,))
        spare = dict(v.reserve.pp)
        self.assertEqual(special.before_extra_damage(b, u, v, '固定', 64), 32)
        b.pp(v, -4, [38566])
        special.after_extra_damage(b, u, v, '固定', 8)
        self.assertEqual(v.reserve.pp, spare)
        self.assertEqual((v.pp[38566], u.pp[38250]), (20, 21))

    def test_response_rechecks_pp_after_a_cover_break(self):
        b, u, v = battle()
        b.pp(u, -5)
        b.pp(v, -1, [17226])
        self.assertEqual(sum(u.pp.values()), sum(v.pp.values()))
        self.assertEqual(special.before_extra_damage(b, u, v, '固定', 100), 50)
        b.pp(u, 1)  # PP changed between the two callbacks.
        special.after_extra_damage(b, u, v, '固定', 5)
        self.assertEqual((v.pp[17226], u.pp[38250]), (20, 20))
        self.assertEqual(v.hp, v.maxhp)

    def test_restore_total_debits_all_preexisting_tied_highest_only(self):
        for soul in special.MARKS:
            b, u, v = battle(soul)
            b.pp(u, -10, [38250])
            b.pp(v, -2, [17226, 23977])
            special.after_extra_damage(b, u, v, '百分比', 1)
            self.assertEqual(sum(v.pp.values()), 31)
            self.assertEqual(list(u.pp.values()), [11, 5, 5, 11, 5])
            self.assertFalse(v.value('受疗降低'))
            # The foe is now full. No further debit or anti-heal.
            special.after_extra_damage(b, u, v, '固定', 1)
            self.assertEqual(list(u.pp.values()), [11, 5, 5, 11, 5])
            self.assertFalse(v.value('受疗降低'))

    def test_numerical_debit_above_99_does_not_trigger_pp_clear_protection(self):
        b, u, v = battle(right=(dict(uid=4942, moves=[10200, 10201, 20056, 20057, 38524]),))
        b.pp(u, -10, [38250])
        u.memory['琼华之庇'] = 1
        self.assertEqual(b.pp(v, -35), -145)
        special.after_extra_damage(b, u, v, '固定', 1)
        self.assertEqual(sum(v.pp.values()), 165)
        self.assertEqual(list(u.pp.values()), [0, 5, 5, 0, 5])
        self.assertEqual(u.memory['琼华之庇'], 1)
        self.assertEqual(v.value('受疗降低'), 100)

    def test_only_new_zero_blocks_both_skill_and_passive_heals_for_two_turns(self):
        b, u, v = battle(2101)
        b.pp(u, -5, [29255])  # Already empty.
        b.pp(v, -1, [17226])
        special.after_extra_damage(b, u, v, '固定', 1)
        self.assertFalse(v.value('受疗降低'))
        b.pp(v, -20)
        v.hp -= 100
        v.acted = True
        special.after_extra_damage(b, u, v, '百分比', 1)
        self.assertEqual(u.pp[38250], 0)
        for expected in (0, 0, 10):
            for skill in (True, False):
                self.assertEqual(b.heal(v, 10, skill=skill), expected)
            v.turn += 1
            v.reset_turn()

    def test_new_zero_does_not_shorten_a_longer_full_heal_block(self):
        b, u, v = battle()
        v.give('受疗降低', 4, 100)
        b.pp(v, -20)
        special.after_extra_damage(b, u, v, '百分比', 1)
        self.assertEqual(u.pp[38250], 0)
        self.assertEqual(v.effects['受疗降低'].stop, v.turn + 4)

    def test_equal_total_selects_first_tied_minimum_in_configured_slot_order(self):
        b, u, v = battle()
        u.pp.update({38250: 0, 29255: 0, 29256: 5, 38251: 15, 38252: 5})
        b.pp(v, -6, [17226])
        self.assertEqual(sum(u.pp.values()), sum(v.pp.values()))
        self.assertEqual(special.before_extra_damage(b, u, v, '固定', 64), 32)
        u.hp -= 500
        u.give('禁疗', 1)
        b.ledger = Ledger(b)
        special.after_extra_damage(b, u, v, '固定', 1)
        self.assertEqual(list(u.pp.values()), [4, 0, 5, 15, 5])
        self.assertEqual(list(v.pp.values()), [13, 4, 0, 4])
        self.assertEqual((u.maxhp-u.hp, v.maxhp-v.hp), (260, 240))
        self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_fifth_slot_receives_actual_removed_pp_and_excess_does_not_spill(self):
        for low, expected in ((0, 3), (4, 5)):
            b, u, v = battle(2101)
            u.pp.update({38250: 5, 29255: 5, 29256: 5, 38251: 5, 38252: low})
            b.pp(v, -1, [23976])
            special.after_extra_damage(b, u, v, '百分比', 1)
            self.assertEqual(list(u.pp.values()), [5, 5, 5, 5, expected])
            self.assertEqual(sum(v.pp.values()), 27)

    def test_unchanged_hp_hits_both_immediate_slots_via_bench_true_damage(self):
        for soul in special.MARKS:
            b, u, _ = battle(soul, right=(3311, 2724, dict(uid=3432, panel={'hp': 100}), 4950))
            b.switch(1, 1)
            v = b.front(1)
            v.cover = 240
            b.pp(u, -99)
            b.ledger = Ledger(b)
            special.after_extra_damage(b, u, v, '固定', 1)
            self.assertEqual([p.maxhp-p.hp for p in b.teams[1]], [240, 0, 99, 0])
            report = b.ledger.report(b)
            self.assertEqual([e['kind'] for e in report['events']], ['固定', '恢复', '真实', '真实'])
            self.assertTrue(all(row['residual'] == 0 for row in report['net']))

    def test_no_wrapping_skipping_or_bypassing_bench_protection(self):
        for case in ('edge', 'dead', 'vanished', 'protected'):
            b, u, v = battle(right=(2724, 3432, 4500 if case == 'protected' else 3311))
            near, far = b.teams[1][1:]
            if case == 'dead':
                near.hp = 0
            if case == 'vanished':
                near.memory['消逝'] = 1
            b.pp(u, -99)
            v.give('免固定', 1)
            before = near.hp
            special.after_extra_damage(b, u, v, '百分比', 1)
            self.assertEqual(before-near.hp, 240 if case == 'edge' else 0)
            self.assertEqual(far.hp, far.maxhp)

    def test_partial_or_lethal_drain_never_splashes(self):
        for hp, cover in ((100, 0), (300, 239)):
            b, u, v = battle(2101, right=(2724, 3432))
            b.pp(u, -99)
            v.hp, v.cover = hp, cover
            u.hp -= 500
            special.after_extra_damage(b, u, v, '固定', 1)
            self.assertEqual(v.hp, max(0, hp-240+cover))
            self.assertEqual(u.hp, u.maxhp-500+min(hp, 240-cover))
            self.assertEqual(b.teams[1][1].hp, b.teams[1][1].maxhp)

    def test_revived_foe_has_no_net_hp_loss_even_with_credited_drain(self):
        b, u, v = battle(right=(2724, 3432))
        b.pp(u, -99)
        u.hp -= 500
        v.hp = 100
        v.temp['无圣显'] = 1
        b.ledger = Ledger(b)
        special.after_extra_damage(b, u, v, '百分比', 1)
        self.assertEqual((v.hp, u.hp), (v.maxhp, u.maxhp-400))
        self.assertEqual(b.teams[1][1].hp, b.teams[1][1].maxhp-240)
        self.assertTrue(all(row['residual'] == 0 for row in b.ledger.report(b)['net']))

    def test_lethal_reflection_cancels_the_followup(self):
        b, u, v = battle(2101, right=(2724, 3432))
        b.pp(u, -99)
        u.hp = 1
        v.give('弹粉', 1)
        special.after_extra_damage(b, u, v, '百分比', 1)
        self.assertEqual((u.hp, v.hp), (0, v.maxhp))
        self.assertEqual(b.teams[1][1].hp, b.teams[1][1].maxhp)

    def test_mixed_kinds_share_response_limit_but_not_per_hit_reduction(self):
        for soul, limit in ((2052, 8), (2101, 10)):
            b, u, v = battle(soul, bench=(3432,))
            for i in range(limit):
                b.pp(v, -1, [17226])
                special.after_extra_damage(b, u, v, ('固定', '百分比')[i % 2], 1)
                self.assertEqual(v.pp[17226], 20)
            b.switch(0, 1)
            b.switch(0, 0)
            b.pp(v, -1, [17226])
            self.assertEqual(special.before_extra_damage(b, u, v, '固定', 64), 32)
            special.after_extra_damage(b, u, v, '固定', 1)
            self.assertEqual(v.pp[17226], 19)
            u.turn += 1
            u.reset_turn()
            special.after_extra_damage(b, u, v, '固定', 1)
            self.assertEqual(v.pp[17226], 20)

    def test_mirror_reserves_response_before_any_nested_drain(self):
        for soul, limit in ((2052, 8), (2101, 10)):
            b, u, v = battle(soul, right=(dict(uid=4866, soul=soul),))
            b.pp(u, -99)
            b.pp(v, -99)
            calls = [0, 0]

            def reenter(actor, target, amount, kind, *, skill):
                calls[actor.side] += 1
                self.assertEqual((amount, kind, skill), (240, '固定', False))
                self.assertEqual(actor.temp['埃斯宾诺受伤次数'], calls[actor.side])
                self.assertLessEqual(calls[actor.side], limit)
                special.after_extra_damage(b, target, actor, kind, amount)
                return amount

            with patch.object(b, 'drain', side_effect=reenter):
                special.after_extra_damage(b, u, v, '固定', 1)
            self.assertEqual(calls, [limit, limit])
