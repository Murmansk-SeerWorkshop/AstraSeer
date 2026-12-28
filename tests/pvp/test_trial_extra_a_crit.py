"""Personal crit grant contract and the independent 灼心之焰 rider."""
import unittest
from unittest.mock import patch

from pvp import Battle, trial_effects, trial_extra_a as extra
from pvp.catalog import STAGES
from pvp.session import Match
from pvp.state import Cast
from tests.pvp.clause_fixture import clause_battle
from tests.pvp.test_trial_extra_a import fixture
from tests.pvp.test_trial_session import record


_ROWS = ((4853, 38209, 1204), (4219, 35072, 1690))
_FLAME = (35072, 1690, (1,))


def attack(u, v, mid=35071, *, personal=True, **kwargs):
    c = Cast(u, v, u.skills[mid], True, crit=True, **kwargs)
    c.personal_crit = personal
    return c


def used(b, c):
    return extra.used(b, b.front(0), b.front(1), *_FLAME, c)


@unittest.skipUnless(hasattr(Battle, 'grant_next_crit'), '需要个人下次攻击必暴接口')
class IntegratedCrit(unittest.TestCase):
    def test_replay_status_move_preserves_crit_and_repeated_fifth_rearms_it(self):
        foe = dict(uid=4732, moves=[10008, 28976, 28977, 37813, 37815], panel={'hp': 8000, 'spe': 500})
        for uid, moves, sequence in (
            (4853, [38209, 29215, 29216, 38172, 38173], (38209, 29215, 38172, 38172)),
            (4219, [35067, 27578, 27579, 35071, 35072], (35072, 35072, 35071, 35071)),
        ):
            for side in (0, 1):
                with self.subTest(side=side, uid=uid):
                    actor = dict(uid=uid, moves=moves, panel={'hp': 8000, 'spe': 20})
                    left, right = (foe, actor) if side else (actor, foe)
                    game = Match([left], [right], experimental=True, rules_version=5, seed=1)
                    u = game.battle.front(side)
                    levels, crits = [], []
                    for sid in sequence:
                        commands = (10008, sid) if side else (sid, 10008)
                        game.play(*commands)
                        trace = game.steps[-1]['trace']
                        self.assertTrue(all(n['residual'] == 0 for n in trace['net']))
                        levels.append(sum(u.stages.values()))
                        crits.extend(e['crit'] for e in trace['events']
                                     if e['kind'] == '攻击' and e['skill'] == sid)
                    self.assertEqual(crits[-2:], [True, False])
                    if uid == 4219:
                        self.assertEqual([n - levels[0] for n in levels], [0, 2, 4, 4])
                        self.assertTrue(crits[1])
                    replay = Match.replay(record(game), experimental=True)
                    self.assertEqual(game.battle.snapshot(), replay.battle.snapshot())
                    self.assertEqual(game.battle.rng.getstate(), replay.battle.rng.getstate())

    def test_invalid_missed_and_denied_attack_preserve_the_pending_charge(self):
        b, source = fixture(4219, 35072)
        u, v = source.user, source.target
        b.execute(u, 35072, True)
        u.charges['技能无效'] = 1
        self.assertTrue(b.execute(u, 35071, True).invalid)
        v.give('避特攻', 1)
        self.assertTrue(b.execute(u, 35067, True).missed)
        v.give('免暴', 1)
        self.assertTrue(b.execute(u, 35071, True).invalid)
        self.assertFalse(u.up)
        b.purge(v)
        c = b.execute(u, 35071, True)
        self.assertTrue(c.personal_crit and c.crit)
        self.assertEqual(u.up, 2)
        self.assertFalse(b.execute(u, 35071, True).personal_crit)

    def test_bonus_skips_the_grant_muted_hit_consumes_it_and_switch_discards_it(self):
        b, source = fixture(4219, 35072, bench=(3739,))
        u, v = source.user, source.target
        b.execute(u, source.id, True)
        bonus = Cast(u, v, source.move, True, power=source.move.power, bonus=True)
        with patch.object(b.rng, 'random', return_value=.99):
            b.strike(bonus)
        self.assertFalse(bonus.crit)
        u.charges['命中失效'] = 1
        c = b.execute(u, source.id, True)
        self.assertTrue(c.personal_crit and c.crit and c.hit_muted)
        self.assertEqual((u.up, b.priority(0, source.id)), (2, 0))
        self.assertFalse(b.execute(u, source.id, True).personal_crit)
        self.assertEqual(b.priority(0, source.id), 1)
        b.switch(0, 1)
        b.switch(0, 0)
        # Soul 1992 can independently grant a critical hit on re-entry.
        self.assertFalse(b.execute(u, 35071, True).personal_crit)


class PersonalCrit(unittest.TestCase):
    def test_only_effective_original_hits_can_grant(self):
        for uid, mid, eid in _ROWS:
            for version, flag in ([(n, '') for n in range(1, 5)]
                                  + [(5, f) for f in ('missed', 'invalid', 'hit_muted', 'bonus')]):
                with self.subTest(mid=mid, version=version, flag=flag):
                    b, c = fixture(uid, mid, version=version)
                    if flag:
                        setattr(c, flag, True)
                    before = b.snapshot(), b.rng.getstate()
                    with patch.object(b, 'grant_next_crit', create=True) as grant:
                        self.assertFalse(extra.hit(b, c, eid, (1,)))
                        grant.assert_not_called()
                    self.assertEqual((b.snapshot(), b.rng.getstate()), before)

    def test_one_grant_does_not_change_the_cast_or_a_bonus_strike(self):
        for uid, mid, eid in _ROWS:
            b, c = fixture(uid, mid)
            u, v = c.user, c.target
            with patch.object(b, 'grant_next_crit', create=True, return_value=True) as grant:
                self.assertTrue(extra.hit(b, c, eid, (1,)))
                grant.assert_called_once_with(u, 1)
            self.assertFalse(c.crit or u.value('必暴') or b.party[0])
            self.assertEqual(b.priority(0, mid), int(eid == 1690))
            bonus = Cast(u, v, c.move, True, power=c.move.power, bonus=True)
            with patch.object(b.rng, 'random', return_value=.99):
                b.strike(bonus)
            self.assertFalse(bonus.crit)
            self.assertFalse(used(b, bonus))
            self.assertEqual(b.priority(0, mid), int(eid == 1690))


