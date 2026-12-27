"""Attack-only timers and read-only rule-5 priority/accuracy queries."""
import unittest

from pvp import Battle, trial_extra_j as extra, trial_extra_j_order as order
from pvp.terms import trigger_tag
from tests.pvp.test_trial_extra_d import bound
from tests.pvp.test_trial_extra_d_early import member
from tests.pvp.test_trial_extra_d_late import battle


_TIMERS = (
    (3541, 23270, 81), (3512, 24184, 81), (4600, 28587, 81),
    (3637, 17827, 694), (3886, 24266, 694), (5000, 24319, 694), (3577, 26032, 694),
)
_INHERENT = (
    (4697, 37684, 1860), (4622, 37218, 2000),
    (3724, 36744, 2028), (4933, 38492, 2028),
)


class EngineOrder(unittest.TestCase):
    def test_81_does_not_turn_21698_into_a_sure_hit(self):
        b = Battle([member(3541, 23270, 31661, 21698)], [2724], experimental=True, seed=1)
        u, v = b.front(0), b.front(1)
        b.step(23270, 23977)
        v.temp['闪避'] = 1
        self.assertTrue(b.execute(u, 21698, True).missed)
        self.assertFalse(b.execute(u, 31661, True).missed)
        u.charges['技能无效'] = 1
        self.assertTrue(b.execute(u, 31661, True).invalid)

    def test_694_forces_the_attack_only_and_does_not_change_numeric_priority(self):
        for side in (0, 1):
            b, u, v = battle(3577, 26032, foe=2724, side=side)
            b.step(*((26032, 23977) if side == 0 else (23977, 26032)))
            v.give('先制', 2, 6)
            attack = (31846, 12011) if side == 0 else (12011, 31846)
            status = (26031, 12011) if side == 0 else (12011, 26031)
            priorities = b._priorities(attack)
            self.assertLess(priorities[side], priorities[1-side])
            self.assertEqual(b._order_actions(attack)[0], side)
            self.assertEqual(b._order_actions(status)[0], 1-side)
            v.give('必先', 1)
            self.assertEqual(b._order_actions(attack)[0], 1-side)
            self.assertEqual(b._priorities(attack), priorities)

    def test_inherent_queries_reach_accuracy_and_priority_on_both_sides(self):
        for uid, sid, eid in _INHERENT:
            for side in (0, 1):
                priorities = []
                for active in (False, True):
                    b, u, v = battle(uid, sid, foe=2724, side=side)
                    v.temp['闪避'] = 1
                    if eid == 1860:
                        u.stages['acc'] = int(not active)
                    elif eid == 2000:
                        v.stages['atk'] = int(active)
                    else:
                        b.override_element(v, '次元' if active else '普通')
                    priorities.append(b.priority(side, sid))
                    u.charges['命中失效'] = 1
                    c = b.execute(u, sid, True)
                    self.assertTrue(c.hit_muted)
                    self.assertFalse(c.invalid)
                    self.assertEqual(c.missed, not active)
                    # 36744's inherent accuracy survives while its hit-only
                    # power roll (604) is muted. A landed cast can deal zero.
                    self.assertEqual(c.raw > 0, active and sid != 36744)
                self.assertEqual(priorities[1] - priorities[0], int(eid != 2028))


