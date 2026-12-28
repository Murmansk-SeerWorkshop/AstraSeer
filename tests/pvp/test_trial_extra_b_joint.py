"""Real rule-5 trial entry, use-time and recovery interactions."""
import unittest

from pvp import soul_group_d_forms as forms, trial_effects, trial_extra_b
from pvp.catalog import loadout
from pvp.session import Match
from pvp.state import Cast
from tools.exercise_roster import _replay


def member(uid, *moves, hp=1500, **stats):
    equipped = [m.id for m in loadout(uid, experimental=True)]
    equipped[:len(moves)] = moves
    return dict(uid=uid, moves=equipped, panel=dict(hp=hp, **stats))


def lotus_match(lotuses, version=5):
    # Keep 38273 as the attack. The inherent row must work without casting it.
    moves = [*lotuses, 38273, 29269, 29270, 38274][:4]
    lead = dict(uid=4872, moves=moves, panel={'hp': 4000})
    return Match([lead, 4422], [dict(uid=3056, panel={'hp': 11000})],
                 experimental=True, rules_version=version, seed=97)


class EntryAndUse(unittest.TestCase):
    @unittest.skipUnless({'enemy_heal', 'status_removed'} <= trial_effects.EXTRA_EVENTS,
                         'Requires both status removal and positive healing events')
    def test_1139_purge_precedes_only_a_later_746_and_recovery_can_echo(self):
        for purge_first in (False, True):
            with self.subTest(purge_first=purge_first):
                left = member(4717, hp=6000, spe=2000 if purge_first else 100)
                right = member(4600, 37091, hp=6000, spe=100 if purge_first else 2000)
                game = Match([left], [right], seed=7, experimental=True, rules_version=5,
                             inventory=[{300751: 2}, {300751: 2}])
                u, v = game.battle.front(0), game.battle.front(1)
                game.play(28941, 37091)
                self.assertIn('沉默', u.status)
                self.assertEqual(bool(v.value('因律耦合')), purge_first)
                for _ in range(2):
                    game.play('item:300751', 'item:300751')
                self.assertNotIn('沉默', u.status)
                trace = game.steps[-1]['trace']
                gains = [(e['target']['side'], e['recovered']) for e in trace['events']
                         if e['kind'] == '恢复' and e['recovered']]
                # First the item, then the final silence tick and its full heal.
                own = [amount for side, amount in gains if side == 0]
                self.assertEqual(len(own), 2)
                self.assertGreater(own[-1], 330)
                self.assertEqual(gains[-1], (1, own[-1]*4//5) if purge_first else (0, own[-1]))
                sources = [r['source_skill'] for r in trace['rules']
                           if r.get('source_skill') in (28941, 37091)]
                self.assertEqual(sources.count(28941), 1)
                self.assertEqual(sources.count(37091), 2 if purge_first else 0)
                self.assertTrue(_replay(game))

    def test_2415_requires_the_matching_soul_implementation_and_never_backports(self):
        has_forms = callable(getattr(forms, '_lotuses', None))
        self.assertEqual(trial_extra_b.compile_clause(29267, 2415, ()), 'enter' if has_forms else None)
        self.assertEqual(trial_effects.covered(29267, rules_version=5), (has_forms,))
        for version in range(1, 5):
            self.assertEqual(trial_effects.covered(29267, rules_version=version), (False,))
            game = lotus_match((29267,), version)
            self.assertFalse(game.battle.front(0).charges['百天浮世络'])
            game.play(38273, 19366)
            self.assertTrue(_replay(game))

    @unittest.skipUnless(hasattr(forms, '_lotuses'), 'Requires soul 2059 lotus forms')
    def test_2415_soul_owns_both_form_and_duration_on_each_entry(self):
        for lotuses in ((), (29267,), (29268,), (29267, 29268)):
            with self.subTest(lotuses=lotuses):
                game = lotus_match(lotuses)
                u = game.battle.front(0)
                turns = 3 + len(lotuses)
                self.assertEqual(u.charges['百天浮世络'], turns)
                for key in ('弹控', '免弱化'):
                    self.assertEqual(u.effects[key].stop, u.turn + turns)
                    self.assertFalse(u.effects[key].removable)
                for remaining in reversed(range(turns)):
                    game.play(38273, 19366)
                    self.assertEqual(u.charges['百天浮世络'], remaining)
                    if remaining:
                        self.assertFalse(u.charges['拒赦怒威态'] or u.charges['怀生菩怜态'])
                # Low cumulative loss would yield mercy unless 29267 alone forces anger.
                self.assertEqual(bool(u.charges['拒赦怒威态']), lotuses == (29267,))
                self.assertEqual(bool(u.charges['怀生菩怜态']), lotuses != (29267,))
                game.play('switch:1', 19366)
                game.play('switch:0', 19366)
                self.assertEqual(u.charges['百天浮世络'], turns - 1)
                for trace in (game.opening_trace, game.steps[-1]['trace']):
                    calls = [r for r in trace['rules'] if r.get('source_skill') == 29267
                             and r.get('seerapi') == [dict(effect_id=2415, args=[])]]
                    self.assertEqual(len(calls), int(29267 in lotuses))
                self.assertTrue(_replay(game))

    @unittest.skipUnless('user_hp_at_use' in Cast.__dataclass_fields__, 'Requires use-time HP')
    def test_mystic_reaction_does_not_enable_drain_or_curse_at_full_hp(self):
        for uid, move, setup, eid in ((4644, 28724, 10086, 1672), (4712, 28935, 10611, 1762)):
            with self.subTest(eid=eid):
                game = Match([member(uid, setup, move, spe=2000)], [member(4676, 20077, spe=100)],
                             seed=1, experimental=True, rules_version=5)
                for _ in range(2):
                    game.play(setup, 20077)
                self.assertEqual(game.battle.front(0).hp, 1500)
                game.play(move, 20077)
                trace = game.steps[-1]['trace']
                response = trace['events'][0]
                self.assertEqual((response['target']['side'], response['loss']), (0, 500))
                rule, = (r for r in trace['rules'] if r['skill'] == move and any(
                    e['effect_id'] == eid for e in r.get('seerapi', ())))
                self.assertFalse(rule['triggered'])
                self.assertNotIn('诅咒', game.battle.front(1).status)
                self.assertTrue(_replay(game))

    @unittest.skipUnless('enemy_heal' in trial_effects.EXTRA_EVENTS, 'Requires enemy_heal')
    def test_mirrored_746_resolves_a_bounded_chain_for_each_actual_item_gain(self):
        teams = [[member(4600, 37091, hp=6000, spa=1750)] for _ in range(2)]
        game = Match(*teams, seed=1, experimental=True, rules_version=5,
                     inventory=[{300751: 1}, {300751: 1}])
        game.play(37091, 37091)
        b = game.battle
        hp = [b.front(i).hp for i in (0, 1)]
        game.play('item:300751', 'item:300751')
        trace = game.steps[-1]['trace']
        self.assertEqual([b.front(i).hp-hp[i] for i in (0, 1)], [805, 805])
        self.assertEqual([e['recovered'] for e in trace['events'] if e['kind'] == '恢复'],
                         [330, 264, 211] * 2)
        self.assertFalse(any(x['residual'] for x in trace['net']))
        self.assertFalse(getattr(b, '_trial_stack', ()))
        self.assertTrue(_replay(game))
