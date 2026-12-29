"""Rule 11. Burn perception, conversion and the clock in term 481."""

import unittest
from unittest.mock import patch

from pvp import Battle, registry, trial_effects, trial_souls
from pvp.catalog import loadout
from pvp.session import Match
from pvp.state import CURRENT_RULES, Cast
from tests.pvp import NEUTRAL
from tests.pvp.test_december_effects import fixture, supported
from tests.pvp.test_trial_locks import duel
from tests.pvp.test_trial_session import record
from tests.pvp.test_trial_spans import advance


class BurnTrio(unittest.TestCase):
    def test_virtual_burn_has_no_dot_and_does_not_replace_an_anomaly(self):
        b = duel(4875)
        u, v = b.front(0), b.front(1)
        v.give('免弱化', 3)
        base = b.priority(0, 38284)
        b.end_phase()
        self.assertEqual(u.charges['神惧劫炎'], 3)
        self.assertEqual(b.priority(0, 38284), base + 2)
        self.assertEqual(v.hp, v.maxhp)
        self.assertNotIn('烧伤', v.status)
        b.switch(0, 1)
        self.assertFalse(u.charges['神惧劫炎'])

    def test_actual_pp_loss_and_burn_growth_before_expiry(self):
        b = duel(4875)
        u, v = b.front(0), b.front(1)
        u.charges['神惧劫炎'] = 5
        u.temp['炎兽先手'] = u.entries
        v.status['烧伤'] = b.turn + 1
        mid, other = next(iter(u.pp)), next(iter(v.pp))
        u.pp[mid] -= 3
        v.pp[other] -= 1
        b.end_phase()
        self.assertEqual(u.charges['神惧劫炎'], 4)
        self.assertEqual(v.skills[other].pp - v.pp[other], 3)
        self.assertEqual(v.status['烧伤'], b.turn + 2)
        self.assertEqual(u.skills[mid].pp - u.pp[mid], 3)

    def test_healing_uses_actual_recovery_or_shield(self):
        b = duel(4875)
        u, v = b.front(0), b.front(1)
        u.hp -= 73
        b.trigger('battle_end', u)
        self.assertEqual((v.hp, u.shield), (v.maxhp - 73, 0))
        b.trigger('battle_end', u)
        self.assertEqual(u.shield, u.maxhp // 3)

    def test_blocked_attempt_preserves_one_conversion(self):
        b = duel(4875)
        u, v = b.front(0), b.front(1)
        v.give('免异常', 2)
        c = Cast(v, u, v.skills[10008], True)
        registry.opponent_use(b, c)
        self.assertFalse(v.value('免异常'))
        u.charges['免异常'] = 1
        self.assertFalse(b.inflict(v, u, '麻痹'))
        self.assertTrue(b.inflict(v, u, '麻痹'))
        self.assertEqual(u.status, {'烧伤': b.turn + 2})
        self.assertTrue(b.inflict(v, u, '疲惫'))
        self.assertIn('疲惫', u.status)

    def test_2419_counts_real_foe_anomalies_and_caps_at_eight(self):
        self.assertTrue(supported(38284, 2419))
        self.assertFalse(supported(38284, 2419, 10))
        b, c = fixture(4875, 38284)
        u, v = c.user, c.target
        u.status.update(麻痹=b.turn + 2, 烧伤=b.turn + 2)
        v.status.update(烧伤=b.turn + 4, 寄生=b.turn + 3)
        u.charges['神惧劫炎'] = 6
        trial_effects.hit(b, c)
        self.assertFalse(u.status or v.status)
        self.assertEqual(u.charges['神惧劫炎'], 8)
        self.assertEqual(v.value('受疗降低'), 50)


def field(uid, mid=None, *, version=14, soul=None, own_burn=False):
    moves = [m.id for m in loadout(uid, experimental=True)]
    if mid and mid not in moves:
        moves[0] = mid
    left = [dict(uid=uid, moves=moves, **({'soul': soul} if soul else {}))]
    right = [dict(uid=NEUTRAL, panel={'hp': 3200})]
    if uid != 4875:
        (right if own_burn else left).append(4875)
    with patch('pvp.engine.CURRENT_RULES', max(CURRENT_RULES, 14)):
        b = Battle(left, right, seed=37, experimental=True, rules_version=version)
    u, v = b.front(0), b.front(1)
    v.status.clear()  # Discard any real burn from an entry hook.
    (u if own_burn else v).give('免弱化', 2)
    move = u.skills[mid or moves[0]]
    return b, Cast(u, v, move, True, power=move.power)


class PartyBurn(unittest.TestCase):
    def test_38284_checks_burn_after_cleansing_a_real_status(self):
        for version in (13, 14):
            for immune in (False, True):
                with self.subTest(version=version, immune=immune):
                    b, c = field(4875, 38284, version=version)
                    if not immune:
                        c.target.effects.clear()
                    c.target.status['烧伤'] = b.turn + 3
                    trial_effects.hit(b, c)
                    self.assertEqual(c.user.charges['神惧劫炎'], 3)
                    self.assertNotIn('烧伤', c.target.status)
                    self.assertEqual('焚烬' in c.target.status, version >= 14 and immune)

    def test_condition_tracks_living_source_and_active_immunity(self):
        for case in ('bench', 'ko', 'vanished', 'expired', 'other soul', 'wrong eid', 'real', 'legacy'):
            with self.subTest(case=case):
                b, c = field(3954, 33751, version=13 if case == 'legacy' else 14)
                source = b.teams[0][1]
                if case in ('ko', 'real'):
                    source.hp = 0
                if case == 'real':
                    c.target.status['烧伤'] = b.turn + 1
                if case == 'vanished':
                    source.memory['消逝'] = 1
                if case == 'other soul':
                    source.soul = None
                if case == 'wrong eid':
                    source.soul_eid = 0
                if case == 'expired':
                    advance(b)
                    advance(b)
                trial_effects.hit(b, c)
                self.assertEqual('睡眠' in c.target.status, case in ('bench', 'real'))

    def test_named_status_clauses_keep_their_original_followups(self):
        for uid, mid, key in ((4671, 28421, '技能无效'), (4671, 28818, '技能无效'),
                              (4517, 36663, '属性命中失效'), (4853, 29215, '免攻')):
            for version in (13, 14):
                with self.subTest(mid=mid, version=version):
                    b, c = field(uid, mid, version=version)
                    trial_effects.hit(b, c)
                    self.assertEqual(bool((c.user if uid == 4853 else c.target).value(key)), version >= 14)
                    self.assertNotIn('烧伤', c.target.status)
        for uid, mid in ((4622, 28660), (3954, 26950), (3954, 28341), (4589, 28555)):
            for version in (13, 14):
                with self.subTest(mid=mid, version=version):
                    b, c = field(uid, mid, version=version)
                    trial_effects.hit(b, c)
                    self.assertEqual(c.user.stage('atk'), 2 if version >= 14 else 1)

    def test_conditional_instant_ko_only_rolls_if_burned(self):
        for uid, mid, rate in ((4215, 14327, .2), (4215, 35049, .25), (4649, 37392, .3)):
            for version, passed in ((13, True), (14, False), (14, True)):
                with self.subTest(mid=mid, version=version, passed=passed):
                    b, c = field(uid, mid, version=version)
                    with patch.object(b, 'chance', return_value=passed) as roll:
                        trial_effects.hit(b, c)
                    self.assertEqual(sum(x.args == (rate,) for x in roll.call_args_list), int(version >= 14))
                    self.assertEqual(c.target.hp == 0, passed and version >= 14)

    def test_power_damage_and_bonus_loss_stay_separate(self):
        for version in (13, 14):
            for uid, mid in ((4219, 35068), (3467, 12359), (4871, 11590)):
                with self.subTest(mid=mid, version=version):
                    b, c = field(uid, mid, version=version)
                    trial_effects.prepare(b, c)
                    self.assertEqual(c.power, c.move.power * (2 if version >= 14 else 1))
            b, c = field(4344, 14903, version=version)
            trial_effects.hit(b, c)
            self.assertEqual(c.target.maxhp - c.target.hp, 100 if version >= 14 else 0)
            b, c = field(3986, 14623, own_burn=True, version=version)
            registry.trial_event(b, c.user, 'before_damage', c)
            self.assertEqual(c.multiplier, 2 if version >= 14 else 1)

    def test_hestia_uses_burn_branch_instead_of_drain(self):
        for version in (13, 14):
            b, c = field(4627, 37251, version=version)
            u, v = c.user, c.target
            b.trigger('start', u)
            self.assertEqual(u.temp['无焰'], version < 14)
            u.hp -= 300
            b.party[0]['佑灵灼火'] = 2
            trial_effects.hit(b, c)
            self.assertEqual(v.maxhp - v.hp, 800)
            self.assertEqual(u.maxhp - u.hp, 300 if version >= 14 else 0)
            self.assertFalse(v.status)

    def test_lingxi_fallback_and_bleed_are_independent(self):
        for version in (13, 14):
            for bleed in (False, True):
                b, c = field(4517, version=version)
                u, v = c.user, c.target
                if bleed:
                    v.status['流血'] = b.turn + 2
                b.trigger('battle_end', u)
                self.assertEqual(bool(v.value('禁疗')), version < 14 and not bleed)
                advance(b)
                self.assertEqual(bool(u.value('铃熙强攻')), version >= 14)
                self.assertEqual(bool(u.value('铃熙流血')), bleed)

    @patch('pvp.engine.CURRENT_RULES', max(CURRENT_RULES, 14))
    def test_lingxi_against_intrinsic_immunity_replays_with_or_without_fire_beast(self):
        # 3291 has permanent weakening immunity. No hand-written statuses or marker setup.
        for version in (13, 14):
            for bench in ([], [4875]):
                with self.subTest(version=version, bench=bench):
                    game = Match([dict(uid=4517, panel={'hp': 4000, 'spe': 1200}), *bench],
                                 [dict(uid=3291, panel={'hp': 4000})],
                                 experimental=True, rules_version=version, seed=17)
                    game.play(36663, 30376)
                    u, v = game.battle.front(0), game.battle.front(1)
                    virtual = version >= 14 and bool(bench)
                    self.assertEqual(bool(u.value('铃熙强攻')), virtual)
                    self.assertEqual(bool(v.value('属性命中失效')), virtual)
                    self.assertEqual(bool(v.value('禁疗')), not virtual)
                    self.assertFalse(v.status)
                    for key in ('def', 'spd', 'spe'):
                        self.assertEqual(u.stage(key), int(version < 14))
                        self.assertEqual(v.stage(key), int(version >= 14 and not bench))
                    replay = Match.replay(record(game), experimental=True)
                    self.assertEqual(replay.battle.snapshot(), game.battle.snapshot())
                    self.assertEqual(replay.battle.rng.getstate(), game.battle.rng.getstate())

    def test_xituo_blocks_recovery_and_uses_old_stacks_without_a_real_burn(self):
        for version in (13, 14):
            b, c = field(4622, version=version)
            u, v = c.user, c.target
            v.hp -= 100
            self.assertEqual(b.heal(v, 75), 0 if version >= 14 else 75)
            before = v.hp
            u.memory['战意'] = 3
            trial_souls.after_turn(b, u, v)
            self.assertEqual(before - v.hp, 30 if version >= 14 else 0)
            self.assertFalse(v.status)

    def test_anka_and_gelaoensi_take_opposite_branches(self):
        for version in (13, 14):
            for soul in (1438, 1992):
                b, c = field(4219, soul=soul, version=version)
                b.trigger('battle_end', c.user)
                self.assertEqual(bool(c.target.value('免弱化')), version >= 14)
                self.assertFalse(c.target.down)
                advance(b)
                self.assertEqual(bool(c.user.value('魂印先制')), version >= 14)
            b, c = field(3407, soul=2093, version=version)
            c.user.hp = 1
            trial_souls.after_turn(b, c.user, c.target)
            self.assertEqual(c.user.charges['格劳恩斯·攻击余次'], 0 if version >= 14 else 2)
            self.assertEqual(c.user.hp, 1)  # No generic abnormal-status heal.

    def test_vincent_distinguishes_owner_and_enemy_burn(self):
        for soul in (1797, 1864):
            for version in (13, 14):
                with self.subTest(soul=soul, version=version):
                    b, c = field(4589, soul=soul, version=version)
                    c.user.stages['atk'] = 1
                    self.assertEqual(bool(b.clear_stages(c.user)), version < 14)
                    c.damage = 10
                    registry.move_hook(b, 'used', c)
                    self.assertEqual(set(c.target.status), {'失明'} if version >= 14 else {'烧伤'})
                    if soul == 1864:
                        self.assertEqual(c.target.maxhp - c.target.hp, 200)
                    b, c = field(4589, soul=soul, version=version, own_burn=True)
                    u, v = c.user, c.target
                    u.hp -= 80
                    incoming = Cast(v, u, v.skills[10008], True)
                    loss = b.damage(v, u, 50, '攻击', cast=incoming)
                    self.assertEqual(loss, 0 if version >= 14 else 50)
                    self.assertEqual(u.maxhp - u.hp, 80 + loss - (50 if soul == 1864 and version >= 14 else 0))
                    c.damage = 10
                    registry.move_hook(b, 'used', c)
                    self.assertEqual('焚烬' in v.status, version >= 14)
                    self.assertFalse(u.status)
