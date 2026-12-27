"""Scope and callback contract for the optional rule-5 A group."""
import unittest

from pvp import Battle, soul_group_a as group, trial_souls
from pvp.catalog import DEFAULT, profile
from pvp.soul_terms import _verified
from pvp.state import Cast


def fixture(mark=968):
    b = Battle([dict(uid=group.MARKS[mark][0], soul=mark), 3389], [3389, 3532],
               experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


class SoulGroupA(unittest.TestCase):
    def test_exact_reviewed_bindings_only(self):
        # 707 and 841 are separately registered in soul_group_a_special.
        self.assertEqual(set(group.MARKS), {
            128, 372, 574, 395, 396, 560, 694, 718, 722, 2093, 752, 1209, 782,
            804, 1736, 817, 1718, 828, 1985, 847, 849, 928, 1474, 968, 999, 1756,
        })
        for sid, (uid, eid, args, active, missing) in group.MARKS.items():
            with self.subTest(soul=sid):
                self.assertNotIn(uid, DEFAULT)
                valid = profile(uid, experimental=True)['souls']
                self.assertIn((sid, eid), [(s['id'], s['effect_id']) for s in valid])
                self.assertEqual(_verified(sid, eid, args), args)
                self.assertTrue(active.strip() and missing.strip())

    def test_old_rules_wrong_identity_and_bench_are_inert(self):
        for field, value in (('soul', 707), ('uid', 3389), ('soul_eid', 989),
                             ('trial_only', False), ('hp', 0), ('bench', 1),
                             *(('rules_version', n) for n in range(1, 5))):
            with self.subTest(field=field, value=value):
                b, u, v = fixture()
                if field == 'rules_version':
                    b.rules_version = value
                elif field == 'bench':
                    b.index[0] = value
                else:
                    setattr(u, field, value)
                u.give('魔尊强攻', 1)
                c = Cast(u, v, u.skills[32393], True, damage=281)
                before = b.snapshot(), b.rng.getstate()
                group.enter(b, u, v)
                group.prepare(b, c)
                group.after_attack(b, c)
                self.assertEqual(group.priority_bonus(b, u, c.id), 0)
                self.assertFalse(c.crit)
                self.assertEqual((b.snapshot(), b.rng.getstate()), before)
                self.assertFalse(b.ledger.report(b)['rules'])

    def test_only_current_pair_including_entry_number_can_receive_a_cast(self):
        b, u, v = fixture()
        c = Cast(u, v, u.skills[32393], True, damage=281)
        rng = b.rng.getstate()
        v.entries += 1
        group.after_attack(b, c)
        v.entries -= 1
        u.entries += 1
        group.after_attack(b, c)
        self.assertEqual(b.rng.getstate(), rng)
        self.assertEqual(group.priority_bonus(b, u, -1), 0)
        group.after_attack(b, Cast(u, v, c.move, True, damage=281))
        self.assertNotEqual(b.rng.getstate(), rng)
        b, u, v = fixture(560)
        attack = next(move for move in v.skills.values() if move.attack)
        group.opponent_used(b, u, Cast(v, b.teams[0][1], attack, True, damage=301))
        self.assertFalse(u.effects)
        group.opponent_used(b, u, Cast(v, u, attack, True, damage=301))
        self.assertIn('减伤', u.effects)

    def test_priority_queries_are_pure_for_every_form(self):
        for sid in group.MARKS:
            with self.subTest(soul=sid):
                b, u, v = fixture(sid)
                group.enter(b, u, v)
                group.start(b, u, v)
                before = b.snapshot(), b.rng.getstate(), b.log[:], b.ledger.report(b)
                for mid in u.skills:
                    self.assertIs(type(group.priority_bonus(b, u, mid)), int)
                self.assertEqual((b.snapshot(), b.rng.getstate(), b.log, b.ledger.report(b)), before)

    def test_bonus_strikes_are_not_new_uses(self):
        b, u, v = fixture()
        u.give('魔尊强攻', 1)
        c = Cast(u, v, u.skills[32393], True, damage=281, bonus=True)
        before = b.snapshot(), b.rng.getstate()
        group.prepare(b, c)
        group.after_attack(b, c)
        group.used(b, c)
        self.assertFalse(c.crit)
        self.assertEqual((b.snapshot(), b.rng.getstate()), before)

    def test_new_events_use_current_trial_front_and_correct_source(self):
        for mode in ('版本', '标准', '标志', '替补', '形态', 'EID', '过期', '对手', '额外', '死亡', '正常'):
            with self.subTest(mode=mode):
                b, u, v = fixture(999)
                m = next(s for s in u.skills.values() if s.attack)
                c = Cast(u, v, m, True, hits=3, bonus=mode == '额外')
                hook = trial_souls.get_hook(b, u, 'use')
                if mode == '版本':
                    b.rules_version = 4
                elif mode == '标准':
                    b.experimental = False
                elif mode == '标志':
                    u.trial_only = False
                elif mode == '替补':
                    b.index[0] = 1
                elif mode == '形态':
                    u.uid = 3637
                elif mode == 'EID':
                    u.soul_eid = 2141
                elif mode == '过期':
                    v.entries += 1
                elif mode == '死亡':
                    u.hp = 0
                before = v.hp
                hook(b, u, b.teams[1][1] if mode == '对手' else v, c)
                self.assertEqual(before-v.hp, 18 if mode == '正常' else 0)

    def test_specialized_queries_do_not_consume_layers_or_draw_rng(self):
        for sid in (372, 574):
            b, u, v = fixture(sid)
            hook = trial_souls.get_hook(b, u, 'reflect_extra_damage')
            for layers in (3, 4, 5):
                u.memory['神耀能量'] = layers
                before = b.snapshot(), b.rng.getstate()
                for kind in ('攻击', '真实', '固定', '百分比'):
                    self.assertIs(hook(b, u, v, kind), kind == '固定' and layers >= 4)
                self.assertEqual((b.snapshot(), b.rng.getstate()), before)
            b.rules_version = 4
            self.assertFalse(hook(b, u, v, '固定'))
        b, u, v = fixture(2093)
        u.charges.update(九劫之痕=1, 百炼之炎=1)
        self.assertFalse(group.reflect_extra_damage(b, u, v, '固定'))
        self.assertTrue(group.blocks_status(b, u, v, '焚烬'))
        self.assertTrue(group.blocks_status(b, u, v, '麻痹'))
        self.assertFalse(group.blocks_status(b, u, v, '睡眠'))
        self.assertFalse(group.blocks_status(b, u, b.teams[1][1], '焚烬'))
        b.experimental = False
        self.assertFalse(group.blocks_status(b, u, v, '麻痹'))

    def test_shield_and_counterattack_only_receive_matching_cast_and_entry(self):
        b, u, v = fixture(1985)
        c = Cast(v, u, next(x for x in v.skills.values() if x.attack), True)
        hook = trial_souls.get_hook(b, u, 'shield_broken')
        hook(b, u, b.teams[1][1], '盾')
        self.assertEqual(v.hp, v.maxhp)
        hook(b, u, v, '盾')
        self.assertEqual(v.hp, v.maxhp-v.maxhp//3)
        v.entries += 1
        group.opponent_use(b, u, v, c)
        self.assertIsNone(group.incoming_damage(b, u, v, '攻击', 100, c))
        c = Cast(v, u, c.move, True)
        group.opponent_use(b, u, v, c)
        self.assertEqual(group.incoming_damage(b, u, v, '攻击', 100, c), 50)
        self.assertIsNone(group.incoming_damage(b, u, v, '真实', 100, c))
        u.entries += 1
        group.on_attack(b, u, v, c)
        self.assertIsNone(group.incoming_damage(b, u, v, '攻击', 100, c))
