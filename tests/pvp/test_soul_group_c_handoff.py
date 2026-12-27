"""Proposed engine boundary checks. get_hook alone does not run an event."""
from unittest import TestCase

from pvp import soul_group_c as group, trial_souls
from pvp.engine import Battle
from pvp.state import Cast
from pvp.trace import capture


def opening(mark, *, moves=None):
    owner = dict(uid=group.MARKS[mark][0], soul=mark, panel={'hp': 2000}, moves=moves)
    reserves = [dict(uid=2724, panel={'hp': 1200}), dict(uid=3311, panel={'hp': 1300})]
    b = Battle([owner, *reserves], [dict(uid=3507, panel={'hp': 2300}), 4377],
               experimental=True, rules_version=5, audit=True)
    return b, b.front(0), b.front(1)


def call(b, u, phase, *payload):
    hook = trial_souls.get_hook(b, u, phase)
    if hook:
        return hook(b, u, b.enemy(u), *payload)


def next_turn(b):
    b.turn += 1
    b.start()


class PendingBoundaries(TestCase):
    def test_burn_prevents_only_current_opponent_recovery_while_both_stay(self):
        b, u, v = opening(1829)
        v.status['烧伤'] = v.turn+2
        before = capture(b), b.snapshot(), b.rng.getstate()
        self.assertIs(call(b, u, 'blocks_heal'), True)
        self.assertIs(call(b, u, 'blocks_heal'), True)
        self.assertEqual((capture(b), b.snapshot(), b.rng.getstate()), before)
        self.assertFalse(group.blocks_heal(b, u, b.teams[1][1]))
        b.cleanse(v)
        self.assertIs(call(b, u, 'blocks_heal'), False)
        v.status['烧伤'] = v.turn+2
        b.rules_version = 4
        self.assertFalse(group.blocks_heal(b, u, v))
        b.rules_version = 5
        b.switch(0, 1)
        self.assertFalse(group.blocks_heal(b, u, v))

    def test_trace_limits_are_stay_relative_and_not_a_priority_bonus(self):
        for mark, turns in [(1716, 1), (1745, 2)]:
            b, u, v = opening(mark)
            before = capture(b), b.snapshot(), b.rng.getstate()
            for priority in (-3, 0, 3, 11):
                cap = call(b, u, 'priority_cap', priority)
                self.assertEqual(cap, 3)
                self.assertEqual(min(priority, cap), min(priority, 3))
            self.assertEqual((capture(b), b.snapshot(), b.rng.getstate()), before)
            for i in range(turns):
                self.assertEqual(call(b, u, 'priority_cap', 0), 3)
                next_turn(b)
            self.assertIsNone(call(b, u, 'priority_cap', 0))
            u.give('无视强化', 4)
            self.assertIsNone(call(b, u, 'priority_cap', 0))
            b.switch(0, 1)
            self.assertIsNone(call(b, u, 'priority_cap', 0))
            b.switch(0, 0)
            self.assertEqual(call(b, u, 'priority_cap', 0), 3)

    def test_seal_cap_uses_snapshot_and_preserves_zero_and_negative_priority(self):
        b, u, v = opening(1678)
        u.charges['永昌玺'] = 5
        self.assertIsNone(call(b, u, 'priority_cap', 3))
        next_turn(b)
        u.charges['永昌玺'] = 0
        for own in (-2, 0, 6):
            self.assertEqual(call(b, u, 'priority_cap', own), own)
        next_turn(b)
        self.assertIsNone(call(b, u, 'priority_cap', 3))

    def test_no_cost_and_zero_pp_permission_are_independent(self):
        b, u, v = opening(1638)
        for count in (6, 7, 6):
            u.memory['龙胆'] = count
            for mid in u.skills:
                self.assertEqual(call(b, u, 'skip_pp_cost', mid), count == 7)
                self.assertFalse(call(b, u, 'allow_zero_pp', mid))
        b, u, v = opening(1791, moves=[37004, 36998, 28534, 28535])
        for i, mid in enumerate(u.skills):
            u.pp[mid] = 0
            self.assertEqual(call(b, u, 'allow_zero_pp', mid), i == 1)
            self.assertFalse(call(b, u, 'skip_pp_cost', mid))
        self.assertFalse(call(b, u, 'allow_zero_pp', -1))

    def test_high_hp_on_use_ignores_accuracy_but_not_departure_or_bonus(self):
        for hp in (649, 650, 651):
            b, u, v = opening(1898)
            u.hp = hp
            b.trigger('after_turn', u)
            self.assertEqual(u.hp, hp+350)
            own = u.skills[28906]
            self.assertFalse(own.attack)
            call(b, u, 'skill_use', Cast(u, v, own, True))
            self.assertEqual(v.hp, 2300)
            next_turn(b)
            c = Cast(u, v, own, True, invalid=True)
            call(b, u, 'skill_use', c)
            call(b, u, 'skill_use', c)
            self.assertEqual(v.hp, 1950 if hp > 650 else 2300)
            call(b, u, 'skill_use', Cast(u, v, u.skills[37683], True, missed=True))
            self.assertEqual(v.hp, 1600 if hp > 650 else 2300)
            before = v.hp
            call(b, u, 'skill_use', Cast(u, v, own, True, bonus=True))
            stale = Cast(u, v, own, True)
            b.switch(1, 1)
            b.switch(1, 0)
            call(b, u, 'skill_use', stale)
            next_turn(b)
            call(b, u, 'skill_use', Cast(u, v, own, True))
            self.assertEqual(v.hp, before)

    def test_future_link_uses_selected_replacement_and_caps_pp_by_destination(self):
        for level in (0, 1, 2, 3):
            b, u, v = opening(1806)
            dest, other = b.teams[0][1:]
            untouched = other.info()
            dest.memory['未来链接'] = level
            u.hp = 1500
            dest.hp = 300
            for i, mid in enumerate(u.skills):
                u.pp[mid] = u.skills[mid].pp if i == 0 else i-1
            old = dest.pp.copy()
            call(b, u, 'switch_transfer', '主动', dest)
            expected = {target: min(u.pp[source], dest.skills[target].pp)
                        for source, target in zip(u.skills, dest.skills)}
            self.assertEqual(len(dest.pp), 4)
            self.assertEqual(dest.pp, expected if level else old)
            self.assertEqual(dest.maxhp, 2000 if level == 3 else 1200)
            self.assertEqual(dest.hp, (300, 300, 1200, 1500)[level])
            self.assertEqual(other.info(), untouched)
            self.assertEqual(dest.memory['未来链接'], level)
            b.switch(0, 1)
            self.assertIs(b.front(0), dest)
            self.assertEqual(dest.pp, expected if level else old)

    def test_forced_or_unrelated_switch_cannot_transfer_link(self):
        b, u, v = opening(1806)
        dest = b.teams[0][1]
        before = dest.info()
        for reason in ('阵亡', '驱逐', '献祭'):
            call(b, u, 'switch_transfer', reason, dest)
        call(b, u, 'switch_transfer', '主动', v)
        self.assertEqual(dest.info(), before)
        dest.hp = 0
        call(b, u, 'switch_transfer', '主动', dest)
        self.assertEqual(dest.hp, 0)
        self.assertEqual(dest.maxhp, 1200)

    def test_all_new_queries_remain_trial_only(self):
        for mark, phase, payload in (
                (1716, 'priority_cap', (1,)), (1638, 'skip_pp_cost', (36127,)),
                (1791, 'allow_zero_pp', (28534,)), (1678, 'blocks_status', ('臣服',))):
            b, u, v = opening(mark)
            if mark == 1638:
                u.memory['龙胆'] = 7
            self.assertTrue(call(b, u, phase, *payload))
            for obj, attr, value in ((u, 'soul_eid', -1), (u, 'hp', 0), (b, 'rules_version', 4),
                                     (u, 'trial_only', False), (b, 'experimental', False)):
                previous = getattr(obj, attr)
                setattr(obj, attr, value)
                self.assertIsNone(call(b, u, phase, *payload))
                self.assertFalse(getattr(group, phase)(b, u, v, *payload))
                setattr(obj, attr, previous)
