"""Rule 5 trial clauses, using the learned moves and arguments from the project."""
from dataclasses import replace
from functools import partial
import unittest
from unittest.mock import patch

from tests.pvp.clause_fixture import clause_battle
from pvp import Battle, registry, trial_extra_f as extra
from pvp.catalog import DEFAULT, loadout, skill
from pvp.state import Cast
from pvp.terms import references, skill_args, trial_table, trigger_tag


def battle(uid, sid, *, opponent=2724, version=5, hp=1500, **options):
    moves = [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[4 if skill(uid, sid, experimental=True).fifth else 0] = sid
    b = clause_battle([dict(uid=uid, moves=moves, panel={'hp': hp})],
               [dict(uid=opponent, panel={'hp': hp})],
               experimental=True, rules_version=version, seed=2, audit=True)
    u, v = b.front(0), b.front(1)
    return b, Cast(u, v, u.skills[sid], True, **options)


def invoke(b, c, eid, phase='hit'):
    args, = [tuple(a) for code, a in references()['skills'][str(c.id)] if eid == code]
    return getattr(extra, phase)(b, c, eid, args)


cast = partial(battle, hp=1200, opponent=4422)
trial_cast = partial(battle, hp=1200)


class ClauseBindings(unittest.TestCase):
    def test_all_trial_rows_use_real_tags_and_exact_skill_argument_pairs(self):
        trial = {mid for uid, pet in trial_table(ranked_only=True)['pets'].items() if int(uid) not in DEFAULT
                 for mid, *_ in pet['moves']}
        seen = set()
        bound = set()
        for sid, rows in references()['skills'].items():
            for eid, raw in rows:
                if eid not in extra.TAGS:
                    continue
                args = tuple(raw)
                with self.subTest(sid=sid, eid=eid):
                    phase = extra.compile_clause(int(sid), eid, args)
                    if int(sid) not in trial:
                        self.assertIsNone(phase)
                        continue
                    seen.add(eid)
                    bound.add((sid, eid))
                    self.assertEqual(extra.TAGS[eid], trigger_tag(eid))
                    expected = {513: ('prepare', 'hit'), 1108: 'prepare', 1639: 'prepare',
                                1515: ('prepare', 'damage_bonus', 'hit'),
                                1727: ('hit', 'incoming_damage', 'on_attack'), 2126: 'invalid'}
                    if eid in (1198, 1357, 1472):
                        self.assertEqual(phase, ('prepare', 'damage_bonus'))
                    else:
                        self.assertEqual(phase, expected.get(eid, 'hit'))
                    for malformed in (raw, args + (0,), tuple(map(float, args)) if args else (False,)):
                        self.assertIsNone(extra.compile_clause(int(sid), eid, malformed))
                    self.assertIsNone(extra.compile_clause(sid, eid, args))
                    self.assertIsNone(extra.compile_clause(int(sid), float(eid), args))
        self.assertEqual(seen, set(extra.TAGS))
        self.assertEqual((len(seen), len(bound), len({sid for sid, _ in bound})), (58, 77, 73))

    def test_no_fallback_for_unsupported_rows_or_other_sources(self):
        for row in ((37304, 513, ()), (38419, 1515, (1000, 100, 1000, 2, 50)),
                    (37645, 1515, (1700, 170, 1700, 4, 17)), (27021, 1536, (1,)),
                    (27723, 1727, (80, 30, 2, 100)), (28941, 2253, (100, 226)),
                    (34906, 1591, (10, True)), (36574, 1843, (250, 100, 6)),
                    (17908, 807, ()), (35377, -1, ()), (35377, 1639, None)):
            self.assertIsNone(extra.compile_clause(*row), row)

    def test_misses_muting_and_legacy_versions_do_not_consume_randomness(self):
        for version in range(1, 6):
            b, c = battle(4187, 34906, version=version)
            before = b.rng.getstate(), c.user.info(), c.target.info()
            for params in ([{}] if version < 5 else
                           [dict(invalid=True), dict(missed=True), dict(hit_muted=True)]):
                self.assertIs(invoke(b, replace(c, **params), 1591), False)
            self.assertIs(extra.hit(b, c, 1591, (11, 1)), False)
            self.assertIs(extra.prepare(b, c, 1591, (10, 1)), False)
            self.assertEqual((b.rng.getstate(), c.user.info(), c.target.info()), before)
        b, c = battle(4422, 36141)
        c.move = skill(4187, 34906, experimental=True)
        self.assertIs(invoke(b, c, 1591), False)
        self.assertFalse(c.user.up)
        self.assertEqual(c.target.hp, 1500)

    def test_hit_suppression_only_exempts_inherent_preparation_or_forced_hit(self):
        b, c = battle(4633, 37304, hit_muted=True)
        self.assertIs(invoke(b, c, 1198, 'prepare'), False)
        self.assertIs(invoke(b, c, 1823), False)
        self.assertEqual(c.multiplier, 1)
        self.assertFalse(c.target.status)
        c.bypass = True
        self.assertIs(invoke(b, c, 1198, 'prepare'), True)
        self.assertIs(invoke(b, c, 1823), True)
        self.assertEqual((c.multiplier, c.target.status), (1, {'中毒': 2}))
        self.assertEqual(registry.damage_bonus(b, c), 1)

    def test_no_inherent_callbacks_for_old_rules_or_an_unequipped_move(self):
        for version in range(1, 5):
            b, c = battle(4275, 35377, version=version)
            c.user.stages['spe'] = 2
            self.assertFalse(invoke(b, c, 1639, 'prepare'))
            self.assertFalse(c.crit)
            b, c = battle(4622, 37218, version=version, invalid=True)
            c.target.give('先制', 1)
            self.assertFalse(invoke(b, c, 2126, 'invalid'))
            self.assertEqual((c.target.value('先制'), c.target.status), (1, {}))
        b, c = battle(3507, 31480, damage=400)
        c.move = skill(3507, 36574, experimental=True)
        self.assertFalse(invoke(b, c, 1843))
        self.assertFalse(c.user.attempts)


class TrialEarlyHits(unittest.TestCase):
    def test_148_only_late_hits_lower_accuracy_and_respect_immunity(self):
        b, c = cast(4677, 37555)
        args = skill_args(c.id, 148, 3)
        state = b.rng.getstate()
        self.assertIs(extra.hit(b, c, 148, args), False)
        c.first = False
        self.assertIs(extra.hit(b, c, 148, args), True)
        c.target.give('免弱化', 1)
        self.assertIs(extra.hit(b, c, 148, args), False)
        self.assertEqual({k: n for k, n in c.target.stages.items() if n}, {'acc': -3})
        self.assertEqual(b.rng.getstate(), state)

    def test_429_uses_streak_and_837_uses_lifetime_count(self):
        for eid, uid, sid, amounts in ((429, 3406, 30948, (150, 250, 350, 350)),
                                       (837, 4622, 28659, (300, 400, 500, 500))):
            for n, amount in enumerate(amounts, 1):
                with self.subTest(eid=eid, n=n):
                    b, c = cast(uid, sid)
                    u, v = c.user, c.target
                    u.hp = 100
                    u.streak, u.uses[sid] = (n, n+5) if eid == 429 else (1, n)
                    args = skill_args(sid, eid, 3)
                    self.assertIs(extra.hit(b, c, eid, args), True)
                    self.assertEqual(v.hp, v.maxhp-amount)
                    self.assertEqual(u.hp, 100 if eid == 429 else 100+amount)
                    v.give('免固定', 1)
                    self.assertIs(extra.hit(b, c, eid, args), False)

    def test_479_spends_before_damage_with_a_one_hp_floor(self):
        for uid, sid, cost, damage in ((3741, 22197, 200, 300), (3741, 24750, 250, 400),
                                       (3741, 26429, 350, 500), (4866, 38252, 320, 320)):
            args = skill_args(sid, 479, 4)
            for hp in (1, cost-1, cost, cost+50):
                with self.subTest(sid=sid, hp=hp):
                    b, c = cast(uid, sid)
                    b.set_hp(c.user, hp, '消耗')
                    c.user.shield = 500
                    self.assertIs(extra.hit(b, c, 479, args), True)
                    self.assertEqual((c.user.hp, c.user.shield), (max(1, hp-cost), 500))
                    self.assertEqual(c.target.hp, 1200-damage)
                    report = b.ledger.report(b)
                    self.assertFalse(any(row['residual'] for row in report['net']))
                    if hp > 1:
                        self.assertEqual([x['kind'] for x in report['events'][-2:]], ['消耗', '固定'])
            b, c = cast(uid, sid)
            c.target.give('免固定', 1)
            self.assertIs(extra.hit(b, c, 479, args), True)
            self.assertEqual((c.user.hp, c.target.hp), (1200-cost, 1200))
            c.user.hp = 1
            self.assertIs(extra.hit(b, c, 479, args), False)
            c.user.hp = 0
            self.assertIs(extra.hit(b, c, 479, args), False)
            self.assertEqual(c.user.hp, 0)

    def test_496_critical_full_heal_respects_heal_block(self):
        for crit, blocked, expected in ((False, False, 12), (True, True, 12), (True, False, 1200)):
            b, c = cast(4649, 37391, crit=crit)
            c.user.hp = 12
            if blocked:
                c.user.give('禁疗', 1)
            self.assertIs(extra.hit(b, c, 496, ()), expected > 12)
            self.assertEqual(c.user.hp, expected)

    def test_548_and_660_heal_only_after_clearing_foe_boosts(self):
        for uid, sid, eid, arity, healed in ((4649, 37382, 548, 1, 500), (3237, 30134, 660, 2, 1200)):
            for boost, lock in ((0, False), (2, True), (2, False)):
                b, c = cast(uid, sid)
                u, v = c.user, c.target
                u.hp, v.stages['atk'], v.stages['spe'] = 100, boost, -2
                if lock:
                    v.give('锁强化', 1)
                ok = bool(boost and not lock)
                self.assertIs(extra.hit(b, c, eid, skill_args(sid, eid, arity)), ok)
                self.assertEqual((u.hp, v.stages['atk'], v.stages['spe']),
                                 (healed if ok else 100, boost if lock else 0, -2))

    def test_594_below_threshold_only_and_action_clock(self):
        for uid, sid, limit in ((4421, 36129, 300), (4605, 37132, 260)):
            for damage, acted in ((0, True), (limit-1, False), (limit, False), (limit+1, False)):
                b, c = cast(uid, sid, damage=damage, raw=600)
                c.target.acted = acted
                args = skill_args(sid, 594, 3)
                self.assertIs(extra.hit(b, c, 594, args), damage < limit)
                self.assertEqual(c.target.status, {'疲惫': 2+int(acted)} if damage < limit else {})
                b.cleanse(c.target)
                c.target.give('免异常', 1)
                self.assertIs(extra.hit(b, c, 594, args), False)

    def test_633_and_671_recover_credited_damage_only(self):
        for uid, sid, eid, arity in ((3532, 38064, 633, 3), (3507, 31480, 671, 1)):
            for damage, status in ((0, True), (100, True), (101, False), (115, True)):
                b, c = cast(uid, sid, damage=damage, raw=500)
                c.user.hp = 100
                if status:
                    c.target.status['中毒'] = 2
                ok = damage > 100 if eid == 633 else bool(damage and status)
                self.assertIs(extra.hit(b, c, eid, skill_args(sid, eid, arity)), ok)
                self.assertEqual(c.user.hp, 100+damage if ok else 100)

    def test_774_strict_current_hp_comparison_uses_target_maximum(self):
        for hp in (699, 700, 701):
            b, c = cast(3637, 32178)
            c.user.hp, c.target.hp = hp, 700
            c.target.resist['百分比'] = 25
            self.assertIs(extra.hit(b, c, 774, (3,)), hp > 700)
            self.assertEqual(c.target.hp, 400 if hp > 700 else 700)

    def test_807_last_actual_loss_by_foe_not_the_current_attack_or_turn_total(self):
        b, c = cast(2987, 19102, damage=400)
        u, v = c.user, c.target
        self.assertIs(extra.hit(b, c, 807, ()), False)
        b.damage(v, u, 100, '真实')
        u.cover = 50
        b.damage(v, u, 230, '固定')
        v.resist['固定'] = 50
        self.assertIs(extra.hit(b, c, 807, ()), True)
        self.assertEqual(v.hp, 1200-90)

    def test_870_fixed_drain_heals_only_credited_loss(self):
        for uid, sid, amount in ((4600, 28602, 200), (4647, 37375, 240)):
            for cover in (0, 40, amount):
                b, c = cast(uid, sid)
                c.user.hp, c.target.cover = 150, cover
                c.target.resist['固定'] = 50
                loss = max(0, amount//2-cover)
                self.assertIs(extra.hit(b, c, 870, skill_args(sid, 870, 1)), bool(loss))
                self.assertEqual((c.user.hp, c.target.hp), (150+loss, 1200-loss))

    def test_931_samples_two_slots_including_fifth_once_on_success_only(self):
        for uid, sid in ((3940, 33691), (4605, 37132)):
            for boost, lock in ((2, '锁强化'), (2, '禁止强化'), (2, None), (0, None)):
                b, c = cast(uid, sid)
                u, v = c.user, c.target
                v.stages['spe'] = boost
                if lock:
                    (v if lock == '锁强化' else u).give(lock, 1)
                ok = bool(boost and not lock)
                selected = [36141, 36147]
                with patch.object(b.rng, 'sample', return_value=selected) as sample:
                    self.assertIs(extra.hit(b, c, 931, (2,)), ok)
                    if ok:
                        sample.assert_called_once_with(list(v.pp), 2)
                    else:
                        sample.assert_not_called()
                self.assertEqual((u.stages['spe'], v.stages['spe']), (boost, 0) if ok else (0, boost))
                self.assertEqual([k for k, n in v.pp.items() if not n], selected if ok else [])

    def test_513_doubles_once_and_never_cleanses_after_a_critical_veto(self):
        b, c = cast(4633, 37300, power=90, crit=True)
        c.user.status.update(烧伤=2, 中毒=3, 冻伤=4)
        c.target.give('免暴', 1)
        self.assertTrue(extra.prepare(b, c, 513, ()))
        self.assertFalse(extra.prepare(b, c, 513, ()))
        b.strike(c)
        self.assertEqual((c.power, c._formula['power'], c.invalid), (180, 90, True))
        self.assertFalse(extra.hit(b, c, 513, ()))
        self.assertEqual(c.user.status, {'烧伤': 2, '中毒': 3, '冻伤': 4})


class TrialMiddleClauses(unittest.TestCase):
    def test_978_both_operations_see_the_same_positive_stages(self):
        for uid, sid in ((4765, 37906), (4808, 38055)):
            for lock, immune, banned in ((0, 0, 0), (0, 1, 0), (1, 0, 0), (1, 1, 0), (0, 0, 1)):
                with self.subTest(sid=sid, lock=lock, immune=immune, banned=banned):
                    b, c = trial_cast(uid, sid)
                    u, v = c.user, c.target
                    self.assertIs(extra.hit(b, c, 978, ()), False)
                    u.stages['atk'] = 5
                    v.stages.update(atk=3, acc=1, spe=-4)
                    if lock:
                        v.give('锁强化', 1)
                    if immune:
                        v.give('免弱化', 1)
                    if banned:
                        u.give('禁止强化', 1)
                    stolen = not lock and not banned
                    self.assertIs(extra.hit(b, c, 978, ()), stolen or not immune)
                    self.assertEqual((u.stages['atk'], u.stages['acc']), (6, 1) if stolen else (5, 0))
                    sign = -1 if not immune else int(not stolen)
                    self.assertEqual((v.stages['atk'], v.stages['acc'], v.stages['spe']), (3*sign, sign, -4))

    def test_982_counts_positive_stats_once_and_rolls_only_for_uncertain_outcomes(self):
        for uid, sid, status, chance in ((3406, 25581, '麻痹', .66), (3683, 30872, '疲惫', .6)):
            args = skill_args(sid, 982, 3)
            for roll in (chance-.001, chance):
                b, c = trial_cast(uid, sid)
                c.user.stages.update(atk=6, acc=2, spe=-3)
                c.target.acted = True
                with patch.object(b.rng, 'random', return_value=roll) as draw:
                    self.assertIs(extra.hit(b, c, 982, args), roll < chance)
                    draw.assert_called_once_with()
                self.assertEqual(c.target.status, {status: 3} if roll < chance else {})
        b, c = trial_cast(3683, 30872)
        args = skill_args(c.id, 982, 3)
        b.change(c.user, 1)
        b.party[1]['星执'] = '疲惫'
        state = b.rng.getstate()
        self.assertIs(extra.hit(b, c, 982, args), False)
        self.assertIn('星赐', c.target.status)
        self.assertEqual(b.rng.getstate(), state)

    def test_988_and_1217_require_clearance_and_distinguish_turns_from_attack_counts(self):
        for uid, sid, eid in ((3378, 30786, 988), (5000, 31140, 1217)):
            b, c = trial_cast(uid, sid)
            v, args = c.target, skill_args(sid, eid, 1)
            self.assertIs(extra.hit(b, c, eid, args), False)
            v.stages['spd'] = 2
            v.give('锁强化', 1)
            self.assertIs(extra.hit(b, c, eid, args), False)
            self.assertFalse(v.charges['封攻'] or '技能无效' in v.effects)
            v.turn += 1
            self.assertIs(extra.hit(b, c, eid, args), True)
            self.assertEqual(v.up, 0)
            self.assertFalse(v.value('技能无效'))
            if eid == 988:
                v.turn += 1
                for move in (23977, 12011):
                    self.assertTrue(b.execute(v, move, False).invalid)
                v.turn += 1
                self.assertFalse(v.value('技能无效'))
            else:
                self.assertFalse(b.execute(v, 23977, False).invalid)
                self.assertTrue(b.execute(v, 12011, False).invalid)
                self.assertFalse(b.execute(v, 12011, False).invalid)

    def test_1017_consumes_only_own_shield_even_if_damage_is_blocked(self):
        for immune in (False, True):
            b, c = trial_cast(3532, 31616)
            u, v = c.user, c.target
            u.cover, v.shield = 80, 110
            self.assertIs(extra.hit(b, c, 1017, ()), False)
            u.shield, v.cover = 355, 75
            if immune:
                v.give('免固定', 1)
            self.assertIs(extra.hit(b, c, 1017, ()), True)
            self.assertEqual((u.shield, u.cover, v.shield), (0, 80, 110))
            self.assertEqual((v.hp, v.cover), (1200, 75) if immune else (920, 0))

    def test_1038_doubles_only_negative_stages_and_grants_one_shield_on_success(self):
        for sid, amount in ((32396, 300), (38526, 400)):
            b, c = trial_cast(3683, sid)
            u, args = c.user, skill_args(sid, 1038, 1)
            u.shield = 50
            u.stages.update(atk=-5, spd=-2, acc=1)
            u.give('锁弱化', 1)
            self.assertIs(extra.hit(b, c, 1038, args), False)
            self.assertEqual((u.down, u.shield), (2, 50))
            u.turn += 1
            self.assertIs(extra.hit(b, c, 1038, args), True)
            self.assertEqual((u.stages['atk'], u.stages['spd'], u.stages['acc']), (6, 4, 1))
            self.assertIs(extra.hit(b, c, 1038, args), False)
            self.assertEqual(u.shield, 50+amount)
            u.stages['def'] = -2
            u.give('禁止强化', 1)
            self.assertIs(extra.hit(b, c, 1038, args), True)
            self.assertEqual((u.stages['def'], u.shield), (0, 50+amount))

    def test_1084_checks_foe_status_and_1146_counts_both_sides_not_levels(self):
        b, c = trial_cast(3954, 33751)
        args = skill_args(c.id, 1084, 1)
        c.user.status['烧伤'] = 2
        c.target.stages['def'] = -3
        self.assertIs(extra.hit(b, c, 1084, args), True)
        self.assertEqual(c.target.hp, 1000)
        c.target.status.update(中毒=3, 冻伤=2)
        self.assertIs(extra.hit(b, c, 1084, args), True)
        self.assertEqual(c.target.hp, 600)
        c.target.give('免固定', 1)
        self.assertIs(extra.hit(b, c, 1084, args), False)
        b, c = trial_cast(3491, 31404)
        args = skill_args(c.id, 1146, 2)
        self.assertIs(extra.hit(b, c, 1146, args), False)
        c.user.stages.update(atk=5, spd=-4, acc=1)
        c.target.stages['atk'] = 2
        c.target.resist['固定'] = 50
        self.assertIs(extra.hit(b, c, 1146, args), True)
        self.assertEqual(c.target.hp, 1110)

    def test_1088_requires_credited_attack_damage_and_drains_actual_percentage_loss(self):
        b, c = trial_cast(4605, 37132)
        args = skill_args(c.id, 1088, 2)
        c.user.hp, c.target.hp = 200, 850
        c.raw, c.damage = 600, 260
        self.assertIs(extra.hit(b, c, 1088, args), False)
        c.damage += 1
        c.target.resist['百分比'] = 25
        self.assertIs(extra.hit(b, c, 1088, args), True)
        self.assertEqual((c.user.hp, c.target.hp), (500, 550))
        c.target.give('免百分比', 1)
        self.assertIs(extra.hit(b, c, 1088, args), False)
        self.assertEqual(c.user.hp, 500)

    def test_1108_and_1198_use_stage_counts_before_damage(self):
        b, c = trial_cast(4219, 35067)
        args = skill_args(c.id, 1108, 2)
        c.target.status['烧伤'] = 2
        self.assertIs(extra.prepare(b, c, 1108, args), False)
        c.user.stages.update(spa=6, acc=3, atk=-1)
        c.target.stages.update(spe=-3, spd=1)
        self.assertIs(extra.prepare(b, c, 1108, args), True)
        self.assertEqual(c.hits, 4)
        b, c = trial_cast(4633, 37304)
        args = skill_args(c.id, 1198, 1)
        c.multiplier = 1.5
        c.target.stages.update(spa=2, acc=-1)
        self.assertIs(extra.prepare(b, c, 1198, args), False)
        c.target.stages['acc'] = 0
        self.assertIs(extra.prepare(b, c, 1198, args), True)
        self.assertEqual((c.multiplier, c.hits, registry.damage_bonus(b, c)), (1.5, 1, 1))

    def test_1124_and_1180_grant_two_future_turns_only_after_success(self):
        for uid, sid, eid, key in ((3724, 32587, 1124, '额外增伤'), (4697, 33470, 1124, '额外增伤'),
                                   (3847, 30810, 1180, '必暴'), (3741, 32670, 1180, '必暴')):
            with self.subTest(sid=sid):
                b, c = trial_cast(uid, sid)
                u, v = c.user, c.target
                args = skill_args(sid, eid, 2 if eid == 1124 else 1)
                self.assertIs(extra.hit(b, c, eid, args), False)
                v.give('先制', 3)
                v.stages['atk'] = 2
                v.give('锁回合' if eid == 1124 else '锁强化', 1)
                self.assertIs(extra.hit(b, c, eid, args), False)
                self.assertNotIn(key, u.effects)
                v.turn += 1
                self.assertIs(extra.hit(b, c, eid, args), True)
                self.assertEqual((v.value('先制'), v.up, u.stages['atk']),
                                 (0, 1, 0) if eid == 1124 else (1, 0, 2))
                for turn, value in enumerate((0, 1, 1, 0), 1):
                    u.turn = turn
                    self.assertEqual(u.value(key), value)

    def test_1136_strictly_above_half_uses_current_hp(self):
        b, c = trial_cast(3406, 30949)
        args = skill_args(c.id, 1136, 2)
        c.user.hp = 600
        self.assertIs(extra.hit(b, c, 1136, args), False)
        c.user.hp = 605
        self.assertIs(extra.hit(b, c, 1136, args), True)
        self.assertEqual(c.target.hp, 999)
        c.target.give('免百分比', 1)
        self.assertIs(extra.hit(b, c, 1136, args), False)

    def test_1190_purge_precedes_the_six_position_debuff(self):
        for immune in (False, True):
            b, c = trial_cast(3389, 30855)
            v, args = c.target, skill_args(c.id, 1190, 6)
            self.assertIs(extra.hit(b, c, 1190, args), False)
            v.give('免弱化', 1, removable=not immune)
            v.give('先制', 1)
            self.assertIs(extra.hit(b, c, 1190, args), True)
            self.assertFalse(v.value('先制'))
            self.assertEqual(tuple(v.stages.values()), (0,)*6 if immune else (0, 0, 0, -2, -2, -2))


class TrialUpperClauses(unittest.TestCase):
    def test_1225_requires_a_negative_stage_and_drains_actual_percentage_loss(self):
        b, c = cast(3724, 36745)
        u, v = c.user, c.target
        args = skill_args(c.id, 1225, 1)
        u.hp, v.hp, v.stages['spe'] = 100, 700, 1
        self.assertIs(extra.hit(b, c, 1225, args), False)
        v.stages['acc'] = -1
        v.resist['百分比'] = 25
        self.assertIs(extra.hit(b, c, 1225, args), True)
        self.assertEqual((u.hp, v.hp), (400, 400))
        v.give('免百分比', 1)
        self.assertIs(extra.hit(b, c, 1225, args), False)
        self.assertEqual((u.hp, v.hp), (400, 400))

    def test_1238_treats_chaos_as_a_component_of_a_dual_type(self):
        for element, boost in (('混沌', 1), ('混沌龙', 1), ('暗影', 2)):
            b, c = cast(5000, 25679)
            c.target.element = element
            args = skill_args(c.id, 1238, 2)
            self.assertIs(extra.hit(b, c, 1238, args), True)
            self.assertEqual(set(c.user.stages.values()), {boost})

    def test_1254_purges_only_when_first_and_only_removable_effects(self):
        for first, locked in ((True, False), (False, False), (True, True)):
            b, c = cast(4808, 38054)
            c.first = first
            c.target.give('免异常', 2)
            c.target.give('停动', 1, removable=False)
            if locked:
                c.target.give('锁回合', 1)
            cleared = first and not locked
            self.assertIs(extra.hit(b, c, 1254, ()), cleared)
            self.assertEqual(c.target.value('免异常'), int(not cleared))
            self.assertEqual(c.target.value('停动'), 1)

    def test_1289_transfers_all_drops_and_only_locks_after_success(self):
        for locked, immune in ((False, False), (False, True), (True, False)):
            b, c = cast(3954, 26949)
            u, v = c.user, c.target
            u.stages.update(atk=-2, spe=-4, acc=1)
            if locked:
                u.give('锁弱化', 1)
            if immune:
                v.give('免弱化', 1)
            extra.hit(b, c, 1289, skill_args(c.id, 1289, 1))
            success = not (locked or immune)
            self.assertEqual((u.down, u.stages['acc']), (2 if locked else 0, 1))
            self.assertEqual((v.stages['atk'], v.stages['spe']), (-4, -6) if success else (0, 0))
            self.assertEqual(v.spend('技能无效'), success)
            self.assertFalse(v.spend('技能无效'))

    def test_1302_rolls_once_and_steals_only_on_failed_double(self):
        for roll, locked, boost, attack, left in ((.499, False, 2, 2, 3), (.5, False, 1, 4, 0),
                                                  (.5, True, 1, 1, 3)):
            b, c = cast(3550, 25899)
            c.target.stages['atk'] = 3
            if locked:
                c.target.give('锁强化', 1)
            with patch.object(b.rng, 'random', return_value=roll) as draw:
                self.assertIs(extra.hit(b, c, 1302, skill_args(c.id, 1302, 2)), True)
                draw.assert_called_once_with()
            self.assertEqual(c.user.stages, {**dict.fromkeys(c.user.stages, boost), 'atk': attack})
            self.assertEqual(c.target.stages['atk'], left)

    def test_1317_late_recovery_uses_each_moves_denominator_and_respects_heal_block(self):
        for uid, sid, gain in ((3550, 31580, 300), (4840, 38161, 600)):
            b, c = cast(uid, sid)
            args = skill_args(sid, 1317, 1)
            c.user.hp = 100
            self.assertIs(extra.hit(b, c, 1317, args), False)
            c.first = False
            self.assertIs(extra.hit(b, c, 1317, args), True)
            c.user.give('禁疗', 1)
            self.assertIs(extra.hit(b, c, 1317, args), False)
            self.assertEqual(c.user.hp, 100+gain)

    def test_1350_requires_reversal_and_locks_only_the_next_turn(self):
        for stage, lock, result in ((-2, '', 2), (0, '', 0), (-2, '锁弱化', -2), (-2, '禁止强化', 0)):
            b, c = cast(3940, 33693)
            u, v = c.user, c.target
            u.stages['atk'] = stage
            if lock:
                u.give(lock, 1)
            extra.hit(b, c, 1350, skill_args(c.id, 1350, 1))
            self.assertEqual(u.stages['atk'], result)
            self.assertFalse(v.value('封攻'))
            v.turn += 1
            self.assertEqual(v.value('封攻'), int(result > 0))
            v.turn += 1
            self.assertFalse(v.value('封攻'))

    def test_1289_next_skill_and_1350_next_turn_have_different_targets(self):
        for uid, sid, eid in ((3954, 26949, 1289), (3940, 33693, 1350)):
            b, c = cast(uid, sid)
            c.user.stages['spe'] = -1
            self.assertIs(extra.hit(b, c, eid, skill_args(sid, eid, 1)), True)
            v = c.target
            v.turn += 1
            self.assertEqual(b.execute(v, 28090, False).invalid, eid == 1289)  # 属性
            self.assertEqual(b.execute(v, 36141, False).invalid, eid == 1350)  # 攻击

    def test_1357_and_1472_modify_damage_not_power_or_priority(self):
        for eid, uid, sid, first, stage, multiplier in (
            (1357, 3739, 32664, False, 0, 1.6), (1357, 3739, 32664, True, 1, 1),
            (1472, 4697, 37684, True, -1, 1), (1472, 4697, 37684, False, 1, 1.5),
            (1472, 4697, 37684, True, 1, 2),
        ):
            b, c = cast(uid, sid, multiplier=1.5, power=100)
            c.first = first
            c.user.stages['acc'] = stage
            c.user.temp['本招先制'] = 3
            self.assertIs(extra.prepare(b, c, eid, skill_args(sid, eid, 1)), multiplier != 1)
            self.assertAlmostEqual(registry.damage_bonus(b, c), multiplier-1)
            self.assertEqual(c.multiplier, 1.5)
            self.assertEqual((c.power, c.user.temp['本招先制']), (100, 3))

    def test_1366_uses_lifetime_count_and_credited_attack_damage(self):
        for uses, damage, loss in ((1, 101, 33), (2, 101, 66), (3, 101, 99), (4, 101, 99), (5, 0, 0)):
            b, c = cast(4872, 38274, damage=damage, raw=600)
            c.user.uses[c.id], c.user.streak = uses, 1
            c.target.give('免固定', 1)
            self.assertIs(extra.hit(b, c, 1366, skill_args(c.id, 1366, 3)), bool(loss))
            self.assertEqual(c.target.hp, 1200-loss)

    def test_1397_doubles_strictly_below_half(self):
        for hp, boost in ((599, 2), (600, 1), (601, 1)):
            b, c = cast(4644, 28726)
            c.user.hp = hp
            self.assertIs(extra.hit(b, c, 1397, skill_args(c.id, 1397, 2)), True)
            self.assertEqual(set(c.user.stages.values()), {boost})

    def test_1523_drains_fixed_hp_only_after_real_purge(self):
        for active, locked, gain in ((True, False, 280), (False, False, 0), (True, True, 0)):
            b, c = cast(4765, 37908)
            u, v = c.user, c.target
            u.hp, v.resist['固定'] = 100, 20
            if active:
                v.give('免固定', 1)
            if locked:
                v.give('锁回合', 1)
            self.assertIs(extra.hit(b, c, 1523, skill_args(c.id, 1523, 1)), bool(gain))
            self.assertEqual((u.hp, v.hp), (100+gain, 1200-gain))

    def test_1529_true_damage_only_after_clearing_positive_stages(self):
        for boost, locked, loss in ((1, False, 200), (0, False, 0), (1, True, 0)):
            b, c = cast(3986, 33889)
            v = c.target
            v.stages.update(spe=boost, acc=-1)
            v.shield = v.cover = 500
            if locked:
                v.give('锁强化', 1)
            self.assertIs(extra.hit(b, c, 1529, skill_args(c.id, 1529, 1)), bool(loss))
            self.assertEqual((v.stages['spe'], v.stages['acc']), (int(locked), -1))
            self.assertEqual((v.hp, v.shield, v.cover), (1200-loss, 500, 500))


class TrialLateEffects(unittest.TestCase):
    def test_1591_uses_ko_and_falls_back_to_all_six_stages(self):
        for roll, hp, stage in ((.0999, 0, 0), (.1, 1500, 1)):
            b, c = battle(4187, 34906)
            c.target.shield = 100
            with patch.object(b.rng, 'random', return_value=roll) as draw:
                self.assertIs(invoke(b, c, 1591), True)
                draw.assert_called_once_with()
            self.assertEqual((c.target.hp, c.target.shield), (hp, 100))
            self.assertEqual(set(c.user.stages.values()), {stage})
        b, c = battle(4187, 34906)
        c.target.temp['无圣显'] = 1
        with patch.object(b.rng, 'random', return_value=0):
            invoke(b, c, 1591)
        self.assertEqual((c.target.hp, c.user.up), (1500, 0))
        self.assertEqual([e['kind'] for e in b.ledger.report(b)['events']], ['归零', '复活'])

    def test_1639_only_inherent_preparation_can_force_a_critical(self):
        b, c = battle(4275, 35377, hit_muted=True)
        c.user.stages['atk'] = -1
        self.assertFalse(invoke(b, c, 1639, 'prepare'))
        self.assertFalse(c.crit)
        c.user.stages['acc'] = 1
        self.assertFalse(invoke(b, c, 1639))
        self.assertTrue(invoke(b, c, 1639, 'prepare'))
        self.assertTrue(c.crit)
        c.target.give('免暴', 1)
        b.strike(c)
        self.assertTrue(c.invalid)
        self.assertEqual(c.target.hp, 1500)

    def test_1659_samples_just_one_range_and_drains_only_actual_fixed_damage(self):
        for critical, low, high in ((False, 250, 350), (True, 350, 450)):
            for n in (low, high):
                b, c = battle(4219, 38042, crit=critical)
                c.user.hp, c.target.cover = 500, 50
                c.target.resist['百分比'] = 100
                with patch.object(b.rng, 'randint', return_value=n) as draw:
                    self.assertTrue(invoke(b, c, 1659))
                    draw.assert_called_once_with(low, high)
                self.assertEqual(c.target.hp, 1500-(n-50))
                self.assertEqual(c.user.hp, 500 + (n-50 if critical else 0))

    def test_1740_counts_only_depleted_regular_moves_and_checks_immunity(self):
        for owner, sid in ((4288, 35439), (4600, 37094)):
            b, c = battle(owner, sid)
            u, v = c.user, c.target
            u.spend_pp(sid)
            self.assertEqual(invoke(b, c, 1740), not c.move.fifth)
            self.assertEqual(v.hp, 1500 if c.move.fifth else 1350)
            v.hp, v.cover = 1500, 300
            for mid in list(u.skills)[:2]:
                u.pp[mid] = 0
            u.pp[list(u.skills)[-1]] = 0
            invoke(b, c, 1740)
            self.assertEqual((v.cover, v.hp), (0, 1500))
            v.give('免固定', 1)
            self.assertTrue(invoke(b, c, 1740))
            self.assertEqual(v.hp, 1300)

    def test_1740_checks_immunity_before_a_scale_is_spent(self):
        b, c = battle(4288, 35439, opponent=4500)
        c.user.spend_pp(c.id)
        self.assertTrue(invoke(b, c, 1740))
        self.assertEqual((c.target.memory['红色龙鳞'], c.target.hp), (0, 1300))
        self.assertTrue(invoke(b, c, 1740))
        self.assertEqual(c.target.hp, 1150)

    def test_1791_combines_actual_shields_and_strictly_exceeds_600(self):
        for total, loss in ((0, 0), (599, 299), (600, 300), (601, 601)):
            b, c = battle(4355, 35794)
            c.user.shield, c.target.shield = total//2, total-total//2
            c.user.cover = 23
            c.target.give('免固定', 1)
            self.assertEqual(invoke(b, c, 1791), bool(total))
            self.assertEqual((c.user.shield, c.target.shield, c.user.cover), (0, 0, 23))
            self.assertEqual(c.target.hp, 1500-loss)

    def test_1823_attempts_in_order_including_conversion_and_refusal(self):
        for owner, sid, first, second in ((4618, 28648, '害怕', '混乱'), (4633, 37304, '中毒', '感染')):
            b, c = battle(owner, sid)
            self.assertTrue(invoke(b, c, 1823))
            self.assertEqual(c.user.attempts, [(first, 1)])
            self.assertIn(first, c.target.status)
            b, c = battle(owner, sid)
            b.party[1]['星执'] = first
            self.assertTrue(invoke(b, c, 1823))
            self.assertEqual(c.user.attempts, [(first, 1), (second, 1)])
            self.assertEqual(set(c.target.status), {'星赐', second})
            self.assertEqual(c.user.up + c.target.down, 0)

    def test_1823_after_two_failures_uses_side_and_six_signed_steps(self):
        for owner, sid, steps in ((4618, 28648, (-2, 0, -2, 0, -2, 0)),
                                  (4633, 37304, (0, 1, 1, 1, -1, 1))):
            b, c = battle(owner, sid)
            c.target.give('免异常', 1)
            self.assertTrue(invoke(b, c, 1823))
            self.assertEqual(len(c.user.attempts), 2)
            target, other = (c.user, c.target) if owner == 4633 else (c.target, c.user)
            self.assertEqual(tuple(target.stages.values()), steps)
            self.assertEqual(set(other.stages.values()), {0})
        b, c = battle(4633, 37304)
        c.target.give('免异常', 1)
        c.user.give('免弱化', 1)
        invoke(b, c, 1823)
        self.assertEqual((c.user.up, c.user.down), (4, 0))

    def test_1843_has_a_strict_per_move_damage_threshold(self):
        for owner, sid, threshold, status in ((3507, 36574, 280, '冰封'), (4444, 38384, 250, '害怕')):
            b, c = battle(owner, sid, damage=threshold)
            self.assertFalse(invoke(b, c, 1843))
            self.assertFalse(c.user.attempts)
            c.damage += 1
            c.target.charges['免异常'] = 1
            self.assertFalse(invoke(b, c, 1843))
            self.assertTrue(invoke(b, c, 1843))
            self.assertIn(status, c.target.status)

    def test_1856_offsets_original_negative_levels_only(self):
        for uid, sid in ((4761, 29056), (3739, 29211), (4995, 29464)):
            b, c = battle(uid, sid)
            c.user.stages.update(atk=-4, spa=-1, acc=6, spe=2)
            self.assertTrue(invoke(b, c, 1856))
            self.assertEqual(tuple(c.user.stages.values()), (1, 1, 1, 1, 3, 6))
            c.user.stages.update(dict.fromkeys(c.user.stages, 6))
            self.assertFalse(invoke(b, c, 1856))

    def test_2126_only_whole_move_invalid_and_no_prerequisite_for_burn(self):
        b, c = battle(4622, 37218, missed=True)
        v = c.target
        v.give('免异常', 1)
        v.stages['atk'] = 1
        self.assertFalse(invoke(b, c, 2126, 'invalid'))
        c.missed, c.hit_muted = False, True
        self.assertFalse(invoke(b, c, 2126, 'invalid'))
        self.assertEqual((v.up, v.value('免异常')), (1, 1))
        c.invalid = True
        self.assertTrue(invoke(b, c, 2126, 'invalid'))
        self.assertEqual((v.up, v.value('免异常')), (0, 0))
        self.assertIn('焚烬', v.status)
        b.cleanse(v)
        self.assertTrue(invoke(b, c, 2126, 'invalid'))
        self.assertIn('焚烬', v.status)

    def test_2165_moves_existing_expiry_and_drains_per_removed_status(self):
        b, c = battle(4633, 37300)
        u, v = c.user, c.target
        self.assertFalse(invoke(b, c, 2165))
        u.hp, v.cover = 500, 100
        u.status['烧伤'] = 6
        u.give('免异常', 1)
        v.status.update(烧伤=3, 中毒=4)
        self.assertTrue(invoke(b, c, 2165))
        self.assertEqual((u.status, v.status), ({'烧伤': 6, '中毒': 4}, {}))
        self.assertEqual((u.hp, v.hp, v.cover), (1000, 1000, 0))
        self.assertEqual(u.attempts, [])

    def test_2176_only_clears_the_highest_attack_after_a_failed_freeze(self):
        b, c = battle(4911, 29369, opponent=4275)
        v = c.target
        before = v.pp.copy()
        self.assertTrue(invoke(b, c, 2176))
        self.assertEqual(v.pp, before)
        self.assertIn('渐冻', v.status)
        v.give('免异常', 1)
        v.memory['琼华之庇'] = 1
        self.assertTrue(invoke(b, c, 2176))
        self.assertEqual(v.pp, {**before, 35378: 1})
        self.assertTrue(invoke(b, c, 2176))
        self.assertEqual(v.pp[35378], 0)
        self.assertFalse(invoke(b, c, 2176))
        self.assertEqual(v.pp[35377], before[35377])

    def test_2176_breaks_equal_power_by_slot_without_a_random_draw(self):
        b, c = battle(4911, 29369, opponent=4649)
        v = c.target
        self.assertEqual(v.skills[37391].power, v.skills[37382].power)
        v.give('免异常', 1)
        before = b.rng.getstate()
        self.assertTrue(invoke(b, c, 2176))
        self.assertEqual([sid for sid, pp in v.pp.items() if not pp], [37391])
        self.assertEqual(b.rng.getstate(), before)

    def test_2200_attempts_both_sides_and_applies_one_fallback(self):
        for side in (None, 0, 1):
            b, c = battle(4761, 37928)
            if side is not None:
                b.party[side]['星执'] = '沉默'
            self.assertTrue(invoke(b, c, 2200))
            self.assertEqual('沉默' in c.user.status, side != 0)
            self.assertEqual('沉默' in c.target.status, side != 1)
            self.assertEqual('睡眠' in c.target.status, side is not None)
            self.assertEqual(c.user.attempts.count(('睡眠', 1)), int(side is not None))

    def test_2482_counts_all_removed_statuses_even_if_healing_is_blocked(self):
        for uid, sid in ((4971, 29528), (3407, 38407)):
            b, c = battle(uid, sid)
            u = c.user
            u.hp = 100
            self.assertFalse(invoke(b, c, 2482))
            u.status.update(中毒=3, 沉默=2)
            self.assertTrue(invoke(b, c, 2482))
            self.assertEqual((u.hp, u.status), (1000, {}))
            u.give('禁疗', 1)
            u.status['中毒'] = 2
            self.assertTrue(invoke(b, c, 2482))
            self.assertEqual((u.hp, u.status), (1000, {}))


class TrialFJointEffects(unittest.TestCase):
    def test_37300_power_before_2165_transfer_and_selective_cleanse_after_it(self):
        for side in (0, 1):
            for poisoned in (False, True):
                teams = [[dict(uid=4633, panel={'hp': 6000})], [dict(uid=2724, panel={'hp': 6000})]]
                b = Battle(teams[side], teams[1-side], experimental=True, rules_version=5, audit=True)
                u, v = b.front(side), b.front(1-side)
                if poisoned:
                    u.status['中毒'] = 3
                v.status.update(烧伤=2, 冻伤=4, 失神=2)
                u.give('必中', 1)
                c = b.execute(u, 37300, True)
                self.assertEqual(c.power, 180 if poisoned else 90)
                self.assertEqual((u.status, v.status), ({'失神': 2}, {}))
                events = b.ledger.report(b)
                ids = [row['effect_id'] for r in events['rules'] if r['name'] == '试验·命中'
                       for row in r.get('seerapi', [])]
                self.assertEqual(ids[-2:], [2165, 513])
                self.assertIn(900, [e['raw'] for e in events['events'] if e['kind'] == '固定'])

    def test_old_rules_and_blocked_uses_do_not_consume_marks_or_apply_new_clauses(self):
        for version, mode in [(n, None) for n in range(1, 5)] + [(5, m) for m in ('mute', 'invalid', 'miss')]:
            for uid, mid in ((4633, 37300), (4911, 38419), (4275, 27723)):
                b, c = battle(uid, mid, hp=2000, version=version)
                u, v = c.user, c.target
                u.status['中毒'] = 4
                v.give('固有免控', 1, removable=False)
                if mode == 'mute':
                    u.charges['首招附加失效'] = 1
                elif mode == 'invalid':
                    u.give('技能无效', 1)
                elif mode == 'miss':
                    u.skills[mid] = replace(c.move, sure=False, accuracy=0)
                else:
                    u.give('必中', 1)
                actual = b.execute(u, mid, True)
                if mode:
                    self.assertTrue({'invalid': actual.invalid, 'miss': actual.missed,
                                     'mute': actual.hit_muted}[mode])
                self.assertEqual(actual.power, c.move.power)
                self.assertFalse(hasattr(actual, '_trial_f_rate'))
                self.assertIn('中毒', u.status)
                self.assertFalse(u.charges['日月安属反弹'])

    def test_1515_strict_threshold_and_live_stat_after_earlier_rows(self):
        for uid, sid, limit, key, percent in ((4706, 37645, 1000, 'spa', 50),
                                               (4911, 38419, 1700, 'spe', 17)):
            for delta in (-1, 0, 1):
                b, ref = battle(uid, sid, hp=limit+delta)
                u, v = ref.user, ref.target
                u.give('必中', 1)
                u.temp['增伤'] = .3
                v.give('增伤', 1)
                v.shield = 4000
                c = b.execute(u, sid, True)
                if sid == 38419:
                    self.assertEqual(u.stages['spe'], 1)  # 959 precedes 1515
                self.assertEqual(c.damage, 0)
                self.assertAlmostEqual(c.multiplier, 1.3 + (limit/1000 if delta > 0 else 0))
                self.assertEqual(v.maxhp-v.hp, u.stat(key)*percent//100 if delta < 0 else 0)

    def test_additive_rates_need_this_cast_and_do_not_change_the_preview(self):
        for uid, sid, eid, boost, first, expected in (
                (4633, 37304, 1198, 0, True, 1), (3739, 32664, 1357, 0, False, .6),
                (4697, 37684, 1472, 1, True, 1), (4911, 38419, 1515, 0, True, 1.7)):
            b, c = battle(uid, sid, hp=5000, multiplier=1.2, power=100)
            u, v = c.user, c.target
            u.stages['spe'] = boost
            c.first = first
            u.give('增伤', 1, .3)
            u.give('额外增伤', 1, .4)
            self.assertEqual(registry.damage_bonus(b, c), 0)
            self.assertTrue(invoke(b, c, eid, 'prepare'))
            before = (b.rng.getstate(), b.snapshot(), vars(c).copy(), len(b.ledger.report(b)['rules']))
            self.assertEqual([registry.damage_bonus(b, c) for _ in range(2)], [expected, expected])
            self.assertEqual(registry.damage_bonus(b, replace(c)), 0)
            self.assertEqual((b.rng.getstate(), b.snapshot(), vars(c), len(b.ledger.report(b)['rules'])), before)
            b.strike(c)
            self.assertAlmostEqual(c.multiplier, 1.2*(1+.3+expected)*1.4)
            b.turn += 1
            self.assertEqual(registry.damage_bonus(b, c), 0)

    def test_1727_probability_boundary_immunity_and_consumption_on_positive_attack_only(self):
        for roll, immune, armed in ((.799, False, False), (.8, False, True), (.1, True, True)):
            b, c = battle(4275, 27723, opponent=4422)
            u, v = c.user, c.target
            if immune:
                v.give('固有免控', 1, removable=False)
            with patch.object(b.rng, 'random', return_value=roll):
                self.assertTrue(invoke(b, c, 1727))
            self.assertEqual('沉默' in v.status, not armed)
            self.assertEqual(bool(u.charges['日月安属反弹']), armed)
            attack = Cast(v, u, v.skills[36141], True)
            self.assertEqual(b.damage(v, u, 30, '固定'), 30)
            self.assertEqual(b.damage(v, u, 40, '真实'), 40)
            self.assertTrue(b.grant_attack_immunity(u, 1))
            self.assertEqual(b.damage(v, u, 50, '攻击', cast=attack), 0)
            self.assertEqual(bool(u.charges['日月安属反弹']), armed)
            attack = Cast(v, u, v.skills[36141], True)
            self.assertEqual(b.damage(v, u, 100, '攻击', cast=attack), 0 if armed else 100)
            self.assertEqual(v.maxhp-v.hp, 100 if armed else 0)
            self.assertFalse(u.charges['日月安属反弹'])

    def test_1727_every_segment_reflects_once_with_resistance_and_cover_then_expires(self):
        for side in (0, 1):
            teams = [[dict(uid=4275, panel={'hp': 6000})], [dict(uid=3986, panel={'hp': 6000})]]
            b = Battle(teams[side], teams[1-side], experimental=True, rules_version=5, seed=2, audit=True)
            u, v = b.front(side), b.front(1-side)
            b.pp(u, 99)
            b.pp(v, 99)
            v.give('固有免控', 2, removable=False)
            u.give('必中', 1)
            self.assertFalse(b.execute(u, 27723, True).invalid)
            self.assertTrue(u.charges['日月安属反弹'])
            b.purge(u)
            u.shield = 500
            v.cover, v.resist['百分比'] = 10, 25
            v.give('必中', 2)
            c = b.execute(v, 33889, False)
            rows = b.ledger.report(b)
            packets = [e['raw'] for e in rows['events'] if e['kind'] == '攻击']
            echoes = [e['raw'] for e in rows['events'] if e['reason'] == '日月安属反弹']
            self.assertEqual((len(echoes), echoes), (c.hits, packets))
            self.assertGreaterEqual(c.hits, 3)
            self.assertEqual((c.damage, u.shield, v.cover), (0, 500, 0))
            self.assertEqual(v.maxhp-v.hp, sum(n*75//100 for n in packets)-10)
            self.assertFalse(any(e['residual'] for e in rows['net']))
            self.assertNotIn('日月安属本招', u.temp)
            u.shield = 0
            standalone = Cast(v, u, v.skills[33889], False)
            self.assertEqual(b.damage(v, u, 25, '攻击', cast=standalone), 25)
            self.assertGreater(b.execute(v, 33889, False).damage, 0)

    def test_1727_invalid_then_miss_keep_the_charge_until_an_attack_with_muted_hits(self):
        for side in (0, 1):
            teams = [[dict(uid=4275, panel={'hp': 9000})], [dict(uid=4468, panel={'hp': 9000})]]
            b = Battle(teams[side], teams[1-side], experimental=True, rules_version=5, seed=2, audit=True)
            u, v = b.front(side), b.front(1-side)
            u.give('必先', 1)
            v.give('固有免控', 2, removable=False)
            for mode in ('invalid', 'miss', 'muted'):
                b.pp(u, 99)
                b.pp(v, 99)
                (v if mode == 'invalid' else u).give('技能无效', 1)
                if mode == 'miss':
                    v.skills[36386] = replace(v.skills[36386], sure=False, accuracy=0)
                if mode == 'muted':
                    v.give('必中', 1)
                    v.charges['命中失效'] = 1
                b.step(*((36386, 27723) if side else (27723, 36386)))
                self.assertEqual(bool(u.charges['日月安属反弹']), mode != 'muted')
                events = b.ledger.report(b)['events']
                echoes = [e for e in events if e['reason'] == '日月安属反弹']
                self.assertEqual(len(echoes), int(mode == 'muted'))
                self.assertNotIn('日月安属本招', u.temp)

    def test_1727_reflected_damage_is_not_reflected_again_and_leaving_drops_pending_charge(self):
        b = Battle([4275, 4633], [4422], experimental=True, rules_version=5, audit=True)
        u, v = b.front(0), b.front(1)
        c = Cast(u, v, u.skills[27723], True)
        v.give('固有免控', 2, removable=False)
        v.give('弹粉', 1)
        attack = Cast(v, u, v.skills[36141], False)
        for _ in range(2):
            self.assertTrue(invoke(b, c, 1727))
        self.assertEqual(u.charges['日月安属反弹'], 1)
        hp = u.hp
        self.assertEqual(b.damage(v, u, 80, '攻击', cast=attack), 0)
        self.assertEqual(u.hp, hp)
        self.assertFalse(u.charges['日月安属反弹'])
        self.assertTrue(invoke(b, c, 1727))
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertFalse(u.charges['日月安属反弹'])
        self.assertFalse(invoke(b, c, 1727))
