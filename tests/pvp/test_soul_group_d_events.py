"""Group dispatch, live forms and proposed event boundaries for rule 5."""
import unittest
from unittest.mock import patch

from pvp import Battle, soul_group_d as group, trial_souls
from pvp.ledger import Ledger
from pvp.state import Cast
from pvp.terms import references


def duel(uid, *, soul=None, ally=(), enemy=(2724,), version=5, moves=None, audit=True):
    b = Battle([dict(uid=uid, soul=soul, panel={'hp': 1000}, moves=moves), *ally], list(enemy),
               experimental=True, rules_version=version, audit=audit)
    return b, b.front(0), b.front(1)


def call(b, u, phase, *args):
    hook = trial_souls.get_hook(b, u, phase, allow_dead=phase in ('leave', 'survive_damage'))
    return hook(b, u, b.enemy(u), *args) if hook else None


def next_turn(b):
    b.turn += 1
    b.start()


class FloatingWeb(unittest.TestCase):
    def test_borrowed_instant_kill_respects_explicit_instant_kill_immunity(self):
        b, u, v = duel(4872, enemy=(dict(uid=4995, traits=['瞬杀']),))
        self.assertTrue(b.immune(v, '秒杀'))
        with patch.object(b, 'chance', return_value=True):
            group.used(b, Cast(u, v, u.skills[29270], True))
            self.assertEqual(v.hp, v.maxhp)
            # A new turn with positive boosts does not renew 2144's protection.
            b.change(v, 1, ('def',))
            next_turn(b)
            self.assertFalse(b.immune(v, '秒杀'))
            group.used(b, Cast(u, v, u.skills[29270], True))
            self.assertEqual(v.hp, 0)

    def test_copied_instant_kill_on_real_attribute_cast_is_one_trial_roll(self):
        for version in range(1, 6):
            b, u, v = duel(4872, version=version, enemy=(dict(uid=2724, traits=['瞬杀']), 3432, 4950))
            original = b.chance
            with patch.object(b, 'chance', side_effect=lambda p, **kw: p == .99 or original(p, **kw)) as roll:
                c = b.execute(u, 29270, True)
            self.assertFalse(c.move.attack)
            self.assertEqual(sum(a.args == (.99,) for a in roll.call_args_list), int(version == 5))
            self.assertEqual(v.hp == 0, version == 5)
            self.assertFalse(u.traits)
            if version == 5:
                b.resolve_ko()
                self.assertEqual(b.pending, (1,))
                b.step('wait', 'switch:1')
                self.assertEqual(b.front(1).uid, 3432)
                self.assertTrue(b.front(1).hp)

    def test_extra_kill_follows_live_opponent_and_skips_invalid_missed_and_bonus(self):
        b, u, v = duel(4872, enemy=(2724, dict(uid=3432, traits=['瞬杀'])))
        old = Cast(u, v, u.skills[29270], True)
        group.used(b, old)
        self.assertTrue(v.hp)
        b.switch(1, 1)
        v = b.front(1)
        with patch.object(b, 'chance', return_value=False) as roll:
            group.used(b, old)
            for flag in ('invalid', 'missed', 'bonus'):
                group.used(b, Cast(u, v, u.skills[29270], True, **{flag: True}))
            roll.assert_not_called()
            group.used(b, Cast(u, v, u.skills[38274], True, hits=3))
            roll.assert_called_once_with(.99)
            u.charges.pop('百天浮世络')
            group.used(b, Cast(u, v, u.skills[29270], True))
            roll.assert_called_once_with(.99)
        self.assertTrue(v.hp)

    def test_copied_survival_traits_use_max_level_without_mutating_traits(self):
        for trait, hp, expected in (('顽强', 0, 2), ('回神', 125, 1000), ('回神', 126, 126)):
            b, u, v = duel(4872, enemy=(dict(uid=2724, traits={trait: 0}),))
            u.hp = hp
            b.ledger = Ledger(b)
            with patch.object(b, 'chance', return_value=True) as roll:
                call(b, u, 'survive_damage', '固定', 1000-hp)
            self.assertEqual(u.hp, expected)
            self.assertEqual(roll.call_count, int(hp != expected))
            self.assertFalse(u.traits)
            self.assertEqual(v.traits, {trait: 0})
            self.assertFalse(any(row['residual'] for row in b.ledger.report(b)['net']))

    def test_verified_equipment_modifies_the_web_clock_and_exit_form(self):
        for ids, duration, loss, form in (
                ([29267], 4, 0, '拒赦怒威态'), ([29268], 4, 600, '怀生菩怜态'),
                ([29267, 29268], 5, 539, '怀生菩怜态'), ([29268, 29267], 5, 540, '拒赦怒威态')):
            moves = (ids + [38273, 29269, 29270])[:4]
            b, u, v = duel(4872, moves=moves)
            self.assertEqual(u.charges['百天浮世络'], duration)
            b.damage(v, u, loss, '真实')
            for _ in range(duration):
                self.assertTrue(u.value('弹控'))
                self.assertFalse(u.charges[form])
                b.finish_conditions(with_hooks=True)
                next_turn(b)
            self.assertTrue(u.charges[form])
            self.assertFalse(u.value('弹控'))
        with patch.dict(references()['skills'], {'29267': [[2415, [1]]]}):
            _, u, _ = duel(4872, moves=[29267, 38273, 29269, 29270])
            self.assertEqual(u.charges['百天浮世络'], 3)


