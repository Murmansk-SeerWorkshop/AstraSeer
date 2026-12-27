"""Real H loadouts and the distinction between use, hit and damage."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from pvp import passives, trial_effects, trial_extra_h_late as late
from pvp.state import Cast
from pvp.terms import references, trigger_tag
from tests.pvp.test_trial_extra_h import isolated_battle


# SeerAPI 4c7b35c4, default trial loadouts and 1-based effect positions.
SOURCES = {
    2035: (4902, 29349, 3), 2054: (3724, 28381, 3), 2193: (3491, 29330, 2),
    2230: (4861, 38227, 3), 2254: (4717, 28942, 2), 2318: (3516, 38010, 3),
    2324: (4219, 38042, 3), 2360: (4186, 29187, 2), 2367: (4444, 29346, 1),
}


def fixture(eid, *, hp=1200, bench=(), foe=2724):
    uid, sid, slot = SOURCES[eid]
    b = isolated_battle([dict(uid=uid, panel={'hp': hp}), *bench], [dict(uid=foe, panel={'hp': 2000})])
    u = b.front(0)
    args = references()['skills'][str(sid)][slot-1][1]
    return b, Cast(u, b.front(1), u.skills[sid], True), tuple(args)


def used(b, source, eid, args, current):
    return late.used(b, source.user, source.target, source.id, eid, args, current)


class TrialExtraHLate(unittest.TestCase):
    def test_real_slots_trigger_tags_and_legacy_isolation(self):
        self.assertEqual(SOURCES.keys(), late.CLAUSES.keys())
        for eid, (_, sid, slot) in SOURCES.items():
            with self.subTest(sid=sid):
                tag, _, entries = late.CLAUSES[eid]
                self.assertEqual(trigger_tag(eid), tag)
                self.assertEqual(references()['skills'][str(sid)][slot-1], [eid, list(entries[sid])])
                for version in range(1, 5):
                    self.assertFalse(trial_effects.covered(sid, rules_version=version)[slot-1])

    def test_2035_one_landed_attack_costs_its_remaining_pp_only(self):
        b, c, args = fixture(2035)
        u, v = c.user, c.target
        attack = replace(c, move=u.skills[38388], hits=2, damage=0)
        u.pp[attack.id] = 8
        before = u.pp.copy()
        self.assertFalse(used(b, c, 2035, args, attack))
        self.assertTrue(late.hit(b, c, 2035, args))
        b.purge(u)
        for wrong in (c, replace(attack, invalid=True), replace(attack, missed=True),
                      replace(attack, hit_muted=True), replace(attack, bonus=True)):
            self.assertFalse(used(b, c, 2035, args, wrong))
        self.assertEqual(u.pp, before)
        self.assertTrue(used(b, c, 2035, args, attack))
        self.assertEqual(u.pp, {**before, attack.id: 0})
        self.assertEqual(set(v.stages.values()), {-2})
        self.assertFalse(used(b, c, 2035, args, replace(attack, move=u.skills[38389])))

    def test_2035_payment_survives_weakening_immunity_or_incomplete_groups(self):
        for remaining in (0, 2, 3, 9):
            b, c, args = fixture(2035)
            attack = replace(c, move=c.user.skills[38390])
            c.user.pp[attack.id] = remaining
            if remaining == 9:
                c.target.give('免弱化', 1)
            late.hit(b, c, 2035, args)
            self.assertTrue(used(b, c, 2035, args, attack))
            self.assertEqual(c.user.pp[attack.id], 0)
            self.assertEqual(set(c.target.stages.values()), {-1 if remaining == 3 else 0})
            self.assertFalse(used(b, c, 2035, args, attack))

    def test_2054_two_future_turns_require_an_actual_critical_attack(self):
        b, c, args = fixture(2054)
        u, v = c.user, c.target
        critical = replace(c, move=u.skills[32587], crit=True, damage=0)
        self.assertFalse(used(b, c, 2054, args, critical))
        self.assertTrue(late.hit(b, c, 2054, args))
        self.assertFalse(used(b, c, 2054, args, critical))
        u.turn += 1
        for wrong in (replace(c, crit=True), replace(critical, crit=False), replace(critical, missed=True),
                      replace(critical, invalid=True), replace(critical, bonus=True)):
            self.assertFalse(used(b, c, 2054, args, wrong))
        for muted in (False, True):
            self.assertTrue(used(b, c, 2054, args, replace(critical, hit_muted=muted)))
            self.assertFalse(b.inflict(v, u, '害怕'))
            self.assertFalse(u.charges['免异常'])
            u.turn += 1
        self.assertFalse(used(b, c, 2054, args, critical))
        self.assertTrue(b.inflict(v, u, '害怕'))

    def test_2054_purge_only_cancels_future_reactions(self):
        b, c, args = fixture(2054)
        u = c.user
        critical = replace(c, move=u.skills[32587], crit=True)
        late.hit(b, c, 2054, args)
        u.turn += 1
        self.assertTrue(used(b, c, 2054, args, critical))
        self.assertTrue(b.purge(u))
        self.assertEqual(u.charges['免异常'], 1)
        self.assertFalse(used(b, c, 2054, args, critical))

    def test_2193_only_failed_rage_after_eligibility_seals_status_moves(self):
        for case in ('boosted', 'immune', 'already'):
            b, c, args = fixture(2193, foe=4422)
            u, v = c.user, c.target
            v.acted = True
            if case == 'boosted':
                u.stages['acc'] = 1
            elif case == 'immune':
                v.charges['免异常'] = 1
            else:
                v.status['狂暴'] = 10
            self.assertIs(late.hit(b, c, 2193, args), case != 'boosted')
            self.assertEqual(u.attempts, [] if case == 'boosted' else [('狂暴', 1)])
            self.assertFalse(used(b, c, 2193, args, c))
            for offset in range(4):
                self.assertEqual(bool(v.value('封属')), case != 'boosted' and offset in (1, 2))
                v.turn += 1

    def test_2193_success_then_use_even_on_miss_but_not_bonus_or_purge(self):
        b, c, args = fixture(2193, foe=4422)
        u, v = c.user, c.target
        self.assertFalse(used(b, c, 2193, args, c))
        self.assertTrue(late.hit(b, c, 2193, args))
        self.assertIn('狂暴', v.status)
        self.assertNotIn('封属', v.effects)
        self.assertFalse(u.up)
        self.assertTrue(used(b, c, 2193, args, c))
        u.turn += 1
        c2 = replace(c, move=u.skills[31402], missed=True)
        self.assertFalse(used(b, c, 2193, args, replace(c2, bonus=True)))
        self.assertTrue(used(b, c, 2193, args, c2))
        self.assertTrue(b.purge(u))
        self.assertFalse(used(b, c, 2193, args, c2))
        self.assertEqual(set(u.stages.values()), {2})

    def test_2230_no_healing_includes_full_or_blocked_but_not_partial(self):
        for case in ('full', 'blocked', 'partial', 'normal', 'immune'):
            b, c, args = fixture(2230, hp=1201, foe=4422)
            u, v = c.user, c.target
            u.hp = {'blocked': 200, 'partial': 1200, 'normal': 200}.get(case, 1201)
            if case == 'blocked':
                u.give('禁疗', 1)
            if case == 'immune':
                v.charges['免异常'] = 1
            self.assertFalse(used(b, c, 2230, args, c))
            self.assertTrue(late.hit(b, c, 2230, args))
            self.assertIs(used(b, c, 2230, args, c), case != 'immune')
            self.assertEqual(u.hp, {'blocked': 200, 'normal': 800}.get(case, 1201))
            self.assertEqual('沸涌' in v.status, case in ('full', 'blocked'))
            self.assertEqual(len(u.attempts), int(case not in ('normal', 'partial')))

    def test_2230_status_uses_count_until_expiry_or_purge(self):
        for purged in (False, True):
            b, c, args = fixture(2230)
            u = c.user
            late.hit(b, c, 2230, args)
            status = replace(c, move=u.skills[29242], invalid=True)
            for offset in (1, 2, 3, 4):
                u.turn += 1
                u.hp = 100
                if offset == 2 and purged:
                    b.purge(u)
                active = offset < (2 if purged else 4)
                self.assertIs(used(b, c, 2230, args, status), active)
                self.assertEqual(u.hp, 700 if active else 100)

    def test_2254_actual_cap_cost_per_use_persists_and_preview_is_pure(self):
        b, c, args = fixture(2254, hp=1500)
        u, v = c.user, c.target
        attack = replace(c, move=u.skills[37751])

        def bonus(current):
            return late.damage_bonus(b, u, v, c.id, 2254, args, current)

        b.limit_hp(u, 1109)
        b.set_hp(u, 500, '消耗')
        self.assertEqual(bonus(attack), 0)
        for cap, rate in ((998, .11), (898, .21)):
            self.assertTrue(late.hit(b, c, 2254, args))
            self.assertEqual((u.maxhp, u.hp), (cap, 500))
            self.assertEqual(bonus(attack), rate)
        u.reset_field()
        before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
        self.assertEqual(bonus(c), 0)
        self.assertEqual(bonus(replace(attack, missed=True)), 0)
        self.assertEqual(bonus(replace(attack, invalid=True)), 0)
        self.assertEqual(bonus(replace(attack, hit_muted=True)), .21)
        self.assertEqual(bonus(attack), .21)
        self.assertEqual((b.snapshot(), b.rng.getstate(), b.ledger.report(b)), before)
        b.limit_hp(u, 2)
        self.assertTrue(late.hit(b, c, 2254, args))
        self.assertEqual((u.maxhp, u.hp, bonus(attack)), (1, 1, .21))
        self.assertFalse(late.hit(b, c, 2254, args))
        self.assertTrue(all(n['residual'] == 0 for n in b.ledger.report(b)['net']))

    def test_2318_shield_break_once_and_whole_four_hundreds(self):
        for shield, raw in ((0, 0), (399, 399), (400, 440), (799, 839), (800, 880)):
            b, c, args = fixture(2318)
            u, v = c.user, c.target
            u.shield, u.cover, v.cover = shield, 99, 20
            with patch.object(passives, 'shield_broken', wraps=passives.shield_broken) as broken:
                self.assertIs(late.hit(b, c, 2318, args), bool(shield))
                self.assertEqual(broken.call_count, int(bool(shield)))
            self.assertEqual((u.shield, u.cover), (0, 99))
            self.assertEqual(v.hp, v.maxhp - max(0, raw-20))
            if raw:
                event = b.ledger.report(b)['events'][-1]
                self.assertEqual((event['kind'], event['raw']), ('百分比', raw))

    def test_2324_combines_shield_and_cover_counts_pp_slots_including_fifth(self):
        for shield, cover, partial, amount in ((0, 0, 0, 0), (200, 0, 0, 100),
                                                (0, 200, 1, 125), (102, 101, 2, 152)):
            b, c, args = fixture(2324, foe=3740)
            v = c.target
            v.shield, v.cover = shield, cover
            for m in list(v.skills.values())[::-1][:partial]:
                v.pp[m.id] = 0 if m.fifth else m.pp - 1
            pp = v.pp.copy()
            self.assertIs(late.hit(b, c, 2324, args), bool(amount))
            self.assertEqual((v.shield, v.cover, v.hp), (0, 0, v.maxhp-amount))
            self.assertEqual(v.pp, pp)

    def test_2360_clears_all_categories_then_deals_one_hit_and_grants_reflection(self):
        b, c, args = fixture(2360)
        u, v = c.user, c.target
        for unit in (u, v):
            unit.stages.update(atk=1, spe=-2)
            unit.shield, unit.cover = 50, 100
        self.assertTrue(late.hit(b, c, 2360, args))
        for unit in (u, v):
            self.assertEqual((unit.up, unit.down, unit.shield, unit.cover), (0, 0, 0, 0))
        self.assertEqual((v.hp, u.charges['免伤反真']), (1000, 1))
        attack = Cast(v, u, v.skills[17226], True)
        self.assertEqual(b.damage(v, u, 200, '攻击', cast=attack), 0)
        self.assertEqual((v.hp, u.charges['免伤反真']), (800, 0))

    def test_2360_locked_levels_alone_do_not_grant_anything_but_a_cover_does(self):
        b, c, args = fixture(2360)
        u, v = c.user, c.target
        u.shield = 0  # An entry soul can grant this independently.
        v.give('锁强化', 1)
        v.stages['spe'] = 2
        self.assertFalse(late.hit(b, c, 2360, args))
        self.assertEqual((v.hp, v.stages['spe'], u.charges['免伤反真']), (2000, 2, 0))
        u.cover = 1
        v.give('免百分比', 1)
        self.assertTrue(late.hit(b, c, 2360, args))
        self.assertEqual((v.hp, v.stages['spe'], u.charges['免伤反真']), (2000, 2, 1))

    def test_2367_independent_status_branches_heal_by_recipient_and_block_next_switch(self):
        for own, foe in ((False, False), (True, False), (False, True), (True, True)):
            bench = (dict(uid=3740, panel={'hp': 805}), 4600)
            b, c, args = fixture(2367, bench=bench)
            u, ally, dead = b.teams[0]
            v = c.target
            u.hp, ally.hp, dead.hp = 100, 99, 0
            if own:
                u.status.update(星赐=3, 烧伤=2)
            if foe:
                v.status['狂暴'] = 2
            self.assertTrue(late.hit(b, c, 2367, args))
            self.assertEqual(set(u.stages.values()), {2 if own and foe else 1})
            self.assertFalse(u.status or v.status)
            self.assertEqual((u.hp, ally.hp, dead.hp), (400, 300, 0) if own else (100, 99, 0))
            for i in range(4):
                self.assertEqual(bool(v.value('禁换')), foe and i in (1, 2))
                v.turn += 1
