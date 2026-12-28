"""Direct checks of verified trial clauses 826–1371 with real owners and moves."""
import unittest
from unittest.mock import patch

from tests.pvp.clause_fixture import clause_battle
from pvp import trial_extra_a as extra
from pvp.catalog import loadout, skill
from pvp.session import Match
from pvp.state import Cast
from tests.pvp.test_trial_session import record


def cast(uid, sid, *, bench=(), foe=4732):
    moves = [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[4 if skill(uid, sid, experimental=True).fifth else 0] = sid
    actor = dict(uid=uid, moves=moves, panel={'hp': 1200})
    target = dict(uid=foe, panel={'hp': 1502})
    b = clause_battle([actor, *bench], [target], seed=7, experimental=True, audit=True, rules_version=5)
    u = b.front(0)
    return b, Cast(u, b.front(1), u.skills[sid], True)


class LaterHitClauses(unittest.TestCase):
    def test_826_final_verdict_then_automatic_or_manual_replacement(self):
        actor = dict(uid=4586, moves=(36999, 28534, 28535, 37004), panel={'spe': 500})
        foe = dict(uid=4732, moves=(10008, 10037, 20002, 20017), panel={'hp': 10})
        for manual in (False, True):
            game = Match([actor], [foe, 3491] + ([3683] if manual else []),
                         experimental=True, seed=1, rules_version=5)
            b = game.battle
            u, fallen = b.front(0), b.front(1)
            game.play(36999, 20017)
            self.assertFalse(fallen.hp)
            if manual:
                self.assertEqual((b.turn, b.pending, u.attempts), (1, (1,), []))
                game.play('wait', 'switch:1')
            v = b.front(1)
            self.assertEqual((b.turn, v.uid, len(u.attempts)), (2, 3491, 2))
            self.assertEqual({name for name, _ in u.attempts}, set(v.status))
            phases = [r['name'] for s in game.steps for r in s['trace']['rules']
                      if any(z['effect_id'] == 826 for z in r.get('seerapi', []))]
            self.assertEqual(phases, ['试验·击败判定', '试验·回合开始'])
            before = b.rng.getstate()
            self.assertFalse(extra.start(b, u, v, 36999, 826, (2,)))
            self.assertEqual(b.rng.getstate(), before)
            self.assertEqual(Match.replay(record(game), experimental=True).battle.snapshot(),
                             b.snapshot())

    def test_826_miss_failed_ko_and_departure_never_reach_the_next_opponent(self):
        for reason in ('missed', 'invalid', 'hit_muted', 'survived', 'switch'):
            b, c = cast(4586, 36999, bench=(3491,))
            u, v = c.user, c.target
            if reason not in ('switch', 'survived'):
                setattr(c, reason, True)
            self.assertIs(extra.verdict(b, c, 826, (2,), reason != 'survived'), reason == 'switch')
            self.assertFalse(extra.start(b, u, v, 36999, 826, (2,)))
            if reason == 'switch':
                b.switch(0, 1)
                b.switch(0, 0)
            b._finish_turn()
            self.assertFalse(u.attempts)

    def test_1116_two_failed_attempts_required_for_purge(self):
        for reason in ('converted', 'immune', 'locked', 'one', 'evolved'):
            b, c = cast(3491, 25810)
            u, v = c.user, c.target
            v.give('先制', 3)
            if reason == 'converted':
                b.party[1]['星执者'] = 500
            elif reason == 'evolved':
                v.charges['终止衍化'] = 1
                v.resist['疲惫'] = 100
            else:
                v.charges['免异常'] = 1 if reason == 'one' else 2
                if reason == 'locked':
                    v.give('锁回合', 3)
            with patch.object(b.rng, 'sample', return_value=['焚烬', '疲惫']) as draw:
                self.assertIs(extra.hit(b, c, 1116, (2,)), reason != 'locked')
                draw.assert_called_once()
            self.assertEqual(u.attempts, [('焚烬', 1), ('疲惫', 1)])
            self.assertEqual(bool(v.value('先制')), reason in ('locked', 'one', 'evolved'))
            if reason == 'evolved':
                self.assertEqual(set(v.status), {'烧伤'})

    def test_851_both_distinct_attempts_even_when_first_lands_or_is_blocked(self):
        allowed = {'害怕', '失明', '烧伤', '冻伤', '中毒'}
        for protected in (0, 1, 2):
            b, c = cast(4288, 35440)
            c.target.charges['免异常'] = protected
            self.assertIs(extra.hit(b, c, 851, (2,)), protected < 2)
            attempts = [name for name, _ in c.user.attempts]
            self.assertEqual(len(attempts), 2)
            self.assertEqual(len(set(attempts)), 2)
            self.assertLessEqual(set(attempts), allowed)
            self.assertEqual(list(c.target.status), attempts[protected:])
            self.assertEqual(c.target.charges['免异常'], 0)
        b, c = cast(4288, 35440)
        b.party[1]['星执者'] = 500
        self.assertFalse(extra.hit(b, c, 851, (2,)))
        self.assertEqual(set(c.target.status), {'星赐'})
        self.assertEqual(len(c.user.attempts), 2)

    def test_904_sacrifice_is_independent_of_purge_and_grants_one_team_immunity(self):
        for locked in (False, True):
            b, c = cast(3378, 30789, bench=(4732, 4586))
            v = c.target
            v.give('增伤', 3)
            if locked:
                v.give('锁回合', 3)
            self.assertIs(extra.hit(b, c, 904, (1, 500, 3)), True)
            self.assertEqual((c.user.hp, c.user.temp['主动退场']), (0, 1))
            self.assertEqual(bool(v.value('增伤')), locked)
            self.assertFalse(v.value('封属'))
            b.resolve_ko()
            self.assertEqual(b.pending, (0,))
            b.step('switch:1', 'wait')
            u = b.front(0)
            self.assertEqual((u.shield, u.cover, v.info()['effects']['封属']['left']), (500, 0, 3))
            self.assertFalse(b.inflict(v, u, '害怕'))
            self.assertTrue(b.inflict(v, u, '害怕'))
            b.switch(0, 2)
            self.assertEqual(b.front(0).shield, 0)

    def test_977_scales_before_rounding_and_drains_only_uncovered_hp(self):
        for hp, request in ((599, 1001), (600, 500), (601, 500)):
            for cover in (400, request):
                b, c = cast(4605, 28609)
                c.user.hp, c.target.cover = hp, cover
                self.assertIs(extra.hit(b, c, 977, (3, 2)), request > cover)
                self.assertEqual(c.target.hp, 1502 - (request - cover))
                self.assertEqual(c.user.hp, hp + request - cover)

    def test_1015_compares_current_hp_strictly_and_checks_healing_block(self):
        for hp, blocked, gain in ((699, False, 400), (700, False, 0), (701, False, 0), (699, True, 0)):
            b, c = cast(4853, 38212)
            c.user.hp, c.target.hp = hp, 700
            if blocked:
                c.user.give('禁疗', 1)
            self.assertIs(extra.hit(b, c, 1015, (3,)), bool(gain))
            self.assertEqual(c.user.hp, hp + gain)

    def test_1060_requires_theft_but_not_a_net_gain_and_always_starts_next_turn(self):
        for acted in (False, True):
            for marker in ('锁强化', '禁止强化', None):
                b, c = cast(4677, 37512)
                u, v = c.user, c.target
                v.acted = acted
                self.assertFalse(extra.hit(b, c, 1060, (1,)))
                u.stages['atk'], v.stages['atk'] = 6, 3
                if marker:
                    (u if marker == '禁止强化' else v).give(marker, 2)
                self.assertIs(extra.hit(b, c, 1060, (1,)), marker is None)
                self.assertEqual((u.stages['atk'], v.stages['atk']), (6, 3 if marker else 0))
                self.assertFalse(v.value('封攻'))
                v.turn += 1
                self.assertEqual(bool(v.value('封攻')), marker is None)
                v.turn += 1
                self.assertFalse(v.value('封攻'))

    def test_1155_uses_current_streak_not_cumulative_count_and_caps_at_forty(self):
        for uid, sid, step in ((3740, 32669, 10), (4186, 34897, 5)):
            for streak in (1, 2, 3, 5, 9):
                b, c = cast(uid, sid)
                c.user.uses[sid], c.user.streak = 10, streak
                c.user.hp = 100
                self.assertTrue(extra.hit(b, c, 1155, (20, step, 40)))
                self.assertEqual(c.target.hp, 1502 - 12 * min(40, 20 + (streak - 1) * step))
                c.target.give('免百分比', 1)
                self.assertFalse(extra.hit(b, c, 1155, (20, step, 40)))

    def test_1193_strict_half_priority_never_mutates_state_or_rng(self):
        b, c = cast(4800, 38099)
        for hp, bonus in ((599, 2), (600, 0), (601, 0)):
            c.user.hp = hp
            before = b.snapshot(), b.rng.getstate(), b.ledger.report(b)
            for _ in range(2):
                self.assertEqual(extra.priority(b, c.user, c.id, 1193, (2, 2)), bonus)
            self.assertEqual((b.snapshot(), b.rng.getstate(), b.ledger.report(b)), before)

    def test_1234_only_a_successful_purge_can_lower_all_six_stages(self):
        for state in ('empty', 'locked', 'ordinary', 'immune'):
            b, c = cast(3941, 33695)
            v = c.target
            if state != 'empty':
                v.give('先制', 2)
            if state == 'locked':
                v.give('锁回合', 2)
            if state == 'immune':
                v.give('免弱化', 2, removable=False)
            self.assertIs(extra.hit(b, c, 1234, (1,)), state in ('ordinary', 'immune'))
            self.assertEqual(v.down, 6 if state == 'ordinary' else 0)
            self.assertEqual(bool(v.value('先制')), state == 'locked')

    def test_1245_copies_only_positive_stages_and_skips_rng_on_partial_success(self):
        b, c = cast(4219, 37620)
        u, v = c.user, c.target
        u.stages.update(atk=4, spa=2, spe=-2, acc=1)
        v.stages.update(atk=-6, spa=1, spe=1)
        before = u.stages.copy(), v.pp.copy(), b.rng.getstate()
        self.assertTrue(extra.hit(b, c, 1245, (2,)))
        self.assertEqual((u.stages, v.pp, b.rng.getstate()), before)
        self.assertEqual([v.stages[k] for k in ('atk', 'spa', 'spe', 'acc')], [-6, -1, 1, -1])

    def test_1245_fallback_only_if_no_eligible_stage_or_none_changes(self):
        for state in ('none', 'immune', 'minimum', 'muted'):
            b, c = cast(4219, 37620)
            u, v = c.user, c.target
            if state != 'none':
                u.stages['atk'] = 3
            if state == 'immune':
                v.give('免弱化', 2)
            if state == 'minimum':
                v.stages['atk'] = -6
            if state == 'muted':
                u.temp['限制攻效'] = 1
            self.assertTrue(extra.hit(b, c, 1245, (2,)))
            self.assertEqual(v.stages['atk'], -6 if state == 'minimum' else 0)
            self.assertEqual(list(v.pp.values()).count(0), 2)

    def test_1245_one_scale_blocks_the_whole_weakening_clause(self):
        b, c = cast(4219, 37620, foe=4500)
        c.user.stages.update(atk=3, spe=2, acc=1)
        self.assertTrue(extra.hit(b, c, 1245, (2,)))
        self.assertEqual((c.target.down, c.target.memory['蓝色龙鳞']), (0, 0))
        self.assertEqual(list(c.target.pp.values()).count(0), 2)

    def test_1276_spends_remaining_hp_before_percentage_damage_even_against_cover(self):
        for cover in (100, 500):
            b, c = cast(3512, 31506)
            b.set_hp(c.user, 601, '测试')
            c.target.cover = cover
            self.assertTrue(extra.hit(b, c, 1276, (2,)))
            self.assertEqual((c.user.hp, c.user.temp['主动退场']), (0, 1))
            self.assertEqual(c.target.hp, 1502 - max(0, 300 - cover))
            report = b.ledger.report(b)
            self.assertEqual([(e['kind'], e['raw']) for e in report['events'][-2:]],
                             [('主动退场', 601), ('百分比', 300)])
            self.assertFalse(any(n['residual'] for n in report['net']))
            self.assertFalse(extra.hit(b, c, 1276, (2,)))

    def test_1285_uses_final_verdict_and_drains_all_slots_without_zeroing_as_clear(self):
        for uid, sid, n in ((3541, 31664, 2), (3847, 33208, 1)):
            b, c = cast(uid, sid, foe=4586)
            v = c.target
            v.memory['琼华之庇'] = 1
            v.pp[next(iter(v.pp))] = 1
            before = v.pp.copy()
            self.assertFalse(extra.verdict(b, c, 1285, (n,), True))
            self.assertEqual(v.pp, before)
            self.assertTrue(extra.verdict(b, c, 1285, (n,), False))
            self.assertEqual(v.pp, {mid: max(0, pp - n) for mid, pp in before.items()})
            self.assertEqual(v.memory['琼华之庇'], 1)
            v.pp.update(dict.fromkeys(v.pp, 0))
            self.assertFalse(extra.verdict(b, c, 1285, (n,), False))

    def test_1342_adds_cover_without_changing_attack_shield(self):
        for uid, sid, amount in ((4421, 36128, 200), (4636, 37322, 150)):
            b, c = cast(uid, sid)
            u, v = c.user, c.target
            u.shield, u.cover = 50, 40
            self.assertTrue(extra.hit(b, c, 1342, (amount,)))
            self.assertEqual((u.shield, u.cover), (50, amount + 40))
            self.assertEqual(b.damage(v, u, 51, '攻击'), 1)
            self.assertEqual(b.damage(v, u, amount, '固定'), 0)
            self.assertEqual(b.damage(v, u, 41, '百分比'), 1)

    def test_1371_missing_one_hp_still_drains_a_full_fifth_even_if_heal_blocked(self):
        for hp, blocked in ((1199, True), (1199, False), (1200, False)):
            b, c = cast(4186, 38147)
            c.user.hp = hp
            if blocked:
                c.user.give('禁疗', 1)
            self.assertIs(extra.hit(b, c, 1371, (5,)), hp < 1200)
            self.assertEqual((c.user.hp, c.target.hp),
                             (hp if blocked else 1200, 1202 if hp < 1200 else 1502))
