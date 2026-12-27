"""I-group damage callbacks using the original default moves and Battle state."""
import unittest
from unittest.mock import patch

from pvp import trial_extra_i as clauses, trial_extra_i_damage as damage
from pvp.state import Cast
from pvp.terms import references, trigger_tag
from pvp.trial_extra_b_middle import _STATUS_POOL
from tests.pvp.test_trial_extra_i import fixture, opposing


SOURCES = {545: (4808, 29128), 1236: (5000, 25678), 1300: (3550, 25898)}


def original(eid, *, used=False):
    b, c = fixture(*SOURCES[eid], hp=3000, foe_hp=2000)
    if used:
        c.target.temp['使用技能'] = 1
    args, = (tuple(a) for code, a in references()['skills'][str(c.id)] if code == eid)
    return b, c, (b, c.user, c.target, c.id, eid, args)


def armed(eid, **kwargs):
    b, c, row = original(eid, **kwargs)
    if not clauses.hit(b, c, eid, row[-1]):
        raise AssertionError(f'{c.id}/{eid} did not activate')
    return b, c, row


class DamageWindow(unittest.TestCase):
    def test_default_signatures_and_timers_wait_for_an_already_used_action(self):
        self.assertEqual(set(damage.RULES), set(SOURCES))
        for eid in SOURCES:
            with self.subTest(eid=eid):
                b, c, row = original(eid, used=True)
                tag, phases, sources = damage.RULES[eid]
                self.assertEqual((tag, sources), (trigger_tag(eid), {c.id: row[-1]}))
                callback = getattr(clauses, phases[1])
                event = (opposing(c),) if eid == 1236 else ('真实', 501, None, False)
                self.assertFalse(callback(*row, *event))
                self.assertTrue(clauses.hit(b, c, eid, row[-1]))
                self.assertFalse(callback(*row, *event))
                self.assertFalse(c.user.value('减伤'))
                c.user.turn += row[-1][0]
                with patch.object(b.rng, 'sample', return_value=['烧伤', '中毒']):
                    self.assertTrue(callback(*row, *event))
                self.assertEqual(c.user.value('减伤'), .5 if eid == 1300 else 0)
                c.user.turn += 1
                self.assertFalse(callback(*row, *event))
                self.assertFalse(c.user.value('减伤'))

    def test_purge_disarms_all_three_reactions_and_removes_the_reduction(self):
        for eid in SOURCES:
            b, c, row = armed(eid)
            self.assertTrue(b.purge(c.user))
            self.assertFalse(c.user.value('减伤'))
            if eid == 1236:
                self.assertFalse(clauses.before_opponent_damage(*row, opposing(c)))
            else:
                self.assertFalse(clauses.after_damage(*row, '固定', 501, None, False))

    def test_old_rules_and_muted_source_never_arm_and_stale_attack_cannot_respond(self):
        for eid in SOURCES:
            b, c, row = original(eid)
            for version, muted in ((4, False), (5, True)):
                b.rules_version, c.hit_muted = version, muted
                self.assertFalse(clauses.hit(b, c, eid, row[-1]))
                self.assertFalse(c.user.effects)
        b, c, row = armed(1300)
        stale = opposing(c)
        c.target.entries += 1
        for attack in (stale, opposing(c, bonus=True), opposing(c, invalid=True), opposing(c, missed=True)):
            self.assertFalse(clauses.after_damage(*row, '攻击', 281, attack, False))
        self.assertFalse(c.user.attempts)


