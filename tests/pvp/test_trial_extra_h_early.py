"""H, first 16 EIDs. Exercise actual trial skills and the follow-up listeners."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from pvp import trial_extra_h_early as extra
from pvp.catalog import loadout
from pvp.state import Cast
from pvp.terms import references, trigger_tag
from tests.pvp.test_trial_extra_h import isolated_battle


def fixture(uid, sid, *, first=True):
    ids = [m.id for m in loadout(uid, experimental=True)]
    if sid not in ids:
        ids[0] = sid
    b = isolated_battle([dict(uid=uid, moves=ids, panel={'hp': 1200})],
                        [dict(uid=4422, panel={'hp': 2000})])
    u, v = b.front(0), b.front(1)
    v.acted = not first
    return b, Cast(u, v, u.skills[sid], first)


def args(c, eid):
    return tuple(dict(references()['skills'][str(c.id)])[eid])


def activate(b, c, eid):
    return extra.hit(b, c, eid, args(c, eid))


def event(b, c, eid, phase, *payload):
    return getattr(extra, phase)(b, c.user, c.target, c.id, eid, args(c, eid), *payload)


def attack(c, **options):
    return Cast(c.user, c.target, next(m for m in c.user.skills.values() if m.attack), True, **options)


class DelayedEffects(unittest.TestCase):
    def test_all_source_signatures_declare_both_activation_and_listeners(self):
        for eid, (tag, phases, sources) in extra.CLAUSES.items():
            self.assertEqual(tag, trigger_tag(eid))
            self.assertIn('hit', phases)
            self.assertGreater(len(phases), 1)
            for phase in phases:
                self.assertTrue(callable(getattr(extra, phase)))
            for sid, values in sources.items():
                self.assertIn([eid, list(values)], references()['skills'][str(sid)])

    def test_169_fatigue_at_end_rolls_once_and_is_purgeable(self):
        b, c = fixture(3389, 25533)
        with patch.object(b.rng, 'random', side_effect=[.7, .699]) as roll:
            self.assertFalse(event(b, c, 169, 'turn_end'))
            self.assertTrue(activate(b, c, 169))
            self.assertFalse(event(b, c, 169, 'turn_end'))
            c.user.turn += 1
            self.assertTrue(event(b, c, 169, 'turn_end'))
            self.assertEqual(c.target.status, {'疲惫': c.target.turn+2})
            b.purge(c.user)
            self.assertFalse(event(b, c, 169, 'turn_end'))
            self.assertEqual(roll.call_count, 2)

    def test_169_converted_fatigue_cannot_log_a_success(self):
        b, c = fixture(3389, 25533)
        activate(b, c, 169)
        b.party[c.target.side]['星执'] = '疲惫'
        with patch.object(b.rng, 'random', return_value=0):
            self.assertFalse(event(b, c, 169, 'turn_end'))
        self.assertEqual(set(c.target.status), {'星赐'})

    def test_571_no_repeat_or_early_damage_and_expiry_is_consumed(self):
        for uid, sid, turns in ((3541, 25940, 2), (4355, 35795, 5), (4599, 37130, 4), (4717, 37749, 3)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            self.assertTrue(activate(b, c, 571))
            for _ in range(turns):
                self.assertFalse(activate(b, c, 571))
                self.assertFalse(event(b, c, 571, 'turn_end'))
                u.turn += 1
            v.cover = 25
            self.assertTrue(event(b, c, 571, 'turn_end'))
            self.assertFalse(event(b, c, 571, 'turn_end'))
            self.assertEqual(v.hp, 1525)
            self.assertTrue(activate(b, c, 571))
            b.purge(u)
            u.turn += turns
            self.assertFalse(event(b, c, 571, 'turn_end'))

    def test_796_drain_recomputes_current_hp_and_heals_only_loss(self):
        b, c = fixture(4444, 29346)
        u, v = c.user, c.target
        u.hp, v.hp, v.cover = 200, 803, 100
        self.assertFalse(event(b, c, 796, 'turn_end'))
        self.assertTrue(activate(b, c, 796))
        self.assertTrue(event(b, c, 796, 'turn_end'))
        self.assertEqual((u.hp, v.hp), (300, 703))
        u.turn += 3
        self.assertTrue(event(b, c, 796, 'turn_end'))
        self.assertEqual((u.hp, v.hp), (475, 528))
        u.turn += 1
        self.assertFalse(event(b, c, 796, 'turn_end'))

    def test_812_only_speed_and_one_turn_end(self):
        for speed, loss in ((-2, 0), (0, 0), (2, 750)):
            b, c = fixture(4633, 28702)
            u, v = c.user, c.target
            self.assertTrue(activate(b, c, 812))
            u.stages.update(spe=speed, atk=4)
            v.resist['百分比'] = 25
            self.assertEqual(event(b, c, 812, 'turn_end'), bool(loss))
            self.assertEqual(v.hp, 2000-loss)
            self.assertFalse(event(b, c, 812, 'turn_end'))

    def test_726_only_the_opponents_first_attack_in_the_next_two_turns(self):
        for sid in (19219, 38384):
            b, c = fixture(4444, sid)
            u, v = c.user, c.target
            incoming = Cast(v, u, v.skills[36146], True)
            self.assertTrue(activate(b, c, 726))
            self.assertFalse(event(b, c, 726, 'opponent_use', incoming))
            for _ in range(2):
                u.turn += 1
                v.turn += 1
                for wrong in (c, replace(incoming, first=False), replace(incoming, move=v.skills[28090])):
                    self.assertFalse(event(b, c, 726, 'opponent_use', wrong))
                current = replace(incoming)
                self.assertTrue(event(b, c, 726, 'opponent_use', current))
                self.assertTrue(current.invalid)
                self.assertFalse(v.charges['封攻'])
                self.assertTrue(b.execute(v, 36146, True).invalid)
            u.turn += 1
            v.turn += 1
            self.assertFalse(event(b, c, 726, 'opponent_use', incoming))
            self.assertFalse(b.execute(v, 36146, True).invalid)

    def test_726_does_not_replace_pending_or_nonremovable_bans(self):
        b, c = fixture(4444, 38384)
        u, v = c.user, c.target
        activate(b, c, 726)
        u.turn += 1
        v.give('封攻', 4, later=True, removable=False)
        old = replace(v.effects['封攻'])
        incoming = Cast(v, u, v.skills[36146], True)
        self.assertTrue(event(b, c, 726, 'opponent_use', incoming))
        self.assertTrue(b.execute(v, 36146, True).invalid)
        v.turn += 1
        self.assertFalse(event(b, c, 726, 'opponent_use', replace(incoming, invalid=False)))
        self.assertEqual(v.effects['封攻'], old)
        self.assertFalse(v.charges['封攻'])

    def test_726_does_not_delay_an_existing_one_use_ban(self):
        for key in ('技能无效', '封攻'):
            with self.subTest(key=key):
                b, c = fixture(4444, 38384)
                u, v = c.user, c.target
                activate(b, c, 726)
                b.turn = u.turn = v.turn = 2
                v.charges[key] = 1
                self.assertTrue(b.execute(v, 36146, True).invalid)
                self.assertFalse(v.charges[key])
                self.assertFalse(b.execute(v, 36146, False).invalid)

    def test_726_still_allows_the_invalid_attacks_inherent_purge(self):
        b, c = fixture(4444, 38384)
        u, v = c.user, c.target
        activate(b, c, 726)
        u.turn += 1
        incoming = Cast(v, u, v.skills[36141], True)
        self.assertTrue(event(b, c, 726, 'opponent_use', incoming))
        self.assertTrue(b.execute(v, 36141, True).invalid)
        u.turn += 1
        self.assertFalse(event(b, c, 726, 'opponent_use', replace(incoming, invalid=False)))


class UsedEffects(unittest.TestCase):
    def test_427_direct_attack_turns_and_double_defense_immunity(self):
        for uid, sid, delay in ((3541, 23268, 1), (4649, 37382, 0)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            self.assertFalse(event(b, c, 427, 'used', attack(c)))
            self.assertTrue(activate(b, c, 427))
            self.assertEqual(event(b, c, 427, 'used', c), not delay)
            u.turn += delay
            for flag in ('missed', 'invalid', 'hit_muted', 'bonus'):
                self.assertFalse(event(b, c, 427, 'used', attack(c, **{flag: True})))
            self.assertTrue(event(b, c, 427, 'used', attack(c)))
            self.assertEqual((v.stages['def'], v.stages['spd'], v.down), (delay-2, delay-2, 2))
            v.give('免弱化', 1)
            self.assertFalse(event(b, c, 427, 'used', attack(c)))

    def test_584_single_ko_roll_on_valid_attacks_including_zero_damage(self):
        b, c = fixture(4762, 29047)
        self.assertTrue(activate(b, c, 584))
        with patch.object(b.rng, 'random', side_effect=[.15, .149, .149]) as roll:
            self.assertFalse(event(b, c, 584, 'used', c))
            c.user.turn += 1
            self.assertFalse(event(b, c, 584, 'used', attack(c, missed=True)))
            interrupted = attack(c)
            interrupted.interrupted = True
            self.assertFalse(event(b, c, 584, 'used', interrupted))
            self.assertFalse(event(b, c, 584, 'used', attack(c)))
            c.target.shield = 999
            c.target.give('免秒杀', 1)
            self.assertFalse(event(b, c, 584, 'used', attack(c)))
            self.assertEqual(c.target.hp, c.target.maxhp)
            c.target.turn += 1
            self.assertTrue(event(b, c, 584, 'used', attack(c)))
            self.assertEqual((c.target.hp, c.target.shield, roll.call_count), (0, 999, 3))

    def test_923_first_only_drains_fixed_hp_and_delays_when_second(self):
        for first in (False, True):
            b, c = fixture(4749, 29025, first=first)
            u, v = c.user, c.target
            u.hp, v.resist['固定'] = 400, 25
            self.assertTrue(activate(b, c, 923))
            self.assertEqual(event(b, c, 923, 'used', c), first)
            self.assertEqual((u.hp, v.hp), (625, 1775) if first else (400, 2000))
            u.turn += 4
            self.assertEqual(event(b, c, 923, 'used', attack(c)), not first)

    def test_927_pre_heal_threshold_and_nominal_damage_follow_29456(self):
        for uid, sid, n in ((4004, 27067, 600), (4004, 29412, 600), (4219, 27579, 600),
                            (4258, 27638, 400)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            u.hp = 600
            self.assertTrue(activate(b, c, 927))
            self.assertTrue(event(b, c, 927, 'used', c))
            self.assertEqual((u.hp, v.hp), (600+n, 2000))
            u.hp = 599
            u.give('禁疗', 1)
            self.assertTrue(event(b, c, 927, 'used', attack(c, invalid=True)))
            self.assertEqual((u.hp, v.hp), (599, 2000-n))
            b.purge(u)
            self.assertFalse(event(b, c, 927, 'used', c))

    def test_927_two_equipped_sources_do_not_double_apply(self):
        b, c = fixture(4004, 27067)
        other = replace(c, move=c.user.skills[29412])
        activate(b, c, 927)
        activate(b, other, 927)
        c.user.hp = 20
        self.assertFalse(event(b, c, 927, 'used', other))
        self.assertTrue(event(b, other, 927, 'used', other))
        self.assertEqual(c.user.hp, 620)

    def test_1004_double_only_when_strictly_greater_even_on_later_miss(self):
        for uid, sid, amount in ((4647, 28735, 200), (3237, 30132, 150)):
            b, c = fixture(uid, sid)
            self.assertTrue(activate(b, c, 1004))
            c.target.hp = c.user.hp
            self.assertTrue(event(b, c, 1004, 'used', c))
            self.assertTrue(event(b, c, 1004, 'used', attack(c, missed=True)))
            self.assertEqual(c.target.hp, 1200-3*amount)
            self.assertFalse(event(b, c, 1004, 'used', attack(c, bonus=True)))

    def test_1027_only_without_positive_stages(self):
        b, c = fixture(4872, 29269)
        c.user.stages.update(acc=1, atk=-3)
        self.assertTrue(activate(b, c, 1027))
        self.assertFalse(event(b, c, 1027, 'used', c))
        c.user.stages['acc'] = 0
        self.assertTrue(event(b, c, 1027, 'used', c))
        self.assertEqual(c.target.hp, 1700)

    def test_1035_initial_success_or_delayed_fallback_after_immunity(self):
        for uid, sid, initial, fallback in ((3740, 26427, '冰封', '束缚'), (4586, 28534, '害怕', '害怕'),
                                            (4649, 28740, '焚烬', '害怕')):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            with patch.object(b.rng, 'random', return_value=.05):
                self.assertTrue(activate(b, c, 1035))
                self.assertIn(initial, v.status)
                v.status.clear()
                u.turn += 1
                self.assertFalse(event(b, c, 1035, 'used', attack(c)))
                v.charges['免异常'] = 1
                self.assertTrue(activate(b, c, 1035))
                self.assertFalse(event(b, c, 1035, 'used', attack(c)))
                u.turn += 1
                self.assertFalse(event(b, c, 1035, 'used', attack(c, missed=True)))
                self.assertTrue(event(b, c, 1035, 'used', attack(c)))
                self.assertIn(fallback, v.status)
                v.status.clear()
                u.turn += args(c, 1035)[2]
                self.assertFalse(event(b, c, 1035, 'used', attack(c)))

    def test_28740_both_clauses_in_order_with_independent_attack_gates(self):
        b, c = fixture(4649, 28740)
        u, v = c.user, c.target
        with patch.object(b.rng, 'random', side_effect=[.80, .60, .59]) as roll:
            self.assertTrue(activate(b, c, 1035))
            self.assertTrue(activate(b, c, 1105))
            for turn, key in enumerate(('atk', 'spa'), 1):
                u.turn += 1
                u.stages.update(atk=0, spa=0)
                u.stages[key] = 6
                self.assertFalse(event(b, c, 1105, 'used', attack(c, hit_muted=True)))
                self.assertEqual(event(b, c, 1035, 'used', attack(c)), turn == 2)
                before = v.hp
                self.assertTrue(event(b, c, 1105, 'used', attack(c)))
                self.assertEqual(before-v.hp, min(before, u.stat(key)//2))
            self.assertIn('害怕', v.status)
            self.assertEqual(roll.call_count, 3)

    def test_1036_two_future_attacks_only_after_successful_purge(self):
        for uid, sid, damage in ((4605, 37136, 260), (4861, 38227, 300)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            v.give('锁回合', 1)
            v.give('免异常', 3)
            self.assertFalse(activate(b, c, 1036))
            self.assertFalse(event(b, c, 1036, 'used', c))
            v.turn += 1
            self.assertTrue(activate(b, c, 1036))
            self.assertFalse(v.value('免异常'))
            self.assertFalse(event(b, c, 1036, 'used', c))
            self.assertFalse(event(b, c, 1036, 'used', attack(c, invalid=True)))
            u.turn += 6
            b.purge(u)
            for active in (True, True, False):
                self.assertEqual(event(b, c, 1036, 'used', attack(c)), active)
            self.assertEqual(v.hp, 2000-2*damage)

    def test_1036_repeat_can_spend_an_old_charge_without_spending_the_new_one(self):
        b, c = fixture(4605, 37136)
        for prior in (False, True):
            cast = replace(c)
            c.target.give('免异常', 2)
            self.assertTrue(activate(b, cast, 1036))
            self.assertEqual(event(b, c, 1036, 'used', cast), prior)
        for active in (True, True, False):
            self.assertEqual(event(b, c, 1036, 'used', attack(c)), active)
        self.assertEqual(c.target.hp, 1220)

    def test_1162_failed_fear_arms_only_one_positive_attack_loss(self):
        for uid, sid in ((3541, 25939), (4586, 28533), (3541, 29016)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            self.assertFalse(event(b, c, 1162, 'used', c))
            self.assertTrue(activate(b, c, 1162))
            with patch.object(b.rng, 'random', return_value=.01):
                self.assertTrue(event(b, c, 1162, 'used', c))
                self.assertIn('害怕', v.status)
                self.assertEqual(event(b, c, 1162, 'incoming_damage', '攻击', 400, None), 400)
                v.status.clear()
                v.charges['免异常'] = 1
                self.assertTrue(event(b, c, 1162, 'used', attack(c, missed=True)))
            u.turn += args(c, 1162)[0]
            self.assertFalse(event(b, c, 1162, 'used', c))
            for kind, n in (('固定', 350), ('百分比', 350), ('真实', 350), ('攻击', 0)):
                self.assertEqual(event(b, c, 1162, 'incoming_damage', kind, n, None), n)
            incoming = Cast(v, u, v.skills[36141], False, hits=2)
            self.assertEqual(event(b, c, 1162, 'incoming_damage', '攻击', 350, incoming), 50)
            self.assertEqual(event(b, c, 1162, 'incoming_damage', '攻击', 350, incoming), 350)

    def test_1162_two_sources_roll_and_reduce_only_once(self):
        b, c = fixture(3541, 25939)
        other = replace(c, move=c.user.skills[29016])
        self.assertTrue(activate(b, other, 1162))
        self.assertTrue(activate(b, c, 1162))
        with patch.object(b.rng, 'random', return_value=.8) as roll:
            self.assertFalse(event(b, other, 1162, 'used', c))
            self.assertTrue(event(b, c, 1162, 'used', c))
            self.assertEqual(roll.call_count, 1)
        self.assertEqual(event(b, other, 1162, 'incoming_damage', '攻击', 200, None), 200)
        self.assertEqual(event(b, c, 1162, 'incoming_damage', '攻击', 200, None), 0)
