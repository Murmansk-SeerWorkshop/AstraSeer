"""Rules-5 B clocks, isolated callbacks and actual casts with opening effects."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from pvp import Battle, trial_effects, trial_extra_b_clock as clock
from pvp.catalog import loadout
from pvp.state import Cast
from pvp.terms import references
from tests.pvp.clause_fixture import clause_battle


def fixture(uid, sid, *, joint=False, version=5):
    moves = [m.id for m in loadout(uid, experimental=True)]
    moves[1] = sid
    owner = dict(uid=uid, panel={'hp': 1800}, moves=moves)
    foe = dict(uid=4422, panel={'hp': 2400})
    make = Battle if joint else clause_battle
    b = make([owner, 3056], [foe, 3056], experimental=True, audit=True, rules_version=version)
    u, v = b.front(0), b.front(1)
    return b, Cast(u, v, u.skills[sid], True)


def args(c, eid):
    return tuple(dict(references()['skills'][str(c.id)])[eid])


def apply(b, c, eid):
    return clock.hit(b, c, eid, args(c, eid))


def event(b, c, eid, phase, *payload):
    return getattr(clock, phase)(b, c.user, c.target, c.id, eid, args(c, eid), *payload)


class TrialBClocks(unittest.TestCase):
    def test_126_three_turns_count_current_and_only_two_stats(self):
        b, c = fixture(3637, 21149)
        u = c.user
        self.assertFalse(event(b, c, 126, 'turn_end'))
        self.assertTrue(apply(b, c, 126))
        self.assertFalse(u.up)
        u.stages['spe'] = 5
        for n in (1, 2, 3):
            self.assertTrue(event(b, c, 126, 'turn_end'))
            self.assertEqual((u.stages['atk'], u.stages['spe'], u.up), (n, 6, 2))
            u.turn += 1
        self.assertFalse(event(b, c, 126, 'turn_end'))

    def test_678_need_a_non_ko_verdict_then_two_future_turns(self):
        b, c = fixture(4706, 37644)
        self.assertFalse(clock.verdict(b, c, 678, args(c, 678), True))
        c.user.turn += 1
        self.assertFalse(event(b, c, 678, 'turn_end'))
        self.assertTrue(clock.verdict(b, c, 678, args(c, 678), False))
        for active in (False, True, True, False):
            self.assertEqual(event(b, c, 678, 'turn_end'), active)
            c.user.turn += 1
        self.assertEqual((c.user.up, c.user.stages['spa']), (1, 2))

    def test_1028_fallback_only_if_no_selected_stage_changed(self):
        b, c = fixture(4649, 28739)
        v = c.target
        self.assertFalse(event(b, c, 1028, 'turn_end'))
        self.assertTrue(apply(b, c, 1028))
        self.assertTrue(event(b, c, 1028, 'turn_end'))
        self.assertEqual(v.stages, {'atk': -2, 'spa': -2, 'spe': -2, 'acc': -2, 'def': 0, 'spd': 0})
        v.stages.update(atk=-6, spa=-6, acc=-6, spe=-5)
        self.assertTrue(event(b, c, 1028, 'turn_end'))
        self.assertEqual(v.hp, 2400)
        v.resist['百分比'] = 25
        self.assertTrue(event(b, c, 1028, 'turn_end'))
        self.assertEqual(v.hp, 1800)
        v.stages['atk'] = 0
        v.give('免弱化', 1)
        self.assertTrue(event(b, c, 1028, 'turn_end'))
        self.assertEqual((v.hp, v.stages['atk']), (1200, 0))
        self.assertTrue(b.purge(c.user))
        self.assertFalse(event(b, c, 1028, 'turn_end'))

    def test_1346_start_roll_failure_and_actual_failure_at_cap(self):
        b, c = fixture(3986, 27019)
        u, v = c.user, c.target
        with patch.object(b.rng, 'random', side_effect=[.5, .49, .01]) as roll:
            self.assertFalse(event(b, c, 1346, 'start'))
            self.assertTrue(apply(b, c, 1346))
            self.assertFalse(event(b, c, 1346, 'start'))
            u.turn += 1
            self.assertTrue(event(b, c, 1346, 'start'))
            self.assertEqual((v.down, u.up), (6, 0))
            u.turn += 1
            self.assertTrue(event(b, c, 1346, 'start'))
            self.assertEqual(set(u.stages.values()), {1})
            u.stages = dict.fromkeys(u.stages, 6)
            u.turn += 1
            self.assertTrue(event(b, c, 1346, 'start'))
            self.assertEqual(set(v.stages.values()), {-2})
            u.turn += 1
            self.assertFalse(event(b, c, 1346, 'start'))
            self.assertEqual(roll.call_count, 3)

    def test_771_use_includes_miss_but_not_attribute_extra_or_stale_cast(self):
        b, c = fixture(4444, 24700)
        u, v = c.user, c.target
        attack = Cast(u, v, u.skills[38382], True)
        with (patch.object(b.rng, 'random', side_effect=[.50, .49, .01]) as roll,
              patch.object(b.rng, 'choice', return_value='烧伤') as draw):
            self.assertFalse(event(b, c, 771, 'used', attack))
            self.assertTrue(apply(b, c, 771))
            self.assertFalse(event(b, c, 771, 'used', attack))
            u.turn += 1
            for wrong in (c, replace(attack, bonus=True), replace(attack, user=v)):
                self.assertFalse(event(b, c, 771, 'used', wrong))
            self.assertFalse(event(b, c, 771, 'used', attack))
            self.assertTrue(event(b, c, 771, 'used', replace(attack, missed=True)))
            self.assertIn('烧伤', v.status)
            v.charges['免异常'] = 1
            self.assertFalse(event(b, c, 771, 'used', replace(attack, invalid=True)))
            self.assertFalse(v.charges['免异常'])
            v.entries += 1
            self.assertFalse(event(b, c, 771, 'used', attack))
            u.turn += 3
            self.assertFalse(event(b, c, 771, 'used', replace(attack)))
            self.assertEqual((roll.call_count, draw.call_count), (3, 2))

    def test_86_only_actual_attribute_use_and_preserve_prior_evasion(self):
        b, c = fixture(5000, 20605)
        u, v = c.user, c.target
        move = Cast(v, u, v.skills[28090], True)
        v.acted = True
        u.temp['闪避'] = .25
        self.assertTrue(apply(b, c, 86))
        self.assertFalse(event(b, c, 86, 'opponent_use', move))
        u.turn += 1
        for wrong in (c, replace(move, bonus=True), replace(move, move=v.skills[36146]),
                      replace(move, bypass=True)):
            self.assertFalse(event(b, c, 86, 'opponent_use', wrong))
        self.assertEqual(u.temp['闪避'], .25)
        self.assertFalse(event(b, c, 86, 'opponent_use', move))
        self.assertEqual(u.temp['闪避'], 1)
        b.purge(u)
        move.missed = True
        self.assertTrue(event(b, c, 86, 'opponent_used', move))
        self.assertEqual(u.temp['闪避'], .25)
        self.assertFalse(event(b, c, 86, 'opponent_use', move))
        self.assertEqual(u.temp['闪避'], .25)

    def test_86_evasion_updates_from_another_listener_survive_cleanup(self):
        b, c = fixture(5000, 20605)
        u, v = c.user, c.target
        self.assertTrue(apply(b, c, 86))
        for changed, expected in ((1.125, .375), (.4, .4)):
            move = Cast(v, u, v.skills[28090], True)
            u.temp['闪避'] = .25
            event(b, c, 86, 'opponent_use', move)
            u.temp['闪避'] = changed
            event(b, c, 86, 'opponent_used', move)
            self.assertEqual(u.temp['闪避'], expected)

    def test_86_interrupted_use_cannot_leak_to_an_attack_or_returning_owner(self):
        b, c = fixture(5000, 20605)
        u, v = c.user, c.target
        move = Cast(v, u, v.skills[28090], True)
        self.assertTrue(apply(b, c, 86))
        event(b, c, 86, 'opponent_use', move)
        self.assertEqual(u.temp['闪避'], 1)
        # No opponent_used after an intervening KO or forced replacement.
        event(b, c, 86, 'opponent_use', replace(move, move=v.skills[36146]))
        self.assertFalse(u.temp['闪避'])
        event(b, c, 86, 'opponent_use', move)
        self.assertEqual(u.temp['闪避'], 1)
        b.switch(0, 1, entering=True)
        b.switch(0, 0, entering=True)
        self.assertFalse(u.temp['闪避'])
        self.assertFalse(event(b, c, 86, 'opponent_use', replace(move)))


class TrialBClockIntegration(unittest.TestCase):
    def test_real_86_only_logs_an_actual_miss(self):
        for mode in ('normal', 'sure', 'party', 'sealed'):
            b, c = fixture(5000, 20605, joint=True)
            u, v = c.user, c.target
            b.execute(u, c.id, True)
            v.stages['acc'] = 6
            if mode == 'sure':
                v.give('必中', 1)
            if mode == 'party':
                b.party[1]['下招必先必中'] = True
            if mode == 'sealed':
                v.give('封属', 1)
            cast = b.execute(v, 28091, False)
            self.assertEqual((cast.missed, cast.invalid), (mode == 'normal', mode == 'sealed'))
            self.assertFalse(u.temp['闪避'])
            logs = [r for r in b.ledger.report(b)['rules'] if r.get('source_skill') == c.id]
            self.assertEqual(len(logs), int(mode == 'normal'))

    def test_real_86_miss_guaranteed_hit_and_expiry(self):
        b, c = fixture(5000, 20605, joint=True)
        u, v = c.user, c.target
        self.assertFalse(b.execute(u, c.id, True).missed)
        v.stages['acc'] = 6
        for _ in range(5):
            cast = b.execute(v, 28091, False)
            self.assertTrue(cast.missed)
            self.assertFalse(cast.invalid or u.temp['闪避'])
            u.turn += 1
        self.assertFalse(b.execute(v, 28091, False).missed)
        b, c = fixture(5000, 20605, joint=True)
        b.execute(c.user, c.id, True)
        b.switch(1, 1)
        sure = b.execute(b.front(1), 24779, False)
        self.assertTrue(sure.move.sure)
        self.assertFalse(sure.missed or sure.invalid or c.user.temp['闪避'])

    def test_real_126_isolated_from_old_rules_muting_and_switches(self):
        i = references()['skills']['21149'].index([126, [3, 1]])
        for version in range(1, 6):
            self.assertEqual(trial_effects.covered(21149, rules_version=version)[i], version == 5)
        for version, mute in ((4, False), (5, False), (5, True)):
            b, c = fixture(3637, 21149, joint=True, version=version)
            u = c.user
            if mute:
                u.give('属性命中失效', 1)
            b.step(c.id, 'switch:1')
            self.assertEqual(u.stages['atk'], int(version == 5 and not mute))
            b.switch(0, 1)
            b.switch(0, 0)
            b.end_phase()
            self.assertFalse(u.stages['atk'])

    def test_real_678_verdict_never_grants_on_a_miss_or_ko(self):
        for mode in ('normal', 'miss', 'ko'):
            b, c = fixture(4706, 37644, joint=True)
            u, v = c.user, c.target
            if mode == 'miss':
                v.temp['闪避'] = 1
            else:
                u.give('必中', 1)
            if mode == 'ko':
                v.hp = 1
            cast = b.execute(u, c.id, True)
            self.assertEqual(cast.missed, mode == 'miss')
            self.assertEqual(not v.hp, mode == 'ko')
            b.verdict(cast)
            before = u.stages['spa']
            u.turn += 1
            b.finish_conditions(with_hooks=True)
            self.assertEqual(u.stages['spa']-before, int(mode == 'normal'))

    def test_real_1028_follows_opponent_switch_and_leaves_owner(self):
        b, c = fixture(4649, 28739, joint=True)
        u, v = c.user, c.target
        u.give('必中', 1)
        b.execute(u, c.id, True)
        b.switch(1, 1)
        successor = b.front(1)
        successor.give('免弱化', 1)
        before = successor.hp
        b.end_phase()
        self.assertEqual(v.hp, v.maxhp)
        self.assertEqual(before-successor.hp, successor.maxhp//3)
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertFalse(event(b, c, 1028, 'turn_end'))

    def test_real_1346_follows_original_shield_and_starts_next_turn(self):
        b, c = fixture(3986, 27019, joint=True)
        u, v = c.user, c.target
        before = u.shield
        u.give('必中', 1)
        b.execute(u, c.id, True)
        self.assertEqual(u.shield-before, 300)
        b.end_phase()
        self.assertEqual((u.up, v.down), (0, 0))
        b.turn += 1
        b.start()
        self.assertIn((u.up, v.down), ((6, 0), (0, 6)))
        logs = [r for r in b.ledger.report(b)['rules'] if r.get('source_skill') == c.id]
        self.assertEqual([r['phase'] for r in logs], ['回合开始'])

    def test_real_771_first_clause_then_later_attack(self):
        b, c = fixture(4444, 24700, joint=True)
        u, v = c.user, c.target
        b.execute(u, c.id, True)
        self.assertTrue(u.value('免弱化'))
        self.assertFalse(u.attempts)
        b.turn += 1
        b.start()
        with (patch.object(b.rng, 'random', return_value=.30),
              patch.object(b.rng, 'choice', return_value='中毒')):
            b.execute(u, 38382, True)
        self.assertIn('中毒', v.status)
        logs = [r for r in b.ledger.report(b)['rules'] if r.get('source_skill') == c.id]
        self.assertEqual([r['skill'] for r in logs], [38382])
