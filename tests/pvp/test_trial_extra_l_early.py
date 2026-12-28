"""Direct checks for the L group’s early clauses on their actual trial owners."""
from functools import partial
import unittest
from unittest.mock import patch

from pvp import Battle, trial_extra_l as extra
from pvp.state import Cast
from pvp.terms import skill_args
from tests.pvp.test_trial_extra_l import isolated


duel = partial(isolated, enemy_panel={'hp': 2400})


class EnergyClauses(unittest.TestCase):
    def test_860_866_caps_and_cumulative_protection_for_both_souls(self):
        for soul, cap in ((372, 5), (574, 6)):
            b, c = duel(2987, 19100, soul=soul)
            u = c.user
            args = skill_args(c.id, 866, 2)
            self.assertTrue(extra.hit(b, c, 866, args))
            self.assertEqual(u.memory['神耀能量'], 1)
            self.assertFalse(b.immune(u, '异常'))
            c.crit = True
            self.assertTrue(extra.hit(b, c, 866, args))
            self.assertEqual(u.memory['神耀能量'], 3)
            b.purge(u)
            self.assertFalse(b.change(u, -1))
            self.assertFalse(b.inflict(c.target, u, '麻痹'))
            c = Cast(u, c.target, u.skills[24640], True)
            for _ in range(3):
                extra.hit(b, c, 860, skill_args(c.id, 860, 1))
            self.assertEqual(u.memory['神耀能量'], cap)
            self.assertFalse(extra.hit(b, c, 860, (2,)))

    def test_862_power_in_prepare_but_spend_only_once_on_hit(self):
        for soul, layers, left in ((372, 5, 0), (574, 0, 0), (574, 5, 0), (574, 6, 6)):
            with self.subTest(soul=soul, layers=layers):
                b, c = duel(2987, 19103, soul=soul)
                u = c.user
                args = skill_args(c.id, 862, 1)
                u.memory['神耀能量'] = layers
                if layers:
                    for key in ('固有免控', '免弱化'):
                        u.give(key, b.limit, removable=False)
                self.assertFalse(extra.hit(b, c, 862, args))
                self.assertIs(extra.prepare(b, c, 862, args), bool(layers))
                self.assertEqual((c.power, u.memory['神耀能量']), (170+50*layers, layers))
                extra.hit(b, c, 862, args)
                self.assertEqual(u.memory['神耀能量'], left)
                self.assertIs(b.immune(u, '异常'), bool(left))
                self.assertIs(b.immune(u, '弱化'), bool(left))
                self.assertFalse(extra.hit(b, c, 862, args))

    def test_862_blocked_critical_cannot_consume_layers(self):
        b, c = duel(2987, 19103, crit=True)
        c.user.memory['神耀能量'] = 2
        c.target.give('免暴', 1)
        self.assertTrue(extra.prepare(b, c, 862, (50,)))
        b.strike(c)
        self.assertTrue(c.invalid)
        self.assertFalse(extra.hit(b, c, 862, (50,)))
        self.assertEqual(c.user.memory['神耀能量'], 2)

    def test_865_requires_confirmed_ko_before_soul_574_post_ko_reset(self):
        b, c = duel(2987, 19102, soul=574)
        c.user.memory['神耀能量'] = 4
        args = skill_args(c.id, 865, 1)
        self.assertFalse(extra.verdict(b, c, 865, args, True))
        c.target.hp = 0
        self.assertFalse(extra.verdict(b, c, 865, args, False))
        self.assertEqual(c.user.memory['神耀能量'], 4)
        self.assertTrue(extra.verdict(b, c, 865, args, True))
        self.assertEqual(c.user.memory['神耀能量'], 6)
        self.assertNotIn('神耀先制', c.user.effects)


