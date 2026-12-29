"""Registry-level tests with actual trial entry, move and switching clocks."""
import unittest
from unittest.mock import patch

from pvp import Battle, registry, soul_group_a, trial_souls
from pvp.catalog import DEFAULT, data
from pvp.state import Cast
from pvp.terms import references


class SoulDispatch(unittest.TestCase):
    def test_all_registered_groups_are_unique_owned_and_versioned(self):
        ids = set()
        for group in trial_souls._GROUPS:
            self.assertFalse(ids.intersection(group.MARKS))
            for sid, (uid, eid, args, active, missing) in group.MARKS.items():
                with self.subTest(sid=sid):
                    self.assertNotIn(uid, DEFAULT)
                    self.assertNotIn(sid, trial_souls.partial_for(4))
                    self.assertIs(trial_souls._BY_SOUL[sid], group)
                    self.assertEqual(trial_souls.partial_for(5)[sid], trial_souls.Partial(*group.MARKS[sid]))
                    mark = trial_souls.PARTIAL[sid]
                    self.assertEqual((mark.owner, mark.eid, mark.expected), (uid, eid, args))
                    self.assertTrue(mark.active.strip() and mark.missing.strip())
                    self.assertIn(sid, {s['id'] for s in data(experimental=True)[uid]['souls']})
                    self.assertEqual([eid, list(args)], references()['souls'][str(sid)])
                    self.assertTrue(active.strip() and missing.strip())
            ids.update(group.MARKS)
        self.assertEqual(ids, set(trial_souls._BY_SOUL))

    def test_claimed_soul_does_not_authorize_a_different_owner_or_inactive_slot(self):
        b = Battle([2724, 3437], [3586], experimental=True)
        u, spare = b.teams[0]
        lookup = trial_souls.get_hook
        self.assertIs(lookup(b, u, 'enter'), soul_group_a.enter)
        self.assertIsNone(lookup(b, spare, 'enter'))
        self.assertIsNone(lookup(b, b.front(1), 'enter'))
        for obj, key, value in ((b, 'rules_version', 4), (b, 'experimental', False),
                                (u, 'uid', 3437), (u, 'soul_eid', 1035)):
            with patch.object(obj, key, value):
                self.assertIsNone(lookup(b, u, 'enter'))
        with patch.dict(references()['souls'], {'128': [349, [2, 2, 2]]}):
            with self.assertRaisesRegex(ValueError, '128'):
                lookup(b, u, 'enter')
        u.hp = 0
        self.assertIsNone(lookup(b, u, 'enter'))

    def test_immunity_and_actor_buff_do_not_leak_to_legacy_battles(self):
        for version in (4, 5):
            b = Battle([4942], [2724], experimental=True, rules_version=version)
            u, v = b.front(0), b.front(1)
            self.assertEqual(bool(v.value('固有免控')), version == 5)
            self.assertEqual(bool(b.inflict(u, v, '疲惫', chance=1)), version == 4)
            self.assertEqual('疲惫' in v.status, version == 4)

    def test_one_cast_arrives_at_each_owner_even_with_a_standard_opponent(self):
        for other in (2724, 3586):
            b = Battle([other], [dict(uid=3437, panel={'hp': 3000})], experimental=True)
            u, v = b.front(0), b.front(1)
            mid = next(s for s, m in u.skills.items() if m.attack)
            with patch.object(soul_group_a, 'opponent_used') as response, \
                    patch.object(soul_group_a, 'used') as own:
                c = b.execute(u, mid, True)
                response.assert_called_once_with(b, v, c)
                if other == 3586:
                    own.assert_not_called()
                else:
                    own.assert_called_once_with(b, c)

    def test_hit_suppression_leaves_soul_verdict_and_stale_cast_cannot_repeat_it(self):
        b = Battle([3437], [3586], experimental=True)
        u, v = b.front(0), b.front(1)
        skill = next(m for m in u.skills.values() if m.attack)
        c = Cast(u, v, skill, True, hit_muted=True)
        with patch.object(soul_group_a, 'verdict') as verdict:
            registry.move_hook(b, 'verdict', c, False)
            verdict.assert_called_once_with(b, c, False)
            u.entries += 1
            registry.move_hook(b, 'verdict', c, False)
            verdict.assert_called_once()
