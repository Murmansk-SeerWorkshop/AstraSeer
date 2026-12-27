"""Shield removal, consumption and disabled defenses in trial rule five."""
import unittest
from unittest.mock import patch

from pvp import Battle, trial_effects, trial_souls
from pvp.state import Cast


def pair(target=2724, *, version=5, trial=True):
    b = Battle([dict(uid=3586, panel={'hp': 12000})],
               [dict(uid=target, panel={'hp': 22000}), 4422],
               experimental=trial, seed=2, audit=True, rules_version=version)
    b.front(0).give('必中', 1)
    return b, b.front(0), b.front(1)


class ShieldBoundary(unittest.TestCase):
    def setUp(self):
        self.events = self.enterContext(patch.object(trial_effects, 'events', return_value=None, create=True))
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))

    def test_only_2318_explicitly_turns_consumption_into_a_break(self):
        b, u, v = pair()
        events = []

        def record(game, owner, phase, *args):
            if phase == 'shield_broken':
                events.append((args, owner.shield, game.shield_cause(owner), game.shield_cause(u)))

        self.events.side_effect = record
        v.cover = 50
        for broken in (False, True):
            v.shield = 731
            self.assertEqual(b.consume_shield(v, broken=broken), 731)
            self.assertEqual((v.shield, v.cover, b.consume_shield(v)), (0, 50, 0))
        v.shield = 123
        self.assertEqual(b.clear_shield(v), 123)
        v.shield = 200
        self.assertEqual(b.damage(u, v, 50, '攻击'), 0)
        self.assertEqual(b.damage(u, v, 162, '攻击'), 12)
        self.assertEqual(b.clear_cover(v), 50)
        self.assertEqual(events, [(('盾',), 0, reason, '') for reason in ('消耗', '击破', '消除', '击破')]
                         + [(('罩',), 0, '', '')])
        self.assertEqual(b.shield_cause(v), '')
        self.assertFalse(any(entry['residual'] for entry in b.ledger.report(b)['net']))

    def test_nested_disappearance_restores_the_outer_event_even_on_error(self):
        b, u, v = pair()
        v.shield = v.cover = 200
        seen = []

        def record(game, owner, phase, kind):
            seen.append((kind, game.shield_cause(owner)))
            if kind == '盾':
                game.clear_cover(owner)
                seen.append((kind, game.shield_cause(owner)))
                raise RuntimeError('callback')

        self.events.side_effect = record
        with self.assertRaisesRegex(RuntimeError, 'callback'):
            b.consume_shield(v)
        self.assertEqual(seen, [('盾', '消耗'), ('罩', ''), ('盾', '消耗')])
        self.assertEqual(b.shield_cause(v), '')

    def test_three_tears_suspend_absorption_not_the_shield_balance_or_cover(self):
        b, u, v = pair()
        v.shield = v.cover = 300
        v.memory['蚀砚之泪'] = 2
        self.assertEqual(b.damage(u, v, 50, '攻击'), 0)
        v.memory['蚀砚之泪'] = 3
        self.assertTrue(b.shield_disabled(v))
        self.assertEqual(b.effective_shield(v), 0)
        self.assertEqual(b.damage(u, v, 50, '攻击'), 50)
        self.assertEqual(b.damage(u, v, 30, '百分比'), 0)
        self.assertEqual((v.shield, v.cover), (250, 270))
        v.memory['蚀砚之泪'] = 0
        self.assertEqual(b.effective_shield(v), 250)
        self.assertEqual(b.damage(u, v, 30, '攻击'), 0)
        v.memory['蚀砚之泪'] = 4
        self.assertEqual(b.consume_shield(v), 220)
        self.assertEqual((v.shield, v.cover), (0, 270))
        b.switch(1, 1)
        self.assertFalse(b.shield_disabled(b.front(1)))
        b.switch(1, 0)
        self.assertTrue(b.shield_disabled(v))

    def test_disabled_26057_is_disarmed_at_disappearance_without_damage_or_status(self):
        for tears in (2, 3, 4):
            b, u, v = pair()
            u.shield = 400
            u.charges['血色护盾'] = 1
            u.memory['蚀砚之泪'] = tears
            self.assertEqual(b.clear_shield(u), 400)
            self.assertFalse(u.charges['血色护盾'])
            self.assertEqual(v.maxhp-v.hp, 400 if tears < 3 else 0)
            self.assertEqual('流血' in v.status, tears < 3)
            u.memory['蚀砚之泪'] = 0
            u.shield = 1
            b.clear_shield(u)
            self.assertEqual(v.maxhp-v.hp, 400 if tears < 3 else 0)

    def test_old_rules_and_standard_play_ignore_both_thresholds(self):
        for version, trial in ((1, True), (2, True), (3, True), (4, True), (5, False)):
            b, u, v = pair(3056 if not trial else 2724, version=version, trial=trial)
            v.shield = 80
            v.memory['蚀砚之泪'] = 4
            self.assertFalse(b.shield_disabled(v) or b.attack_immunity_disabled(v))
            self.assertEqual(b.consume_shield(v), 0)
            self.assertEqual(b.damage(u, v, 100, '攻击'), 20)
            v.give('免攻', 1)
            self.assertTrue(b.execute(u, 31894, True).blocked)


