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
