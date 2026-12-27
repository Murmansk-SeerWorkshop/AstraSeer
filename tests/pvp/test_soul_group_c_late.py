"""Direct tests independent of the central trial-soul dispatcher."""
import unittest

from pvp import soul_group_c_late as souls
from pvp.engine import Battle
from pvp.state import Cast


def duel(mark, rival=2724, *, bench=(), moves=None):
    # Skip automatic opening hooks, even after central registration.
    uid = souls.MARKS[mark][0]
    left = dict(uid=uid, soul=mark, moves=moves, panel={'hp': 2000})
    b = Battle([left, *bench], [dict(uid=rival, panel={'hp': 2000})],
               experimental=True, rules_version=4, audit=True)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def cast(u, v, mid, first=True, **kw):
    return Cast(u, v, u.skills[mid], first, **kw)


def advance(b):
    b.turn += 1
    for u in map(b.front, (0, 1)):
        u.turn = b.turn
        u.reset_turn()


class LateC(unittest.TestCase):
    def test_1839_start_snapshots_two_independent_conditions(self):
        b, u, v = duel(1839, moves=(10113, 11238, 14389, 20147))
        u.hp = 1000
        v.resist['固定'] = 20
        souls.start(b, u, v)
        self.assertEqual(v.stages['spe'], -3)
        self.assertEqual(b.damage(v, u, 500, '攻击'), 165)
        v.status['流血'] = 4
        self.assertEqual(souls.priority_bonus(b, u, 20147), 1)
        souls.used(b, cast(u, v, 20147, invalid=True))
        self.assertEqual((u.hp, v.hp), (835 + 132, 2000 - 132))
        advance(b)
        souls.start(b, u, v)
        self.assertEqual((v.stages['spe'], u.value('承伤上限')), (-3, 0))
        self.assertEqual(souls.priority_bonus(b, u, 10113), 0)
        souls.used(b, cast(u, v, 10113))
        self.assertEqual(v.hp, 2000 - 132)

    def test_1839_each_gate_can_trigger_alone(self):
        b, u, v = duel(1839)
        v.stages['def'] = -1
        souls.start(b, u, v)
        self.assertEqual((souls.priority_bonus(b, u, 37300), v.stages['spe']), (1, 0))
        advance(b)
        v.stages['def'] = 0
        v.status['中毒'] = 4
        souls.start(b, u, v)
        self.assertEqual((souls.priority_bonus(b, u, 37300), v.stages['spe']), (0, -3))

    def test_1839_uses_status_result_and_caps_shortening_at_one(self):
        b, u, v = duel(1839)
        c = cast(v, u, next(iter(v.skills)))
        u.hp = 500
        souls.opponent_used(b, u, c)
        self.assertEqual((u.hp, v.status), (500, {}))
        u.stages['atk'] = -1
        v.give('免异常', 1)
        souls.opponent_used(b, u, c)
        self.assertEqual(u.hp, 700)
        u.status.update(流血=2, 中毒=3, 睡眠=6)
        souls.opponent_used(b, u, c)
        self.assertEqual((u.hp, u.status), (1100, dict(流血=2, 中毒=2, 睡眠=4)))
        v.effects.clear()
        souls.opponent_used(b, u, c)
        self.assertEqual(set(v.status), {'寄生', '流血'})
        self.assertEqual((u.hp, u.status['睡眠']), (1100, 4))

    def test_1841_reverse_or_bonuses_and_locked_weakness(self):
        b, u, v = duel(1841)
        u.hp, u.stages['spe'] = 500, -2
        u.give('锁弱化', 1)
        souls.start(b, u, v)
        self.assertEqual((u.hp, u.stages['spe'], u.temp['增伤']), (500, -2, 0))
        advance(b)
        souls.start(b, u, v)
        self.assertEqual((u.hp, u.stages['spe'], u.temp['增伤']), (1100, 2, 0))
        self.assertEqual(b.damage(v, u, 100, '攻击'), 100)
        advance(b)
        souls.start(b, u, v)
        b.purge(u)
        self.assertEqual((u.temp['增伤'], b.damage(v, u, 100, '攻击')), (.5, 75))
        self.assertEqual(b.damage(v, u, 100, '固定'), 100)

    def test_independent_reduction_slots_and_forced_return(self):
        for later in (True, False):
            b, u, v = duel(1841)
            u.give('减伤', 3, .75, later=later)
            old = u.effects['减伤']
            u.temp['增伤'] = .25
            souls.start(b, u, v)
            self.assertIs(u.effects['减伤'], old)
            self.assertEqual(u.temp['增伤'], .75)
            u.reset_field()
            u.entries += 1
            souls.enter(b, u, v)
            self.assertEqual(u.temp['增伤'], .25)

    def test_1845_distinct_first_hit_constructions_and_bench_reset(self):
        b, u, v = duel(1845)
        souls.start(b, u, v)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 60)
        for mid, opts in ((37354, {}), (37354, {}), (28725, dict(first=False)),
                          (28726, dict(hit_muted=True)), (37357, dict(invalid=True)),
                          (37357, dict(missed=True)), (37358, {})):
            souls.used(b, cast(u, v, mid, **opts))
        advance(b)
        souls.start(b, u, v)
        self.assertEqual(b.damage(v, u, 100, '攻击'), 70)
        souls.used(b, cast(u, v, 28725))
        b.pp(u, -2)
        before = u.pp.copy()
        souls.after_turn(b, u, v)
        for mid, move in u.skills.items():
            self.assertEqual(u.pp[mid], before[mid] + int(move.attack))
        advance(b)
        souls.start(b, u, v)
        self.assertAlmostEqual(u.temp['增伤'], .30)
        self.assertEqual(souls.priority_bonus(b, u, 37358), 1)
        self.assertEqual(souls.priority_bonus(b, u, 28725), 0)
        before = u.pp.copy()
        souls.after_turn(b, u, v)
        self.assertEqual(before, u.pp)
        u.reset_field()
        advance(b)
        souls.start(b, u, v)
        self.assertEqual((u.temp['增伤'], b.damage(v, u, 100, '攻击')), (0, 60))

    def test_1847_entry_and_previous_entanglement_only(self):
        b, u, v = duel(1847)
        souls.enter(b, u, v)
        souls.used(b, cast(u, v, 28734))
        self.assertFalse(v.value('星芳之缠'))
        c = cast(u, v, 37375, damage=251)
        souls.used(b, c)
        self.assertEqual(v.hp, 2000)
        self.assertEqual(v.effects['星芳之缠'].stop, 4)
        advance(b)
        souls.used(b, cast(u, v, 37375, damage=251))
        self.assertEqual((v.hp, v.effects['星芳之缠'].stop), (1875, 5))
        b, u, v = duel(1847, 4648)
        souls.enter(b, u, v)
        b.purge(v)
        self.assertTrue(v.value('星芳之缠'))
        v.reset_field()
        self.assertFalse(v.value('星芳之缠'))

    def test_1847_compares_hp_once_and_excludes_equal(self):
        for own, other, damage, healed in ((1000, 900, 50, 0), (1000, 1000, 100, 0),
                                           (999, 1000, 100, 700)):
            b, u, v = duel(1847)
            u.hp, v.hp = own, other
            souls.start(b, u, v)
            self.assertEqual(b.damage(v, u, 100, '攻击'), damage)
            v.hp = 0
            souls.after_turn(b, u, v)
            self.assertEqual(u.hp, own - damage + healed)

    def test_1898_hits_and_pp_checked_at_callback(self):
        for mid, ailment in ((37683, '失明'), (28906, '失神')):
            b, u, v = duel(1898)
            souls.used(b, cast(u, v, mid, invalid=True))
            souls.used(b, cast(u, v, mid, missed=True))
            self.assertEqual(v.status, {})
            souls.used(b, cast(u, v, mid))
            self.assertEqual(set(v.status), {ailment})
            v.give('免异常', 2)
            u.spend_pp(mid)
            souls.used(b, cast(u, v, mid))
            self.assertEqual(set(v.status), {ailment})
            b.pp(u, 1)
            souls.used(b, cast(u, v, mid))
            self.assertEqual(set(v.status), {'睡眠'})

    def test_1898_nonfull_pp_existing_status_and_departed_target(self):
        b, u, v = duel(1898)
        v.status['中毒'] = 5
        u.spend_pp(28906)
        c = cast(u, v, 28906)
        souls.used(b, c)
        self.assertEqual(v.status, {'中毒': 5})
        v.reset_field()
        v.entries += 1
        souls.used(b, c)
        self.assertEqual(v.status, {})

    def test_1898_after_turn_threshold_and_expiry(self):
        for hp, bonus in ((649, 1), (650, 0), (651, 0)):
            b, u, v = duel(1898)
            u.hp = hp
            souls.after_turn(b, u, v)
            self.assertEqual(u.hp, hp + 350)
            self.assertEqual(souls.priority_bonus(b, u, 37683), 0)
            advance(b)
            self.assertEqual(souls.priority_bonus(b, u, 28906), bonus)
            advance(b)
            self.assertEqual(souls.priority_bonus(b, u, 28906), 0)

    def test_ophelia_unique_live_slot_and_local_fifth(self):
        for mark, power in ((1901, 0), (1940, 160)):
            b, u, v = duel(mark, 4706, bench=(4950,))
            original = v.skills[28886]
            ally = b.teams[0][1]
            u.hp = 200
            b.pp(u, -2)
            ally.hp = 0
            souls.enter(b, u, v)
            self.assertEqual((u.hp, u.pp[28886], u.skills[28886].attack), (200, 3, False))
            ally.reserve.hp = 0
            souls.enter(b, u, v)
            fifth = u.skills[28886]
            self.assertEqual((u.hp, u.pp[28886]), (2000, 5))
            self.assertTrue(fifth.fifth and fifth.attack and fifth.special)
            self.assertEqual((fifth.power, fifth.element, fifth.crit), (power, u.element, .0625))
            self.assertIs(v.skills[28886], original)
            self.assertFalse(original.attack)
            self.assertEqual(original.power, 0)
            # The transformed panel, not the cached status move, reaches strike.
            c = b.execute(u, 28886, True)
            self.assertTrue(c.move.attack and c.move.special)
            self.assertEqual(c.damage > 0, mark == 1940)
            self.assertEqual(u.pp[28886], 4)
            self.assertFalse(duel(mark)[1].skills[28886].attack)
            u.hp = 100
            u.reset_field()
            souls.enter(b, u, v)
            self.assertEqual((u.hp, u.pp[28886], u.skills[28886]), (100, 4, fifth))

    def test_ophelia_morning_stars_decay_only_before_after_turn(self):
        for mark, gain in ((1901, 0), (1940, 200)):
            b, u, v = duel(mark, bench=(2724,))
            u.memory['命运晨星'] = 3
            u.hp = 500
            souls.start(b, u, v)
            self.assertAlmostEqual(u.temp['增伤'], .3)
            self.assertEqual(b.damage(v, u, 100, '攻击'), 70)
            souls.turn_end(b, u, v)
            self.assertEqual((u.hp, u.memory['命运晨星']), (430, 2))
            souls.after_turn(b, u, v)
            self.assertEqual(u.hp, 430 + gain)
            advance(b)
            souls.after_turn(b, u, v)
            self.assertEqual(u.hp, 430 + gain)

    def test_old_rules_and_dead_targets_do_not_receive_new_effects(self):
        for mark in souls.MARKS:
            b, u, v = duel(mark)
            b.rules_version = 4
            u.hp = 50
            before = b.snapshot()
            souls.enter(b, u, v)
            souls.start(b, u, v)
            souls.after_turn(b, u, v)
            self.assertEqual(b.snapshot(), before)
            b.rules_version = 5
            v.hp = 0
            before = v.info()
            souls.used(b, cast(u, v, next(iter(u.skills)), damage=100))
            self.assertEqual(v.info(), before)


if __name__ == '__main__':
    unittest.main()
