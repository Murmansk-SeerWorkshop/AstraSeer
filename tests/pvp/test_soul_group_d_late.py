"""Offline checks of group D's late trial callbacks, independent of registration."""
import unittest

from pvp import soul_group_d_late as souls
from pvp.attack_rules import stats
from pvp.engine import Battle
from pvp.soul_terms import _verified
from pvp.state import Cast


OWNERS = {2117: 4921, 2128: 4933, 2141: 4942, 2147: 4947,
          2172: 4971, 2144: 4995, 753: 5000}


def field(mark, *, bench=False, **panel):
    member = dict(uid=OWNERS[mark], soul=mark, panel={'hp': 1000, **panel})
    # Open before the new dispatcher, then exercise the rule-5 callbacks once.
    team = [4808, member] if bench else [member, 4808]
    b = Battle(team, [dict(uid=2724, panel={'hp': 1000})], audit=True,
               experimental=True, rules_version=4)
    if bench:
        b.switch(0, 1)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def attack(u, v, **options):
    move = next(m for m in u.skills.values() if m.attack)
    return Cast(u, v, move, True, power=move.power, **options)


def advance(b):
    b.turn += 1
    for side in b.order:
        unit = b.front(side)
        unit.turn = b.turn
        unit.reset_turn()


class LateTrialSouls(unittest.TestCase):
    def test_all_bindings_and_unrelated_mark(self):
        self.assertEqual(set(souls.MARKS), set(OWNERS))
        for mark, (uid, eid, args, active, missing) in souls.MARKS.items():
            with self.subTest(mark=mark):
                _, u, _ = field(mark)
                self.assertEqual((uid, eid), (u.uid, u.soul_eid))
                self.assertEqual(_verified(mark, eid, args), args)
                self.assertTrue(active and missing)
        b, v, u = field(753)
        u.hp = 100
        state = b.snapshot()
        for hook in (souls.enter, souls.start, souls.finish):
            hook(b, u, v)
        self.assertEqual(b.snapshot(), state)

    def test_2117_opener_records_once_and_uses_post_cost_cap(self):
        b, u, v = field(2117)
        before = u.base.copy()
        souls.enter(b, u, v)
        self.assertEqual((u.hp, u.maxhp, v.maxhp), (800, 800, 1000))
        for stat in ('atk', 'def', 'spa', 'spd', 'spe'):
            self.assertEqual(u.base[stat], before[stat] + 200)
        b.limit_hp(v, 500)
        stats_before = v.base.copy()
        u.entries += 1
        souls.enter(b, u, v)
        self.assertEqual((u.maxhp, u.base['atk']), (800, before['atk'] + 200))
        self.assertEqual((v.maxhp, v.hp), (600, 500))
        for stat in ('atk', 'def', 'spa', 'spd', 'spe'):
            self.assertEqual(v.base[stat], stats_before[stat] - 100)
        b.set_hp(u, 100, '测试')
        u.give('受疗降低', 1, 50)
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 200)
        self.assertTrue(all(x['residual'] == 0 for x in b.ledger.report(b)['net']))

    def test_2117_no_false_battle_start_or_overflow(self):
        b, u, v = field(2117, bench=True)
        souls.enter(b, u, v)
        self.assertEqual(u.maxhp, 1000)
        u.hp = 999
        souls.finish(b, u, v)
        self.assertEqual((u.maxhp, u.hp), (1000, 1000))
        u.hp = 0
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 0)

    def test_2117_equal_cap_or_unsafe_panel_does_not_exchange(self):
        for cap, attack_value in ((800, 270), (500, 100)):
            with self.subTest(cap=cap, attack=attack_value):
                b, u, v = field(2117)
                b.limit_hp(v, cap)
                v.base['atk'] = attack_value
                prior = v.info()
                souls.enter(b, u, v)
                self.assertEqual(v.info(), prior)

    def test_2128_team_loss_self_loss_and_equal_offense(self):
        for atk, spa, expected in ((301, 300, 1.75), (300, 301, 1.15), (300, 300, 1.0)):
            with self.subTest(atk=atk, spa=spa):
                b, u, v = field(2128, atk=atk, spa=spa)
                ally = b.teams[0][1]
                ally.limit_hp(1000)
                ally.hp, u.hp = 100, 900
                souls.enter(b, u, v)
                c = attack(u, v, multiplier=2)
                souls.prepare(b, c)
                self.assertAlmostEqual(c.multiplier, 2 * expected)
                c = attack(u, v, missed=True)
                souls.prepare(b, c)
                self.assertEqual(c.multiplier, 1)

    def test_2128_reentry_preserves_opening_and_rounds_down(self):
        b, u, v = field(2128, atk=100, spa=300)
        souls.enter(b, u, v)
        u.entries += 1
        u.base['atk'] = 500
        b.teams[0][1].hp = 0
        u.hp = 901
        souls.enter(b, u, v)
        c = attack(u, v)
        souls.prepare(b, c)
        self.assertEqual(c.multiplier, 1)

    def test_2128_vanished_or_nonopening_member(self):
        for bench in (True, False):
            with self.subTest(bench=bench):
                b, u, v = field(2128, atk=301, spa=100, bench=bench)
                souls.enter(b, u, v)
                ally = b.teams[0][1-u.slot]
                ally.hp = 0
                ally.memory['消逝'] = 1
                u.hp = 900
                c = attack(u, v)
                souls.prepare(b, c)
                self.assertEqual(c.multiplier, 1 if bench else 1.15)

    def test_2141_ice_curse_and_unboosted_turn_are_independent(self):
        b, u, v = field(2141)
        souls.enter(b, u, v)
        self.assertFalse(b.purge(u))
        self.assertEqual(b.damage(v, u, 100, '攻击'), 50)
        self.assertEqual(b.damage(v, u, 100, '百分比'), 100)
        v.stages['def'] = 1
        souls.start(b, u, v)
        b.clear_stages(v)
        self.assertEqual(u.temp['增伤'], 0)
        for i in range(4):
            c = attack(u, v)
            souls.prepare(b, c)
            self.assertEqual(c.crit, i < 3)
            self.assertEqual(c.ignore_reduction, .2 if i < 3 else 0)
            advance(b)
            souls.start(b, u, v)
            self.assertEqual(u.temp['增伤'], .5)
        u.reset_field()
        self.assertEqual(u.value('减伤'), 0)

    def test_2141_no_curse_from_late_boost(self):
        b, u, v = field(2141)
        souls.start(b, u, v)
        v.stages['atk'] = 1
        c = attack(u, v)
        souls.prepare(b, c)
        self.assertFalse(c.crit)
        self.assertEqual(u.temp['增伤'], .5)

    def test_2147_pre_damage_priority_and_ignore_only_positive_defense(self):
        b, u, v = field(2147)
        c = attack(u, v)
        m = next(m for m in u.skills.values() if not m.attack)
        v.stages['def'] = 1
        souls.prepare(b, c)
        self.assertEqual(stats(c, 'atk', 'def')[1], v.base['def'])
        self.assertEqual(v.stages['def'], 1)
        b.clear_stages(v)
        advance(b)
        self.assertEqual(souls.priority_bonus(b, u, c.id), 0)
        v.stages['def'] = -1
        souls.prepare(b, c)
        self.assertLess(stats(c, 'atk', 'def')[1], v.base['def'])
        self.assertEqual(souls.priority_bonus(b, u, c.id), 0)
        advance(b)
        self.assertEqual(souls.priority_bonus(b, u, c.id), 2)
        self.assertEqual(souls.priority_bonus(b, u, m.id), 0)
        self.assertEqual(souls.priority_bonus(b, u, c.id), 2)
        advance(b)
        self.assertEqual(souls.priority_bonus(b, u, c.id), 0)

    def test_2147_two_round_timers_overlap_then_expire(self):
        b, u, v = field(2147)
        u.hp = 100
        souls.start(b, u, v)
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 400)
        advance(b)
        u.status['中毒'] = u.turn + 1
        souls.start(b, u, v)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 50)
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 650)
        advance(b)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 50)
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 600)
        advance(b)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 100)

    def test_2147_damage_threshold_counts_failed_attacks_but_not_status(self):
        for own, foe, expected in ((100, 99, 1), (100, 100, 0), (None, 0, 1), (None, None, 0)):
            with self.subTest(own=own, foe=foe):
                b, u, v = field(2147)
                if own is not None:
                    souls.used(b, attack(u, v, damage=own))
                else:
                    souls.used(b, Cast(u, v, u.skills[29457], True))
                if foe is not None:
                    souls.opponent_used(b, u, attack(v, u, invalid=not foe, damage=foe))
                souls.finish(b, u, v)
                self.assertEqual(u.value('增伤'), 0)
                advance(b)
                self.assertEqual(u.value('增伤'), expected)
                advance(b)
                self.assertEqual(u.value('增伤'), 0)

    def test_2147_return_does_not_inherit_or_accept_old_cast(self):
        b, u, v = field(2147)
        c = attack(u, v, damage=130)
        souls.used(b, c)
        b.switch(0, 1)
        b.switch(0, 0)
        souls.used(b, c)
        souls.finish(b, u, v)
        advance(b)
        self.assertEqual(u.value('增伤'), 0)

    def test_2172_first_turn_clear_counts_categories_and_honors_lock(self):
        b, u, v = field(2172)
        v.shield = v.cover = 100
        v.status.update(中毒=3, 流血=3)
        b.change(v, 1)
        v.give('锁强化', 1)
        souls.enter(b, u, v)
        self.assertEqual((v.shield, v.cover, v.status, v.up), (0, 0, {}, 6))
        self.assertEqual((u.charges['洞天机'], v.value('封属')), (3, 1))
        advance(b)
        v.shield = 50
        souls.enter(b, u, v)
        self.assertEqual((v.shield, v.up, v.value('封属')), (50, 6, 0))

    def test_2172_empty_entry_and_skill_priority_snapshot(self):
        b, u, v = field(2172)
        souls.enter(b, u, v)
        self.assertEqual((u.charges['洞天机'], v.value('封属')), (0, 0))
        u.hp = 1
        v.temp['本招先制'] = 1
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 1)
        v.temp['精灵先制'] = 1
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 334)
        v.temp['精灵先制'] = -1
        v.stages['spe'] = 1
        souls.finish(b, u, v)
        self.assertEqual(u.hp, 667)

    def test_2144_side_immunity_is_one_charge_and_requires_no_boost(self):
        b, u, v = field(2144)
        b.change(u, 1)
        souls.start(b, u, v)
        self.assertTrue(b.inflict(v, u, '流血'))
        b.clear_stages(u)
        souls.start(b, u, v)
        ally = b.teams[0][1]
        self.assertFalse(b.inflict(v, ally, '中毒'))
        self.assertTrue(b.inflict(v, ally, '中毒'))

    def test_2144_second_action_checks_immunity_not_cover_or_resistance(self):
        for own in (False, True):
            with self.subTest(own=own):
                b, u, v = field(2144)
                c = attack(u, v) if own else attack(v, u)
                c.target.temp['使用技能'] = 1
                def dispatch():
                    if own:
                        souls.used(b, c)
                    else:
                        souls.opponent_used(b, u, c)

                v.cover, v.resist['百分比'] = 200, 100
                dispatch()
                c.first = False
                dispatch()
                self.assertFalse(u.value('必中'))
                v.give('免百分比', 1)
                dispatch()
                self.assertIn('石化', v.status)
                self.assertEqual(b.damage(v, u, 100, '攻击'), 0)
                self.assertEqual(b.damage(v, u, 100, '固定'), 0)
                self.assertEqual(b.damage(v, u, 100, '真实'), 100)
                self.assertFalse(b.purge(u))
                advance(b)
                self.assertTrue(u.value('必中'))
                advance(b)
                self.assertFalse(u.value('必中'))

    def test_2144_stale_target_cannot_trigger_petrify(self):
        b, u, v = field(2144)
        c = attack(u, v)
        c.first = False
        v.temp['使用技能'] = 1
        v.give('免百分比', 1)
        v.entries += 1
        souls.used(b, c)
        self.assertFalse(u.value('必中'))
        self.assertNotIn('石化', v.status)

    def test_753_element_only_on_success_and_inherent_protection(self):
        b, u, v = field(753)
        v.give('锁回合', 1)
        souls.enter(b, u, v)
        self.assertEqual(v.charges['技能无效'], 0)
        self.assertFalse(b.purge(u))
        self.assertFalse(b.inflict(v, u, '中毒'))
        self.assertFalse(b.change(u, -1))
        advance(b)
        v.give('先制', 1)
        souls.enter(b, u, v)
        self.assertFalse(v.value('先制'))
        self.assertEqual(v.charges['技能无效'], 1)
        mid = next(iter(v.skills))
        self.assertTrue(b.execute(v, mid, True).invalid)
        self.assertEqual(v.charges['技能无效'], 0)

    def test_753_energy_before_life_and_distinct_missing_pp(self):
        b, u, v = field(753)
        u.hp = 401
        b.pp(u, -2, list(u.pp)[:3])
        initial = u.pp.copy()
        souls.finish(b, u, v)
        self.assertEqual((u.hp, v.hp), (651, 701))
        self.assertEqual(sorted(u.pp[k] - initial[k] for k in u.pp), [0, 0, 0, 1, 1])
        v.hp = 0
        b.pp(u, 99)
        b.pp(u, -2, [31140])
        souls.finish(b, u, v)
        self.assertEqual((u.hp, u.pp[31140]), (901, u.skills[31140].pp - 1))

    def test_753_eternity_uses_opening_hp_not_numeric_priority(self):
        b, u, v = field(753)
        souls.start(b, u, v)
        self.assertFalse(u.value('必先'))
        v.hp -= 1
        advance(b)
        souls.start(b, u, v)
        u.hp = 1
        self.assertTrue(u.value('必先'))
        self.assertEqual(souls.priority_bonus(b, u, 31140), 0)
        self.assertFalse(b.purge(u))
        advance(b)
        souls.start(b, u, v)
        self.assertFalse(u.value('必先'))
        # Do not shorten an existing two-turn entry grant from skill effect 754.
        u.hp = u.maxhp
        u.give('必先', 2)
        souls.start(b, u, v)
        advance(b)
        self.assertTrue(u.value('必先'))

    def test_753_lethal_reflection_stops_recovery(self):
        b, u, v = field(753)
        v.give('弹粉', 1)
        u.hp = 1
        b.pp(u, -1)
        before = u.pp.copy()
        souls.finish(b, u, v)
        self.assertEqual((u.hp, u.pp), (0, before))


