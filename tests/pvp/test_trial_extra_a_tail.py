"""Checks for trial feedback and the timed 枫下祈愿 pulses."""
import unittest

from pvp import trial_extra_a, trial_extra_a_tail as tail
from pvp.session import Match
from pvp.state import Cast
from tests.pvp.clause_fixture import clause_battle
from tests.pvp.test_trial_extra_a import fixture
from tests.pvp.test_trial_session import record


_MAPLE = (3, 300, 1)


def tick(b):
    b.turn += 1
    for side in (0, 1):
        u = b.front(side)
        u.turn = b.turn
        u.reset_turn()


def pulse(b, u):
    return tail.after_turn(b, u, b.enemy(u), 28341, 1731, _MAPLE)


class Feedback(unittest.TestCase):
    def test_feedback_transfers_each_actual_drop_with_no_bonus_on_partial_success(self):
        for uid, sid in ((3847, 30814), (4697, 33471)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            u.stages.update(atk=-3, acc=-2, spe=2)
            v.stages.update(atk=-6, acc=1)
            self.assertTrue(tail.hit(b, c, 1134, (1,)))
            self.assertEqual((u.down, u.up, u.stages['spe']), (0, 1, 2))
            self.assertEqual((v.stages['atk'], v.stages['acc']), (-6, -1))

    def test_feedback_failure_uses_actual_transfer_and_respects_locks(self):
        for cause in ('无弱化', '免弱化', '已达下限', '锁弱化'):
            with self.subTest(cause=cause):
                b, c = fixture(3847, 30814)
                u, v = c.user, c.target
                if cause != '无弱化':
                    u.stages['acc'] = -3
                if cause == '免弱化':
                    v.give(cause, 1)
                elif cause == '已达下限':
                    v.stages['acc'] = -6
                elif cause == '锁弱化':
                    u.give(cause, 1)
                before = v.stages.copy()
                self.assertTrue(tail.hit(b, c, 1134, (1,)))
                self.assertEqual(v.stages, before)
                self.assertEqual(u.stages['acc'], -2 if cause == '锁弱化' else 1)
                self.assertTrue(all(x == 1 for k, x in u.stages.items() if k != 'acc'))


class Maple(unittest.TestCase):
    def test_after_turn_counts_the_cast_turn_once_even_when_slower(self):
        b, c = fixture(3954, 28341)
        u, v = c.user, c.target
        c.first, v.acted = False, True
        u.stages['acc'] = -1
        self.assertFalse(pulse(b, u))
        self.assertTrue(tail.hit(b, c, 1731, _MAPLE))
        before = v.pp.copy()
        for i in range(1, 4):
            self.assertTrue(pulse(b, u))
            self.assertFalse(pulse(b, u))
            self.assertEqual(v.hp, v.maxhp - i*300)
            self.assertEqual(v.pp, {sid: max(0, n-i) for sid, n in before.items()})
            tick(b)
        self.assertFalse(pulse(b, u))

    def test_independent_conditions_and_independent_damage_pp(self):
        for cause in ('无', '自身异常', '对手异常', '对手弱化'):
            with self.subTest(cause=cause):
                b, c = fixture(3954, 28341)
                u, v = c.user, c.target
                tail.hit(b, c, 1731, _MAPLE)
                if cause.endswith('异常'):
                    (u if cause == '自身异常' else v).status['中毒'] = 3
                elif cause == '对手弱化':
                    v.stages['spe'] = -1
                v.give('免固定', 1)
                v.pp[next(iter(v.pp))] = 0
                before = v.pp.copy()
                self.assertEqual(pulse(b, u), cause != '无')
                self.assertEqual(v.hp, v.maxhp)
                self.assertEqual(v.pp, {sid: max(0, n-(cause != '无')) for sid, n in before.items()})

    def test_purge_and_departure_cancel_the_source(self):
        b, c = fixture(3954, 28341, bench=(3739,))
        u, v = c.user, c.target
        v.stages['spe'] = -1
        tail.hit(b, c, 1731, _MAPLE)
        self.assertTrue(b.purge(u))
        self.assertFalse(pulse(b, u))
        tail.hit(b, c, 1731, _MAPLE)
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertFalse(pulse(b, u))

    def test_mirrored_sources_follow_current_enemy(self):
        owner = dict(uid=3954, moves=(28341, 26949, 26950, 33755, 36670), panel={'hp': 3000})
        b = clause_battle([owner], [owner, 4732], experimental=True, rules_version=5)
        u, v = b.front(0), b.front(1)
        for a, d in ((u, v), (v, u)):
            self.assertTrue(tail.hit(b, Cast(a, d, a.skills[28341], True), 1731, _MAPLE))
        u.stages['acc'] = -1
        self.assertTrue(pulse(b, v))
        self.assertTrue(pulse(b, u))
        self.assertEqual((u.hp, v.hp), (2700, 2700))
        tick(b)
        b.switch(1, 1)
        incoming = b.front(1)
        self.assertTrue(pulse(b, u))
        self.assertEqual((v.hp, incoming.hp), (2700, incoming.maxhp-300))


class Integrated(unittest.TestCase):
    def test_real_cast_activation_gates_and_slot_order(self):
        for uid, sid, eid, args in ((3847, 30814, 1134, (1,)), (4697, 33471, 1134, (1,)),
                                    (3954, 28341, 1731, _MAPLE)):
            for mode in ('命中', '无效', '失效', '旧档'):
                with self.subTest(sid=sid, mode=mode):
                    b, c = fixture(uid, sid, version=4 if mode == '旧档' else 5)
                    u, v = c.user, c.target
                    u.stages['acc'] = -3
                    v.stages['spe'] = -2
                    # All three moves are sure hits. Check the independent
                    # miss guard directly before executing the real move.
                    c.missed = True
                    self.assertFalse(trial_extra_a.hit(b, c, eid, args))
                    if mode == '无效':
                        u.charges['技能无效'] = 1
                    elif mode == '失效':
                        u.charges['首招附加失效'] = 1
                    before = v.pp.copy()
                    c = b.execute(u, sid, True)
                    self.assertEqual((c.invalid, c.hit_muted), (mode == '无效', mode == '失效'))
                    b.finish_conditions(with_hooks=True)
                    ids = [e['effect_id'] for r in b.ledger.report(b)['rules'] for e in r.get('seerapi', ())]
                    if mode == '命中':
                        expected = {30814: [1134, 786], 33471: [1134], 28341: [993, 1731, 843, 1731]}
                        self.assertEqual([n for n in ids if n in expected[sid]], expected[sid])
                    else:
                        self.assertNotIn(eid, ids)
                    if eid == 1134:
                        self.assertEqual((u.stages['acc'], v.stages['acc']),
                                         (0, -3) if mode == '命中' else (-3, 0))
                    else:
                        self.assertEqual(v.pp, {i: n-int(mode == '命中') for i, n in before.items()})

    def test_mirror_replay_separates_soul_finish_from_after_turn_and_honors_host(self):
        owner = dict(uid=3954, moves=(28341, 20652, 26950, 33755, 36670), panel={'hp': 6000})
        for host in (0, 1):
            game = Match([owner], [owner], host=host, experimental=True, rules_version=5)
            game.play(28341, 28341)
            # The mirror's soul 1730 burns after clearing boosts next turn.
            # That burn expires between the soul PP loss and the 1731 check.
            for sid in (20652, 33755):
                game.play(sid, sid)
                trace = game.steps[-1]['trace']
                rules = [r for r in trace['rules'] if r.get('source_skill') == 28341
                         and any(e['effect_id'] == 1731 for e in r.get('seerapi', ()))]
                self.assertEqual([(r['source']['side'], r['phase']) for r in rules],
                                 [(host, '回合结束后'), (1-host, '回合结束后')])
                losses = [r['loss'] for r in trace['events']
                          if r['phase'] == '回合结束后' and r['kind'] == '固定']
                self.assertEqual(losses, [300, 300])
                for side in (0, 1):
                    self.assertEqual(game.battle.front(side).pp[36670], 2 if sid == 20652 else 1)
            replay = Match.replay(record(game), experimental=True)
            self.assertEqual(replay.battle.snapshot(), game.battle.snapshot())
            self.assertEqual(replay.battle.rng.getstate(), game.battle.rng.getstate())
