"""Rule 5 I-group reactions through actual actions, opening souls and damage."""
import unittest

from pvp import Battle
from pvp.catalog import loadout
from pvp.trial_extra_i_common import key


def duel(uid, foe=4712, *, atk=1100, side=0, version=5, reserve=False):
    def unit(species, speed, power):
        moves = [m.id for m in loadout(species, experimental=True)]
        if species == 4712:
            moves[0] = 11904  # Learned multi-hit attack outside the default loadout.
        panel = {'hp': 6000, 'spe': speed, 'atk': power, 'spa': power, 'def': 300, 'spd': 300}
        return dict(uid=species, panel=panel, moves=moves)

    owner, opponent = [unit(uid, 600, 400)], [unit(foe, 200, atk)]
    if reserve:
        owner.append(unit(2724, 300, 400))
    teams = (opponent, owner) if side else (owner, opponent)
    b = Battle(*teams, experimental=True, audit=True, seed=11, rules_version=version)
    return b, b.front(side), b.front(1-side)


def reactions(b):
    return [(row['source_skill'], effect['effect_id'])
            for row in b.ledger.report(b)['rules'] if row.get('source_skill') and row['triggered']
            for effect in row.get('seerapi', ())]


def segments(b):
    return [event for event in b.ledger.report(b)['events']
            if event['skill'] == 11904 and event['kind'] == '攻击']


