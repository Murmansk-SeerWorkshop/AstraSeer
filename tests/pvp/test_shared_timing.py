"""SeerAPI 738, 1909. Compare the same clauses across owners and rules."""
import unittest

from pvp import items
from pvp.engine import Battle
from pvp.session import Match
from pvp.terms import skill_args
from pvp.trial import missing


MONICA = [25442, 26358, 29299, 38318]
SOURCES = {3237: 25171, 4468: 28211, 4861: 38225, 3711: 25442, 4950: 29466}
TRIAL = {3237, 4468, 4861}


def duel(uid, enemy=3056, version=5, *, slow=False):
    own = dict(uid=uid, panel={'hp': 9000, 'spe': 50 if slow else 920})
    if uid == 3711:
        own['moves'] = MONICA
    return Match([own], [dict(uid=enemy, panel={'hp': 9000, 'spe': 100}), 3432],
                 experimental=uid in TRIAL, rules_version=version,
                 inventory=items.practice_inventory() if version >= 5 else None)


class Suppression(unittest.TestCase):
    def test_only_trial_sources_add_coverage_in_rule_five(self):
        for uid in TRIAL:
            sid = SOURCES[uid]
            self.assertIn('738', missing(uid, sid, rules_version=4))
            self.assertNotIn('738', missing(uid, sid, rules_version=5))

    def test_each_source_marks_correct_number_of_future_turns(self):
        for uid, sid in SOURCES.items():
            with self.subTest(uid=uid):
                game = duel(uid)
                game.play(sid, 24779)
                v = game.battle.front(1)
                key = '星火抑制' if uid == 4950 else '属性后攻击抑制'
                self.assertTrue(v.value(key))
                effect = v.effects[key]
                self.assertEqual((effect.start, effect.stop), (2, 2 + skill_args(sid, 738, 2)[1]))
                # 28211's independent 1058 can still make the attack invalid.
                if uid == 4468:
                    self.assertTrue(v.value('封攻'))
                    continue
                self.assertFalse(v.value('封攻'))
                game.play('item:300701', 19366)
                hit = next(e for e in game.steps[-1]['trace']['events']
                           if e['kind'] == '攻击' and e['skill'] == 19366)
                self.assertEqual((hit['loss'], hit['reason']), (0, key))

    def test_switch_and_medicine_are_not_attribute_skill_uses(self):
        for uid, sid in SOURCES.items():
            for action in ('item:300750', 'switch:1'):
                with self.subTest(uid=uid, action=action):
                    game = duel(uid)
                    game.play(sid, action)
                    for u in game.battle.teams[1]:
                        self.assertNotIn('属性后攻击抑制', u.effects)
                        self.assertNotIn('星火抑制', u.effects)

    def test_late_use_waits_for_next_turn_and_purge_disarms(self):
        for uid in (3237, 4468, 3711):
            with self.subTest(uid=uid):
                game = duel(uid, slow=True)
                game.play(SOURCES[uid], 24780)
                b = game.battle
                u, v = b.front(0), b.front(1)
                self.assertNotIn('属性后攻击抑制', v.effects)
                key = '神灵涤荡' if uid == 3711 else '属性技反制'
                window = u.effects[key]
                self.assertEqual((window.start, window.stop), (2, 2 + skill_args(SOURCES[uid], 738, 2)[0]))
                self.assertTrue(b.purge(u))
                b.execute(v, 24779, True)
                self.assertNotIn('属性后攻击抑制', v.effects)

    def test_legacy_whole_invalidation_and_current_silence_compensation(self):
        for version in (4, 5):
            with self.subTest(version=version):
                b = duel(3711, 4422, version).battle
                u, v = b.front(0), b.front(1)
                # Isolate 738 from 2072's mismatched-type block and other
                # entries. An actual use, even on a miss, is a separate event.
                b.execute(u, 25442, True)
                v.give('封属', 1)
                self.assertTrue(b.execute(v, 28091, False).invalid)
                u.turn = v.turn = b.turn = 2
                u.memory['宁界之律'] = 0
                u.effects.pop('免异常', None)
                result = b.execute(v, 36141, True)
                self.assertEqual(result.invalid, version == 4)
                self.assertEqual(result.hit_muted, version == 5)
                self.assertEqual(result.damage, 0)
                self.assertEqual('沉默' in u.status, version == 4)


class Reprise(unittest.TestCase):
    def test_1909_repeats_once_after_normal_turn_ticks(self):
        for version in (4, 5):
            with self.subTest(version=version):
                b = Battle([dict(uid=3711, panel={'hp': 3000})],
                           [dict(uid=3056, panel={'hp': 9000})], audit=True, rules_version=version)
                u, v = b.front(0), b.front(1)
                u.hp = 1501
                b.execute(u, 38318, True)
                self.assertEqual(u.hp, 3000)
                u.hp = 2000
                u.temp['选择技能'] = v.temp['选择技能'] = True
                v.give('圣甲气魄', 1, 100)
                b._phase('回合结束')
                b.finish_conditions(with_hooks=True)
                self.assertEqual(u.hp, 3000 if version == 5 else 2900)
                if version == 5:
                    u.hp = 1000
                    b.finish_conditions(with_hooks=True)
                    self.assertLessEqual(u.hp, 1000)

    def test_exact_half_does_not_schedule_or_revive(self):
        for before, remaining in ((1500, 123), (1501, 0)):
            b = Battle([dict(uid=3711, panel={'hp': 3000})],
                       [dict(uid=3056, panel={'hp': 9000})], rules_version=5)
            u = b.front(0)
            u.hp = before
            b.execute(u, 38318, True)
            u.hp = remaining
            b.finish_conditions(with_hooks=True)
            self.assertEqual(u.hp, remaining)
