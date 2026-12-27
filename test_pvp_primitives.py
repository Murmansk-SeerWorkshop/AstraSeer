"""Phase and branch checks for the data-driven part of the simulator."""
import json
import unittest
from random import Random
from unittest.mock import patch

from pvp import Battle, basic, registry, rong, star, tide, trial_effects, warriors
from pvp.catalog import DEFAULT, data
from pvp.engine import KITS, SOUL_HANDLERS
from pvp.peak_terms import SOULS
from pvp.state import Cast


def rules(b):
    return b.ledger.report(b)['rules']


def cast(b, sid):
    u, v = b.front(0), b.front(1)
    return Cast(u, v, u.skills[sid], True)


class Registry(unittest.TestCase):
    def test_standard_owners_and_verified_eids_keep_old_imports(self):
        self.assertIs(KITS, registry.KITS)
        self.assertIs(SOUL_HANDLERS, registry.SOUL_HANDLERS)
        self.assertTrue(KITS.keys().isdisjoint(registry.WARRIOR_HITS))
        self.assertEqual(KITS.keys() | registry.WARRIOR_HITS.keys(), set(DEFAULT))
        self.assertEqual(set(SOUL_HANDLERS), {eid for _, eid, _ in SOULS.values()})
        for uid, eid, _ in SOULS.values():
            self.assertIs(SOUL_HANDLERS[eid], KITS.get(uid))

    def test_only_explicit_false_delegates_to_shared_move(self):
        b = Battle([4422], [3586])
        c = cast(b, 36141)
        with patch.object(tide, 'hit', side_effect=[None, False]), patch.object(basic, 'hit') as shared:
            b.resolve_hit(c)
            shared.assert_not_called()
            b.resolve_hit(c)
            shared.assert_called_once_with(b, c)

    def test_mixed_roster_dispatches_per_owner_even_if_eids_overlap(self):
        b = Battle([4422], [4586], experimental=True, audit=True)
        u, trial = b.front(0), b.front(1)
        self.assertIs(registry.soul_handler(u, 'enter'), tide.enter)
        with patch.dict(SOUL_HANDLERS, {trial.soul_eid: tide}):
            self.assertIsNone(registry.soul_handler(trial, 'enter'))
        c = Cast(trial, u, next(iter(trial.skills.values())), True)
        with patch.object(trial_effects, 'hit', return_value=False) as hit, patch.object(basic, 'hit') as shared:
            b.resolve_hit(c)
            hit.assert_called_once_with(b, c)
            shared.assert_not_called()