class Leibuti(unittest.TestCase):
    def test_extra_bonus_is_pure_timed_and_slot_local(self):
        for soul, value, result in ((2089, 4, None), (2089, 5, .25), (2105, 4, .25)):
            b, u, v = duel(4902, soul=soul, ally=(3432,))
            u.limit_hp(200*value)
            u.hp = 100*value
            b.finish_conditions(with_hooks=True)
            self.assertIsNone(call(b, u, 'extra_damage_bonus', '固定'))
            next_turn(b)
            before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
            for kind in ('固定', '百分比'):
                self.assertEqual(call(b, u, 'extra_damage_bonus', kind), result)
            for kind in ('攻击', '真实'):
                self.assertIsNone(call(b, u, 'extra_damage_bonus', kind))
            self.assertEqual(before, (b.snapshot(), b.rng.getstate(), b.ledger.report(b)))
            b.switch(0, 1)
            self.assertIsNone(call(b, u, 'extra_damage_bonus', '固定'))
            b.switch(0, 0)
            self.assertIsNone(call(b, u, 'extra_damage_bonus', '固定'))


class SpiritVessel(unittest.TestCase):
    def test_sp_start_snapshot_uses_next_turn_configured_slots(self):
        b, u, v = duel(13311, ally=(3432,))
        self.assertEqual(b.party[0]['神魂之器'], 15)
        b.pp(u, -99)
        self.assertFalse(any(call(b, u, 'free_pp', mid) for mid in u.skills))
        self.assertEqual(call(b, u, 'before_hp_loss', '固定', 999, None), None)
        self.assertEqual(call(b, u, 'before_hp_loss', '固定', 1000, None), 0)
        self.assertEqual((u.element, b.party[0]['神魂之器']), ('神灵', 7))
        self.assertTrue(all(call(b, u, 'immune', k) for k in ('弱化', '异常', '百分比')))
        self.assertFalse(call(b, u, 'immune', '固定'))
        for slots in (4, 3):
            next_turn(b)
            self.assertEqual([mid for mid in u.pp if call(b, u, 'free_pp', mid)], list(u.pp)[:slots])
            self.assertFalse(call(b, u, 'free_pp', -1))
        self.assertTrue(b.override_element(u, '龙'))
        self.assertFalse(call(b, u, 'immune', '百分比'))
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual((u.element, b.party[0]['神魂之器']), ('远古圣灵', 7))
        self.assertFalse(b.immune(u, '异常'))
        self.assertFalse(any(call(b, u, 'free_pp', mid) for mid in u.skills))

    def test_four_records_are_removed_backwards_only_once_per_entry(self):
        b, u, v = duel(13311, ally=(3432,))
        for expected in (7, 3, 1, 0):
            b.set_hp(u, u.maxhp, '重置')
            self.assertEqual(call(b, u, 'before_hp_loss', '攻击', u.hp, None), 0)
            self.assertEqual(b.party[0]['神魂之器'], expected)
            self.assertIsNone(call(b, u, 'before_hp_loss', '攻击', u.hp, None))
            self.assertEqual(call(b, u, 'immune', '弱化'), bool(expected & 2))
            self.assertEqual(call(b, u, 'immune', '异常'), bool(expected & 1))
            self.assertEqual(call(b, u, 'immune', '百分比'), bool(expected & 4))
            b.switch(0, 1)
            b.switch(0, 0)
        self.assertEqual(b.party[0]['神魂之器'], 0)

    def test_immunity_cost_after_removal_is_capped_and_true_does_not_loop(self):
        b, u, v = duel(13311)
        call(b, u, 'damage_immunity', '攻击', 200)
        self.assertEqual(u.hp, 1000)
        call(b, u, 'before_hp_loss', '攻击', 1000, None)
        self.assertEqual(u.hp, 1000)
        call(b, u, 'damage_immunity', '百分比', 203)
        self.assertEqual(u.hp, 950)
        call(b, u, 'damage_immunity', '攻击', 5000)
        self.assertEqual(u.hp, 700)
        self.assertIsNone(call(b, u, 'before_hp_loss', '真实', 700, None))
        b.party[0]['神魂之器'] = 3  # Two removed records, each at 25%.
        call(b, u, 'damage_immunity', '固定', 203)
        self.assertEqual(u.hp, 599)
        self.assertFalse(any(row['residual'] for row in b.ledger.report(b)['net']))

    def test_outgoing_lethal_response_requires_real_loss_and_a_current_target(self):
        b, u, v = duel(13311, enemy=(2724, 3432))
        c = Cast(u, v, u.skills[38624], True, hits=3)
        call(b, u, 'dealt_damage', '攻击', 10, c)
        self.assertFalse(u.charges['免攻'])
        v.hp = 0
        call(b, u, 'dealt_damage', '攻击', 0, c)
        self.assertFalse(u.charges['免攻'])
        call(b, u, 'dealt_damage', '攻击', 10, c)
        self.assertTrue(u.spend('免攻'))
        call(b, u, 'dealt_damage', '百分比', 10, None)
        self.assertTrue(u.spend('免攻'))
        b.switch(1, 1)
        group.dealt_damage(b, u, v, '固定', 10, None)
        self.assertFalse(u.charges['免攻'])

    def test_a_credited_lethal_hit_is_not_replayed_after_an_immediate_revival(self):
        b, u, v = duel(13311)
        c = Cast(u, v, u.skills[38624], True)
        group.prepare(b, c)
        c.damage, v.hp = v.hp, 0
        call(b, u, 'dealt_damage', '攻击', c.damage, c)
        self.assertTrue(u.spend('免攻'))
        v.hp = v.maxhp
        group.after_attack(b, c)
        self.assertFalse(u.charges['免攻'])

    def test_ended_battle_and_foreign_bench_owner_cannot_open_or_transform(self):
        b, u, v = duel(13311)
        b.party[0].clear()
        other = Battle([3432, 13311], [2724], experimental=True, rules_version=5)
        foreign = other.teams[0][1]
        group.initialize(b, foreign, v)
        self.assertNotIn('神魂之器', b.party[0])
        b.party[0]['神魂之器'] = 15
        b.done = True
        self.assertIsNone(group.before_hp_loss(b, u, v, '固定', 1000, None))
        self.assertEqual((u.element, b.party[0]['神魂之器']), ('远古圣灵', 15))

    def test_old_versions_and_stale_entries_do_not_dispatch(self):
        for version in range(1, 5):
            b, u, v = duel(13311, version=version)
            before = b.snapshot(), b.rng.getstate()
            group.initialize(b, u, v)
            self.assertIsNone(group.before_hp_loss(b, u, v, '攻击', u.hp, None))
            self.assertEqual(before, (b.snapshot(), b.rng.getstate()))
            self.assertNotIn('神魂之器', b.party[0])
        b, u, v = duel(13311, enemy=(2724, 3432))
        c = Cast(v, u, v.skills[17226], True)
        b.switch(1, 1)
        b.switch(1, 0)
        self.assertIsNone(group.before_hp_loss(b, u, v, '攻击', u.hp, c))
        self.assertEqual(b.party[0]['神魂之器'], 15)


