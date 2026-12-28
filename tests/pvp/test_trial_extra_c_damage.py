"""Vetoes happen after the preliminary formula and before a hit can change it."""
import unittest

from pvp import trial_effects
from pvp.catalog import loadout
from pvp.session import Match
from tests.pvp.test_trial_extra_c import fixture
from tests.pvp.test_trial_session import record


def actor(uid, sid):
    moves = [s.id for s in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[0] = sid
    return dict(uid=uid, panel=dict(hp=6000, spe=700), moves=moves)


def guarded(uid, sid, version):
    user = actor(uid, sid)
    left = [user]
    right = [dict(uid=4766, panel=dict(hp=6000, spe=100))]
    setup, command, release = (), (sid, 37910), ()
    if sid == 13154:
        # Inflict frostbite first. A later stance returns the stored damage.
        user['moves'] = [13154, 10155, 20004, 37810, 37811]
        setup, command, release = (10155, 37909), (sid, 37909), (20004, 37910)
    elif sid == 14623:
        # A switch into 38522 inflicts frostbite on the incoming user.
        user['moves'] = [14623, 21507, 27020, 33893, 33894]
        left.insert(0, 2724)
        right.insert(0, dict(uid=4942, panel=dict(hp=6000, spe=100)))
        setup, command, release = ('switch:1', 38522), (sid, 'switch:1'), (21507, 37910)
    match = Match(left, right, seed=4 if sid in (13154, 37000) else 1,
                  rules_version=version, experimental=True)
    if setup:
        match.play(*setup)
    match.play(*command)
    battle = match.battle
    blocked, = [e for e in battle.ledger.report(battle)['events']
                if e['skill'] == sid and e['reason'] == '武道抵挡']
    if release:
        match.play(*release)
    returned, = [e for e in battle.ledger.report(battle)['events']
                 if e['skill'] == 37910 and e['kind'] == '固定']
    return match, blocked, returned


@unittest.skipUnless('before_damage' in trial_effects.EXTRA_EVENTS, '需要技能伤害前回调')
class FinalVeto(unittest.TestCase):
    def test_37910_returns_only_the_preliminary_damage_including_soul_bonus(self):
        for uid, sid in ((3986, 14623), (3886, 13154), (3986, 33891), (4586, 37000),
                         (3437, 30910), (3437, 30930), (4532, 36747)):
            for version in (4, 5):
                with self.subTest(sid=sid, version=version):
                    game, blocked, returned = guarded(uid, sid, version)
                    # Soul 1209 already increased damage before the veto.
                    scale = 1.6 if uid == 3437 and version == 5 else 1
                    self.assertEqual(blocked['formula']['multiplier'], scale)
                    self.assertEqual(blocked['raw'], int(blocked['formula']['base'] * scale))
                    self.assertEqual((blocked['loss'], returned['raw']), (0, blocked['raw']))
                    replay = Match.replay(record(game), experimental=True)
                    self.assertEqual(record(replay), record(game))
                    self.assertEqual(replay.battle.rng.getstate(), game.battle.rng.getstate())

    def test_crit_veto_spends_no_branch_roll_and_grants_no_complementary_hit(self):
        for uid, sid in ((4586, 37000), (3437, 30910), (3437, 30930), (4532, 36747)):
            with self.subTest(sid=sid):
                b, c = fixture(uid, sid)
                u, v = c.user, c.target
                u.give('必暴', 1)
                u.give('必中', 1)
                v.give('免暴', 1)
                result = b.execute(u, sid, True)
                self.assertTrue(result.invalid and result.blocked)
                self.assertEqual((result.floor, result.damage), (0, 0))
                self.assertFalse(hasattr(result, '_trial_c_hit_branch'))
                self.assertFalse(any(e['kind'] == '固定' and e['raw'] == 300
                                     for e in b.ledger.report(b)['events']))
                baseline, muted = fixture(uid, sid)
                muted.user.give('必暴', 1)
                muted.user.give('必中', 1)
                muted.user.charges['命中失效'] = 1
                muted.target.give('免暴', 1)
                self.assertTrue(baseline.execute(muted.user, sid, True).blocked)
                self.assertEqual(b.rng.getstate(), baseline.rng.getstate())
