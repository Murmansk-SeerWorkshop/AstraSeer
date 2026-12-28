"""I 组受击、护盾和护罩，使用持有者实际配招和对手的真实攻击。"""
import unittest
from unittest.mock import patch

from pvp import trial_extra_i as clauses
from pvp.terms import references
from tests.pvp.test_trial_extra_i import apply, fixture, opposing


def react(b, c, eid, *payload):
    args, = (tuple(a) for e, a in references()['skills'][str(c.id)] if e == eid)
    if eid == 2628:
        callback = clauses.incoming_damage
    elif eid in (817, 1617, 1793):
        callback = clauses.on_attack
    else:
        callback = clauses.shield_broken
    return callback(b, c.user, c.target, c.id, eid, args, *payload)


class ReceivedAttack(unittest.TestCase):
    def test_1626_reflects_only_current_turn_shield_absorption_and_cannot_bounce(self):
        for taken, reflected in ((0, 0), (2, 0), (3, 1), (503, 201)):
            with self.subTest(absorbed=taken):
                b, c = fixture(3516, 38010, first=False)
                u, v = c.user, c.target
                u.shield, u.cover = 600, 250
                u.temp['本回合护盾承伤'] = taken
                self.assertEqual(apply(b, c, 1626), bool(reflected))
                self.assertEqual((u.hp, v.hp), (u.maxhp, v.maxhp-reflected))
                self.assertEqual((u.shield, u.cover, u.temp['本回合护盾承伤']), (600, 250, taken))
        b, c = fixture(3516, 38010, first=False)
        c.user.temp['本回合护盾承伤'] = 500
        c.target.give('弹粉', 2)
        self.assertFalse(apply(b, c, 1626))
        self.assertEqual([e['reason'] for e in b.ledger.report(b)['events']], ['免疫百分比'])
        self.assertEqual((c.user.hp, c.target.hp), (1200, 1200))

    def test_1626_requires_late_valid_hit_and_respects_target_cover_and_resistance(self):
        for flag in ('first', 'invalid', 'missed', 'bonus', 'hit_muted', 'old', 'current'):
            with self.subTest(flag=flag):
                b, c = fixture(3516, 38010, first=False, version=4 if flag == 'old' else 5)
                if flag not in ('old', 'current'):
                    setattr(c, flag, True)
                c.user.temp['本回合护盾承伤'] = 500
                c.target.cover, c.target.resist['百分比'] = 50, 25
                self.assertEqual(apply(b, c, 1626), flag == 'current')
                self.assertEqual((c.target.cover, c.target.maxhp-c.target.hp),
                                 (0, 100) if flag == 'current' else (50, 0))

    def test_817_first_or_late_three_or_one_turns_and_zero_loss(self):
        for uid, sid, turns in ((4648, 28737, 3), (4808, 29127, 1)):
            for late in (False, True):
                b, c = fixture(uid, sid, first=not late)
                u, v = c.user, c.target
                v.acted = late
                self.assertFalse(react(b, c, 817, opposing(c)))
                self.assertTrue(apply(b, c, 817))
                if late:
                    self.assertFalse(react(b, c, 817, opposing(c)))
                u.turn += int(late) + turns - 1
                v.turn, v.acted = u.turn, False
                for flags in ({'missed': True}, {'invalid': True}, {'bonus': True}, {'attack': False}):
                    self.assertFalse(react(b, c, 817, opposing(c, **flags)))
                self.assertTrue(react(b, c, 817, opposing(c, hit_muted=True)))
                self.assertEqual(b.damage(u, v, 20, '攻击'), 20)
                v.turn += 1
                u.turn += 1
                self.assertEqual(b.damage(u, v, 20, '攻击'), 40)
                self.assertFalse(react(b, c, 817, opposing(c)))
                v.turn += 1
                self.assertEqual(b.damage(u, v, 20, '攻击'), 20)

    def test_1617_status_failure_including_conversion_grants_all_six_stages(self):
        for mode in ('success', 'converted', 'blocked'):
            b, c = fixture(4163, 27437)
            u, v = c.user, c.target
            self.assertTrue(apply(b, c, 1617))
            if mode == 'converted':
                b.party[v.side]['星执'] = '石化'
            if mode == 'blocked':
                v.give('免异常', 1)
            self.assertTrue(react(b, c, 1617, opposing(c)))
            self.assertEqual(u.attempts, [('石化', 1)])
            self.assertEqual('星赐' in v.status, mode == 'converted')
            self.assertEqual(v.status.get('石化'), v.turn+2 if mode == 'success' else None)
            self.assertEqual(u.up, 0 if mode == 'success' else 6)
            self.assertTrue(b.purge(u))
            self.assertFalse(react(b, c, 1617, opposing(c)))

    def test_1793_positive_damage_consumes_once_even_at_threshold(self):
        for amount in (777, 778):
            b, c = fixture(4355, 35796)
            c.user.hp = 100
            self.assertFalse(react(b, c, 1793, opposing(c, damage=778)))
            self.assertTrue(apply(b, c, 1793))
            self.assertFalse(b.purge(c.user))
            self.assertFalse(react(b, c, 1793, opposing(c, raw=900, damage=0)))
            self.assertFalse(react(b, c, 1793, opposing(c, damage=778, invalid=True)))
            self.assertIs(react(b, c, 1793, opposing(c, damage=amount)), amount > 777)
            self.assertEqual(c.user.hp, 1200 if amount > 777 else 100)
            c.user.hp = 90
            self.assertFalse(react(b, c, 1793, opposing(c, damage=778)))
            self.assertEqual(c.user.hp, 90)

    def test_2628_samples_levels_at_hit_then_reduces_one_positive_attack(self):
        for levels, percent in (((0, -1), 0), ((2, 3), 25), ((5, 6), 50)):
            b, c = fixture(4971, 38664)
            c.target.stages.update(atk=levels[0], acc=levels[1], spd=-4)
            self.assertIs(apply(b, c, 2628), bool(percent))
            c.target.stages.update(atk=0, acc=0)
            attack = opposing(c)
            self.assertEqual(react(b, c, 2628, '攻击', 0, attack), 0)
            for kind in ('固定', '百分比', '真实'):
                self.assertEqual(react(b, c, 2628, kind, 101, None), 101)
            self.assertEqual(react(b, c, 2628, '攻击', 101, attack), 101*(100-percent)//100)
            self.assertEqual(react(b, c, 2628, '攻击', 101, opposing(c)), 101)

    def test_2628_obeys_reduction_ceiling_then_ignore(self):
        for ceiling, ignore, expected in ((1, 0, 70), (1, .5, 85), (0, .5, 75), (0, 1, 100)):
            b, c = fixture(4971, 38664)
            c.target.stages.update(spd=5, acc=5)
            c.target.temp['减伤上限'] = ceiling
            self.assertTrue(apply(b, c, 2628))
            attack = opposing(c, ignore_reduction=ignore)
            self.assertEqual(react(b, c, 2628, '攻击', 100, attack), expected)
            self.assertEqual(react(b, c, 2628, '攻击', 100, opposing(c)), 100)


class BrokenBarrier(unittest.TestCase):
    def test_1351_cover_spends_only_on_break_and_prevents_one_attack(self):
        b, c = fixture(3637, 26195)
        u, v = c.user, c.target
        self.assertTrue(apply(b, c, 1351))
        self.assertEqual((u.shield, u.cover), (0, 350))
        self.assertFalse(react(b, c, 1351, '护盾'))
        u.cover = 1
        self.assertFalse(react(b, c, 1351, '罩'))
        u.cover = 0
        self.assertTrue(react(b, c, 1351, '罩'))
        self.assertFalse(react(b, c, 1351, '罩'))
        self.assertTrue(b.execute(v, opposing(c).id, False).invalid)
        self.assertFalse(b.execute(v, opposing(c).id, False).invalid)

    def test_28586_shield_and_cover_have_separate_callbacks_and_lifetimes(self):
        for started in (False, True):
            b, c = fixture(4600, 28586)
            u, v = c.user, c.target
            self.assertTrue(apply(b, c, 1754))
            self.assertTrue(apply(b, c, 1388))
            self.assertEqual((u.shield, u.cover), (300, 300))
            self.assertFalse(b.purge(u))
            u.shield = 0
            self.assertFalse(react(b, c, 1388, '盾'))
            self.assertTrue(react(b, c, 1754, '盾'))
            self.assertEqual((v.hp, u.cover), (900, 300))
            self.assertTrue(u.spend('翻倍'))
            self.assertFalse(u.spend('翻倍'))
            self.assertFalse(react(b, c, 1754, '盾'))
            v.temp['行动开始'] = int(started)
            u.cover = 0
            self.assertTrue(react(b, c, 1388, '罩'))
            self.assertEqual(v.value('封攻'), int(not started))
            v.turn += int(started)
            self.assertTrue(v.value('封攻'))
            v.turn += 1
            self.assertFalse(v.value('封攻'))

    def test_1751_exact_status_chance_and_damage_survive_purge_once(self):
        for uid, sid, damage, status, roll in (
                (3532, 25915, 400, '疲惫', .499), (3532, 25915, 400, None, .5),
                (3683, 26301, 400, '失明', None), (3740, 26427, 400, '束缚', None),
                (4163, 34779, 200, '石化', .49)):
            with self.subTest(sid=sid, roll=roll):
                b, c = fixture(uid, sid)
                u, v = c.user, c.target
                self.assertFalse(react(b, c, 1751, '盾'))
                self.assertTrue(apply(b, c, 1751))
                self.assertEqual((u.shield, u.cover), (400, 0))
                self.assertFalse(react(b, c, 1751, '盾'))
                b.purge(u)
                u.shield = 0
                v.temp['行动开始'] = 1
                with patch.object(b.rng, 'random', return_value=roll) as sample:
                    self.assertTrue(react(b, c, 1751, '盾'))
                    self.assertFalse(react(b, c, 1751, '盾'))
                    self.assertEqual(sample.call_count, int(roll is not None))
                self.assertEqual(1200-v.hp, damage)
                self.assertEqual(v.status, {status: v.turn+2} if status else {})

    def test_1752_drain_actual_fixed_loss_then_two_distinct_pp_slots(self):
        b, c = fixture(3516, 25873)
        u, v = c.user, c.target
        u.hp, v.cover = 400, 70
        self.assertTrue(apply(b, c, 1752))
        self.assertEqual(u.shield, 400)
        u.shield = 0
        drain = b.drain

        def nested(*args):
            self.assertFalse(react(b, c, 1752, '盾'))
            return drain(*args)

        with patch.object(b, 'drain', side_effect=nested) as called:
            self.assertTrue(react(b, c, 1752, '盾'))
            called.assert_called_once_with(u, v, 300, '固定')
        self.assertEqual((u.hp, v.hp, v.cover), (630, 970, 0))
        self.assertEqual(list(v.pp.values()).count(0), 2)

    def test_missing_muted_legacy_and_departed_sources_do_not_react(self):
        for flags in ({'missed': True}, {'invalid': True}, {'hit_muted': True}, {'version': 4}):
            b, c = fixture(3532, 25915, version=flags.get('version', 5))
            for name in ('missed', 'invalid', 'hit_muted'):
                setattr(c, name, flags.get(name, False))
            self.assertFalse(apply(b, c, 1751))
            self.assertFalse(c.user.shield)
            self.assertFalse(react(b, c, 1751, '盾'))
        b, c = fixture(3532, 25915)
        self.assertTrue(apply(b, c, 1751))
        c.user.reset_field()
        self.assertFalse(react(b, c, 1751, '盾'))
