"""Rule-5 trial callbacks with the real holders, panels and source arguments."""
from unittest import TestCase

from pvp import trial_extra_k_fields as fields
from pvp.catalog import STAGES
from pvp.state import Cast
from pvp.terms import references
from tests.pvp.test_trial_extra_k import cast


def _cast(uid, sid, *, bench=(), **kw):
    return cast(uid, sid, target=3724, allies=bench, **kw)


def _args(sid, eid):
    args, = (tuple(a) for e, a in references()['skills'][str(sid)] if e == eid)
    return args


def _hit(b, c, eid):
    return fields.hit(b, c, eid, _args(c.id, eid))


def _event(b, c, eid, event, *payload):
    return event(b, c.user, b.enemy(c.user), c.id, eid, _args(c.id, eid), *payload)


def _advance(b, n=1):
    # Advance the field clocks only. Exercise each callback explicitly.
    b.turn += n
    for team in b.teams:
        for unit in team:
            unit.turn = b.turn
            unit.reset_turn()


class SwitchEffects(TestCase):
    def test_only_after_success_and_only_on_a_voluntary_switch_inside_the_window(self):
        for uid, sid, eid, initial, follow, turns in (
                (4364, 35847, 1562, '麻痹', '束缚', 3),
                (4605, 37135, 1562, '束缚', '束缚', 2),
                (4644, 37357, 1600, '麻痹', '麻痹', 2)):
            for delay in (0, 1, turns, turns+1):
                with self.subTest(sid=sid, delay=delay):
                    b, c = _cast(uid, sid, foes=(4762,))
                    self.assertTrue(_hit(b, c, eid))
                    self.assertIn(initial, c.target.status)
                    _advance(b, delay)
                    b.switch(1, 1)
                    for phase in ('自动补位', '阵亡补位', '先手行动'):
                        b.phase = phase
                        self.assertFalse(_event(b, c, eid, fields.enemy_entry))
                    b.phase = '切换'
                    self.assertIs(_event(b, c, eid, fields.enemy_entry), 0 < delay <= turns)
                    self.assertEqual(follow in b.front(1).status, 0 < delay <= turns)
                    self.assertFalse(c.user.value('必暴'))

    def test_immunity_or_conversion_forbids_follow_up_and_only_1600_grants_crit(self):
        for uid, sid, eid in ((4364, 35847, 1562), (4644, 37357, 1600)):
            for convert in (True, False):
                b, c = _cast(uid, sid, foes=(4762,))
                if convert:
                    b.party[1]['星执'] = '麻痹'
                else:
                    c.target.give('免异常', 1)
                self.assertIs(_hit(b, c, eid), eid == 1600)
                self.assertEqual('星赐' in c.target.status, convert)
                self.assertFalse(c.user.value('必暴'))
                _advance(b)
                b.switch(1, 1)
                b.phase = '切换'
                self.assertFalse(_event(b, c, eid, fields.enemy_entry))
                self.assertEqual(c.user.value('必暴'), eid == 1600)
                _advance(b, 2)
                self.assertFalse(c.user.value('必暴'))

    def test_cleared_effects_and_equipment_alone_cannot_inflict(self):
        for activate in (False, True):
            b, c = _cast(4364, 35847, foes=(4762,))
            if activate:
                self.assertTrue(_hit(b, c, 1562))
                self.assertTrue(b.purge(c.user))
            _advance(b)
            b.switch(1, 1)
            b.phase = '切换'
            self.assertFalse(_event(b, c, 1562, fields.enemy_entry))


