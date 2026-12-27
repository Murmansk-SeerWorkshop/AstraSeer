"""Rule 5 I-group checks using actual learned moves, including non-default slots."""
import unittest
from unittest.mock import patch

from pvp import Battle, trial, trial_effects, trial_extra_i as clauses
from pvp.catalog import loadout, skill
from pvp.state import Cast
from pvp.terms import references, trigger_tag


def fixture(uid, sid, foe=2724, *, first=True, version=5, hp=1200, foe_hp=1200):
    moves = [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[4 if skill(uid, sid, experimental=True).fifth else 0] = sid
    left = dict(uid=uid, moves=moves, panel={'hp': hp})
    right = dict(uid=foe, panel={'hp': foe_hp})
    # Isolate callback inputs from rule 5 opening souls on both sides.
    b = Battle([left], [right], seed=11, experimental=True, audit=True, rules_version=min(version, 4))
    b.rules_version = version
    u, v = b.front(0), b.front(1)
    return b, Cast(u, v, u.skills[sid], first, power=u.skills[sid].power)


def apply(b, c, eid):
    args, = (a for e, a in references()['skills'][str(c.id)] if e == eid)
    return clauses.hit(b, c, eid, tuple(args))


def opposing(c, attack=True, **kwargs):
    m = next(m for m in c.target.skills.values() if m.attack == attack)
    first = kwargs.pop('first', not c.first)
    return Cast(c.target, c.user, m, first, **kwargs)


def incoming(b, c, eid, damage, kind='攻击', attack=None):
    args = clauses.RULES[eid][2][c.id]
    return clauses.incoming_damage(b, c.user, c.target, c.id, eid, args, kind, damage, attack)


class Contract(unittest.TestCase):
    def test_each_registered_row_has_its_real_slot_arguments_and_callbacks(self):
        self.assertEqual(set(clauses.TAGS), set(clauses.RULES))
        self.assertEqual(len(clauses.RULES), 39)
        self.assertEqual(sum(len(row[2]) for row in clauses.RULES.values()), 59)
        for eid, (tag, phases, sources) in clauses.RULES.items():
            self.assertEqual(tag, 'iconHit')
            self.assertEqual(clauses.TAGS[eid], trigger_tag(eid))
            names = (phases,) if isinstance(phases, str) else phases
            self.assertEqual(names[0], 'hit')
            self.assertEqual(len(set(names)), len(names))
            for name in names:
                self.assertTrue(callable(getattr(clauses, name)))
            for sid, args in sources.items():
                with self.subTest(sid=sid, eid=eid):
                    rows = references()['skills'][str(sid)]
                    slot = rows.index([eid, list(args)])
                    for version in range(1, 5):
                        self.assertFalse(trial_effects.covered(sid, rules_version=version)[slot])
                    self.assertEqual(clauses.compile_clause(sid, eid, args), phases)
                    for bad in (list(args), None, args+(0,), args[:-1], tuple(map(float, args))):
                        self.assertIsNone(clauses.compile_clause(sid, eid, bad))
                    self.assertIsNone(clauses.compile_clause(float(sid), eid, args))
                    self.assertIsNone(clauses.compile_clause(sid, float(eid), args))
                    self.assertIsNone(clauses.compile_clause(0, eid, args))
        self.assertIsNone(clauses.compile_clause(28382, 2050, (True, 1, 2)))
        self.assertIsNone(clauses.compile_clause(23685, 469, (4, 100, 7)))

    def test_unresolved_rows_do_not_compile(self):
        for sid, eid in (
            (29128, 545), (25584, 1089), (27345, 1089), (29026, 1228), (25678, 1236),
            (32662, 1296), (37119, 1296), (25898, 1300), (38010, 1626), (29055, 1687),
            (29188, 1932), (37087, 2006), (28906, 2243), (28989, 2271), (29464, 2271),
            (38088, 2343), (38087, 2344), (38086, 2345), (29149, 2346), (29150, 2347),
            (29330, 2441), (38455, 2456), (29371, 2497), (29399, 2542), (29399, 2543),
            (38624, 2570),
        ):
            args, = (a for e, a in references()['skills'][str(sid)] if e == eid)
            self.assertIsNone(clauses.compile_clause(sid, eid, tuple(args)))

    def test_suppressed_stale_wrong_pool_and_wrong_phase_do_nothing(self):
        for version in range(1, 5):
            b, c = fixture(4749, 29025, version=version)
            self.assertFalse(apply(b, c, 692))
        b, c = fixture(3311, 23685)
        self.assertFalse(apply(b, c, 469))
        for flag in ('invalid', 'missed', 'hit_muted', 'bonus'):
            b, c = fixture(3407, 25584)
            setattr(c, flag, True)
            before = b.snapshot(), b.rng.getstate()
            self.assertFalse(apply(b, c, 469))
            self.assertEqual((b.snapshot(), b.rng.getstate()), before)
        b, c = fixture(3407, 25584)
        c.bypass = c.hit_muted = True
        self.assertTrue(apply(b, c, 469))
        args = (c.user, c.target, c.id, 469, (3, 100, 0))
        foe = opposing(c, attack=False)
        self.assertFalse(clauses.opponent_use(b, *args, foe))
        self.assertFalse(clauses.opponent_used(b, *args, c))
        c.user.entries += 1
        self.assertFalse(clauses.opponent_used(b, *args, foe))
        self.assertFalse(apply(b, c, 469))
        c.user.skills.pop(c.id)
        self.assertFalse(clauses.opponent_used(b, *args, opposing(c, attack=False)))


class Guards(unittest.TestCase):
    def test_692_critical_deduction_bypasses_shield_and_is_removable(self):
        for uid, sid in ((4749, 29025), (4866, 38250)):
            b, c = fixture(uid, sid, hp=4000, foe_hp=4000)
            u, v = c.user, c.target
            v.shield = u.shield = 800
            v.acted = True
            self.assertTrue(apply(b, c, 692))
            self.assertFalse(u.value('反暴'))
            u.turn += 3
            attack = opposing(c, crit=True, checked_crit=True, power=85)
            b.strike(attack)
            self.assertGreater(attack.raw, 0)
            self.assertEqual((u.hp, v.hp, u.shield, v.shield), (4000, 4000-attack.raw, 800, 800))
            normal = opposing(c, checked_crit=True, power=85)
            b.strike(normal)
            self.assertLess(u.shield, 800)
            self.assertTrue(b.purge(u))
            self.assertFalse(u.value('反暴'))

    def test_1011_only_direct_attack_deducts_once_without_extra_rng_or_recursion(self):
        b, c = fixture(4808, 29128)
        u, v = c.user, c.target
        attack = opposing(c)
        self.assertEqual(incoming(b, c, 1011, 310, attack=attack), 310)
        self.assertTrue(apply(b, c, 1011))
        state = b.rng.getstate()
        for kind in ('固定', '百分比', '真实', '攻击'):
            self.assertEqual(incoming(b, c, 1011, 310, kind), 310)
        for flags in ({'attack': False}, {'bonus': True}, {'missed': True}, {'invalid': True}):
            self.assertEqual(incoming(b, c, 1011, 310, attack=opposing(c, **flags)), 310)
        v.shield = 350
        v.give('转化', 2)
        self.assertEqual(incoming(b, c, 1011, 310, attack=attack), 0)
        self.assertEqual((u.hp, v.hp, v.shield), (1200, 890, 350))
        self.assertEqual(state, b.rng.getstate())
        u.turn += 3
        self.assertEqual(incoming(b, c, 1011, 310, attack=attack), 310)

    def test_1023_evasion_and_recovery_are_tied_to_the_same_duration(self):
        b, c = fixture(4942, 29444)
        u, v = c.user, c.target
        u.hp = 300
        args = (b, u, v, c.id, 1023, (3, 100, 3))
        miss = opposing(c, missed=True)
        self.assertFalse(clauses.opponent_used(*args, miss))
        self.assertTrue(apply(b, c, 1023))
        self.assertTrue(u.value('闪避攻击'))
        for flags in ({'invalid': True}, {'attack': False, 'missed': True}, {}):
            self.assertFalse(clauses.opponent_used(*args, opposing(c, **flags)))
        self.assertTrue(clauses.opponent_used(*args, miss))
        self.assertEqual(u.hp, 700)
        self.assertTrue(b.purge(u))
        self.assertFalse(u.value('闪避攻击'))
        self.assertFalse(clauses.opponent_used(*args, miss))

    def test_1784_use_window_and_next_noncritical_damage_are_separate(self):
        b, c = fixture(3896, 37872)
        args = (b, c.user, c.target, c.id, 1784, (1,))
        attack = opposing(c)
        self.assertFalse(clauses.opponent_use(*args, attack))
        self.assertTrue(apply(b, c, 1784))
        self.assertEqual(incoming(b, c, 1784, 120, attack=attack), 120)
        self.assertTrue(clauses.opponent_use(*args, opposing(c, attack=False)))
        c.user.turn += 1
        self.assertFalse(clauses.opponent_use(*args, attack))
        self.assertEqual(incoming(b, c, 1784, 120, attack=opposing(c, crit=True)), 120)
        self.assertEqual(incoming(b, c, 1784, 120, '固定'), 120)
        self.assertEqual(incoming(b, c, 1784, 0, attack=attack), 0)
        self.assertEqual(incoming(b, c, 1784, 120, attack=attack), 0)
        self.assertEqual(incoming(b, c, 1784, 120, attack=attack), 120)

    def test_2050_only_the_next_matching_effective_priority_is_invalid(self):
        for priority in (1, 2):
            b, c = fixture(4532, 28382)
            v = c.target
            args = (b, c.user, v, c.id, 2050, (1, 1, 2))
            v.temp['本招先制'] = priority
            self.assertFalse(clauses.opponent_use(*args, opposing(c)))
            self.assertTrue(apply(b, c, 2050))
            b.purge(c.user)
            for value, expected in ((0, False), (3, False), (priority, True), (priority, False)):
                v.temp['本招先制'] = value
                cast = opposing(c, attack=False)
                triggered = clauses.opponent_use(*args, cast)
                self.assertIs(cast.invalid, expected)
                self.assertIs(triggered, expected)


class PerHit(unittest.TestCase):
    def test_2444_steal_or_attack_priority_based_on_preexisting_boosts(self):
        b, c = fixture(13311, 38624)
        u, v = c.user, c.target
        v.stages.update(acc=2, spe=-2)
        v.give('锁强化', 1)
        self.assertFalse(apply(b, c, 2444))
        self.assertNotIn('攻击先制', u.effects)
        v.turn += 1
        self.assertTrue(apply(b, c, 2444))
        self.assertEqual((v.up, v.down, u.stages['acc'], v.value('封属')), (0, 1, 2, 1))
        self.assertNotIn('攻击先制', u.effects)
        self.assertTrue(apply(b, c, 2444))
        for expected in (0, 1, 1, 0):
            self.assertEqual(u.value('攻击先制'), expected)
            self.assertFalse(u.value('先制'))
            u.turn += 1

    def test_2548_both_cleanses_and_independent_original_target_condition(self):
        for own in (False, True):
            for foe in (False, True):
                b, c = fixture(4004, 38473)
                u, v = c.user, c.target
                u.hp = 500
                v.base.update({'def': 100, 'spd': 300})
                v.stages['def'] = 2
                v.cover = 25
                if own:
                    u.status['中毒'] = u.turn+2
                if foe:
                    v.status['冻伤'] = v.turn+2
                self.assertTrue(apply(b, c, 2548))
                self.assertFalse(u.status or v.status)
                drain = 0 if foe else 150
                self.assertEqual(u.hp, 500+drain)
                self.assertEqual(v.hp, 1200-175*(own or foe)-drain)
                self.assertEqual(v.cover, 25 if foe else 0)

    def test_2549_first_only_and_failed_paralysis_reduces_attack_this_turn(self):
        for mode in ('second', 'success', 'immune', 'converted'):
            b, c = fixture(4004, 38471, first=mode != 'second')
            u, v = c.user, c.target
            if mode == 'immune':
                v.give('免异常', 1)
            elif mode == 'converted':
                b.party[v.side]['星执'] = '麻痹'
            self.assertEqual(apply(b, c, 2549), c.first)
            self.assertEqual('麻痹' in v.status, mode == 'success')
            self.assertEqual(b.damage(v, u, 100, '攻击'), 30 if mode in ('immune', 'converted') else 100)
            self.assertEqual(b.damage(v, u, 100, '固定'), 100)
            u.turn += 1
            self.assertEqual(b.damage(v, u, 100, '攻击'), 100)

    def test_2602_distinguishes_empty_success_and_prevented_purge(self):
        b, c = fixture(13311, 38624)
        v = c.target
        self.assertFalse(apply(b, c, 2602))
        self.assertFalse(v.value('停动'))
        v.give('先制', 1)
        self.assertTrue(apply(b, c, 2602))
        self.assertIn('疲惫', v.status)
        b.cleanse(v)
        v.acted = True
        v.give('锁回合', 2)
        self.assertTrue(apply(b, c, 2602))
        self.assertFalse(v.status)
        self.assertFalse(v.value('停动'))
        v.turn += 3
        self.assertTrue(v.value('停动'))
        v.turn += 1
        self.assertFalse(v.value('停动'))


@unittest.skipUnless(hasattr(trial_effects, 'listeners'), 'Requires the multi-stage compiler c6f3a73')
class JointOpening(unittest.TestCase):
    """Use real opening passives, skill execution and the aggregate plan."""

    def setUp(self):
        providers = trial_effects.EXTRAS
        if clauses not in providers:
            override = patch.object(trial_effects, 'EXTRAS', (*providers, clauses))
            override.start()
            self.addCleanup(override.stop)
        for cached in (trial_effects._plan, trial.missing):
            cached.cache_clear()
            self.addCleanup(cached.cache_clear)

    def battle(self, uid):
        return Battle([dict(uid=uid, panel={'hp': 4000})], [dict(uid=2724, panel={'hp': 4000})],
                      seed=19, experimental=True, audit=True, rules_version=5)

    def test_opening_immunity_prevents_paralysis_and_activates_reduction(self):
        b = self.battle(4004)
        u, v = b.front(0), b.front(1)
        self.assertTrue(b.immune(v, '异常'))
        c = b.execute(u, 38471, True)
        self.assertGreater(c.damage, 0)
        self.assertNotIn('麻痹', v.status)
        self.assertEqual(u.value('减伤'), .7)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 30)
        self.assertFalse(any(row['residual'] for row in b.ledger.report(b)['net']))

    def test_real_cast_registers_shield_and_cover_in_slot_order(self):
        b = self.battle(4600)
        u, v = b.front(0), b.front(1)
        events = [(sid, h) for sid, h in trial_effects.listeners(u, 'shield_broken', 5)
                  if sid == 28586]
        self.assertEqual([h.eid for _, h in events], [1754, 1388])
        self.assertFalse(any(h.callback(b, u, v, sid, h.eid, h.args, '盾') for sid, h in events))
        c = b.execute(u, 28586, True)
        self.assertFalse(c.invalid or c.missed or c.hit_muted)
        self.assertEqual((u.shield, u.cover, u.charges['免异常']), (300, 300, 1))
        self.assertEqual([e['effect_id'] for row in b.ledger.report(b)['rules']
                          for e in row.get('seerapi', []) if e['effect_id'] in clauses.TAGS],
                         [1754, 1388, 2109])
        self.assertFalse(b.inflict(v, u, '沉默'))
        self.assertTrue(b.inflict(v, u, '沉默'))

    def test_fifth_shield_is_independent_of_steal_success(self):
        for locked in (False, True):
            b = self.battle(4163)
            u, v = b.front(0), b.front(1)
            v.stages['spe'] = 2
            if locked:
                v.give('锁强化', 1)
            u.give('必中', 1)
            c = b.execute(u, 34779, True)
            self.assertTrue(c.move.fifth)
            self.assertEqual(v.stages['spe'], 2 if locked else 0)
            self.assertEqual(u.shield, 400)
