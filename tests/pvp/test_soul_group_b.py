"""Group B's public interface, without modifying the central trial registry."""
import unittest

from pvp import Battle, soul_group_b as group
from pvp.catalog import DEFAULT
from pvp.soul_terms import _verified
from pvp.state import Cast


MARK_IDS = (1016, 1120, 1620, 1155, 1971, 1165, 1959, 1203, 1241, 1204, 1834,
            1218, 1730, 1246, 1253, 2176, 2098, 1260, 2121, 1356, 2051, 1357,
            1389, 1409, 2028, 1410, 1438, 1992, 2139, 1499, 1509, 1555, 1735, 1569)


def fixture(sid, version=5):
    uid = group.MARKS[sid][0]
    # Construct using a historical, inactive version to bypass any installed
    # rule-5 opening hooks. Keep the callback checks independent of integration.
    b = Battle([dict(uid=uid, soul=sid), 2724], [2724, 3741],
               experimental=True, rules_version=min(version, 4), audit=True)
    b.rules_version = version
    return b, b.front(0), b.front(1)


class GroupB(unittest.TestCase):
    def test_owners_signatures_and_pure_previews(self):
        self.assertEqual(set(group.MARKS), set(MARK_IDS))
        self.assertEqual(len({m[0] for m in group.MARKS.values()}), 22)
        for sid in MARK_IDS:
            with self.subTest(mark=sid):
                uid, eid, args, active, missing = group.MARKS[sid]
                self.assertNotIn(uid, DEFAULT)
                self.assertTrue(active and missing)
                self.assertEqual(_verified(sid, eid, args), args)
                b, u, v = fixture(sid)
                self.assertEqual((u.uid, u.soul_eid), (uid, eid))
                group.enter(b, u, v)
                group.start(b, u, v)
                before = b.snapshot(), b.rng.getstate(), list(b.log), dict(u.temp)
                for mid in u.skills:
                    value = group.priority_bonus(b, u, mid)
                    self.assertIs(type(value), int)
                    self.assertEqual(value, group.priority_bonus(b, u, mid))
                self.assertEqual(group.priority_bonus(b, u, -1), 0)
                self.assertEqual(before, (b.snapshot(), b.rng.getstate(), b.log, dict(u.temp)))

    def test_every_old_version_and_non_trial_are_inert(self):
        for sid in MARK_IDS:
            for version in range(1, 5):
                with self.subTest(mark=sid, version=version):
                    self.assert_inert(*fixture(sid, version))
        b = Battle([4950], [4766], rules_version=5)
        self.assert_inert(b, b.front(0), b.front(1))

    def assert_inert(self, b, u, v):
        m = next(m for m in u.skills.values() if m.attack)
        other = next(m for m in v.skills.values() if m.attack)
        c = Cast(u, v, m, True, damage=301)
        before = b.snapshot(), b.rng.getstate(), list(b.log), dict(u.temp)
        group.enter(b, u, v)
        group.start(b, u, v)
        self.assertEqual(group.priority_bonus(b, u, m.id), 0)
        group.prepare(b, c)
        group.after_attack(b, c)
        group.used(b, c)
        group.opponent_used(b, u, Cast(v, u, other, False, damage=301))
        group.finish(b, u, v)
        group.after_turn(b, u, v)
        self.assertEqual((c.crit, c.multiplier), (False, 1))
        self.assertEqual(before, (b.snapshot(), b.rng.getstate(), b.log, dict(u.temp)))

    def test_wrong_mark_owner_eid_inactive_or_fallen(self):
        for key, value in (('uid', 4258), ('soul', 1482), ('soul_eid', 0),
                           ('trial_only', False), ('hp', 0)):
            b, u, v = fixture(1569)
            setattr(u, key, value)
            self.assert_inert(b, u, v)
        b, u, v = fixture(1569)
        b.index[0] = 1
        self.assert_inert(b, u, v)

    def test_cast_belongs_to_exact_entry_and_original_target(self):
        b, u, v = fixture(2139)
        c = Cast(u, v, u.skills[35285], True, damage=300)
        b.index[1] = 1
        group.used(b, c)
        self.assertFalse(v.effects or b.front(1).effects)
        self.assertEqual(v.hp, v.maxhp)
        b.index[1] = 0
        v.entries += 1
        group.used(b, c)
        self.assertFalse(v.effects)
        v.entries -= 1
        u.entries += 1
        group.used(b, c)
        self.assertFalse(v.effects)
        group.used(b, Cast(u, v, c.move, True, damage=300))
        self.assertEqual((v.value('封属'), v.hp), (1, v.maxhp-120))

    def test_opponent_attack_targets_exact_entry_and_zero_damage_is_still_use(self):
        b, u, v = fixture(2139)
        move = next(m for m in v.skills.values() if m.attack)
        b.pp(u, -99)
        stale = Cast(v, u, move, False, missed=True)
        u.entries += 1
        group.opponent_used(b, u, stale)
        group.after_turn(b, u, v)
        self.assertFalse(any(u.pp.values()))
        group.opponent_used(b, u, Cast(v, u, move, False, invalid=True))
        group.after_turn(b, u, v)
        self.assertEqual(u.pp[35285], 8)
