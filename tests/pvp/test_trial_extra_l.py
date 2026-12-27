"""Public provider contract, legacy isolation and joint checks for rule 5 group L."""
from dataclasses import replace
import unittest

from pvp import Battle, trial_extra_l as extra
from pvp.catalog import DEFAULT
from pvp.state import Cast
from pvp.terms import references, trial_table, trigger_tag


def isolated(uid, sid, *, opponent=4422, hp=1500, enemy_panel=None, soul=None, **options):
    # Start without the rules-5 entry and first-turn passives. The joint
    # mechanism tests below use genuine rule 5 from the very first entry.
    b = Battle([dict(uid=uid, soul=soul, panel={'hp': hp})],
               [dict(uid=opponent, panel=enemy_panel or {'hp': hp})],
               experimental=True, rules_version=4, seed=2, audit=True)
    b.rules_version = 5
    u, v = b.front(0), b.front(1)
    m = u.skills[sid]
    return b, Cast(u, v, m, True, power=m.power, **options)


class Provider(unittest.TestCase):
    def test_real_trial_sources_have_exact_parameters_and_complete_phases(self):
        trial = {sid for uid, pet in trial_table()['pets'].items() if int(uid) not in DEFAULT
                 for sid, *_ in pet['moves']}
        bound = set()
        for key, rows in references()['skills'].items():
            sid = int(key)
            for eid, raw in rows:
                if eid not in extra.TAGS:
                    continue
                args = tuple(raw)
                plan = extra.compile_clause(sid, eid, args)
                if sid not in trial:
                    self.assertIsNone(plan)
                    continue
                with self.subTest(sid=sid, eid=eid):
                    self.assertEqual(extra.TAGS[eid], trigger_tag(eid))
                    phases = (plan,) if isinstance(plan, str) else plan
                    self.assertIsInstance(phases, tuple)
                    self.assertTrue(phases)
                    self.assertEqual(len(phases), len(set(phases)))
                    for phase in phases:
                        self.assertTrue(callable(getattr(extra, phase)))
                    if extra.TAGS[eid] == 'iconHit':
                        self.assertTrue({'hit', 'prepare', 'verdict'}.intersection(phases))
                    bound.add((sid, eid))
                    for bad in (raw, args+(0,), tuple(map(float, args)) if args else (True,)):
                        self.assertIsNone(extra.compile_clause(sid, eid, bad))
                    self.assertIsNone(extra.compile_clause(key, eid, args))
                    self.assertIsNone(extra.compile_clause(sid, float(eid), args))
                    self.assertIsNone(extra.compile_clause(-1, eid, args))
        self.assertEqual({eid for _, eid in bound}, set(extra.TAGS))
        self.assertEqual((len(bound), len({sid for sid, _ in bound})), (37, 27))

    def test_refuse_incomplete_composite_and_other_source_combinations(self):
        for row in ((35442, 1739, ()), (37358, 2155, ()), (29270, 2408, ()),
                    (38515, 2566, ()), (38662, 2624, ()), (38664, 2626, ()),
                    (28212, 1901, (True, 3)), (38663, 2630, (100, 31, 100))):
            self.assertIsNone(extra.compile_clause(*row), row)

    def test_old_versions_and_standard_owners_never_run_trial_callbacks(self):
        for version in range(1, 5):
            b = Battle([4468], [4422], experimental=True, rules_version=version)
            u, v = b.front(0), b.front(1)
            u.charges['永昌玺'] = 3
            before = b.snapshot(), b.rng.getstate()
            self.assertEqual(extra.priority(b, u, 36386, 1899, ()), 0)
            self.assertFalse(extra.hit(b, Cast(u, v, u.skills[28212], True), 1902, (2,)))
            self.assertFalse(extra.prepare(b, Cast(u, v, u.skills[36391], True), 1905, ()))
            self.assertEqual((b.snapshot(), b.rng.getstate()), before)
        b, c = isolated(4468, 28212)
        v = c.target
        v.skills[c.id] = c.move
        self.assertFalse(extra.hit(b, Cast(v, c.user, c.move, True), 1902, (2,)))
        self.assertFalse(v.charges['永昌玺'])

    def test_ordered_28212_spends_old_count_on_boost_new_count_on_drain(self):
        b, c = isolated(4468, 28212)
        u, v = c.user, c.target
        u.hp, u.charges['永昌玺'] = 500, 2
        for eid, args in references()['skills'][str(c.id)]:
            if eid in extra.TAGS:
                self.assertTrue(extra.hit(b, c, eid, tuple(args)))
        self.assertEqual(set(u.stages.values()), {1})
        self.assertEqual((u.charges['永昌玺'], u.hp, v.hp), (4, 942, 1058))

    def test_multiphase_gates_are_pure_until_a_real_hit_and_cast_local_afterwards(self):
        b, c = isolated(4644, 37357)
        u, v = c.user, c.target
        args = b, u, v, c.id, 2152, ()
        for fields in (dict(invalid=True), dict(missed=True), dict(hit_muted=True), dict(first=False)):
            other = replace(c, **fields)
            self.assertFalse(extra.prepare(b, other, 2152, ()))
            self.assertEqual(extra.damage_bonus(*args, other), 0)
        self.assertEqual(extra.damage_bonus(*args, c), 0)
        self.assertTrue(extra.prepare(b, c, 2152, ()))
        before = b.snapshot(), b.rng.getstate(), vars(c).copy()
        self.assertEqual([extra.damage_bonus(*args, c) for _ in range(2)], [.5, .5])
        self.assertEqual((b.snapshot(), b.rng.getstate(), vars(c)), before)
        self.assertEqual(extra.damage_bonus(*args, replace(c)), 0)
        v.entries += 1
        self.assertEqual(extra.damage_bonus(*args, c), 0)
        v.entries -= 1
        b.turn += 1
        self.assertEqual(extra.damage_bonus(*args, c), 0)
        b.turn -= 1
        del u.skills[c.id]
        self.assertEqual(extra.damage_bonus(*args, c), 0)

    def test_fifth_cost_cannot_be_paid_from_a_later_turn(self):
        b, c = isolated(2987, 19103)
        c.user.memory['神耀能量'] = 3
        self.assertTrue(extra.prepare(b, c, 862, (50,)))
        b.turn += 1
        self.assertFalse(extra.hit(b, c, 862, (50,)))
        self.assertEqual(c.user.memory['神耀能量'], 3)

    def test_muted_cast_only_keeps_inherent_preparation_or_bypass(self):
        b, c = isolated(4468, 36391, hit_muted=True)
        u, v = c.user, c.target
        u.charges['永昌玺'] = 3
        self.assertTrue(extra.prepare(b, c, 1905, ()))
        self.assertEqual(c.ignore_defense, 37)
        other = Cast(u, v, u.skills[28212], True, hit_muted=True)
        self.assertFalse(extra.hit(b, other, 1902, (2,)))
        other.bypass = True
        self.assertTrue(extra.hit(b, other, 1902, (2,)))
        self.assertEqual(u.charges['永昌玺'], 5)


