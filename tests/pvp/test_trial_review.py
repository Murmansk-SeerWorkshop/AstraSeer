"""Rule 11. Per-owner state, action timing and replacement tests."""

import unittest
from unittest.mock import patch

from pvp import Battle, registry
from pvp.session import Match, describe
from pvp.catalog import loadout, skill, scaled
from pvp.trial import missing
from pvp.state import CURRENT_RULES, Cast
from tests.pvp.test_trial_session import record
from tests.pvp import NEUTRAL


def setup(uid, mid, active=True, foe=NEUTRAL):
    bar = [m.id for m in loadout(uid, experimental=True)]
    if mid not in bar:
        bar[4 if skill(uid, mid, experimental=True).fifth else 0] = mid
    b = Battle(
        [dict(uid=uid, moves=bar)],
        [dict(uid=foe, panel={'hp': 4000}), 2724],
        experimental=True,
        seed=31,
        audit=True,
        review_terms=[mid] if active else None,
    )
    u, v = b.front(0), b.front(1)
    return b, Cast(u, v, u.skills[mid], True, power=u.skills[mid].power)


class Disputed(unittest.TestCase):
    def test_opt_in_per_owner_per_move_with_replay_isolation(self):
        from pvp.trial_review import CASES

        for mid, (uid, eid, args) in CASES.items():
            self.assertIn(str(eid), missing(uid, mid))
            b, c = setup(uid, mid)
            self.assertIn('待核假设', describe(b, 0, mid))
            other, _ = setup(uid, mid, False)
            self.assertIn('未实现', describe(other, 0, mid))
            self.assertNotIn('review_terms', other.snapshot())
        for version, exp, ids in (
            (10, True, [36391]),
            (11, False, [36391]),
            (11, True, [36391, 36391]),
            (11, True, [1234]),
            (11, True, [36391.0]),
        ):
            with self.assertRaises(ValueError):
                Battle([4950], [4950], experimental=exp, rules_version=version, review_terms=ids)
        game = Match([4468], [NEUTRAL], experimental=True, review_terms=[36391])
        game.play(36391, 10008)
        saved = record(game)
        self.assertEqual(saved, record(Match.replay(saved, experimental=True)))
        self.assertFalse(any('已跳过' in t and '1767' in t for t in saved['steps'][0]['events']))

    def test_projection_does_not_write_defense(self):
        from pvp.attack_rules import stats

        for mid, uid in ((36391, 4468), (37124, 4604)):
            for active in (False, True):
                b, c = setup(uid, mid, active)
                key = 'spd' if c.move.special else 'def'
                v = c.target
                v.stages[key] = 2
                registry.prepare(b, c)
                n = stats(c, 'spa' if c.move.special else 'atk', key)[1]
                self.assertEqual(n, scaled(v.base[key], -2 if active else 2))
                self.assertEqual(v.stages[key], 2)

    @patch('pvp.engine.CURRENT_RULES', max(CURRENT_RULES, 14))
    def test_37124_execution_respects_orders_and_opt_in_projection(self):
        """手动设置未来指令，仅核对模拟器的两条结算路径，不能作为正式服证据。"""
        owner = dict(uid=4604, soul=1809, moves=(37124, 28599, 28598, 37113, 37114))
        foe = dict(uid=3716, panel={'hp': 6000, 'def': 232})
        for version in (13, 14):
            for orders, default_defense in enumerate((464, 464, 232, 232)):
                for opted in (False, True):
                    with self.subTest(version=version, orders=orders, opted=opted):
                        b = Battle([owner], [foe], seed=17, experimental=True, audit=True,
                                   rules_version=version, review_terms=[37124] if opted else None)
                        b.start()
                        u, v = b.front(0), b.front(1)
                        u.memory['未来指令'] = orders
                        v.stages['def'] = 2
                        c = b.execute(u, 37124, True)
                        self.assertFalse(c.crit)
                        self.assertEqual(c.ignore_positive_defense, orders >= 2)
                        report = b.ledger.report(b)
                        attack, = (e for e in report['events'] if e['kind'] == '攻击')
                        self.assertEqual(attack['formula']['defense'], 116 if opted else default_defense)
                        self.assertEqual((v.stages['def'], v.stat('def')), (2, 464))
                        reviews = [r['seerapi'] for r in report['rules'] if r.get('review')]
                        self.assertEqual(reviews, [[dict(effect_id=1767, args=[0])]] if opted else [])
                        skipped = any('1767' in r.get('skipped', ()) for r in report['rules'])
                        self.assertEqual(skipped, not opted)

    def test_drain_next_at_cap_does_not_fake_a_vanish(self):
        b, c = setup(4712, 37742)
        for _ in range(7):
            b.resolve_hit(c)
        self.assertEqual(b.party[1]['后继体力上限削减'], 100)
        b.switch(1, 1)
        self.assertEqual((b.front(1).maxhp, b.front(1).hp), (1, 1))
        self.assertNotIn('后继体力上限削减', b.party[1])

    def test_two_separate_verdict_assumptions_and_suppression(self):
        for mid, uid in ((38275, 4872), (38625, 13311)):
            for muted in (True, False):
                b, c = setup(uid, mid)
                c.hit_muted = muted
                v = c.target
                v.give('见证', 2)
                v.stages['spe'] = 2
                registry.move_hook(b, 'verdict', c, False)
                self.assertEqual(bool(v.value('见证')), muted)
                self.assertEqual(bool(v.stage('spe')), muted)

    def test_ice_does_not_bypass_the_unrelated_damage_reduction(self):
        losses = []
        for opted in (False, True):
            b, c = setup(4000, 29371, opted, 3886)
            b.turn = 2
            c.user.memory['红伤回合1'] = 1
            c.user.memory['红伤攻击1'] = 0
            b.party[0]['肃霜之禁'] = 1
            before = c.target.hp
            b.resolve_hit(c)
            losses.append(before - c.target.hp)
        self.assertEqual(losses[0], 1)
        self.assertGreater(losses[1], 1)
        self.assertLess(losses[1], 170)
