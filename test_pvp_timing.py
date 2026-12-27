"""Independent examples for order, interruption and the timing of conditional effects."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pvp import Battle
from pvp.session import Match


def panel(uid, hp=1000, **stats):
    return dict(uid=uid, panel=dict(hp=hp, **stats))


class Initiative(unittest.TestCase):
    def test_new_matches_default_to_helper_82_and_glossary_330(self):
        for b in (Battle([3586], [3586], seed=7), Match([3586], [3586], seed=7).battle):
            self.assertEqual(b.tie_break, 'random')
            self.assertEqual(b._order_actions((26056, 26056)), (1, 0))
            b.initiative = (1, 0)
            self.assertEqual(b.end_order, (0, 1))

    def test_equal_priority_speed_obeys_host_without_consuming_rng(self):
        for host in (0, 1):
            b = Battle([3586], [3586], host=host, tie_break='host')
            state = b.rng.getstate()
            self.assertEqual(b._order_actions((26056, 26056)), (host, 1-host))
            self.assertEqual(b.rng.getstate(), state)
            b.front(1-host).give('先制', 1, 1)
            self.assertEqual(b._order_actions((26056, 26056))[0], 1-host)

    def test_random_variant_replays_and_persists(self):
        for key in ('tie_break', 'turn_end_order'):
            with self.assertRaises(ValueError):
                Match(**{key: 'bogus'})
        m = Match([3586], [3586], seed=7, host=0, limit=1, tie_break='random', turn_end_order='host')
        m.play(26056, 26056)
        self.assertEqual(m.battle.initiative, (1, 0))
        with TemporaryDirectory() as d:
            p = Path(d)/'timing.json'
            m.save(p)
            copy = Match.replay(json.loads(p.read_text(encoding='utf8')))
            self.assertEqual(copy.setup, m.setup)
            self.assertEqual(copy.battle.initiative, (1, 0))

    def test_switch_changes_target_but_does_not_take_first_attack(self):
        b = Battle([panel(4950, 957)], [panel(3586), panel(4766)], limit=1)
        old, new = b.teams[1]
        with patch.object(b, 'verdict', wraps=b.verdict) as verdict:
            b.step(38567, 'switch:1')
        cast = verdict.call_args.args[0]
        self.assertIs(cast.target, new)
        self.assertEqual(old.hp, old.maxhp)
        self.assertTrue(cast.first)
        self.assertEqual(b.front(0).temp['本招先制'], 0)
        self.assertNotIn('攻击先制', b.front(0).effects)

    def test_no_skill_gives_challenger_priority(self):
        b = Battle([3586, 4766], [3586, 4766], host=0)
        self.assertEqual(b._order_actions(('switch:1', 'switch:1')), (1, 0))
        self.assertEqual(b._order_actions(('wait', 'switch:1')), (1, 0))
        self.assertEqual(b._order_actions(('switch:1', 'wait')), (1, 0))

    def test_priority_zero_after_counter_even_if_counter_already_used(self):
        b = Battle([panel(3524)], [panel(3432)], limit=1)
        b.front(0).give('先制', 2, 3)
        b.front(1).give('先制', 2, 4)
        with patch.object(b, 'verdict', wraps=b.verdict) as verdict:
            b.step(38075, 38552)
        cast = next(a.args[0] for a in verdict.call_args_list if a.args[0].id == 38075)
        self.assertFalse(cast.first)
        self.assertEqual((b.front(0).temp['本招先制'], cast.hits), (0, 1))

    def test_bound_suppresses_priority_from_opponents_attack_choice(self):
        # Glossary 14 suppresses both 盛凌's base priority and its conditional +1.
        for legacy in (False, True):
            with self.subTest(legacy=legacy):
                b = Battle([panel(3311, spe=50)], [panel(3586, spe=900)], legacy_replay=legacy)
                commands = (38633, 38119)
                self.assertEqual(b._priorities(commands), (4, 0))
                self.assertTrue(b.inflict(b.front(1), b.front(0), '束缚'))
                self.assertEqual(b._priorities((38633, 26056)), (0, 0))
                self.assertEqual(b._priorities(commands), (1 if legacy else 0, 0))
                self.assertEqual(b._order_actions(commands), (0, 1) if legacy else (1, 0))
                b.cleanse(b.front(0))
                b.front(0).give('失先', 1)
                self.assertEqual(b._priorities(commands), (1 if legacy else 0, 0))

    def test_expelled_unit_cannot_lend_selected_skill_to_replacement(self):
        b = Battle([3586], [3586, 3673], limit=1)
        b.front(0).give('先制', 1, 5)
        def expel_first(u, mid, first):
            if first:
                b.expel(b.enemy(u))
        with patch.object(b, 'execute', side_effect=expel_first) as act:
            b.step(26056, 26056)
        self.assertEqual(act.call_count, 1)
        self.assertEqual(b.front(1).uid, 3673)


class PhaseOrder(unittest.TestCase):
    def test_turn_end_heal_before_after_turn_loss_even_on_interruption(self):
        # 星哲 276 heals at turn end. 沉默 25 and 烈焰诅咒 22 tick afterwards.
        for loss in ('沉默', '烈焰诅咒'):
            with self.subTest(loss=loss):
                b = Battle([panel(4422, 800)], [3586], audit=True)
                u = b.front(0)
                u.hp = 50
                u.status.update({'星哲': 2, loss: 2})
                b.end_phase(interrupted=True)
                self.assertEqual(u.hp, 150)
                events = b.ledger.report(b)['events']
                self.assertEqual([(e['phase'], e['kind']) for e in events],
                                 [('回合结束', '恢复'), ('回合结束后', '百分比')])
                self.assertFalse(u.status)

    def test_after_turn_loss_uses_host_order_and_not_newly_evolved_silence(self):
        b = Battle([panel(4422, 800)], [panel(4422, 800)], host=1, turn_end_order='initiative', audit=True)
        b.initiative = (0, 1)
        for side in (0, 1):
            b.front(side).status.update(烈焰诅咒=2, 空定=2)
        b.end_phase()
        losses = [e for e in b.ledger.report(b)['events'] if e['kind'] == '百分比']
        self.assertEqual([e['target']['side'] for e in losses], [1, 0])
        for side in (0, 1):
            self.assertEqual(b.front(side).status, {'沉默': 4})

    def test_battle_end_is_initiative_but_after_turn_is_always_host_first(self):
        for mode, ends in [('host', [0, 1]), ('initiative', [1, 0])]:
            b = Battle([3586], [3586], host=0, turn_end_order=mode, limit=1)
            b.front(1).give('先制', 1, 1)
            with patch.object(b, 'trigger', wraps=b.trigger) as calls:
                b.step(26056, 26056)
            seen = [(evt.args[0], evt.args[1].side) for evt in calls.call_args_list
                    if evt.args[0] in ('battle_end', 'end', 'after_turn')]
            self.assertEqual(seen, [('battle_end', 1), ('battle_end', 0)] +
                             [('end', s) for s in ends] + [('after_turn', 0), ('after_turn', 1)])

    def test_first_action_fall_skips_battle_end_heal_and_serpent_clear(self):
        b = Battle([panel(4766)], [3673], limit=1)
        u, v = b.front(0), b.front(1)
        u.hp = 460
        u.give('先制', 1, 6)
        b.change(u, 1)
        v.hp = 1
        v.status['中毒'] = 2
        u.status['沉默'] = 2
        b.step(29046, 26275)
        self.assertEqual(v.hp, 0)
        self.assertFalse(v.acted)
        self.assertTrue(u.up)
        self.assertNotIn('睡眠', u.status)
        self.assertEqual(u.hp, 460-125)  # Turn-end poison-like loss still ticks.

    def test_second_action_fall_allows_serpent_and_gaia_effects(self):
        b = Battle([panel(4766)], [3673], limit=1)
        u, v = b.front(0), b.front(1)
        u.hp = 460
        v.hp = 1
        v.give('先制', 1, 6)
        v.status['中毒'] = 2
        v.status['害怕'] = 2
        b.change(u, 1)
        b.step(29046, 26275)
        self.assertEqual(v.hp, 0)
        self.assertTrue(v.acted)
        self.assertFalse(u.up)
        self.assertIn('睡眠', u.status)
        self.assertEqual(u.hp, 460+333)

    def test_fall_at_turn_end_is_too_late_for_serpent(self):
        b = Battle([4766], [3673], limit=1)
        u, v = b.front(0), b.front(1)
        b.change(u, 1)
        v.hp = 1
        v.status.update(沉默=2, 害怕=2)
        u.status['害怕'] = 2
        b.step(29046, 26275)
        self.assertEqual(v.hp, 0)
        self.assertTrue(u.up)
        self.assertNotIn('睡眠', u.status)

    def test_interruption_preserves_turn_end_including_rong(self):
        b = Battle([3586, panel(4950, 1077)], [3673])
        b.switch(0, 1)
        u, v = b.front(0), b.front(1)
        u.memory['钺蓄势'] = 610
        b.end_phase(interrupted=True)
        self.assertEqual((u.memory['钺蓄势'], len(v.status)), (10, 2))

    def test_interruption_suppresses_tide_shield_and_thunder_recovery(self):
        b = Battle([panel(4946)], [panel(4422)])
        u, v = b.front(0), b.front(1)
        u.hp = 310
        v.temp['天奔护盾'] = 1
        b.end_phase(interrupted=True)
        self.assertEqual((u.hp, v.shield, u.memory['涅槃']), (310, 0, 0))
        b.end_phase()
        self.assertEqual((u.hp, v.shield, u.memory['涅槃']), (1000, 333, 1))

    def test_defeated_at_precedes_verdict_and_defeated_after_follows_it(self):
        for uid, key, at_verdict in [(4643, '星执者', True), (3788, '辛之印记', False)]:
            b = Battle([panel(3586)], [uid], limit=1)
            u, v = b.front(0), b.front(1)
            u.give('先制', 1, 6)
            seen = []
            with patch.object(b, 'after_use', side_effect=lambda c: setattr(c.target, 'hp', 0)), \
                    patch.object(b, 'verdict', side_effect=lambda c: seen.append(key in b.party[1])):
                b.step(26056, b.actions(1)[0])
            self.assertIn(key, b.party[1])
            self.assertEqual(seen, [at_verdict])


class EffectPrerequisites(unittest.TestCase):
    def test_rong_cannot_steal_while_prohibited_or_issue_conditional_penalty(self):
        b = Battle([panel(4950, 957)], [panel(3586)])
        u, v = b.front(0), b.front(1)
        u.give('禁止强化', 2)
        b.change(v, 2, ('def',))
        c = b.execute(u, 38566, True)
        self.assertFalse(c.invalid or c.missed)
        self.assertEqual((v.stages['def'], u.stages['def']), (2, 0))
        self.assertNotIn('降先制', v.effects)

    def test_removing_an_enemy_boost_is_enough_even_at_cap(self):
        b = Battle([3586], [3586])
        u, v = b.front(0), b.front(1)
        b.change(u, 6)
        b.change(v, 1)
        self.assertTrue(b.steal(u, v))
        self.assertFalse(v.up)
        self.assertEqual(u.stages['atk'], 6)

    def test_sorensen_scales_from_missing_hp(self):
        for lost in (0, 80, 450):
            b = Battle([panel(3414)], [panel(3673)])
            u, v = b.front(0), b.front(1)
            b.change(u, 1)
            u.hp -= lost
            b.end_phase()
            self.assertEqual(v.hp, 1000-min(lost, 333))
            self.assertEqual(u.hp, 1000-lost+min(lost, 333))


if __name__ == '__main__':
    unittest.main()
