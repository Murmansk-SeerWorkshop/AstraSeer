"""Rules-5 group E. Exercise the same interface as the trial dispatcher."""
from dataclasses import replace
from unittest import TestCase

from tests.pvp.clause_fixture import clause_battle
from pvp import trial_extra_e as extra
from pvp.catalog import DEFAULT, loadout, skill
from pvp.state import Cast
from pvp.terms import references, trial_table, trigger_tag


def cast(uid, sid, *, first=True, rules=5, seed=1, panel=None, target=4422,
         target_hp=1800, bench=(), **flags):
    moves = [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[4 if skill(uid, sid, experimental=True).fifth else 0] = sid
    owner = dict(uid=uid, moves=moves, panel=panel or {'hp': 1200, 'def': 180})
    foe = dict(uid=target, panel={'hp': target_hp})
    b = clause_battle([owner], [foe, *bench], seed=seed, rules_version=rules, experimental=True, audit=True)
    u = b.front(0)
    return b, Cast(u, b.front(1), u.skills[sid], first, power=u.skills[sid].power, **flags)


def hit(b, c, eid):
    args, = (tuple(values) for code, values in references()['skills'][str(c.id)] if code == eid)
    return extra.hit(b, c, eid, args)


class ExtraEBindings(TestCase):
    def test_reviewed_signatures_match_the_trial_learnsets_and_tags(self):
        trial = {sid for uid, row in trial_table()['pets'].items() if int(uid) not in DEFAULT
                 for sid, *_ in row['moves']}
        seen, count = set(), 0
        for key, rows in references()['skills'].items():
            sid = int(key)
            for eid, values in rows:
                args = tuple(values)
                phase = extra.compile_clause(sid, eid, args)
                if phase is None:
                    continue
                with self.subTest(sid=sid, eid=eid):
                    self.assertIn(sid, trial)
                    self.assertEqual(extra.TAGS[eid], trigger_tag(eid))
                    self.assertEqual(phase, 'prepare' if eid in (132, 606, 1086, 1252) else 'hit')
                    self.assertIsNone(extra.compile_clause(-1, eid, args))
                    self.assertIsNone(extra.compile_clause(sid, eid, args+(1,)))
                    self.assertIsNone(extra.compile_clause(sid, eid, values))
                    if args:
                        self.assertIsNone(extra.compile_clause(sid, eid, (float(args[0]), *args[1:])))
                count += 1
                seen.add(eid)
        self.assertEqual(set(extra.TAGS), seen)
        self.assertEqual((len(seen), count), (57, 81))

    def test_crossed_parameters_unverified_clauses_and_wrong_types_are_rejected(self):
        for sid, eid, args in (
                (33694, 606, (0,)), (30908, 606, (True,)), (30908, 606, (False,)),
                (33950, 1252, (2, 2, 4, 4)), (37918, 1252, (2, 2, 3, 3)),
                (37194, 1867, (4,)), (38550, 2592, (1, 0)), (38550, 2592, None),
                (35742., 132, ()), (35742, 132., ()), (35742, 99999, ()),
                (31273, 777, (2,)), (35377, 1492, (1,)), (33894, 1533, (350,)),
                (28886, 1850, (1, 100)), (36390, 1850, (1, 100)), (37092, 1850, (1, 50)),
                (29187, 2365, ())):
            with self.subTest(sid=sid, eid=eid, args=args):
                self.assertIsNone(extra.compile_clause(sid, eid, args))

    def test_legacy_muted_and_invalid_casts_have_no_effect_or_rng_cost(self):
        blocked = [(n, {}) for n in range(1, 5)]
        blocked.extend((5, {k: True}) for k in ('missed', 'invalid', 'hit_muted'))
        owners = {sid: int(uid) for uid, row in trial_table()['pets'].items() if int(uid) not in DEFAULT
                  for sid, *_ in row['moves']}
        for sid, uid in owners.items():
            for eid, values in references()['skills'][str(sid)]:
                args = tuple(values)
                phase = extra.compile_clause(sid, eid, args)
                if phase is None:
                    continue
                run = getattr(extra, phase)
                for rules, flags in blocked:
                    with self.subTest(sid=sid, eid=eid, rules=rules, flags=flags):
                        b, c = cast(uid, sid, rules=rules, **flags)
                        before, rng = b.snapshot(), b.rng.getstate()
                        self.assertIs(run(b, c, eid, args), False)
                        self.assertEqual((c.power, c.multiplier), (c.move.power, 1))
                        self.assertEqual(b.snapshot(), before)
                        self.assertEqual(b.rng.getstate(), rng)

    def test_bypass_restores_hit_but_does_not_change_the_phase_or_owner(self):
        b, c = cast(4344, 35742, hit_muted=True, bypass=True)
        self.assertFalse(extra.hit(b, c, 132, ()))
        self.assertFalse(extra.prepare(b, replace(c, move=replace(c.move, attack=False)), 132, ()))
        self.assertFalse(extra.prepare(b, replace(c, user=c.target), 132, ()))
        self.assertTrue(extra.prepare(b, c, 132, ()))
        b, c = cast(4421, 36132, hit_muted=True, bypass=True)
        self.assertFalse(extra.prepare(b, c, 1867, (4,)))
        self.assertFalse(extra.hit(b, c, 1867, (3,)))
        self.assertFalse(extra.hit(b, replace(c, user=c.target), 1867, (4,)))
        self.assertTrue(extra.hit(b, c, 1867, (4,)))
        self.assertEqual(c.target.hp, 1350)


class ExtraEAttack(TestCase):
    def test_132_and_606_compare_absolute_hp_both_ways_before_damage(self):
        for uid, sid, eid, args, higher in ((4344, 35742, 132, (), False),
                                            (4911, 30908, 606, (0,), True),
                                            (3437, 30908, 606, (0,), True),
                                            (3940, 33694, 606, (1,), False)):
            for delta in (-1, 0, 1):
                with self.subTest(uid=uid, sid=sid, delta=delta):
                    b, c = cast(uid, sid, multiplier=1.25)
                    c.user.hp, c.target.hp = 900+delta, 900
                    active = delta > 0 if higher else delta < 0
                    self.assertIs(extra.prepare(b, c, eid, args), active)
                    self.assertEqual(c.power, c.move.power*(2 if active else 1))
                    self.assertEqual(c.multiplier, 1.25)

    def test_1086_and_1252_change_damage_once_and_keep_the_original_power(self):
        for uid, sid, eid, args, rows in (
                (3637, 32178, 1086, (50,), ((799, 1.5), (800, 1), (801, 1))),
                (3994, 33950, 1252, (2, 2, 3, 3), ((399, 3), (400, 2), (599, 2), (600, 1))),
                (3994, 38676, 1252, (2, 2, 3, 3), ((399, 3), (400, 2), (600, 1))),
                (4765, 37918, 1252, (2, 2, 4, 4), ((299, 4), (300, 2), (600, 1)))):
            for hp, expected in rows:
                with self.subTest(sid=sid, hp=hp):
                    b, c = cast(uid, sid, multiplier=1.25)
                    c.user.hp, c.target.hp = hp, 800
                    self.assertIs(extra.prepare(b, c, eid, args), expected > 1)
                    self.assertEqual(c.power, c.move.power)
                    self.assertEqual(c.multiplier, 1.25*expected)

    def test_664_and_1867_keep_the_opponents_hit_effects_and_expire_this_turn(self):
        for uid, sid, eid, args in ((4921, 38452, 664, ()), (4421, 36132, 1867, (4,))):
            for first in (True, False):
                with self.subTest(sid=sid, first=first):
                    b, c = cast(uid, sid, first=first)
                    u, v = c.user, c.target
                    u.hp, v.hp, v.cover = 100, 900, 50
                    self.assertIs(extra.hit(b, c, eid, args), first)
                    drained = 400 if first and eid == 1867 else 0
                    self.assertEqual((u.hp, v.hp), (100+drained, 900-drained))
                    self.assertEqual(b.damage(v, u, 10, '攻击'), 0 if first else 10)
                    self.assertEqual(b.damage(v, u, 10, '固定'), 10)
                    self.assertFalse(v.value('封攻'))
                    u.turn += 1
                    self.assertEqual(b.damage(v, u, 10, '攻击'), 10)

    def test_1867_blocked_drain_does_not_cancel_the_independent_guard(self):
        b, c = cast(4421, 36132)
        c.target.give('免百分比', 1)
        self.assertTrue(extra.hit(b, c, 1867, (4,)))
        self.assertEqual(c.target.hp, 1800)
        self.assertEqual(c.user.value('免攻击'), 1)

    def test_2592_uses_current_defense_only_when_direct_damage_is_zero(self):
        for damage, immune, loss in ((0, False, 250), (1, False, 0), (0, True, 0)):
            b, c = cast(4995, 38550, raw=300, damage=damage)
            c.user.stages['def'] = 1
            c.target.cover = 20
            if immune:
                c.target.give('免固定', 1)
            self.assertIs(extra.hit(b, c, 2592, (0, 1)), bool(loss))
            self.assertEqual(c.target.maxhp-c.target.hp, loss)
            self.assertEqual(c.target.cover, 0 if loss else 20)
