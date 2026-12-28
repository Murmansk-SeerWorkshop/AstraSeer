"""H 1139, 1172 and 1454. Exercise actual source skills and event boundaries."""
import unittest
from unittest.mock import patch

from pvp import Battle, trial_extra_h_events as events
from pvp.catalog import loadout
from pvp.state import Cast
from pvp.terms import references, status_name, trigger_tag
from pvp.trial_effects import EXTRA_EVENTS, covered
from tests.pvp.clause_fixture import clause_battle


_OWNERS = {28941: 4717, 37739: 4712, 37810: 3886, 37381: 4648, 35375: 4275}


def fixture(sid, *, real=False, seed=7, version=5):
    uid = _OWNERS[sid]
    moves = [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[3] = sid
    owner = dict(uid=uid, moves=moves, panel={'hp': 2400})
    opponent = dict(uid=4422, panel={'hp': 8000})
    build = Battle if real else clause_battle
    b = build([owner, 2724], [opponent], experimental=True, rules_version=version, seed=seed, audit=True)
    u, v = b.front(0), b.front(1)
    return b, Cast(u, v, u.skills[sid], True, power=u.skills[sid].power)


def args(sid, eid):
    return tuple(dict(references()['skills'][str(sid)])[eid])


def segment(b, c, index, *, sid=None):
    sid = sid or c.id
    eid = 1172 if sid == 37381 else 1454
    return events.segment_hit(b, c.user, c.target, sid, eid, args(sid, eid), c, index)


def attach(b, c):
    return events.hit(b, c, 1139, args(c.id, 1139))


def removed(b, c, name, reason='解除'):
    return events.status_removed(b, c.user, c.target, c.id, 1139, args(c.id, 1139), name, reason)


class Segments(unittest.TestCase):
    def test_source_slots_and_legacy_isolation(self):
        slots = {28941: 0, 37739: 0, 37810: 1, 37381: 0, 35375: 1}
        for eid, (tag, phases, sources) in events.CLAUSES.items():
            self.assertEqual(tag, trigger_tag(eid))
            self.assertTrue(all(callable(getattr(events, phase)) for phase in phases))
            for sid, numbers in sources.items():
                slot = slots[sid]
                self.assertEqual(references()['skills'][str(sid)][slot], [eid, list(numbers)])
                for version in range(1, 5):
                    self.assertFalse(covered(sid, rules_version=version)[slot])

    def test_count_drawn_once_at_prepare_only_and_invalid_segments_spend_no_rng(self):
        for sid, eid, count in ((37381, 1172, 5), (35375, 1454, 10)):
            b, c = fixture(sid)
            with patch.object(b.rng, 'randint', return_value=count) as draw:
                self.assertTrue(events.prepare(b, c, eid, args(sid, eid)))
                self.assertEqual(c.hits, count)
                draw.assert_called_once_with(5, 10)
            before = b.rng.getstate()
            for flag in ('invalid', 'missed', 'bonus', 'hit_muted'):
                setattr(c, flag, True)
                self.assertFalse(events.prepare(b, c, eid, args(sid, eid)))
                self.assertFalse(segment(b, c, 0))
                setattr(c, flag, False)
            for index in (-1, True, 10):
                self.assertFalse(segment(b, c, index))
            other = next(m for m in c.user.skills.values() if m.attack and m.id != sid)
            self.assertFalse(segment(b, Cast(c.user, c.target, other, True), 0, sid=sid))
            c.target.entries += 1
            self.assertFalse(segment(b, c, 0))
            self.assertEqual(b.rng.getstate(), before)

    def test_1172_zero_loss_and_later_segment_rolls_are_independent(self):
        b, c = fixture(37381)
        u = c.user
        later = Cast(u, c.target, c.move, True, damage=50)
        with patch.object(b.rng, 'random', side_effect=[.199, .2, .01]) as roll:
            self.assertTrue(segment(b, c, 0))
            self.assertFalse(segment(b, later, 1))
            self.assertTrue(segment(b, later, 2))
            self.assertEqual(roll.call_count, 3)
        self.assertEqual({k: x for k, x in u.stages.items() if x}, {'atk': 2, 'spe': 2, 'acc': 2})

    def test_1454_uses_fixed_damage_resistance_cover_and_immunity(self):
        b, c = fixture(35375)
        v = c.target
        v.cover = 10
        v.resist['固定'] = 20
        with patch.object(b.rng, 'random', side_effect=[.2, .19, .01]):
            self.assertFalse(segment(b, c, 0))
            self.assertTrue(segment(b, c, 1))
            v.give('免固定', 1)
            self.assertFalse(segment(b, c, 2))
        self.assertEqual((v.hp, v.cover, c.damage), (v.maxhp - 70, 0, 0))
        self.assertEqual([(e['kind'], e['raw'], e['loss']) for e in b.ledger.report(b)['events']],
                         [('固定', 100, 70), ('固定', 100, 0)])


class StatusRecovery(unittest.TestCase):
    def test_1139_both_purges_then_both_statuses_then_single_recovery(self):
        for sid, name, turns in ((28941, '沉默', 3), (37739, '中毒', 2), (37810, '凝滞', 2)):
            b, c = fixture(sid)
            u, v = c.user, c.target
            u.hp = 400
            u.give('禁疗', 4)
            v.give('弹控', 4)
            self.assertTrue(attach(b, c))
            self.assertFalse(u.value('禁疗') or v.value('弹控'))
            self.assertEqual(u.status, {name: u.turn + turns})
            self.assertEqual(v.status, u.status)
            self.assertFalse(removed(b, c, name))
            self.assertFalse(removed(b, c, '麻痹'))
            self.assertFalse(b.purge(u))
            u.status.pop(name)
            self.assertTrue(removed(b, c, name))
            self.assertEqual(u.hp, u.maxhp)
            u.hp = 300
            self.assertFalse(removed(b, c, name))
            self.assertEqual(u.hp, 300)

    def test_1139_failed_self_application_does_not_mark_a_foreign_status(self):
        for case in ('longer', 'converted', 'reflection'):
            b, c = fixture(37739)
            u, v = c.user, c.target
            u.hp = 500
            if case == 'longer':
                u.status['中毒'] = 8
            elif case == 'converted':
                b.party[u.side]['星执'] = '中毒'
            else:
                v.give('弹控', 4, removable=False)
                u.status['中毒'] = 8
            attach(b, c)
            if case == 'converted':
                self.assertIn('星赐', u.status)
                self.assertFalse(removed(b, c, '星赐'))
            else:
                self.assertEqual(u.status.pop('中毒'), 8)
            self.assertFalse(removed(b, c, '中毒'))
            self.assertEqual(u.hp, 500)

    def test_1139_only_original_removal_can_spend_the_recovery(self):
        for reason in ('转化', '转移', '到期', '解除'):
            b, c = fixture(28941)
            u = c.user
            u.hp = 400
            attach(b, c)
            u.status.pop('沉默')
            self.assertEqual(removed(b, c, '沉默', reason), reason in ('到期', '解除'))
            self.assertEqual(u.hp, 400 if reason in ('转化', '转移') else u.maxhp)
            u.hp = 350
            self.assertTrue(b.inflict(c.target, u, '沉默'))
            u.status.pop('沉默')
            self.assertFalse(removed(b, c, '沉默'))
            self.assertEqual(u.hp, 350)

    def test_1139_blocked_healing_or_switch_does_not_leave_a_second_attempt(self):
        for case in ('blocked', 'switch', 'full'):
            b, c = fixture(37739)
            u = c.user
            attach(b, c)
            if case == 'switch':
                b.switch(0, 1)
                b.switch(0, 0)
            else:
                u.status.pop('中毒')
                if case == 'blocked':
                    u.hp = 300
                    u.give('禁疗', 1)
                self.assertFalse(removed(b, c, '中毒'))
                b.purge(u)
            u.hp = 450
            self.assertFalse(removed(b, c, '中毒'))
            self.assertEqual(u.hp, 450)


@unittest.skipUnless('segment_hit' in EXTRA_EVENTS, 'Waiting for the engine segment_hit event')
class FullSegments(unittest.TestCase):
    def test_shielded_segments_still_trigger_before_the_next_strike(self):
        for sid in (37381, 35375):
            b, c = fixture(sid, real=True)
            u, v = c.user, c.target
            u.give('必中', 1)
            v.shield = 9999
            cast = b.execute(u, sid, True)
            report = b.ledger.report(b)
            strikes = [e for e in report['events'] if e['kind'] == '攻击']
            self.assertTrue(5 <= cast.hits <= 10)
            self.assertEqual(len(strikes), cast.hits)
            self.assertTrue(all(e['shield'] and not e['loss'] for e in strikes))
            if sid == 37381:
                attack = [e['formula']['attack'] for e in strikes]
                self.assertGreater(attack[-1], attack[0])
                self.assertEqual((u.stages['spe'], u.stages['acc']), (u.stages['atk'],) * 2)
                self.assertEqual(sum(e['kind'] == '百分比' for e in report['events']), 1)
            else:
                hits = [e for e in report['events'] if e['kind'] == '固定' and e['raw'] == 100]
                self.assertTrue(any(strikes[0]['seq'] < e['seq'] < strikes[-1]['seq'] for e in hits))
            self.assertFalse(any(n['residual'] for n in report['net']))

    def test_knockout_interrupts_segments_and_suppression_keeps_the_base_strike(self):
        for sid in (37381, 35375):
            for case in ('knockout', 'muted', 'invalid', 'legacy'):
                b, c = fixture(sid, real=True, version=4 if case == 'legacy' else 5)
                u, v = c.user, c.target
                u.give('必中', 1)
                if case == 'knockout':
                    b.set_hp(v, 1, '测试')
                elif case == 'muted':
                    u.charges['命中失效'] = 1
                elif case == 'invalid':
                    v.give('免攻', 1)
                cast = b.execute(u, sid, True)
                self.assertEqual(cast.hits > 1, case == 'knockout')
                self.assertEqual(cast.invalid, case == 'invalid')
                self.assertEqual(cast.hit_muted, case == 'muted')
                report = b.ledger.report(b)
                self.assertEqual(sum(e['kind'] == '攻击' for e in report['events']), 1)


@unittest.skipUnless('status_removed' in EXTRA_EVENTS, 'Waiting for the engine status_removed event')
class FullRecovery(unittest.TestCase):
    def test_actual_expiry_and_silence_last_tick_precede_recovery(self):
        for sid in (28941, 37739, 37810):
            b, c = fixture(sid, real=True)
            u = c.user
            turns, _, watched = args(sid, 1139)
            name = status_name(watched)
            u.give('必中', 1)
            b.set_hp(u, u.maxhp * 7 // 10, '测试')
            b.execute(u, sid, True)
            for _ in range(turns - 1):
                b.finish_conditions()
                self.assertIn(name, u.status)
                self.assertLess(u.hp, u.maxhp)
                b._finish_turn()
            b.finish_conditions()
            self.assertNotIn(name, u.status)
            self.assertEqual(u.hp, u.maxhp)
            report = b.ledger.report(b)
            if sid == 28941:
                own = [e['kind'] for e in report['events'] if e['target']['side'] == 0]
                self.assertEqual(own[-2:], ['百分比', '恢复'])
            self.assertFalse(any(n['residual'] for n in report['net']))

    def test_cleanse_once_and_conversion_never_bind_a_new_status_of_the_same_name(self):
        for convert in (False, True):
            b, c = fixture(37739, real=True)
            u = c.user
            u.give('必中', 1)
            b.set_hp(u, 500, '测试')
            b.execute(u, 37739, True)
            if convert:
                self.assertTrue(b.convert_status(u, '疲惫', ['中毒']))
                self.assertEqual(u.hp, 500)
            else:
                self.assertEqual(b.cleanse(u, ['中毒']), 1)
                self.assertEqual(u.hp, u.maxhp)
            b.set_hp(u, 400, '测试')
            self.assertTrue(b.inflict(u, u, '中毒'))
            self.assertEqual(b.cleanse(u, ['中毒']), 1)
            self.assertEqual(b.cleanse(u, ['中毒']), 0)
            self.assertEqual(u.hp, 400)
