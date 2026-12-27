"""Cross-owner skill restrictions and damage factors supplied by trial effects."""
import unittest
from unittest.mock import patch

from pvp import Battle, registry, trial_effects, trial_souls
from pvp.state import Cast


def pair(uid=3586, *, version=5, trial=True):
    b = Battle([dict(uid=uid, panel={'hp': 12000}), 4422],
               [dict(uid=2724 if trial else 3586, panel={'hp': 30000})],
               experimental=trial, seed=1, audit=True, rules_version=version)
    return b, b.front(0), b.front(1)


class OutputModifiers(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))
        self.enterContext(patch.object(trial_effects, 'events', return_value=None, create=True))

    def test_2145_mutes_both_kinds_of_hit_effect_but_keeps_attack_damage_and_actual_use(self):
        b, u, v = pair()
        u.give('技能命中失效', 2)
        old = u.pp.copy()
        with patch.object(b, 'resolve_hit') as hit:
            attack = b.execute(u, 31894, True)
            attr = b.execute(u, 26056, False)
        self.assertTrue(attack.hit_muted and attr.hit_muted)
        self.assertFalse(attack.invalid or attack.missed or attr.invalid or attr.missed)
        self.assertGreater(attack.damage, 0)
        self.assertEqual((u.pp[31894], u.pp[26056]), (old[31894]-1, old[26056]-1))
        hit.assert_not_called()

    def test_1776_suppresses_only_attack_damage_and_hit_without_invalidating_the_skill(self):
        b, u, v = pair()
        u.give('攻击失效', 2)
        b.grant_attack_immunity(v, 1)
        v.status['睡眠'] = v.turn+3
        with patch.object(b, 'resolve_hit') as hit:
            attack = b.execute(u, 31894, True)
            attr = b.execute(u, 26056, False)
        self.assertFalse(attack.invalid or attack.missed or attr.hit_muted)
        self.assertTrue(attack.hit_muted)
        self.assertEqual((attack.raw, attack.damage, v.hp, v.charges['免攻击']), (0, 0, v.maxhp, 1))
        self.assertNotIn('睡眠', v.status)
        hit.assert_called_once_with(attr)
        report = b.ledger.report(b)
        self.assertEqual([e['reason'] for e in report['events'] if e['kind'] == '攻击'], ['攻击失效'])
        self.assertFalse(any(e['residual'] for e in report['net']))

    def test_1776_never_changes_a_miss_or_an_actual_invalid_skill_to_a_hit(self):
        b, u, v = pair(3541)
        u.give('攻击失效', 2)
        v.temp['闪避'] = 1
        with patch.object(trial_effects, 'on_attack', create=True) as receive:
            self.assertTrue(b.execute(u, 31661, True).missed)
            u.charges['技能无效'] = 1
            self.assertTrue(b.execute(u, 31663, True).invalid)
            receive.assert_not_called()
        self.assertFalse(any(e['reason'] == '攻击失效' for e in b.ledger.report(b)['events']))

    def test_2228_exact_integer_percentage_before_resistance_and_cover(self):
        b, u, v = pair()
        u.give('固定百分比输出降低', 2, .8)
        for kind in ('固定', '百分比'):
            self.assertEqual([b.damage(u, v, n, kind) for n in (5, 100, 499)], [1, 20, 99])
            v.resist[kind] = 50
            v.cover = 10
            self.assertEqual(b.damage(u, v, 500, kind), 40)
            trace = b.ledger.report(b)['events'][-1]
            self.assertEqual((trace['adjusted'], trace['cover'], trace['loss']), (50, 10, 40))
        self.assertEqual(b.damage(u, v, 105, '攻击'), 105)
        self.assertEqual(b.damage(u, v, 105, '真实'), 105)

    def test_2348_is_an_independent_outgoing_multiplier_and_drain_uses_actual_loss(self):
        b, u, v = pair()
        u.give('威怯', 3)
        for kind in ('攻击', '固定', '百分比'):
            self.assertEqual(b.damage(u, v, 333, kind), 133)
        self.assertEqual(b.damage(u, v, 333, '真实'), 333)
        u.give('固定百分比输出降低', 2, .6)
        b.set_hp(u, u.maxhp-500, '消耗')
        self.assertEqual(b.drain(u, v, 250), 40)
        self.assertEqual(u.hp, u.maxhp-460)
        v.give('减伤', 1, .5)
        v.shield = 15
        self.assertEqual(b.damage(u, v, 100, '攻击'), 5)
        self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_transformation_to_true_damage_precedes_outgoing_reductions(self):
        b, u, v = pair(3311)
        u.element = '神灵'
        u.give('威怯', 3)
        u.give('固定百分比输出降低', 3, .8)
        self.assertEqual(b.damage(u, v, 100, '百分比'), 100)
        self.assertEqual(b.ledger.report(b)['events'][-1]['kind'], '真实')

    def test_delayed_start_purge_switch_and_old_rules(self):
        for version, trial in ((1, True), (2, True), (3, True), (4, True), (5, False), (5, True)):
            b, u, v = pair(version=version, trial=trial)
            enabled = version == 5 and trial
            for key in ('威怯', '技能命中失效', '攻击失效'):
                u.give(key, 2, later=True)
            u.give('固定百分比输出降低', 2, .6, later=True)
            baseline = b.damage(u, v, 100, '固定')
            self.assertGreater(baseline, 0)
            u.turn += 1
            self.assertEqual(b.damage(u, v, 100, '固定'), 16 if enabled else baseline)
            with patch.object(b, 'resolve_hit'):
                self.assertEqual(b.execute(u, 31894, True).hit_muted, enabled)
                self.assertEqual(b.execute(u, 26056, True).hit_muted, enabled)
            self.assertTrue(b.purge(u))
            self.assertEqual(b.damage(u, v, 100, '固定'), baseline)
            u.give('威怯', 2)
            b.switch(0, 1)
            self.assertFalse(u.value('威怯'))


