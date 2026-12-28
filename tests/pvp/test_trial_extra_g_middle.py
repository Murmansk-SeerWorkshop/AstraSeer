"""G 组 1076–1570，用真实试验配招验证条件与副作用。"""
import unittest
from unittest.mock import patch

from pvp import trial_extra_g_middle as extra
from pvp.attack_rules import power_and_type
from pvp.state import Cast
from pvp.terms import references, trigger_tag
from tests.pvp.test_trial_extra_a_middle import cast


def hit(b, c, eid):
    args, = (tuple(a) for key, a in references()['skills'][str(c.id)] if key == eid)
    return extra.hit(b, c, eid, args)


class TrialExtraGMiddle(unittest.TestCase):
    def test_exact_rows_and_exclusions(self):
        self.assertNotIn(1277, extra.CLAUSES)
        for eid, (tag, _, skills) in extra.CLAUSES.items():
            self.assertEqual(tag, trigger_tag(eid))
            for sid, args in skills.items():
                self.assertIn([eid, list(args)], references()['skills'][str(sid)])

    def test_1367_seals_only_after_both_attempts_fail_and_observes_late_use(self):
        for first in (True, False):
            for blocked in (1, 2):
                b, c = cast(3683, 26302, first=first)
                u, v = c.user, c.target
                v.charges['免异常'] = blocked
                with patch.object(b.rng, 'sample', return_value=['烧伤', '冻伤']) as draw:
                    self.assertTrue(hit(b, c, 1367))
                    draw.assert_called_once()
                self.assertEqual((u.attempts, v.charges['免异常']), ([('烧伤', 1), ('冻伤', 1)], 0))
                if blocked == 1:
                    self.assertNotIn('封属', v.effects)
                    self.assertIn('冻伤', v.status)
                else:
                    expected = (1, 1, 0, 0) if first else (0, 1, 1, 0)
                    for turn, value in enumerate(expected, 1):
                        v.turn = turn
                        self.assertEqual(v.value('封属'), value)

    def test_1076_1487_priority_is_pure_and_cover_is_not_shield(self):
        for uid, sid, eid, results in ((4749, 29025, 1076, (2, 0)), (4840, 38162, 1487, (0, 1))):
            b, c = cast(uid, sid)
            u, v = c.user, c.target
            u.cover, v.stages['atk'] = 100, -2
            for n, expected in enumerate(results):
                u.shield = v.stages['spe'] = n
                state = b.snapshot(), b.rng.getstate()
                self.assertEqual(extra.priority(b, u, sid, eid, ()), expected)
                self.assertEqual(state, (b.snapshot(), b.rng.getstate()))

    def test_1123_only_successful_theft_grants_next_turn_priority(self):
        for uid, sid in ((3683, 30868), (4421, 36127)):
            b, c = cast(uid, sid)
            u, v = c.user, c.target
            self.assertFalse(hit(b, c, 1123))
            v.stages.update(atk=2, spe=-1)
            u.give('禁止强化', 1)
            self.assertFalse(hit(b, c, 1123))
            self.assertNotIn('先制', u.effects)
            b.purge(u)
            self.assertTrue(hit(b, c, 1123))
            self.assertEqual((u.stages['atk'], v.up, v.stages['spe']), (2, 0, -1))
            for turn, delta in ((1, 0), (2, 2), (3, 0)):
                u.turn = turn
                self.assertEqual(u.value('先制'), delta)

    def test_1159_steal_at_cap_grants_only_one_personal_immunity(self):
        b, c = cast(4618, 37203)
        u, v = c.user, c.target
        u.stages['def'], v.stages['def'] = 6, 1
        v.give('锁强化', 1)
        self.assertFalse(hit(b, c, 1159))
        self.assertFalse(u.charges['免异常'])
        b.purge(v)
        self.assertTrue(hit(b, c, 1159))
        self.assertFalse(b.inflict(v, u, '疲惫'))
        self.assertTrue(b.inflict(v, u, '疲惫'))
        self.assertEqual((u.stages['def'], v.up), (6, 0))
        self.assertNotIn('免异常次数', b.party[u.side])

    def test_1166_clears_only_negative_and_priority_is_removable(self):
        b, c = cast(4648, 28737)
        u = c.user
        u.stages.update(spa=1, spe=-3)
        u.give('锁弱化', 1)
        self.assertFalse(hit(b, c, 1166))
        b.purge(u)
        self.assertTrue(hit(b, c, 1166))
        self.assertFalse(hit(b, c, 1166))
        self.assertEqual((u.stages['spa'], u.stages['spe']), (1, 0))
        effect = u.effects['先制']
        self.assertEqual((effect.start, effect.stop, effect.value), (2, 4, 2))
        self.assertTrue(b.purge(u))

    def test_1185_current_hp_cost_and_percentage_damage_take_separate_paths(self):
        b, c = cast(4712, 37743)
        u, v = c.user, c.target
        u.hp, u.cover, v.resist['百分比'] = 801, 500, 25
        self.assertTrue(hit(b, c, 1185))
        self.assertEqual((u.hp, u.cover, v.hp), (401, 500, 1200))
        v.give('免百分比', 1)
        self.assertTrue(hit(b, c, 1185))
        self.assertEqual((u.hp, v.hp), (201, 1200))
        u.hp = 1
        self.assertFalse(hit(b, c, 1185))
        self.assertEqual(u.hp, 1)

    def test_1256_only_below_threshold_and_failed_burn_gives_one_extra_factor(self):
        b, c = cast(3467, 31272)
        u, v = c.user, c.target
        c.raw, c.damage = 500, 300
        self.assertFalse(hit(b, c, 1256))
        c.damage = 299
        self.assertTrue(hit(b, c, 1256))
        self.assertIn('焚烬', v.status)
        self.assertFalse(u.charges['翻倍'])
        b.cleanse(v)
        b.party[v.side]['星执'] = '焚烬'
        self.assertTrue(hit(b, c, 1256))
        self.assertIn('星赐', v.status)
        for expected in (3, 1.5):
            attack = Cast(u, v, u.skills[31273], True, multiplier=1.5)
            power_and_type(b, attack)
            self.assertEqual(attack.multiplier, expected)

    def test_1295_first_move_only_and_reflection_expires(self):
        for uid, sid, turns in ((3532, 31615, 3), (4258, 35288, 2)):
            b, c = cast(uid, sid, first=False)
            self.assertFalse(hit(b, c, 1295))
            self.assertFalse(c.user.value('弹控'))
            # The default 神暮 doubles 3532's independent reflection chance.
            moves = (10127, 25916, 25915, 31615, 31616) if uid == 3532 else None
            b, c = cast(uid, sid, moves=moves)
            self.assertTrue(hit(b, c, 1295))
            c.user.turn = turns
            self.assertFalse(b.inflict(c.target, c.user, '中毒'))
            self.assertIn('中毒', c.target.status)
            c.user.turn += 1
            # 3532 also has an independent 50% reflection after this expires.
            with patch.object(b.rng, 'random', return_value=.9):
                self.assertTrue(b.inflict(c.target, c.user, '中毒'))

    def test_immediate_evolution_satisfies_control_without_failure_reward(self):
        # 终止衍化 turns 焚烬 into 烧伤 during inflict, before the callback returns.
        for uid, sid, eid in ((3467, 31272, 1256), (4633, 28701, 1364), (4344, 35742, 1570)):
            b, c = cast(uid, sid)
            u, v = c.user, c.target
            v.charges['终止衍化'] = 1
            v.hp = 500
            if eid == 1570:
                self.assertTrue(extra.prepare(b, c, eid, (80, 22, 3)))
            with patch.object(b.rng, 'sample', return_value=['焚烬', '中毒']), \
                    patch.object(b.rng, 'random', return_value=0.1):
                self.assertTrue(hit(b, c, eid))
            self.assertIn('烧伤', v.status)
            self.assertFalse(v.value('封属') or u.charges['翻倍'])
            self.assertEqual(v.hp, 500)

    def test_1343_conversion_is_once_after_actual_purge(self):
        b, c = cast(4866, 38252)
        u, v = c.user, c.target
        self.assertFalse(hit(b, c, 1343))
        v.give('先制', 1)
        v.give('锁回合', 1, removable=False)
        self.assertFalse(hit(b, c, 1343))
        self.assertFalse(u.charges['转化'])
        del v.effects['锁回合']
        self.assertTrue(hit(b, c, 1343))
        # Zero opposing PP leaves no ratio for 4866's independent reduction.
        b.pp(v, -99)
        u.hp = 500
        self.assertEqual(b.damage(v, u, 50, '真实'), 50)
        self.assertEqual(b.damage(v, u, 100, '固定'), 0)
        self.assertEqual(b.damage(v, u, 25, '百分比'), 25)
        self.assertEqual(u.hp, 525)

    def test_1364_both_draws_resolve_and_only_new_control_prevents_seal(self):
        for expected, sealed in ((['焚烬', '感染'], False), (['冻伤', '中毒'], True)):
            b, c = cast(4633, 28701)
            with patch.object(b.rng, 'sample', return_value=expected) as draw:
                self.assertTrue(hit(b, c, 1364))
                draw.assert_called_once_with(('烧伤', '冻伤', '中毒', '焚烬', '冰封', '感染'), 2)
            self.assertEqual(list(c.target.status), expected)
            self.assertEqual(bool(c.target.value('封属')), sealed)
        b, c = cast(4633, 28701, first=False)
        c.target.status['凝滞'] = 2
        with patch.object(b.rng, 'sample', return_value=['冻伤', '冰封']):
            self.assertTrue(hit(b, c, 1364))
        self.assertEqual(set(c.target.status), {'凝滞', '冻伤'})
        seal = c.target.effects['封属']
        self.assertEqual((seal.start, seal.stop), (2, 4))

    def test_1370_purges_first_then_fear_or_skill_heal_block(self):
        b, c = cast(3940, 33694)
        v = c.target
        v.give('免异常', 1)
        self.assertTrue(hit(b, c, 1370))
        self.assertIn('害怕', v.status)
        self.assertNotIn('禁疗', v.effects)
        for purgeable in (False, True):
            b, c = cast(3940, 33694, first=False)
            v = c.target
            if purgeable:
                v.give('先制', 1)
                v.charges['免异常'] = 1
            self.assertTrue(hit(b, c, 1370))
            self.assertNotIn('害怕', v.status)
            self.assertFalse(v.value('禁疗'))
            v.hp, v.turn = 900, 3
            self.assertEqual(b.heal(v, 100), 0)
            self.assertEqual(b.heal(v, 100, skill=False), 100)
            v.turn = 4
            self.assertEqual(b.heal(v, 100), 100)

    def test_1483_crit_seals_only_status_skills_for_two_actions(self):
        for first in (True, False):
            b, c = cast(4219, 35071, first=first)
            self.assertFalse(hit(b, c, 1483))
            c.crit = True
            self.assertTrue(hit(b, c, 1483))
            seal = c.target.effects['封属']
            self.assertEqual((seal.start, seal.stop), (1 + int(not first), 3 + int(not first)))
            c.target.turn = seal.start
            self.assertFalse(b.execute(c.target, 17226, False).invalid)
            status = next(s.id for s in c.target.skills.values() if not s.attack)
            self.assertTrue(b.execute(c.target, status, False).invalid)

    def test_1570_no_attempt_without_strict_pre_attack_advantage(self):
        for hp in (1300, 1500):
            b, c = cast(4344, 35742)
            c.user.hp = hp
            state = b.rng.getstate()
            self.assertFalse(extra.prepare(b, c, 1570, (80, 22, 3)))
            c.target.hp = 700
            self.assertFalse(hit(b, c, 1570))
            self.assertEqual((c.target.hp, b.rng.getstate()), (700, state))

    def test_1570_pre_attack_snapshot_once_then_one_roll_or_percentage_fallback(self):
        for roll, converted, status, hp in ((.799, False, '焚烬', 1100), (.8, False, None, 700),
                                            (.799, True, '星赐', 700)):
            b, c = cast(4344, 35742)
            u, v = c.user, c.target
            v.hp, v.resist['百分比'] = 1100, 20
            if converted:
                b.party[v.side]['星执'] = '焚烬'
            with patch.object(b.rng, 'random', return_value=roll) as draw:
                self.assertFalse(hit(b, c, 1570))
                self.assertTrue(extra.prepare(b, c, 1570, (80, 22, 3)))
                u.hp = 500
                self.assertTrue(hit(b, c, 1570))
                self.assertFalse(hit(b, c, 1570))
                draw.assert_called_once_with()
            self.assertEqual((list(v.status), v.hp), ([status] if status else [], hp))
