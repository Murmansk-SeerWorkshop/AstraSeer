"""Hero's Light audit of fixed status probabilities. Dynamic cases stay open."""

import unittest
from unittest.mock import patch

from pvp import Battle, terms
from pvp.soul_group_d_middle import _LOW_CHANCE_11, _NO_LOW_CHANCE_11
from pvp.state import CURRENT_RULES
from tests.pvp import NEUTRAL


class HeroRoster(unittest.TestCase):
    def test_new_fixed_low_chance_counts_once(self):
        for ally in (3434, 3584, 3766, 3797, 3806, 3816, 3840, 4521, 4663, 4972):
            with self.subTest(uid=ally):
                b = Battle([4800, ally, NEUTRAL, 2724, 5000, 4677], [NEUTRAL], experimental=True, rules_version=11)
                u = b.front(0)
                self.assertEqual((u.memory['英雄之耀'], u.hp, u.maxhp), (3, 481, 481))
                self.assertGreater(b.teams[0][1].hp, 0)
        self.assertFalse(_LOW_CHANCE_11 & _NO_LOW_CHANCE_11)

    def test_fixed_but_unrelated_chances_and_no_soul(self):
        for slot in (0, 1):
            roster = [NEUTRAL, 3033, 4677, 4622, 4797]
            roster.insert(slot, 4800)
            b = Battle(roster, [NEUTRAL], experimental=True)
            u = b.teams[0][slot]
            self.assertEqual((u.memory.get('英雄之耀'), u.hp), (5, 508))

    def test_unconfirmed_dynamic_probabilities_and_legacy_stay_open(self):
        for ally, version in ((4946, 11), (3406, 11), (4657, 11), (4716, 11), (3532, 11), (3033, 10)):
            b = Battle([4800, ally, 5000], [NEUTRAL], experimental=True, rules_version=version)
            self.assertNotIn('英雄之耀', b.front(0).memory)
            self.assertTrue(any('特性分类待核' in line for line in b.log))


# Exercise the candidate on its own until the engine enables rule 14.
@patch('pvp.engine.CURRENT_RULES', max(CURRENT_RULES, 14))
class HeroExpansion(unittest.TestCase):
    @staticmethod
    def battle(version, *allies):
        # Two known positive marks make a third ally cross the zero-PP threshold.
        team = [4800, dict(uid=3711, soul=2072), 5000, *allies]
        return Battle(team, [dict(uid=2724, panel={'hp': 6000})], experimental=True,
                      seed=17, rules_version=version)

    def test_all_expansion_marks_by_equipped_owner_across_versions(self):
        # Pin the rule-13 groups and the 4c7b35c4 review independently of
        # the runtime classification sets. None means the opening was skipped.
        changes = {}
        for key, row in terms.expansion()['pets'].items():
            uid = int(key)
            for sid in row['souls']:
                with self.subTest(uid=uid, soul=sid):
                    layers = []
                    for version in (13, 14):
                        b = self.battle(version, dict(uid=uid, soul=sid))
                        self.assertEqual(b.teams[0][-1].soul, sid)
                        value = b.front(0).memory.get('英雄之耀')
                        self.assertEqual(any('跳过英雄之耀' in line for line in b.opening), value is None)
                        layers.append(value)
                    changes.setdefault(tuple(layers), set()).add((uid, sid))
        self.assertEqual({k: len(v) for k, v in changes.items()},
                         {(3, 3): 107, (1, 1): 10, (None, 3): 19, (None, 1): 3, (None, None): 7})
        self.assertEqual({sid for _, sid in changes[1, 1]},
                         {750, 885, 1081, 1091, 1113, 1733, 1867, 1936, 1952, 2173})
        self.assertEqual(changes[None, 1], {(3766, 1045), (3797, 1073), (4147, 1376)})
        self.assertEqual(changes[None, 3], {
            (3156, 497), (3396, 709), (3506, 819), (3592, 886), (3623, 917),
            (3631, 920), (3670, 956), (3716, 993), (3932, 1197), (3983, 1245),
            (4184, 1408), (4246, 1466), (4332, 1558), (4333, 1559), (4361, 1586),
            (4525, 1739), (4589, 1797), (4887, 2074), (4915, 2100),
        })
        self.assertEqual(changes[None, None], {
            (3564, 864), (3705, 984), (3763, 1043), (4001, 1257),
            (4657, 1859), (4716, 1920), (4938, 2133),
        })

    def test_mixed_party_and_same_owner_alternate_marks_at_three_layers(self):
        # 497 gives one layer. The two marks of 4147 contribute opposite signs.
        for sid, layers, hp in ((1376, 2, 468), (2110, 4, 495)):
            b = self.battle(14, dict(uid=3156, soul=497), dict(uid=4147, soul=sid))
            u = b.front(0)
            self.assertEqual((u.memory['英雄之耀'], u.hp, u.maxhp), (layers, hp, hp))
            self.assertEqual(b.priority(0, 38086), 3 + int(layers >= 3))
        # 864 and 912 share EID 1151. Only 864 still makes the entire opening uncertain.
        for sid, layers in ((864, None), (912, 3)):
            b = self.battle(14, dict(uid=3156, soul=497), dict(uid=4147, soul=1376),
                            dict(uid=3564, soul=sid))
            self.assertEqual(b.front(0).memory.get('英雄之耀'), layers)
            self.assertEqual(b.front(0).maxhp, 441 if layers is None else 481)
            self.assertEqual(b.priority(0, 38086), 3 if layers is None else 4)
            b.front(0).pp[38086] = 0
            self.assertEqual(38086 in b.actions(0), layers == 3)

    def test_rule_14_unlocks_only_the_three_inherent_moves_at_zero_pp(self):
        for mid in (38086, 29149, 29150):
            for version in (13, 14):
                with self.subTest(mid=mid, rules=version):
                    b = self.battle(version, dict(uid=3156, soul=497))
                    u = b.front(0)
                    u.pp[mid] = u.pp[38088] = 0
                    self.assertNotIn(38088, b.actions(0))
                    if version == 13:
                        self.assertNotIn(mid, b.actions(0))
                        with self.assertRaisesRegex(ValueError, '非法选择'):
                            b.step(mid, 17226)
                    else:
                        self.assertIn(mid, b.actions(0))
                        b.step(mid, 17226)
                        self.assertEqual(u.last_move, mid)
