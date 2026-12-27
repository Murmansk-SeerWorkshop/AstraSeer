"""Cross-owner skill restrictions and damage factors supplied by trial effects."""
import unittest
from unittest.mock import patch

from pvp import Battle, attack_rules, registry, trial_effects, trial_souls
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


class StarConditions(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))
        self.enterContext(patch.object(trial_effects, 'events', return_value=None, create=True))

    def test_268_is_an_independent_attack_only_output_penalty_including_a_standard_user(self):
        for owner in (3586, 4586):
            b, u, v = pair(owner)
            u.give('星芳之缠', 3, removable=False)
            self.assertEqual(b.damage(u, v, 333, '攻击'), 166)
            for kind in ('固定', '百分比', '真实'):
                self.assertEqual(b.damage(u, v, 333, kind), 333)
            if u.trial_only:
                self.assertEqual(b.element_damage(u, v, 100, '次元龙'), 25)
            u.give('威怯', 1)
            u.give('攻击伤害减少', 1, 10)
            v.give('减伤', 1, .5)
            self.assertEqual(b.damage(u, v, 333, '攻击'), 28)
            self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_269_invalidates_attribute_skills_only_after_actual_pp_and_use(self):
        for owner, attr, attack in ((3586, 26056, 31894), (3541, 29016, 31663)):
            b, u, v = pair(owner)
            u.give('星海之浸', 3, removable=False)
            start = u.pp[attr]
            with patch.object(b, 'resolve_hit') as hit:
                c = b.execute(u, attr, True)
                self.assertTrue(c.invalid)
                self.assertFalse(c.missed)
                self.assertEqual((u.pp[attr], u.uses[attr]), (start-1, 1))
                hit.assert_not_called()
                c = b.execute(u, attack, False)
                self.assertFalse(c.invalid)
                self.assertGreater(c.damage, 0)
                hit.assert_called_once_with(c)

    def test_270_blocks_skill_and_non_skill_recovery_but_not_a_direct_assignment(self):
        b, u, v = pair()
        b.set_hp(u, 100, '消耗')
        u.give('星火之灼', 3, removable=False)
        for skill in (False, True):
            self.assertEqual(b.heal(u, 300, skill=skill), 0)
            self.assertEqual(b.ledger.report(b)['events'][-1]['reason'], '星火之灼')
            self.assertEqual(b.drain(u, v, 200, '固定', skill=skill), 200)
            self.assertEqual(u.hp, 100)
        b.set_hp(u, 700, '重置')
        self.assertEqual(u.hp, 700)
        self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_star_effects_expire_independently_and_never_affect_old_or_standard_modes(self):
        for version, trial in ((1, True), (2, True), (3, True), (4, True), (5, False), (5, True)):
            b, u, v = pair(version=version, trial=trial)
            for key in ('星芳之缠', '星海之浸', '星火之灼'):
                u.give(key, 1, later=True, removable=False)
            self.assertFalse(b.purge(u))
            b.set_hp(u, 100, '消耗')
            baseline = b.damage(u, v, 100, '攻击')
            for offset in range(3):
                active = version == 5 and trial and offset == 1
                with patch.object(b, 'resolve_hit'):
                    self.assertEqual(b.execute(u, 26056, True).invalid, active)
                self.assertEqual(b.damage(u, v, 100, '攻击'), 50 if active else baseline)
                self.assertEqual(b.heal(u, 10, skill=False), 0 if active else 10)
                u.turn += 1
            u.give('星海之浸', 3, removable=False)
            b.switch(0, 1)
            self.assertFalse(u.value('星海之浸') or b.front(0).value('星海之浸'))


