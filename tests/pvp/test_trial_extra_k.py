"""K provider contract and replacement clauses, including engine dispatch."""
from dataclasses import replace
from unittest import TestCase

from pvp import Battle, trial_extra_k as extra
from pvp.catalog import DEFAULT, loadout, skill
from pvp.state import Cast
from pvp.terms import references, trial_table, trigger_tag


def equipped(uid, sid, **panel):
    moves = [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[4 if skill(uid, sid, experimental=True).fifth else 0] = sid
    return dict(uid=uid, moves=moves, panel=panel)


def cast(uid, sid, *, rules=5, hp=1200, target=4422, target_hp=1800, allies=(), foes=(), **flags):
    # Initialize without rule-5 entry and start passives for isolated callbacks.
    # Joint tests below use a real rule-5 opening.
    owner = equipped(uid, sid, hp=hp)
    foe = dict(uid=target, panel={'hp': target_hp})
    b = Battle([owner, *allies], [foe, *foes], experimental=True, rules_version=min(4, rules), audit=True)
    b.rules_version = rules
    u = b.front(0)
    return b, Cast(u, b.front(1), u.skills[sid], True, power=u.skills[sid].power, **flags)


def bindings():
    for key, pet in trial_table()['pets'].items():
        if int(key) in DEFAULT:
            continue
        for sid, *_ in pet['moves']:
            for eid, values in references()['skills'][str(sid)]:
                args = tuple(values)
                phases = extra.compile_clause(sid, eid, args)
                if phases:
                    yield int(key), sid, eid, args, (phases,) if isinstance(phases, str) else phases


class TrialKContract(TestCase):
    def test_exact_bindings_tags_and_callable_phases(self):
        actual, declared = set(), set()
        for group in extra._GROUPS:
            self.assertLessEqual(group.PHASES.keys(), group.CASES.keys())
            for eid, skills in group.CASES.items():
                self.assertIs(group, extra._MODULE[eid])
                declared.update((sid, eid, args) for sid, args in skills.items())
        for _, sid, eid, args, phases in bindings():
            actual.add((sid, eid, args))
            self.assertEqual(extra.TAGS[eid], trigger_tag(eid))
            self.assertEqual(len(phases), len(set(phases)))
            for phase in phases:
                self.assertTrue(callable(getattr(extra, phase)))
                self.assertTrue(callable(getattr(extra._MODULE[eid], phase)))
            for bad in (list(args), None, (*args, 0), (False, *args[1:])):
                self.assertIsNone(extra.compile_clause(sid, eid, bad))
            if args:
                self.assertIsNone(extra.compile_clause(sid, eid, (float(args[0]), *args[1:])))
            self.assertIsNone(extra.compile_clause(float(sid), eid, args))
            self.assertIsNone(extra.compile_clause(sid, float(eid), args))
        self.assertEqual(actual, declared)
        self.assertEqual({eid for _, eid, _ in actual}, set(extra.TAGS))
        self.assertEqual((len(extra.TAGS), len(actual)), (37, 44))
        for triple in ((37340, 1090, (1,)), (35846, 1090, (2,)), (35847, 1562, (100, 28, 2, 100, 28)),
                       (37914, 2295, ()), (38409, 2481, ()), (38173, 2162, (23,)), (37930, 2305, ())):
            self.assertIsNone(extra.compile_clause(*triple))

    def test_no_legacy_callbacks_or_spurious_cast_triggers(self):
        for uid, sid, eid, args, phases in bindings():
            for rules in range(1, 6):
                with self.subTest(sid=sid, eid=eid, rules=rules):
                    b, c = cast(uid, sid, rules=rules)
                    u, v = c.user, c.target
                    before, rng = b.snapshot(), b.rng.getstate()
                    for phase in phases:
                        run = getattr(extra, phase)
                        if phase in ('hit', 'verdict', 'prepare'):
                            variants = [replace(c, **{field: True}) for field in ('missed', 'invalid', 'hit_muted')]
                            if rules < 5:
                                variants.append(c)
                            for bad in variants:
                                tail = (False,) if phase == 'verdict' else ()
                                self.assertIs(run(b, bad, eid, args, *tail), False)
                        elif rules < 5:
                            if phase == 'priority':
                                self.assertEqual(run(b, u, sid, eid, args), 0)
                            elif phase == 'incoming_damage':
                                self.assertEqual(run(b, u, v, sid, eid, args, '攻击', 97, None), 97)
                            else:
                                tail = (c,) if phase in ('missed', 'opponent_use', 'opponent_used') else ()
                                self.assertIs(run(b, u, v, sid, eid, args, *tail), False)
                    self.assertEqual((b.snapshot(), b.rng.getstate()), (before, rng))

    def test_phase_owner_and_source_are_not_interchangeable(self):
        b, c = cast(4364, 35846)
        u, v = c.user, c.target
        self.assertFalse(extra.hit(b, c, 1090, (1,)))
        self.assertFalse(extra.verdict(b, replace(c, user=v), 1090, (1,), True))
        self.assertFalse(extra.after_turn(b, u, v, 37340, 1801, (3,)))
        self.assertFalse(extra.after_turn(b, u, u, 35846, 1802, (1,)))
        self.assertNotIn('星谱承伤回合', u.charges)
        self.assertEqual(extra.incoming_damage(b, u, v, 35846, 1801, (3,), '固定', 37, None), 37)
        b, c = cast(4377, 35916, foes=(2724,))
        args = (130, 130, 130, 5, 130, 5)
        wrong = replace(c.move, attack=not c.move.attack)
        self.assertFalse(extra.hit(b, replace(c, move=wrong), 1813, args))
        b.switch(1, 1)
        self.assertFalse(extra.hit(b, c, 1813, args))
        b.switch(1, 0)
        self.assertFalse(extra.hit(b, c, 1813, args))
        b, c = cast(3407, 38408)
        c.target.status['中毒'] = 4
        before = b.snapshot()
        self.assertEqual(extra.priority(b, c.user, c.id, 2484, ()), 1)
        self.assertEqual(extra.priority(b, c.target, c.id, 2484, ()), 0)
        self.assertEqual(b.snapshot(), before)
        self.assertTrue(extra.prepare(b, replace(c, hit_muted=True, bypass=True), 2486, (1, 100)))


def replacement(b):
    """Stop at enemy_entry, before start clears the outgoing turn-local record."""
    old = b.front(1)
    old.hp = 0
    b._defeated_at()
    old.out = True
    old.reset_field()
    b.previous[1], b.index[1] = old.slot, 1
    for side in b.order:
        unit = b.front(side)
        unit.turn = b.turn + 1
        unit.reset_turn()
    return b.front(1)


class TrialKEntry(TestCase):
    def test_934_and_1090_bind_only_the_actual_skill_and_start_on_the_first_turn(self):
        for uid, sid, eid, args in ((4421, 36131, 934, (2, 2)),
                                     (4364, 35846, 1090, (1,)), (4364, 37340, 1090, (2,))):
            with self.subTest(sid=sid):
                b, c = cast(uid, sid, target=2724, foes=(4422,))
                u, v = c.user, c.target
                self.assertFalse(extra.verdict(b, c, eid, args, False))
                self.assertFalse(extra.enemy_entry(b, u, v, sid, eid, args))
                v.hp = 0
                self.assertTrue(extra.verdict(b, c, eid, args, True))
                w = replacement(b)
                original_priority = b.priority(1, 36141)
                self.assertFalse(extra.enemy_entry(b, u, v, sid, eid, args))
                if sid == 37340:
                    self.assertFalse(extra.enemy_entry(b, u, w, 35846, 1090, (1,)))
                self.assertTrue(extra.enemy_entry(b, u, w, sid, eid, args))
                self.assertFalse(extra.enemy_entry(b, u, w, sid, eid, args))
                key = '降先制' if eid == 934 else '攻击失效'
                self.assertEqual(w.value(key), 2 if eid == 934 else 1)
                if eid == 934:
                    self.assertEqual(b.priority(1, 36141), original_priority-2)
                else:
                    attack = next(m.id for m in w.skills.values() if m.attack)
                    blocked = b.execute(w, attack, False)
                    self.assertTrue(blocked.hit_muted)
                    self.assertFalse(blocked.damage or blocked.invalid)
                w.turn += args[0]-1
                self.assertTrue(w.value(key))
                w.turn += 1
                self.assertFalse(w.value(key))

    def test_698_requires_unrestricted_hit_and_victory_and_spends_before_immunity(self):
        for restricted, ko, immune in ((True, True, False), (False, False, False),
                                        (False, True, True), (False, True, False)):
            b, c = cast(4762, 37914, target=2724, foes=(4422,))
            u, v = c.user, c.target
            row = (698, (100, 23))
            u.temp['限制攻效'] = restricted
            self.assertFalse(extra.hit(b, c, *row))
            u.temp['限制攻效'] = 0
            v.hp = 0
            self.assertIs(extra.verdict(b, c, *row, ko), ko and not restricted)
            w = replacement(b)
            if immune:
                w.charges['免异常'] = 1
            applied = ko and not (restricted or immune)
            self.assertIs(extra.enemy_entry(b, u, w, c.id, *row), applied)
            self.assertEqual('诅咒' in w.status, applied)
            self.assertFalse(extra.enemy_entry(b, u, w, c.id, *row))
            self.assertEqual(len(u.attempts), int(ko and not restricted))

    def test_2027_depletes_every_slot_of_one_entrant_with_a_zero_floor(self):
        b, c = cast(3954, 36670, target=2724, foes=(4422,))
        c.target.hp = 0
        self.assertTrue(extra.verdict(b, c, 2027, (2,), True))
        w = replacement(b)
        w.pp[36141] = 1
        old = w.pp.copy()
        args = (b, c.user, w, 36670, 2027, (2,))
        self.assertTrue(extra.enemy_entry(*args))
        self.assertFalse(extra.enemy_entry(*args))
        self.assertEqual(w.pp, {sid: max(pp-2, 0) for sid, pp in old.items()})

    def test_2162_works_across_turns_but_not_on_sacrifice_or_after_switch_out(self):
        for uid, sid in ((4649, 37392), (4853, 38173)):
            for condition in ('no hit', 'later', 'same turn', 'sacrifice', 'left', 'stale'):
                with self.subTest(sid=sid, condition=condition):
                    b, c = cast(uid, sid, target=2724, foes=(4422,))
                    u, v = c.user, c.target
                    row = (sid, 2162, (22,))
                    if condition != 'no hit':
                        self.assertTrue(extra.hit(b, c, *row[1:]))
                    self.assertFalse(extra.after_turn(b, u, v, *row))
                    if condition != 'same turn':
                        b.turn += 1
                        for p in (u, v):
                            p.turn = b.turn
                            p.reset_turn()
                        if condition == 'left':
                            u.reset_field()
                        if condition != 'stale':
                            self.assertFalse(extra.after_turn(b, u, v, *row))
                    if condition == 'sacrifice':
                        b.sacrifice(v)
                    w = replacement(b)
                    activated = condition in ('later', 'same turn')
                    self.assertIs(extra.enemy_entry(b, u, w, *row), activated)
                    self.assertEqual('焚烬' in w.status, activated)
                    self.assertFalse(extra.enemy_entry(b, u, w, *row))

    def test_1780_reduces_current_hp_and_grants_capped_shield_and_priority_only(self):
        for cap in (2001, 6000):
            b, c = cast(4344, 35743, target=2724, target_hp=cap, allies=(4422,))
            u, v = c.user, c.target
            v.hp = 803
            v.shield = v.cover = 200
            self.assertTrue(extra.hit(b, c, 1780, (8, 5, 2, 2, 1000)))
            self.assertEqual((u.hp, u.temp['主动退场'], v.hp, v.shield, v.cover), (0, 1, 703, 200, 200))
            party = b.party[0]
            self.assertEqual(party['后继护盾'], min(cap//5, 1000))
            self.assertEqual((party['后继技能强化'], party['后继技能先制'], party['后继攻击倍率']), (2, 2, 1))
            self.assertFalse(extra.hit(b, c, 1780, (8, 5, 2, 2, 1000)))


class TrialKJoint(TestCase):
    """Run the registered dispatcher with real openings, turns and replacements."""

    def assert_entry(self, b, sid, eid):
        self.assertEqual([(row['source_skill'], ref['effect_id'])
                          for row in b.ledger.report(b)['rules'] if row['name'] == '试验·对手登场'
                          for ref in row['seerapi']], [(sid, eid)])

    def test_actual_attack_with_automatic_or_chosen_replacement(self):
        for uid, sid, eid in ((4421, 36131, 934), (4364, 35846, 1090),
                              (4364, 37340, 1090), (3954, 36670, 2027)):
            for bench in ((4422,), (4422, 3406)):
                with self.subTest(sid=sid, bench=bench):
                    owner = equipped(uid, sid, hp=5000, spe=550)
                    foe = dict(uid=3724, panel={'hp': 1, 'spe': 100})
                    b = Battle([owner], [foe, *bench], seed=3, experimental=True, rules_version=5, audit=True)
                    b.step(sid, 28381)
                    self.assertEqual(bool(b.pending), len(bench) == 2)
                    if b.pending:
                        b.step('wait', 'switch:1')
                    self.assert_entry(b, sid, eid)
                    w = b.front(1)
                    self.assertEqual((w.uid, w.turn), (4422, 2))
                    if eid == 934:
                        # 1860 adds one on 36141 without boosts. 36147 has no such bonus.
                        self.assertEqual((b.priority(1, 36141), b.priority(1, 36147)), (2, -2))
                    elif eid == 1090:
                        self.assertEqual(w.effects['攻击失效'].stop, w.turn + (1 if sid == 35846 else 2))
                    else:
                        self.assertEqual(w.pp, {mid: move.pp-2 for mid, move in w.skills.items()})

    def test_2162_previous_turn_and_698_current_cast_bind_the_right_source(self):
        for uid, sid, hp, sequence, eid, status in (
                (4853, 38173, 500, (38173, 38172), 2162, '焚烬'),
                (4649, 37392, 2800, (37392, 37391), 2162, '焚烬'),
                (4762, 37914, 1500, (29048, 29048, 37914), 698, '诅咒')):
            with self.subTest(sid=sid):
                owner = equipped(uid, sid, hp=5000, spe=550)
                foe = dict(uid=2724, panel={'hp': hp, 'spe': 100})
                b = Battle([owner], [foe, 4422], seed=3, experimental=True, rules_version=5, audit=True)
                b.front(1).effects.pop('幻影留命', None)
                for mid in sequence:
                    self.assertEqual(b.front(1).uid, 2724)
                    b.step(mid, 12011)
                self.assert_entry(b, sid, eid)
                w = b.front(1)
                self.assertEqual((w.uid, w.status[status]), (4422, w.turn+1))

    def test_1780_standard_successor_charges_are_for_uses_not_priority_queries(self):
        b = Battle([4344, 2724], [dict(uid=4422, panel={'hp': 6000, 'spe': 150})],
                   seed=2, experimental=True, rules_version=5)
        b.step(35743, 28090)
        u = b.front(0)
        self.assertEqual((u.uid, u.shield, u.marks['后继攻击倍率']), (2724, 1000, 1))
        self.assertEqual([b.priority(0, 12011) for _ in range(3)], [2]*3)
        self.assertEqual(u.charges['后继技能强化'], 2)
        b.execute(u, 23977, True)
        self.assertEqual(u.charges['后继技能强化'], 1)
        u.give('封攻', 1)
        self.assertTrue(b.execute(u, 12011, True).invalid)
        self.assertEqual((u.charges['后继技能强化'], b.priority(0, 12011)), (0, 0))

    def test_1101_zero_accuracy_miss_and_sure_hit_take_opposite_paths(self):
        for sure in (False, True):
            b = Battle([4942], [4422], experimental=True, rules_version=5, seed=7)
            u, v = b.front(0), b.front(1)
            if sure:
                u.give('必中', 1)
            c = b.execute(u, 38523, True)
            self.assertEqual(c.missed, not sure)
            self.assertEqual((bool(u.hp), bool(v.hp)), (sure, not sure))
            self.assertEqual(sum(pp == 0 for pp in v.pp.values()), 0 if sure else 3)