class AttackImmunity(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_effects, 'events', return_value=None, create=True))
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))

    def test_four_tears_disable_skill_immunity_but_leave_invalidation_and_reduction(self):
        for tears in (3, 4):
            b, u, v = pair()
            v.memory['蚀砚之泪'] = tears
            v.charges['免攻'] = 1
            with patch.object(b, 'resolve_hit'):
                c = b.execute(u, 31894, True)
                self.assertEqual(c.invalid, tears < 4)
                self.assertEqual(c.damage > 0, tears == 4)
                self.assertEqual(v.charges['免攻'], int(tears == 4))
                u.give('封攻', 1)
                self.assertTrue(b.execute(u, 31894, True).invalid)
            v.give('减伤', 1, 1)
            self.assertEqual(b.damage(u, v, 120, '攻击'), 0)

    def test_four_tears_leave_timed_and_charged_guards_available_for_later(self):
        for key in ('免攻击', '免伤反真', '攻击转化', '转化'):
            b, u, v = pair()
            b.set_hp(v, 1000, '消耗')
            v.memory['蚀砚之泪'] = 4
            v.charges[key] = 1
            cast = Cast(u, v, u.skills[31894], True)
            self.assertEqual(b.damage(u, v, 121, '攻击', cast=cast), 121)
            self.assertEqual((v.hp, u.hp, v.charges[key]), (879, u.maxhp, 1))
            v.memory['蚀砚之泪'] = 3
            self.assertEqual(b.damage(u, v, 121, '攻击', cast=cast), 0)
            self.assertEqual(v.charges[key], 0)
        for key in ('免攻击', '攻击转化', '转化', '免小伤', '免大伤'):
            b, u, v = pair()
            v.give(key, 2, 300 if key == '免小伤' else 1)
            v.memory['蚀砚之泪'] = 4
            self.assertFalse(b.immune(v, '攻击'))
            self.assertEqual(b.damage(u, v, 121, '攻击'), 121)
            v.memory['蚀砚之泪'] = 3
            self.assertEqual(b.damage(u, v, 121, '攻击'), 0)

    def test_four_tears_only_exclude_attacks_from_conversion_and_scales(self):
        b, u, v = pair(4500)
        v.memory['蚀砚之泪'] = 4
        self.assertEqual(b.damage(u, v, 200, '攻击'), 200)
        self.assertTrue(v.memory['红色龙鳞'])
        self.assertEqual(b.damage(u, v, 200, '固定'), 0)
        self.assertFalse(v.memory['红色龙鳞'])
        v.give('转化', 1)
        self.assertEqual(b.damage(u, v, 100, '百分比'), 0)
        self.assertEqual(v.maxhp-v.hp, 100)

    def test_crit_immunity_and_blocking_differ_from_100_percent_physical_reduction(self):
        for key in ('免暴', '免暴伤', '反暴', '抵暴', '魔君抵挡', '免物攻伤害', '双人魂印'):
            for tears in (3, 4):
                b, u, v = pair({'魔君抵挡': 3414, '双人魂印': 4950}.get(key, 2724))
                u.give('必暴', 1)
                v.memory['蚀砚之泪'] = tears
                if key == '抵暴':
                    v.charges[key] = 1
                elif key == '魔君抵挡':
                    v.temp[key] = 1
                elif key != '双人魂印':
                    v.give(key, 1)
                with patch.object(b, 'resolve_hit'):
                    c = b.execute(u, 31894, True)
                self.assertTrue(c.crit)
                self.assertEqual(c.damage > 0, tears == 4 and key != '免物攻伤害', (tears, key))
                if key == '抵暴':
                    self.assertEqual(v.charges[key], int(tears == 4))
                if key == '反暴':
                    self.assertEqual(u.maxhp-u.hp, c.raw if tears == 3 else 0)

    def test_2316_immunity_is_distinct_from_1664_invalidation(self):
        for key in ('五圣', '弱攻无效'):
            b, u, v = pair()
            v.memory['蚀砚之泪'] = 4
            v.give(key, 1)
            u.stages['atk'] = -1
            with patch.object(b, 'resolve_hit'):
                c = b.execute(u, 31894, True)
            self.assertEqual(c.invalid, key == '弱攻无效')

    def test_exposed_opponent_does_not_roll_487_or_advance_a_blocked_martial_path(self):
        for tears in (3, 4):
            b, u, v = pair(4766)
            v.memory['蚀砚之泪'] = tears
            with patch.object(b, 'resolve_hit'):
                c = b.execute(u, 31894, True)
            self.assertEqual(c.invalid, tears == 3)
            self.assertEqual(v.memory['抵挡'] > 0, tears == 3)
            b, u, v = pair(3711)
            v.memory['蚀砚之泪'] = tears
            with patch('pvp.monica.blocked', return_value=True) as blocked, patch.object(b, 'resolve_hit'):
                c = b.execute(u, 31894, True)
            self.assertEqual(c.invalid, tears == 3)
            self.assertEqual(blocked.call_count, int(tears == 3))
