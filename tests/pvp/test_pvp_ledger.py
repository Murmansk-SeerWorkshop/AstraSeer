"""Check diagnostic accounting independently of a strategy or field-specific setup."""
import json
import random
import unittest

from pvp import Battle
from pvp import rong
from pvp.advice import fork
from pvp.catalog import base_damage
from pvp.ledger import Ledger


def battle(target=3432, audit=True):
    # A large target is used only to keep every segment of the same combo alive.
    return Battle([4422], [dict(uid=target, panel={'hp': 30000})], seed=7, audit=audit)


class MultiHit(unittest.TestCase):
    def test_late_overkill_updates_limited_and_counts_nested_revival_once(self):
        # Seed 1, 3056: original hits 24+13+13, HP removed 24+13+12.
        # 3311 revives once inside the series, before subsequent segments.
        for uid, total, revivals in [(3056, 49, 0), (3311, 98, 1)]:
            for version in (1, 2, 3):
                with self.subTest(uid=uid, version=version):
                    b = Battle([4422], [dict(uid=uid, panel={'hp': 49})], seed=1,
                               audit=True, rules_version=version)
                    c = b.execute(b.front(0), 36147, True)
                    report = b.ledger.report(b)
                    hits = [e for e in report['events'] if e['kind'] == '攻击']
                    self.assertLess(len(hits), c.hits)
                    self.assertEqual(sum(e['reason'] == '重生' for e in report['events']), revivals)
                    self.assertEqual((c.damage, c.limited), (total, version >= 3))
                    self.assertEqual(c.raw, sum(e['raw'] for e in hits))
                    self.assertEqual(c.damage, sum(e['loss'] for e in hits))
                    self.assertEqual((report['net'][1]['net_loss'], report['net'][1]['residual']), (49, 0))

    def test_one_pierce_charge_covers_the_whole_move(self):
        # Inject 1926 on a multi-hit owner to check the cast boundary.
        for version in (2, 3):
            b = Battle([4422], [dict(uid=4766, panel={'hp': 6000})], seed=1,
                       audit=True, rules_version=version)
            u = b.front(0)
            u.charges['穿免攻'] = 2
            c = b.execute(u, 36147, True)
            hits = [e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击']
            self.assertEqual((c.pierce, u.charges['穿免攻'], len(hits)), (True, 1, c.hits))
            self.assertEqual(any(e['reason'] == '武道抵挡' for e in hits), version == 2)
            self.assertEqual(c.damage == c.raw, version == 3)


class DamageLedger(unittest.TestCase):
    def test_combo_records_original_rolls_without_any_extra_random_draw(self):
        live, reference = battle(), battle(audit=False)
        self.assertIsNone(reference.ledger)
        for b in (reference, live):
            b.front(1).shield = b.front(1).cover = 100
            cast = b.execute(b.front(0), 36147, True)
        self.assertEqual(live.rng.getstate(), reference.rng.getstate())
        self.assertEqual(live.log, reference.log)
        self.assertEqual(live.snapshot(), reference.snapshot())
        report = live.ledger.report(live)
        self.assertEqual(report, json.loads(json.dumps(report)))
        events = report['events']
        hits = [e for e in events if e['kind'] == '攻击']
        self.assertEqual(len(hits), cast.hits)
        self.assertGreater(len(hits), 1)
        self.assertEqual(sum(e['loss'] for e in hits), cast.damage)
        self.assertEqual(sum(e['raw'] for e in hits), cast.raw)
        self.assertEqual(sum(e['shield'] for e in hits), 100-live.front(1).shield)
        self.assertEqual(sum(e['cover'] for e in events), 100-live.front(1).cover)
        self.assertTrue(all(e['skill'] == 36147 for e in events))
        self.assertEqual(events[-1]['kind'], '固定')
        self.assertEqual([e['seq'] for e in events], list(range(1, len(events)+1)))
        self.assertEqual(report['net'][1]['residual'], 0)
        replay = random.Random(7)
        for e in hits:
            f = e['formula']
            self.assertEqual(f['crit']['roll'], replay.random())
            self.assertEqual(e['crit'], f['crit']['roll'] < f['crit']['probability'])
            self.assertEqual(f['roll'], replay.randint(217, 255))
            self.assertEqual(f['base'], base_damage(f['power'], f['attack'], f['defense'],
                                                     f['coefficient'], f['roll']))

    def test_absorption_then_shared_loss_and_true_damage_bypass(self):
        b = battle(3788)
        u, v = b.front(0), b.front(1)
        v.shield, v.cover = 100, 20
        v.resist['固定'] = 25
        v.memory['辛'] = 50
        b.damage(u, v, 200, '攻击')
        b.damage(u, v, 100, '固定')
        v.shield = v.cover = 100
        b.damage(u, v, 30, '真实')
        report = b.ledger.report(b)
        atk, fixed, direct = report['events']
        # Share is the amount redirected; the remaining pool can be smaller.
        self.assertEqual((atk['shield'], atk['shared'], atk['share_before'], atk['share_after'],
                          atk['net_loss']), (100, 60, 50, 0, 40))
        self.assertEqual((fixed['adjusted'], fixed['cover'], fixed['loss']), (75, 20, 55))
        self.assertEqual((direct['shield'], direct['cover'], direct['loss']), (0, 0, 30))
        self.assertEqual(report['net'][1]['net_loss'], 125)
        self.assertEqual(report['net'][1]['residual'], 0)

    def test_survival_and_revival_do_not_become_false_net_damage(self):
        b = battle(3311)
        u, v = b.front(0), b.front(1)
        v.hp = 99
        b.ledger = Ledger(b)
        self.assertEqual(b.damage(u, v, 999, '真实'), 99)
        row, revival = b.ledger.report(b)['events']
        self.assertEqual((row['raw'], row['loss'], row['before'], row['after']),
                         (999, 99, 99, v.maxhp))
        self.assertEqual((row['total_loss'], row['net_loss']), (99-v.maxhp, 99))
        self.assertEqual((revival['parent'], revival['reason'], revival['recovered']),
                         (row['seq'], '重生', v.maxhp))
        b.damage(u, v, 99999, '真实')
        total = b.ledger.report(b)['net'][1]
        self.assertEqual((total['net_loss'], total['residual']), (99, 0))

    def test_critical_block_records_attempt_and_forced_crit_does_not_draw(self):
        b = battle(4950)
        u = b.front(0)
        u.give('必暴', 1)
        b.execute(u, 36141, True)
        event = b.ledger.report(b)['events'][0]
        self.assertTrue(event['crit'])
        self.assertNotIn('crit', event['formula'])
        self.assertEqual(event['reason'], '双人魂印免疫暴击伤害')
        self.assertGreater(event['raw'], 0)
        self.assertEqual((event['loss'], event['net_loss']), (0, 0))

    def test_nested_conversion_and_hit_recovery_not_counted_twice(self):
        b = battle()
        u, v = b.front(0), b.front(1)
        v.hp -= 70
        v.give('转化', 1)
        b.ledger = Ledger(b)
        b.damage(u, v, 100, '固定')
        v.status['砥砺'] = 2
        b.damage(u, v, 100, '真实')
        report = b.ledger.report(b)
        convert, heal, hit, recovered = report['events']
        self.assertEqual((convert['net_loss'], heal['recovered'], heal['parent']), (0, 70, 1))
        self.assertEqual((hit['net_loss'], recovered['net_loss'], recovered['parent']), (100, -80, 3))
        self.assertEqual((report['net'][1]['net_loss'], report['net'][1]['residual']), (-50, 0))
        v.give('禁疗', 2)
        self.assertEqual(b.heal(v, 100), 0)
        self.assertEqual(b.ledger.report(b)['events'][-1]['reason'], '禁疗')

    def test_duo_members_and_reflection_are_accounted_separately_even_after_a_fall(self):
        b = battle(4950)
        u, v = b.front(0), b.front(1)
        b.damage(u, v, 250, '攻击')
        rong.exchange(v)
        b.damage(u, v, 80, '攻击')
        b.ko(u, v)
        b.resolve_ko()
        self.assertEqual(v.lead, '钺')
        report = b.ledger.report(b)
        first, second, bounce, ko = report['events']
        self.assertEqual((first['target']['role'], second['target']['role']), ('钺', '御'))
        self.assertEqual((bounce['source']['role'], bounce['parent'], bounce['reason']),
                         ('御', second['seq'], '御反伤'))
        self.assertEqual((ko['kind'], ko['target']['role']), ('归零', '御'))
        losses = {r['role']: r['net_loss'] for r in report['net']}
        self.assertEqual(losses, {'': 80, '御': v.maxhp, '钺': 250})
        self.assertTrue(all(r['residual'] == 0 for r in report['net']))

    def test_report_is_detached_and_direct_changes_stay_visible(self):
        b = battle()
        u, v = b.front(0), b.front(1)
        v.hp -= 33
        b.damage(u, v, 10, '真实')
        b.ledger.rule(b, u, '测试效果', True)
        report = b.ledger.report(b)
        self.assertEqual((report['net'][1]['net_loss'], report['net'][1]['residual']), (43, 33))
        report['events'][0]['target']['uid'] = 0
        report['rules'][0]['name'] = '篡改'
        self.assertIsNone(fork(b, 7).ledger)
        fresh = b.ledger.report(b)
        self.assertEqual(fresh['events'][0]['target']['uid'], v.uid)
        self.assertEqual(fresh['rules'][0]['name'], '测试效果')

    def test_cap_reduction_records_both_members_without_extra_hits(self):
        b = battle(4950)
        u, v = b.front(0), b.front(1)
        v.hp -= 70
        b.ledger = Ledger(b)
        b.limit_hp(v, v.maxhp-100, src=u)
        report = b.ledger.report(b)
        self.assertEqual([(e['target']['role'], e['kind'], e['net_loss']) for e in report['events']],
                         [('钺', '体力上限', 30), ('御', '体力上限', 100)])
        self.assertTrue(all(e['max_before']-e['max_after'] == 100 for e in report['events']))
        self.assertTrue(all(n['residual'] == 0 for n in report['net']))

    def test_audit_rotates_each_step_and_does_not_mutate_earlier_turns(self):
        b = battle(4422)
        b.step(36147, 36147)
        first = b.ledger
        saved = first.report(b)
        self.assertTrue(any(e['phase'] in ('先手行动', '后手行动') for e in saved['events']))
        self.assertFalse(b.done)
        b.step(b.actions(0)[0], b.actions(1)[0])
        self.assertIsNot(first, b.ledger)
        current = b.ledger.report(b)
        self.assertEqual([r['before'] for r in current['net']], [r['after'] for r in saved['net']])
        self.assertTrue(all(r['residual'] == 0 for r in current['net']))