class EquippedChants(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_effects, 'events', return_value=None, create=True))
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))
        self.finish = self.enterContext(patch.object(trial_effects, 'finish', create=True))
        self.purged = self.enterContext(patch.object(trial_effects, 'on_purge', create=True))

    def test_2373_after_the_soul_at_battle_end_before_turn_end(self):
        b = Battle([4853], [3056], experimental=True)
        u, v = b.front(0), b.front(1)
        order = []
        self.finish.side_effect = lambda *args: order.append('skill')
        with patch.object(trial_souls, 'finish', side_effect=lambda *args: order.append('soul'), create=True), \
                patch.object(trial_effects, 'turn_end', side_effect=lambda *args: order.append('turn_end')):
            b.end_phase()
        self.assertEqual(order, ['soul', 'skill', 'turn_end'])
        self.finish.assert_called_once_with(b, u, v)

    def test_2373_skips_interrupted_dead_benched_and_legacy_cases(self):
        for case in ('interrupted', 'dead', 'switch', 'old'):
            b = Battle([4853, 3586], [3056], experimental=True, rules_version=4 if case == 'old' else 5)
            if case == 'dead':
                b.front(0).hp = 0
            if case == 'switch':
                b.switch(0, 1)
            b.end_phase(interrupted=case == 'interrupted')
        self.finish.assert_not_called()

    def test_2375_one_notification_for_active_removals_even_without_a_1400_marker(self):
        b, u, v = pair(4853)
        u.give('先制', 1, 2)
        u.give('增伤', 1, .5)
        u.give('延时', 1, 1, later=True)
        u.give('不可消', 1, removable=False)
        self.assertTrue(b.purge(u))
        self.purged.assert_called_once_with(b, u, v, {'先制': 2, '增伤': .5})
        self.assertFalse(b.purge(u))
        self.purged.assert_called_once()

    def test_2375_does_not_fire_on_a_delayed_only_purge_a_blocked_purge_or_a_stale_owner(self):
        for case in ('delayed', 'locked', 'old', 'dead', 'other'):
            b, u, v = pair(3541 if case == 'other' else 4853, version=4 if case == 'old' else 5)
            u.give('先制', 1, 2, later=case == 'delayed')
            if case == 'locked':
                u.give('锁回合', 1)
            if case == 'dead':
                u.hp = 0
            b.purge(u)
        self.purged.assert_not_called()


class TimedTeamSeal(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))
        self.enterContext(patch.object(trial_effects, 'events', return_value=None, create=True))

    def test_2012_and_2013_only_seal_the_marked_turn_and_type_for_the_entire_side(self):
        for key, attack in (('攻击失效回合', True), ('属性失效回合', False)):
            b = Battle([3586, 3056], [dict(uid=2724, panel={'hp': 30000})], experimental=True)
            b.party[0][key] = b.turn+1
            with patch.object(b, 'resolve_hit'):
                u = b.front(0)
                self.assertFalse(b.execute(u, 31894 if attack else 26056, True).invalid)
                b.turn += 1
                b.start()
                for slot, atk, attr in ((0, 31894, 26056), (1, 19366, 24779)):
                    if slot:
                        b.switch(0, slot)
                    u = b.front(0)
                    move = atk if attack else attr
                    old = u.pp[move]
                    for _ in range(2):
                        c = b.execute(u, move, True)
                        self.assertTrue(c.invalid)
                        self.assertFalse(c.missed)
                    self.assertEqual(u.pp[move], old-2)
                    self.assertFalse(b.execute(u, attr if attack else atk, False).invalid)
                b.turn += 1
                b.start()
                self.assertNotIn(key, b.party[0])
                self.assertFalse(b.execute(u, move, True).invalid)

    def test_the_mark_can_expire_without_an_attempt_and_never_replaces_a_one_use_seal(self):
        for trial, version in ((True, 5), (False, 5), (True, 4)):
            b, u, _ = pair(trial=trial, version=version)
            b.party[0].update(攻击失效回合=b.turn, 属性失效回合=b.turn, 下一属性无效=True)
            with patch.object(b, 'resolve_hit'):
                self.assertEqual(b.execute(u, 31894, True).invalid, trial and version == 5)
                b.turn += 1
                b.start()
                self.assertTrue(b.execute(u, 26056, True).invalid)
                self.assertFalse(b.execute(u, 26056, True).invalid)


