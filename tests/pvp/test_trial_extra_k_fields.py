"""Rule-5 trial callbacks with the real holders, panels and source arguments."""
from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from pvp import Battle, registry, trial_effects, trial_extra_k, trial_extra_k_fields as fields
from pvp.catalog import STAGES
from pvp.state import CURRENT_RULES, Cast
from pvp.terms import references
from tests.pvp.test_trial_extra_k import cast, equipped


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
    def test_real_switches_notify_once_only_after_a_successful_eligible_hit(self):
        for uid, sid, eid, follow in ((4364, 35847, 1562, '束缚'),
                                      (4605, 37135, 1562, '束缚'),
                                      (4644, 37357, 1600, '麻痹')):
            for case in ('normal', 'inactive', 'suppressed', 'double', 'expelled'):
                with self.subTest(sid=sid, case=case):
                    b = Battle([dict(uid=uid, panel={'hp': 5100, 'spe': 903}), 4765],
                               [dict(uid=3724, panel={'hp': 5800}), 4762], seed=27,
                               experimental=True, rules_version=5, audit=True)
                    u = b.front(0)
                    u.give('必中', 1)  # 35847 has zero accuracy in the snapshot.
                    attr = next(mid for mid, m in u.skills.items() if not m.attack)
                    if case == 'suppressed':
                        u.charges['命中失效'] = 1
                    b.step(attr if case == 'inactive' else sid, 28380)
                    if case == 'expelled':
                        self.assertTrue(b.expel(b.front(1)))
                        self.assertNotIn(follow, b.front(1).status)
                        continue
                    b.step('switch:1' if case == 'double' else attr, 'switch:1')
                    triggers = [r for r in b.ledger.report(b)['rules']
                                if r.get('source_skill') == sid and r['phase'] == '切换']
                    self.assertEqual(len(triggers), int(case == 'normal'))
                    if triggers:
                        self.assertEqual(triggers[0]['seerapi'][0]['effect_id'], eid)
                        self.assertTrue(any('进入'+follow in message for message in b.log))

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
    def test_1800_conflicting_flower_and_light_marks_disable_the_entire_clause(self):
        # 27949 and its analyzed text refer to 群芳. The formatted version
        # refers to 群辉. Glossaries 498/499 make those distinct marks.
        args = _args(27949, 1800)
        self.assertEqual(args, (10, 10, 50, 50))
        self.assertIsNone(trial_extra_k.compile_clause(27949, 1800, args))
        self.assertFalse(trial_effects.covered(27949, rules_version=5)[2])
        # Soul 1588 avoids 2080's own use-time fixed damage.
        b = Battle([dict(uid=4364, soul=1588), 4765, 4377], [3724],
                   experimental=True, rules_version=5, audit=True)
        u, v = b.front(0), b.front(1)
        b.teams[0][2].hp = 0
        b.teams[0][2].out = True
        u.charges['群芳加护'] = 2
        u.hp -= 100
        before = u.hp, v.hp
        self.assertFalse(b.execute(u, 27949, True).invalid)
        self.assertEqual((u.hp, v.hp), before)
        self.assertEqual(b.damage(v, u, 100, '固定'), 100)
        self.assertEqual(b.damage(v, u, 100, '百分比'), 100)

    def test_1802_one_cap_for_all_segments_of_one_attack_and_no_later_charge(self):
        b = Battle([dict(uid=4364, panel={'hp': 12000, 'spe': 1000})],
                   [dict(uid=4422, panel={'hp': 16000})], experimental=True,
                   rules_version=5, audit=True, seed=5)
        u = b.front(0)
        def packets():
            report = b.ledger.report(b)
            self.assertFalse(any(row['residual'] for row in report['net']))
            return [e['loss'] for e in report['events']
                    if e['kind'] == '攻击' and e['target']['uid'] == u.uid]
        u.give('承伤上限', 1, 2)
        b.step(27949, 36147)
        self.assertEqual(packets(), [2]*14)
        u.give('必先', 1)
        u.charges['抵减'] = 999  # Zero first segment does not spend the cap.
        b.step(35846, 36147)
        losses = packets()
        self.assertEqual((len(losses), losses[0], sum(losses)), (14, 0, 28))
        self.assertGreater(losses[1], 0)
        self.assertFalse(u.charges['繁星限伤次数'])
        b.step(27949, 36147)
        self.assertGreater(sum(packets()), 28)

    def test_1802_repeating_the_same_move_in_one_turn_does_not_reuse_the_cap(self):
        b = Battle([dict(uid=4364, panel={'hp': 8000})], [4422],
                   experimental=True, rules_version=5, seed=5)
        u, v = b.front(0), b.front(1)
        b.damage(v, u, 20, '攻击')
        b.end_phase()
        b._finish_turn()
        self.assertFalse(b.execute(u, 35846, True).invalid)
        self.assertEqual(b.execute(v, 36147, False).damage, 20)
        self.assertGreater(b.execute(v, 36147, False).damage, 20)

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
        attribute = next(m for m in v.skills.values() if not m.attack)
        for invalid in (replace(foe, missed=True), replace(foe, invalid=True), replace(foe, bonus=True),
                        replace(foe, move=replace(attribute, attack=True))):
            self.assertEqual(incoming('攻击', 433, invalid), 433)
        self.assertEqual(incoming('百分比', 402, None), 402)
        self.assertEqual(incoming('真实', 499), 499)
        v.give('穿限', 1)
        self.assertEqual(incoming('攻击', 433), 433)
        _advance(b)
        self.assertEqual(incoming('攻击', 433), 100)
        self.assertEqual(incoming('攻击', 433), 433)

    @patch('pvp.engine.CURRENT_RULES', max(CURRENT_RULES, 14))
    def test_1802_keeps_its_charge_when_first_move_or_three_souls_pierce(self):
        for version in (13, 14):
            for uid, mid, layers, first in (
                (3886, 37811, 2, True), (3886, 37811, 3, True),
                (4974, 30666, 0, False), (4974, 30666, 0, True),
                (4125, 30749, 0, True), (2987, 19103, 0, True),
            ):
                with self.subTest(version=version, mid=mid, first=first, layers=layers):
                    b = Battle([equipped(4364, 35846, hp=2000)], [equipped(uid, mid, hp=3000)],
                               experimental=True, rules_version=version)
                    u, v = b.front(0), b.front(1)
                    ordinary = next(m for m in v.skills.values() if m.attack and m.id != mid)
                    b.damage(v, u, 400, '攻击', cast=Cast(v, u, ordinary, True))
                    grant = Cast(u, v, u.skills[35846], True)
                    _event(b, grant, 1802, fields.after_turn)
                    _advance(b)
                    self.assertTrue(_hit(b, grant, 1802))
                    if layers:
                        v.memory['寂杀之魄'] = layers
                    c = Cast(v, u, v.skills[mid], first)
                    registry.prepare(b, c)
                    first_pierce = mid in (30666, 30749) and first
                    bypass = mid == 19103 or (version == 14 and (layers == 3 or first_pierce))
                    self.assertEqual(registry.incoming_damage(b, u, '攻击', 900, c), 900 if bypass else 400)
                    self.assertEqual(u.charges['繁星限伤次数'], int(bypass))
                    plain = Cast(v, u, ordinary, True)
                    self.assertEqual(registry.incoming_damage(b, u, '攻击', 900, plain), 400 if bypass else 900)
                    self.assertFalse(u.charges['繁星限伤次数'])