class HitMultipliers(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))
        self.enterContext(patch.object(trial_effects, 'prepare'))
        self.enterContext(patch.object(trial_effects, 'hit'))
        self.enterContext(patch.object(trial_effects, 'has',
                                       side_effect=lambda sid, eid, **kw: eid in (1481, 2498)))
        self.resolve = self.enterContext(patch.object(trial_effects, 'before_damage', create=True))

    def test_2498_statuses_apply_before_the_loss_up_to_two_independent_doublings(self):
        def apply(game, cast):
            target = cast.target
            self.assertEqual(target.hp, target.maxhp)
            self.assertNotIn('睡眠', target.status)
            self.assertTrue(game.purge(target))
            statuses = ('烧伤', '冻伤') if cast.id == 38420 else ('束缚', '臣服')
            return 2**sum(not game.inflict(cast.user, target, name) for name in statuses)

        self.resolve.side_effect = apply
        for uid, sid in ((4000, 38420), (4933, 38494)):
            for blocked in range(3):
                b, u, v = pair(uid)
                v.status['睡眠'] = v.turn+3
                v.give('先制', 1)
                v.charges['免异常'] = blocked
                c = b.execute(u, sid, True)
                self.resolve.assert_called_once_with(b, c)
                self.resolve.reset_mock()
                self.assertEqual((len(v.status), c.multiplier), (2-blocked, 2**blocked))
                event = next(e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击')
                self.assertEqual(event['formula']['multiplier'], c.multiplier)
                self.assertEqual(c.raw, event['formula']['base'] * 2**blocked)

    def test_2498_reuses_one_result_for_multiple_segments_but_never_multiplies_a_floor(self):
        self.resolve.return_value = 4
        b, u, v = pair(4000)
        u.give('最低伤害', 1, 8000)
        trial_effects.prepare.side_effect = lambda game, c: setattr(c, 'hits', 3)
        c = b.execute(u, 38420, True)
        self.resolve.assert_called_once_with(b, c)
        events = [e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击']
        self.assertEqual([e['formula']['multiplier'] for e in events], [4, 4, 4])
        self.assertEqual(c.raw, 24000)

    def test_1481_accepts_one_or_two_and_does_not_repeat_a_power_or_damage_roll(self):
        states = []
        for factor in (1, 2):
            b, u, v = pair(4649)
            self.resolve.return_value = factor
            u.give('增伤', 1, .25)
            c = b.execute(u, 37388, True)
            self.resolve.assert_called_once_with(b, c)
            self.resolve.reset_mock()
            self.assertEqual(c.multiplier, factor*1.25)
            states.append(b.rng.getstate())
        self.assertEqual(*states)

    def test_no_dispatch_on_unrelated_unregistered_vetoed_bonus_or_legacy_hits(self):
        for uid, sid in ((4000, 38420), (4649, 37388)):
            for version in range(1, 5):
                b, u, v = pair(uid, version=version)
                b.execute(u, sid, True)
            b, u, v = pair(uid)
            b.strike(Cast(u, v, u.skills[sid], True, bonus=True, power=50))
            with patch.object(trial_effects, 'has', return_value=False):
                b.execute(u, sid, True)
            u.give('技能命中失效', 1)
            self.assertTrue(b.execute(u, sid, True).hit_muted)
            b, u, v = pair(uid)
            u.give('必暴', 1)
            v.charges['抵暴'] = 1
            self.assertTrue(b.execute(u, sid, True).invalid)
        b, u, v = pair(3541)
        b.execute(u, 31663, True)
        self.resolve.assert_not_called()

    def test_argument_contract_never_promotes_invalid_values(self):
        for uid, sid, eid, factor in ((4649, 37388, 1481, 4), (4000, 38420, 2498, 3),
                                      (4933, 38494, 2498, True), (4000, 38420, 2498, 4.0)):
            b, u, v = pair(uid)
            self.resolve.return_value = factor
            with self.assertRaisesRegex(ValueError, str(eid)):
                b.execute(u, sid, True)


class OpposingPurge(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))
        self.enterContext(patch.object(trial_effects, 'events', return_value=None, create=True))
        self.notify = self.enterContext(patch.object(trial_effects, 'on_opponent_purge', create=True))

    def test_2355_receives_all_removed_effects_once_after_the_owners_existing_response(self):
        for uid in (3739, 4861):
            b, u, v = pair(uid)
            v.give('消回合反制', 1, 1234)
            v.give('先制', 2, 2, later=True)
            v.give('不可清', 2, removable=False)
            with patch.object(trial_effects, 'on_purge') as own:
                self.notify.side_effect = lambda *args: self.assertTrue(own.called)
                self.assertTrue(b.purge(v))
                own.assert_called_once_with(b, v, u, {'消回合反制': 1234})
                self.notify.assert_called_once_with(b, u, v, {'消回合反制': 1234, '先制': 2})
                self.assertTrue(v.value('不可清'))
                self.assertFalse(b.purge(v))
                self.notify.assert_called_once()
                self.notify.reset_mock()

    def test_delayed_only_still_counts_and_fresh_effect_survives(self):
        b, u, v = pair(3739)
        v.give('先制', 1, 2, later=True)
        self.notify.side_effect = lambda *args: v.give('先制', 1, 3)
        self.assertTrue(b.purge(v))
        self.notify.assert_called_once_with(b, u, v, {'先制': 2})
        self.assertEqual(v.value('先制'), 3)

    def test_reentry_guard_is_local_to_one_chain(self):
        b, u, v = pair(3739)

        def react(*args):
            v.give('新回合效果', 1)
            self.assertTrue(b.purge(v))

        self.notify.side_effect = react
        for _ in range(2):
            v.give('先制', 1)
            b.purge(v)
        self.assertEqual(self.notify.call_count, 2)
        self.assertNotIn('消回合监听中', u.temp)

    def test_blocked_legacy_inactive_and_dead_units_receive_no_notification(self):
        for version in range(1, 5):
            b, u, v = pair(3739, version=version)
            v.give('先制', 1)
            b.purge(v)
        b, u, v = pair()
        v.give('先制', 1)
        b.purge(v)
        b, u, v = pair(3739)
        v.give('锁回合', 1)
        self.assertFalse(b.purge(v))
        spare = b.teams[0][1]
        spare.give('先制', 1)
        b.purge(spare)
        u.hp = 0
        v.effects.clear()
        v.give('先制', 1)
        b.purge(v)
        self.notify.assert_not_called()

    def test_prior_reaction_cannot_pass_the_notification_to_a_new_entrant_or_same_reentry(self):
        for same in (True, False):
            b = Battle([3739, 4861], [2724], experimental=True)
            v = b.front(1)
            v.give('先制', 1)

            def change(*args):
                b.switch(0, 1)
                if same:
                    b.switch(0, 0)

            with patch.object(registry, 'on_purge', side_effect=change):
                self.assertTrue(b.purge(v))
        self.notify.assert_not_called()


class UseAndGuard(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))
        self.enterContext(patch.multiple(trial_effects, create=True, on_use=None, on_opponent_use=None))
        self.enterContext(patch.object(trial_effects, 'prepare'))
        self.enterContext(patch.object(trial_effects, 'hit'))
        self.guard = self.enterContext(patch.object(trial_effects, 'spend_status_guard', create=True))
        self.events = self.enterContext(patch.object(trial_effects, 'events', create=True, return_value=None))

    def test_2077_actual_use_after_pp_precedes_opposing_reactions_and_accuracy(self):
        order = []

        def acting(game, c):
            self.assertEqual(c.user.pp[c.id], old-1)
            self.assertFalse(c.invalid or c.missed)
            order.append('用招')

        def watch(game, owner, phase, *payload):
            if phase == 'opponent_use':
                order.append('对手监听')

        trial_effects.on_use = acting
        trial_effects.on_opponent_use = lambda *args: order.append('对手反应')
        self.events.side_effect = watch
        for sid, mode in ((31661, '未中'), (31663, '无效'), (29016, '属性')):
            b, u, v = pair(3541)
            old = u.pp[sid]
            if mode == '未中':
                v.temp['闪避'] = 1
            if mode == '无效':
                u.charges['技能无效'] = 1
            c = b.execute(u, sid, True)
            self.assertEqual((c.missed, c.invalid), (mode == '未中', mode == '无效'))
            self.assertEqual(order, ['用招', '对手反应', '对手监听'])
            order.clear()

    def test_2077_works_against_standard_targets_and_stops_after_a_reaction_ko(self):
        for foe in (2724, 4422):
            b = Battle([4554], [foe], experimental=True, audit=True)
            u, v = b.front(0), b.front(1)
            b.set_hp(v, 1, '消耗')
            trial_effects.on_use = lambda game, c: game.drain(c.user, c.target, 280, '固定')
            trial_effects.on_opponent_use = lambda *args: self.fail('defeated defender reacted')
            c = b.execute(u, 28441, True)
            self.assertTrue(c.invalid)
            self.assertEqual((v.hp, c.damage, u.uses[28441]), (0, 0, 1))
            trial_effects.hit.assert_not_called()
            self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_2077_excludes_unavailable_supplementary_old_and_standard_uses(self):
        trial_effects.on_use = lambda *args: self.fail('unexpected use')
        for version in range(1, 5):
            b, u, v = pair(4554, version=version)
            b.execute(u, 28441, True)
        b, u, v = pair()
        b.execute(u, 31894, True)
        b, u, v = pair(4554)
        u.pp[28441] = 0
        self.assertIsNone(b.execute(u, 28441, True))
        u.give('停动', 1)
        self.assertIsNone(b.execute(u, 28442, True))
        registry.opponent_use(b, Cast(u, v, u.skills[28442], True, bonus=True))
        b.switch(0, 1)

    def test_2059_exact_charge_and_one_immunity_event_per_block(self):
        def defend(game, owner, source, status):
            self.assertIs(owner, u)
            self.assertIs(source, v)
            self.assertTrue(owner.spend('免异常吸取'))
            game.drain(owner, source, 200, '固定')
            return True

        b, u, v = pair(4554)
        b.set_hp(u, u.maxhp-1000, '消耗')
        u.charges['免异常吸取'] = 2
        self.guard.side_effect = defend
        self.events.reset_mock()
        for expected in (1, 0):
            self.assertFalse(b.inflict(v, u, '烧伤'))
            self.assertEqual(u.charges['免异常吸取'], expected)
        self.assertTrue(b.inflict(v, u, '烧伤'))
        self.assertEqual((self.guard.call_count, u.hp, v.hp), (2, u.maxhp-600, v.maxhp-400))
        self.assertEqual([call.args[2:] for call in self.events.call_args_list
                          if call.args[2] == 'status_immunity'], [('status_immunity', '烧伤')]*2)
        self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_2059_does_not_pay_when_an_earlier_check_or_expiry_already_stops_the_status(self):
        b, u, v = pair(4554)
        u.charges['免异常吸取'] = 2
        self.assertFalse(b.inflict(v, u, '麻痹', chance=0))
        for key in ('弹控', '免异常', '免控制类异常'):
            u.give(key, 1)
            self.assertFalse(b.inflict(v, u, '麻痹'))
            del u.effects[key]
        u.charges['免异常'] = 1
        b.party[0]['免异常次数'] = 1
        for _ in range(2):
            self.assertFalse(b.inflict(v, u, '麻痹'))
        with patch('pvp.passives.status_resistance', return_value=100):
            self.assertFalse(b.inflict(v, u, '麻痹'))
        self.assertTrue(b.inflict(u, u, '烧伤', 3))
        self.assertFalse(b.inflict(v, u, '烧伤'))
        self.guard.assert_not_called()
        self.assertEqual(u.charges['免异常吸取'], 2)
        self.guard.return_value = False
        self.assertTrue(b.inflict(v, u, '烧伤', 4))
        self.guard.assert_called_once_with(b, u, v, '烧伤')

    def test_2059_reflection_can_protect_the_original_user_but_never_spends_both_charges(self):
        b, u, v = pair(4554)
        u.charges['免异常吸取'] = v.charges['免异常吸取'] = 1
        v.give('弹控', 1)
        self.guard.side_effect = lambda game, owner, *args: owner.spend('免异常吸取')
        self.assertFalse(b.inflict(u, v, '烧伤'))
        self.guard.assert_called_once_with(b, u, v, '烧伤')
        self.assertEqual((u.charges['免异常吸取'], v.charges['免异常吸取']), (0, 1))
        self.assertFalse(u.status or v.status)

    def test_2059_requires_the_current_live_pair_in_rule_five(self):
        for version in range(1, 6):
            b, u, v = pair(4554, version=version)
            u.charges['免异常吸取'] = 1
            if version == 5:
                u, v = v, b.teams[0][1]
                u.charges['免异常吸取'] = 1
            b.inflict(v, u, '烧伤')
        b, u, v = pair()
        u.charges['免异常吸取'] = 1
        b.inflict(v, u, '烧伤')
        self.guard.assert_not_called()

    def test_2059_absent_handler_never_blocks_and_response_is_boolean(self):
        b, u, v = pair(4554)
        u.charges['免异常吸取'] = 1
        with patch.object(trial_effects, 'spend_status_guard', None):
            self.assertTrue(b.inflict(v, u, '烧伤'))
        self.guard.return_value = 200
        with self.assertRaisesRegex(ValueError, '2059'):
            b.inflict(v, u, '冻伤')


