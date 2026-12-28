"""Real trial moves and direct callbacks, independent of central registration."""
import unittest
from unittest.mock import patch

from pvp import trial_extra_g_early as extra
from pvp.catalog import profile
from pvp.state import Cast
from tests.pvp.test_trial_extra_g import isolated_battle


def fixture(uid, sid):
    moves = profile(uid, experimental=True)['trial_presets'][1]
    if sid not in moves:
        moves = (sid, *moves[1:])
    owner = dict(uid=uid, moves=moves, panel={'hp': 1600})
    foe = dict(uid=4732, moves=(10008, 10037, 20002, 20017), panel={'hp': 1600})
    b = isolated_battle([owner, 3739], [foe])
    u = b.front(0)
    return b, Cast(u, b.enemy(u), u.skills[sid], first=True, power=u.skills[sid].power)


def advance(b):
    # Isolate the engine clock from any centrally registered start listeners.
    b.turn += 1
    for side in (0, 1):
        unit = b.front(side)
        unit.turn = b.turn
        unit.reset_turn()


class EarlyHits(unittest.TestCase):
    def test_516_strict_half_and_732_no_critical_include_accuracy(self):
        for hp, step in ((799, 2), (800, 1), (801, 1)):
            b, c = fixture(3491, 25811)
            c.user.hp = hp
            self.assertTrue(extra.hit(b, c, 516, (1, 1, 1, 1, 1, 1, 2)))
            self.assertEqual(list(c.user.stages.values()), [step]*6)
        b, c = fixture(4697, 37685)
        c.hits, c.crit = 8, True
        self.assertFalse(extra.hit(b, c, 732, (1,)*6))
        c.crit = False
        self.assertTrue(extra.hit(b, c, 732, (1,)*6))
        self.assertEqual(list(c.user.stages.values()), [1]*6)
        b.change(c.user, 5)
        self.assertFalse(extra.hit(b, c, 732, (1,)*6))

    def test_669_uses_final_defeat_and_only_attack_priority_next_turn(self):
        b, c = fixture(3406, 30949)
        base = [b.priority(0, sid) for sid in (30949, 25581)]
        self.assertFalse(extra.verdict(b, c, 669, (), False))
        self.assertNotIn('攻击先制', c.user.effects)
        c.target.hp = 0
        self.assertTrue(extra.verdict(b, c, 669, (), True))
        self.assertEqual(c.user.value('攻击先制'), 0)
        advance(b)
        self.assertEqual(b.priority(0, 30949), base[0]+1)
        self.assertEqual(b.priority(0, 25581), base[1])
        advance(b)
        self.assertEqual(c.user.value('攻击先制'), 0)

    def test_784_transfers_only_positive_levels_at_defeat_and_obeys_locks(self):
        b, c = fixture(4421, 36131)
        u, v = c.user, c.target
        v.stages.update(atk=3, acc=-2)
        self.assertFalse(extra.verdict(b, c, 784, (), False))
        v.hp = 0
        v.give('锁强化', 1)
        self.assertFalse(extra.verdict(b, c, 784, (), True))
        self.assertEqual((v.stages['atk'], u.up), (3, 0))
        advance(b)
        u.stages['atk'] = 5
        self.assertTrue(extra.verdict(b, c, 784, (), True))
        self.assertEqual((u.stages['atk'], v.stages['atk'], v.stages['acc']), (6, 0, -2))
        self.assertFalse(extra.verdict(b, c, 784, (), True))

    def test_695_rolls_only_on_the_foes_status_move_and_honours_acted(self):
        for uid, sid, percent, acted in ((5000, 18006, 50, False), (3406, 30948, 70, True)):
            b, c = fixture(uid, sid)
            v = c.target
            v.acted = acted
            with patch.object(b.rng, 'random', return_value=percent/100) as roll:
                self.assertTrue(extra.hit(b, c, 695, (3, percent)))
                roll.assert_not_called()
                if acted:
                    self.assertEqual(v.value('概率封属'), 0)
                    advance(b)
                self.assertEqual(v.value('概率封属'), percent/100)
                self.assertFalse(b.execute(v, 20002, False).invalid)
                roll.return_value = percent/100-.001
                self.assertTrue(b.execute(v, 20002, False).invalid)
                self.assertFalse(b.execute(v, 10008, False).invalid)
            advance(b)
            advance(b)
            self.assertEqual(v.value('概率封属'), percent/100)
            advance(b)
            self.assertEqual(v.value('概率封属'), 0)

    def test_32393_clear_then_purge_in_slot_order(self):
        b, c = fixture(3683, 32393)
        v = c.target
        self.assertFalse(extra.hit(b, c, 736, (1,)))
        self.assertFalse(extra.hit(b, c, 1032, (1,)))
        v.stages['spe'] = 1
        self.assertTrue(extra.hit(b, c, 736, (1,)))
        self.assertEqual((v.up, v.value('封属')), (0, 1))
        self.assertTrue(extra.hit(b, c, 1032, (1,)))
        self.assertEqual((v.value('封属'), v.value('封攻')), (0, 0))
        advance(b)
        self.assertEqual(v.value('封攻'), 1)
        advance(b)
        self.assertEqual(v.value('封攻'), 0)

    def test_32393_locked_round_and_late_seal(self):
        b, c = fixture(3683, 32393)
        v = c.target
        v.acted = True
        v.give('锁回合', 2)
        v.stages['def'] = 1
        self.assertTrue(extra.hit(b, c, 736, (1,)))
        self.assertFalse(extra.hit(b, c, 1032, (1,)))
        self.assertEqual(v.value('封属'), 0)
        advance(b)
        self.assertEqual((v.value('封属'), v.value('封攻')), (1, 0))

    def test_863_only_when_second_and_only_next_attack_turn(self):
        for uid, sid in ((2987, 19103), (4765, 37907)):
            b, c = fixture(uid, sid)
            self.assertFalse(extra.hit(b, c, 863, (1,)))
            c.first = False
            self.assertTrue(extra.hit(b, c, 863, (1,)))
            self.assertEqual(c.target.value('封攻'), 0)
            advance(b)
            self.assertTrue(b.execute(c.target, 10008, True).invalid)
            self.assertFalse(b.execute(c.target, 20002, True).invalid)
            advance(b)
            self.assertEqual(c.target.value('封攻'), 0)

    def test_880_and_979_reward_only_successful_purge(self):
        for uid, sid, eid, args, turns in ((3022, 19227, 880, (3,), 1),
                                            (4532, 36748, 880, (3,), 1),
                                            (3378, 30791, 979, (2, 1), 2)):
            b, c = fixture(uid, sid)
            c.target.give('免异常', 3, removable=False)
            self.assertFalse(extra.hit(b, c, eid, args))
            c.target.give('增伤', 2, .5)
            self.assertTrue(extra.hit(b, c, eid, args))
            self.assertEqual((c.target.value('增伤'), c.user.value('先制')), (0, 0))
            for _ in range(turns):
                advance(b)
                self.assertEqual(c.user.value('先制'), args[-1])
            advance(b)
            self.assertEqual(c.user.value('先制'), 0)

    def test_884_survives_purge_and_invalidates_exactly_one_actual_move(self):
        for sid in (10008, 20002):
            b, c = fixture(3022, 24707)
            v = c.target
            self.assertTrue(extra.hit(b, c, 884, ()))
            self.assertFalse(extra.hit(b, c, 884, ()))
            b.purge(v)
            v.give('停动', 1)
            self.assertIsNone(b.execute(v, sid, False))
            advance(b)
            self.assertTrue(b.execute(v, sid, False).invalid)
            self.assertFalse(b.execute(v, sid, False).invalid)

    def test_950_purge_required_for_two_turn_evasion_excluding_sure_hits(self):
        b, c = fixture(4648, 37381)
        u, v = c.user, c.target
        self.assertFalse(extra.hit(b, c, 950, (2,)))
        v.give('锁回合', 1)
        self.assertFalse(extra.hit(b, c, 950, (2,)))
        advance(b)
        v.give('免异常', 2)
        v.acted = True
        self.assertTrue(extra.hit(b, c, 950, (2,)))
        self.assertEqual((v.value('免异常'), u.value('闪避攻击')), (0, 0))
        for _ in range(2):
            advance(b)
            self.assertTrue(b.execute(v, 10008, True).missed)
            self.assertFalse(b.execute(v, 10037, True).missed)
            self.assertFalse(b.execute(v, 20002, True).missed)
        advance(b)
        self.assertFalse(b.execute(v, 10008, True).missed)

    def test_999_multiplies_per_distinct_boost_and_keeps_existing_factor(self):
        b, c = fixture(4853, 38172)
        c.multiplier = 2
        self.assertFalse(extra.prepare(b, c, 999, (1, 15)))
        c.user.stages.update(atk=6, spe=-3, acc=1)
        self.assertTrue(extra.prepare(b, c, 999, (1, 15)))
        self.assertAlmostEqual(c.multiplier, 2.6)

    def test_1019_strict_actual_damage_threshold_and_late_seal(self):
        b, c = fixture(3740, 37806)
        c.raw, c.damage = 500, 300
        self.assertFalse(extra.hit(b, c, 1019, (300, 2)))
        c.target.acted = True
        c.damage += 1
        self.assertTrue(extra.hit(b, c, 1019, (300, 2)))
        for expected in (0, 1, 1, 0):
            self.assertEqual(c.target.value('封属'), expected)
            advance(b)


