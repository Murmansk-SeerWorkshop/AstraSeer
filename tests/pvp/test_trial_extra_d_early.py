"""Rule-5 D integrations. Use actual loadouts, trigger order and hit gates."""
import unittest
from unittest.mock import patch

from pvp import Battle, registry, trial_effects, trial_extra_d as extra, trial_extra_d_early as early
from pvp.catalog import STAGES, loadout
from pvp.state import Cast
from pvp.terms import references
from tests.pvp.test_trial_extra_d import bound


def member(uid, *ids):
    spare = [m.id for m in loadout(uid, experimental=True) if not m.fifth and m.id not in ids]
    return dict(uid=uid, moves=(*ids, *spare)[:4], panel={'hp': 6000})


def triggered(b, sid):
    return [entry['effect_id'] for rule in b.ledger.report(b)['rules']
            if rule.get('source_skill') == sid and rule['triggered']
            for entry in rule['seerapi']]


class DamageResponses(unittest.TestCase):
    def test_818_real_second_strike_returns_first_attack_loss(self):
        for side in (0, 1):
            teams = [member(4586, 37000)], [member(2724, 12011)]
            b = Battle(teams[side], teams[1-side], experimental=True, seed=1, audit=True)
            u, v = b.front(side), b.front(1-side)
            v.give('必先', 1)
            u.give('必中', 1)
            b.step(*((37000, 12011) if not side else (12011, 37000)))
            events = b.ledger.report(b)['events']
            attack, = (e for e in events if e['skill'] == 12011 and e['kind'] == '攻击')
            feedback, = (e for e in events if e.get('reason') == '逆流龙叹')
            self.assertGreater(attack['loss'], 0)
            self.assertEqual((feedback['kind'], feedback['loss']), ('百分比', attack['loss']))

    def test_818_prepared_snapshot_expires_with_its_turn(self):
        b, c, args = bound(4586, 37000, 818)
        u, v = c.user, c.target
        extra.after_damage(b, u, v, c.id, 818, args, '攻击', 120, None, False)
        self.assertTrue(extra.prepare(b, c, 818, args))
        u.turn += 1
        u.reset_turn()
        self.assertFalse(extra.hit(b, c, 818, args))
        self.assertEqual(v.hp, v.maxhp)

    def test_1085_is_evaluated_after_the_same_skill_1162_guard(self):
        b = Battle([member(3541, 25939)], [2724], experimental=True, seed=1, audit=True)
        u, v = b.front(0), b.front(1)
        b.execute(u, 25939, True)
        old = v.hp
        self.assertEqual(b.damage(v, u, 299, '攻击'), 0)
        self.assertEqual(v.hp, old)
        self.assertEqual(b.damage(v, u, 299, '攻击'), 299)
        self.assertEqual(v.hp, old - 300)
        self.assertEqual(b.damage(v, u, 300, '攻击'), 300)
        self.assertEqual(v.hp, old - 300)

    def test_1085_real_loss_only_during_active_window(self):
        for first in (True, False):
            b, c, args = bound(3541, 25939, 1085, first=first, foe_hp=6000)
            u, v = c.user, c.target
            key = (b, u, v, c.id, 1085, args)
            self.assertFalse(extra.after_damage(*key, '攻击', 100, None, False))
            self.assertTrue(extra.hit(b, c, 1085, args))
            self.assertEqual(extra.after_damage(*key, '攻击', 1, None, False), first)
            u.turn += int(not first)
            for loss in (0, 300, 301):
                self.assertFalse(extra.after_damage(*key, '攻击', loss, None, False))
            for kind in ('固定', '百分比', '真实', '属性'):
                before = v.hp
                self.assertFalse(extra.after_damage(*key, kind, 299, None, False))
                self.assertEqual(v.hp, before)
            u.turn += 2
            self.assertTrue(extra.after_damage(*key, '攻击', 299, None, False))
            u.turn += 1
            self.assertFalse(extra.after_damage(*key, '攻击', 299, None, False))

    def test_1085_rejects_suppressed_inactive_stale_and_extra_actions(self):
        for options in ({'version': 4}, {'invalid': True}, {'missed': True}, {'hit_muted': True}):
            b, c, args = bound(3541, 25939, 1085, **options)
            self.assertFalse(extra.hit(b, c, 1085, args))
            self.assertFalse(extra.after_damage(b, c.user, c.target, c.id, 1085, args,
                                                '攻击', 1, None, False))
        b, c, args = bound(3541, 25939, 1085)
        u, v = c.user, c.target
        key = (b, u, v, c.id, 1085, args, '攻击', 1)
        extra.hit(b, c, 1085, args)
        enemy = Cast(v, u, v.skills[12011], True)
        self.assertFalse(extra.after_damage(*key, c, False))
        enemy.bonus = True
        self.assertFalse(extra.after_damage(*key, enemy, False))
        enemy.bonus = False
        v.entries += 1
        self.assertFalse(extra.after_damage(*key, enemy, False))
        self.assertTrue(b.purge(u))
        self.assertFalse(extra.after_damage(*key, None, False))

    def test_1085_new_fixed_packet_respects_cover_and_blocks_nested_recursion(self):
        b, c, args = bound(3541, 25939, 1085)
        u, v = c.user, c.target
        key = (b, u, v, c.id, 1085, args, '攻击', 40, None, False)
        extra.hit(b, c, 1085, args)
        v.cover = 75
        damage = b.damage

        def nested(*args, **kwargs):
            self.assertFalse(extra.after_damage(*key))
            return damage(*args, **kwargs)

        with patch.object(b, 'damage', side_effect=nested) as call:
            self.assertTrue(extra.after_damage(*key))
            self.assertEqual(call.call_count, 1)
        self.assertEqual((v.hp, v.cover), (v.maxhp-225, 0))
        self.assertTrue(extra.after_damage(*key))
        self.assertEqual(v.hp, v.maxhp-525)

    def test_818_freezes_before_attack_ignoring_reflection_and_later_packets(self):
        b, c, args = bound(4586, 37000, 818)
        u, v = c.user, c.target
        key = (b, u, v, c.id, 818, args)
        for kind, loss, reflected in (('真实', 49, False), ('攻击', 110, False), ('攻击', 90, False),
                                      ('固定', 300, False), ('百分比', 51, False), ('攻击', 70, True)):
            self.assertFalse(extra.after_damage(*key, kind, loss, None, reflected))
        self.assertTrue(extra.prepare(b, c, 818, args))
        extra.after_damage(*key, '攻击', 17, None, False)
        v.resist['百分比'] = 10
        self.assertTrue(extra.hit(b, c, 818, args))
        self.assertFalse(extra.hit(b, c, 818, args))
        self.assertEqual((u.hp, v.hp), (u.maxhp, v.maxhp-180))

    def test_818_feedback_cannot_bounce_again(self):
        b, c, args = bound(4586, 37000, 818)
        u, v = c.user, c.target
        extra.after_damage(b, u, v, c.id, 818, args, '攻击', 120, None, False)
        self.assertTrue(extra.prepare(b, c, 818, args))
        v.give('弹粉', 1)
        self.assertFalse(extra.hit(b, c, 818, args))
        self.assertEqual((u.hp, v.hp), (u.maxhp, v.maxhp))
        self.assertEqual(b.ledger.report(b)['events'][-1]['reason'], '免疫百分比')

    def test_818_no_activation_on_wrong_cast_old_entry_or_previous_turn(self):
        for mode in ('turn', 'entry', 'bonus', 'wrong', 'muted', 'legacy', 'no_prepare'):
            b, c, args = bound(4586, 37000, 818, version=4 if mode == 'legacy' else 5)
            u, v = c.user, c.target
            source = Cast(v, u, v.skills[12011], True, bonus=mode == 'bonus')
            extra.after_damage(b, u, v, c.id, 818, args, '攻击', 120,
                               c if mode == 'wrong' else source, False)
            if mode == 'turn':
                u.turn += 1
                u.reset_turn()
            if mode == 'entry':
                u.entries += 1
                c = Cast(u, v, c.move, True)
            c.hit_muted = mode == 'muted'
            if mode != 'no_prepare':
                self.assertFalse(extra.prepare(b, c, 818, args), mode)
            self.assertFalse(extra.hit(b, c, 818, args), mode)
            self.assertEqual(v.hp, v.maxhp)


