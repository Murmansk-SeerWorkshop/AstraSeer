"""Independent checks for the single-player view of the offline rule engine."""
import importlib.util
import json
import random
import tempfile
import unittest
from pathlib import Path

from pvp import Battle
from pvp.catalog import DEFAULT
from pvp.rl.actions import ACTION_COUNT, INVENTORY_MODES, ITEM_IDS
from pvp.rl.reports import encode_report
from pvp.rl.season import Season, TABLE
from pvp.rl.env import Arena, member
from pvp.rl.observation import hp_bounds, ENTITY, MOVE, GLOBAL
from training import SPLITS, Sampler, MissingBuild, resistance_percentages


class Limits(unittest.TestCase):
    def test_bp_and_self_play_share_the_same_groups(self):
        from pvp.draft.rules import restrictions, SEASON
        draft, episode = restrictions(SEASON), Season.load()
        self.assertEqual(dict(draft.groups), dict(episode.groups))

    def test_pinned_pool_and_twelve_slot_bag(self):
        rules = Season.load()
        self.assertFalse(rules.allows([4000]))
        self.assertTrue(rules.allows([3311, 4930, 4950]))
        self.assertFalse(rules.allows([3311, 4930, 3516]))
        self.assertFalse(rules.allows([4903, 4354, 3432, 3056]))
        self.assertFalse(rules.allows([4950, 4950]))
        self.assertEqual(rules.mask([4903, 4354, 3432], [4000, 3056, 4950, 4903]),
                         (False, False, True, False))
        rng = random.Random(4)
        for _ in range(50):
            bag = rules.draw(rng, DEFAULT, size=12)
            self.assertEqual(len(set(bag)), 12)
            self.assertTrue(rules.allows(bag))
        with self.assertRaises(ValueError):
            rules.draw(rng, [3311, 4930, 3516], size=3)

    def test_reload_and_strict_counts(self):
        data = json.loads(TABLE.read_text('utf8'))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'banlist.json'
            data['groups']['1'] = [4950, 4946]
            path.write_text(json.dumps(data), encoding='utf8')
            self.assertFalse(Season.load(path).allows([4950, 4946]))
            data['groups']['1'] = [4950]
            path.write_text(json.dumps(data), encoding='utf8')
            self.assertTrue(Season.load(path).allows([4950, 4946]))
            for bad in ([True], [-1], [3311], [4950, 4950]):
                data['groups']['1'] = bad
                path.write_text(json.dumps(data), encoding='utf8')
                with self.assertRaises(ValueError):
                    Season.load(path)

    def test_three_way_build_and_share_partitions_have_no_overlap(self):
        def groups(pool):
            return {(r['sprite_id'], gid) for r in pool.coverage()
                    for gid in pool.group_ids(r['sprite_id'])}

        all_groups = groups(Sampler(standard_only=True))
        union, observed = set(), set()
        for split, expected in zip(SPLITS, (29, 11, 13), strict=True):
            sampler = Sampler(4, standard_only=True, split=split)
            current = groups(sampler)
            self.assertEqual(len(current), expected)
            self.assertFalse(union & current)
            union.update(current)
            for uid, gid in current:
                row = sampler.build(uid, gid)
                self.assertEqual(row['tier'], 'core')
                self.assertFalse(observed.intersection(row['linked_share_ids']))
                observed.update(row['linked_share_ids'])
                row['base_snapshot'].clear()
                self.assertTrue(sampler.build(uid, gid)['base_snapshot'])
            for uid, gid in all_groups - current:
                with self.assertRaises(MissingBuild):
                    sampler.build(uid, gid)
            if split != 'train':
                with self.assertRaises(MissingBuild):
                    sampler.sample(3056)
        self.assertEqual(union, all_groups)
        for bad in ({'split': 'typo', 'standard_only': True}, {'split': 'test'},
                    {'review': True, 'split': 'validation', 'standard_only': True}):
            with self.assertRaises(ValueError):
                Sampler(**bad)

    def test_all_five_standard_review_builds_stay_out_of_every_split(self):
        review = Sampler(standard_only=True, review=True, templates=False)
        expected = {3414: ('title_review', {2177}), 4510: ('special_review', {2446, 2324, 1162}),
                    4661: ('special_review', {2396})}
        for uid, (tier, shares) in expected.items():
            groups = review.group_ids(uid)
            builds = [review.build(uid, gid) for gid in groups]
            self.assertEqual({b['reference_share_id'] for b in builds}, shares)
            for build in builds:
                self.assertEqual(build['source'], 'game_bag_share')
                self.assertEqual(build['tier'], tier)
                with self.assertRaises(ValueError):
                    member(build)
            for split in ('all', *SPLITS):
                pool = Sampler(standard_only=True, split=split)
                self.assertEqual(pool.group_ids(uid), ())
                for gid in groups:
                    with self.assertRaises(MissingBuild):
                        pool.build(uid, gid)

    def test_snapshot_is_mapped_once_with_correct_resistance_keys(self):
        x = Sampler(43).sample(4950)
        spec = member(x)
        b = Battle([spec], [3056])
        u = b.front(0)
        self.assertEqual(u.base['hp'], x['base_snapshot']['hp'])
        self.assertEqual(u.base['spe'], x['base_snapshot']['speed'])
        self.assertEqual(u.base['spd'], x['base_snapshot']['specialDefense'])
        self.assertEqual(u.resist['固定'], x['damage_reduction_pp']['fixed'])
        self.assertEqual(u.resist['百分比'], x['damage_reduction_pp']['percent'])
        self.assertEqual(u.resist['暴击'], x['damage_reduction_pp']['critical'])
        self.assertEqual(u.resist['麻痹'], resistance_percentages(x)['麻痹'])
        self.assertNotIn('group_id', spec)
        special = Sampler(1, review=True).sample(4661)
        with self.assertRaises(ValueError):
            member(special)
        with self.assertRaises(ValueError):
            member(Sampler(42, review=True).sample(2724))