class EarlyPriority(unittest.TestCase):
    def test_1078_only_status_skills_get_two_turns_after_both_attempts_fail(self):
        for protected in (0, 1, 2):
            b, c = fixture(3847, 33207)
            u, v = c.user, c.target
            v.charges['免异常'] = protected
            rec = (b, u, v, c.id, 1078, (2, 2, 1))
            self.assertFalse(extra.start(*rec))
            with patch.object(b.rng, 'sample', return_value=['烧伤', '冻伤']) as draw:
                self.assertTrue(extra.hit(b, c, 1078, (2, 2, 1)))
                draw.assert_called_once()
            self.assertEqual(u.attempts, [('烧伤', 1), ('冻伤', 1)])
            self.assertFalse(extra.start(*rec))
            base = {sid: b.priority(0, sid) for sid in u.skills}
            for i in range(3):
                advance(b)
                active = protected == 2 and i < 2
                self.assertIs(extra.start(*rec), active)
                self.assertFalse(extra.start(*rec))
                before = b.snapshot(), b.rng.getstate()
                for sid, move in u.skills.items():
                    self.assertEqual(b.priority(0, sid), base[sid] + int(active and not move.attack))
                self.assertEqual((b.snapshot(), b.rng.getstate()), before)

    def test_1078_purge_and_leave_retract_only_the_status_modifier(self):
        for action in ('purge', 'switch'):
            b, c = fixture(3847, 33207)
            u, v = c.user, c.target
            b.party[1]['星执者'] = 500
            self.assertTrue(extra.hit(b, c, 1078, (2, 2, 1)))
            self.assertIn('星赐', v.status)
            advance(b)
            u.temp.update(先制=2, 攻击先制=3)
            self.assertTrue(extra.start(b, u, v, c.id, 1078, (2, 2, 1)))
            self.assertEqual((u.temp['先制'], u.temp['攻击先制']), (3, 2))
            if action == 'purge':
                self.assertTrue(b.purge(u))
            else:
                b.switch(0, 1)
                b.switch(0, 0)
            self.assertEqual((u.temp['先制'], u.temp['攻击先制']), (2, 3))
            advance(b)
            self.assertFalse(extra.start(b, u, v, c.id, 1078, (2, 2, 1)))

    def test_926_keeps_843_independent_and_expires_after_two_turns(self):
        b, c = fixture(4971, 29529)
        u = c.user
        rec = (b, u, c.target, c.id, 926, (2, 1))
        self.assertFalse(extra.start(*rec))
        self.assertFalse(extra.hit(b, c, 926, (2, 1)))
        u.stages['spa'] = -2
        self.assertTrue(extra.hit(b, c, 926, (2, 1)))
        self.assertEqual(u.stages['spa'], 2)
        u.give('先制', 2, 2, later=True)  # slot 5, EID 843
        self.assertFalse(extra.start(*rec))
        base = b.priority(0, c.id)
        for _ in range(2):
            advance(b)
            self.assertTrue(extra.start(*rec))
            self.assertFalse(extra.start(*rec))
            self.assertEqual(b.priority(0, c.id), base+3)
        advance(b)
        self.assertFalse(extra.start(*rec))
        self.assertEqual(b.priority(0, c.id), base)

    def test_926_responds_only_to_its_own_removal(self):
        b, c = fixture(4971, 29529)
        u = c.user
        rec = (b, u, c.target, c.id, 926, (2, 1))
        u.stages['atk'] = -1
        extra.hit(b, c, 926, (2, 1))
        advance(b)
        u.temp['先制'] = 4
        self.assertTrue(extra.start(*rec))
        self.assertFalse(extra.purged(*rec, {'免异常': 1}))
        self.assertEqual(u.temp['先制'], 5)
        removed = {key: u.value(key) for key in u.effects}
        u.effects.clear()
        self.assertTrue(extra.purged(*rec, removed))
        self.assertEqual(u.temp['先制'], 4)
        advance(b)
        self.assertFalse(extra.start(*rec))

    def test_994_waits_for_next_actual_move_including_misses_and_invalidations(self):
        for move, outcome in ((29412, 'missed'), (38473, 'invalid')):
            b, c = fixture(4004, 38471)
            u, v = c.user, c.target
            rec = (b, u, v, c.id, 994, (1, 3))
            self.assertFalse(extra.start(*rec))
            self.assertFalse(extra.hit(b, c, 994, (1, 3)))
            v.stages['spe'] = 1
            self.assertTrue(extra.hit(b, c, 994, (1, 3)))
            self.assertFalse(extra.used(*rec, c))
            b.purge(u)
            base = b.priority(0, move)
            for _ in range(2):  # no actual move on the first turn
                advance(b)
                self.assertTrue(extra.start(*rec))
                self.assertEqual(b.priority(0, move), base+3)
            self.assertFalse(extra.used(*rec, Cast(v, u, v.skills[10008], True)))
            cast = Cast(u, v, u.skills[move], False)
            setattr(cast, outcome, True)
            self.assertTrue(extra.used(*rec, cast))
            self.assertFalse(extra.used(*rec, cast))
            advance(b)
            self.assertFalse(extra.start(*rec))
            self.assertEqual(b.priority(0, move), base)

    def test_994_successive_applications_refresh_and_switch_clears(self):
        b, c = fixture(4004, 38471)
        u, v = c.user, c.target
        rec = (b, u, v, c.id, 994, (1, 3))
        for _ in range(2):
            cast = Cast(u, v, c.move, True)
            v.stages['spa'] = 1
            self.assertTrue(extra.hit(b, cast, 994, (1, 3)))
            extra.used(*rec, cast)
            advance(b)
            self.assertTrue(extra.start(*rec))
            self.assertEqual(u.temp['先制'], 3)
        self.assertTrue(extra.leave(*rec, '主动'))
        self.assertEqual(u.temp['先制'], 0)
        b.switch(0, 1)
        b.switch(0, 0)
        advance(b)
        self.assertFalse(extra.start(*rec))
