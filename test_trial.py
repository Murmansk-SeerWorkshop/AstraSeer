"""Coverage and isolation of the opt-in 120-pet catalogue."""
import json
import unittest
from unittest.mock import patch

from pvp import Battle
from pvp.advice import rank
from pvp.catalog import DEFAULT, data, loadout, profile, skill
from pvp.session import Match, canonical
from pvp.state import Unit
from pvp.terms import ROOT, combat, explain, references, trigger_tag, trial_table
from pvp.trial import missing, skill_detail, skill_note, soul_note
from pvp.trial_effects import covered
from tools import audit_trial


class TrialReport(unittest.TestCase):
    def test_coverage_includes_separate_default_fifth_subset(self):
        lines = audit_trial.report().splitlines()
        self.assertIn('## 默认配招高频缺失词条', lines)
        trial = {uid: p for uid, p in data(experimental=True).items() if uid not in DEFAULT}
        defaults = [m for uid in trial for m in loadout(uid, experimental=True)]
        groups = {
            '默认配招': {m.id for m in defaults},
            '默认第五技能': {m.id for m in defaults if m.fifth},
            '全部可选招式': {m['id'] for p in trial.values() for m in p['skills']},
        }
        for label, ids in groups.items():
            total = sum(len(references()['skills'][str(sid)]) for sid in ids)
            done = sum(sum(covered(sid)) for sid in ids)
            row = f'| {label} | {len(ids)} | {done} / {total} | {total-done} | {done/total:.2%} |'
            self.assertIn(row, lines)

    def test_frequent_missing_counts_rows_once_per_skill_and_all_owners(self):
        rows = {'1': [[20, []], [20, []], [10, []], [30, []], [30, []], [30, []]],
                '2': [[20, []], [20, []], [10, []], [10, []], [10, []], [30, []], [40, []]],
                '3': [[40, []]] * 4}
        flags = {1: (False,) * 6, 2: (False,) * 5 + (True, False), 3: (False,) * 4}
        owners = {1: {1, 2}, 2: {1}, 3: {3}}
        with patch.object(audit_trial, 'references', return_value={'skills': rows}), \
             patch.object(audit_trial, 'covered', side_effect=flags.__getitem__):
            ranked = audit_trial.frequent_missing(owners, {2})
        self.assertEqual(ranked, [(40, 5, 1, 2), (10, 4, 3, 2), (20, 4, 2, 2)])


class TrialPool(unittest.TestCase):
    def test_standard_does_not_silently_accept_a_trial_unit(self):
        for marker in (1, 'true', None, []):
            with self.assertRaises(ValueError):
                Battle([4586], [4950], experimental=marker)
        with self.assertRaises(ValueError):
            Battle([dict(uid=4586, experimental=True)], [4950])
        with self.assertRaises(ValueError):
            Battle([4586], [4950])
        with self.assertRaises(ValueError):
            Unit(4586, 0, 0)
        self.assertEqual(len(data()), 24)
        self.assertEqual(len(data(experimental=True)), 120)
        self.assertEqual(set(data()), set(DEFAULT))
        self.assertNotIn(4586, DEFAULT)

    def test_membership_panels_and_effect_order(self):
        chart = json.loads((ROOT / 'facts.json').read_text(encoding='utf8'))
        table = trial_table()
        pool = data(experimental=True)
        self.assertEqual(list(pool), [r['id'] for r in chart])
        self.assertEqual(sum(len(p['souls']) for p in pool.values()), 155)
        self.assertFalse(set(combat()['skills']) & set(table['skills']))
        known = set()
        for uid, row in pool.items():
            source = table['pets'][str(uid)]
            self.assertEqual({s['id'] for s in row['souls']}, set(source['souls']))
            self.assertEqual(len(row['skills']), len(source['moves']))
            for sid, fifth, _, _ in source['moves']:
                m = skill(uid, sid, experimental=True)
                self.assertEqual(m.fifth, fifth)
                known.add(sid)
                self.assertNotIn(str(sid), references()['conflicts'])
                if uid in DEFAULT:
                    continue
                raw = references()['skills'][str(sid)]
                self.assertEqual(len(covered(sid)), len(raw))
                self.assertEqual(len(table['hints'].get(str(sid), [])), len(raw))
                for eid, _ in raw:
                    self.assertIn(trigger_tag(eid), ('iconHit', 'iconInherent', 'iconComp', 'unmarked'))
                self.assertEqual(bool(skill_note(uid, sid)), bool(skill_detail(uid, sid)))
        self.assertEqual(len(known), 1972)
        self.assertIn('冲突', explain('skill', 38236))
        with self.assertRaises(ValueError):
            skill(4861, 38236, experimental=True)

    def test_every_default_team_has_an_attack_and_checked_fifth(self):
        for uid, row in data(experimental=True).items():
            for s in row['souls']:
                with self.subTest(uid=uid, soul=s['id']):
                    u = Unit(uid, 0, 0, soul=s['id'], experimental=True)
                    self.assertEqual(len(u.skills), 4 if uid == 2724 else 5)
                    self.assertTrue(any(m.attack and m.power for m in u.skills.values()))
                    self.assertEqual(sum(m.fifth for m in u.skills.values()), int(uid != 2724))
                    self.assertEqual(bool(soul_note(uid, u.soul)), uid not in DEFAULT)
                    self.assertEqual(u.soul_eid, references()['souls'][str(s['id'])][0])
                    if uid in DEFAULT:
                        self.assertEqual(u.skills, Unit(uid, 0, 0, soul=s['id']).skills)

    def test_two_owners_of_same_eid_do_not_receive_another_soul(self):
        for s in (752, 1209):
            b = Battle([dict(uid=3437, soul=s)], [4586], experimental=True, audit=True)
            self.assertEqual((b.front(0).soul, b.front(0).soul_eid), (s, 1035))
            self.assertTrue(any(f'魂印 {s}' in line for line in b.opening))
            self.assertFalse(any('hook' in item for item in b.timeline))

    def test_explicit_skips_are_visible_in_trace_and_query(self):
        b = Battle([4586], [2724], experimental=True, audit=True)
        u = b.front(0)
        detail = skill_detail(4586, 37005)
        self.assertIn('2094', detail)
        self.assertIn('真实伤害', detail)
        self.assertIn('未实现', explain('skill', 37005))
        self.assertIn('未实现', explain('soul', u.soul))
        self.assertIn('星界圣令', explain('skill', 38525))
        self.assertTrue(b.execute(u, 37005, True))
        self.assertTrue(any('2094' in line and '跳过' in line for line in b.log))
        self.assertTrue(any('2094' in r.get('skipped', []) for r in b.ledger.report(b)['rules']))
        self.assertIn('2094', missing(4586, 37005))

    def test_no_fifth_and_evaluation_isolation(self):
        from pvp import blade, sand
        m = Match([2724, 4586], [4903, 4354], experimental=True)
        b = m.battle
        u, v = b.front(0), b.front(1)
        self.assertIsNone(sand.fifth_factor(u, v))
        self.assertEqual(blade.pp_gap(v, u), 0)
        snapshot = canonical([b.snapshot(), b.ledger.report(b), b.rng.draws, b.timeline])
        self.assertTrue(rank(b, 0))
        self.assertEqual(snapshot, canonical([b.snapshot(), b.ledger.report(b), b.rng.draws, b.timeline]))
        with self.assertRaises(ValueError):
            loadout(2724, (*u.skills, 38567), experimental=True)
        self.assertNotIn('trial_presets', profile(4950))
