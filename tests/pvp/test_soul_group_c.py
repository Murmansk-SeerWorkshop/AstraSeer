"""Contracts for the rule 5 soul callbacks, independent of central registration."""
import unittest

from pvp import catalog, soul_group_c as group, trial, trial_souls
from pvp.advice import fork
from pvp.engine import Battle
from pvp.soul_terms import _verified
from pvp.state import Cast
from pvp.trace import capture


MARK_IDS = {
    1588, 2080, 1601, 1638, 2085, 1678, 1716, 1745, 1764, 1791, 1805,
    1806, 1824, 1829, 1839, 1841, 1845, 1847, 1898, 1901, 1940,
}


def arena(soul, *, reserves=()):
    # Skip the new opening hooks, including after the central registry is wired.
    owner = dict(uid=group.MARKS[soul][0], soul=soul, panel={'hp': 2000})
    b = Battle([owner, *reserves], [dict(uid=2724, panel={'hp': 2000}), 3507],
               experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def attack(u, v):
    move = next(m for m in u.skills.values() if m.attack)
    return Cast(u, v, move, True, power=move.power, damage=100)


def observed(b):
    return (b.snapshot(), b.rng.getstate(), b.log[:], capture(b),
            [dict(u.temp) for team in b.teams for u in team])


class GroupCContracts(unittest.TestCase):
    def test_reviewed_owners_eids_arguments_and_scope(self):
        self.assertEqual(set(group.MARKS), MARK_IDS)
        self.assertEqual(len({row[0] for row in group.MARKS.values()}), 19)
        for mark, (uid, eid, args, active, missing) in group.MARKS.items():
            with self.subTest(mark=mark):
                self.assertNotIn(uid, catalog.DEFAULT)
                self.assertIn((mark, eid), {(s['id'], s['effect_id'])
                                            for s in trial.roster()[uid]['souls']})
                self.assertEqual(_verified(mark, eid, args), args)
                self.assertTrue(active.strip() and missing.strip())
                for version in range(1, 5):
                    self.assertNotIn(mark, trial_souls.partial_for(version))
        self.assertEqual(group.MARKS[1588][:3], (4364, 1950, (100, 120, 1)))
        self.assertEqual(group.MARKS[2080][:3], (4364, 1950, (101, 120, 1)))
        self.assertEqual(group.MARKS[1601][:3], (4377, 1964, ()))

    def test_all_move_previews_are_pure_and_integer_valued(self):
        for mark in MARK_IDS:
            with self.subTest(mark=mark):
                b, u, v = arena(mark)
                group.enter(b, u, v)
                group.start(b, u, v)
                before = observed(b)
                for mid in u.skills:
                    bonus = group.priority_bonus(b, u, mid)
                    self.assertIs(type(bonus), int)
                    self.assertEqual(group.priority_bonus(b, u, mid), bonus)
                self.assertEqual(group.priority_bonus(b, u, -1), 0)
                self.assertEqual(observed(b), before)

    def test_group_never_dispatches_another_mark_or_an_inactive_owner(self):
        b, u, v = arena(1829, reserves=(4377,))
        for obj, field, invalid in (
                (b, 'rules_version', 4), (b, 'experimental', False),
                (u, 'trial_only', False), (u, 'uid', 4377),
                (u, 'soul', 1014), (u, 'soul_eid', 2216), (u, 'hp', 0)):
            with self.subTest(field=field):
                original = getattr(obj, field)
                setattr(obj, field, invalid)
                before = observed(b)
                group.start(b, u, v)
                self.assertEqual(observed(b), before)
                setattr(obj, field, original)
        b.switch(0, 1)
        before = observed(b)
        group.start(b, u, v)
        self.assertEqual(observed(b), before)

    def test_each_subgroup_reaches_the_engine_primitives(self):
        b, u, v = arena(1601)
        group.enter(b, u, v)
        u.hp = 100
        group.finish(b, u, v)
        self.assertEqual(u.hp, 400)
        b, u, v = arena(1829)
        group.start(b, u, v)
        self.assertIn('烧伤', v.status)
        b, u, v = arena(1898)
        u.hp = 100
        group.after_turn(b, u, v)
        self.assertEqual(u.hp, 450)

    def test_ophelia_transformation_cannot_leak_out_of_an_advice_fork(self):
        for mark, power in ((1901, 0), (1940, 160)):
            with self.subTest(mark=mark):
                b, u, _ = arena(mark)
                before = u.skills[28886]
                branch = fork(b, 100)
                group.enter(branch, branch.front(0), branch.front(1))
                transformed = branch.front(0).skills[28886]
                self.assertTrue(transformed.attack and transformed.special)
                self.assertEqual(transformed.power, power)
                self.assertIs(u.skills[28886], before)
                self.assertFalse(u.skills[28886].attack)

    def test_verdict_is_not_an_on_hit_skill_clause(self):
        b, u, v = arena(1805)
        group.enter(b, u, v)
        u.hp = 100
        c = attack(u, v)
        c.hit_muted = True
        c.invalid = True
        group.verdict(b, c, False)
        self.assertEqual(u.hp, 100)
        c.invalid = False
        group.verdict(b, c, False)
        self.assertEqual(u.hp, 600)
        self.assertEqual(b.party[u.side]['免异常次数'], 1)

        b, u, v = arena(1791)
        c = Cast(u, v, u.skills[37005], True, hit_muted=True)
        v.hp = 0
        group.verdict(b, c, True)
        self.assertEqual(u.maxhp, 1600)

    def test_short_soul_grants_do_not_shorten_existing_effects(self):
        b, u, v = arena(2085)
        for name in ('免攻击', '穿限'):
            u.give(name, 4)
        outgoing, incoming = attack(u, v), attack(v, u)
        incoming.damage = outgoing.damage = 250
        group.opponent_used(b, u, incoming)
        group.used(b, outgoing)
        for name in ('免攻击', '穿限'):
            self.assertEqual(u.effects[name].stop, 5)
        b, u, v = arena(1588)
        group.enter(b, u, v)
        v.give('失先', 3)
        group.opponent_used(b, u, attack(v, u))
        self.assertEqual(v.effects['失先'].stop, 4)
        self.assertTrue(v.value('失先'))

    def test_opponent_used_dispatches_the_defender_and_rejects_old_entries(self):
        b, u, v = arena(1824, reserves=(4377,))
        u.hp = 1200
        c = attack(v, u)
        group.opponent_used(b, u, c)
        self.assertEqual((u.hp, v.hp), (1500, 1700))
        self.assertEqual(v.memory['窥目'], 1)
        b.switch(0, 1)
        b.switch(0, 0)
        before = observed(b)
        group.opponent_used(b, u, c)
        self.assertEqual(observed(b), before)

    def test_departed_target_and_returning_caster_ignore_old_cast(self):
        b, u, v = arena(1824, reserves=(4377,))
        c = attack(u, v)
        b.switch(1, 1)
        before = observed(b)
        group.used(b, c)
        self.assertEqual(observed(b), before)
        b.switch(1, 0)
        group.used(b, c)
        self.assertNotIn('窥目', v.memory)
        c = attack(u, v)
        b.switch(0, 1)
        b.switch(0, 0)
        before = observed(b)
        group.used(b, c)
        self.assertEqual(observed(b), before)


if __name__ == '__main__':
    unittest.main()
