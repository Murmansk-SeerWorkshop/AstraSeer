"""Signed rule-11 clauses, including the difference between raw and net loss."""

import unittest
from unittest.mock import patch

from pvp import trial_effects as effects, attack_rules
from pvp.state import Cast
from tests.pvp.test_december_effects import fixture, supported
from tests.pvp.test_trial_locks import duel


class FormulaChecks(unittest.TestCase):
    def test_qiling_stamp_uses_either_critical_or_pp(self):
        for layers in (0, 1, 3):
            b, c = fixture(3986, 33893)
            v = c.target
            v.memory['神印'] = layers
            before = sum(n > 0 for n in v.pp.values())
            effects.prepare(b, c)
            self.assertEqual(c.crit, not layers)
            self.assertEqual(sum(n > 0 for n in v.pp.values()), before - layers)
        b, c = fixture(3986, 27021)
        c.target.memory['神印'] = 1
        effects.hit(b, c)
        self.assertEqual(set(c.user.stages.values()), {2})

    def test_qiling_fifth_uses_raw_threshold_and_an_exile(self):
        b = duel(3986)
        u, v = b.front(0), b.front(1)
        ally = b.teams[1][1]
        c = Cast(u, v, u.skills[33894], True, raw=250, damage=5)
        ally.marks['放逐操作回合'] = b.turn + 1
        before, second = dict(v.pp), dict(ally.pp)
        effects.hit(b, c)
        self.assertEqual(v.hp, v.maxhp - 120)
        self.assertEqual(v.pp, before)
        self.assertEqual(ally.pp, {k: max(0, n - 1) for k, n in second.items()})
        ally.marks.clear()
        c.raw = 350
        effects.hit(b, c)
        self.assertEqual(v.hp, v.maxhp - 120)
        self.assertEqual(v.pp, {k: max(0, n - 1) for k, n in before.items()})

    def test_element_hit_reads_current_hp_not_panel(self):
        b, c = fixture(4717, 28941)
        u, v = c.user, c.target
        u.hp, v.hp = 300, 240
        with patch.object(b, 'element_damage', return_value=1) as packet:
            effects.hit(b, c)
        self.assertEqual(packet.call_args.args, (u, v, 60, '虚空'))

    def test_highest_offense_preserves_different_stages(self):
        b, c = fixture(4749, 37882)
        u = c.user
        u.stages['spa'], u.stages['atk'] = 6, -4
        self.assertEqual(attack_rules.stats(c, 'atk', 'def', rules_version=11)[0], u.stat('spa'))
        self.assertEqual(attack_rules.stats(c, 'atk', 'def', rules_version=10)[0], u.stat('atk'))

    def test_huang_spends_and_responds_only_to_highest_attack_pp(self):
        b, c = fixture(4971, 38662)
        u, v = c.user, c.target
        u.charges['洞天机'] = 2
        effects.hit(b, c)
        self.assertEqual((u.charges['洞天机'], u.value('变天机')), (0, 1))
        self.assertEqual(u.effects['变天机'].stop, u.turn + 3)
        b.party[0]['天机'] = 5
        atks = sorted([m for m in u.skills.values() if m.attack], key=lambda m: u.pp[m.id])
        u.pp[atks[0].id] = 1
        for move, n in ((atks[0], 5), (atks[-1], 3)):
            b.trigger('use', u, Cast(u, v, move, True))
            self.assertEqual(b.party[0]['天机'], n)
        self.assertIn('害怕', v.status)
        self.assertTrue(v.value('天机禁攻伤'))

    def test_no_backfill_in_rule_10(self):
        for mid, effect in (
            (33893, 1532),
            (33894, 1533),
            (33894, 1534),
            (27021, 1536),
            (38433, 1956),
            (38433, 1680),
            (28941, 2253),
            (38662, 2624),
            (37882, 2220),
            (38245, 768),
            (38245, 2404),
            (36790, 1070),
        ):
            with self.subTest(mid=mid, effect=effect):
                self.assertFalse(supported(mid, effect, 10))
                self.assertTrue(supported(mid, effect))