class ReceivedMove(unittest.TestCase):
    def test_late_direct_cast_preserves_all_future_response_turns(self):
        for uid, sid, eid, turns in ((4808, 29127, 817, 1), (4648, 28737, 817, 3),
                                     (4163, 27437, 1617, 4)):
            with self.subTest(sid=sid):
                b, u, v = duel(uid)
                b.execute(v, 11904, True)
                b.execute(u, sid, False)
                effect = u.effects[key(sid, eid)]
                self.assertEqual((effect.start, effect.stop), (u.turn+1, u.turn+1+turns))
                b.execute(v, 11904, True)
                self.assertNotIn((sid, eid), reactions(b))

    def test_817_and_1617_once_per_landed_skill_even_at_zero_hp_loss(self):
        for uid, sid, eid in ((4648, 28737, 817), (4808, 29127, 817), (4163, 27437, 1617)):
            with self.subTest(sid=sid):
                b, u, v = duel(uid)
                u.shield = 5000
                b.step(sid, 11904)
                hits = segments(b)
                self.assertGreater(len(hits), 1)
                self.assertTrue(all(e['shield'] and not e['loss'] for e in hits))
                self.assertEqual(reactions(b).count((sid, eid)), 1)
                if eid == 817:
                    self.assertEqual(v.value('易伤'), 1)
                else:
                    self.assertEqual(v.status.get('石化'), v.turn+1)

    def test_1617_blocked_stone_raises_all_levels_once_above_entry_boosts(self):
        b, u, v = duel(4163)
        before = dict(u.stages)
        v.give('免异常', 1)
        b.step(27437, 11904)
        self.assertNotIn('石化', v.status)
        self.assertEqual(u.stages, {stat: n+1 for stat, n in before.items()})

    def test_1793_shield_preserves_charge_and_threshold_uses_total_skill_loss(self):
        b, u, v = duel(4355, atk=2000)
        u.shield = 5000
        b.step(35796, 11904)
        self.assertEqual(u.charges[key(35796, 1793)], 1)
        self.assertNotIn((35796, 1793), reactions(b))
        b.clear_shield(u)
        attack = b.execute(v, 11904, True)
        self.assertGreater(attack.damage, 777)
        self.assertTrue(all(e['loss'] < 777 for e in segments(b)))
        self.assertEqual(u.hp, u.maxhp)
        b.execute(v, 11904, True)
        self.assertLess(u.hp, u.maxhp)
        self.assertEqual(reactions(b).count((35796, 1793)), 1)

    def test_2628_consumes_one_move_including_all_segments_on_either_side(self):
        for side in (0, 1):
            with self.subTest(side=side):
                b, u, v = duel(4971, side=side)
                v.stages.update(acc=5, spd=5)
                b.execute(u, 38664, False)
                b.grant_attack_immunity(u, 1)
                self.assertEqual(b.execute(v, 11904, True).damage, 0)
                self.assertEqual(u.charges[key(38664, 2628)], 50)
                attack = b.execute(v, 11904, True)
                hits = segments(b)[-attack.hits:]
                self.assertGreater(len(hits), 1)
                self.assertEqual([e['adjusted'] for e in hits], [e['raw']//2 for e in hits])
                repeated = b.execute(v, 11904, True)
                self.assertGreater(repeated.damage, 0)
                self.assertEqual(repeated.damage, repeated.raw)

    def test_2628_core_and_one_use_reductions_apply_once_each(self):
        b, u, v = duel(4971)
        v.stages.update(acc=5, spd=5)
        b.execute(u, 38664, False)
        u.give('减伤', 1, .5)
        v.temp['减伤上限'] = 1
        v.charges['穿伤'] = 1
        attack = b.execute(v, 11904, True)
        self.assertEqual(attack.ignore_reduction, 1)
        first, *later = segments(b)
        self.assertEqual(first['raw'], first['adjusted'])
        self.assertTrue(later)
        for e in later:
            after_core = int(e['raw']*.7)
            self.assertEqual(e['adjusted'], after_core*70//100)


class BarrierReactions(unittest.TestCase):
    def test_1751_break_on_final_segment_counts_the_next_enemy_action(self):
        for use_step in (False, True):
            for side in (0, 1):
                with self.subTest(use_step=use_step, side=side):
                    b, u, v = duel(3532, side=side)
                    if use_step:
                        b.step(*((11904, 25915) if side else (25915, 11904)))
                    else:
                        b.execute(u, 25915, True)
                        b.execute(v, 11904, False)
                    self.assertEqual(sum(e['shield'] for e in segments(b)), 400)
                    self.assertEqual(v.maxhp-v.hp, 400)
                    self.assertEqual(reactions(b).count((25915, 1751)), 1)
                    self.assertEqual(v.status.get('疲惫'), 3)
                    if use_step:
                        self.assertIsNone(b.execute(v, 11904, True))

    def test_1351_partial_cover_then_only_one_attack_is_sealed(self):
        b, u, v = duel(3637, 4163)
        b.step(26195, 27437)
        self.assertEqual(u.cover, 50)
        self.assertFalse(v.charges['封攻'])
        b.execute(v, 27437, True)
        self.assertEqual(u.cover, 0)
        self.assertEqual(v.charges['封攻'], 1)
        self.assertTrue(b.execute(v, 34774, True).invalid)
        self.assertFalse(b.execute(v, 34774, True).invalid)
        self.assertEqual(reactions(b).count((26195, 1351)), 1)

    def test_1388_cover_break_during_enemy_move_seals_next_turn(self):
        for use_step in (False, True):
            b, u, v = duel(4600, 4163)
            if use_step:
                b.step(28586, 27437)
                self.assertTrue(b.execute(v, 34774, True).invalid)
            else:
                b.execute(u, 28586, True)
                b.execute(v, 27437, False)
                self.assertFalse(v.value('封攻'))
            self.assertEqual((u.shield, u.cover), (300, 0))
            self.assertEqual((v.effects['封攻'].start, v.effects['封攻'].stop), (2, 3))

    def test_1752_and_1754_nested_break_hits_only_enemy_cover_once(self):
        for uid, sid, eid in ((3516, 25873, 1752), (4600, 28586, 1754)):
            with self.subTest(eid=eid):
                b, u, v = duel(uid, 4600, atk=2000)
                b.execute(u, sid, True)
                b.execute(v, 28586, False)
                attack = b.execute(v, 37093, True)
                self.assertEqual((u.shield, v.cover, v.shield), (0, 0, 300))
                self.assertEqual(u.hp, u.maxhp-attack.damage)
                # 1985 reacts to the same break before the 1752 fixed packet.
                self.assertEqual(v.hp, v.maxhp - (v.maxhp//3 if uid == 3516 else 0))
                self.assertEqual(reactions(b), [(28586, 1388), (sid, eid)])
                self.assertFalse(hasattr(b, '_trial_stack'))
                if eid == 1752:
                    self.assertEqual(list(v.pp.values()).count(0), 2)
                else:
                    self.assertEqual(u.cover, 300)
                    self.assertEqual(u.charges['翻倍'], 1)

    def test_switch_drops_both_reactions_and_does_not_break_barriers(self):
        b, u, v = duel(4600, reserve=True)
        b.execute(u, 28586, True)
        self.assertEqual((u.shield, u.cover), (300, 300))
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual(u.entries, 2)
        self.assertEqual((u.shield, u.cover, v.hp), (0, 0, v.maxhp))
        u.shield = u.cover = 10
        b.clear_shield(u)
        b.clear_cover(u)
        self.assertFalse(reactions(b))
        self.assertFalse(u.charges['翻倍'])
        self.assertNotIn('封攻', v.effects)

    def test_legacy_steps_never_grant_the_trial_shield(self):
        for version in range(1, 5):
            b, u, v = duel(3532, version=version)
            b.step(25915, 11904)
            self.assertFalse(any(e['shield'] for e in segments(b)))
            self.assertFalse(reactions(b))
            self.assertEqual(v.hp, v.maxhp)
