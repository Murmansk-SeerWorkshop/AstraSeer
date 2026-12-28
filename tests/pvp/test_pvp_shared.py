"""Shared rule checks, including every selectable move (even non-default alternatives)."""
import unittest
from unittest.mock import patch
from pvp import Battle, trial_effects
from pvp.snapshot import fork
from pvp.catalog import data, DEFAULT, skill
from pvp.session import describe, summary
from pvp.state import Cast


def equipped(uid, sid):
    item = skill(uid, sid)
    regular = [m for m in DEFAULT[uid][:4] if m != sid]
    moves = regular+[sid] if item.fifth else [sid]+regular[:3]
    return dict(uid=uid, moves=moves, panel={'hp': 5000})


def fight(uid, sid):
    b = Battle([equipped(uid, sid)], [{'uid': 3432, 'soul': 748, 'panel': {'hp': 9000}}], seed=9)
    return b, b.front(0), b.front(1)


class TemporaryStages(unittest.TestCase):
    @staticmethod
    def strike(b, *, crit=False):
        u, v = b.front(0), b.front(1)
        c = Cast(u, v, u.skills[38451], True, crit=crit, checked_crit=True, power=150)
        with patch.object(trial_effects, 'has', side_effect=lambda sid, eid, **kw: eid in (1874, 1767)):
            b.strike(c)
        # 2117 can modify HP on entry, before the tested attack.
        return next(e['formula'] for e in b.ledger.report(b)['events'] if e['kind'] == '攻击')

    def test_stage_projection_preserves_the_defenders_stat_substitution(self):
        # 卫岳 uses the lower of its attacks. 300 at +2 becomes 150 for
        # this calculation, independent of the unequipped defense panel.
        b = Battle([4921], [dict(uid=4510, panel={'atk': 300, 'spa': 400, 'def': 999})],
                   experimental=True, audit=True)
        v = b.front(1)
        v.stages['atk'] = 2
        self.assertEqual(v.stat('def'), 400)
        self.assertEqual(self.strike(b)['defense'], 150)
        self.assertEqual((v.stat('def'), v.stages['atk']), (400, 2))

    def test_conversion_precedes_ignore_boost_and_does_not_add_a_stage_clear(self):
        # As with standard 38393, only the ordinary crit path actually
        # clears a defense boost. 1767 itself is confined to the formula.
        for crit in (False, True):
            b = Battle([4921], [dict(uid=2724, panel={'def': 401, 'hp': 5000})],
                       experimental=True, audit=True)
            u, v = b.front(0), b.front(1)
            v.stages['def'] = 2
            if not crit:
                u.give('无视强化', 1)
            self.assertEqual(self.strike(b, crit=crit)['defense'], 200)
            self.assertEqual(v.stages['def'], 0 if crit else 2)


