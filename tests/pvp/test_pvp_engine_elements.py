"""Typed skill damage and post-verdict reactions, independent of owner scripts."""
import unittest
from unittest.mock import patch

from pvp import Battle, trial_effects, trial_souls
from pvp.state import Cast


def pair(*, version=5, trial=True, user=4586, target=2724, audit=True):
    b = Battle([dict(uid=user, panel={'hp': 12000}), 3056],
               [dict(uid=target, panel={'hp': 12000}), 4422],
               rules_version=version, experimental=trial, audit=audit, seed=1)
    return b, b.front(0), b.front(1)


class ElementDamage(unittest.TestCase):
    def setUp(self):
        self.hooks = {}

        def resolve(game, owner, phase, **kwargs):
            return self.hooks.get(phase)

        self.enterContext(patch.object(trial_souls, 'get_hook', resolve, create=True))
        self.events = self.enterContext(patch.object(trial_effects, 'events', create=True, return_value=None))

    def test_chart_only_including_double_types_immunity_and_truncation(self):
        b, u, v = pair()
        u.element = '次元龙'
        u.stages['atk'] = u.stages['spa'] = 6
        v.stages['def'] = v.stages['spd'] = -6
        u.give('必暴', 1)
        u.give('增伤', 1, 2)
        u.give('最低伤害', 1, 9000)
        state = b.rng.getstate()
        for element, defense, base, factor, loss in (
                ('次元龙', '火', 50, .75, 37), ('次元·龙系', '龙', 50, 1.5, 75),
                ('次元龙', '神秘轮回', 100, .875, 87), ('电', '地面', 100, 0, 0),
                ('远古光', '暗影', 50, 1.5, 75), ('神秘•轮回系', '次元龙', 120, 1.25, 150)):
            v.element = defense
            self.assertEqual(b.element_damage(u, v, base, element, reason='系别校验'), loss)
            event = b.ledger.report(b)['events'][-1]
            self.assertEqual((event['kind'], event['raw'], event['loss']), ('属性', loss, loss))
            self.assertEqual((event['formula']['base'], event['formula']['factor']), (base, factor))
            if loss:
                self.assertEqual(event['reason'], '系别校验')
        self.assertEqual(b.rng.getstate(), state)
        self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_attack_and_extra_damage_guards_are_neither_applied_nor_spent(self):
        b, u, v = pair()
        v.element = '暗影'
        v.resist.update({'固定': 100, '百分比': 100})
        v.shield, v.cover = 500, 800
        for key in ('免攻击', '攻击转化', '免攻', '抵减', '转化', '免伤反真', '下击易伤'):
            v.charges[key] = 1
        before = v.charges.copy()
        for key in ('免固定', '免百分比', '弹粉', '免攻击', '免攻', '转化', '减伤', '易伤'):
            v.give(key, 1)
        u.give('固定百分比输出降低', 1, .8)
        u.give('攻击伤害减少', 1, 500)
        self.assertEqual(b.element_damage(u, v, 100, '电'), 200)
        self.assertEqual((v.shield, v.cover, v.charges), (500, 800, before))
        self.assertEqual((v.temp['属性承伤'], v.temp['受到伤害'], u.temp['造成伤害']), (200, 200, 200))
        self.assertFalse(v.temp['被攻击'] or v.temp['技能承伤'] or v.memory['上次受击'] or b.this_fixed)
        event = b.ledger.report(b)['events'][-1]
        self.assertEqual((event['shield'], event['cover'], event['pending']), (0, 0, 200))

    def test_non_true_reductions_elemental_immunity_and_live_incoming_event(self):
        b, u, v = pair()
        v.element = '地面'
        u.give('威怯', 1)
        u.status['臣服'] = u.turn+1
        self.assertEqual(b.element_damage(u, v, 100, '水'), 0)
        u.status.clear()
        v.give('免属性', 1)
        self.assertEqual(b.element_damage(u, v, 100, '水'), 0)
        del v.effects['免属性']
        self.events.reset_mock()
        self.events.side_effect = lambda game, owner, phase, *args: args[1]//2 if phase == 'incoming_damage' else None
        self.assertEqual(b.element_damage(u, v, 100, '水'), 40)
        self.events.assert_called_once_with(b, v, 'incoming_damage', '属性', 80, None)
        self.assertEqual(b.ledger.report(b)['events'][-1]['adjusted'], 40)

    def test_temporary_type_and_actual_loss_respect_retention(self):
        b, u, v = pair()
        self.assertTrue(b.override_element(v, '龙'))
        b.set_hp(v, 12, '消耗')
        seen = []

        def retain(game, owner, foe, kind, amount, c):
            seen.append((owner, foe, kind, amount, c))
            return owner.hp-1

        self.hooks['lethal_damage'] = retain
        self.assertEqual(b.element_damage(u, v, 100, '次元龙'), 11)
        self.assertEqual(seen, [(v, u, '属性', 150, None)])
        self.assertEqual(v.hp, 1)
        self.hooks.clear()
        self.assertEqual(b.element_damage(u, v, 100, '次元龙'), 1)
        self.assertEqual(v.hp, 0)
        self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_bench_protection_and_audit_toggle(self):
        results = []
        for audit in (False, True):
            b = Battle([4586, 4500], [2724, 4422], experimental=True, audit=audit)
            u, v = b.front(0), b.front(1)
            self.assertEqual(b.element_damage(u, b.teams[1][1], 120, '远古光'), 0)
            self.assertEqual(b.element_damage(u, v, 120, '远古光'), 180)
            results.append((b.snapshot(), b.rng.getstate(), b.log))
        self.assertEqual(*results)

    def test_invalid_values_do_not_change_state_and_older_modes_have_no_element_packet(self):
        for version in range(1, 5):
            b, u, v = pair(version=version)
            self.assertEqual(b.element_damage(u, v, 100, '次元龙'), 0)
        for trial in (False, True):
            b, u, v = pair(user=3586, target=3673, trial=trial)
            self.assertEqual(b.element_damage(u, v, 100, '次元龙'), 0)
        b, u, v = pair()
        before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
        for value, element in ((-1, '电'), (True, '水'), (2.5, '草'), (100, '未知系'), (100, None)):
            with self.assertRaises(ValueError):
                b.element_damage(u, v, value, element)
        with self.assertRaisesRegex(ValueError, 'element_damage'):
            b.damage(u, v, 100, '属性')
        self.assertEqual((b.snapshot(), b.rng.getstate(), b.ledger.report(b)), before)