class LateTrialEvents(unittest.TestCase):
    def test_2117_and_2128_bench_opening_precedes_entry_and_runs_once(self):
        for mark in (2117, 2128):
            with self.subTest(mark=mark):
                b = Battle([2724, dict(uid=OWNERS[mark], panel={'hp': 1000, 'atk': 401, 'spa': 400})],
                           [4808], experimental=True, rules_version=4)
                b.rules_version = 5
                u, v = b.teams[0][1], b.front(1)
                souls.initialize(b, u, v)
                u.base['spa'] += 1000
                souls.initialize(b, u, v)
                self.assertFalse(u.entries)
                self.assertFalse(v.memory['信仰对象'])
                advance(b)
                u.turn = b.turn
                b.switch(0, 1)
                if mark == 2117:
                    self.assertEqual((u.maxhp, u.base['atk'], u.memory['极龙记录']), (800, 601, 800))
                else:
                    self.assertEqual((u.memory['正邪'], b.teams[0][0].memory['信仰对象']), (1, u.uid))

    def test_2117_overflow_caps_and_departure_only_reverts_temporary_component(self):
        b, u, v = field(2117)
        souls.enter(b, u, v)
        b.set_hp(u, 650, '测试')
        souls.finish(b, u, v)
        self.assertEqual((u.hp, u.maxhp, u.charges['极龙临时上限']), (800, 850, 50))
        for _ in range(5):
            advance(b)
            b.set_hp(u, u.maxhp, '测试')
            souls.finish(b, u, v)
        self.assertEqual((u.maxhp, u.charges['极龙临时上限']), (1600, 800))
        b.limit_hp(u, 1630)
        souls.leave(b, u, v, '驱逐')
        souls.leave(b, u, v, '驱逐')
        self.assertEqual((u.hp, u.maxhp), (830, 830))
        self.assertFalse(any(row['residual'] for row in b.ledger.report(b)['net']))

    def test_2117_no_overflow_on_exact_heal_or_unverified_healing_modifier(self):
        b, u, v = field(2117)
        souls.enter(b, u, v)
        u.hp = 600
        souls.finish(b, u, v)
        self.assertEqual((u.hp, u.maxhp), (800, 800))
        u.give('受疗降低', 1, 100)
        souls.finish(b, u, v)
        self.assertEqual((u.hp, u.maxhp), (800, 800))
        advance(b)
        u.give('湮灭', 1)
        souls.finish(b, u, v)
        self.assertEqual((u.hp, u.maxhp), (800, 800))

    def test_2128_reduction_thresholds_piercing_and_other_packets(self):
        b, u, v = field(2128, atk=200, spa=201)
        souls.enter(b, u, v)
        for hp, expected in ((149, None), (150, 90), (299, 90), (899, 50), (900, 40), (1000, 40)):
            u.hp = hp
            self.assertEqual(souls.incoming_damage(b, u, v, '攻击', 100, attack(v, u)), expected)
        self.assertEqual(souls.incoming_damage(b, u, v, '攻击', 100, attack(v, u, ignore_reduction=.5)), 70)
        v.temp['减伤上限'] = 1
        self.assertEqual(souls.incoming_damage(b, u, v, '攻击', 100, None), 70)
        pending = u.temp.copy()
        for cast in (attack(v, u, missed=True), attack(v, u, bonus=True), attack(v, u, ignore_reduction=1)):
            self.assertIsNone(souls.incoming_damage(b, u, v, '攻击', 100, cast))
        for kind in ('固定', '百分比', '真实'):
            self.assertIsNone(souls.incoming_damage(b, u, v, kind, 100, None))
        self.assertEqual(u.temp, pending)

    def test_2128_positive_faith_banks_then_splits_actual_reduction(self):
        b, u, v = field(2128, atk=201, spa=200)
        ally = b.teams[0][1]
        ally.limit_hp(1000)
        u.hp = ally.hp = 600
        souls.enter(b, u, v)
        self.assertEqual(souls.incoming_damage(b, u, v, '攻击', 103, None), 61)
        self.assertFalse(u.memory['法之意念'])
        souls.turn_end(b, u, v)
        souls.turn_end(b, u, v)
        self.assertEqual(u.memory['法之意念'], 42)
        advance(b)
        souls.start(b, u, v)
        souls.start(b, u, v)
        self.assertEqual((u.hp, ally.hp, u.memory['法之意念']), (621, 621, 0))

    def test_2128_evil_grant_survives_until_one_attack_even_if_missed(self):
        b, u, v = field(2128, atk=201, spa=202)
        souls.enter(b, u, v)
        souls.incoming_damage(b, u, v, '攻击', 100, None)
        souls.turn_end(b, u, v)
        u.reset_field()
        advance(b)
        souls.start(b, u, v)
        souls.use(b, u, v, Cast(u, v, u.skills[29425], True))
        souls.use(b, u, v, attack(u, v, bonus=True))
        self.assertEqual((u.charges['意念附伤'], v.hp), (60, 1000))
        v.cover = 10
        souls.use(b, u, v, attack(u, v, missed=True))
        souls.use(b, u, v, attack(u, v))
        self.assertEqual((u.charges['意念附伤'], v.cover, v.hp), (0, 0, 950))
        souls.incoming_damage(b, u, v, '攻击', 100, None)
        u.entries += 1
        souls.turn_end(b, u, v)
        self.assertFalse(u.memory['法之意念'])

    def test_2128_clean_single_hit_credits_exact_increment_with_or_without_audit(self):
        results = []
        for audit in (True, False):
            b = Battle([dict(uid=4933, panel={'hp': 1000, 'atk': 250, 'spa': 300})],
                       [dict(uid=2724, panel={'hp': 2000})], experimental=True,
                       rules_version=5, audit=audit)
            u, v = b.front(0), b.front(1)
            b.set_hp(u, 500, '测试')
            c = b.execute(u, 38492, True)
            self.assertEqual(c.multiplier, 1.75)
            self.assertEqual(c.raw, c.damage)
            souls.after_attack(b, c)  # Rechecking cannot bank the same cast twice.
            b.trigger('end', u, v)
            results.append((c.damage, u.memory['法之意念'], b.rng.getstate()))
            if audit:
                self.assertEqual(u.memory['法之意念'], c.damage - c._formula['base'])
                self.assertGreater(u.memory['法之意念'], 0)
        self.assertEqual(results[0], results[1])

    def test_2128_does_not_guess_outgoing_credit_through_a_shield_or_floor(self):
        b, u, v = field(2128, atk=250, spa=300)
        souls.enter(b, u, v)
        u.hp = 500
        for options in ({'floor': 100}, {'hits': 2}, {'multiplier': 2}, {'limited': True}):
            c = attack(u, v, raw=175, damage=175, **options)
            souls.prepare(b, c)
            souls.after_attack(b, c)
        v.shield = 10
        c = b.execute(u, 38492, True)
        self.assertGreater(c.raw, c.damage)
        souls.turn_end(b, u, v)
        self.assertFalse(u.memory['法之意念'])

    def test_2141_fixed_reduction_uses_real_post_resistance_pre_cover_hook_once(self):
        for version in range(1, 6):
            with self.subTest(version=version):
                b, u, v = field(2141)
                b.rules_version = version
                u.resist['固定'], u.cover = 20, 10
                self.assertEqual(b.damage(v, u, 104, '固定'), 31 if version == 5 else 73)
                self.assertEqual(b.damage(v, u, 101, '百分比'), 101)
                self.assertIsNone(souls.incoming_damage(b, u, v, '固定', 100, None))
        for mark in OWNERS.keys() - {2141}:
            b, u, v = field(mark)
            self.assertIsNone(souls.before_extra_damage(b, u, v, '固定', 101))

    def test_2141_ko_purges_and_freezes_independently_without_sacrifice(self):
        for lock, immune, sacrifice in ((False, False, False), (True, False, False),
                                        (False, True, False), (False, False, True)):
            with self.subTest(lock=lock, immune=immune, sacrifice=sacrifice):
                b, u, v = field(2141)
                v.give('先制', 2)
                if lock:
                    v.give('锁回合', 2)
                if immune:
                    v.give('免异常', 2, removable=False)
                souls.defeated(b, u, v)
                self.assertTrue(v.value('先制'))
                u.acted = True  # Interruption before v acts still advances both clocks.
                if sacrifice:
                    b.sacrifice(u)
                else:
                    b.damage(v, u, u.hp, '真实')
                b.resolve_ko()
                self.assertEqual(bool(v.value('先制')), lock or sacrifice)
                self.assertEqual('冰封' in v.status, not (immune or sacrifice))

    def test_2147_next_turn_attaches_half_total_before_accuracy_not_hit(self):
        b, u, v = field(2147)
        souls.used(b, attack(u, v, damage=170))
        souls.opponent_used(b, u, attack(v, u, damage=31))
        souls.finish(b, u, v)
        souls.use(b, u, v, attack(u, v))
        self.assertEqual(v.hp, 1000)
        advance(b)
        v.cover = 10
        souls.use(b, u, v, Cast(u, v, u.skills[29457], True))
        souls.use(b, u, v, attack(u, v, bonus=True))
        self.assertEqual(v.cover, 10)
        c = attack(u, v, invalid=True)
        souls.use(b, u, v, c)
        souls.prepare(b, c)
        self.assertEqual((v.hp, u.value('增伤')), (910, 0))
        advance(b)
        self.assertEqual(souls.priority_bonus(b, u, c.id), 2)
        souls.use(b, u, v, attack(u, v))
        self.assertEqual(v.hp, 910)

    def test_2147_no_recheck_of_boosts_during_prepare_or_on_stale_cast(self):
        b, u, v = field(2147)
        v.stages['spe'] = 1
        c = attack(u, v)
        souls.use(b, u, v, c)
        b.clear_stages(v)
        souls.prepare(b, c)
        stale = attack(u, v)
        v.entries += 1
        souls.use(b, u, v, stale)
        advance(b)
        self.assertEqual(souls.priority_bonus(b, u, c.id), 0)
        souls.use(b, u, v, attack(u, v, missed=True))
        advance(b)
        self.assertEqual(souls.priority_bonus(b, u, c.id), 2)

    def test_2147_victory_guard_requires_martial_foe_and_closes_after_one_block(self):
        b, u, v = field(2147)
        souls.start(b, u, v)
        self.assertFalse(u.charges['胜之道'])
        b = Battle([4947], [4766], experimental=True, rules_version=5)
        u, v = b.front(0), b.front(1)
        self.assertTrue(u.charges['胜之道'])
        for mid in (29045, 37910):  # Status or inherent piercing.
            c = Cast(v, u, v.skills[mid], True)
            souls.opponent_use(b, u, v, c)
            self.assertFalse(c.invalid)
        v.charges['穿免攻'] = 1
        c = Cast(v, u, v.skills[37909], True)
        souls.opponent_use(b, u, v, c)
        self.assertFalse(c.invalid)
        self.assertEqual(v.charges.pop('穿免攻'), 1)
        souls.opponent_use(b, u, v, c)
        self.assertTrue(c.invalid and c.blocked)
        self.assertFalse(u.charges['胜之道'])
        other = Cast(v, u, v.skills[37909], True)
        souls.opponent_use(b, u, v, other)
        self.assertFalse(other.invalid)
        b.party[1]['不武'] = 2
        advance(b)
        souls.start(b, u, v)
        self.assertEqual(b.party[1]['不武'], 1)
        self.assertTrue(u.charges['胜之道'])

    def test_2172_dynamic_reduction_is_or_not_two_halves(self):
        b, u, v = field(2172)
        c = attack(v, u)
        u.temp['本招先制'] = -2
        self.assertIsNone(souls.incoming_damage(b, u, v, '攻击', 101, c))
        for priority, stage in ((-1, 0), (0, -1), (-1, -1)):
            u.temp['精灵先制'], u.stages['spa'] = priority, stage
            self.assertEqual(souls.incoming_damage(b, u, v, '攻击', 101, c), 50)
            self.assertIsNone(souls.incoming_damage(b, u, v, '固定', 101, None))
        c.ignore_reduction = .2
        self.assertEqual(souls.incoming_damage(b, u, v, '攻击', 101, c), 60)

    def test_2172_enemy_entry_counts_distinct_attack_types_and_caps_at_seven(self):
        b = Battle([4971, 4808], [2724, 4995], experimental=True, rules_version=4)
        b.rules_version = 5
        u, v = b.front(0), b.front(1)
        souls.enemy_entry(b, u, v)
        self.assertEqual(b.party[0]['天机'], 1)  # Two shadow attacks and two status moves.
        b.switch(1, 1)
        b.party[0]['天机'] = 4
        souls.enemy_entry(b, u, v)
        self.assertEqual(b.party[0]['天机'], 4)  # Departed foe.
        souls.enemy_entry(b, u, b.front(1))
        self.assertEqual(b.party[0]['天机'], 6)
        souls.enemy_entry(b, u, b.front(1))
        self.assertEqual(b.party[0]['天机'], 7)
        b.switch(0, 1)
        b.party[0]['天机'] = 0
        souls.enemy_entry(b, u, b.front(1))
        self.assertFalse(b.party[0]['天机'])

    def test_2172_oracle_forces_lowest_attack_even_with_lower_status_pp(self):
        b, u, v = field(2172)
        u.charges['洞天机'] = 2
        b.party[0]['天机'] = 3
        for mid in (17226, 23976):
            c = Cast(v, u, v.skills[mid], True)
            souls.opponent_use(b, u, v, c)
            souls.opponent_used(b, u, c)
        self.assertEqual((u.charges['洞天机'], b.party[0]['天机']), (2, 3))
        c = Cast(v, u, v.skills[12011], True)
        souls.opponent_use(b, u, v, c)
        self.assertEqual((u.charges['洞天机'], b.party[0]['天机']), (2, 1))
        self.assertEqual(souls.incoming_damage(b, u, v, '攻击', 100, c), 0)
        self.assertIsNone(souls.incoming_damage(b, u, v, '百分比', 100, None))
        self.assertFalse(c.invalid)
        self.assertIn('害怕', v.status)
        c.missed = True
        souls.opponent_used(b, u, c)
        souls.opponent_used(b, u, c)
        self.assertEqual(u.charges['洞天机'], 1)
        advance(b)
        self.assertIsNone(souls.incoming_damage(b, u, v, '攻击', 100, attack(v, u)))

    def test_2172_one_point_off_type_and_stale_cost(self):
        b, u, v = field(2172)
        v.element = '龙'
        c = attack(v, u)
        b.party[0]['天机'] = 1
        souls.opponent_use(b, u, v, c)
        self.assertEqual(b.party[0]['天机'], 0)
        self.assertNotIn('害怕', v.status)
        self.assertEqual(souls.incoming_damage(b, u, v, '攻击', 500, c), 0)
        advance(b)
        self.assertIsNone(souls.incoming_damage(b, u, v, '攻击', 500, c))
        u.charges['洞天机'] = 1
        v.pp[c.id] = 5  # Tied for the minimum, no 天机 left this turn.
        souls.opponent_use(b, u, v, c)
        v.entries += 1
        souls.opponent_used(b, u, c)
        self.assertEqual(u.charges['洞天机'], 1)

    def test_2144_first_actor_both_sides_drains_lowest_tied_slot_and_refills(self):
        for own in (True, False):
            with self.subTest(own=own):
                b, u, v = field(2144)
                b.pp(u, -3)
                first, second = list(v.pp)[:2]
                v.pp[first] = v.pp[second] = 1
                c = attack(u, v) if own else Cast(v, u, v.skills[second], True)
                if own:
                    souls.use(b, u, v, c)
                else:
                    souls.opponent_use(b, u, v, c)
                self.assertEqual((v.pp[first], v.pp[second]), (0, 1))
                self.assertTrue(all(u.pp[mid] == m.pp for mid, m in u.skills.items()))
                self.assertEqual(c.bypass, own)
                self.assertTrue(u.value('八方真武帝'))
                self.assertFalse(b.purge(u))
                self.assertFalse(b.damage(v, u, 80, '攻击'))
                self.assertEqual(b.damage(v, u, 80, '真实'), 80)
                advance(b)
                c = Cast(u, v, u.skills[29464], False)
                souls.use(b, u, v, c)
                self.assertTrue(c.bypass)
                advance(b)
                c = attack(u, v)
                c.first = False
                souls.use(b, u, v, c)
                self.assertFalse(c.bypass)

    def test_2144_nonzero_after_debit_and_second_or_stale_cast_no_guard(self):
        b, u, v = field(2144)
        v.pp[23976] = 2
        c = attack(u, v)
        souls.use(b, u, v, c)
        self.assertEqual(v.pp[23976], 1)
        self.assertFalse(c.bypass)
        c.first = False
        souls.use(b, u, v, c)
        c.first = True
        v.entries += 1
        souls.use(b, u, v, c)
        self.assertEqual(v.pp[23976], 1)
        self.assertFalse(u.value('八方真武帝'))

    def test_753_void_only_after_direct_positive_damage_and_one_attack(self):
        b, u, v = field(753)
        for options in ({}, {'damage': 4, 'bonus': True}, {'damage': 4, 'invalid': True}):
            souls.on_attack(b, u, v, attack(v, u, **options))
        self.assertFalse(u.charges['免攻击'])
        c = attack(v, u)
        c.damage = b.damage(v, u, 100, '攻击', cast=c)
        souls.on_attack(b, u, v, c)
        self.assertEqual(b.damage(v, u, 100, '固定'), 100)
        c = attack(v, u)
        self.assertEqual(b.damage(v, u, 100, '攻击', cast=c), 0)
        self.assertFalse(c.invalid)
        souls.on_attack(b, u, v, c)
        self.assertEqual(b.damage(v, u, 100, '攻击', cast=attack(v, u)), 100)

    def test_753_lethal_guard_and_snapshot_restore_exact_state_once(self):
        b, u, v = field(753)
        b.set_hp(u, 820, '测试')
        b.pp(u, -1)
        u.stages['def'] = -2
        old = u.hp, u.pp.copy(), u.stages.copy()
        souls.selected(b, u, v, 31140, 17226)
        b.pp(u, 1, [31140])
        b.pp(u, -2, [25678])
        b.change(u, 1)
        self.assertIsNone(souls.before_hp_loss(b, u, v, '固定', 820, None))
        v.temp['使用技能'] = 1
        self.assertIsNone(souls.before_hp_loss(b, u, v, '攻击', 819, attack(v, u)))
        amount = souls.before_hp_loss(b, u, v, '攻击', 820, attack(v, u))
        self.assertEqual(amount, 819)
        b.damage(v, u, amount, '攻击')
        self.assertEqual(souls.before_hp_loss(b, u, v, '固定', 60, None), 0)
        self.assertEqual(souls.before_hp_loss(b, u, v, '真实', 1, None), 0)
        u.cover = 50
        u.give('禁疗', 1)
        souls.after_turn(b, u, v)
        self.assertEqual((u.hp, u.pp, u.stages), old)
        self.assertEqual(u.cover, 50)
        self.assertFalse(any(row['residual'] for row in b.ledger.report(b)['net']))
        advance(b)
        souls.selected(b, u, v, 31140, 17226)
        self.assertIsNone(souls.before_hp_loss(b, u, v, '攻击', 950, attack(v, u)))

    def test_753_no_snapshot_on_switch_or_restore_after_return(self):
        b, u, v = field(753)
        souls.selected(b, u, v, 31140, 'switch:1')
        self.assertIsNone(souls.before_hp_loss(b, u, v, '攻击', u.hp, attack(v, u)))
        advance(b)
        souls.selected(b, u, v, 31140, 17226)
        self.assertIsNone(souls.before_hp_loss(b, u, v, '攻击', u.hp, attack(v, u, bonus=True)))
        self.assertEqual(souls.before_hp_loss(b, u, v, '攻击', u.hp, attack(v, u)), 999)
        u.hp = 1
        b.switch(0, 1)
        b.switch(0, 0)
        souls.after_turn(b, u, v)
        self.assertEqual(u.hp, 1)
