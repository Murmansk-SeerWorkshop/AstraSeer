"""Rule-5 listener scheduling, independent of the set of licensed trial rows."""
import unittest
from unittest.mock import patch

from pvp import Battle, dragon, registry, trial_effects, trial_hooks, trial_souls
from pvp.session import summary
from pvp.state import Cast


class SecondaryEvents(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None))
        self.handlers = {}
        self.events = []
        self.enterContext(patch.object(trial_effects, 'listeners', self.listeners))

    def listeners(self, u, phase, rules_version):
        for index, callback in enumerate(self.handlers.get(phase, ())):
            sid = tuple(u.skills)[index]
            yield sid, trial_effects._Extra(55400 + index, (index,), callback)

    def trace(self, *phases):
        for phase in phases:
            def save(b, u, v, sid, eid, args, *payload, phase=phase):
                self.events.append((u.side, phase, *payload))
                return True
            self.handlers[phase] = [save]

    @staticmethod
    def game(version=5):
        return Battle([3541, 3022], [2724, 3586], experimental=True, rules_version=version, audit=True)

    @staticmethod
    def cast(b, **kw):
        u, v = b.front(0), b.front(1)
        return Cast(u, v, next(m for m in u.skills.values() if m.attack), True, **kw)

    def test_phases_and_slot_order(self):
        self.assertEqual(trial_hooks._NAMES.keys(), trial_effects.EXTRA_EVENTS)
        self.trace('start', 'action_end', 'finish', 'turn_end', 'after_turn')
        b = self.game()
        u = b.front(0)
        b.action_end(u)
        b.end_phase()
        self.assertEqual([name for side, name in self.events if side == 0],
                         ['start', 'action_end', 'finish', 'turn_end', 'after_turn'])
        self.events.clear()
        b.end_phase(interrupted=True)
        self.assertNotIn((0, 'finish'), self.events)

    def test_attack_and_miss_are_distinct_once_per_cast(self):
        self.trace('used', 'missed', 'after_attack', 'on_attack', 'opponent_used')
        for options, expected in [
                (dict(damage=10, hits=3), ['on_attack', 'after_attack', 'used', 'opponent_used']),
                (dict(damage=0), ['on_attack', 'used', 'opponent_used']),
                (dict(missed=True), ['missed', 'used', 'opponent_used']),
                (dict(invalid=True), ['used', 'opponent_used']),
                (dict(invalid=True, missed=True), ['used', 'opponent_used']),
                (dict(bonus=True), [])]:
            with self.subTest(options=options):
                b = self.game()
                c = self.cast(b, **options)
                self.events.clear()
                b.after_use(c)
                self.assertEqual([phase for _, phase, _ in self.events], expected)
                for side, phase, actual in self.events:
                    self.assertIs(actual, c)
                    self.assertEqual(side, int(phase in ('on_attack', 'opponent_used')))

    def test_stale_target_and_returning_owner_do_not_react(self):
        b = self.game()
        c = self.cast(b, damage=23)
        self.trace('on_attack', 'after_attack', 'used', 'opponent_used')
        c.target.entries += 1
        b.after_use(c)
        c.target.entries -= 1
        b.switch(0, 1)
        b.switch(0, 0)
        b.after_use(c)
        self.assertEqual(self.events, [])

    def test_purge_only_includes_live_removable_effects(self):
        b = self.game()
        u = b.front(0)
        u.effects.clear()
        self.trace('purged')
        u.give('下回合', 1, later=True)
        u.give('保留', 1, removable=False)
        self.assertTrue(b.purge(u))
        self.assertEqual(self.events, [])
        u.give('即时', 1, 7)
        self.assertTrue(b.purge(u))
        self.assertFalse(b.purge(u))
        self.assertEqual(self.events, [(0, 'purged', {'即时': 7})])
        self.assertEqual(u.value('保留'), 1)

    def test_death_and_departure_fire_once_before_replacement(self):
        b = self.game()
        u = b.front(0)
        self.trace('defeated', 'leave', 'turn_end')
        b.ko(b.front(1), u)
        registry.turn_end(b, u)
        b.resolve_ko()
        b.resolve_ko()
        self.assertEqual(self.events, [(0, 'defeated'), (0, 'leave', '阵亡')])
        if b.front(0) is u:
            b.switch(0, 1, replacement=True)
        trial_hooks.dispatch(b, u, 'leave', '阵亡')
        self.assertEqual(len(self.events), 2)

    def test_sacrifice_suppression_and_live_departure_are_different(self):
        self.trace('defeated', 'leave')
        b = self.game()
        b.switch(0, 1)
        b.switch(0, 0, entering=True)
        u = b.front(0)
        u.temp['不触发遗愿'] = u.temp['主动退场'] = True
        b.ko(b.front(1), u)
        b.resolve_ko()
        self.assertEqual(self.events, [(0, 'leave', '主动'), (0, 'leave', '驱逐'), (0, 'leave', '献祭')])

    def test_adjustments_see_previous_value_and_skip_true_damage(self):
        b = self.game()
        u = b.front(0)
        called = []
        def change(b, u, v, sid, eid, args, kind, amount, c):
            called.append((sid, amount))
            return amount - 10 if args == (0,) else amount//2
        self.handlers['incoming_damage'] = [change, change]
        for kind in ('真实', '直接扣除', '归零'):
            self.assertIsNone(registry.trial_event(b, u, 'incoming_damage', kind, 80, None))
        self.assertEqual(registry.trial_event(b, u, 'incoming_damage', '固定', 80, None), 35)
        self.assertEqual(called, list(zip(tuple(u.skills)[:2], (80, 70))))
        rules = [r for r in b.ledger.report(b)['rules'] if 'source_skill' in r]
        self.assertEqual([r['source_skill'] for r in rules], list(u.skills)[:2])
        self.assertEqual(rules[1]['seerapi'], [{'effect_id': 55401, 'args': [1]}])

    def test_malformed_values_fail_and_clear_stack(self):
        b = self.game()
        c = self.cast(b)
        for phase, payload, errors in (
                ('incoming_damage', ('百分比', 7, None), (None, True, -1, .5)),
                ('damage_bonus', (c,), (None, False, -1, float('inf'), float('nan')))):
            for value in errors:
                self.handlers[phase] = [lambda *args: value]
                with self.assertRaises(ValueError):
                    registry.trial_event(b, c.user, phase, *payload)
                self.assertFalse(hasattr(b, '_trial_stack'))

    def test_damage_preview_has_no_side_effects(self):
        b = self.game()
        c = self.cast(b)
        self.handlers['damage_bonus'] = [lambda *args: .5, lambda *args: .25]
        before = (b.snapshot(), b.ledger.report(b), b.rng.getstate())
        for _ in range(2):
            self.assertEqual(trial_hooks.dispatch(b, c.user, 'damage_bonus', c), .75)
        self.assertEqual((b.snapshot(), b.ledger.report(b), b.rng.getstate()), before)

    def test_recursive_reaction_is_local_and_does_not_suppress_opponent(self):
        b = self.game()
        def reaction(game, u, v, sid, eid, args, status):
            self.events.append(u.side)
            registry.trial_event(game, v, 'status_immunity', status)
            return True
        self.handlers['status_immunity'] = [reaction]
        for _ in range(2):
            registry.trial_event(b, b.front(0), 'status_immunity', '睡眠')
        self.assertEqual(self.events, [0, 1, 0, 1])
        self.assertFalse(hasattr(b, '_trial_stack'))

    def test_interrupted_listeners_never_follow_a_switch(self):
        b = self.game()
        def switch(b, u, v, *args):
            b.switch(1, 1)
            return True
        self.handlers['start'] = [switch, lambda *args: self.fail('stale listener')]
        registry.trial_event(b, b.front(0), 'start')

    def test_dragon_scale_clears_both_barriers_and_triggers_each_once(self):
        self.trace('shield_broken')
        for version in (4, 5):
            b = self.game(version)
            u = b.front(0)
            u.shield, u.cover = 20, 10
            dragon.remove(b, u, 2)
            dragon.remove(b, u, 2)
            self.assertEqual((u.shield, u.cover), (0, 0))
            self.assertEqual(self.events, [] if version == 4 else [
                (0, 'shield_broken', '盾'), (0, 'shield_broken', '罩')])

    def test_summary_renders_the_active_exception_even_with_status_id_zero(self):
        b = self.game()
        u = b.front(0)
        u.give('例外免异常', 1, 0, later=True)
        self.assertNotIn('除外', summary(u))
        u.turn += 1
        self.assertIn('免异常·麻痹除外(1)', summary(u))
        u.turn += 1
        self.assertNotIn('除外', summary(u))

    def test_old_rules_bench_and_standard_members_never_subscribe(self):
        self.trace('start')
        for i in range(1, 5):
            b = self.game(version=i)
            trial_hooks.dispatch(b, b.front(0), 'start')
        b = Battle([3586], [3541, 3022], experimental=True)
        self.events.clear()
        trial_hooks.dispatch(b, b.front(0), 'start')
        trial_hooks.dispatch(b, b.teams[1][1], 'start')
        self.assertFalse(self.events)
