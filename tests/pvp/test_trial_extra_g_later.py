"""Verified owners, original arguments and branch boundaries for G, EIDs 1640–2031."""
import unittest
from unittest.mock import patch

from pvp import trial_extra_g_later as rows
from pvp.catalog import loadout
from pvp.state import Cast
from pvp.terms import references, trigger_tag
from tests.pvp.test_trial_extra_g import isolated_battle


def cast(uid, sid, *, bench=(), foes=()):
    moves = [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[3] = sid
    actor = dict(uid=uid, moves=moves, panel={'hp': 1202})
    target = dict(uid=4732, panel={'hp': 1502})
    b = isolated_battle([actor, *bench], [target, *foes], seed=13, audit=True)
    u = b.front(0)
    m = u.skills[sid]
    return b, Cast(u, b.front(1), m, True, power=m.power)


class TrialLaterG(unittest.TestCase):
    def test_checked_rows_use_exact_tags_and_arguments(self):
        self.assertNotIn(1952, rows.CLAUSES)
        for eid, (tag, _, signatures) in rows.CLAUSES.items():
            self.assertEqual(trigger_tag(eid), tag)
            for sid, args in signatures.items():
                self.assertIn([eid, list(args)], references()['skills'][str(sid)])

    def test_1640_full_hp_inherent_crit_including_muted_hits(self):
        for sid in (34899, 38148):
            b, c = cast(4186, sid)
            c.hit_muted = True
            c.user.hp -= 1
            self.assertFalse(rows.prepare(b, c, 1640, ()))
            self.assertFalse(c.crit)
            c.user.hp += 1
            rng = b.rng.getstate()
            self.assertTrue(rows.prepare(b, c, 1640, ()))
            self.assertTrue(c.crit)
            self.assertEqual(b.rng.getstate(), rng)
            c.target.charges['抵暴'] = 1
            b.strike(c)
            self.assertTrue(c.invalid)
            self.assertEqual(c.damage, 0)

    def test_1857_scales_power_once_even_with_multiple_low_pp_slots(self):
        for uid, sid, args in ((4421, 36130, (50, 2)), (4866, 38251, (80, 3))):
            for low in (0, 1, 5):
                b, c = cast(uid, sid)
                for index, mid in enumerate(reversed(c.target.pp)):
                    c.target.pp[mid] = args[1] - (index < low)
                self.assertTrue(rows.prepare(b, c, 1857, args))
                self.assertEqual(c.power, c.move.power * (100 + args[0] * (2 if low else 1)) // 100)
                self.assertEqual(c.multiplier, 1)

    def test_1863_fifth_counts_after_spending_and_each_deficit_counts_once(self):
        b, c = cast(4697, 37685)
        u = c.user
        for spent, expected in ((0, 5), (1, 8), (2, 11), (5, 20)):
            for mid in list(reversed(u.pp))[:spent]:
                u.pp[mid] = u.skills[mid].pp - (1 if mid == c.id else 5)
            self.assertTrue(rows.prepare(b, c, 1863, (5, 3)))
            self.assertEqual((c.hits, c.power), (expected, 20))

    def test_1665_one_roll_per_use_with_fallen_slots_excluding_vanished(self):
        for n, vanished, double in ((0, 0, False), (2, 1, False), (2, 0, True), (5, 0, True)):
            b, c = cast(4186, 29188, bench=(4732, 4586, 4219, 4633, 4902))
            for i, p in enumerate(b.teams[0][1:n+1]):
                p.hp, p.out = 0, True
                p.memory['消逝'] = int(i < vanished)
            rng = b.rng.getstate()
            with patch.object(b, 'chance', wraps=b.chance) as chance:
                self.assertTrue(rows.hit(b, c, 1665, (1, 20)))
                chance.assert_called_once_with((n-vanished)*20/100)
            self.assertEqual(set(c.user.stages.values()), {2 if double else 1})
            self.assertEqual(b.rng.getstate() == rng, n in (0, 5))

    def test_1668_current_missing_pp_and_true_damage_only_after_zero_credit(self):
        for spent, cover, loss, kinds in ((0, 0, 0, []), (4, 39, 1, ['固定']),
                                          (4, 40, 40, ['固定', '真实'])):
            b, c = cast(4902, 38389)
            v = c.target
            v.pp[next(reversed(v.pp))] -= spent
            v.cover = cover
            self.assertIs(rows.hit(b, c, 1668, (10,)), bool(loss))
            self.assertEqual(v.hp, v.maxhp - loss)
            self.assertEqual([(e['kind'], e['raw']) for e in b.ledger.report(b)['events']],
                             [(kind, 40) for kind in kinds])

    def test_1689_all_slots_independent_and_no_pp_clear(self):
        b, c = cast(4219, 35071)
        u, v = c.user, c.target
        c.crit = True
        u.spend_pp(c.id)
        v.pp.update(dict.fromkeys(v.pp, 1))
        v.memory['琼华之庇'] = 1
        self.assertFalse(rows.hit(b, c, 1689, (1, 1)))
        self.assertEqual(set(v.pp.values()), {1})
        self.assertEqual(u.pp[c.id], 4)
        c.crit = False
        self.assertTrue(rows.hit(b, c, 1689, (1, 1)))
        self.assertEqual(set(v.pp.values()), {0})
        self.assertEqual(v.memory['琼华之庇'], 1)
        self.assertEqual(u.pp[c.id], 5)
        self.assertFalse(rows.hit(b, c, 1689, (1, 1)))
        u.pp[next(reversed(u.pp))] -= 2
        self.assertTrue(rows.hit(b, c, 1689, (1, 1)))
        self.assertEqual(u.pp[next(reversed(u.pp))], 4)

    def test_1719_critical_finish_distinct_from_later_ko_and_revival(self):
        args = (2, 50, 50)
        for crit, hp_at_hit, ko, expected in ((True, 0, True, 1), (False, 0, True, .5),
                                              (True, 1, True, .5), (True, 0, False, 0)):
            b, c = cast(4732, 37812)
            u, v = c.user, c.target
            c.crit, c.damage, v.hp = crit, 100, hp_at_hit
            self.assertFalse(rows.verdict(b, c, 1719, args, True))
            rows.hit(b, c, 1719, args)
            v.hp = 0 if ko else 1
            self.assertIs(rows.verdict(b, c, 1719, args, ko), ko)
            self.assertFalse(rows.verdict(b, c, 1719, args, True))
            for turn, value in enumerate((0, expected, expected, 0), 1):
                u.turn = turn
                self.assertEqual(u.value('增伤'), value)

    def test_1827_only_next_attribute_move_of_defeated_side(self):
        b, c = cast(4618, 37203, foes=(4186, 4219))
        self.assertFalse(rows.verdict(b, c, 1827, (1,), False))
        self.assertNotIn('下一属性无效', b.party[1])
        c.target.hp = 0
        self.assertTrue(rows.verdict(b, c, 1827, (1,), True))
        b.resolve_ko()
        b.step('wait', 'switch:1')
        v = b.front(1)
        # Keep the target in play for both subsequent status skills, even
        # when the replacement's opening soul bonus makes 38148 lethal.
        c.user.shield = 5000
        self.assertFalse(b.execute(v, 38148, True).invalid)
        self.assertGreater(c.user.hp, 0)
        self.assertEqual(b.party[1]['下一属性无效'], 1)
        self.assertTrue(b.execute(v, 29188, True).invalid)
        self.assertNotIn('下一属性无效', b.party[1])
        self.assertFalse(b.execute(v, 29188, True).invalid)

    def test_1726_and_1928_use_pre_theft_boosts_not_theft_failure(self):
        for uid, sid, eid, args in ((4275, 35375, 1726, (1, 2, 1)), (4515, 36656, 1928, (4,))):
            for state in ('none', 'locked', 'ordinary', 'prohibited'):
                b, c = cast(uid, sid)
                u, v = c.user, c.target
                u.hp = 500
                if state != 'none':
                    v.stages['spa'] = 2
                if state == 'locked':
                    v.give('锁强化', 1)
                if state == 'prohibited':
                    u.give('禁止强化', 1)
                self.assertIs(rows.hit(b, c, eid, args), state in ('none', 'ordinary'))
                self.assertEqual(u.stages['spa'], 2 if state == 'ordinary' else 0)
                self.assertEqual(v.up, int(state in ('locked', 'prohibited')))
                self.assertEqual(v.down, 6 if eid == 1726 and state == 'none' else 0)
                self.assertFalse(v.value('降先制'))
                v.turn += 1
                self.assertEqual(v.value('降先制'), 2 if eid == 1726 and state == 'ordinary' else 0)
                v.turn += 1
                self.assertFalse(v.value('降先制'))
                loss = 375 if eid == 1928 and state == 'none' else 0
                self.assertEqual((u.hp, v.hp), (500 + loss, 1502 - loss))

    def test_1877_unconditional_heal_then_fixed_drain_only_on_purge(self):
        for state in ('empty', 'locked', 'ordinary', 'blocked_heal'):
            b, c = cast(4633, 37304)
            u, v = c.user, c.target
            u.hp = 400
            if state != 'empty':
                v.give('先制', 2)
            if state == 'locked':
                v.give('锁回合', 2)
            if state == 'blocked_heal':
                u.give('禁疗', 1)
            v.resist['固定'] = 20
            self.assertTrue(rows.hit(b, c, 1877, (300, 300)))
            loss = 240 if state in ('ordinary', 'blocked_heal') else 0
            self.assertEqual(v.hp, v.maxhp - loss)
            self.assertEqual(u.hp, 400 if state == 'blocked_heal' else 700 + loss)
            if loss:
                self.assertEqual([e['kind'] for e in b.ledger.report(b)['events']],
                                 ['恢复', '固定', '恢复'])

    def test_1895_curse_depends_on_fixed_damage_not_heal(self):
        for cover, immune in ((299, False), (300, False), (300, True)):
            b, c = cast(4633, 28701)
            c.target.cover = cover
            c.target.charges['免异常'] = int(immune)
            self.assertIs(rows.hit(b, c, 1895, (300, 100, 23)), not immune)
            self.assertEqual(c.target.hp, 1502 - (300 - cover))
            self.assertEqual('诅咒' in c.target.status, cover == 300 and not immune)
            self.assertEqual(len(c.user.attempts), int(cover == 300))

    def test_1895_immediate_curse_evolution_is_not_star_replacement(self):
        for replaced in (False, True):
            b, c = cast(4633, 28701)
            c.target.cover = 300
            c.target.charges['终止衍化'] = 1
            if replaced:
                b.party[1]['星执者'] = 500
            self.assertIs(rows.hit(b, c, 1895, (300, 100, 23)), not replaced)
            self.assertNotIn('诅咒', c.target.status)
            self.assertEqual('星赐' in c.target.status, replaced)
            self.assertEqual(c.target.charges['终止衍化'], int(replaced))
            self.assertEqual(c.user.attempts, [('诅咒', 1)])

    def test_1978_same_fallback_as_36614_including_blocked_or_empty_clear(self):
        for state in ('none', 'locked', 'ordinary', 'immune', 'converted'):
            b, c = cast(3741, 29246)
            u, v = c.user, c.target
            u.hp = 350
            if state != 'none':
                v.stages['atk'] = 1
            if state == 'locked':
                v.give('锁强化', 2)
            if state == 'immune':
                v.give('免异常', 1)
            if state == 'converted':
                b.party[1]['星执者'] = 500
            self.assertTrue(rows.hit(b, c, 1978, (100, 7, 3)))
            self.assertEqual(len(u.attempts), int(state not in ('none', 'locked')))
            self.assertEqual(v.up, int(state == 'locked'))
            self.assertEqual('疲惫' in v.status, state == 'ordinary')
            self.assertEqual('星赐' in v.status, state == 'converted')
            self.assertEqual(v.hp, 1502 if state == 'ordinary' else 1102)

    def test_2031_thresholds_are_independent_inclusive_and_target_the_opponent(self):
        for uid, sid, args, names in ((4866, 29255, (20, 30, 20, 7), ('沉默', '疲惫')),
                                      (4554, 36850, (10, 20, 10, 29), ('失明', '失神')),
                                      (4902, 38389, (20, 29, 20, 20), ('失神', '失明'))):
            for own, foe in ((True, False), (False, True), (True, True), (False, False)):
                b, c = cast(uid, sid)
                u, v = c.user, c.target
                values = [10, 10, 10, 4, 6] if sid == 38389 else [4 + args[2], 4, 4, 4, 4]
                values[0] -= int(not own)
                u.pp.update(zip(u.pp, values))
                v.pp.update(zip(v.pp, [20, 5, 5, 5, 5] if args[0] == 20 else [14, 4, 4, 4, 4]))
                v.pp[next(iter(v.pp))] -= int(not foe)
                self.assertTrue(rows.hit(b, c, 2031, args))
                self.assertEqual(set(u.pp.values()) | set(v.pp.values()), {4})
                self.assertFalse(u.status)
                self.assertEqual(tuple(v.status), tuple(n for n, ok in zip(names, (foe, own)) if ok))

    def test_2031_actual_per_slot_changes_cap_order_and_following_1668(self):
        b, c = cast(4902, 38389)
        u, v = c.user, c.target
        args = (20, 29, 20, 20)
        u.pp[c.id] = 9
        v.pp[next(iter(v.pp))] = 9
        self.assertTrue(rows.hit(b, c, 2031, args))
        self.assertEqual(list(v.pp.values()), [9, 5, 5, 5, 5])
        self.assertFalse(rows.hit(b, c, 2031, args))
        u.pp.update(zip(u.pp, [10, 10, 10, 5, 10]))
        v.pp.update(zip(v.pp, [20, 0, 5, 5, 5]))
        v.charges['免异常'] = 1
        self.assertTrue(rows.hit(b, c, 2031, args))
        self.assertEqual([name for name, _ in u.attempts], ['失神', '失明'])
        self.assertEqual(list(v.status), ['失明'])
        self.assertTrue(rows.hit(b, c, 1668, (10,)))
        self.assertEqual(v.hp, 1502 - 150)
