"""D late clauses through the rule-5 engine, with trial souls enabled."""
import unittest
from unittest.mock import patch

from pvp import Battle, trial_effects
from pvp.catalog import loadout, skill
from tests.pvp.test_trial_extra_d import bound


def battle(uid, sid, *, foe=4422, allies=(), foes=(), side=0, version=5, seed=1):
    moves = [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[4 if skill(uid, sid, experimental=True).fifth else 0] = sid
    if sid == 31537:
        moves[3] = 31661  # A second attack that can genuinely miss.
    owner = dict(uid=uid, moves=moves, panel={'hp': 5000, 'spe': 700})
    rival = dict(uid=foe, panel={'hp': 5000}) if isinstance(foe, int) else foe
    teams = [owner, *allies], [rival, *foes]
    b = Battle(teams[side], teams[1-side], seed=seed, audit=True, experimental=True,
               rules_version=version)
    return b, b.front(side), b.front(1-side)


class DamageAndProtection(unittest.TestCase):
    def test_1202_single_positive_attack_packet_before_shield(self):
        for side in (0, 1):
            b, u, v = battle(4648, 37385, side=side)
            self.assertEqual(b.execute(u, 37385, True).damage, 0)
            u.shield = 40
            self.assertEqual(b.damage(v, u, 51, '固定'), 51)
            self.assertEqual(b.damage(v, u, 0, '攻击'), 0)
            self.assertEqual(b.damage(v, u, 360, '攻击'), 20)
            self.assertEqual(b.damage(v, u, 360, '攻击'), 360)

    def test_1202_strict_threshold_and_zero_floor(self):
        for damage, loss in ((199, 0), (200, 290)):
            b, c, _ = bound(4648, 37385, 1202, damage=damage)
            trial_effects.hit(b, c)
            self.assertEqual(b.damage(c.target, c.user, 290, '攻击'), loss)
            self.assertEqual(b.damage(c.target, c.user, 290, '攻击'), 290)

    def test_1282_hit_and_miss_are_exclusive(self):
        b, u, v = battle(3541, 31537)
        c = b.execute(u, 31537, True)
        self.assertEqual(v.maxhp-v.hp-c.damage, 500)
        self.assertEqual(u.hp, u.maxhp)
        for mode in ('miss', 'muted', 'invalid', 'legacy', 'different'):
            with self.subTest(mode=mode):
                b, u, v = battle(3541, 31537, version=4 if mode == 'legacy' else 5)
                v.give('闪避攻击', 1)
                if mode == 'muted':
                    u.charges['命中失效'] = 1
                if mode == 'invalid':
                    v.charges['免攻'] = 1
                c = b.execute(u, 31661 if mode == 'different' else 31537, True)
                self.assertEqual(c.missed, mode != 'invalid')
                self.assertEqual(bool(u.hp), mode != 'miss')
                self.assertFalse(u.temp['主动退场'])
                self.assertEqual(v.hp, v.maxhp)

    def test_1479_retires_clears_wing_protection_and_seals_three_turns(self):
        from pvp.trial_extra_l_early import _change_energy

        for uid, sid, soul in ((3886, 33403, 372), (4187, 34905, 574)):
            foe = dict(uid=2987, soul=soul, panel={'hp': 5000})
            b, u, v = battle(uid, sid, foe=foe)
            self.assertTrue(_change_energy(b, v, 3))
            self.assertTrue(v.value('固有免控') and v.value('免弱化'))
            v.stages.update(spe=2, atk=-1)
            v.shield, v.cover = 700, 800
            v.give('减伤', 3, .1)
            b.execute(u, sid, True)
            self.assertTrue(u.temp['主动退场'])
            self.assertEqual((u.hp, v.up, v.down, v.shield, v.cover), (0, 0, 1, 0, 0))
            self.assertEqual(v.memory['神耀能量'], 0)
            self.assertFalse(v.value('固有免控') or v.value('免弱化') or v.value('减伤'))
            seal = v.effects['封属']
            self.assertEqual((seal.start, seal.stop), (2, 5))

    def test_1479_natural_blessing_distinct_from_other_layers_and_muting(self):
        for soul, muted in ((987, False), (2072, False), (987, True)):
            b, u, v = battle(3886, 33403, foe=dict(uid=3711, soul=soul))
            u.charges['命中失效'] = int(muted)
            b.execute(u, 33403, True)
            self.assertEqual(bool(v.memory['自然祝福']), muted)
            self.assertEqual(bool(v.memory['宁界之律']), soul == 2072)
            self.assertEqual(bool(u.hp), muted)

    def test_1479_also_removes_four_layer_fixed_immunity(self):
        from tests.pvp.test_trial_extra_d_early import member

        for uid, sid, opening in ((3886, 33403, 26781), (4187, 34905, 27500)):
            for soul in (372, 574):
                with self.subTest(sid=sid, soul=soul):
                    b, u, v = battle(uid, sid, foe=dict(member(2987, 24640), soul=soul), allies=(4422,))
                    for _ in range(2):
                        b.step(opening, 24640)
                    self.assertEqual(v.memory['神耀能量'], 4)
                    self.assertEqual(b.damage(u, v, 100, '固定'), 0)
                    b.step(sid, 19100)
                    self.assertEqual(b.front(0).uid, 4422)
                    self.assertEqual(v.memory['神耀能量'], 0)
                    self.assertFalse(v.value('免固定'))
                    self.assertEqual(b.damage(b.front(0), v, 100, '固定'), 100)

    def test_2270_only_the_armed_immunity_charge_counters_once(self):
        b, u, v = battle(4706, 28989)
        u.charges['免攻'] = 1
        self.assertTrue(b.execute(v, 36146, True).blocked)
        self.assertNotIn('麻痹', v.status)
        b.execute(u, 28989, False)
        u.give('免攻', 1)
        self.assertTrue(b.execute(v, 36146, True).blocked)
        self.assertNotIn('麻痹', v.status)
        del u.effects['免攻']
        v.charges['穿免攻'] = 1
        self.assertTrue(b.execute(v, 36146, True).pierce)
        self.assertEqual(u.charges['免攻'], 1)
        self.assertNotIn('麻痹', v.status)
        c = b.execute(v, 36146, True)
        self.assertTrue(c.blocked and c.invalid)
        self.assertEqual(v.status['麻痹'], v.turn + 2)
        del v.status['麻痹']
        trial_effects.events(b, u, 'opponent_used', c)
        self.assertNotIn('麻痹', v.status)


class TeamEvents(unittest.TestCase):
    def test_1937_active_switch_only_real_incoming_shield_once(self):
        for uid, sid, shield in ((4706, 28881, 240), (4800, 38102, 350)):
            for mode in ('manual', 'expelled', 'defeated', 'muted', 'legacy'):
                with self.subTest(sid=sid, mode=mode):
                    b, u, v = battle(uid, sid, allies=(4422,), version=4 if mode == 'legacy' else 5)
                    u.charges['命中失效'] = int(mode == 'muted')
                    if not u.skills[sid].attack and mode == 'muted':
                        u.give('属性命中失效', 1)
                    b.execute(u, sid, True)
                    if mode == 'expelled':
                        self.assertTrue(b.expel(u))
                    elif mode == 'defeated':
                        b.ko(v, u)
                        b.resolve_ko()
                    else:
                        b.step('switch:1', 28091)
                    self.assertEqual(b.front(0).shield, shield if mode == 'manual' else 0)
                    self.assertNotIn('后继护盾', b.party[0])
                    if mode != 'defeated':
                        b.switch(0, 0)
                        b.switch(0, 1)
                        self.assertEqual(b.front(0).shield, 0)

    def test_1510_uses_switch_intent_and_next_two_turns_only(self):
        for mode in ('manual', 'expelled', 'defeated', 'purged', 'expired'):
            b, u, v = battle(4600, 37123, foe=2724, foes=(4422,))
            b.step(37123, 12011)
            if mode == 'purged':
                b.purge(u)
            if mode == 'expired':
                b.turn += 2
                b.start()
            with patch.object(b, 'inflict', wraps=b.inflict) as apply:
                if mode == 'expelled':
                    b.expel(v)
                elif mode == 'defeated':
                    b.ko(u, v)
                    b.resolve_ko()
                else:
                    b.step(37123, 'switch:1')
                calls = [call.args[2] for call in apply.call_args_list
                         if call.args[:2] == (u, b.front(1))]
            self.assertEqual(len(set(calls)), 2 if mode == 'manual' else 0, mode)

    def test_1663_ko_automatic_and_manual_selection_both_seats(self):
        for side in (0, 1):
            for manual in (False, True):
                bench = (4422, 4421) if manual else (4421,)
                b, u, v = battle(4800, 38101, foe=2724, foes=bench, side=side)
                v.effects.pop('幻影留命', None)
                v.hp = 1
                b.step(*((38101, 12011) if side == 0 else (12011, 38101)))
                if manual:
                    self.assertEqual(b.pending, (v.side,))
                    self.assertTrue(all(b.teams[v.side][2].pp.values()))
                    b.step(*(('wait', 'switch:2') if side == 0 else ('switch:2', 'wait')))
                    self.assertTrue(all(b.teams[v.side][1].pp.values()))
                newcomer = b.front(v.side)
                self.assertEqual(newcomer.uid, 4421)
                self.assertFalse(any(newcomer.pp.values()))
                b.pp(newcomer, 99)
                trial_effects.events(b, u, 'enemy_entry')
                self.assertTrue(all(newcomer.pp.values()))

    def test_1663_no_award_on_double_fall_sacrifice_or_muted_hit(self):
        for mode in ('both', 'sacrifice', 'muted'):
            b, u, v = battle(4800, 38101, allies=(2724,), foes=(4421,))
            c = b.execute(u, 38101, True)
            if mode == 'both':
                b.ko(v, u)
            if mode == 'sacrifice':
                b.sacrifice(v)
            else:
                b.ko(u, v)
            c.hit_muted = mode == 'muted'
            b.verdict(c)
            b.resolve_ko()
            self.assertTrue(all(b.front(1).pp.values()))


class ExistingClauses(unittest.TestCase):
    def test_1224_purge_and_counterpurge_in_actual_skill_order(self):
        for foe in (2724, 4422):
            b, u, v = battle(3994, 33953, foe=foe)
            v.give('抵减', 1, 20)
            b.execute(u, 33953, True)
            self.assertNotIn('抵减', v.effects)
            # 4422 counter-purges after the hit. The other target leaves
            # both guaranteed critical turns intact.
            self.assertEqual('必暴' in u.effects, foe == 2724)
            if foe == 2724:
                self.assertEqual((u.effects['必暴'].start, u.effects['必暴'].stop), (2, 4))

    def test_1243_and_1807_priority_depend_on_different_sides(self):
        for uid, sid, bonus in ((4358, 35814, 1), (4633, 37302, 2)):
            b, u, v = battle(uid, sid)
            b.clear_stages(v, False)
            base = b.priority(0, sid)
            subject, other = (v, u) if sid == 35814 else (u, v)
            other.stages['def'] = -1
            self.assertEqual(b.priority(0, sid), base)
            subject.stages['def'] = -1
            self.assertEqual(b.priority(0, sid), base+bonus)

    def test_1315_inherent_critical_survives_hit_suppression(self):
        for version in (4, 5):
            b, u, v = battle(3550, 31579, seed=4, version=version)
            u.charges['命中失效'] = 1
            c = b.execute(u, 31579, True)
            self.assertTrue(c.hit_muted)
            self.assertEqual(c.crit, version == 5)

    def test_1633_2026_and_2361_status_target_and_suppression(self):
        for uid, sid, status in ((4633, 37303, '沉默'), (3954, 36669, '睡眠'), (4186, 38147, '狂暴')):
            for muted in (False, True):
                b, u, v = battle(uid, sid)
                u.charges['命中失效'] = int(muted)
                if sid == 37303:
                    u.hp = 1000
                if sid == 38147:
                    v.stages['spe'] = 2
                b.execute(u, sid, True)
                target, other = (v, u) if sid == 37303 else (u, v)
                self.assertEqual(status in target.status, not muted)
                self.assertNotIn(status, other.status)
                if sid == 38147:
                    self.assertEqual((u.stages['spe'], v.stages['spe']), (0, 2) if muted else (2, 0))

    def test_1685_multi_hit_action_and_suppression(self):
        for muted in (False, True):
            b, u, v = battle(4800, 38100)
            v.status['中毒'] = 2
            u.charges['命中失效'] = int(muted)
            with patch.object(b.rng, 'randint', side_effect=lambda lo, hi: hi):
                c = b.execute(u, 38100, True)
            self.assertEqual(c.hits, 1 if muted else 20)
            self.assertEqual(c.damage, v.maxhp-v.hp)
            self.assertEqual(v.temp['被攻击'], 1)

    def test_1362_first_only_after_cover_both_sides(self):
        for side in (0, 1):
            for first in (False, True):
                b, u, v = battle(4866, 35646, side=side)
                u.hp -= 500
                v.cover = 75
                b.execute(u, 35646, first)
                self.assertEqual(u.hp, 4625 if first else 4500)
                self.assertEqual(v.cover, 0 if first else 75)