class ActualLoss(unittest.TestCase):
    def test_545_strict_single_loss_including_reflected_and_true_damage(self):
        for kind in ('攻击', '固定', '百分比', '真实', '属性'):
            with self.subTest(kind=kind):
                b, c, row = armed(545)
                attack = opposing(c) if kind == '攻击' else None
                reflected = kind == '固定'
                self.assertFalse(clauses.after_damage(*row, kind, 500, attack, reflected))
                self.assertFalse(clauses.after_damage(*row, kind, 1, attack, reflected))
                self.assertFalse(c.target.status)
                self.assertTrue(clauses.after_damage(*row, kind, 501, attack, reflected))
                self.assertEqual(c.target.status, {'流血': c.target.turn + 1})
                b.action_start(c.user, c.id)
                self.assertEqual(c.target.hp, c.target.maxhp - 80)

    def test_545_tick_already_passed_or_immune(self):
        b, c, row = armed(545)
        b.action_start(c.user, c.id)
        c.target.charges['免异常'] = 1
        self.assertFalse(clauses.after_damage(*row, '固定', 501, None, False))
        self.assertTrue(clauses.after_damage(*row, '固定', 501, None, False))
        self.assertEqual(c.target.status['流血'], c.target.turn + 2)

    def test_1300_ordinary_reduction_respects_shields_pierce_and_reduction_ceiling(self):
        for pierce, limit, shield, loss in ((0, False, 1, 280), (0, False, 0, 281),
                                            (1, False, 0, 562), (0, True, 0, 393)):
            with self.subTest(pierce=pierce, limit=limit, shield=shield):
                b, c, _ = armed(1300)
                c.target.temp['减伤上限'] = int(limit)
                c.user.shield = shield
                attack = opposing(c, ignore_reduction=pierce)
                self.assertEqual(b.damage(c.target, c.user, 562, '攻击', cast=attack), loss)
        for kind in ('固定', '百分比', '真实'):
            b, c, _ = armed(1300)
            self.assertEqual(b.damage(c.target, c.user, 280, kind), 280)

    def test_1300_threshold_precedes_draw_and_control_uses_next_available_action(self):
        for kind in ('攻击', '固定', '百分比', '真实', '属性'):
            with self.subTest(kind=kind):
                b, c, row = armed(1300)
                v = c.target
                attack = opposing(c) if kind == '攻击' else None
                v.temp['使用技能'] = int(kind == '固定')
                v.give('先制', 1)
                with patch.object(b.rng, 'sample', return_value=['疲惫', '烧伤']) as draw:
                    self.assertFalse(clauses.after_damage(*row, kind, 280, attack, False))
                    draw.assert_not_called()
                    self.assertTrue(v.value('先制'))
                    self.assertTrue(clauses.after_damage(*row, kind, 281, attack, False))
                    draw.assert_called_once_with(_STATUS_POOL, 2)
                extra = int(kind in ('攻击', '固定'))
                self.assertEqual(v.status, {'疲惫': v.turn + 1 + extra, '烧伤': v.turn + 1})
                self.assertTrue(v.value('先制'))

    def test_1300_attempts_both_and_only_purges_on_complete_failure(self):
        for mode in ('一次免疫', '免异常', '弹控', '星赐', '锁回合'):
            with self.subTest(mode=mode):
                b, c, row = armed(1300)
                u, v = c.user, c.target
                v.give('先制', 1)
                if mode == '一次免疫':
                    v.charges['免异常'] = 1
                elif mode == '星赐':
                    b.party[v.side]['星执者'] = 1
                elif mode == '锁回合':
                    v.give('免异常', 1)
                    v.give('锁回合', 1)
                else:
                    v.give(mode, 1)
                with patch.object(b.rng, 'sample', return_value=['流血', '烧伤']) as draw:
                    result = clauses.after_damage(*row, '百分比', 281, None, True)
                    draw.assert_called_once_with(_STATUS_POOL, 2)
                self.assertEqual(u.attempts, [('流血', 1), ('烧伤', 1)])
                self.assertEqual(result, mode != '锁回合')
                self.assertEqual(bool(v.value('先制')), mode in ('一次免疫', '锁回合'))
                if mode == '一次免疫':
                    self.assertEqual(set(v.status), {'烧伤'})
                elif mode == '星赐':
                    self.assertEqual(set(v.status), {'星赐'})
                elif mode == '弹控':
                    self.assertEqual(set(u.status), {'流血', '烧伤'})

    def test_1300_nested_2109_clears_stages_but_821_protects_the_same_move(self):
        b, c = fixture(3550, 25898, foe=4600)
        u, v = c.user, c.target
        counter = Cast(v, u, v.skills[28586], False)
        self.assertTrue(clauses.hit(b, counter, 2109, (1,)))
        b.execute(u, c.id, True)
        args = (3, 50, 280, 2)
        self.assertTrue(clauses.hit(b, c, 1300, args))
        b.change(u, 1)
        v.give('先制', 1)
        with patch.object(b.rng, 'sample', return_value=['烧伤', '中毒']) as draw:
            self.assertTrue(clauses.after_damage(b, u, v, c.id, 1300, args, '真实', 281, None, False))
            draw.assert_called_once_with(_STATUS_POOL, 2)
        self.assertEqual((u.up, u.value('锁回合'), u.value('减伤')), (0, 1, .5))
        self.assertEqual((v.charges['免异常'], v.value('先制'), set(v.status)), (0, 1, {'中毒'}))


class BeforeAttackDamage(unittest.TestCase):
    def test_1236_excludes_status_misses_invalidations_bonus_and_old_entries(self):
        b, c, row = armed(1236)
        for attempt in (opposing(c, attack=False), opposing(c, missed=True), opposing(c, invalid=True),
                        opposing(c, bonus=True), None):
            self.assertFalse(clauses.before_opponent_damage(*row, attempt))
        segment = opposing(c)
        segment.segment = 1
        self.assertFalse(clauses.before_opponent_damage(*row, segment))
        stale = opposing(c)
        c.target.entries += 1
        self.assertFalse(clauses.before_opponent_damage(*row, stale))
        self.assertEqual(c.target.hp, c.target.maxhp)

    def test_1236_landed_zero_damage_uses_maxhp_and_can_kill_before_strike(self):
        b, c, row = armed(1236)
        v = c.target
        v.hp, v.cover = 800, 66
        self.assertTrue(clauses.before_opponent_damage(*row, opposing(c, damage=0)))
        self.assertEqual((v.hp, v.cover), (200, 0))
        v.give('免百分比', 1)
        self.assertFalse(clauses.before_opponent_damage(*row, opposing(c)))
        v.turn += 1
        self.assertTrue(clauses.before_opponent_damage(*row, opposing(c)))
        self.assertFalse(v.hp)