class DamageHistory(TestCase):
    def test_1800_counts_slots_and_flower_layers_then_spends_once_across_both_kinds(self):
        b, c = _cast(4364, 27949, bench=(4950, 4765, 4762, 4377))
        u, v = c.user, c.target
        u.hp = 700
        u.charges.update({'群芳加护': 2, '群辉加护': 1})
        _, pair, _, fallen, gone = b.teams[0]
        pair.hp = fallen.hp = gone.hp = 0
        fallen.out = gone.out = True
        gone.memory['消逝'] = 1
        def incoming(kind, amount):
            return _event(b, c, 1800, fields.incoming_damage, kind, amount, None)
        self.assertEqual(incoming('固定', 101), 101)
        self.assertTrue(_hit(b, c, 1800))
        self.assertEqual((u.hp, v.hp), (850, 1650))
        self.assertEqual(incoming('固定', 0), 0)
        self.assertEqual(fields.incoming_damage(
            b, u, v, 35846, 1800, _args(c.id, 1800), '固定', 101, None), 101)
        self.assertEqual(incoming('真实', 101), 101)
        self.assertEqual(incoming('攻击', 101), 101)
        self.assertEqual(incoming('百分比', 101), 60)
        self.assertEqual(incoming('固定', 100), 100)
        self.assertTrue(_hit(b, c, 1800))
        self.assertEqual(incoming('固定', 100), 60)
        self.assertEqual(incoming('百分比', 101), 101)

    def test_1800_no_teammates_or_departure_does_not_grant_a_reduction(self):
        for bench in ((), (4762,)):
            b, c = _cast(4364, 27949, bench=bench)
            self.assertIs(_hit(b, c, 1800), bool(bench))
            c.user.reset_field()
            self.assertEqual(_event(b, c, 1800, fields.incoming_damage, '固定', 200, None), 200)

    def test_1801_requires_a_record_of_the_preceding_turn_without_attack_damage(self):
        for sid in (35846, 37340):
            b, c = _cast(4364, sid)
            self.assertFalse(_hit(b, c, 1801))
            b.damage(c.target, c.user, 55, '固定')
            self.assertFalse(_event(b, c, 1801, fields.after_turn))
            _advance(b)
            b.damage(c.target, c.user, 42, '攻击')
            self.assertTrue(_hit(b, c, 1801))
            self.assertEqual(c.target.hp, 1200)
            _event(b, c, 1801, fields.after_turn)
            _advance(b)
            self.assertFalse(_hit(b, c, 1801))
            _advance(b)
            self.assertFalse(_hit(b, c, 1801))

    def test_1802_sums_direct_hits_and_applies_cap_to_only_next_eligible_attack(self):
        b, c = _cast(4364, 35846)
        u, v = c.user, c.target
        foe = Cast(v, u, next(m for m in v.skills.values() if m.attack), False)
        def incoming(kind, amount, cast=foe):
            return _event(b, c, 1802, fields.incoming_damage, kind, amount, cast)
        self.assertFalse(_hit(b, c, 1802))
        b.damage(v, u, 73, '攻击', cast=foe)
        b.damage(v, u, 27, '攻击', cast=foe)
        b.damage(v, u, 41, '固定')
        _event(b, c, 1802, fields.after_turn)
        _advance(b)
        self.assertEqual(incoming('攻击', 433), 433)
        self.assertTrue(_hit(b, c, 1802))
        self.assertEqual(incoming('攻击', 0), 0)
        self.assertEqual(incoming('攻击', 433, c), 433)
        self.assertEqual(incoming('百分比', 402, None), 402)
        v.give('穿限', 1)
        self.assertEqual(incoming('攻击', 433), 433)
        _advance(b)
        self.assertEqual(incoming('攻击', 433), 100)
        self.assertEqual(incoming('攻击', 433), 433)


