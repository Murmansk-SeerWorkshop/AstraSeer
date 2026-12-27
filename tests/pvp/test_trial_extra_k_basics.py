"""Use real trial loadouts to exercise the group K callbacks directly."""
from dataclasses import replace
from unittest import TestCase

from pvp import trial_extra_k_basics as extra
from pvp.state import Cast
from tests.pvp.test_trial_extra_k import cast as isolated_cast


def cast(uid, sid, **flags):
    return isolated_cast(uid, sid, hp=1500, target=2724, target_hp=1500, **flags)


class TrialKKnockout(TestCase):
    def test_587_binds_to_the_hit_and_consumes_once_at_defeat(self):
        for uid, sid in ((3954, 33755), (4677, 37559)):
            with self.subTest(sid=sid):
                b, c = cast(uid, sid)
                u, v = c.user, c.target
                row = (sid, 587, (3, 500))
                self.assertTrue(extra.hit(b, c, *row[1:]))
                self.assertFalse(extra.defeated(b, u, v, *row))
                u.hp = 0
                self.assertFalse(extra.defeated(b, u, v, 0, *row[1:]))
                u.turn += 2
                v.shield = v.cover = 300
                self.assertTrue(extra.defeated(b, u, v, *row))
                self.assertFalse(extra.defeated(b, u, v, *row))
                self.assertEqual((v.hp, v.shield, v.cover), (1000, 300, 300))

    def test_587_floor_expiry_purge_and_retirement(self):
        for case in ('low', 'expired', 'purged', 'sacrifice', 'unarmed', 'suppressed'):
            with self.subTest(case=case):
                b, c = cast(3954, 33755)
                u, v = c.user, c.target
                v.hp = 200
                if case != 'unarmed':
                    extra.hit(b, c, 587, (3, 500))
                if case == 'expired':
                    u.turn += 3
                if case == 'purged':
                    b.purge(u)
                if case == 'sacrifice':
                    b.sacrifice(u)
                if case == 'suppressed':
                    u.temp['不触发遗愿'] = 1
                u.hp = 0
                self.assertIs(extra.defeated(b, u, v, c.id, 587, (3, 500)), case == 'low')
                self.assertEqual(v.hp, 1 if case == 'low' else 200)

    def test_897_only_next_attack_after_non_ko_reduces_independently(self):
        for sid in (33756, 36670):
            with self.subTest(sid=sid):
                b, c = cast(3954, sid)
                u, v = c.user, c.target
                self.assertFalse(extra.verdict(b, c, 897, (1, 50), True))
                self.assertTrue(extra.verdict(b, c, 897, (1, 50), False))
                u.give('减伤', 1, .2)
                self.assertEqual(b.damage(v, u, 100, '真实'), 100)
                self.assertEqual(b.damage(v, u, 100, '攻击'), 40)
                self.assertEqual(b.damage(v, u, 100, '攻击'), 80)

    def test_1101_hit_or_miss_is_exclusive_and_miss_is_not_sacrifice(self):
        b, c = cast(4942, 38523)
        u, v = c.user, c.target
        row = (38523, 1101, (100, 3, 1))
        for other in (c, replace(c, missed=True, invalid=True), replace(c, missed=True, bypass=True),
                      replace(c, missed=True, hit_muted=True), replace(c, missed=True, move=u.skills[38522]),
                      Cast(v, u, v.skills[17226], True, missed=True)):
            self.assertFalse(extra.missed(b, u, v, *row, other))
        self.assertEqual(u.hp, u.maxhp)
        prior = b.rng.getstate()
        self.assertTrue(extra.hit(b, c, *row[1:]))
        self.assertEqual((v.hp, v.down, b.rng.getstate()), (0, 0, prior))
        self.assertTrue(all(v.pp.values()))
        b, c = cast(4942, 38523, missed=True)
        u, v = c.user, c.target
        self.assertTrue(extra.missed(b, u, v, *row, c))
        self.assertEqual((u.hp, u.temp['主动退场'], v.hp), (0, 0, v.maxhp))
        self.assertEqual(sum(pp == 0 for pp in v.pp.values()), 3)
        self.assertEqual(set(v.stages.values()), {-1})
        self.assertFalse(extra.missed(b, u, v, *row, c))

    def test_1147_respects_lock_and_leaves_negative_stages(self):
        b, c = cast(4947, 38539)
        v = c.target
        v.stages.update(atk=2, spe=-2)
        self.assertFalse(extra.verdict(b, c, 1147, (), True))
        v.give('锁强化', 1)
        self.assertFalse(extra.verdict(b, c, 1147, (), False))
        v.turn += 1
        self.assertTrue(extra.verdict(b, c, 1147, (), False))
        self.assertEqual((v.stages['atk'], v.stages['spe']), (0, -2))
        self.assertFalse(extra.verdict(b, c, 1147, (), False))

    def test_2017_next_entrant_loses_priority_for_first_turn(self):
        b, c = cast(4762, 37913, foes=(3954,))
        self.assertFalse(extra.verdict(b, c, 2017, (), False))
        self.assertFalse(extra.verdict(b, c, 2017, (), True))  # Already revived.
        c.target.hp = 0
        c.target.temp['主动退场'] = 1
        self.assertFalse(extra.verdict(b, c, 2017, (), True))
        del c.target.temp['主动退场']
        self.assertTrue(extra.verdict(b, c, 2017, (), True))
        b.switch(1, 1, replacement=True)
        self.assertEqual(b.priority(1, 33751), 0)
        self.assertFalse(b.party[1].get('后继失先'))
        b.front(1).turn += 1
        self.assertEqual(b.priority(1, 33751), 3)