class OrderClauses(unittest.TestCase):
    def test_exact_owners_and_plans(self):
        self.assertEqual(len(order.CLAUSES), len(_TIMERS + _INHERENT))
        for uid, sid, eid in _TIMERS + _INHERENT:
            _, c, args = bound(uid, sid, eid)
            self.assertEqual(c.id, sid)
            hit = eid in (81, 694)
            self.assertEqual(trigger_tag(eid), 'iconHit' if hit else 'iconInherent')
            expected = 'hit' if hit else 'sure_hit' if eid == 2028 else ('priority', 'sure_hit')
            self.assertEqual(order.CLAUSES[sid, eid, args], expected)
            self.assertEqual(extra.compile_clause(sid, eid, args), expected)

    def test_attack_only_timers_begin_next_turn_for_both_move_orders(self):
        for uid, sid, eid in _TIMERS:
            for first in (False, True):
                with self.subTest(sid=sid, first=first):
                    b, c, args = bound(uid, sid, eid, first=first)
                    u = c.user
                    key = '攻击必中' if eid == 81 else '攻击必先'
                    self.assertTrue(extra.hit(b, c, eid, args))
                    self.assertEqual(set(u.effects), {key})
                    self.assertFalse(u.value(key))
                    for _ in range(args[0]):
                        u.turn += 1
                        u.reset_turn()
                        self.assertEqual(u.value(key), 1)
                    u.turn += 1
                    self.assertFalse(u.value(key))
                    self.assertTrue(extra.hit(b, c, eid, args))
                    self.assertTrue(b.purge(u))
                    self.assertNotIn(key, u.effects)

    def test_conditional_inherent_bonuses_recheck_the_correct_side_at_each_query(self):
        for uid, sid, eid in _INHERENT[:2]:
            b, c, args = bound(uid, sid, eid)
            u, v = c.user, c.target
            for mine, theirs in ((0, -1), (-1, 2), (1, 0), (1, 3)):
                u.stages['acc'], v.stages['spe'] = mine, theirs
                expected = mine <= 0 if eid == 1860 else theirs > 0
                state = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
                for _ in range(2):
                    self.assertIs(order.sure_hit(b, u, sid, eid, args), expected)
                    self.assertEqual(order.priority(b, u, sid, eid, args), int(expected))
                self.assertEqual((b.snapshot(), b.rng.getstate(), b.ledger.report(b)), state)
            # 339 converts priority at selection. The later accuracy query
            # must use the current stages even after the opposite result.
            u.stages['acc'] = v.stages['spe'] = 0
            self.assertEqual(extra.priority(b, u, sid, eid, args), int(eid == 1860))
            u.stages['atk'] = v.stages['atk'] = 1
            self.assertIs(extra.sure_hit(b, u, sid, eid, args), eid == 2000)

    def test_counter_checks_current_species_types_and_never_adds_priority(self):
        for uid, sid, eid in _INHERENT[2:]:
            b, c, args = bound(uid, sid, eid)
            u, v = c.user, c.target
            for element, expected in (('普通', False), ('战斗', False), ('次元', True)):
                self.assertTrue(b.override_element(v, element))
                self.assertIs(extra.sure_hit(b, u, sid, eid, args), expected)
                self.assertEqual(extra.priority(b, u, sid, eid, args), 0)
            self.assertTrue(b.override_element(u, '普通'))
            self.assertNotEqual(c.move.element, u.element)
            self.assertFalse(extra.sure_hit(b, u, sid, eid, args))

    def test_parent_rejects_inactive_source_wrong_parameters_and_old_versions(self):
        for uid, sid, eid in _INHERENT:
            for version in range(1, 6):
                b, c, args = bound(uid, sid, eid, version=version)
                u, v = c.user, c.target
                v.stages['acc'] = 1
                v.element = '次元'
                self.assertIs(extra.sure_hit(b, u, sid, eid, args), version == 5)
                self.assertEqual(extra.priority(b, u, sid, eid, args), int(version == 5 and eid != 2028))
                other = next(mid for mid in u.skills if mid != sid)
                self.assertFalse(extra.sure_hit(b, u, other, eid, args))
                self.assertFalse(extra.sure_hit(b, u, sid, eid, (1,)))
                u.hp = 0
                self.assertFalse(extra.sure_hit(b, u, sid, eid, args))
                self.assertEqual(extra.priority(b, u, sid, eid, args), 0)

    def test_bench_cannot_query_bonuses_and_standard_1860_stays_separate(self):
        b = Battle([2724, 4697], [4422], experimental=True)
        bench, standard = b.teams[0][1], b.front(1)
        self.assertFalse(extra.sure_hit(b, bench, 37684, 1860, ()))
        self.assertEqual(extra.priority(b, bench, 37684, 1860, ()), 0)
        self.assertNotIn((36141, 1860, ()), order.CLAUSES)
        self.assertFalse(extra.sure_hit(b, standard, 36141, 1860, ()))
        self.assertEqual(extra.priority(b, standard, 36141, 1860, ()), 0)

    def test_arming_requires_a_valid_source_hit(self):
        for uid, sid, eid in _TIMERS:
            for flags in ({'invalid': True}, {'missed': True}, {'hit_muted': True}, {'bonus': True},
                          {'version': 4}):
                b, c, args = bound(uid, sid, eid, **flags)
                self.assertFalse(extra.hit(b, c, eid, args))
                self.assertFalse(c.user.effects)
            b, c, args = bound(uid, sid, eid)
            self.assertFalse(extra.hit(b, c, eid, (args[0] + 1,)))
            c.target.entries += 1
            self.assertFalse(extra.hit(b, c, eid, args))
            self.assertFalse(c.user.effects)

    def test_timer_activation_by_real_cast_in_rule_five_only(self):
        for uid, sid, eid in _TIMERS:
            key = '攻击必中' if eid == 81 else '攻击必先'
            for version in range(1, 6):
                b, c, args = bound(uid, sid, eid, version=version, foe_hp=3000)
                u = c.user
                cast = b.execute(u, sid, True)
                self.assertFalse(cast.invalid or cast.missed or cast.hit_muted)
                self.assertEqual(key in u.effects, version == 5)
                self.assertNotIn('必中', u.effects)
                self.assertNotIn('必先', u.effects)
                if version == 5:
                    marker = u.effects[key]
                    self.assertEqual((marker.start, marker.stop), (2, 2 + args[0]))