class IgnoreDefenseBoost(unittest.TestCase):
    # Supply only 195. The registry must still verify the move and rule version.
    def setUp(self):
        self.enterContext(patch.object(trial_effects, 'has', side_effect=lambda sid, eid, **kw: eid == 195))
        # A forced critical via 2176 would clear stages through another rule.
        self.enterContext(patch('pvp.trial_souls.enter'))

    @staticmethod
    def pair(uid, version=5):
        moves = {4942: [13178, 38522, 29444, 29445], 3994: [33950, 38676, 29539, 27048]}
        b = Battle([dict(uid=uid, moves=moves.get(uid))],
                   [dict(uid=2724, panel={'hp': 10000, 'def': 401, 'spd': 451})],
                   experimental=True, audit=True, seed=7, rules_version=version)
        return b, b.front(0), b.front(1)

    def test_195_is_inherent_and_preserves_zero_and_negative_stages(self):
        for uid, mid, base in [(4942, 13178, 451), (3994, 33950, 401), (4749, 37883, 401)]:
            for stage in (2, 0, -2):
                with self.subTest(mid=mid, stage=stage):
                    b, u, v = self.pair(uid)
                    v.stages.update({'def': stage, 'spd': stage, 'spe': 1})
                    before = v.stages.copy()
                    u.charges['命中失效'] = 1
                    c = b.execute(u, mid, True)
                    self.assertTrue(c.hit_muted and not c.crit)
                    formula = b.ledger.report(b)['events'][0]['formula']
                    self.assertEqual(formula['defense'], base//2 if stage < 0 else base)
                    self.assertEqual(v.stages, before)

    def test_195_never_leaks_to_old_rules_or_a_different_move(self):
        for version in range(1, 6):
            with self.subTest(version=version):
                b, u, v = self.pair(3994, version)
                v.stages['def'] = 2
                u.charges['命中失效'] = 2
                b.execute(u, 33950, True)
                b.execute(u, 38676, True)  # 494 has a different scope.
                defenses = [e['formula']['defense'] for e in b.ledger.report(b)['events']
                            if e['kind'] == '攻击']
                self.assertEqual(defenses, [401 if version == 5 else 802, 802])

    def test_195_does_not_disable_ordinary_critical_hit_reset(self):
        b, u, v = self.pair(4942)
        v.stages.update({'def': 2, 'spd': 3, 'spe': 1})
        u.give('必暴', 1)
        self.assertTrue(b.execute(u, 13178, True).crit)
        self.assertEqual(b.ledger.report(b)['events'][0]['formula']['defense'], 451)
        self.assertEqual((v.stages['def'], v.stages['spd'], v.stages['spe']), (2, 0, 1))


class ElementOverride(unittest.TestCase):
    """2255 changes the current unit, never its move table or the roster."""

    def test_current_element_controls_effectiveness_and_stab_until_departure(self):
        b = Battle([3586], [dict(uid=2724, panel={'hp': 10000}), 3022],
                   experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        original = b.snapshot()
        self.assertTrue(b.override_element(v, '龙'))
        self.assertFalse(b.override_element(v, '龙'))
        self.assertEqual((v.element, v.skills[12011].element), ('龙', '暗影'))
        self.assertEqual(original['teams'][1][0]['element'], '暗影')
        self.assertEqual(data(experimental=True)[2724]['element'], '暗影')
        v.give('先制', 2)
        b.purge(v)
        child = fork(b, 1)
        self.assertTrue(child.expel(child.front(1)))
        self.assertEqual((child.teams[1][0].element, v.element), ('暗影', '龙'))
        for src, dst, mid in ((u, v, 31894), (v, u, 12011)):
            b.strike(Cast(src, dst, src.skills[mid], True, checked_crit=True, power=50))
        self.assertTrue(b.expel(v))
        b.switch(1, 0)
        self.assertEqual(v.element, '暗影')
        for src, dst, mid in ((u, v, 31894), (v, u, 12011)):
            b.strike(Cast(src, dst, src.skills[mid], True, checked_crit=True, power=50))
        hits = [e['formula'] for e in b.ledger.report(b)['events'] if e['kind'] == '攻击']
        self.assertEqual([hits[i]['factor'] for i in (0, 2)], [4, .75])
        self.assertEqual([hits[i]['stab'] for i in (1, 3)], [False, True])

    def test_an_independent_soul_transformation_supersedes_a_temporary_element(self):
        b = Battle([4712], [3311, 2724], experimental=True)
        u, v = b.front(0), b.front(1)
        self.assertTrue(b.override_element(v, '龙'))
        b.ko(u, v)
        self.assertEqual(v.element, '神灵')
        self.assertTrue(b.expel(v))
        self.assertEqual(v.element, '神灵')

    def test_repeated_overrides_restore_the_dual_element_even_after_reserve_takeover(self):
        b = Battle([4712], [4950, 2724], experimental=True)
        u, v = b.front(0), b.front(1)
        self.assertTrue(b.override_element(v, '火'))
        self.assertTrue(b.override_element(v, '龙'))
        b.ko(u, v)
        b.resolve_ko()
        self.assertEqual((v.lead, v.element), ('御', '龙'))
        b.switch(1, 1)
        self.assertEqual(v.element, '次元战斗')

    def test_override_rejects_old_rules_invalid_types_and_inactive_targets(self):
        for version in range(1, 5):
            old = Battle([4712], [2724], experimental=True, rules_version=version)
            self.assertFalse(old.override_element(old.front(1), '龙'))
        b = Battle([4712], [2724, 3586], experimental=True)
        v, bench = b.teams[1]
        before = b.snapshot(), b.rng.getstate()
        for bad in ('龙系', '火龙', '不存在', None, 15):
            self.assertFalse(b.override_element(v, bad))
        for wrong in (old.front(1), bench):
            self.assertFalse(b.override_element(wrong, '龙'))
        self.assertEqual((b.snapshot(), b.rng.getstate()), before)
        v.hp = 0
        self.assertFalse(b.override_element(v, '龙'))


class NextAttackDefense(unittest.TestCase):
    @staticmethod
    def pair(uid=2724, version=5):
        b = Battle([uid, 3022], [dict(uid=2724, panel={'hp': 9000, 'def': 401, 'spd': 451})],
                   experimental=True, audit=True, rules_version=version)
        return b, b.front(0), b.front(1)

    @staticmethod
    def defenses(b):
        return [e['formula']['defense'] for e in b.ledger.report(b)['events']
                if 'defense' in e.get('formula', {})]

    def test_one_charge_covers_all_segments_and_only_one_skill(self):
        b, u, v = self.pair(4422)
        self.assertTrue(b.grant_next_ignore_defense(u, 45))
        self.assertFalse(b.grant_next_ignore_defense(u, 30))
        c = b.execute(u, 36147, True)
        self.assertEqual(c.hits, 14)
        self.assertEqual(self.defenses(b), [220]*14)
        b.execute(u, 36147, True)
        self.assertEqual(self.defenses(b)[14:], [401]*14)
        self.assertEqual(v.stat('def'), 401)

    def test_preview_distinguishes_percentages_from_remaining_attacks(self):
        b, u, v = self.pair()
        b.grant_next_ignore_defense(u, 45)
        b.grant_attack_reflect(u, 2)
        b.reduce_next_entry_hp(u, 13, 52)
        before = b.snapshot(), b.rng.getstate()
        self.assertIn('下次忽略双防 45%', summary(u))
        self.assertIn('免伤反真×2', summary(u))
        self.assertIn('登场时体力上限 −13%', describe(b, 0, 'switch:1'))
        self.assertEqual((b.snapshot(), b.rng.getstate()), before)

    def test_only_a_direct_attack_reaching_the_formula_spends_the_charge(self):
        b, u, v = self.pair()
        self.assertTrue(b.grant_next_ignore_defense(u, 30))
        b.execute(u, 23977, True)  # Attribute skill
        v.give('避特攻', 1)
        self.assertTrue(b.execute(u, 12011, True).missed)
        v.charges['免攻'] = 1
        self.assertTrue(b.execute(u, 17226, True).invalid)
        b.strike(Cast(u, v, u.skills[12011], True, bonus=True, power=40))
        self.assertTrue(b.purge(u))
        u.turn += 1
        v.turn += 1
        u.reset_turn()
        v.reset_turn()
        u.charges['命中失效'] = 1
        self.assertTrue(b.execute(u, 12011, True).hit_muted)
        b.execute(u, 12011, True)
        self.assertEqual(self.defenses(b), [451, 315, 451])

    def test_next_and_timed_percentages_have_separate_lifetimes(self):
        b, u, v = self.pair()
        u.give('忽略双防', 2, 25)
        self.assertTrue(b.grant_next_ignore_defense(u, 50))
        for _ in range(2):
            b.strike(Cast(u, v, u.skills[12011], True, power=40))
        self.assertTrue(b.purge(u))
        b.strike(Cast(u, v, u.skills[12011], True, power=40))
        self.assertEqual(self.defenses(b), [225, 338, 451])

    def test_delayed_damage_from_a_previous_entry_cannot_use_new_grants(self):
        for side in (0, 1):
            b = Battle([2724, 3022], [dict(uid=2724, panel={'hp': 9000, 'spd': 451}), 3022],
                       experimental=True, audit=True)
            u, v = b.front(0), b.front(1)
            stale = Cast(u, v, u.skills[12011], True, power=40)
            b.switch(side, 1)
            b.switch(side, 0)
            b.grant_next_ignore_defense(u, 50)
            b.grant_attack_reflect(v, 1)
            b.strike(stale)
            self.assertGreater(stale.damage, 0)
            self.assertEqual(b.execute(u, 12011, True).damage, 0)
            self.assertEqual(self.defenses(b), [451, 225])

    def test_new_grants_do_not_cross_versions_owners_or_entries(self):
        for version in range(1, 5):
            b, u, v = self.pair(version=version)
            self.assertFalse(b.grant_next_ignore_defense(u, 45))
            self.assertFalse(b.grant_attack_reflect(v, 1))
        b, u, v = self.pair()
        for bad in (0, -1, 101, True, 45.0, '45'):
            self.assertFalse(b.grant_next_ignore_defense(u, bad))
        self.assertFalse(b.grant_next_ignore_defense(b.teams[0][1], 45))
        other, _, _ = self.pair()
        self.assertFalse(other.grant_next_ignore_defense(u, 45))
        self.assertFalse(other.grant_attack_reflect(u, 1))
        self.assertTrue(b.grant_next_ignore_defense(u, 50))
        b.switch(0, 1)
        b.switch(0, 0)
        b.execute(u, 12011, True)
        self.assertEqual(self.defenses(b), [451])


class TransformedSlots(unittest.TestCase):
    def test_preview_shows_transformed_move_but_keeps_the_source_pp(self):
        b = Battle([4422], [4808], experimental=True, audit=True)
        u = b.front(0)
        u.memory['入魅'] = 1
        u.pp[36141] = 1
        before = b.snapshot(), b.log[:], b.rng.getstate()
        label = describe(b, 0, 36141)
        self.assertIn(u.skills[36141].name + ' → 摸摸（入魅）', label)
        self.assertIn(f'物攻0  先制{b.priority(0, 36141):+d}  PP 1/{u.skills[36141].pp}', label)
        self.assertEqual((b.snapshot(), b.log, b.rng.getstate()), before)
        self.assertNotIn('→ 摸摸（入魅）', describe(b, 1, next(iter(b.front(1).pp))))

    def test_momo_pp_loss_and_full_pp_are_based_on_the_selected_slot(self):
        from pvp import soul_group_c_late, soul_group_d_forms
        for module, soul, slot in ((soul_group_c_late, 1898, 28906),
                                   (soul_group_d_forms, 2089, 29350),
                                   (soul_group_d_forms, 2105, 29350)):
            b = Battle([dict(uid=module.MARKS[soul][0], soul=soul)], [2724],
                       experimental=True, rules_version=4)
            b.rules_version = 5
            u, v = b.front(0), b.front(1)
            c = Cast(u, v, trial_effects.momo_move(), True)
            c.original_id = slot
            self.assertNotEqual(c.move.pp, u.skills[slot].pp)
            self.assertNotIn(c.id, u.pp)
            self.assertEqual(c.pp_slot, slot)
            if soul == 1898:
                v.status['中毒'] = 5
                module.used(b, c)
                self.assertIn('睡眠', v.status)
            else:
                u.pp[slot] -= 4
                module.used(b, c)
                self.assertNotIn('神游', v.status)
                u.pp[slot] -= 1
                module.used(b, c)
                self.assertIn('神游', v.status)
            self.assertNotIn(c.id, u.pp)


class AlternativeMoves(unittest.TestCase):
    def test_each_slot_can_be_selected_and_resolved_in_a_real_turn(self):
        for uid,row in data().items():
            for m in row['skills']:
                sid = m['id']
                with self.subTest(actor=uid, move=sid):
                    bench = 4354 if uid == 4950 else 4950
                    b = Battle([equipped(uid,sid),bench],
                               [dict(uid=4422,panel={'hp':40000})],seed=sid)
                    if sid == 28328:
                        b.front(0).memory['第五解封'] = 1
                    self.assertIn(sid,b.actions(0))
                    b.step(sid,28091)
                    self.assertEqual(b.teams[0][0].uses[sid],1)

    def test_all_loadable_effects_have_handlers(self):
        for uid, row in data().items():
            for entry in row['skills']:
                sid = entry['id']
                with self.subTest(uid=uid, sid=sid, skill=entry['name']):
                    b, u, v = fight(uid, sid)
                    c = Cast(u, v, u.skills[sid], True, power=u.skills[sid].power)
                    b.resolve_hit(c)
                    b.verdict(c)
                    self.assertTrue(0 <= u.hp <= u.maxhp and 0 <= v.hp <= v.maxhp)

    def test_lower_level_buffs_and_negative_stages(self):
        for uid, sid, key, n in [(4766, 20117, 'atk', 1), (3586, 20157, 'spe', 2),
                                 (3432, 20644, 'spd', -1), (3788, 20521, 'def', 2),
                                 (3291, 20689, 'acc', -2), (4946, 20004, 'def', -1)]:
            b, u, v = fight(uid, sid)
            b.execute(u, sid, True)
            self.assertEqual((u if n > 0 else v).stages[key], n)

    def test_max_hp_penalty_and_multihit_one_command(self):
        b, u, v = fight(4766, 10718)
        b.execute(u, 10718, True)
        self.assertEqual(v.maxhp, 8990)
        b, u, v = fight(4766, 10713)
        c = b.execute(u, 10713, True)
        self.assertIn(c.hits, (2, 3))
        self.assertEqual(u.uses[10713], 1)
        self.assertEqual(v.hp, 9000-c.damage-1500)

    def test_alternative_crit_power_and_conditional_recovery(self):
        b, u, v = fight(3586, 10367)
        self.assertTrue(b.execute(u, 10367, True).crit)
        b, u, v = fight(3291, 30378)
        u.hp = 200
        self.assertEqual(b.execute(u, 30378, False).power, u.skills[30378].power*3)
        b, u, v = fight(3432, 11838)
        v.hp = 2000
        self.assertEqual(b.execute(u, 11838, False).power, 160)
        b, u, v = fight(3788, 22962)
        u.hp = 10
        b.execute(u, 22962, True)
        self.assertEqual(u.hp, 1676)
        self.assertTrue(u.value('弹控'))

    def test_selected_moves_carry_their_own_conditions(self):
        b, u, v = fight(4946, 20085)
        b.execute(u, 20085, True)
        self.assertIn('麻痹', v.status)
        b, u, v = fight(4766, 20310)
        b.execute(u, 20310, True)
        self.assertEqual(u.charges['免攻'], 1)
        self.assertTrue(b.execute(v, 31091, False).invalid)
        self.assertEqual(u.charges['免攻'], 0)


class DamageBoundaries(unittest.TestCase):
    def test_small_positive_panels_never_produce_a_zero_divisor(self):
        for uid, mid, stat in [(4946, 38536, 'def'), (3613, 37194, 'spd')]:
            for base, expected in [(1, 1), (3, 2)]:
                with self.subTest(stat=stat, base=base):
                    b = Battle([uid], [dict(uid=4422, panel={stat: base})], audit=True)
                    u, v = b.front(0), b.front(1)
                    b.change(v, -1, (stat,))
                    c = Cast(u, v, u.skills[mid], True, power=100, checked_crit=True)
                    b.strike(c)
                    self.assertEqual(c._formula['defense'], expected)
                    self.assertGreater(c.damage, 0)

    def test_ordinary_star_gift_and_independent_doubling(self):
        # Helper 174, glossary 265 (ordinary increase) vs 275 (doubling).
        for status, legacy, multiplier in [('星赐', False, 1.8), ('狂暴', False, 3), ('星赐', True, 1.95)]:
            with self.subTest(status=status, legacy=legacy):
                b = Battle([4946], [dict(uid=4422, panel={'hp': 5000})], audit=True, legacy_replay=legacy)
                u, v = b.front(0), b.front(1)
                u.give('增伤', 1, .5)
                b.inflict(u, u, status)
                c = Cast(u, v, u.skills[38536], True, power=100, checked_crit=True)
                b.strike(c)
                self.assertAlmostEqual(c.multiplier, multiplier)
                self.assertEqual(c.damage, int(c._formula['base'] * multiplier))


class Conditions(unittest.TestCase):
    def setUp(self):
        self.b, self.u, self.v = fight(4946, 10006)

    def test_dot_on_opponent_action_not_application_and_parasite(self):
        b, u, v = self.b, self.u, self.v
        u.hp = 1000
        for key in ('烧伤', '冻伤', '中毒', '流血', '寄生'):
            b.inflict(u, v, key)
        self.assertEqual(v.hp, 9000)
        b.action_start(u, 10006)
        self.assertEqual((v.hp, u.hp), (4420, 2125))
        b.inflict(u, v, '流血')
        self.assertEqual(v.status['流血'], 3)

    def test_evolution_only_on_expiry(self):
        b, u, v = self.b, self.u, self.v
        for key in ('冰封', '焚烬', '感染', '神游', '空定'):
            b.inflict(u, v, key)
        b.cleanse(v, ['神游'])
        b.finish_conditions()
        self.assertTrue({'冻伤', '烧伤', '中毒', '沉默'} <= v.status.keys())
        self.assertNotIn('失神', v.status)
        self.assertEqual(v.status['沉默'], 4)
        self.assertEqual([v.stages[k] for k in ['spe','acc','atk','spa']], [-1]*4)

    def test_conversion_does_not_consume_immunity_or_count_as_application(self):
        # Glossaries 526 and 310. The yellow scale (213) can still stop the next application.
        b = Battle([4946], [4500])
        u, v = b.front(0), b.front(1)
        v.status['渐冻'] = b.turn + 1
        b.finish_conditions()
        self.assertEqual(v.status, {'冰封': b.turn+4})
        self.assertEqual(v.memory['黄色龙鳞'], 1)
        self.assertFalse(b.inflict(u, v, '害怕'))
        self.assertEqual(v.memory['黄色龙鳞'], 1)
        b._defeated_at(survivors=True)
        self.assertEqual(v.memory['黄色龙鳞'], 0)

    def test_reflected_status_can_be_blocked_but_never_reflects_twice(self):
        # Glossary 409. A reflected status does not start another application.
        b, u, v = self.b, self.u, self.v
        v.give('弹控', 1)
        u.give('弹控', 1)
        self.assertFalse(b.inflict(u, v, '害怕'))
        self.assertEqual((u.attempts, v.attempts), ([('害怕', 1)], []))
        self.assertFalse(u.status or v.status)
        self.assertEqual(sum('免疫并反弹害怕' in text for text in b.log), 1)
        self.assertTrue(b.log[-1].endswith('免疫害怕'))

    def test_converted_status_keeps_longer_duration_and_skips_star_replacement(self):
        b, u, v = self.b, self.u, self.v
        b.party[v.side]['星执'] = '沉默'
        v.status.update(空定=2, 沉默=6)
        b.finish_conditions()
        self.assertEqual(v.status, {'沉默': 6})
        self.assertEqual(v.hp, v.maxhp-v.maxhp//8)

    def test_fire_hit_converts_flammable_without_spending_scale(self):
        b = Battle([equipped(4950, 38560)], [4500])
        u, v = b.front(0), b.front(1)
        v.status['易燃'] = 2
        b.action_start(u, 38560)
        b.after_use(Cast(u, v, u.skills[38560], True))
        self.assertEqual(v.status, {'烧伤': 3})
        self.assertEqual(v.memory['黄色龙鳞'], 1)

    def test_revive_clears_other_expiring_statuses_mid_iteration(self):
        for shorten in (False, True):
            with self.subTest(shorten=shorten):
                b = Battle([3311], [3586], audit=True)
                u, v = b.front(0), b.front(1)
                u.hp = 1
                b.inflict(v, u, '束缚')
                b.inflict(v, u, '害怕')
                if shorten:
                    self.assertTrue(b.shorten(u))
                else:
                    b.step(38633, 26057)
                self.assertEqual((u.hp, u.status, u.memory['重生']), (u.maxhp, {}, 1))
                self.assertFalse(u.out or b.done or b.pending)

    def test_shortening_does_not_tick_a_newly_extended_conversion_twice(self):
        b, u, v = self.b, self.u, self.v
        v.status.update(渐冻=2, 冰封=2)
        self.assertTrue(b.shorten(v))
        self.assertEqual(v.status, {'冰封': v.turn+3})

    def test_revival_cancels_second_loss_when_both_statuses_are_cleansed(self):
        for version in (1, 2):
            with self.subTest(version=version):
                b = Battle([3311], [3586], rules_version=version)
                u = b.front(0)
                u.hp = 1
                u.status.update(烈焰诅咒=2, 沉默=2)
                b.finish_conditions()
                self.assertEqual((u.hp, u.status), (u.maxhp, {}))

    def test_ice_execution_field_excludes_removed_freeze(self):
        b, u, v = self.b, self.u, self.v
        b.party[1]['融冬'] = 4
        b.inflict(u, v, '冰封')
        b.finish_conditions()
        self.assertEqual(v.hp, 0)

    def test_sleep_wakes_after_real_hit_and_silence_denies_fifth(self):
        b, u, v = self.b, self.u, self.v
        b.inflict(u, v, '睡眠')
        u.give('封攻', 1)
        b.execute(u, 10006, True)
        self.assertIn('睡眠', v.status)
        u.effects.clear()
        b.execute(u, 10006, True)
        self.assertNotIn('睡眠', v.status)
        b.inflict(u, v, '沉默')
        self.assertTrue(b.execute(v, 31091, False).invalid)
        before = v.hp
        b.finish_conditions()
        self.assertEqual(v.hp, before-v.maxhp//8)

    def test_blind_even_on_sure_hit_and_confusion_affects_ordinary(self):
        b, u, v = self.b, self.u, self.v
        b.inflict(u, u, '失明')
        c = b.execute(u, 38538, True)
        self.assertTrue(c.hit_muted)
        self.assertFalse(c.invalid or c.missed)
        self.assertEqual((c.damage, v.hp), (0, 9000))
        b.cleanse(u)
        b.inflict(u, u, '混乱')
        self.assertTrue(b.execute(u, 10006, True).missed)

    def test_true_damage_bonus_and_divine_attachments(self):
        b, u, v = self.b, self.u, self.v
        b.inflict(u, u, '雷解', 2)
        b.inflict(u, u, '星哲', 2)
        b.inflict(u, u, '星赐', 2)
        u.pp[10006] = 1
        u.hp = 500
        c = b.execute(u, 10006, True)
        self.assertEqual(v.hp, 9000-c.damage-c.damage*6//10)
        self.assertEqual(b.damage(u, v, 100, '固定'), 130)
        b.finish_conditions()
        self.assertEqual((u.hp, u.pp[10006]), (1750, 2))

    def test_bound_overclock_and_congeal(self):
        b, u, v = self.b, self.u, self.v
        b.inflict(u, u, '超频')
        u.pp[10006] = 0
        self.assertIn(10006, b.actions(0))
        b.action_start(u, 10006)
        self.assertEqual(u.pp[10006], 35)
        b.inflict(v, u, '束缚')
        self.assertEqual(b.priority(0, 10006), 0)
        b.inflict(u, v, '凝滞')
        self.assertFalse(b.inflict(u, v, '石化'))
        b.finish_conditions()
        self.assertEqual(u.hp, 4375)
        self.assertIn('瘫痪', u.status)