class TrialKBench(TestCase):
    def test_1299_attack_threshold_includes_zero_and_excludes_attribute_moves(self):
        b, c = cast(3550, 25898, allies=(3954,), foes=(4677, 4422))
        u, v = c.user, c.target
        ally = b.teams[0][1]
        _, old, new = b.teams[1]
        old.entries, old.hp, new.hp, ally.hp = 1, 340, 30, 100
        row = (b, u, v, 25898, 1299, ())
        attack = Cast(v, u, v.skills[17226], False, damage=299)
        status = Cast(v, u, v.skills[23977], False)
        self.assertFalse(extra.opponent_used(*row, attack))
        self.assertFalse(extra.opponent_use(*row, status))
        self.assertTrue(extra.hit(b, c, 1299, ()))
        for other in (c, status, replace(attack, damage=300), replace(attack, bonus=True)):
            self.assertFalse(extra.opponent_used(*row, other))
        self.assertFalse(extra.opponent_use(*row, attack))
        self.assertTrue(extra.opponent_used(*row, attack))
        self.assertEqual((old.hp, new.hp, ally.hp), (240, 1, 100))
        # Glossary 598 assigns zero attack damage even to a missed move.
        self.assertTrue(extra.opponent_used(*row, replace(attack, missed=True, damage=0)))
        self.assertEqual((old.hp, new.hp), (140, 1))
        self.assertTrue(extra.opponent_use(*row, status))
        self.assertEqual(ally.hp, 200)
        self.assertTrue(b.purge(u))
        self.assertFalse(extra.opponent_use(*row, status))
        self.assertFalse(extra.opponent_used(*row, attack))

    def test_1299_late_cast_delays_three_opponent_turns_and_checks_entry(self):
        b, c = cast(3550, 25898, allies=(4677,))
        u, v = c.user, c.target
        ally = b.teams[0][1]
        ally.hp = 100
        v.acted = True
        extra.hit(b, c, 1299, ())
        status = Cast(v, u, v.skills[23977], True)
        row = (b, u, v, c.id, 1299, ())
        self.assertFalse(extra.opponent_use(*row, status))
        u.turn += 3
        self.assertTrue(extra.opponent_use(*row, status))
        v.entries += 1
        self.assertFalse(extra.opponent_use(*row, status))
        u.turn += 1
        self.assertFalse(extra.opponent_use(*row, replace(status)))
        self.assertEqual(ally.hp, 200)

    def test_1306_never_entered_only_respects_bench_protection_and_one_hp(self):
        b, c = cast(3550, 31582, foes=(3954, 4677, 4422, 4947), damage=350)
        front, old, low, normal, dead = b.teams[1]
        old.entries, old.hp, low.hp, normal.hp, dead.hp = 1, 350, 90, 400, 0
        self.assertFalse(extra.hit(b, c, 1306, ()))
        c.damage = 349
        old.memory['宁界之律'] = 5
        self.assertFalse(extra.hit(b, c, 1306, ()))
        old.memory.clear()
        self.assertTrue(extra.hit(b, c, 1306, ()))
        self.assertEqual([p.hp for p in b.teams[1]], [front.maxhp, 350, 1, 300, 0])

    def test_1307_heals_all_living_bench_only_on_non_ko(self):
        b, c = cast(3550, 31582, allies=(3954, 4677, 4422, 4947))
        front, old, normal, dead, blocked = b.teams[0]
        front.hp = old.hp = normal.hp = blocked.hp = 100
        old.entries, dead.hp = 1, 0
        blocked.give('禁疗', 1)
        self.assertFalse(extra.verdict(b, c, 1307, (100,), True))
        self.assertTrue(extra.verdict(b, c, 1307, (100,), False))
        self.assertEqual([p.hp for p in b.teams[0]], [100, 200, 200, 0, 100])

    def test_1381_reflection_needs_successful_purge_and_obeys_action_order(self):
        b, c = cast(4364, 35842)
        u, v = c.user, c.target
        v.acted = True
        v.effects.clear()
        self.assertFalse(extra.hit(b, c, 1381, (2,)))
        v.give('先制', 2)
        v.give('锁回合', 1)
        self.assertFalse(extra.hit(b, c, 1381, (2,)))
        v.turn += 1
        self.assertTrue(extra.hit(b, c, 1381, (2,)))
        self.assertFalse(v.value('先制') or u.value('弹控'))
        u.turn += 1
        self.assertFalse(b.inflict(v, u, '烧伤'))
        self.assertIn('烧伤', v.status)
        self.assertNotIn('烧伤', u.status)
        u.turn += 2
        self.assertFalse(u.value('弹控'))

    def test_1702_heals_once_on_voluntary_switch_only(self):
        for uid, sid, amount in ((4599, 28583, 300), (4840, 38163, 200)):
            for mode in ('voluntary', 'expelled', 'defeated'):
                with self.subTest(sid=sid, mode=mode):
                    b, c = cast(uid, sid, allies=(dict(uid=2724, panel={'hp': 1000}),))
                    ally = b.teams[0][1]
                    ally.hp = 100
                    self.assertTrue(extra.hit(b, c, 1702, (amount,)))
                    if mode == 'defeated':
                        c.user.hp = 0
                    b.switch(0, 1, entering=mode == 'expelled', replacement=mode == 'defeated')
                    self.assertEqual(ally.hp, 100 + (amount if mode == 'voluntary' else 0))
                    self.assertNotIn('星祈', c.user.marks)
