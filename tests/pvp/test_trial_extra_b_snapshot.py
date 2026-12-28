"""Use-time HP, reactions before hit, and the opponent's actual recovery."""
import unittest

from pvp import move_rules, trial_extra_b_snapshot as snapshot
from pvp.catalog import loadout
from pvp.state import Cast
from pvp.terms import references
from tests.pvp.clause_fixture import clause_battle


def fixture(uid, sid, *, hp=1000, maximum=1500, enemy_hp=1500, enemy=4422):
    moves = [m.id for m in loadout(uid, experimental=True)]
    moves[0] = sid
    owner = dict(uid=uid, panel={'hp': maximum}, moves=moves)
    b = clause_battle([owner, 3056], [dict(uid=enemy, panel={'hp': 2000}), 3056],
                      experimental=True, audit=True, rules_version=5)
    u, v = b.front(0), b.front(1)
    u.hp, v.hp = hp, enemy_hp
    c = Cast(u, v, u.skills[sid], True, power=u.skills[sid].power)
    # Isolated callbacks can also be tested on the pre-snapshot engine.
    if not hasattr(c, 'user_hp_at_use'):
        c.user_hp_at_use, c.target_hp_at_use = u.hp, v.hp
        c.user_maxhp_at_use, c.target_maxhp_at_use = u.maxhp, v.maxhp
    return b, c


def args(c, eid):
    return tuple(dict(references()['skills'][str(c.id)])[eid])


def hit(b, c, eid):
    return snapshot.hit(b, c, eid, args(c, eid))


def recovery(b, c, gain):
    return snapshot.enemy_heal(b, c.user, b.enemy(c.user), c.id, 746, args(c, 746), gain)


