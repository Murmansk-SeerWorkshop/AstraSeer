"""Exercise the reviewed signatures on actual rule-5 trial loadouts."""
import unittest

from tests.pvp.clause_fixture import clause_battle
from pvp import trial_extra_a as extra
from pvp.attack_rules import crit_rate
from pvp.catalog import loadout, skill
from pvp.state import Cast
from pvp.terms import references


def cast(uid, sid, *, opponent=2724, hp=1500, first=True, moves=None):
    moves = list(moves) if moves else [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[4 if skill(uid, sid, experimental=True).fifth else 0] = sid
    b = clause_battle([dict(uid=uid, moves=moves, panel={'hp': hp})],
               [dict(uid=opponent, panel={'hp': 1500})], rules_version=5, experimental=True, audit=True)
    u, v = b.front(0), b.front(1)
    v.acted = not first
    return b, Cast(u, v, u.skills[sid], first)


def hit(b, c, eid):
    args, = (tuple(a) for key, a in references()['skills'][str(c.id)] if key == eid)
    return extra.hit(b, c, eid, args)


class TrialExtraAMiddle(unittest.TestCase):
    def test_525_exact_variants_and_remaining_exclusions(self):
        self.assertEqual(extra.compile_clause(38104, 525, (3, 65)), ('hit', 'incoming_damage'))
        self.assertEqual(extra.compile_clause(24319, 525, (2, 100)), 'hit')
        self.assertIsNone(extra.compile_clause(24319, 525, (3, 65)))
        self.assertTrue({675, 712, 755}.isdisjoint(extra.TAGS))

    def test_498_next_five_turns_and_removal(self):
        b, c = cast(3541, 23269)
        u = c.user
        attack = Cast(u, c.target, u.skills[31663], True)
        self.assertTrue(hit(b, c, 498))
        for turn, delta in ((1, 0), (2, 1/8), (6, 1/8), (7, 0)):
            u.turn = turn
            self.assertEqual(crit_rate(attack), attack.move.crit + delta)
        self.assertTrue(hit(b, c, 498))
        u.turn += 1
        self.assertTrue(b.purge(u))
        self.assertEqual(crit_rate(attack), attack.move.crit)

    def test_505_only_actual_critical_damage_heals(self):
        b, c = cast(3550, 31579)
        c.user.hp, c.raw, c.damage = 100, 700, 301
        self.assertFalse(hit(b, c, 505))
        c.crit = True
        self.assertTrue(hit(b, c, 505))
        c.damage = 0
        self.assertFalse(hit(b, c, 505))
        self.assertEqual(c.user.hp, 250)

    def test_525_prevents_only_attack_damage_until_purged_by_a_hit(self):
        for first in (True, False):
            b, c = cast(5000, 24319, first=first)
            u, v = c.user, c.target
            self.assertTrue(hit(b, c, 525))
            self.assertEqual(u.effects['免攻击'].start, 1 if first else 2)
            self.assertEqual(u.effects['免攻击'].stop, 3 if first else 4)
            if not first:
                b.turn += 1
                b.start()
            self.assertEqual(b.damage(v, u, 75, '固定'), 75)
            attack = b.execute(v, 17226, False)
            self.assertGreater(attack.raw, 0)
            self.assertEqual((attack.damage, attack.invalid, u.value('免攻击')), (0, False, 0))

    def test_552_guaranteed_fixed_damage_checks_status_and_resistance(self):
        b, c = cast(3407, 30954)
        v = c.target
        state = b.rng.getstate()
        self.assertFalse(hit(b, c, 552))
        v.status['烧伤'] = 3
        v.resist['固定'] = 20
        self.assertTrue(hit(b, c, 552))
        self.assertEqual(v.hp, 1220)
        v.give('免固定', 1)
        self.assertFalse(hit(b, c, 552))
        self.assertEqual(b.rng.getstate(), state)

    def test_579_depends_on_the_verdict_after_survival_responses(self):
        for uid in (4532, 4502):
            b, c = cast(uid, 36570, hp=1502)
            c.user.hp = 100
            self.assertFalse(extra.verdict(b, c, 579, (3,), True))
            self.assertTrue(extra.verdict(b, c, 579, (3,), False))
            c.user.give('禁疗', 1)
            self.assertFalse(extra.verdict(b, c, 579, (3,), False))
            self.assertEqual(c.user.hp, 600)

    def test_605_strict_comparison_and_users_missing_hp(self):
        b, c = cast(3516, 31526, hp=1201)
        c.user.hp, c.target.hp = 500, 499
        self.assertFalse(hit(b, c, 605))
        c.target.hp = 500
        self.assertFalse(hit(b, c, 605))
        c.target.hp = 1000
        c.target.resist['百分比'] = 10
        self.assertTrue(hit(b, c, 605))
        self.assertEqual(c.target.hp, 685)

    def test_635_only_successful_theft_grants_next_turn_priority(self):
        for uid, sid in ((3940, 19269), (4421, 19465)):
            b, c = cast(uid, sid)
            u, v = c.user, c.target
            self.assertFalse(hit(b, c, 635))
            v.stages.update(atk=2, spe=-2)
            v.give('锁强化', 1)
            self.assertFalse(hit(b, c, 635))
            self.assertNotIn('先制', u.effects)
            b.purge(v)
            self.assertTrue(hit(b, c, 635))
            self.assertEqual((u.stages['atk'], v.stages['atk'], v.stages['spe']), (2, 0, -2))
            for turn, delta in ((1, 0), (2, 1), (3, 0)):
                u.turn = turn
                self.assertEqual(b.priority(0, sid), c.move.priority + delta)

    def test_655_cleanse_before_double_attack_drop(self):
        for locked, immune in ((False, False), (True, False), (False, True)):
            b, c = cast(4288, 16399)
            u, v = c.user, c.target
            self.assertFalse(hit(b, c, 655))
            u.stages.update(atk=2, spe=-2)
            if locked:
                u.give('锁弱化', 1)
            if immune:
                v.give('免弱化', 1)
            self.assertEqual(hit(b, c, 655), not locked)
            self.assertEqual((u.stages['atk'], u.stages['spe']), (2, -2 if locked else 0))
            changed = {k: n for k, n in v.stages.items() if n}
            self.assertEqual(changed, {} if locked or immune else {'atk': -1, 'spa': -1})

    def test_704_threshold_is_strict_and_checked_before_healing(self):
        for uid, sid, n in ((4800, 29159, 650), (4853, 38211, 300)):
            b, c = cast(uid, sid)
            u = c.user
            u.hp = n
            self.assertTrue(hit(b, c, 704))
            self.assertEqual(u.hp, n * 2)
            u.hp = n - 1
            self.assertTrue(hit(b, c, 704))
            self.assertEqual(u.hp, u.maxhp)
            self.assertFalse(hit(b, c, 704))
            u.hp = 1
            u.give('禁疗', 1)
            self.assertFalse(hit(b, c, 704))
            self.assertEqual(u.hp, 1)

    def test_734_requires_neither_positive_nor_negative_stages(self):
        b, c = cast(4947, 31348)
        c.user.hp = 100
        for boost, drop in ((1, 0), (0, -1), (1, -1), (0, 0)):
            c.target.stages.update(acc=boost, spd=drop)
            self.assertEqual(hit(b, c, 734), not (boost or drop))
        self.assertEqual(c.user.hp, 300)

    def test_770_requires_status_and_respects_heal_reduction(self):
        b, c = cast(3507, 36574)
        c.user.hp = 100
        self.assertFalse(hit(b, c, 770))
        c.target.status['冻伤'] = 2
        c.user.give('受疗降低', 1, 50)
        self.assertTrue(hit(b, c, 770))
        self.assertEqual(c.user.hp, 850)
        b.purge(c.user)
        self.assertTrue(hit(b, c, 770))
        self.assertEqual(c.user.hp, c.user.maxhp)

    def test_785_uses_bearer_element_without_mutating_state(self):
        for opponent, expected in ((2987, 2), (3432, 2), (2724, 0), (3022, 0)):
            b, c = cast(3741, 24750, opponent=opponent)
            self.assertFalse(c.move.attack)
            before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
            self.assertEqual(extra.priority(b, c.user, c.id, 785, ()), expected)
            self.assertEqual((b.snapshot(), b.rng.getstate(), b.ledger.report(b)), before)

    def test_799_heals_then_damages_using_one_amount_even_when_healing_is_blocked(self):
        for hp, n, blocked in ((751, 500, False), (750, 1001, False), (1, 1001, True)):
            b, c = cast(4706, 37835, hp=1502)
            c.user.hp = hp
            if blocked:
                c.user.give('禁疗', 1)
            self.assertTrue(hit(b, c, 799))
            events = b.ledger.report(b)['events']
            self.assertEqual([(e['kind'], e['raw']) for e in events[-2:]], [('恢复', n), ('百分比', n)])
            self.assertEqual(c.user.hp, hp if blocked else min(hp+n, 1502))
            self.assertEqual(c.target.hp, 1500-n)
        b, c = cast(4706, 37835)
        c.target.give('免百分比', 1)
        self.assertFalse(hit(b, c, 799))