class FieldAndParty(TestCase):
    def test_1813_live_field_clocks_muted_hits_and_versions_1_through_5(self):
        for rules in range(1, 6):
            with self.subTest(rules=rules):
                b = Battle([dict(uid=4377, panel={'hp': 12000})],
                           [dict(uid=4600, panel={'hp': 12000})], experimental=True,
                           rules_version=rules, audit=True)
                u, v = b.front(0), b.front(1)
                v.give('技能无效', 9, removable=False)
                u.charges['命中失效'] = 1
                b.step(35916, 37090)
                self.assertEqual((u.shield, u.cover, u.value('星璨舞台')), (0, 0, 0))
                self.assertEqual(u.value('灵籁泳馆'), int(rules == 5))
                b.step(35916, 37090)
                if rules < 5:
                    self.assertEqual((u.shield, u.cover, u.value('星璨舞台')), (0, 0, 0))
                    continue
                self.assertEqual((u.shield, u.cover), (260, 130))
                self.assertEqual((u.value('灵籁泳馆'), u.value('必中'), u.value('星璨舞台')), (0, 0, 1))
                self.assertEqual(u.effects['星璨舞台'].stop, b.turn+5)
                b.step(35916, 37090)
                self.assertEqual((u.shield, u.cover), (390, 390))
                self.assertEqual(u.effects['灵籁泳馆'], u.effects['必中'])
                self.assertFalse(u.value('星璨舞台'))
                u.give('技能无效', 5)
                for _ in range(5):
                    self.assertTrue(u.value('必中') and u.value('灵籁泳馆'))
                    b.step(35916, 37090)
                self.assertFalse(u.value('必中') or u.value('灵籁泳馆') or u.value('星璨舞台'))

    def test_1813_leaving_before_start_discards_the_pending_field(self):
        b = Battle([4377, 4762], [dict(uid=4600, panel={'hp': 6000})],
                   experimental=True, rules_version=5)
        u = b.front(0)
        b.execute(u, 35916, True)
        self.assertIn('次元之琴·星璨舞台', u.effects)
        self.assertTrue(b.expel(u))
        self.assertFalse(u.effects)
        b._finish_turn()
        self.assertFalse(b.front(0).value('星璨舞台'))
        b.step('switch:0', 37090)
        self.assertIs(b.front(0), u)
        # Re-entering on turn 2 creates the soul's own 5-turn stage.
        self.assertEqual((u.effects['星璨舞台'].start, u.effects['星璨舞台'].stop), (2, 7))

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