class UseSnapshot(unittest.TestCase):
    def test_1652_counts_only_complete_tenths_of_original_cap(self):
        for hp, increase in ((1001, 0), (901, 0), (900, 20), (801, 20), (800, 40), (1, 180)):
            b, c = fixture(4586, 37002, hp=hp, maximum=1001)
            c.user.limit_hp(500)
            c.user.hp = 400
            self.assertEqual(snapshot.prepare(b, c, 1652, args(c, 1652)), bool(increase))
            self.assertEqual((c.power, c.multiplier), (130+increase, 1))

    def test_1652_guardian_reaction_cannot_increase_power(self):
        b, c = fixture(4586, 37002, hp=1500)
        c.target.give('虚空桎梏', 1)
        move_rules.on_use(b, c)
        self.assertLess(c.user.hp, c.user_hp_at_use)
        self.assertFalse(snapshot.prepare(b, c, 1652, args(c, 1652)))
        self.assertEqual(c.power, 130)

    def test_1672_all_three_amounts_use_fixed_damage_and_heal_actual_loss(self):
        for uid, sid, amount in ((4644, 28724, 300), (4186, 34897, 200), (4706, 37642, 320)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            v.resist['固定'] = 25
            v.cover = 10
            self.assertTrue(hit(b, c, 1672))
            loss = amount*3//4 - 10
            self.assertEqual((u.hp, v.hp, v.cover), (1000+loss, 1500-loss, 0))
            u.give('禁疗', 1)
            self.assertTrue(hit(b, c, 1672))
            self.assertEqual((u.hp, v.hp), (1000+loss, 1500-2*loss-10))

    def test_1672_snapshot_still_allows_drain_if_already_healed_or_cap_reduced(self):
        for reduced in (False, True):
            b, c = fixture(4706, 37642)
            if reduced:
                c.user.limit_hp(1000)
            else:
                b.heal(c.user, 500)
            self.assertEqual(c.user.hp, c.user.maxhp)
            self.assertTrue(hit(b, c, 1672))
            self.assertEqual((c.user.hp, c.target.hp), (c.user.maxhp, 1180))

    def test_mystic_damage_does_not_retroactively_enable_drain_or_curse(self):
        for uid, sid, eid in ((4644, 28724, 1672), (4712, 28935, 1762)):
            b, c = fixture(uid, sid, hp=1500, enemy=4676)
            move_rules.on_use(b, c)
            self.assertEqual((c.user.hp, c.target.hp), (1000, 1500))
            self.assertFalse(hit(b, c, eid))
            self.assertEqual((c.user.hp, c.target.hp, c.user.attempts), (1000, 1500, []))
            c.user.turn += 1
            self.assertFalse(c.user.value('先制'))

    def test_1762_compares_absolute_hp_at_use_and_keeps_success_without_priority(self):
        b, c = fixture(4712, 28935, hp=1400, enemy_hp=1401)
        c.target.hp = 100
        self.assertTrue(hit(b, c, 1762))
        self.assertIn('诅咒', c.target.status)
        c.user.turn += 1
        self.assertFalse(c.user.value('先制'))

    def test_1762_immune_reflected_or_converted_only_grants_next_turn_priority(self):
        for condition in ('免异常', '弹控', '星执者'):
            b, c = fixture(4712, 28935)
            u, v = c.user, c.target
            if condition == '星执者':
                b.party[v.side]['星执者'] = 1
            else:
                v.give(condition, 1)
            self.assertTrue(hit(b, c, 1762))
            self.assertNotIn('诅咒', v.status)
            self.assertEqual('星赐' in v.status, condition == '星执者')
            self.assertEqual('诅咒' in u.status, condition == '弹控')
            self.assertFalse(u.value('先制'))
            base = [b.priority(u.side, mid) for mid in u.skills]
            u.turn += 1
            self.assertEqual([b.priority(u.side, mid) for mid in u.skills], [n+1 for n in base])
            u.turn += 1
            self.assertFalse(u.value('先制'))

    def test_1762_immediate_curse_evolution_is_still_success(self):
        b, c = fixture(4712, 28935)
        c.target.charges['终止衍化'] = 1
        self.assertTrue(hit(b, c, 1762))
        self.assertNotIn('诅咒', c.target.status)
        self.assertTrue({'烈焰诅咒', '致命诅咒', '虚弱诅咒'} & c.target.status.keys())
        c.user.turn += 1
        self.assertFalse(c.user.value('先制'))


class OpponentRecovery(unittest.TestCase):
    def test_746_five_turns_from_hit_and_no_benefit_from_equipping(self):
        b, c = fixture(4600, 37091)
        u = c.user
        self.assertFalse(recovery(b, c, 100))
        c.target.acted = True
        self.assertTrue(hit(b, c, 746))
        for _ in range(5):
            self.assertTrue(recovery(b, c, 102))
            u.turn += 1
        self.assertFalse(recovery(b, c, 100))
        self.assertEqual(u.hp, 1405)

    def test_746_repeated_actual_gains_and_own_healing_limits(self):
        b, c = fixture(4600, 37091)
        u = c.user
        self.assertTrue(hit(b, c, 746))
        for gain in (0, -1, 1):
            self.assertFalse(recovery(b, c, gain))
        u.give('受疗降低', 1, 25)
        self.assertTrue(recovery(b, c, 100))
        self.assertTrue(recovery(b, c, 50))
        self.assertEqual(u.hp, 1090)
        u.give('禁疗', 1)
        self.assertFalse(recovery(b, c, 100))
        u.turn += 1
        self.assertTrue(recovery(b, c, 700))
        self.assertFalse(recovery(b, c, 100))
        self.assertEqual(u.hp, 1500)

    def test_746_follows_the_current_opponent_and_ends_on_purge_or_departure(self):
        b, c = fixture(4600, 37091)
        self.assertTrue(hit(b, c, 746))
        b.switch(1, 1)
        self.assertTrue(recovery(b, c, 100))
        self.assertTrue(b.purge(c.user))
        self.assertFalse(recovery(b, c, 100))
        b, c = fixture(4600, 37091)
        self.assertTrue(hit(b, c, 746))
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertFalse(recovery(b, c, 100))
