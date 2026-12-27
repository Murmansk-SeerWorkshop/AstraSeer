"""Direct, offline rule-5 probes for the nine soulmarks on owners 3741–3940."""
import unittest

from pvp import Battle
from pvp import attack_rules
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
        self.assertEqual(u.temp['增伤'], .75)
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
                    self.assertAlmostEqual(u.temp['增伤'], bonus)
                    souls.used(b, c)
                    advance(b, u, v)
                    self.assertEqual(souls.priority_bonus(b, u, c.id), 0)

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
                        self.assertEqual(u.temp['增伤'], int(active))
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
                self.assertEqual(u.temp['增伤'], 1.1)
                b.index[1] = 1
                souls.used(b, c)
                self.assertEqual(u.temp['增伤'], .1)
                if sid == 1241:
                    self.assertEqual(u.charges['横扫千军'], 2)
                u.reset_field()
                self.assertEqual(souls.priority_bonus(b, u, c.id), 0)
                self.assertTrue(u.memory['已触发横扫千军'])