class DamagePercentages(unittest.TestCase):
    def test_1810_adds_to_existing_fixed_and_percentage_reduction_before_caps_and_cover(self):
        for version in (4, 5):
            b, u, v = pair(version=version)
            with patch.object(trial_souls, 'get_hook', return_value=None, create=True), \
                    patch.object(trial_effects, 'events', return_value=None, create=True):
                v.give('固定百分比承伤降低', 1, 60, removable=False)
                v.give('减粉', 1, .2)
                v.give('粉伤上限', 1, 500)
                for kind in ('固定', '百分比'):
                    v.cover = 65
                    self.assertEqual(b.damage(u, v, 1000, kind), 135 if version == 5 else 435)
                self.assertEqual(b.damage(u, v, 1000, '真实'), 1000)
                self.assertEqual(b.damage(u, v, 1000, '攻击'), 1000)
                v.give('减粉', 1, .5)
                self.assertEqual(b.damage(u, v, 1000, '固定'), 0 if version == 5 else 500)
                v.turn += 1
                self.assertEqual(b.damage(u, v, 1000, '固定'), 1000)


class TrialFormulas(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))
        self.enterContext(patch.object(trial_effects, 'events', return_value=None, create=True))
        self.enterContext(patch.object(trial_effects, 'has', side_effect=lambda mid, eid, **kw: eid == 2327))

    def test_220_sets_the_type_minimum_after_type_selection_and_before_an_opponents_cap(self):
        for target, base in ((3056, .5), (4946, 4)):
            b = Battle([4515], [target], experimental=True)
            u, v = b.front(0), b.front(1)
            for form, until, minimum in ((1, 0, 1), (1, b.turn, 2), (0, b.turn, 0), (2, 0, 0)):
                u.memory['霍光形态'], u.memory['北冥狂刃截止'] = form, until
                u.charges['择系'] = 1
                u.marks['择系'] = '神秘'
                c = Cast(u, v, u.skills[36656], True)
                attack_rules.power_and_type(b, c)
                self.assertEqual(c.factor, max(base, minimum))
                self.assertFalse(u.charges['择系'])
        b = Battle([4515], [3586], experimental=True)
        u, v = b.front(0), b.front(1)
        u.memory['霍光形态'] = u.memory['北冥狂刃截止'] = 1
        c = Cast(u, v, u.skills[36656], True)
        with patch('pvp.warriors.TYPE_CAP', 1.5):
            attack_rules.power_and_type(b, c)
        self.assertEqual(c.factor, 1.5)

    def test_220_rejects_a_wrong_soul_an_expired_stay_and_an_extra_action(self):
        for why in ('old', 'wrong', 'stale', 'bonus'):
            b = Battle([4515, 4422], [3056], experimental=True, rules_version=4 if why == 'old' else 5)
            u, v = b.front(0), b.front(1)
            u.memory['霍光形态'] = u.memory['北冥狂刃截止'] = 1
            c = Cast(u, v, u.skills[36656], True, bonus=why == 'bonus')
            if why == 'wrong':
                u.soul_eid = 0
            if why == 'stale':
                b.switch(0, 1)
                b.switch(0, 0)
            attack_rules.power_and_type(b, c)
            self.assertEqual(c.factor, .5)

    def test_2327_requires_a_matching_hit_enabled_trial_row_and_only_ignores_positive_defense(self):
        b, u, v = pair(4808)
        base = v.base['def']
        for sid, version, muted, bonus, active in ((38055, 5, False, False, True), (38055, 4, False, False, False),
                                                   (38055, 5, True, False, False), (38055, 5, False, True, False),
                                                   (38054, 5, False, False, False)):
            c = Cast(u, v, u.skills[sid], True, hit_muted=muted, bonus=bonus)
            for level in (-2, 2):
                v.stages['def'] = level
                _, defense = attack_rules.stats(c, 'atk', 'def', rules_version=version)
                self.assertEqual(defense, base if active and level > 0 else v.stat('def'))
                self.assertEqual(v.stages['def'], level)
