"""The fifth's on-hit reward and the later post-verdict event are distinct."""
import unittest

from pvp import Battle, trial_effects, trial_extra_i as clauses
from pvp.state import Cast
from pvp.terms import references, trigger_tag
from pvp.trial_extra_i_common import key
from tests.pvp.test_trial_extra_i import apply, fixture


SID, EID = 38455, 2456
MARKER = key(SID, EID)


def redeem(b, c):
    return clauses.after_ko(b, c.user, c.target, SID, EID, (1,), c)


class DefeatReward(unittest.TestCase):
    def test_source_slot_tag_and_legacy_guards(self):
        self.assertEqual(references()['skills'][str(SID)][4], [EID, [1]])
        self.assertEqual(clauses.TAGS[EID], trigger_tag(EID))
        self.assertEqual(clauses.compile_clause(SID, EID, (1,)), ('hit', 'after_ko'))
        for sid, args in ((38488, (1,)), (38602, (1,)), (SID, (2,)), (SID, (True,))):
            self.assertIsNone(clauses.compile_clause(sid, EID, args))
        for version in range(1, 5):
            b, c = fixture(3847, SID, version=version)
            self.assertFalse(apply(b, c, EID))
            c.user.charges[MARKER] = 1
            c.target.hp = 0
            self.assertFalse(redeem(b, c))
            self.assertEqual(c.user.charges[MARKER], 1)

    def test_same_cast_waits_for_confirmed_defeat_and_restores_every_slot(self):
        b, c = fixture(3847, SID)
        u, v = c.user, c.target
        u.hp = 200
        b.pp(u, -4)
        v.hp = 0
        self.assertFalse(redeem(b, c))
        self.assertTrue(apply(b, c, EID))
        self.assertEqual((u.hp, u.pp[SID]), (200, 1))
        v.hp = 1  # A defeat response revived the foe.
        self.assertFalse(redeem(b, c))
        v.hp = 0
        self.assertTrue(redeem(b, c))
        self.assertEqual(u.hp, u.maxhp)
        self.assertEqual(u.pp, {mid: m.pp for mid, m in u.skills.items()})
        self.assertNotIn(MARKER, u.charges)

    def test_non_ko_1821_restores_two_pp_then_a_muted_later_move_redeems_once(self):
        b, c = fixture(3847, SID)
        u, v = c.user, c.target
        u.hp = 90
        b.pp(u, -4)
        self.assertTrue(apply(b, c, EID))
        b.verdict(c)
        self.assertEqual((u.hp, u.pp[SID]), (90, 3))
        self.assertTrue(apply(b, c, EID))
        b.purge(u)
        self.assertEqual(u.charges[MARKER], 1)
        u.turn = v.turn = b.turn = 2
        u.reset_turn()
        v.reset_turn()
        v.hp = 1
        u.charges['命中失效'] = 1
        last = b.execute(u, 33205, True)
        self.assertTrue(last.hit_muted)
        self.assertEqual(v.hp, 0)
        self.assertTrue(redeem(b, last))
        self.assertEqual((u.hp, u.pp[SID]), (u.maxhp, u.skills[SID].pp))
        u.hp = 120
        self.assertFalse(redeem(b, last))
        self.assertEqual(u.hp, 120)

    def test_no_reward_from_a_suppressed_source_or_an_ineligible_finisher(self):
        for flag in ('bonus', 'missed', 'invalid', 'hit_muted'):
            b, c = fixture(3847, SID)
            setattr(c, flag, True)
            self.assertFalse(apply(b, c, EID))
            self.assertNotIn(MARKER, c.user.charges)
        for mode in ('bonus', 'missed', 'invalid', 'sacrifice', 'reserve', 'owner_ko', 'stale'):
            with self.subTest(mode=mode):
                b, c = fixture(3847, SID, foe=4950 if mode == 'reserve' else 2724)
                u, v = c.user, c.target
                self.assertTrue(apply(b, c, EID))
                u.hp, v.hp = 120, 0
                if mode == 'sacrifice':
                    b.sacrifice(v)
                elif mode == 'owner_ko':
                    u.hp = 0
                elif mode == 'stale':
                    c.target_entry -= 1
                elif mode != 'reserve':
                    setattr(c, mode, True)
                    c.bypass = True
                self.assertFalse(redeem(b, c))
                self.assertEqual(u.charges[MARKER], 1)

    def test_pp_and_hp_recovery_are_independent_and_blocking_heal_still_spends(self):
        for forbid, pp_loss, full in ((False, 0, False), (True, 2, False), (True, 0, False),
                                       (False, 2, True), (False, 0, True)):
            b, c = fixture(3847, SID)
            u = c.user
            self.assertTrue(apply(b, c, EID))
            u.hp, c.target.hp = u.maxhp if full else 100, 0
            if forbid:
                u.give('禁疗', 1)
            b.pp(u, -pp_loss)
            self.assertIs(redeem(b, c), (not forbid and not full) or bool(pp_loss))
            self.assertEqual(u.hp, 100 if forbid else u.maxhp)
            self.assertEqual(u.pp[SID], u.skills[SID].pp)
            self.assertNotIn(MARKER, u.charges)

    def test_owner_switch_drops_charge_but_enemy_switch_does_not(self):
        b = Battle([3847, 2724], [4163, 4355], experimental=True, rules_version=5, seed=11)
        u, v = b.front(0), b.front(1)
        source = Cast(u, v, u.skills[SID], True)
        self.assertTrue(apply(b, source, EID))
        b.switch(1, 1)
        self.assertEqual(u.charges[MARKER], 1)
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertIs(b.front(0), u)
        self.assertNotIn(MARKER, u.charges)
        self.assertFalse(apply(b, source, EID))

    @unittest.skipUnless('after_ko' in trial_effects.EXTRA_EVENTS, '需要引擎的击败后通知')
    def test_actual_first_or_second_turn_ko_restores_before_replacement(self):
        for side in (0, 1):
            order = 1 if side == 0 else -1
            for same in (True, False):
                with self.subTest(side=side, same=same):
                    teams = ([dict(uid=3847, panel={'hp': 6000, 'spe': 700})],
                             [dict(uid=4600, panel={'hp': 800, 'spe': 90}), 4163])
                    b = Battle(*teams[::order], seed=11, rules_version=5, experimental=True, audit=True)
                    u, v = b.front(side), b.front(1-side)
                    u.hp = 100
                    b.pp(u, -3)
                    if same:
                        v.hp = 1
                    b.step(*(SID, 37093)[::order])
                    if not same:
                        self.assertGreater(v.hp, 0)
                        self.assertEqual((u.charges[MARKER], u.pp[SID]), (1, 3))
                        u.charges['命中失效'] = 1
                        b.step(*(33205, 37093)[::order])
                    self.assertEqual(v.hp, 0)
                    self.assertEqual(u.hp, u.maxhp)
                    self.assertEqual(u.pp, {mid: m.pp for mid, m in u.skills.items()})
                    self.assertNotIn(MARKER, u.charges)
                    rows = [r for r in b.ledger.report(b)['rules'] if r.get('source_skill') == SID
                            and any(e['effect_id'] == EID for e in r.get('seerapi', ()))]
                    self.assertEqual(len(rows), 1)