class FieldAndParty(TestCase):
    def test_1813_both_field_transitions_are_delayed_and_reset_the_five_turn_clock(self):
        b, c = _cast(4377, 35916, damage=125)
        u, v = c.user, c.target
        u.give('灵籁泳馆', 5, removable=False)
        u.give('必中', 5, removable=False)
        u.hp = 400
        self.assertTrue(_hit(b, c, 1813))
        self.assertEqual((u.shield, u.cover, u.hp, v.hp), (260, 130, 530, 1670))
        self.assertFalse(_event(b, c, 1813, fields.start))
        self.assertTrue(u.value('必中'))
        _advance(b)
        self.assertTrue(_event(b, c, 1813, fields.start))
        self.assertFalse(_event(b, c, 1813, fields.start))
        self.assertEqual((u.value('灵籁泳馆'), u.value('必中'), u.value('星璨舞台')), (0, 0, 1))
        self.assertTrue(_hit(b, c, 1813))
        self.assertEqual((u.shield, u.cover, u.hp, v.hp), (390, 390, 692, 1670))
        _advance(b)
        self.assertTrue(_event(b, c, 1813, fields.start))
        self.assertEqual((u.value('灵籁泳馆'), u.value('必中'), u.value('星璨舞台')), (1, 1, 0))
        self.assertFalse(b.purge(u))
        _advance(b, 4)
        self.assertEqual(u.value('必中'), 1)
        _advance(b)
        self.assertFalse(u.value('必中') or u.value('灵籁泳馆'))

    def test_1813_does_not_clear_unrelated_sure_hit_or_survive_departure(self):
        for leave in (False, True):
            b, c = _cast(4377, 35916)
            u = c.user
            u.give('灵籁泳馆', 5, removable=False)
            u.give('必中', 7, removable=False)
            self.assertTrue(_hit(b, c, 1813))
            if leave:
                u.reset_field()
            _advance(b)
            self.assertIs(_event(b, c, 1813, fields.start), not leave)
            self.assertEqual(u.value('必中'), int(not leave))

    def test_2056_uses_final_verdict_and_the_combined_layer_limit(self):
        for previous, gained in ((0, 8), (41, 1), (42, 0)):
            b, c = _cast(3724, 36745)
            u = c.user
            u.hp = 400
            u.memory['堕龙残怨'], u.memory['黯龙余恨'] = 8, previous
            args = _args(c.id, 2056)
            self.assertFalse(fields.verdict(b, c, 2056, args, False))
            self.assertFalse(fields.verdict(b, c, 2056, args, True))
            self.assertEqual((u.hp, u.memory['黯龙余恨']), (400, previous))
            c.target.hp = 0
            self.assertTrue(fields.verdict(b, c, 2056, args, True))
            self.assertEqual((u.hp, u.memory['黯龙余恨']), (1200, previous+gained))
            self.assertEqual(u.memory['堕龙残怨'], 8)

    def test_2235_doubles_once_and_2290_counts_each_lit_star(self):
        for uid, sid, eid, key, results in (
                (4706, 28885, 2235, '命运晨星', (1, 2, 2)),
                (4765, 29044, 2290, '雷辰', (0, 1, 4))):
            for n, gain in zip((0, 1, 4), results):
                b, c = _cast(uid, sid)
                c.user.memory[key] = n
                self.assertIs(_hit(b, c, eid), bool(gain))
                self.assertEqual(c.user.stages, dict.fromkeys(STAGES, gain))
                b.clear_stages(c.user)
                c.user.give('禁止强化', 1)
                self.assertFalse(_hit(b, c, eid))

    def test_2289_zero_base_power_uses_either_live_slots_or_lit_stars(self):
        for lit in (0, 1, 4):
            for minimum in (0, 500):
                b, c = _cast(4765, 37908, bench=(4950, 4762, 4377), floor=minimum)
                c.user.memory['雷辰'] = lit
                _, pair, dead, gone = b.teams[0]
                pair.hp = dead.hp = 0
                gone.memory['消逝'] = 1
                changed = fields.prepare(b, c, 2289, _args(c.id, 2289))
                self.assertIs(changed, bool(lit) or minimum < 200)
                self.assertEqual((c.power, c.floor), (160*lit, minimum if lit else max(minimum, 200)))

    def test_2296_selects_lowest_living_cap_and_uses_gain_before_healing_reductions(self):
        for gap in (0, 3, 75):
            panel = {'hp': 1200-gap, 'atk': 2, 'def': 91, 'spa': 53, 'spd': 30, 'spe': 112}
            b, c = _cast(4762, 37913, foes=(4377, 4364, dict(uid=4765, panel=panel)))
            front, dead, gone, target = b.teams[1]
            dead.hp = 0
            gone.memory['消逝'] = 1
            target.hp = 700
            target.give('禁疗', 1)
            self.assertIs(_hit(b, c, 2296), bool(gap))
            self.assertEqual((target.maxhp, target.hp, front.maxhp), (1200, 700, 1800))
            for key in STAGES[:5]:
                self.assertEqual(target.base[key], max(1, panel[key]-min(gap, 50)))

    def test_2296_tie_follows_team_order_and_never_decreases_maximum_hp(self):
        b, c = _cast(4762, 37913, foes=(dict(uid=4377, panel={'hp': 1000}),))
        v = c.target
        b.limit_hp(v, 1000)
        v.hp = 760
        self.assertTrue(_hit(b, c, 2296))
        self.assertEqual((v.maxhp, v.hp, b.teams[1][1].maxhp), (1200, 960, 1000))
        c.user.limit_hp(800)
        self.assertFalse(_hit(b, c, 2296))