class EarlyTrialActions(unittest.TestCase):
    def test_914_and_1438_use_target_condition_and_action_clock(self):
        for uid, sid, eid, key, turns, arity in ((3886, 37810, 914, '技能无效', 1, 3),
                                                 (4971, 38662, 1438, '封属', 2, 1)):
            for acted in (False, True):
                b, c = duel(uid, sid)
                args = skill_args(sid, eid, arity)
                v = c.target
                v.acted = acted
                v.status['冰封'] = 2
                v.stages['spa'] = 1
                state = b.rng.getstate()
                self.assertFalse(extra.hit(b, c, eid, args))
                if eid == 914:
                    v.status['冻伤'] = 2
                else:
                    v.stages['spe'] = -2
                self.assertTrue(extra.hit(b, c, eid, args))
                self.assertEqual(b.rng.getstate(), state)
                self.assertEqual(v.value(key), int(not acted))
                v.turn += int(acted)+turns-1
                self.assertTrue(v.value(key))
                v.turn += 1
                self.assertFalse(v.value(key))

    def test_1500_shield_extends_upper_endpoint_but_cover_does_not(self):
        for shield, cover, upper in ((0, 0, 5), (0, 300, 5), (1, 0, 8)):
            for chosen in (3, upper):
                b, c = duel(3986, 33889)
                c.user.shield, c.user.cover = shield, cover
                with patch.object(b.rng, 'randint', return_value=chosen) as draw:
                    self.assertTrue(extra.prepare(b, c, 1500, skill_args(c.id, 1500, 3)))
                    draw.assert_called_once_with(3, upper)
                self.assertEqual((c.hits, c.user.shield, c.user.cover), (chosen, shield, cover))

    def test_1738_requires_some_removal_and_an_open_blessing_for_current_turn_seal(self):
        for blessing in (None, '贤之庇护', '威之庇护', '霸之庇护'):
            b, c = duel(4288, 27754)
            u, v = c.user, c.target
            args = skill_args(c.id, 1738, 2)
            if blessing:
                u.memory[blessing] = 1
            self.assertFalse(extra.hit(b, c, 1738, args))
            self.assertFalse(u.attempts or v.value('封属'))
            for p in (u, v):
                p.give('先制', 2)
                p.stages.update(atk=1, spe=-2)
            self.assertTrue(extra.hit(b, c, 1738, args))
            for p in (u, v):
                self.assertEqual((p.value('先制'), p.up, p.stages['spe']), (0, 0, -2))
            self.assertIn('害怕', v.status)
            self.assertEqual(v.value('封属'), int(bool(blessing)))
            v.turn += 1
            self.assertFalse(v.value('封属'))

    def test_1738_one_clear_is_enough_even_if_fear_is_blocked(self):
        b, c = duel(4288, 27754)
        c.user.memory['威之庇护'] = 1
        c.user.stages['acc'] = 1
        c.target.give('免异常', 1, removable=False)
        self.assertTrue(extra.hit(b, c, 1738, (100, 6)))
        self.assertFalse(c.target.status)
        self.assertTrue(c.target.value('封属'))

    def test_1774_pure_priority_depends_on_actual_opposing_selection(self):
        b, c = duel(3941, 28668)
        u, v = c.user, c.target
        for selected, expected in ((None, 0), (28090, 0), (36141, 1), (36147, 1), (99999, 0)):
            v.temp['选择技能'] = selected is not None
            v.temp['选择编号'] = selected
            state = b.rng.getstate(), u.info(), v.info(), v.temp.copy()
            for _ in range(2):
                self.assertEqual(extra.priority(b, u, c.id, 1774, ()), expected)
            self.assertEqual((b.rng.getstate(), u.info(), v.info(), v.temp), state)

    def test_1858_count_kinds_with_dragon_layers_as_floor(self):
        for levels, changed, expected in ((0, False, 0), (2, True, 200), (7, True, 350)):
            b, c = duel(4421, 28088)
            u, v = c.user, c.target
            u.memory['龙胆'] = levels
            if changed:
                u.stages.update(atk=4, spe=-3)
                u.status.update(烧伤=2, 中毒=2)
            self.assertIs(extra.hit(b, c, 1858, (50,)), bool(expected))
            self.assertEqual(v.maxhp-v.hp, expected)
            v.give('免固定', 1)
            self.assertFalse(extra.hit(b, c, 1858, (50,)))

    def test_1859_full_layers_bypass_clear_requirement_but_do_not_skip_purge(self):
        for levels, lock, expected in ((6, True, 0), (6, False, 250), (7, True, 250), (7, False, 250)):
            b, c = duel(4421, 36132)
            v = c.target
            c.user.memory['龙胆'] = levels
            v.give('先制', 1)
            v.give('免固定', 1, removable=False)
            if lock:
                v.give('锁回合', 1)
            self.assertIs(extra.hit(b, c, 1859, (250,)), bool(expected))
            self.assertEqual((v.maxhp-v.hp, v.value('先制')), (expected, int(lock)))
            if expected:
                self.assertEqual(b.ledger.report(b)['events'][-1]['kind'], '真实')

    def test_1876_all_drops_clear_but_only_real_transfer_seals_once(self):
        for lock in ('', '锁弱化', '免弱化'):
            b, c = duel(4644, 37354)
            u, v = c.user, c.target
            self.assertFalse(extra.hit(b, c, 1876, (1,)))
            u.stages.update(atk=-2, spe=-3, spa=1)
            if lock:
                (u if lock == '锁弱化' else v).give(lock, 1)
            v.stages['atk'] = -6
            self.assertIs(extra.hit(b, c, 1876, (1,)), lock != '锁弱化')
            self.assertEqual((u.down, u.up), (2 if lock == '锁弱化' else 0, 1))
            self.assertEqual((v.stages['atk'], v.stages['spe']), (-6, 0 if lock else -3))
            self.assertEqual(v.charges['技能无效'], int(not lock))
            if not lock:
                self.assertTrue(b.execute(v, 36141, True).invalid)
                self.assertFalse(v.charges['技能无效'])


