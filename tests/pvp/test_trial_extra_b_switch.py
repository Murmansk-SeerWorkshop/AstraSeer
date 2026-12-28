"""1911 through the actual move, exit and entry hooks of both teams."""
import unittest

from pvp import Battle, trial_effects
from pvp.catalog import loadout
from pvp.session import Match
from tools.exercise_roster import _replay


def owner(uid, sid):
    moves = [m.id for m in loadout(uid, experimental=True)]
    moves[0] = sid
    return dict(uid=uid, moves=moves, panel={'hp': 4000})


def game(version=5):
    return Battle([owner(4800, 38102), 4422], [dict(uid=3056, panel={'hp': 5000})],
                  seed=17, audit=True, rules_version=version, experimental=True)


class SwitchCover(unittest.TestCase):
    def test_both_slots_both_sides_and_second_switch_without_rearming(self):
        for uid, sid, slot, amount in ((4706, 28881, 0, 240), (4800, 38102, 1, 350)):
            with self.subTest(sid=sid):
                self.assertTrue(trial_effects.covered(sid, rules_version=5)[slot])
                m = Match([owner(uid, sid), 4422], [owner(uid, sid), 3056],
                          seed=17, experimental=True, rules_version=5)
                b = m.battle
                m.play(sid, sid)
                self.assertTrue(all(not b.front(i).cover for i in range(2)))
                m.play('switch:1', 'switch:1')
                self.assertEqual([b.front(i).cover for i in range(2)], [amount, amount])
                grants = [x for x in m.steps[-1]['trace']['rules'] if x.get('source_skill') == sid
                          and x.get('seerapi') == [dict(effect_id=1911, args=[amount])]]
                self.assertEqual(sorted(g['source']['side'] for g in grants), [0, 1])
                m.play('switch:0', 'switch:0')
                m.play('switch:1', 'switch:1')
                self.assertTrue(all(not b.front(i).cover for i in range(2)))
                self.assertTrue(_replay(m))

    def test_purge_does_not_erase_grant_and_recasting_does_not_double_it(self):
        b = game()
        u = b.front(0)
        u.give('必中', 1)
        for _ in range(2):
            b.execute(u, 38102, True)
        b.purge(u)
        b.party[0]['后继护罩'] = 23
        b.switch(0, 1)
        self.assertEqual(b.front(0).cover, 373)
        self.assertNotIn('后继护罩', b.party[0])

    def test_killed_sacrificed_or_forced_out_owners_do_not_pass_cover(self):
        for reason in ('驱逐', '阵亡', '献祭'):
            with self.subTest(reason=reason):
                b = game()
                u = b.front(0)
                u.give('必中', 1)
                b.execute(u, 38102, True)
                if reason == '驱逐':
                    self.assertTrue(b.expel(u))
                else:
                    if reason == '献祭':
                        u.sacrifice()
                    else:
                        u.hp = 0
                    b.resolve_ko()
                self.assertEqual(b.front(0).uid, 4422)
                self.assertEqual(b.front(0).cover, 0)
                self.assertNotIn('后继护罩', b.party[0])

    def test_equip_alone_miss_invalidation_and_hit_suppression_do_not_arm(self):
        for mode in ('equipped', 'miss', 'invalid', 'muted'):
            b = game()
            u, v = b.front(0), b.front(1)
            if mode != 'equipped':
                v.temp['闪避'] = int(mode == 'miss')
                if mode == 'invalid':
                    u.give('技能无效', 1)
                if mode == 'muted':
                    u.charges['首招附加失效'] = 1
                c = b.execute(u, 38102, True)
                self.assertEqual((c.missed, c.invalid, c.hit_muted),
                                 (mode == 'miss', mode == 'invalid', mode == 'muted'))
            b.switch(0, 1)
            self.assertFalse(b.front(0).cover)

    def test_old_rule_switches_remain_unchanged(self):
        for version in range(1, 5):
            b = game(version)
            b.front(0).give('必中', 1)
            b.execute(b.front(0), 38102, True)
            b.switch(0, 1)
            self.assertFalse(b.front(0).cover)
