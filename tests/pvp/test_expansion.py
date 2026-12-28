"""New SeerAPI rows, disabled effects and strict legacy replay boundaries."""
from copy import deepcopy
import unittest

from pvp import catalog, terms, trial
from pvp.session import Match, resolve
from pvp.state import Unit
from pvp.trial_effects import covered
from tests.pvp.test_trial_session import record


class ExpandedSimulator(unittest.TestCase):
    def test_independent_snapshot_and_ownership(self):
        pool = catalog.data(experimental=True)
        extra = terms.expansion()
        original = terms.trial_table(ranked_only=True)
        self.assertEqual(extra['resource_hash'], original['resource_hash'])
        self.assertEqual((len(extra['pets']), len(extra['skills']), len(extra['souls'])), (45, 646, 58))
        self.assertEqual(set(pool) - set(map(int, original['pets'])), set(map(int, extra['pets'])))
        self.assertFalse(extra['pets'].keys() & original['pets'].keys())
        self.assertEqual({s for pet in extra['pets'].values() for s in pet['souls']}, set(map(int, extra['souls'])))
        self.assertEqual({k for k, row in extra['pets'].items() if not row['souls']}, {'12'})
        for key, pet in extra['pets'].items():
            uid = int(key)
            with self.subTest(uid=uid):
                self.assertNotIn(uid, catalog.data())
                self.assertEqual(resolve(pet['name'], experimental=True), uid)
                self.assertEqual(resolve(key, experimental=True), uid)
                self.assertEqual(list(pool[uid]['stats'].values()), pet['stats'])
                for s in pet['souls'] or [None]:
                    u = Unit(uid, 0, 0, soul=s, experimental=True)
                    self.assertEqual(u.soul, s)
                    if s is not None:
                        self.assertEqual(u.soul_eid, extra['souls'][str(s)][0])
                        self.assertIn(pet['name'], terms.explain('soul', s))
                    self.assertEqual(len(u.skills), 4 if uid == 12 else 5)
                    self.assertTrue(any(m.attack and m.power for m in u.skills.values()))

    def test_forms_advanced_fifths_and_no_invented_soul(self):
        duel = Match([3665, 12], [4762], experimental=True)
        a, b = (duel.battle.front(i) for i in (0, 1))
        self.assertEqual((a.name, a.element, a.soul, a.soul_eid), ('厉魇魔王·咤克斯', '邪灵神秘', 951, 1241))
        self.assertEqual(b.name, '湮灭之主·咤克斯')
        self.assertNotEqual(a.soul, b.soul)
        self.assertEqual(terms.soul_args(951, 1241, 8), (3, 3, 20, 20, 15, 10, 10, 3))
        self.assertTrue(a.skills[32300].fifth)
        self.assertIn('违·万劫不复', terms.explain('skill', 32300))
        self.assertEqual(trial.missing(3665, 32300), ('933', '910'))
        bird = duel.battle.teams[0][1]
        self.assertEqual((bird.soul, bird.soul_eid), (None, None))
        self.assertFalse(any(m.fifth for m in bird.skills.values()))
        with self.assertRaises(ValueError):
            Unit(12, 0, 0, soul=951, experimental=True)
        with self.assertRaises(ValueError):
            catalog.loadout(12, [*bird.skills, 32300], experimental=True)
        for soul, fifth, hp in ((917, 32102, 471), (1863, 37464, 475)):
            u = Unit(3623, 0, 0, soul=soul, experimental=True)
            self.assertEqual(u.maxhp, hp)
            self.assertTrue(u.skills[fifth].fifth)
        self.assertEqual({m['id'] for m in catalog.profile(3488, experimental=True)['skills'] if m['fifth']},
                         {31391, 38462, 38463})

    def test_expanded_signatures_do_not_inherit_unrelated_special_scripts(self):
        # Sharing a clause number does not establish the owner, arguments or timing.
        for sid, eid in ((24930, 190), (19893, 931), (30895, 1198), (38431, 1876),
                         (31928, 883), (32297, 921)):
            rows = terms.references()['skills'][str(sid)]
            index, = (i for i, (effect, _) in enumerate(rows) if effect == eid)
            self.assertFalse(covered(sid)[index], (sid, eid))
        self.assertEqual(covered(32300), (True, False, False))
        extra = terms.expansion()
        ids = {sid for p in extra['pets'].values() for sid, *_ in p['moves']}
        self.assertEqual(len(ids), 794)
        for sid in ids:
            self.assertEqual(len(covered(sid)), len(terms.references()['skills'][str(sid)]))
        for key, p in extra['pets'].items():
            for sid, *_ in p['moves']:
                flags = covered(sid)
                rows = terms.references()['skills'][str(sid)]
                expected = tuple(str(eid) for (eid, _), ok in zip(rows, flags, strict=True) if not ok)
                self.assertEqual(trial.missing(int(key), sid), expected)

    def test_legacy_banner_conversion_is_narrow_and_new_games_replay(self):
        old = '120 精灵试验对战 · 未实现的词条跳过，不计入正式评测。'
        match = Match([2724], [4950], experimental=True)
        match.play(*[match.battle.actions(i)[0] for i in (0, 1)])
        prior = record(match)
        prior['opening'][0] = old
        before = deepcopy(prior)
        loaded = Match.replay(prior, experimental=True)
        self.assertEqual(loaded.battle.snapshot(), match.battle.snapshot())
        self.assertEqual(prior, before)
        prior['opening'][1] += '篡改'
        with self.assertRaises(ValueError):
            Match.replay(prior, experimental=True)
        match = Match([12], [3665], experimental=True, limit=1)
        match.play(10008, 32300)
        new = record(match)
        self.assertEqual(Match.replay(new, experimental=True).battle.snapshot(), match.battle.snapshot())
        self.assertFalse(any('None' in line for line in new['opening']))
        new['opening'][0] = old
        with self.assertRaises(ValueError):
            Match.replay(new, experimental=True)