class EffectTables(unittest.TestCase):
    def test_effects_are_inspectable_and_replayable(self):
        available = {s['id'] for row in data().values() for s in row['skills']}
        seen = set()
        kits = [kit.HITS for kit in set(KITS.values()) if hasattr(kit, 'HITS')]
        for table in (basic.HITS, warriors.GAIA_HITS, warriors.INCAROS_HITS, *kits):
            for sid, effects in table.items():
                self.assertIn(sid, available)
                self.assertNotIn(sid, seen)
                seen.add(sid)
                features = [e.describe() for e in effects]
                self.assertEqual(json.loads(json.dumps(features)), features)
        first, second = rong.HITS[38554]
        self.assertEqual(first.describe()['success'][0]['params']['value'], 3)
        self.assertEqual(second.describe()['success'][0]['params']['status'], '麻痹')

    def test_rong_independent_gates_and_delayed_priority(self):
        for timed, stage in ((True, True), (True, False), (False, True), (False, False)):
            with self.subTest(timed=timed, stage=stage):
                b = Battle([dict(uid=4950, moves=[38554, 29466, 29467, 38567])],
                           [4422], audit=True)
                u, v = b.front(0), b.front(1)
                if timed:
                    v.give('弹控', 3)
                if stage:
                    v.stages['atk'] = 1
                b.resolve_hit(cast(b, 38554))
                self.assertEqual((v.value('弹控'), v.up), (0, 0))
                self.assertEqual('麻痹' in v.status, stage)
                self.assertFalse(u.value('先制'))
                u.turn += 1
                self.assertEqual(u.value('先制'), 3 if timed else 0)
                gates = [r for r in rules(b) if r['name'].startswith('命中·消除')]
                self.assertEqual([x['triggered'] for x in gates], [timed, stage])

    def test_attack_damage_immunity_preserves_enemy_hit_effects(self):
        b = Battle([dict(uid=4950, moves=[38555, 29466, 29467, 38567])], [4422])
        u, v = b.front(0), b.front(1)
        v.give('测试', 2)
        b.resolve_hit(cast(b, 38555))
        u.turn += 1
        self.assertTrue(u.value('免攻击'))
        result = b.execute(v, 36141, True)
        self.assertFalse(result.invalid or result.missed)
        self.assertGreater(result.raw, 0)
        self.assertEqual(result.damage, 0)
        self.assertFalse(u.value('免攻击'))  # 静默仍然消除回合效果，并附带固伤吸取。
        self.assertEqual(u.maxhp-u.hp, 400)

    def test_invalid_and_bypassed_skill_do_not_share_hit_gate(self):
        for bypass in (False, True):
            with self.subTest(bypass=bypass):
                b = Battle([4950], [4422], audit=True)
                u, v = b.front(0), b.front(1)
                u.pp[38566] -= 3
                u.give('封属', 1)
                if bypass:
                    u.give('觉醒', 1)
                v.give('免异常', 1)
                before = u.pp[38566]
                c = b.execute(u, 29466, True)
                self.assertTrue(c.invalid)
                self.assertEqual(bool(u.value('星火')), bypass)
                self.assertEqual(u.pp[38566]-before, 2 if bypass else 0)
                hits = [r for r in rules(b) if r['name'].startswith('命中·')]
                self.assertEqual([r['triggered'] for r in hits], [True, True, False, True] if bypass else [])
                self.assertTrue(all(r['skill'] == 29466 for r in hits))

    def test_double_clear_attempts_both_and_samples_once(self):
        b = Battle([4422], [4950], seed=73, audit=True)
        u, v = b.front(0), b.front(1)
        u.stages['atk'] = v.stages['def'] = 2
        rng = Random()
        rng.setstate(b.rng.getstate())
        expected = set(rng.sample(list(v.pp), 2))
        b.resolve_hit(cast(b, 28091))
        self.assertEqual((u.up, v.up, u.charges['免异常']), (0, 0, 1))
        self.assertEqual({sid for sid, count in v.pp.items() if not count}, expected)
        self.assertEqual(rng.getstate(), b.rng.getstate())
        hits = [r for r in rules(b) if r['name'].startswith('命中·')]
        self.assertEqual([r['name'] for r in hits[:3]],
                         ['命中·消除双方强化', '命中·设置触发次数·自身免异常 ×1', '命中·随机清空对手技能 PP ×2'])
        self.assertEqual(hits[0]['cleared_self'], {'atk': 2})
        self.assertEqual(hits[0]['cleared_foe'], {'def': 2})
        self.assertEqual({s['skill'] for s in hits[2]['slots']}, expected)
        self.assertTrue(all(s['before'] > s['after'] == 0 for s in hits[2]['slots']))
        b.resolve_hit(cast(b, 28091))
        self.assertEqual(rng.getstate(), b.rng.getstate())
        self.assertEqual(sum('随机清空' in r['name'] for r in rules(b)), 1)
        self.assertEqual(json.loads(json.dumps(rules(b))), rules(b))

    def test_branch_reads_current_health_and_audit_does_not_affect_rng(self):
        for hp in (499, 500, 1000):
            b = Battle([dict(uid=3291, panel={'hp': 1000})], [4422], audit=True)
            u = b.front(0)
            u.hp = hp
            b.resolve_hit(cast(b, 25295))
            self.assertEqual(set(u.stages.values()), {2 if hp < 500 else 1})
        states = []
        for audit in (False, True):
            b = Battle([4422], [4950], seed=8, audit=audit)
            u, v = b.front(0), b.front(1)
            u.stages['spd'] = v.stages['atk'] = 1
            b.resolve_hit(cast(b, 28091))
            states.append((b.snapshot(), b.log, b.rng.getstate()))
        self.assertEqual(*states)

    def test_aura_reflection_and_resistance_share_single_failure_branch(self):
        for uid, sid in ((4950, 29466), (4930, 29419)):
            for guard in ('弹控', '免异常'):
                with self.subTest(uid=uid, guard=guard):
                    b = Battle([uid], [4422], audit=True)
                    u, v = b.front(0), b.front(1)
                    v.give(guard, 3)
                    u.pp[sid] = 1
                    b.resolve_hit(cast(b, sid))
                    self.assertEqual(u.pp[sid], 3)
                    self.assertEqual(u.attempts.count(('臣服', 1)), 1)


class SoulWindows(unittest.TestCase):
    def test_enter_and_start_have_distinct_effects(self):
        b = Battle([3673, 3414], [4422], audit=True)
        u, v = b.front(0), b.front(1)
        v.stages['def'] = 1
        b.trigger('start', u)
        self.assertIn('睡眠', v.status)
        v.stages['def'] = 2
        v.acted = True
        b.switch(0, 1)
        self.assertFalse(v.up)
        self.assertEqual(v.charges['封属'], 1)
        self.assertEqual(v.value('禁止强化'), 0)
        v.turn += 1
        self.assertTrue(v.value('禁止强化'))
        windows = [r['name'] for r in rules(b) if '消除对手强化' in r['name']]
        self.assertEqual(windows, ['魂印·回合开始·消除对手强化', '魂印·登场·消除对手强化'])

    def test_opponent_used_precedes_battle_end_and_interruption_skips_reward(self):
        for interrupted in (False, True):
            b = Battle([4950], [4422], audit=True)
            u, v = b.front(0), b.front(1)
            u.give('测试', 2)
            for key in v.pp:
                v.pp[key] -= 1
            b.trigger('opponent_used', v, cast(b, 38567))
            self.assertFalse(u.value('测试'))
            self.assertEqual(v.shield, 0)
            b.end_phase(interrupted=interrupted)
            self.assertEqual(v.shield, 0 if interrupted else v.maxhp//3)
            self.assertEqual(tide.missing(v), 5 if interrupted else 0)
            self.assertEqual(any('天奔释罪' in row['name'] for row in rules(b)), not interrupted)

    def test_bonus_action_uses_its_own_window(self):
        b = Battle([3291], [4422], audit=True)
        u, v = b.front(0), b.front(1)
        c = cast(b, 25294)
        c.rage_chance = 1
        b.resolve_hit(c)
        self.assertFalse(u.value('锁回合'))
        v.acted = True
        star.rage(b, c)
        self.assertFalse(u.value('锁回合'))
        u.turn += 1
        self.assertEqual((u.value('锁回合'), u.value('先制')), (1, 2))
        self.assertEqual(sum('星皇之怒' in r['name'] for r in rules(b)), 2)
