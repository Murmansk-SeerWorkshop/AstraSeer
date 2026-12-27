"""Use-time snapshots, independent drains and typed damage in trial H."""
import unittest
from unittest.mock import patch

from pvp import Battle, trial_effects, trial_extra_h_snapshot as snapshot
from pvp.catalog import loadout
from pvp.state import Cast
from pvp.terms import references, trigger_tag
from tests.pvp.clause_fixture import clause_battle


# UID, SID, 1-based slot, EID. 28296 is also an optional move on 4532.
SOURCES = (
    (4502, 28296, 3, 1708), (4532, 28296, 3, 1708),
    (4364, 37340, 2, 1708), (4706, 37639, 1, 1708),
    (3741, 29246, 4, 2388), (3491, 29330, 4, 2461),
)


def fixture(uid, sid, *, live=False, foe=3056, hp=1501, target_hp=5102):
    moves = [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[0] = sid
    battle = Battle if live else clause_battle
    b = battle([dict(uid=uid, moves=moves, panel={'hp': hp})],
               [dict(uid=foe, panel={'hp': target_hp})],
               experimental=True, audit=True, seed=8, rules_version=5)
    u = b.front(0)
    return b, Cast(u, b.front(1), u.skills[sid], True)


def pulse(b, c):
    return snapshot.used(b, b.front(0), b.front(1), 29330, 2461, (5, 3), c)


class SnapshotClauses(unittest.TestCase):
    def test_source_rows_and_legacy_isolation(self):
        for uid, sid, slot, eid in SOURCES:
            with self.subTest(uid=uid, sid=sid):
                tag, _, entries = snapshot.CLAUSES[eid]
                self.assertEqual(tag, trigger_tag(eid))
                self.assertEqual(references()['skills'][str(sid)][slot-1], [eid, list(entries[sid])])
                for version in range(1, 5):
                    self.assertFalse(trial_effects.covered(sid, rules_version=version)[slot-1])
                ready = {1708: 'damage_taken_at_use' in Cast.__dataclass_fields__,
                         2461: 'user_up_at_use' in Cast.__dataclass_fields__,
                         2388: hasattr(Battle, 'element_damage')}
                self.assertEqual(trial_effects.covered(sid, rules_version=5)[slot-1], ready[eid])

    def test_1708_reads_earlier_attack_loss_and_delays_each_observed_penalty(self):
        for uid, sid, _, eid in SOURCES:
            if eid != 1708:
                continue
            b, c = fixture(uid, sid)
            turns, penalty = args = snapshot.CLAUSES[eid][2][sid]
            c.damage_taken_at_use = 1
            self.assertFalse(snapshot.hit(b, c, eid, args))
            self.assertNotIn('降先制', c.target.effects)
            c.damage_taken_at_use = 0
            b.damage(c.target, c.user, 10, '攻击')
            self.assertTrue(snapshot.hit(b, c, eid, args))
            for offset in range(turns+2):
                self.assertEqual(c.target.value('降先制'), penalty if 1 <= offset <= turns else 0)
                c.target.turn += 1

    def test_1708_only_counts_attack_loss_before_use_in_the_current_turn(self):
        b, c = fixture(4502, 28296)
        u, v = c.user, c.target

        def at_use():
            cast = Cast(u, v, c.move, True)
            if not hasattr(cast, 'damage_taken_at_use'):
                # Match the pending Cast interface on the older branch.
                cast.damage_taken_at_use = u.temp.get('实受攻击伤害', u.temp['技能承伤'])
            return snapshot.hit(b, cast, 1708, (1, 2))

        for kind in ('固定', '百分比', '真实'):
            self.assertEqual(b.damage(v, u, 10, kind), 10)
        u.shield = 20
        self.assertEqual(b.damage(v, u, 20, '攻击'), 0)
        self.assertTrue(at_use())
        self.assertEqual(b.damage(v, u, 1, '攻击'), 1)
        b.heal(u, u.maxhp)
        self.assertEqual(u.hp, u.maxhp)
        self.assertFalse(at_use())
        u.reset_turn()
        self.assertTrue(at_use())

    def test_2388_cleanse_and_debit_precede_element_hit_even_without_status(self):
        for current, status in ((701, True), (701, False), (1, False)):
            b, c = fixture(3741, 29246)
            u, v = c.user, c.target
            b.set_hp(u, current, '消耗')
            u.shield, u.cover = 99, 77
            if status:
                u.status.update(烧伤=3, 星赐=2)

            def element(src, dst, amount, name, *, reason):
                self.assertEqual((src, dst, amount, name, reason), (u, v, 750, '远古', '荒予咒缚'))
                self.assertFalse(u.status)
                self.assertEqual((u.hp, u.shield, u.cover), (current-current*35//100, 99, 77))
                return 0

            with patch.object(b, 'element_damage', side_effect=element, create=True) as deal:
                self.assertIs(snapshot.hit(b, c, 2388, (35, 50, 18)), current > 1)
                deal.assert_called_once()

    def test_2461_reads_stage_snapshot_on_each_use_and_rounds_once(self):
        for up in (0, 1):
            b, c = fixture(3491, 29330, target_hp=1001)
            u, v = c.user, c.target
            b.set_hp(u, 100, '消耗')
            c.user_up_at_use = up
            u.stages['spe'] = 1-up
            self.assertFalse(pulse(b, c))
            self.assertTrue(snapshot.hit(b, c, 2461, (5, 3)))
            self.assertTrue(pulse(b, c))
            amount = 333 if up else 667
            self.assertEqual((u.hp, v.hp), (100+amount, 1001-amount))

    def test_2461_five_turns_include_activation_and_exclude_stale_and_bonus_casts(self):
        b, c = fixture(3491, 29330)
        u, v = c.user, c.target
        snapshot.hit(b, c, 2461, (5, 3))
        for offset in range(6):
            attack = Cast(u, v, u.skills[31402], True)
            attack.user_up_at_use = 1
            attack.bonus = True
            self.assertFalse(pulse(b, attack))
            attack.bonus = False
            attack.target_entry -= 1
            self.assertFalse(pulse(b, attack))
            attack.target_entry += 1
            attack.missed = offset % 2 == 0
            attack.invalid = not attack.missed
            self.assertIs(pulse(b, attack), offset < 5)
            b.heal(v, v.maxhp)
            u.turn += 1

    def test_2461_uses_actual_drain_and_can_be_purged(self):
        b, c = fixture(3491, 29330, target_hp=1001)
        u, v = c.user, c.target
        b.set_hp(u, 100, '消耗')
        c.user_up_at_use = 0
        snapshot.hit(b, c, 2461, (5, 3))
        v.cover = 600
        self.assertTrue(pulse(b, c))
        self.assertEqual((u.hp, v.hp, v.cover), (167, 934, 0))
        self.assertTrue(b.purge(u))
        self.assertFalse(pulse(b, c))


requires_damage = unittest.skipUnless('damage_taken_at_use' in Cast.__dataclass_fields__,
                                     '需要用招前攻击承伤快照')
requires_stages = unittest.skipUnless('user_up_at_use' in Cast.__dataclass_fields__,
                                     '需要用招前能力提升快照')
requires_element = unittest.skipUnless(hasattr(Battle, 'element_damage'), '需要按系别结算属性伤害')


class SnapshotIntegration(unittest.TestCase):
    @requires_damage
    def test_1708_only_attack_loss_disables_priority_drop_even_after_healing(self):
        kinds = ['攻击', '固定', '百分比', '真实', '消耗', '全挡', '部分吸收']
        if hasattr(Battle, 'element_damage'):
            kinds.append('属性')
        for kind in kinds:
            with self.subTest(kind=kind):
                b, c = fixture(4502, 28296, live=True, foe=3741)
                u, v = c.user, c.target
                loss = {'攻击': 20, '部分吸收': 1}.get(kind, 0)
                if kind == '消耗':
                    b.set_hp(u, u.hp-20, kind)
                elif kind in ('全挡', '部分吸收'):
                    u.shield = 20 - loss
                    self.assertEqual(b.damage(v, u, 20, '攻击'), loss)
                elif kind == '属性':
                    self.assertGreater(b.element_damage(v, u, 20, '远古'), 0)
                else:
                    self.assertGreater(b.damage(v, u, 20, kind), 0)
                    b.heal(u, 20)
                actual = b.execute(u, c.id, True)
                self.assertEqual(actual.damage_taken_at_use, loss)
                self.assertEqual('降先制' in v.effects, loss == 0)

    @requires_damage
    def test_1708_mystic_response_is_after_the_use_snapshot(self):
        b, c = fixture(4502, 28296, live=True, foe=4676, hp=4500)
        u, v = c.user, c.target
        for _ in range(2):
            b.step(36572, 37509)
        self.assertFalse(u.value('迷梦'))
        before = u.hp
        actual = b.execute(u, c.id, True)
        self.assertEqual((actual.damage_taken_at_use, before-u.hp), (0, 1500))
        self.assertEqual(v.effects['降先制'].value, 2)

    @requires_element
    def test_2388_uses_real_element_damage_after_1978_and_before_843(self):
        for foe, factor, loss in ((3432, .75, 562), (3613, 2, 1500), (3056, 1, 0)):
            with self.subTest(foe=foe):
                b, c = fixture(3741, 29246, live=True, foe=foe)
                u, v = c.user, c.target
                u.status['烧伤'] = u.turn+2
                v.shield, v.cover = 1500, 700
                if not loss:
                    v.give('免属性', 1)
                b.execute(u, c.id, True)
                self.assertEqual(u.hp, 1501-525)
                self.assertFalse(u.status)
                self.assertEqual(u.effects['先制'].value, 3)
                events = [e for e in b.ledger.report(b)['events'] if e['skill'] == c.id]
                self.assertEqual([(e['kind'], e['loss']) for e in events],
                                 [('百分比', 0), ('消耗', 525), ('属性', loss)])
                self.assertEqual(events[2]['formula'], dict(element='远古', base=750, factor=factor))
                self.assertEqual((v.shield, v.cover), (1500, 200))

    @requires_stages
    def test_2461_same_cast_2193_does_not_cancel_double_drain(self):
        b, c = fixture(3491, 29330, live=True)
        u, v = c.user, c.target
        actual = b.execute(u, c.id, True)
        self.assertFalse(actual.user_up_at_use)
        self.assertEqual(set(u.stages.values()), {1})
        self.assertEqual(v.hp, 5102-3401)
        listeners = [r['seerapi'][0]['effect_id'] for r in b.ledger.report(b)['rules']
                     if r.get('source_skill') == c.id]
        self.assertEqual(listeners, [2193, 2461])
        # 31404's own low-HP drain heals to full. 2461 still drains again.
        b.heal(v, v.maxhp)
        b.set_hp(u, 451, '消耗')
        b.execute(u, 31404, True)
        events = [e for e in b.ledger.report(b)['events'] if e['skill'] == 31404]
        self.assertEqual([e['loss'] for e in events if e['kind'] == '百分比'], [1700, 1700])
        self.assertEqual([e['recovered'] for e in events if e['kind'] == '恢复'], [1050, 0])

    @requires_stages
    def test_2461_failed_initial_cast_cannot_arm_but_later_failed_uses_drain(self):
        for fail in ('invalid', 'missed'):
            b, c = fixture(3491, 29330, live=True)
            u, v = c.user, c.target
            u.give('属性命中失效', 1)
            self.assertTrue(b.execute(u, c.id, True).hit_muted)
            self.assertEqual(v.hp, v.maxhp)
            b.purge(u)
            b.execute(u, c.id, True)
            before = v.hp
            if fail == 'invalid':
                u.give('封攻', 1)
            else:
                v.temp['闪避'] = 1
            attack = b.execute(u, 31402, True)
            self.assertTrue(getattr(attack, fail))
            self.assertTrue(attack.user_up_at_use)
            self.assertEqual(before-v.hp, 1700)