class PostVerdict(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))
        self.after = self.enterContext(patch.object(trial_effects, 'after_ko', create=True))

    def test_2089_previous_grant_can_trigger_on_a_muted_hit_after_all_verdict_handlers(self):
        for muted in (False, True):
            b, u, v = pair()
            c = Cast(u, v, u.skills[37004], True, hit_muted=muted)
            b.ko(u, v)
            order = []
            self.after.side_effect = lambda b, c: order.append('grant')
            with patch.object(trial_effects, 'verdict', create=True,
                              side_effect=lambda *args: order.append('hit')), \
                    patch('pvp.move_rules.verdict', side_effect=lambda *args: order.append('move')):
                b.verdict(c)
            self.after.assert_called_once_with(b, c)
            self.after.reset_mock()
            self.assertEqual(order, (['hit'] if not muted else []) + ['move', 'grant'])

    def test_no_2089_for_sacrifice_revival_stale_target_bonus_invalid_or_old_rules(self):
        for mode in ('alive', 'sacrifice', 'return', 'revival', 'bonus', 'invalid', 'missed', 'old'):
            b, u, v = pair(version=4 if mode == 'old' else 5)
            c = Cast(u, v, u.skills[37004], True, bonus=mode == 'bonus', invalid=mode == 'invalid',
                     missed=mode == 'missed', bypass=True)
            if mode == 'return':
                b.switch(1, 1)
                b.switch(1, 0)
            if mode == 'sacrifice':
                b.sacrifice(v)
            elif mode != 'alive':
                b.ko(u, v)
            with patch.object(trial_effects, 'verdict', create=True), \
                    patch('pvp.move_rules.verdict', side_effect=lambda *args: setattr(v, 'hp', 1)
                          if mode == 'revival' else None):
                b.verdict(c)
        self.after.assert_not_called()