class EarlyResponses(unittest.TestCase):
    def test_rule_five_only_and_original_slots(self):
        for sid, eid, args in early.CLAUSES:
            slot = references()['skills'][str(sid)].index([eid, list(args)])
            with self.subTest(sid=sid, eid=eid):
                self.assertEqual([trial_effects.covered(sid, rules_version=i)[slot]
                                  for i in range(1, 6)], [False]*4 + [True])

    def test_attribute_use_even_when_invalid_and_real_caster_only(self):
        b, c, _ = bound(4275, 27554, 166)
        u, v = c.user, c.target
        u.give('必中', 1)
        v.give('封属', 1)
        self.assertTrue(b.execute(v, 23977, False).invalid)
        self.assertEqual(v.stages['acc'], 0)
        b.execute(u, 27554, True)
        b.execute(v, 12011, False)
        self.assertEqual(v.stages['acc'], 0)
        self.assertTrue(b.execute(v, 23977, False).invalid)
        self.assertEqual(v.stages['acc'], -2)
        stale = Cast(v, u, v.skills[23977], False)
        v.entries += 1
        registry.trial_event(b, u, 'opponent_use', stale)
        self.assertEqual(v.stages['acc'], -2)
        self.assertEqual(triggered(b, 27554), [166])

    def test_both_recovery_sources_defer_after_opponent_action_and_can_be_purged(self):
        for uid, sid in ((3491, 22585), (3637, 24299)):
            b, c, _ = bound(uid, sid, 187, first=False)
            u, v = c.user, c.target
            b.execute(u, sid, False)
            u.hp = 300
            b.execute(v, 23977, True)
            self.assertEqual(u.hp, 300)
            u.turn += 1
            u.reset_turn()
            b.execute(v, 23977, True)
            self.assertEqual(u.hp, 700)
            b.purge(u)
            b.execute(v, 23977, True)
            self.assertEqual(u.hp, 700)

    def test_heals_once_per_multi_hit_even_at_zero_loss_across_all_owners(self):
        for uid in (3425, 4000, 4921):
            with self.subTest(uid=uid):
                b = Battle([member(uid, 22637)], [member(4995, 10703)], experimental=True, audit=True)
                u, v = b.front(0), b.front(1)
                b.execute(u, 22637, True)
                u.hp, u.shield = 3000, 5000
                v.give('必中', 1)
                attack = b.execute(v, 10703, False)
                self.assertGreater(attack.hits, 1)
                self.assertEqual((attack.damage, u.hp), (0, 3150))
                v.charges['技能无效'] = 1
                self.assertTrue(b.execute(v, 10703, False).invalid)
                u.give('禁疗', 1)
                b.execute(v, 10703, False)
                self.assertEqual(u.hp, 3150)
                self.assertEqual(triggered(b, 22637), [406])

    def test_only_fire_attacks_invalidated_on_either_side(self):
        for side in (0, 1):
            for uid, attack in ((4649, 37388), (4219, 35067), (2724, 12007), (4649, 28741)):
                teams = [[member(4971, 27523)], [member(uid, attack)]]
                b = Battle(teams[side], teams[1-side], experimental=True, host=1-side, audit=True)
                u = b.front(side)
                u.give('必先', 1)
                u.give('必中', 1)
                b.step(*((27523, attack) if side == 0 else (attack, 27523)))
                self.assertEqual(triggered(b, 27523), [613] if attack in (37388, 35067) else [])

    def test_613_allows_the_engine_to_consume_an_existing_one_use_ban(self):
        b = Battle([member(4971, 27523)], [member(4219, 35067)], experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        u.give('必中', 1)
        b.execute(u, 27523, True)
        v.charges['技能无效'] = 1
        self.assertTrue(b.execute(v, 35067, False).invalid)
        self.assertFalse(v.charges['技能无效'])
        self.assertFalse(triggered(b, 27523))
        self.assertFalse(b.execute(v, 27579, False).invalid)
        self.assertTrue(b.execute(v, 35067, False).invalid)
        self.assertEqual(triggered(b, 27523), [613])

    def test_invalid_fire_has_no_damage_or_hit_effect_and_muted_source_cannot_arm(self):
        for muted in (False, True):
            b = Battle([member(4971, 27523)], [member(4219, 35067)], experimental=True, audit=True)
            u, v = b.front(0), b.front(1)
            u.give('必中', 1)
            v.give('必中', 1)
            if muted:
                u.give('属性命中失效', 1)
            b.execute(u, 27523, True)
            cast = b.execute(v, 35067, False)
            self.assertEqual(cast.invalid, not muted)
            self.assertEqual(cast.damage > 0, muted)
            self.assertEqual(triggered(b, 27523), [] if muted else [613])

    def test_37559_defeat_deduction_precedes_fatigue_and_sacrifice_does_neither(self):
        for sacrifice in (False, True):
            b, c, _ = bound(4677, 37559, 524, foe_hp=6000)
            u, v = c.user, c.target
            u.give('必中', 1)
            b.execute(u, 37559, True)
            before = v.hp
            if sacrifice:
                b.sacrifice(u)
            else:
                b.damage(v, u, u.hp, '真实')
            b.resolve_ko()
            self.assertEqual(before - v.hp, 0 if sacrifice else 500)
            self.assertEqual(v.status.get('疲惫'), None if sacrifice else v.turn + 4)
            self.assertEqual(triggered(b, 37559), [] if sacrifice else [587, 524])

    def test_two_following_turns_only_and_actual_crit_even_at_zero_damage(self):
        for uid, sid, attack in ((4618, 28647, 10234), (4765, 29050, 10006)):
            b = Battle([member(uid, sid, attack)], [member(2724)], experimental=True, audit=True)
            u, v = b.front(0), b.front(1)
            u.give('必中', 4)
            u.give('必暴', 4)
            v.shield = 15000
            b.execute(u, sid, True)
            for turn in range(1, 5):
                u.turn = turn
                u.reset_turn()
                u.hp = 2500
                if turn == 2:
                    u.charges['技能无效'] = 1
                    self.assertTrue(b.execute(u, attack, True).invalid)
                    self.assertEqual(u.hp, 2500)
                cast = b.execute(u, attack, True)
                self.assertTrue(cast.crit)
                self.assertEqual(cast.damage, 0)
                # 4618 can also heal 300 by draining even through a shield.
                self.assertEqual(u.hp == u.maxhp, turn in (2, 3))
            self.assertEqual(triggered(b, sid), [702, 702])

    def test_restore_requires_last_turn_same_entry_second_move_and_landed_hit(self):
        for case in ('second', 'first', 'muted', 'reentry'):
            b = Battle([member(4677, 37558), 2724], [member(2724, 12007)],
                       experimental=True, audit=True)
            u = b.front(0)
            u.give('必中', 2)
            u.stages.update(atk=-2, spa=3, acc=1)
            b.step(37558, 12007)
            previous = dict(u.stages)
            if case == 'reentry':
                self.assertIn('归星化魄', u.marks)
                b.switch(0, 1)
                self.assertNotIn('归星化魄', u.marks)
                b.switch(0, 0)
                u.give('必中', 1)
            u.stages.update(atk=1, spa=-2, acc=0)
            altered = dict(u.stages)
            if case == 'muted':
                u.charges['命中失效'] = 1
            b.execute(u, 37558, case == 'first')
            self.assertEqual(u.stages, previous if case == 'second' else altered)

    def test_boost_clear_one_packet_no_recursion_negative_clear_or_locked_boost(self):
        b, c, _ = bound(4800, 29160, 783)
        u, v = c.user, c.target
        b.execute(u, 29160, True)
        u.stages.update(atk=1, spa=2, spe=-2)
        u.give('锁强化', 1)
        self.assertFalse(b.steal(v, u))
        b.clear_stages(u, False)
        self.assertEqual(v.hp, v.maxhp)
        u.effects.pop('锁强化')
        damage = b.damage

        def nested_clear(*args, **options):
            u.stages['spe'] = 1
            b.clear_stages(u)
            return damage(*args, **options)

        with patch.object(b, 'damage', side_effect=nested_clear) as hit:
            self.assertTrue(b.steal(v, u))
            hit.assert_called_once_with(u, v, 400, '百分比')
        self.assertEqual(v.hp, 800)
        self.assertEqual(triggered(b, 29160), [783])
        self.assertFalse(hasattr(b, '_trial_stack'))

    def test_blind_or_all_six_drops_on_each_failure_branch(self):
        for case in ('success', 'roll', 'immune', 'reflect', 'resist', 'convert'):
            b, c, _ = bound(3847, 25513, 1181)
            u, v = c.user, c.target
            if case == 'immune':
                v.give('免异常', 1)
            if case == 'reflect':
                v.give('弹控', 1)
            if case == 'resist':
                v.resist['失明'] = 100
            if case == 'convert':
                b.party[v.side]['星执'] = '失明'
            with patch.object(b.rng, 'random', return_value=.8 if case == 'roll' else .79):
                b.execute(u, 25513, True)
            self.assertEqual('失明' in v.status, case == 'success')
            self.assertEqual('星赐' in v.status, case == 'convert')
            self.assertEqual(v.stages, dict.fromkeys(STAGES, 0 if case == 'success' else -1))
            self.assertEqual(triggered(b, 25513), [1181])

    def test_1181_counts_initial_use_and_two_following_turns_only(self):
        b, c, _ = bound(3847, 25513, 1181)
        u, v = c.user, c.target
        v.give('免异常', 5)
        b.execute(u, c.id, True)
        for turn in (2, 3, 4):
            u.turn = v.turn = turn
            u.reset_turn()
            v.reset_turn()
            # 476: an invalidated move is still a use, not a successful hit.
            u.charges['技能无效'] = 1
            self.assertTrue(b.execute(u, 29011, True).invalid)
            self.assertEqual(v.stages, dict.fromkeys(STAGES, -min(turn, 3)))
        self.assertEqual(triggered(b, c.id), [1181]*3)

    def test_prior_power_clause_keeps_roll_cap_and_suppression_in_execute(self):
        b, c, _ = bound(4599, 37131, 604, foe_hp=6000)
        u = c.user
        u.give('必中', 1)
        with patch.object(b.rng, 'randint', wraps=b.rng.randint) as draws:
            u.charges['命中失效'] = 1
            self.assertEqual(b.execute(u, 37131, True).power, 0)
            self.assertNotIn((50, 150), [arg.args for arg in draws.call_args_list])
            u.streak = 3
            self.assertEqual(b.execute(u, 37131, True).power, 150)
            draws.assert_any_call(50, 150)