class Flame(unittest.TestCase):
    def setUp(self):
        self.b, self.c = fixture(4219, 35072, bench=(3739,))
        self.u, self.v = self.c.user, self.c.target
        self.grant = self.enterContext(patch.object(self.b, 'grant_next_crit', create=True,
                                                   return_value=True))

    def arm(self):
        self.assertTrue(extra.hit(self.b, self.c, 1690, (1,)))
        self.assertFalse(used(self.b, self.c))

    def test_equipping_or_failing_the_grant_cannot_activate(self):
        b, u, v = self.b, self.u, self.v
        self.grant.return_value = False
        self.assertFalse(extra.hit(b, self.c, 1690, (1,)))
        self.assertFalse(extra.start(b, u, v, *_FLAME))
        self.assertFalse(used(b, attack(u, v)))
        self.assertEqual((u.up, b.priority(0, 35071)), (0, 0))

    def test_attack_priority_survives_turns_and_purge_but_not_departure(self):
        b, u, v = self.b, self.u, self.v
        u.temp['攻击先制'] = 2
        self.arm()
        self.assertEqual([b.priority(0, mid) for mid in u.skills], [6, 1, 0, 3, 3])
        u.give('先制', 2)
        self.assertTrue(b.purge(u))
        for _ in range(2):
            u.turn = b.turn = b.turn + 1
            u.reset_turn()
            self.assertTrue(extra.start(b, u, v, *_FLAME))
            self.assertFalse(extra.start(b, u, v, *_FLAME))
            self.assertEqual((b.priority(0, 35067), b.priority(0, 27579)), (4, 0))
        b.switch(0, 1)
        b.switch(0, 0)
        self.assertEqual(u.temp['攻击先制'], 0)
        self.assertFalse(extra.start(b, u, v, *_FLAME))
        self.assertFalse(used(b, attack(u, v)))

    def test_invalid_uses_then_one_landed_multihit_with_zero_loss(self):
        b, u, v = self.b, self.u, self.v
        self.arm()
        stale = attack(u, v)
        stale.user_entry -= 1
        before = b.snapshot(), b.rng.getstate()
        for c in (attack(u, v, 27578), attack(u, v, missed=True), attack(u, v, invalid=True),
                  attack(u, v, bonus=True), attack(u, v, personal=False), stale):
            self.assertFalse(used(b, c))
        self.assertEqual((b.snapshot(), b.rng.getstate()), before)
        c = attack(u, v, 35067, hits=3, raw=450, damage=0)
        with patch.object(b.rng, 'sample', return_value=['def', 'acc']) as draw:
            self.assertTrue(used(b, c))
            self.assertFalse(used(b, c))
            draw.assert_called_once_with(STAGES, 2)
        self.assertEqual((u.stages['def'], u.stages['acc'], u.up, b.priority(0, 35067)),
                         (1, 1, 2, 3))

    def test_repeat_fifth_rearms_but_rewards_only_after_slot_three(self):
        b, u, v = self.b, self.u, self.v
        self.arm()
        c = attack(u, v, 35072)
        with patch.object(b.rng, 'randint', return_value=200) as drain:
            trial_effects.hit(b, c)
            drain.assert_called_once_with(200, 300)
        self.assertEqual((self.grant.call_count, u.up, b.priority(0, 35072)), (2, 0, 1))
        self.assertTrue(used(b, c))
        self.assertFalse(used(b, c))
        self.assertEqual((u.up, b.priority(0, 35072)), (2, 1))
        muted = attack(u, v, 35072, hit_muted=True, raw=300, damage=300)
        trial_effects.hit(b, muted)
        self.assertTrue(used(b, muted))
        self.assertEqual((self.grant.call_count, sum(u.stages.values()), b.priority(0, 35072)),
                         (2, 4, 0))

    def test_capped_boost_consumes_the_charge_and_preserves_other_priority(self):
        b, u, v = self.b, self.u, self.v
        u.stages.update(dict.fromkeys(STAGES, 6))
        u.charges['灼阳之焰'] = 1
        self.arm()
        self.assertEqual(b.priority(0, 35071), 2)
        self.assertTrue(used(b, attack(u, v)))
        self.assertEqual((b.priority(0, 35071), u.charges['灼阳之焰']), (1, 1))
        self.assertFalse(used(b, attack(u, v)))

    def test_soul_1438_timer_alone_is_never_a_skill_charge(self):
        b = clause_battle([dict(uid=4219, soul=1438)], [4732], experimental=True, rules_version=5)
        u, v = b.front(0), b.front(1)
        u.give('灼心之焰', 1, removable=False)
        self.assertFalse(extra.start(b, u, v, *_FLAME))
        self.assertFalse(used(b, attack(u, v)))
        with patch.object(b, 'grant_next_crit', create=True, return_value=True):
            self.assertTrue(extra.hit(b, Cast(u, v, u.skills[35072], True), 1690, (1,)))
        self.assertTrue(used(b, attack(u, v)))
        self.assertEqual((u.up, u.value('灼心之焰'), u.temp['灼心已选']), (2, 1, 0))
