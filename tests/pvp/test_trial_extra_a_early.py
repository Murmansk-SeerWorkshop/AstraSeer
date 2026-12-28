"""Rules-5 A clauses with real trial owners and engine primitives."""
import unittest

from tests.pvp.clause_fixture import clause_battle
from pvp import trial_extra_a as extra
from pvp.catalog import profile
from pvp.session import Match
from pvp.state import Cast
from tests.pvp.test_trial_session import record


def fixture(uid, sid, enemy=None, *, bench=False):
    preset = profile(uid, experimental=True)['trial_presets'][1]
    user = dict(uid=uid, moves=(sid, *preset[1:4]), panel={'hp': 1200})
    foe = enemy or dict(uid=4732, moves=(10008, 10037, 20002, 20017), panel={'hp': 1200})
    backup = dict(uid=2724, moves=(10008, 12007, 20190, 20030))
    b = clause_battle([user, 3739] if bench else [user], [foe, backup] if bench else [foe],
               experimental=True, rules_version=5, audit=True)
    u, v = b.front(0), b.front(1)
    return b, Cast(u, v, u.skills[sid], first=True, power=u.skills[sid].power)


class EarlyTrialClauses(unittest.TestCase):
    def test_62_deadline_counts_four_later_turns_with_real_replay(self):
        owner = dict(uid=4712, moves=(37740, 28934, 28936, 37743), panel={'hp': 4000})
        target = dict(uid=4732, moves=(10008, 10037, 20002, 20017), panel={'hp': 6000})
        for side in (0, 1):
            left, right = (target, owner) if side else (owner, target)
            game = Match([left], [right], seed=1, experimental=True, rules_version=5)
            u, v = game.battle.front(side), game.battle.front(1-side)
            for i in range(5):
                mine, theirs = (37740, 20017) if i == 0 else (37743, 10008)  # 28934 purges the deadline via soul 1914.
                commands = (theirs, mine) if side else (mine, theirs)
                game.play(*commands)
                self.assertGreater(u.hp, 0)
                self.assertEqual(bool(v.hp), i < 4)
                self.assertTrue(all(n['residual'] == 0 for n in game.steps[-1]['trace']['net']))
            self.assertEqual(game.battle.winner, side)
            replay = Match.replay(record(game), experimental=True)
            self.assertEqual(game.battle.snapshot(), replay.battle.snapshot())

    def test_62_only_the_original_pair_keeps_the_deadline(self):
        for action in ('purge', 'caster', 'victim', 'expel', 'fall', 'other'):
            with self.subTest(action=action):
                b, c = fixture(4712, 37740, bench=True)
                u, v = c.user, c.target
                self.assertTrue(extra.hit(b, c, 62, (4,)))
                self.assertFalse(v.value('七式'))
                b._finish_turn()
                self.assertEqual(v.value('七式'), 37740)
                self.assertTrue(extra.hit(b, Cast(u, v, c.move, True), 62, (4,)))
                self.assertEqual(v.effects['七式'].stop, b.turn+5)
                if action == 'purge':
                    self.assertTrue(b.purge(v))
                elif action == 'fall':
                    b.ko(v, u)
                    b.resolve_ko()
                elif action == 'expel':
                    self.assertTrue(b.expel(u))
                elif action == 'other':
                    v.give('七式', 7, later=True)
                    b.switch(0, 1)
                    self.assertEqual(v.effects['七式'].value, 1)
                    continue
                else:
                    b.switch(int(action == 'victim'), 1)
                self.assertNotIn('七式', v.effects)
                self.assertNotIn('七式', b.front(1).effects)

    def test_6_reflects_only_actual_damage_with_percentage_mitigation(self):
        for uid, sid, divisor in ((4732, 10038, 4), (4732, 10039, 4),
                                  (4647, 10043, 4), (4647, 37378, 2)):
            with self.subTest(sid=sid):
                b, c = fixture(uid, sid)
                u, v = c.user, c.target
                u.cover, u.resist['百分比'] = 10, 20
                c.raw = 499
                self.assertFalse(extra.hit(b, c, 6, (divisor,)))
                self.assertEqual((u.hp, u.cover), (1200, 10))
                c.damage = 203
                self.assertTrue(extra.hit(b, c, 6, (divisor,)))
                self.assertEqual(u.hp, 1200+10-(203//divisor)*80//100)
                u.give('弹粉', 1)
                self.assertFalse(extra.hit(b, c, 6, (divisor,)))
                self.assertEqual(v.hp, 1200)

    def test_13_parasite_starts_at_next_action_and_ticks_five_times(self):
        b, c = fixture(4647, 20007)
        u, v = c.user, c.target
        u.hp = 100
        b.action_start(u, c.id)
        self.assertTrue(extra.hit(b, c, 13, (5,)))
        self.assertEqual((u.hp, v.hp), (100, 1200))
        self.assertFalse(b.purge(v))
        for _ in range(5):
            b._finish_turn()
            b.action_start(u, c.id)
        self.assertEqual((u.hp, v.hp), (850, 450))
        b._finish_turn()
        b.action_start(u, c.id)
        self.assertNotIn('寄生', v.status)
        self.assertEqual((u.hp, v.hp), (850, 450))

    def test_13_excludes_grass_before_attempt_and_respects_immunity(self):
        for enemy in (4647, 3739):
            b, c = fixture(4647, 20007, enemy)
            self.assertFalse(extra.hit(b, c, 13, (5,)))
            self.assertEqual(c.user.attempts, [])
        b, c = fixture(4647, 20007)
        c.target.give('免异常', 1)
        self.assertFalse(extra.hit(b, c, 13, (5,)))
        self.assertNotIn('寄生', c.target.status)

    def test_13_and_451_conversion_does_not_report_requested_status(self):
        for uid, sid, eid, args in ((4647, 20007, 13, (5,)), (3847, 30813, 451, (100, 1))):
            with self.subTest(sid=sid):
                b, c = fixture(uid, sid)
                b.party[1]['星执者'] = 300
                self.assertFalse(extra.hit(b, c, eid, args))
                self.assertEqual(set(c.target.status), {'星赐'})
                self.assertEqual(len(c.user.attempts), 1)

    def test_135_floor_is_before_shields_and_cannot_lower_an_existing_floor(self):
        b, c = fixture(3491, 14770)
        c.power, c.target.shield = 1, 40
        self.assertTrue(extra.prepare(b, c, 135, (150,)))
        b.strike(c)
        self.assertEqual((c.raw, c.damage), (150, 110))
        c.floor = 200
        self.assertFalse(extra.prepare(b, c, 135, (150,)))
        self.assertEqual(c.floor, 200)

    def test_167_only_with_a_negative_stage_and_fixed_damage(self):
        b, c = fixture(4649, 37390)
        v = c.target
        v.stages['spe'] = 2
        self.assertFalse(extra.hit(b, c, 167, (300,)))
        v.stages['acc'] = -1
        v.resist['固定'], v.cover = 20, 100
        self.assertTrue(extra.hit(b, c, 167, (300,)))
        self.assertEqual((v.hp, v.cover), (1060, 0))
        v.give('免固定', 1)
        self.assertFalse(extra.hit(b, c, 167, (300,)))

    def test_190_clears_only_positive_stages_after_attack_and_can_be_purged(self):
        for uid, sid in ((4288, 21631), (4000, 22638)):
            b, c = fixture(uid, sid)
            u, v = c.user, c.target
            self.assertTrue(extra.hit(b, c, 190, (5,)))
            self.assertEqual(u.effects['地岩装甲'].stop, u.turn+5)
            v.stages['acc'] = -1
            b.execute(v, 20017, False)
            self.assertTrue(v.up)
            v.give('必中', 1)
            b.execute(v, 10008, False)
            self.assertEqual((v.up, v.down), (0, 1))
            self.assertTrue(b.purge(u))
            v.stages['spe'] = 2
            b.execute(v, 10008, False)
            self.assertEqual(v.stages['spe'], 2)
            v.acted = True
            self.assertTrue(extra.hit(b, c, 190, (5,)))
            self.assertEqual(u.effects['地岩装甲'].start, u.turn+1)

    def test_198_two_distinct_stages_in_one_weakening_attempt(self):
        for uid, sid in ((13311, 23800), (3739, 26093)):
            b, c = fixture(uid, sid)
            self.assertTrue(extra.hit(b, c, 198, (2, 2)))
            self.assertEqual(sorted(c.target.stages.values()), [-2, -2, 0, 0, 0, 0])
            c.target.give('免弱化', 1)
            self.assertFalse(extra.hit(b, c, 198, (2, 2)))
            self.assertEqual(sum(c.target.stages.values()), -4)

    def test_411_uses_current_hp_and_consecutive_count_not_total_uses(self):
        b, c = fixture(3425, 31054)
        c.user.uses[c.id] = 8
        v = c.target
        v.hp = 1001
        for streak, pct in ((1, 8), (2, 12), (3, 16), (4, 20), (5, 20), (1, 8)):
            c.user.streak = streak
            hp = v.hp
            self.assertTrue(extra.hit(b, c, 411, (8, 4, 20)))
            self.assertEqual(v.hp, hp-hp*pct//100)
        v.give('免百分比', 1)
        self.assertFalse(extra.hit(b, c, 411, (8, 4, 20)))

    def test_432_evasion_respects_sure_hit_switches_and_purge(self):
        for uid, sid, turns in ((4355, 23729, 3), (13311, 23800, 2)):
            b, c = fixture(uid, sid, bench=True)
            u, v = c.user, c.target
            u.stages['spe'] = 1  # Keep 4355's own unboosted evasion out of the test.
            self.assertTrue(extra.hit(b, c, 432, (turns,)))
            self.assertEqual(u.effects['闪避攻击'].stop, u.turn+turns)
            self.assertTrue(b.execute(v, 10008, False).missed)
            self.assertFalse(b.execute(v, 10037, False).missed)
            self.assertFalse(b.execute(v, 20002, False).missed)
            b.switch(1, 1)
            self.assertTrue(b.execute(b.front(1), 10008, False).missed)
            self.assertTrue(b.purge(u))
            b.switch(1, 0)
            self.assertFalse(b.execute(v, 10008, False).missed)
            v.acted = True
            self.assertFalse(extra.hit(b, c, 432, (turns,)))
            self.assertTrue(extra.hit(b, Cast(u, v, u.skills[sid], False), 432, (turns,)))
            self.assertEqual(u.effects['闪避攻击'].start, u.turn+1)
            b.switch(0, 1)
            self.assertNotIn('闪避攻击', u.effects)

    def test_451_one_random_status_no_retry_if_immune(self):
        seen = set()
        for seed in range(12):
            b, c = fixture(3847, 30813)
            b.rng.seed(seed)
            self.assertTrue(extra.hit(b, c, 451, (100, 1)))
            self.assertEqual(len(c.target.status), 1)
            seen.update(c.target.status)
            c.target.give('免异常', 1)
            self.assertFalse(extra.hit(b, c, 451, (100, 1)))
            self.assertEqual(len(c.user.attempts), 2)
        self.assertEqual(seen, {'烧伤', '冻伤', '中毒'})

    def test_474_boost_only_first_even_with_positive_priority(self):
        b, c = fixture(4344, 14902)
        u = c.user
        b.clear_stages(u)  # 4344 can receive separate start-of-turn boosts.
        c.first = False
        u.temp['本招先制'] = 3
        self.assertFalse(extra.hit(b, c, 474, (0, 100, 1)))
        c.first = True
        u.temp['本招先制'] = 0
        self.assertTrue(extra.hit(b, c, 474, (0, 100, 1)))
        self.assertEqual((u.up, u.stages['atk']), (1, 1))
        u.stages['atk'] = 6
        self.assertFalse(extra.hit(b, c, 474, (0, 100, 1)))