class Annihilation(unittest.TestCase):
    def test_236_stops_the_selected_skill_before_pp_uses_streaks_and_other_charges(self):
        b, u, v = pair()
        u.give('湮灭', 1, removable=False)
        u.charges['技能无效'] = 1
        b.party[u.side]['下招必先必中'] = True
        before = u.pp.copy(), u.uses.copy(), u.streak, u.last_move, b.rng.getstate()
        self.assertIn(31894, b.actions(u.side))
        self.assertIsNone(b.execute(u, 31894, True))
        self.assertEqual((u.pp, u.uses, u.streak, u.last_move, b.rng.getstate()), before)
        self.assertEqual(u.charges['技能无效'], 1)
        self.assertTrue(b.party[u.side]['下招必先必中'])
        self.assertFalse(any(e['reason'] == '出招' for e in b.ledger.report(b)['pp']))

    def test_236_stops_all_recovery_but_not_direct_setting_pp_or_a_later_turn(self):
        b, u, v = pair()
        b.set_hp(u, 1000, '消耗')
        u.give('湮灭', 1, removable=False)
        self.assertFalse(b.purge(u))
        for flag in (True, False):
            self.assertEqual(b.heal(u, 300, skill=flag), 0)
            self.assertEqual(b.ledger.report(b)['events'][-1]['reason'], '湮灭')
        self.assertEqual(b.drain(u, v, 100, '固定'), 100)
        self.assertEqual(u.hp, 1000)
        b.set_hp(u, 1200, '重置')
        b.pp(u, -1)
        self.assertEqual(b.pp(u, 1), len(u.pp))
        u.turn += 1
        self.assertEqual(b.heal(u, 300, skill=False), 300)
        self.assertEqual(u.hp, 1500)
        self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_236_never_transfers_on_switch_or_forced_replacement(self):
        for forced in (False, True):
            b, u, v = pair()
            u.give('湮灭', 1, removable=False)
            if forced:
                b.ko(v, u)
            b.switch(0, 1, replacement=forced)
            entrant = b.front(0)
            b.set_hp(entrant, 1, '消耗')
            self.assertFalse(entrant.value('湮灭'))
            self.assertEqual(b.heal(entrant, 30, skill=False), 30)
            self.assertFalse(u.value('湮灭'))

    def test_236_does_not_override_longer_independent_effects_or_modify_other_modes(self):
        for version in range(1, 6):
            b, u, v = pair(version=version, trial=version < 5)
            u.give('湮灭', 1, removable=False)
            b.set_hp(u, 100, '消耗')
            self.assertEqual(b.heal(u, 20, skill=False), 20)
            self.assertIsNotNone(b.execute(u, 31894, True))
        b, u, v = pair()
        u.give('停动', 2)
        u.give('受疗降低', 2, 50)
        u.give('湮灭', 1, removable=False)
        b.set_hp(u, 100, '消耗')
        u.turn += 1
        self.assertIsNone(b.execute(u, 31894, True))
        self.assertEqual(b.heal(u, 20), 10)
