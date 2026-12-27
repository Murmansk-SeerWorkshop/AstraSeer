"""Integration checks for SeerAPI peak loadouts, including negated hit effects."""
import unittest

from pvp import Battle
from pvp.peak_terms import params


class PeakBindings(unittest.TestCase):
    def test_each_reviewed_move_executes_in_four_conditions(self):
        from pvp.catalog import DEFAULT, ORIGINAL
        from pvp.peak_terms import ALTERNATIVES, _MOVES
        cases = [(uid, sid, dict(advanced=advanced)) for group, advanced in
                 ((DEFAULT, True), (ORIGINAL, False))
                 for uid, moves in group.items() for sid in moves]
        cases += [(uid, sid, dict(moves=(sid, *DEFAULT[uid][1:])))
                  for uid, options in ALTERNATIVES.items() for sid in options]
        self.assertEqual({sid for _, sid, _ in cases}, set(_MOVES))
        for uid, sid, setup in cases:
            for mode in range(4):
                with self.subTest(uid=uid, sid=sid, mode=mode):
                    b = Battle([dict(uid=uid, panel={'hp': 1250}, **setup)],
                               [dict(uid=4422, panel={'hp': 1300})], seed=mode+2, audit=True)
                    u, v = b.front(0), b.front(1)
                    if mode in (1, 2):
                        b.change(v, 1)
                        v.give('增伤', 2)
                        b.set_hp(u, 530, '消耗')
                    if mode == 2:
                        u.charges['首招附加失效'] = 1
                    if mode == 3:
                        u.give('技能无效', 1)
                    c = b.execute(u, sid, mode % 2 == 0)
                    self.assertIsNotNone(c)
                    if mode == 2:
                        self.assertTrue(c.hit_muted)
                    if mode == 3:
                        self.assertTrue(c.invalid)
                    b.action_end(u)
                    b.end_phase()
                    b.verdict(c)
                    self.assertTrue(all(x['residual'] == 0 for x in b.ledger.report(b)['net']))

    def test_review_covers_full_loadouts_and_eid_ownership(self):
        from pvp.catalog import DEFAULT, ORIGINAL, data
        from pvp.peak_terms import _MOVES, ALTERNATIVES, SOULS
        presets = {sid for group in (DEFAULT, ORIGINAL, ALTERNATIVES)
                   for moves in group.values() for sid in moves}
        self.assertEqual(set(_MOVES), presets)
        self.assertEqual((len(presets), len(SOULS)), (158, 29))
        clauses = [a for moves in DEFAULT.values() for sid in moves for a in _MOVES[sid].values()]
        self.assertEqual((len(clauses), sum(map(bool, clauses))), (465, 365))
        for uid, profile in data().items():
            for s in profile['souls']:
                u = Battle([dict(uid=uid, soul=s['id'])], [4422]).front(0)
                self.assertEqual(u.soul_eid, s['effect_id'])

    def test_new_or_reordered_terms_require_review_even_for_empty_args(self):
        from pvp.peak_terms import _MOVES, SOULS, verify
        for sid, terms in ((28318, {1979: (1,)}), (30381, {1097: ()}),
                           (38567, dict(reversed(list(_MOVES[38567].items()))))):
            with self.assertRaises(ValueError):
                verify({**_MOVES, sid: terms}, SOULS)
        with self.assertRaises(ValueError):
            verify(_MOVES, {**SOULS, 2149: (4950, 2552, (0, 0))})

    def test_reviewed_queries_distinguish_parameter_and_description_only(self):
        from pvp.terms import explain
        self.assertIn('词条参数', explain('skill', 38018))
        self.assertIn('无参', explain('skill', 28318))
        self.assertIn('无参', explain('skill', 30381))
        self.assertIn('玩家确认', explain('skill', 38567))
        self.assertIn('玩家确认', explain('soul', 728))
        self.assertIn('EID 已核对', explain('soul', 2149))

    def test_block_after_damage_reduction_precedes_conversion_and_shield(self):
        b = Battle([4422], [4946])
        u, v = b.front(0), b.front(1)
        v.give('免攻击', 1)
        v.charges['减半'] = v.charges['攻击转化'] = 1
        v.shield = 70
        self.assertEqual(b.damage(u, v, 200, '攻击'), 0)
        self.assertEqual((v.charges['减半'], v.charges['攻击转化'], v.shield), (0, 1, 70))

    def test_law_and_blessing_are_ordinary_but_shelter_is_extra_reduction(self):
        for soul in (987, 2072):
            with self.subTest(soul=soul):
                b = Battle([4422], [dict(uid=3711, soul=soul, panel={'hp': 1000})])
                u, v = b.front(0), b.front(1)
                v.give('减伤', 1, .18)
                v.memory['琼华之庇'] = 1
                v.pp[next(iter(v.pp))] = 0
                # 4 layers + 18% ordinary, then 4% per empty slot independently.
                empty = list(v.pp.values()).count(0)
                self.assertEqual(b.damage(u, v, 200, '攻击'), 100 - 4*empty)

    def test_full_law_guards_direct_bench_hp_loss_too(self):
        b = Battle([4422], [3711, 4950])
        b.front(1).memory['宁界之律'] = 5
        bench = b.teams[1][1]
        hp = bench.hp
        b.set_hp(bench, 2, '扣除体力', src=b.front(0))
        self.assertEqual(bench.hp, hp)
        b.ko(b.front(0), bench)
        self.assertEqual(bench.hp, hp)

    def test_switch_silence_is_applied_before_low_hp_awakening_cleanses_it(self):
        b = Battle([3711], [3432, 4946])
        b.step(38317, 'switch:1')
        events = [n for n, msg in enumerate(b.log) if '进入沉默' in msg or '解除沉默' in msg]
        self.assertEqual(len(events), 2)
        self.assertIn('进入沉默', b.log[events[0]])
        self.assertNotIn('沉默', b.front(1).status)

    def test_an_already_reflected_hit_cannot_bounce_back_again(self):
        b = Battle([4422], [4422], audit=True)
        u, v = b.front(0), b.front(1)
        u.give('弹粉', 1)
        v.charges['天锻'] = 1
        b.damage(u, v, 600, '攻击')
        self.assertFalse(v.charges['天锻'])
        events = b.ledger.report(b)['events']
        self.assertEqual([e['kind'] for e in events], ['攻击', '百分比'])
        self.assertEqual(events[-1]['reason'], '免疫百分比')

    def test_chen_law_settles_before_ko_verdict_and_only_once(self):
        from pvp import thunder
        b = Battle([4946], [4422])
        u, v = b.front(0), b.front(1)
        thunder.gain(b, u)
        v.give('先制', 2)
        b.end_phase()
        self.assertFalse(v.value('先制'))
        self.assertIn('麻痹', v.status)
        v.give('先制', 2)
        b.team_phase()
        self.assertTrue(v.value('先制'))

    def test_first_entry_is_not_a_reentry(self):
        from pvp import rong
        self.assertEqual([rong.first_bonus(i) for i in range(1, 7)], [2, 1.75, 1.5, 1.25, 1, 1])
        b = Battle([4950, 4422], [dict(uid=4422, panel={'hp': 1400})], seed=7)
        u = b.front(0)
        self.assertEqual(b.execute(u, 38567, True).multiplier, 3.5)
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual((u.entries, b.execute(u, 38567, True).multiplier), (2, 3.25))

    def test_shackle_disables_status_hit_effects_without_invalidating_the_move(self):
        b = Battle([3788], [4422], seed=3)
        u, v = b.front(0), b.front(1)
        b.execute(u, 26542, True)
        b.execute(v, 36141, False)
        self.assertFalse(v.value('属性命中失效'))
        b.turn += 1
        b.start()
        c = b.execute(v, 28091, True)
        self.assertTrue(c.hit_muted)
        self.assertFalse(c.invalid)
        self.assertFalse(v.value('狂浪'))

    def test_lost_hit_effects_do_not_apply_the_incaros_cost_or_floor(self):
        b = Battle([3586], [4422])
        u = b.front(0)
        u.hp = 100
        u.charges['命中失效'] = 1
        c = b.execute(u, 38119, True)
        self.assertEqual((c.cost, c.floor, u.hp), (0, 0, 100))

    def test_stage_vectors_keep_stat_order(self):
        from pvp.peak_terms import stage_change
        self.assertEqual(stage_change((-1,0,-1,0,-1,0)), (-1, ('atk', 'spa', 'spe')))
        for invalid in ((1,2,1,1,1,1), (0,)*6, (0,2), (True,)*6):
            with self.assertRaises(ValueError):
                stage_change(invalid)

    def test_parameter_lookup_requires_the_actual_move_and_clause(self):
        self.assertEqual(params(38567, 2588), (200, 1, 25, 100))
        self.assertEqual(params(38567, 2584), ())
        self.assertEqual(params(29455, 1200), (4, 100, 0))
        for sid, eid in ((38567, 1737), (38567, True), (10001, 2588), (0, 0)):
            with self.subTest(sid=sid, eid=eid), self.assertRaises(ValueError):
                params(sid, eid)