class ElementAndReplacement(unittest.TestCase):
    def test_black_hole_loses_immunity_on_first_positive_element_loss_only(self):
        b, u, v = duel(4717, ally=(dict(uid=3311, panel={'hp': 1200}), 3432))
        self.assertTrue(u.value('免攻'))
        for kind, loss in (('固定', 10), ('百分比', 10), ('真实', 10), ('属性', 0)):
            group.survive_damage(b, u, v, kind, loss)
            self.assertTrue(u.value('免攻'))
        group.survive_damage(b, u, v, '属性', 1)
        self.assertFalse(u.value('免攻'))
        self.assertEqual(u.memory['黑洞消退'], 1)
        after = b.snapshot(), len(b.log)
        group.survive_damage(b, u, v, '攻击', 30)
        self.assertEqual((b.snapshot(), len(b.log)), after)
        previous = u.maxhp
        next_turn(b)
        self.assertEqual(u.maxhp, previous*90//100)

    def test_awakened_element_recovery_does_not_repeat_normal_attack_recovery(self):
        b, u, v = duel(4765)
        b.set_hp(u, 500, '测试')
        group.dealt_damage(b, u, v, '属性', 80, None)
        self.assertEqual(u.hp, 500)
        u.give('觉醒', 1, removable=False)
        for kind in ('攻击', '真实', '固定', '百分比'):
            group.dealt_damage(b, u, v, kind, 80, None)
        self.assertEqual(u.hp, 500)
        group.dealt_damage(b, u, v, '属性', 80, None)
        self.assertEqual(u.hp, 580)
        next_turn(b)
        group.dealt_damage(b, u, v, '属性', 80, None)
        self.assertEqual(u.hp, 580)

    def test_distinct_songs_each_request_one_typed_hit_and_repeats_heal_only_reserves(self):
        for held, packets, healed in (((4, 0, 0, 0), 1, 150), ((2, 0, 1, 1), 3, 50),
                                      ((1, 1, 1, 1), 4, 0)):
            with self.subTest(held=held):
                b, u, v = duel(4853, ally=(3432, 3311, 4950))
                _, ally, dead, vanished = b.teams[0]
                ally.hp, dead.hp, vanished.hp = 30, 0, 30
                vanished.memory['消逝'] = 1
                u.memory['唱词'] = sum(held)
                for eid, n in enumerate(held, 2372):
                    u.memory[f'唱词{eid}'] = n
                with patch.object(b, 'element_damage', return_value=0, create=True) as damage:
                    group.action_end(b, u, v)
                    group.action_end(b, u, v)
                self.assertEqual(damage.call_count, packets)
                for event in damage.call_args_list:
                    self.assertEqual(event.args, (u, v, 50, '远古光'))
                    self.assertEqual(event.kwargs, {'reason': '破黯穿穹'})
                self.assertEqual((ally.hp, dead.hp, vanished.hp), (30+healed, 0, 30))
                self.assertEqual((u.memory['唱词'], u.temp['本回合消耗唱词'], v.memory['曝']), (0, 4, 1))
                self.assertEqual([u.memory[f'唱词曾获{i}'] for i in range(2372, 2376)],
                                 [int(n > 0) for n in held])

    def test_chorus_spends_before_followups_and_never_retargets_a_replacement(self):
        for interruption in ('death', 'source', 'same_slot', 'enemy'):
            with self.subTest(interruption=interruption):
                b, u, v = duel(4853, ally=(3432,), enemy=(2724, 3311, 4950))
                u.memory.update(唱词=4, 唱词2372=2, 唱词2373=1, 唱词2374=1)

                def interrupt(src, dst, *args, **kw):
                    self.assertEqual((src.memory['唱词'], src.memory['唱词曾获2372']), (0, 1))
                    if interruption == 'death':
                        b.ko(src, dst)
                    elif interruption == 'source':
                        b.ko(dst, src)
                    else:
                        b.switch(1, 1)
                        if interruption == 'same_slot':
                            b.switch(1, 0)
                    return 0

                with patch.object(b, 'element_damage', side_effect=interrupt, create=True) as damage:
                    group.action_end(b, u, v)
                self.assertEqual(damage.call_count, 1)
                self.assertEqual(u.temp['本回合消耗唱词'], 4)
                self.assertFalse(any(p.memory['曝'] for p in b.teams[1]))
                if interruption == 'death':
                    b.resolve_ko()
                    self.assertEqual(b.pending, (1,))
                    b.step('wait', 'switch:2')
                    self.assertEqual(b.front(1).uid, 4950)
                    self.assertFalse(b.front(1).memory['曝'])

    def test_exposure_observes_probability_before_resolution_not_a_successful_status(self):
        for ver in range(1, 6):
            b, u, v = duel(4853, version=ver, ally=(3311,))
            b.switch(0, 1)
            state = b.rng.getstate()
            for chance in (None, False, -.1, .50001, 1, float('nan')):
                group.status_attempt(b, u, v, '烧伤', chance)
            self.assertFalse(v.memory['曝'])
            group.status_attempt(b, u, v, '烧伤', .5)
            group.status_attempt(b, u, v, '麻痹', .25)
            self.assertEqual(v.memory['曝'], int(ver == 5))
            self.assertFalse(u.status)
            self.assertEqual(state, b.rng.getstate())
            u.memory['消逝'] = 1
            v.memory.pop('曝', None)
            group.status_attempt(b, u, v, '烧伤', .3)
            self.assertFalse(v.memory['曝'])

    def test_exposed_departure_only_queues_one_live_successor(self):
        for reason in ('主动', '驱逐', '阵亡', '献祭'):
            b, u, v = duel(4853, ally=(3311, 4950))
            first, second = b.teams[0][1:]
            if reason in ('阵亡', '献祭'):
                u.hp, u.out = 0, True
            group.leave(b, u, v, reason)
            self.assertNotIn('后继余晖', b.party[0])
            v.memory['曝'] = 1
            group.leave(b, u, v, reason)
            group.leave(b, u, v, reason)
            self.assertEqual(b.party[0].pop('后继余晖'), 1)
            self.assertFalse(first.value('弹控') or second.value('弹控'))
            first.hp = 0
            second.memory['消逝'] = 1
            group.leave(b, u, v, reason)
            self.assertNotIn('后继余晖', b.party[0])

    def test_lethal_interface_only_on_final_loss_and_attributes_are_not_true(self):
        for version in range(1, 6):
            b, u, v = duel(13311, version=version)
            self.assertIsNone(group.lethal_damage(b, u, v, '属性', 999, None))
            self.assertIsNone(group.lethal_damage(b, u, v, '真实', 1000, None))
            self.assertIsNone(group.lethal_damage(b, u, v, '消耗', 1000, None))
            self.assertEqual(group.lethal_damage(b, u, v, '属性', 1000, None),
                             0 if version == 5 else None)
            self.assertEqual(bool(group.blocks_status(b, u, v, '麻痹')), version == 5)
        b, u, v = duel(4911)
        speed = u.base['spe']
        self.assertEqual(group.lethal_damage(b, u, v, '属性', 1001, None), 999)
        self.assertEqual(u.base['spe'], max(0, speed-170))
        self.assertIsNone(group.lethal_damage(b, u, v, '属性', 999, None))

    def test_low_pp_status_block_is_pure_live_and_does_not_spend_a_charge(self):
        b, u, v = duel(4840, enemy=(3432,))
        u.charges['免异常'] = 1
        self.assertFalse(group.blocks_status(b, u, v, '麻痹'))
        mid = next(iter(v.skills))
        b.pp(v, 1-v.pp[mid], [mid])
        before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
        self.assertTrue(group.blocks_status(b, u, v, '麻痹'))
        self.assertEqual(before, (b.snapshot(), b.rng.getstate(), b.ledger.report(b)))
        self.assertEqual(u.charges['免异常'], 1)
        b.pp(v, 1, [mid])
        self.assertFalse(group.blocks_status(b, u, v, '麻痹'))