class LiveFront(unittest.TestCase):
    def test_38662_reverse_then_seal_blocks_actual_attribute_use_only(self):
        b = Battle([4971], [dict(uid=4422, panel={'hp': 3000})],
                   experimental=True, rules_version=5, audit=True)
        u, v = b.front(0), b.front(1)
        v.stages['spe'] = 3
        v.give('增伤', 1)
        c = Cast(u, v, u.skills[38662], True)
        self.assertTrue(extra.hit(b, c, 2625, (2,)))
        self.assertTrue(extra.hit(b, c, 1438, (2,)))
        self.assertTrue(b.execute(v, 28090, False).invalid)
        self.assertFalse(b.execute(v, 36141, False).invalid)
        self.assertEqual((v.stages['spe'], v.value('增伤')), (-3, 0))

    def test_actual_cast_shared_energy_runs_once_when_registered(self):
        from pvp import trial_effects
        b = Battle([2987], [4422], experimental=True, rules_version=5, audit=True)
        u = b.front(0)
        u.give('必中', 1)
        c = b.execute(u, 24640, True)
        self.assertFalse(c.invalid or c.missed or c.hit_muted)
        # In the standalone tree the registry and soul extensions are both
        # absent. Once registered, a second award here would mask double credit.
        if not trial_effects.covered(c.id, rules_version=5)[2] and not u.memory['神耀能量']:
            self.assertTrue(extra.hit(b, c, 860, (2,)))
        self.assertEqual(u.memory['神耀能量'], 2)
        self.assertFalse(b.change(u, -1))
        self.assertFalse(b.inflict(c.target, u, '害怕'))