@unittest.skipUnless(importlib.util.find_spec('numpy'), '可选的 NumPy 观测环境')
class SingleView(unittest.TestCase):
    def test_multiworker_benchmark_counts_actual_decision_steps(self):
        from pvp.rl.benchmark import run
        result = run(2, 65, seed=2)
        self.assertEqual(result['steps'], 130)
        self.assertEqual(result['workers'], 2)
        self.assertGreaterEqual(result['games'], 2)
        self.assertGreater(result['steps_per_second'], 0.)

    def duel(self):
        e = Arena(seed=1)
        e.reset([4950, 3711, 4946], [3056, 4500, 3586])
        return e

    def test_pool_isolation_seed_and_shapes(self):
        e = Arena(seed=11)
        self.assertEqual(len(e.pool), 21)
        self.assertEqual(len(Arena(seed=11, split='validation').pool), 11)
        self.assertEqual(len(Arena(seed=11, split='test').pool), 13)
        with self.assertRaises(ValueError):
            e.reset([4950], [3414])
        with self.assertRaises(ValueError):
            e.reset([4950], [2724])
        with self.assertRaises(TypeError):
            Arena(review=True)
        for split in ('all', 'holdout', None):
            with self.assertRaises(ValueError):
                Arena(split=split)
        a, b = e.reset(), Arena(seed=11).reset()
        for i in (0, 1):
            self.assertTrue((a[i] == b[i]).all())
            from pvp.rl.observation import unpack
            ids, entities, skills, moves, context, valid = unpack(a[i])
            self.assertEqual(ids.shape, (12,))
            self.assertEqual(entities.shape, (12, len(ENTITY)))
            self.assertEqual(skills.shape, (12, 5))
            self.assertEqual(moves.shape, (12, 5, len(MOVE)))
            self.assertEqual(context.shape, (len(GLOBAL),))
            self.assertEqual(valid.shape, (ACTION_COUNT,))
            self.assertEqual((ids != 0).sum(), 7)
            self.assertTrue((skills[6:] == 0).all())
            self.assertTrue((moves[6:] == 0).all())
            self.assertTrue((entities[7:] == 0).all())
            self.assertEqual(tuple(valid), tuple(x is not None for x in e.commands(i)))

    def test_hidden_panel_moves_bench_and_rng_do_not_reach_input(self):
        e = self.duel()
        before = e.observe(0)
        b = e.battle
        v = b.front(1)
        v.base.update(atk=1000, spe=1, hp=4321)
        v.hp = v.maxhp = 4321
        v.resist['麻痹'] = 99
        v.memory['机密'] = 999
        v.pp.clear()
        v.skills.clear()
        b.teams[1].reverse()
        b.index[1] = 2
        b.teams[1][0].hp = 0
        b.rng.random()
        b.log.append('私有日志')
        self.assertTrue((before == e.observe(0)).all())
        self.assertNotEqual(before.tobytes(), e.observe(1).tobytes())

    def test_oracle_forks_do_not_reveal_simulated_replies(self):
        from pvp.advice import rank
        e = self.duel()
        views = e.views()
        rank(e.battle, 1)
        for old, actual in zip(views, e.views()):
            self.assertTrue((old == actual).all())

    def test_seeded_matchups_have_coupled_teams_and_swapped_builds(self):
        for i in range(5):
            a, b = (Arena(seed=i, split='test') for _ in range(2))
            a.reset()
            b.reset(swap=True)
            self.assertEqual(a.setup['left'], b.setup['right'])
            self.assertEqual(a.setup['right'], b.setup['left'])
            self.assertEqual(a.setup['seed'], b.setup['seed'])
            self.assertEqual(a.setup['host'], b.setup['host'])

    def test_switch_reveals_only_the_new_front_in_order_then_reuses_slot(self):
        from pvp.rl.observation import unpack
        e = self.duel()
        self.assertEqual(e.commands(1)[6], 'switch:2')
        e.step(5, 6)
        ids = unpack(e.observe(0))[0]
        self.assertEqual(ids[6:].tolist(), [3056, 3586, 0, 0, 0, 0])
        e.step(5, 5)
        self.assertEqual(unpack(e.observe(0))[0][6:].tolist(), ids[6:].tolist())

    def test_masks_follow_engine_during_switch_ko_wait_and_terminal(self):
        e = self.duel()
        self.assertIsNone(e.commands(0)[9])
        state = e.battle.snapshot()
        for bad in (True, -1, 9, ACTION_COUNT, 1.0):
            with self.assertRaises(ValueError):
                e.step(0, bad)
            self.assertEqual(state, e.battle.snapshot())
        e.battle.front(1).hp = 0
        e.battle.resolve_ko()
        self.assertEqual(e.commands(0), ('wait',) + (None,)*(ACTION_COUNT-1))
        self.assertEqual(e.commands(1)[5:7], ('switch:1', 'switch:2'))
        e.step(0, 5)
        self.assertFalse(e.battle.pending)
        for u in e.battle.teams[1]:
            u.hp = 0
        e.battle.resolve_ko()
        self.assertEqual(e.result(), (1, -1))
        self.assertEqual(e.commands(0), (None,)*ACTION_COUNT)
        with self.assertRaises(ValueError):
            e.step(0, 0)

    def test_controlled_or_interrupted_command_is_never_revealed(self):
        from pvp.rl.observation import unpack
        e = self.duel()
        e.battle.front(1).status['石化'] = 3
        e.step(0, 2)
        self.assertTrue(any('无法行动' in line for line in e.battle.log))
        self.assertFalse(unpack(e.observe(0))[2][6:].any())
        self.assertEqual(unpack(e.observe(1))[2][6, 0], DEFAULT[4950][0])

    def test_waking_up_and_using_an_invalidated_move_is_still_public(self):
        from pvp.rl.observation import unpack
        e = self.duel()
        e.battle.front(1).status['睡眠'] = 3
        e.step(0, 2)
        ids, rows, moves, _, cues, _ = unpack(e.observe(0))
        self.assertEqual(moves[6, 0], DEFAULT[3056][2])
        self.assertEqual(moves[6, 1:].sum(), 0)
        self.assertEqual(cues[GLOBAL.index('foe_failed')], 1)
        self.assertGreater(cues[GLOBAL.index('foe_loss')], 0)
        self.assertLessEqual(rows[6, ENTITY.index('hp_lower')] * 1200, e.battle.front(1).maxhp)
        self.assertGreaterEqual(rows[6, ENTITY.index('hp_upper')] * 1200, e.battle.front(1).maxhp)

    def test_public_hp_bounds_and_ko_ambiguity(self):
        lo, hi = hp_bounds(1000, 750, 250)
        self.assertTrue(lo <= 1000 <= hi)
        self.assertLess(hi - lo, 10)
        for args in [(1000, 0, 1500), (500, 501, 50), (600, 600, 1), (1000, 880, 0)]:
            self.assertIsNone(hp_bounds(*args))

    def test_engine_result_and_all_legal_commands_match_unobserved_battle(self):
        rng = random.Random(1234)
        for mode in INVENTORY_MODES:
            e = Arena(seed=12, inventory=mode)
            e.reset()
            mirror = Battle(**e.setup)
            for step in range(100):
                self.assertEqual(e.battle.snapshot(), mirror.snapshot())
                self.assertEqual(e.battle.rng.getstate(), mirror.rng.getstate())
                if mirror.done:
                    break
                actions = []
                for side in (0, 1):
                    slots = e.commands(side)
                    self.assertCountEqual([x for x in slots if x is not None], mirror.actions(side))
                    actions.append(rng.choice([i for i, x in enumerate(slots) if x is not None]))
                mirror.step(*(e.commands(s)[i] for s, i in enumerate(actions)))
                e.step(*actions)
            self.assertTrue(mirror.done)
            self.assertEqual(sum(e.result()), 0)

    def test_both_views_roundtrip_json_and_exclude_foe_inventory_and_panels(self):
        import numpy as np
        e = self.duel()
        e.step(5, 6)
        for side in (0, 1):
            report = json.loads(json.dumps(e.report(side)))
            for unit in (report['enemy'], *report['enemy_bench']):
                self.assertFalse({'hp', 'max', 'resist', 'panel', 'skills', 'inventory'} & unit.keys())
            self.assertTrue(np.array_equal(encode_report(report), e.observe(side)))
            for field in ('hp', 'max', 'panel', 'pp', 'inventory', 'skills', 'group_id'):
                with self.subTest(field=field), self.assertRaises(ValueError):
                    encode_report({**report, 'enemy': {**report['enemy'], field: 1}})
            with self.assertRaises(ValueError):
                encode_report({**report, 'winner': 1})

    def test_unknown_bars_masks_and_targets_are_never_assumed(self):
        from pvp.rl.observation import unpack
        minimal = dict(turn=4, me=dict(uid=4950), enemy=dict(uid=4422))
        _, units, mids, _, context, legal = unpack(encode_report(minimal))
        self.assertFalse(legal.any())
        self.assertFalse(mids.any())
        self.assertEqual(units[6, ENTITY.index('hp_known')], 0)
        self.assertEqual(context[GLOBAL.index('foes_ko')], 0)
        mask = [1] + [0] * (ACTION_COUNT - 1)
        full = {**minimal, 'skills': [dict(id=38566, pp=0, max_pp=20)]}
        for data in ({**minimal, 'mask': mask},
                     {**full, 'mask': mask[:-1]},
                     {**full, 'mask': [1, None, *mask[2:]]},
                     {**full, 'mask': [*mask[:5], 1, *mask[6:]]}):
            self.assertFalse(unpack(encode_report(data))[-1].any())
        _, _, _, moves, _, legal = unpack(encode_report({**full, 'mask': mask}))
        self.assertEqual(legal.tolist(), mask)
        self.assertEqual(moves[0, 0, MOVE.index('pp_known')], 1)
        self.assertEqual(moves[0, 0, MOVE.index('remaining')], 0)

    def test_inventory_known_zero_unknown_and_available_differ(self):
        from pvp.rl.observation import unpack
        base = dict(turn=1, me=dict(uid=4950), enemy=dict(uid=4422), mask=[0]*10+[1, 0, 0, 0])
        key = ITEM_IDS[0]
        for amount in (0, None, 1):
            row = encode_report(dict(base, inventory={str(key): amount}))
            *_, info, valid = unpack(row)
            self.assertEqual(valid[10], int(bool(amount)))
            self.assertEqual(info[GLOBAL.index(f'known_{key}')], int(amount is not None))
        for inventory in ({key: True}, {key: -1}, {key: 100}, {ITEM_IDS[1]: 6}, {'0': 3}):
            with self.assertRaises(ValueError):
                encode_report(dict(base, inventory=inventory))

    def test_manual_report_only_uses_available_history(self):
        from pvp.rl.observation import unpack
        report = dict(turn=4, me=dict(uid=4950, hp=857, max=957, condition='normal'),
                      enemy=dict(uid=4422, pct=100., revealed=[28090, 28091], last_used=28090),
                      skills=[dict(slot=2, id=29466, pp=4, max_pp=5)])
        ids, units, mids, moves, _, valid = unpack(encode_report(report))
        self.assertEqual(ids.tolist(), [4950]+[0]*5+[4422]+[0]*5)
        self.assertEqual(mids[0].tolist(), [0, 29466, 0, 0, 0])
        self.assertEqual(mids[6].tolist(), [28090, 28091, 0, 0, 0])
        self.assertAlmostEqual(moves[0, 1, MOVE.index('remaining')], .8)
        self.assertEqual(moves[6, 0, MOVE.index('last_used')], 1)
        self.assertEqual(units[6, ENTITY.index('hp_fraction')], 1.)
        self.assertFalse(valid.any())
        with self.assertRaises(ValueError):
            encode_report({**report, 'enemy': dict(uid=4422, pct=float('nan'))})
        with self.assertRaises(ValueError):
            encode_report({**report, 'bench': [dict(uid=2724)]})

    def test_item_use_is_public_count_is_private_and_exhausted_slots_stay_empty(self):
        import numpy as np
        from pvp.rl.observation import unpack
        self.assertEqual(ITEM_IDS, (300701, 300749, 300750, 300751))
        for i, key in enumerate(ITEM_IDS, 10):
            left = Arena(9, inventory='practice')
            right = Arena(9, inventory='practice')
            for env in (left, right):
                env.reset([4950, 3711], [3056, 4500])
                self.assertEqual(env.commands(0)[i], f'item:{key}')
            right.battle.party[1][f'item:{key}'] = 3
            self.assertTrue(np.array_equal(left.observe(0), right.observe(0)))
            a, b = left.step(i, i), right.step(i, i)
            self.assertTrue(np.array_equal(a[0], b[0]))
            self.assertFalse(np.array_equal(a[1], b[1]))
            self.assertIsNone(left.commands(0)[i])
            self.assertIsNone(left.commands(1)[i])
            self.assertEqual(right.commands(1)[i], f'item:{key}')
            _, _, moves, _, context, valid = unpack(a[0])
            self.assertFalse(moves[6:].any())
            self.assertFalse(valid[i])
            self.assertEqual(context[GLOBAL.index(f'foe_used_{key}')], 1.)
            self.assertEqual(context[GLOBAL.index(f'item_{key}')], 0.)
            with self.assertRaises(ValueError):
                left.step(i, 0)

    def test_inventory_stream_does_not_change_lineups_builds_or_engine_seed(self):
        envs = [Arena(13, inventory=mode) for mode in INVENTORY_MODES]
        for _ in range(3):
            for env in envs:
                env.reset()
            for key in ('left', 'right', 'host', 'seed'):
                self.assertTrue(all(e.setup[key] == envs[0].setup[key] for e in envs))
            self.assertEqual(envs[0].commands(0)[10:], (None,)*4)
            self.assertTrue(all(envs[1].commands(0)[10:]))