def live_battle(uid, side=0, *, foe=4422, fast=True, version=5):
    teams = ([dict(uid=uid, panel={'hp': 10000, 'spe': 500 if fast else 100}), 2724],
             [dict(uid=foe, panel={'hp': 10000, 'spe': 300}), 2724])
    b = Battle(*(teams[::-1] if side else teams), seed=2, experimental=True,
               rules_version=version, audit=True)
    return b, b.front(side), b.front(1-side)


class EarlyBattleIntegration(unittest.TestCase):
    def test_862_keeps_layers_after_crit_block_then_pays_on_next_hit(self):
        b, u, v = live_battle(2987)
        b.execute(u, 24640, True)
        self.assertEqual(u.memory['神耀能量'], 2)
        u.give('必暴', 1)
        v.charges['抵暴'] = 1
        before = u.pp[19103]
        blocked = b.execute(u, 19103, True)
        self.assertTrue(blocked.invalid)
        self.assertEqual((blocked.power, u.memory['神耀能量']), (270, 2))
        landed = b.execute(u, 19103, True)
        self.assertFalse(landed.invalid)
        self.assertEqual((landed.power, u.memory['神耀能量'], u.pp[19103]), (270, 0, before-2))

    def test_914_freezes_only_one_action_in_either_order(self):
        for side in (0, 1):
            for first in (True, False):
                b, u, v = live_battle(3886, side, foe=2987, fast=first)
                v.status['冻伤'] = 4
                before = v.pp[19103]
                b.step(*((19103, 37810) if side else (37810, 19103)))
                self.assertEqual(b.initiative[0] == side, first)
                self.assertEqual(v.pp[19103], before-1)
                events = [e for e in b.ledger.report(b)['events'] if e['skill'] == 19103]
                self.assertEqual(events[0]['reason'] == '技能无效', first)
                self.assertEqual(b.execute(v, 24640, True).invalid, not first)

    def test_1500_all_segments_precede_single_purge_and_pp_clear(self):
        for shield, muted, count in ((True, False, 8), (False, False, 5), (True, True, 1)):
            b, u, v = live_battle(3986)
            self.assertTrue(u.shield)  # Soul 1246, from the actual opening.
            if not shield:
                b.clear_shield(u)
            if muted:
                u.charges['命中失效'] = 1
            u.give('必中', 1)
            v.give('减伤', 1, .1)
            v.stages['atk'] = 2
            with patch.object(b.rng, 'randint', side_effect=lambda low, high: high):
                c = b.execute(u, 33889, True)
            self.assertEqual(c.hits, count)
            report = b.ledger.report(b)
            events = [e['kind'] for e in report['events'] if e['skill'] == 33889]
            self.assertEqual(events, ['攻击']*count + ([] if muted else ['真实']))
            self.assertEqual(sum(n == 0 for n in v.pp.values()), 0 if muted else 2)
            self.assertEqual(v.stages['atk'], 2 if muted else 0)

    def test_1738_open_blessing_still_seals_when_fear_is_immune(self):
        for opened in (False, True):
            b, u, v = live_battle(4288)
            if opened:
                u.stages['atk'] = -1
            b.end_phase()
            b.turn += 1
            b.start()
            self.assertEqual(u.memory['威之庇护'], int(opened))
            u.stages['def'] = 1
            v.give('免异常', 1, removable=False)
            b.execute(u, 27754, True)
            self.assertFalse(v.status)
            self.assertEqual(b.execute(v, 28091, False).invalid, opened)
            v.turn += 1
            self.assertFalse(v.value('封属'))

    def test_1774_slower_user_beats_attack_only_at_real_selection_in_rules_five(self):
        for side in (0, 1):
            for version in range(1, 6):
                for other in (19103, 24640):
                    b, u, v = live_battle(3941, side, foe=2987, fast=False, version=version)
                    b.step(*((other, 28668) if side else (28668, other)))
                    self.assertEqual(b.initiative[0] == side, version == 5 and other == 19103)

    def test_1858_counts_before_soul_gain_and_1859_uses_new_count(self):
        b, u, v = live_battle(4421)
        u.memory['龙胆'] = 6
        b.execute(u, 28088, True)
        self.assertEqual(u.memory['龙胆'], 7)
        self.assertFalse(any(e.removable for e in v.effects.values()))
        b.execute(u, 36132, True)
        events = [(e['skill'], e['kind'], e['raw']) for e in b.ledger.report(b)['events']
                  if e['kind'] in ('固定', '真实')]
        self.assertEqual(events, [(28088, '固定', 300), (36132, '真实', 250)])

    def test_1876_checks_immunity_after_slot_one_purge(self):
        for first, removable in ((True, True), (True, False), (False, True)):
            b, u, v = live_battle(4644)
            u.stages['atk'] = -2
            v.give('免异常', 1, removable=False)
            v.give('免弱化', 1, removable=removable)
            b.execute(u, 37354, first)
            transferred = first and removable
            self.assertEqual((u.down, v.stages['atk']), (0, -2 if transferred else 0))
            self.assertEqual(b.execute(v, 28091, not first).invalid, transferred)
            self.assertFalse(v.charges['技能无效'])
