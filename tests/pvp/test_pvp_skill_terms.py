"""Prove the shared resolver consumes the supplied effect arguments."""
from unittest import TestCase
from unittest.mock import patch

from pvp import Battle, basic, skill_terms
from pvp.catalog import data
from pvp.primitives import run
from pvp.state import Cast
from pvp.terms import references


class SharedTerms(TestCase):
    def test_compiled_ids_are_present_and_ordered_in_both_sources(self):
        labels = {s['id']: tuple(s.get('effect_ids') or ())
                  for row in data().values() for s in row['skills']}
        for sid, effects in skill_terms.COVERAGE.items():
            with self.subTest(sid=sid):
                self.assertTrue(effects)
                self.assertEqual(tuple(e for e in labels[sid] if e in effects), effects)
                self.assertEqual(tuple(e for e, _ in references()['skills'][str(sid)] if e in effects), effects)
        self.assertIn(10713, skill_terms.COVERAGE)
        self.assertIn(15966, skill_terms.COVERAGE)
        self.assertIn(38075, skill_terms.COVERAGE)
        self.assertNotIn(38236, skill_terms.COVERAGE)

    def test_changed_numeric_arguments_reach_damage_and_ability_state(self):
        b = Battle([4766], [4422], audit=True)
        u, v = b.front(0), b.front(1)
        with patch.dict(references()['skills'], {
                '10716': [[29, [83]]],
                '20160': [[4, [1, 100, 3]], [4, [2, 100, 3]], [5, [4, 100, -2]]]}):
            effects = skill_terms.compile_hits()
        for sid in (10716, 20160):
            run(b, u, v, '命中', effects[sid])
        self.assertEqual(v.maxhp-v.hp, 83)
        self.assertEqual((u.stages['def'], u.stages['spa'], u.stages['atk'], v.stages['spe']),
                         (3, 3, 0, -2))
        self.assertEqual(len(effects[20160]), 2)
        self.assertNotEqual(effects[10716], basic.HITS[10716])
        rules = b.ledger.report(b)['rules']
        self.assertEqual(next(r['seerapi'] for r in rules if r['name'].startswith('命中·固定伤害')),
                         [{'effect_id': 29, 'args': [83]}])

    def test_ordered_hits_keep_multi_attribute_weakening_as_one_attempt(self):
        # The blue scale must intercept both defense reductions in one action.
        b = Battle([3432], [4500])
        u, v = b.front(0), b.front(1)
        run(b, u, v, '命中', basic.HITS[20644])
        self.assertEqual((v.stages['def'], v.stages['spd']), (0, 0))
        self.assertEqual(len(basic.HITS[20644]), 1)

    def test_duration_probability_and_recovery_are_not_fixed_in_code(self):
        with patch.dict(references()['skills'], {
                '22962': [[191, [2]], [43, [4]]], '10025': [[14, [0]]]}):
            effects = skill_terms.compile_hits()
        b = Battle([3788], [4422])
        u, v = b.front(0), b.front(1)
        u.hp = 1
        v.acted = True
        run(b, u, v, '命中', effects[22962])
        self.assertEqual(u.hp, 1+u.maxhp//4)
        self.assertEqual((u.effects['弹控'].start, u.effects['弹控'].stop), (2, 4))
        run(b, u, v, '命中', effects[10025])
        self.assertNotIn('冻伤', v.status)

    def test_multi_hit_range_is_sampled_once_before_the_first_hit(self):
        b = Battle([dict(uid=4766, moves=[10713, 29045, 29046, 37910])], [4422])
        u = b.front(0)
        c = Cast(u, b.front(1), u.skills[10713], True)
        with patch.dict(references()['skills'], {'10713': [[31, [4, 6]]]}):
            config = skill_terms.compile_preparation()
        with patch.object(basic, 'PREPARATION', config), patch.object(b.rng, 'randint', return_value=5) as draw:
            basic.prepare(b, c)
        draw.assert_called_once_with(4, 6)
        self.assertEqual(c.hits, 5)

    def test_priority_controls_hit_count_and_keeps_the_separate_native_effects(self):
        b = Battle([3524], [4422], audit=True)
        u = b.front(0)
        rows = references()['skills']['38075']
        modified = [[eid, [2, 3, 6] if eid == 1930 else args] for eid, args in rows]
        with patch.dict(references()['skills'], {'38075': modified}):
            config = skill_terms.compile_preparation()
        with patch.object(basic, 'PREPARATION', config):
            for priority, expected in ((-2, 1), (1, 1), (2, 4), (4, 6)):
                c = Cast(u, b.front(1), u.skills[38075], True)
                u.temp['本招先制'] = priority
                basic.prepare(b, c)
                self.assertEqual(c.hits, expected)
        rules = b.ledger.report(b)['rules']
        self.assertEqual(rules[-1]['seerapi'], [{'effect_id': 1930, 'args': [2, 3, 6]}])
        self.assertEqual(rules[-1]['hits'], 6)

    def test_damage_lifesteal_turns_use_param_18_display_index(self):
        self.assertEqual(basic.HITS[23462][-1].parameters()['turns'], 5)
        rows = references()['skills']['23462']
        with patch.dict(references()['skills'], {'23462': rows[:-1]+[[417, [1, 35]]]}):
            effect = skill_terms.compile_hits()[23462][-1]
        self.assertEqual((effect.parameters()['turns'], effect.parameters()['value']), (2, .35))
        with patch.dict(references()['skills'], {'23462': rows[:-1]+[[417, [6, 35]]]}):
            with self.assertRaisesRegex(ValueError, '23462'):
                skill_terms.compile_hits()

    def test_hp_cap_reduction_uses_the_snapshot_and_is_audited(self):
        b = Battle([dict(uid=4766, moves=[10718, 29045, 29046, 37910])], [4422], audit=True)
        u, v = b.front(0), b.front(1)
        cap = v.maxhp
        with patch.dict(references()['skills'], {'10718': [[38, [27]]]}):
            config = skill_terms.compile_post()
        with patch.object(basic, 'POST', config):
            basic.hit(b, Cast(u, v, u.skills[10718], True))
        self.assertEqual(v.maxhp, cap-27)
        self.assertEqual(b.ledger.report(b)['rules'][-1]['seerapi'],
                         [{'effect_id': 38, 'args': [27]}])

    def test_malformed_entries_never_fall_back_to_guesses(self):
        for sid, entries in ((10716, []), (10716, [[29, [False]]]), (10716, [[29, []]]),
                             (10716, [[29, [50]], [29, [50]]]), (10716, [[43, [50]]]),
                             (20644, [[5, [1, 100, -1]], [5, [1, 100, -1]]]),
                             (20521, [[4, [0, 100, 2]], [4, [6, 100, 2]]]),
                             (20521, [[4, [0, 100, 2]], [4, [1, 100, -2]]]),
                             (10025, [[14, [101]]]), (20309, [[43, [0]]]),
                             (22962, [[43, [3]], [191, [5]]])):
            with self.subTest(sid=sid, entries=entries), patch.dict(references()['skills'], {str(sid): entries}):
                with self.assertRaisesRegex(ValueError, str(sid)):
                    skill_terms.compile_hits()
        with patch.dict(references()['skills'], {'10713': [[31, [3, 2]]]}):
            with self.assertRaisesRegex(ValueError, '10713'):
                skill_terms.compile_preparation()

    def test_missing_conflicting_or_hidden_entries_require_review(self):
        refs = references()
        with patch.dict(refs['skills']):
            del refs['skills']['10716']
            with self.assertRaisesRegex(ValueError, '10716'):
                skill_terms.compile_hits()
        for field in ('conflicts', 'hidden'):
            with patch.dict(refs[field], {'10716': 1}), self.assertRaisesRegex(ValueError, '10716'):
                skill_terms.compile_hits()


class TrialSkillTermsV4(TestCase):
    @staticmethod
    def cast(owner, sid, *, version=4, muted=False):
        b = Battle([owner], [2724], experimental=True, rules_version=2)
        b.rules_version = version
        u = b.front(0)
        move = u.skills[sid]
        return b, Cast(u, b.front(1), move, True, power=move.power, hit_muted=muted)

    def test_1338_doubles_once_for_any_foe_drop_and_caps_each_stat(self):
        for drop, muted, expected in ((0, False, 1), (-1, False, 2), (-1, True, 0)):
            with self.subTest(drop=drop, muted=muted):
                b, c = self.cast(4358, 27934, muted=muted)
                c.user.stages['spe'] = 5
                c.target.stages.update(atk=drop, acc=drop, spa=3)
                b.resolve_hit(c)
                levels = dict.fromkeys(c.user.stages, expected)
                levels['spe'] = min(6, 5+expected)
                self.assertEqual(c.user.stages, levels)

    def test_1747_spends_one_immunity_only_after_a_successful_purge(self):
        for state in ('none', 'locked', 'removable'):
            with self.subTest(state=state):
                b, c = self.cast(4358, 27933)
                u, v = c.user, c.target
                if state != 'none':
                    v.give('增伤', 2)
                    v.give('必暴', 2)
                if state == 'locked':
                    v.give('锁回合', 1)
                b.resolve_hit(c)
                self.assertEqual(bool(v.value('增伤')), state == 'locked')
                self.assertEqual(u.charges['免异常'], int(state == 'removable'))
                self.assertEqual(b.inflict(v, u, '麻痹'), state != 'removable')
                self.assertTrue(b.inflict(v, u, '烧伤'))

    def test_1087_only_a_real_reversal_invalidates_skills_next_turn(self):
        for level, locked, success in ((0, False, False), (-2, True, False), (-2, False, True)):
            with self.subTest(level=level, locked=locked):
                b, c = self.cast(3516, 38009)
                u, v = c.user, c.target
                u.stages['spe'] = level
                if locked:
                    u.give('锁弱化', 2)
                b.resolve_hit(c)
                self.assertEqual(u.stages['spe'], -level if success else level)
                self.assertFalse(v.value('技能无效'))
                v.turn += 1
                self.assertEqual(bool(v.value('技能无效')), success)
                if success:
                    self.assertTrue(b.execute(v, 23977, True).invalid)
                    self.assertTrue(b.execute(v, 12011, True).invalid)
                v.turn += 1
                self.assertFalse(v.value('技能无效'))

    def test_547_applies_overclock_to_both_independently(self):
        for immune, already in ((False, False), (True, False), (False, True)):
            with self.subTest(immune=immune, already=already):
                b, c = self.cast(4358, 38358)
                u, v = c.user, c.target
                if immune:
                    v.give('免异常', 1)
                if already:
                    u.status['超频'] = u.turn+5
                b.resolve_hit(c)
                self.assertEqual(u.status.get('超频'), u.turn+(5 if already else 4))
                self.assertEqual(v.status.get('超频'), None if immune else v.turn+4)

    def test_1953_scales_power_and_1773_sums_negative_levels_on_both_sides(self):
        from pvp import registry
        for own, foe, immune, power, loss in ((0, 0, False, 160, 0), (-2, 0, False, 160, 140),
                                              (-2, -1, False, 256, 210), (0, -1, True, 256, 0)):
            with self.subTest(own=own, foe=foe, immune=immune):
                b, c = self.cast(4358, 38358)
                u, v = c.user, c.target
                u.stages.update(acc=own, spa=4)
                v.stages.update(atk=foe, spe=1)
                if immune:
                    v.give('免固定', 1)
                registry.prepare(b, c)
                self.assertEqual((c.power, v.hp), (power, v.maxhp))
                b.resolve_hit(c)
                self.assertEqual(v.maxhp-v.hp, loss)

    def test_fifth_skips_hit_effects_in_rule_3_and_when_muted(self):
        from pvp import registry
        for version, muted in ((3, False), (4, True)):
            with self.subTest(version=version, muted=muted):
                b, c = self.cast(4358, 38358, version=version, muted=muted)
                c.target.stages['atk'] = -2
                registry.prepare(b, c)
                b.resolve_hit(c)
                self.assertEqual(c.power, c.move.power)
                self.assertEqual(c.target.hp, c.target.maxhp)
                self.assertNotIn('超频', c.user.status)
                self.assertNotIn('超频', c.target.status)

    def test_2557_and_2558_require_separate_clears_and_check_each_immunity(self):
        for timed, boosted, guarded in ((False, False, 0), (True, False, 1), (False, True, 1),
                                        (True, True, 0), (True, True, 4)):
            with self.subTest(timed=timed, boosted=boosted, guarded=guarded):
                b, c = self.cast(3425, 38525)
                u, v = c.user, c.target
                if timed:
                    v.give('增伤', 1)
                if boosted:
                    v.stages['spe'] = 1
                v.charges['免异常'] = guarded
                b.resolve_hit(c)
                expected = ['焚烬', '冰封', '麻痹'] if timed else []
                if boosted:
                    expected += ['烧伤', '冻伤', '混乱']
                self.assertFalse(v.value('增伤') or v.up)
                self.assertEqual([name for name, _ in u.attempts], expected)
                self.assertEqual(list(v.status), expected[guarded:])

    def test_1398_and_1138_try_fallback_only_when_clear_succeeds_and_first_fails(self):
        for owner, sid, first, second in ((4644, 37354, '麻痹', '疲惫'), (4355, 35797, '疲惫', '混乱')):
            for cleared, guarded in ((False, 0), (True, 0), (True, 1), (True, 2)):
                with self.subTest(sid=sid, cleared=cleared, guarded=guarded):
                    b, c = self.cast(owner, sid)
                    u, v = c.user, c.target
                    if cleared and sid == 37354:
                        v.stages['spe'] = 1
                    elif cleared:
                        v.give('增伤', 1)
                    v.charges['免异常'] = guarded
                    b.resolve_hit(c)
                    expected = [first, second][:1+guarded] if cleared else []
                    self.assertEqual([name for name, _ in u.attempts], expected)
                    self.assertEqual(list(v.status), expected[guarded:])

    def test_1398_and_1138_use_their_respective_half_chance_slots(self):
        for roll, jetro, sarika in ((.499, ['麻痹'], '害怕'), (.5, [], '疲惫')):
            with self.subTest(roll=roll):
                b, c = self.cast(4358, 35809)
                c.target.stages['atk'] = 1
                c.target.charges['免异常'] = 1
                with patch.object(b.rng, 'random', return_value=roll) as draw:
                    b.resolve_hit(c)
                draw.assert_called_once_with()
                self.assertEqual(list(c.target.status), jetro)
                b, c = self.cast(3637, 32175)
                c.target.give('增伤', 1)
                with patch.object(b.rng, 'random', return_value=roll) as draw:
                    b.resolve_hit(c)
                draw.assert_called_once_with()
                self.assertEqual(list(c.target.status), [sarika])


class TrialRecurringV4(TestCase):
    @staticmethod
    def mark(uid, sid, *, allies=(), version=4, muted=False):
        from pvp.catalog import loadout
        moves = [m.id for m in loadout(uid, experimental=True)]
        if sid not in moves:
            moves[1] = sid
        b = Battle([dict(uid=uid, moves=moves), *allies], [2724], experimental=True, rules_version=2)
        b.rules_version = version
        u = b.front(0)
        c = Cast(u, b.front(1), u.skills[sid], True, hit_muted=muted)
        b.resolve_hit(c)
        return b, c

    def test_470_counts_the_casting_turn_and_uses_param_18_duration(self):
        from pvp import trial_effects as trial
        for uid, sid, turns, status in ((4421, 36132, 4, '害怕'), (3491, 24586, 6, '睡眠'),
                                         (4219, 27577, 4, '焚烬')):
            with self.subTest(sid=sid):
                b, c = self.mark(uid, sid)
                u, v = c.user, c.target
                attack = next(m for m in u.skills.values() if m.attack)
                for i in range(turns+1):
                    with patch.object(b.rng, 'random', return_value=.49):
                        trial.used(b, c if not i else Cast(u, v, attack, True))
                    self.assertEqual(status in v.status, i < turns and (i > 0 or c.move.attack))
                    b.cleanse(v)
                    u.turn += 1

    def test_470_needs_a_landed_attack_even_after_the_marker_is_up(self):
        from pvp import trial_effects as trial
        b, c = self.mark(4421, 36132)
        u, v = c.user, c.target
        for sid, flags in ((28088, {}), (36127, dict(invalid=True)), (36127, dict(missed=True)),
                           (36127, dict(hit_muted=True))):
            trial.used(b, Cast(u, v, u.skills[sid], True, **flags))
            self.assertFalse(u.attempts)
        v.charges['免异常'] = 1
        trial.used(b, c)
        self.assertFalse(v.status or v.charges['免异常'])
        trial.used(b, Cast(u, v, u.skills[36127], True, hit_muted=True, bypass=True))
        self.assertIn('害怕', v.status)

    def test_1255_uses_the_fallback_on_immunity_or_a_failed_roll(self):
        from pvp import trial_effects as trial
        for uid, sid, duration, status in ((3577, 26031, 3, '失明'), (3467, 25744, 4, '焚烬')):
            with self.subTest(sid=sid):
                b, c = self.mark(uid, sid)
                u, v = c.user, c.target
                with patch.object(b.rng, 'random', return_value=.2):
                    trial.used(b, c)
                self.assertIn(status, v.status)
                self.assertEqual(v.hp, v.maxhp)
                b.cleanse(v)
                u.turn += duration-1
                if sid == 26031:
                    v.give('免异常', 1)
                with patch.object(b.rng, 'random', return_value=.7):
                    trial.used(b, c)
                    u.turn += 1
                    trial.used(b, c)
                self.assertFalse(v.status)
                self.assertEqual(v.maxhp-v.hp, v.maxhp//3)
                self.assertEqual(len(u.attempts), 2)

    def test_2076_doubles_below_half_and_only_heals_living_reserves_on_zero_loss(self):
        from pvp import trial_effects as trial
        for hp, mode, loss in ((300, 'normal', 150), (299, 'normal', 300), (299, 'covered', 0),
                               (299, 'immune', 0), (299, 'fallen', 0), (0, 'normal', 0), (300, 'blocked heal', 150)):
            with self.subTest(hp=hp, mode=mode):
                b, c = self.mark(4911, 29370, allies=(3516, 4358, 4421))
                u, ally, other, fallen = b.teams[0]
                v = c.target
                v.maxhp = v.hp = 450
                u.maxhp, u.hp, ally.hp, other.hp, fallen.hp = 600, hp, 1, 2, 0
                if mode == 'covered':
                    v.cover = v.maxhp
                elif mode == 'immune':
                    v.give('免百分比', 1)
                elif mode == 'fallen':
                    v.hp = 0
                elif mode == 'blocked heal':
                    u.give('禁疗', 4)
                before = v.hp
                if mode != 'normal':
                    u.turn += 3
                trial.used(b, c)
                u.turn = b.turn+4
                trial.used(b, c)
                self.assertEqual(before-v.hp, loss)
                self.assertEqual(u.hp, hp if mode == 'blocked heal' else hp+loss)
                gain = 170 if mode in ('covered', 'immune') else 0
                self.assertEqual((ally.hp, other.hp, fallen.hp), (1+gain, 2+gain, 0))

    def test_2320_applies_one_group_or_seals_attacks_for_the_next_turn(self):
        from pvp import trial_effects as trial
        for uid, sid, turns, defense, speed in ((3516, 29102, 4, -1, -1), (4840, 29197, 3, 0, -2)):
            with self.subTest(sid=sid):
                b, c = self.mark(uid, sid)
                u, v = c.user, c.target
                v.give('免百分比', turns+1)
                for i in range(turns+1):
                    trial.used(b, c)
                    n = min(i+1, turns)
                    self.assertEqual((v.stages['def'], v.stages['spe']), (n*defense, n*speed))
                    self.assertNotIn('封攻', v.effects)
                    u.turn += 1
                b, c = self.mark(uid, sid)
                v = c.target
                v.give('免弱化', 1)
                trial.used(b, c)
                self.assertFalse(v.down or v.value('封攻'))
                v.turn += 1
                self.assertTrue(v.value('封攻'))
                v.turn += 1
                self.assertFalse(v.value('封攻'))

    def test_165_ticks_at_turn_end_only_for_the_two_defenses(self):
        from pvp import trial_effects as trial
        for uid, sid, duration in ((4995, 29464, 2), (4186, 24740, 3)):
            with self.subTest(sid=sid):
                b, c = self.mark(uid, sid)
                u = c.user
                levels = u.stages.copy()
                self.assertEqual((levels['def'], levels['spd']), (levels['atk'], levels['atk']))
                for i in range(duration+1):
                    trial.turn_end(b, u, c.target)
                    if i < duration:
                        for name in ('def', 'spd'):
                            levels[name] = min(6, levels[name]+2)
                    self.assertEqual(u.stages, levels)
                    u.turn += 1

    def test_purged_or_muted_recurring_effects_cannot_fire(self):
        from pvp import trial_effects as trial
        for uid, sid in ((4421, 36132), (3577, 26031), (4911, 29370), (3516, 29102), (4995, 29464)):
            for muted in (True, False):
                with self.subTest(sid=sid, muted=muted):
                    b, c = self.mark(uid, sid, muted=muted)
                    u, v = c.user, c.target
                    if not muted:
                        self.assertTrue(b.purge(u))
                    before = u.stages.copy()
                    trial.used(b, Cast(u, v, next(m for m in u.skills.values() if m.attack), True))
                    trial.turn_end(b, u, v)
                    self.assertEqual(u.stages, before)
                    self.assertFalse(v.status or v.down or u.attempts)
                    self.assertEqual(v.hp, v.maxhp)


class TrialStarConversionV4(TestCase):
    def battle(self, uid, recorded):
        # 蓓丽安特 records the highest resistance even on the bench.
        team = [dict(uid=2724, panel={'hp': 1500}), dict(uid=4643, resist={recorded: 1})]
        b = Battle([uid], team, experimental=True, rules_version=2)
        b.rules_version = 4
        self.assertEqual(b.party[1]['星执'], recorded)
        return b, b.front(0), b.front(1)

    def test_1138_and_1398_attempt_the_second_status_once_after_conversion(self):
        for uid, sid, primary, fallback in ((4355, 35797, '疲惫', '混乱'), (4644, 37354, '麻痹', '疲惫')):
            with self.subTest(sid=sid):
                b, u, v = self.battle(uid, primary)
                if sid == 35797:
                    v.give('增伤', 2)
                else:
                    v.stages['atk'] = 1
                v.status[primary] = v.turn+2
                before = v.status.copy()
                b.execute(u, sid, True)
                self.assertEqual(v.status, before | {'星赐': v.turn+3, fallback: v.turn+1})
                self.assertEqual(u.attempts, [(primary, 1), (fallback, 1)])

    def test_1111_and_1756_keep_the_conversion_and_grant_the_failure_reward(self):
        for uid, sid, status in ((3847, 38455, '神游'), (4761, 37930, '睡眠')):
            with self.subTest(sid=sid):
                b, u, v = self.battle(uid, status)
                v.give('增伤', 2)
                self.assertFalse(v.status)
                b.execute(u, sid, True)
                self.assertFalse(v.value('增伤'))
                self.assertEqual(v.status, {'星赐': v.turn+3})
                self.assertEqual(u.attempts, [(status, 1)])
                if sid == 38455:
                    self.assertFalse(u.value('额外增伤'))
                    u.turn += 1
                    self.assertEqual(u.value('额外增伤'), 1)
                else:
                    self.assertEqual(v.charges['封属'], 1)

    def test_1255_distinguishes_a_new_conversion_from_an_old_star(self):
        for recorded, prior, expected, loss in (
                ('失明', {}, {'星赐': 4}, 500),
                ('失明', {'失明': 3, '星赐': 2}, {'失明': 3, '星赐': 4}, 500),
                ('失明', {'星赐': 5}, {'星赐': 5}, 500),
                ('害怕', {'星赐': 4}, {'星赐': 4, '失明': 2}, 0)):
            with self.subTest(recorded=recorded, prior=prior):
                b, u, v = self.battle(3577, recorded)
                v.status.update(prior)
                b.execute(u, 26031, True)
                self.assertEqual(v.status, expected)
                self.assertEqual(u.attempts, [('失明', 1)])
                self.assertEqual(v.maxhp-v.hp, loss)

    def test_1040_converted_at_verdict_grants_one_boost_without_a_second_roll(self):
        from pvp import trial_effects as trial
        b, u, v = self.battle(3577, '疲惫')
        c = b.execute(u, 31847, True)
        self.assertTrue(v.hp)
        self.assertFalse(v.status or u.up)
        with patch.object(b.rng, 'random', return_value=.79) as draw:
            trial.verdict(b, c, False)
        draw.assert_called_once_with()
        self.assertEqual(v.status, {'星赐': v.turn+4})
        self.assertEqual(u.attempts, [('疲惫', 1)])
        self.assertEqual(set(u.stages.values()), {1})


class TrialPurgeV4(TestCase):
    # Both 霍德尔 moves use 1400. Only 安魂引 is in the default loadout.
    sources = ((3741, 26430, 3, '疲惫'), (3941, 26921, 3, '害怕'), (3941, 28668, 3, '害怕'),
               (4633, 28700, 4, '感染'), (4644, 28725, 3, '麻痹'))
    key = '消回合反制'

    def test_1400_engine_dispatch_uses_only_active_markers_in_supported_rules(self):
        from pvp.state import CURRENT_RULES
        for version in range(1, min(4, CURRENT_RULES)+1):
            for case in ('active', 'pending', 'locked', 'expired', 'switch'):
                with self.subTest(version=version, case=case):
                    b = Battle([4633, 4358], [2724], experimental=True, rules_version=version,
                               audit=True, seed=1)
                    u, v = b.front(0), b.front(1)
                    v.acted = case == 'pending'
                    b.resolve_hit(Cast(u, v, u.skills[28700], not v.acted))
                    self.assertEqual(self.key in u.effects, version == 4)
                    if case == 'locked':
                        u.give('锁回合', 1)
                        self.assertFalse(b.purge(u))
                    elif case == 'expired':
                        u.turn += 4
                        u.reset_turn()
                        self.assertNotIn(self.key, u.effects)
                    elif case == 'switch':
                        b.switch(0, 1)
                    else:
                        b.purge(u)
                    fired = version == 4 and case == 'active'
                    self.assertEqual('感染' in v.status, fired)
                    rules = [r for r in b.ledger.report(b)['rules'] if r['name'] == '试验·消回合反制']
                    self.assertEqual([r['source_skill'] for r in rules], [28700] if fired else [])

    def test_1400_rejects_bad_source_rows_even_if_the_move_is_equipped(self):
        from pvp import trial_effects as trial
        b, u, v = self.cast(4633, 28700)
        trial._plan.cache_clear()
        self.addCleanup(trial._plan.cache_clear)
        rows = [[1400, [3, 100, 7]], [1400, [4, 100]], [1400, [4, 0, 27]], [1400, [4, 100, 15]]]
        with patch.dict(references()['skills'], {'28700': rows}):
            self.assertEqual(trial.covered(28700, rules_version=4), (False,)*len(rows))
            trial.on_purge(b, u, v, {self.key: 28700})
            self.assertFalse(u.attempts or v.status)

    def test_1400_standard_rain_still_freezes_once_in_both_pools(self):
        from pvp.state import CURRENT_RULES
        for version in range(1, min(4, CURRENT_RULES)+1):
            for experimental in (False, True):
                b = Battle([4422], [4422], experimental=experimental, rules_version=version, seed=1)
                u, v = b.front(0), b.front(1)
                b.resolve_hit(Cast(u, v, u.skills[28090], True))
                self.assertTrue(u.value('大雨'))
                self.assertNotIn(self.key, u.effects)
                u.attempts.clear()
                v.status.clear()
                self.assertTrue(b.purge(u))
                self.assertFalse(b.purge(u))
                self.assertEqual(u.attempts, [('冰封', 1)])
                self.assertEqual(v.status, {'冰封': v.turn+1})

    @staticmethod
    def cast(uid, sid, *, version=4, acted=False, muted=False):
        from pvp.catalog import loadout
        moves = [26921 if m.id == 28668 and sid == 26921 else m.id
                 for m in loadout(uid, experimental=True)]
        b = Battle([dict(uid=uid, moves=moves)], [2724, 4358], experimental=True, rules_version=2, audit=True)
        b.rules_version = version
        u, v = b.front(0), b.front(1)
        v.acted = acted
        b.resolve_hit(Cast(u, v, u.skills[sid], not acted, hit_muted=muted))
        return b, u, v

    def test_1400_hit_marks_the_equipped_source_and_defers_after_the_foe_acted(self):
        for uid, sid, turns, _ in self.sources:
            for acted in (False, True):
                with self.subTest(sid=sid, acted=acted):
                    _, u, v = self.cast(uid, sid, acted=acted)
                    marker = u.effects[self.key]
                    start = u.turn+int(acted)
                    self.assertEqual((marker.value, marker.start, marker.stop), (sid, start, start+turns))
                    self.assertTrue(marker.removable)
                    self.assertFalse(v.status or u.attempts)

    def test_1400_one_purge_uses_removed_values_once_after_all_markers_are_gone(self):
        from pvp import trial_effects as trial
        for uid, sid, _, status in self.sources:
            with self.subTest(sid=sid):
                b, u, v = self.cast(uid, sid)
                u.give('必暴', 2)
                removed = {k: e.value for k, e in u.effects.items() if e.removable and u.value(k)}
                self.assertEqual(removed[self.key], sid)
                for key in removed:
                    del u.effects[key]
                trial.on_purge(b, u, v, removed)
                self.assertEqual(u.attempts, [(status, 1)])
                self.assertEqual(v.status, {status: v.turn+1})
                entry, = (r for r in b.ledger.report(b)['rules'] if r['name'] == '试验·消回合反制')
                self.assertEqual(entry['source_skill'], sid)
                args, = (a for eid, a in references()['skills'][str(sid)] if eid == 1400)
                self.assertEqual(entry['seerapi'], [dict(effect_id=1400, args=args)])
                self.assertTrue(entry['triggered'])

    def test_1400_single_immunity_blocks_the_counter_without_a_retry(self):
        from pvp import trial_effects as trial
        b, u, v = self.cast(4633, 28700)
        removed = {self.key: u.effects.pop(self.key).value, '弹控': u.effects.pop('弹控').value}
        v.charges['免异常'] = 1
        trial.on_purge(b, u, v, removed)
        self.assertEqual(u.attempts, [('感染', 1)])
        self.assertFalse(v.status or v.charges['免异常'])

    def test_1400_skips_muted_hits_and_does_not_upgrade_older_rules(self):
        from pvp import trial_effects as trial
        for version in (1, 2, 3, 4):
            with self.subTest(version=version):
                b, u, v = self.cast(4644, 28725, version=version, muted=version == 4)
                self.assertNotIn(self.key, u.effects)
                if version < 4:
                    trial.on_purge(b, u, v, {self.key: 28725})
                self.assertFalse(u.attempts or v.status)

    def test_1400_rejects_unrelated_markers_and_unverified_sources(self):
        from pvp import trial_effects as trial
        b, u, v = self.cast(3941, 28668)
        u.effects.clear()
        for removed in ({}, {'大雨': 28668}, {self.key: 26921}, {self.key: 28700},
                        {self.key: 37239}, {self.key: '28668'}, {self.key: 28668.0}):
            with self.subTest(removed=removed):
                trial.on_purge(b, u, v, removed)
                self.assertFalse(u.attempts or v.status)

    def test_1400_never_targets_the_user_or_bench_or_replays_standard_rain(self):
        from pvp import trial_effects as trial
        b, u, v = self.cast(3741, 26430)
        removed = {self.key: u.effects.pop(self.key).value}
        for wrong in (u, b.teams[1][1]):
            trial.on_purge(b, u, wrong, removed)
            self.assertFalse(u.attempts or wrong.status or v.status)
        b = Battle([4422], [2724], experimental=True, rules_version=2)
        b.rules_version = 4
        u, v = b.front(0), b.front(1)
        trial.on_purge(b, u, v, {'大雨': 1, self.key: 28090})
        self.assertFalse(u.attempts or v.status)


class TrialHitGrantsV5(TestCase):
    # owner, move, raw arguments. Only 19230 occupies the dedicated fifth slot.
    rows = {
        886: ((4586, 28530, 30), (4186, 27497, 45), (4186, 29188, 50),
              (4288, 27755, 45), (3022, 24717, 45)),
        883: ((4186, 34898, 10, 30), (4288, 35441, 20, 40), (3022, 19230, 13, 52)),
        816: ((4995, 29463, 1), (4605, 37134, 1), (4186, 27496, 1),
              (3507, 25848, 1), (3940, 26919, 1), (3940, 29135, 2)),
    }
    hooks = {886: 'grant_next_ignore_defense', 883: 'reduce_next_entry_hp', 816: 'grant_attack_reflect'}

    @staticmethod
    def cast(uid, sid, version=5, *, first=True, bench=(), **flags):
        from pvp.catalog import loadout
        moves = [m.id for m in loadout(uid, experimental=True)]
        if sid not in moves:
            source = next(m for m in data(experimental=True)[uid]['skills'] if m['id'] == sid)
            moves[4 if source['fifth'] else 1] = sid
        b = Battle([dict(uid=uid, moves=moves, panel={'hp': 1500}), *bench],
                   [dict(uid=2724, panel={'hp': 3000}), dict(uid=4358, panel={'hp': 1000})],
                   # Isolate the selected clause from 128's entry immunity and
                   # the attacker's opening buffs, then resolve at its own version.
                   experimental=True, rules_version=min(version, 4), audit=True)
        b.rules_version = version
        u = b.front(0)
        return b, Cast(u, b.front(1), u.skills[sid], first, power=u.skills[sid].power, **flags)

    def test_grants_and_entry_caps_with_the_supported_engine(self):
        from pvp.state import CURRENT_RULES
        for version in range(4, min(5, CURRENT_RULES)+1):
            for eid, sources in self.rows.items():
                for uid, sid, *args in sources:
                    with self.subTest(version=version, sid=sid):
                        b, c = self.cast(uid, sid, version, bench=(3432,))
                        b.resolve_hit(c)
                        rows = [r['triggered'] for r in b.ledger.report(b)['rules']
                                if r['name'] == '试验·命中' and
                                r.get('seerapi') == [dict(effect_id=eid, args=args)]]
                        self.assertEqual(rows, [True] if version == 5 else [])
                        if eid == 883:
                            percent, cap = args
                            for _ in range(cap//percent):
                                b.resolve_hit(c)
                            self.assertEqual(b.teams[1][1].maxhp, 1000)
                            b.switch(1, 1)
                            self.assertEqual(b.front(1).maxhp, 1000-10*cap if version == 5 else 1000)
                        else:
                            key = '下次忽略双防' if eid == 886 else '免伤反真'
                            self.assertEqual(c.user.charges[key], args[0] if version == 5 else 0)
                            b.switch(0, 1)
                            self.assertFalse(c.user.charges[key] or b.front(0).charges[key])

    def test_observed_sources_dispatch_once_on_hit_with_the_original_arguments(self):
        from pvp import registry, trial_effects as trial
        from pvp.terms import trigger_tag
        for eid, sources in self.rows.items():
            self.assertEqual(trigger_tag(eid), 'iconHit')
            for uid, sid, *args in sources:
                with self.subTest(sid=sid, eid=eid):
                    b, c = self.cast(uid, sid)
                    self.assertEqual(c.move.fifth, sid == 19230)
                    self.assertEqual(c.move.attack, eid == 883 or sid == 37134)
                    index = references()['skills'][str(sid)].index([eid, args])
                    self.assertEqual([trial.covered(sid, rules_version=n)[index] for n in range(1, 6)],
                                     [False, False, False, False, True])
                    target = c.target if eid == 883 else c.user
                    with patch.object(b, self.hooks[eid], create=True, return_value=True) as grant:
                        if c.move.attack:
                            registry.prepare(b, c)
                        grant.assert_not_called()
                        b.resolve_hit(c)
                        grant.assert_called_once_with(target, *args)
                        trial.used(b, c)
                        trial.verdict(b, c, False)
                        grant.assert_called_once_with(target, *args)

    def test_older_versions_suppression_and_bypass(self):
        for eid, (uid, sid, *args) in ((886, self.rows[886][0]), (883, self.rows[883][-1]),
                                      (816, self.rows[816][-1])):
            with self.subTest(eid=eid):
                for version in range(1, 5):
                    b, c = self.cast(uid, sid, version)
                    with patch.object(b, self.hooks[eid], create=True) as grant:
                        b.resolve_hit(c)
                        grant.assert_not_called()
                for flag in ('invalid', 'missed', 'hit_muted'):
                    b, c = self.cast(uid, sid, **{flag: True})
                    with patch.object(b, self.hooks[eid], create=True) as grant:
                        b.resolve_hit(c)
                        grant.assert_not_called()
                b, c = self.cast(uid, sid, hit_muted=True, bypass=True)
                with patch.object(b, self.hooks[eid], create=True, return_value=True) as grant:
                    b.resolve_hit(c)
                    grant.assert_called_once_with(c.target if eid == 883 else c.user, *args)

    def test_37742_remains_skipped_even_with_the_next_entry_hook(self):
        from pvp.trial import missing, skill_note
        self.assertEqual(references()['skills']['37742'], [[883, [20, 100]]])
        for version in (4, 5):
            b, c = self.cast(4712, 37742, version)
            with patch.object(b, self.hooks[883], create=True) as grant:
                b.resolve_hit(c)
                grant.assert_not_called()
            self.assertEqual(missing(4712, 37742, rules_version=version), ('883',))
            self.assertIn('883', skill_note(4712, 37742, rules_version=version))

    def test_engine_decline_is_audited_without_retrying_or_claiming_success(self):
        for eid, sources in self.rows.items():
            uid, sid, *args = sources[0]
            with self.subTest(eid=eid):
                b, c = self.cast(uid, sid)
                with patch.object(b, self.hooks[eid], create=True, return_value=False) as grant:
                    b.resolve_hit(c)
                grant.assert_called_once_with(c.target if eid == 883 else c.user, *args)
                row, = (r for r in b.ledger.report(b)['rules']
                        if r.get('seerapi') == [dict(effect_id=eid, args=args)])
                self.assertFalse(row['triggered'])

    def test_malformed_unreviewed_or_inherent_rows_never_grant(self):
        from pvp import trial_effects as trial
        self.addCleanup(trial._plan.cache_clear)
        for eid, bad in ((886, [[35], [30, 1], [False]]), (883, [[10, 40], [100, 20], [20]]),
                         (816, [[0], [3], [True]])):
            uid, sid, *args = self.rows[eid][0]
            for tag, variants in (('iconHit', bad), ('iconInherent', [args])):
                with self.subTest(eid=eid, tag=tag):
                    b, c = self.cast(uid, sid)
                    trial._plan.cache_clear()
                    rows = [[eid, a] for a in variants]
                    with patch.dict(references()['skills'], {str(sid): rows}), \
                            patch.object(trial, 'trigger_tag', return_value=tag), \
                            patch.object(b, self.hooks[eid], create=True) as grant:
                        self.assertEqual(trial.covered(sid, rules_version=5), (False,)*len(rows))
                        b.resolve_hit(c)
                        grant.assert_not_called()


class TrialAttackPhasesV5(TestCase):
    cast = staticmethod(TrialHitGrantsV5.cast)

    def test_66_waits_for_a_ko_and_respects_anti_healing_and_the_hp_cap(self):
        from pvp import trial_effects as trial
        for uid, sid, divisor in ((4902, 10771, 3), (3637, 12221, 5), (4468, 36389, 3)):
            with self.subTest(sid=sid):
                b, c = self.cast(uid, sid)
                u = c.user
                u.hp = 100
                b.resolve_hit(c)
                self.assertEqual(u.hp, 100)
                trial.verdict(b, c, False)
                self.assertEqual(u.hp, 100)
                u.give('禁疗', 1)
                trial.verdict(b, c, True)
                self.assertEqual(u.hp, 100)
                u.turn += 1
                trial.verdict(b, c, True)
                self.assertEqual(u.hp, 100+u.maxhp//divisor)
                u.hp = u.maxhp-1
                trial.verdict(b, c, True)
                self.assertEqual(u.hp, u.maxhp)

    def test_920_non_ko_grants_ordinary_damage_only_for_the_next_turn(self):
        from pvp import trial_effects as trial
        for uid, sid, bonus in ((4800, 38101, .65), (4921, 38452, 1), (3406, 30949, 1)):
            with self.subTest(sid=sid):
                b, c = self.cast(uid, sid)
                u = c.user
                trial.verdict(b, c, True)
                self.assertNotIn('增伤', u.effects)
                trial.verdict(b, c, False)
                for expected in (0, bonus, 0):
                    self.assertEqual((u.value('增伤'), u.value('额外增伤')), (expected, 0))
                    u.turn += 1
                trial.verdict(b, c, False)
                b.purge(u)
                u.turn += 1
                self.assertFalse(u.value('增伤'))

    def test_964_only_doubles_positive_user_stages_after_non_ko(self):
        from pvp import trial_effects as trial
        for uid, sid in ((4186, 38148), (4765, 37908), (3437, 31117)):
            with self.subTest(sid=sid):
                b, c = self.cast(uid, sid)
                u, v = c.user, c.target
                u.stages.update(atk=2, spe=-1, acc=5)
                v.stages['def'] = 3
                before = u.stages.copy()
                trial.verdict(b, c, True)
                self.assertEqual(u.stages, before)
                trial.verdict(b, c, False)
                self.assertEqual(u.stages, before | {'atk': 4, 'acc': 6})
                self.assertEqual(v.stages['def'], 3)

    def test_66_920_and_964_skip_older_rules_and_suppressed_hits(self):
        from pvp import trial_effects as trial
        for uid, sid, ko in ((4902, 10771, True), (4800, 38101, False), (4186, 38148, False)):
            for version, flags in ((4, {}), (5, dict(hit_muted=True)), (5, dict(missed=True)),
                                   (5, dict(invalid=True))):
                with self.subTest(sid=sid, version=version, flags=flags):
                    b, c = self.cast(uid, sid, version, **flags)
                    u = c.user
                    u.hp, u.stages['atk'] = 100, 2
                    trial.verdict(b, c, ko)
                    self.assertEqual((u.hp, u.stages['atk']), (100, 2))
                    self.assertNotIn('增伤', u.effects)

    def test_1395_first_move_crit_is_inherent_and_never_cancels_other_crits(self):
        from pvp import registry, trial_effects as trial
        for uid, sid in ((4126, 34599), (4800, 38088)):
            for version, first, muted, prior in ((4, True, False, False), (5, True, False, False),
                                                  (5, True, True, False), (5, False, False, False),
                                                  (5, False, False, True)):
                with self.subTest(sid=sid, version=version, first=first, muted=muted, prior=prior):
                    b, c = self.cast(uid, sid, version, first=first, hit_muted=muted, crit=prior)
                    self.assertEqual(trial.has(sid, 1395, rules_version=version), version == 5)
                    registry.prepare(b, c)
                    self.assertEqual(c.crit, prior or (version == 5 and first))

    def test_842_986_1439_and_1021_multiply_damage_without_changing_power(self):
        from pvp import registry, trial_souls
        cases = {842: ((4853, 38212, 150), (4532, 36569, 75), (4502, 36569, 75), (4532, 36746, 100)),
                 986: ((4808, 32457, 50), (4622, 37219, 30), (3237, 30133, 50)),
                 1439: ((4358, 35814, 50), (4329, 35664, 100), (4275, 35376, 100)),
                 1021: ((4258, 35283, 50), (3994, 33953, 100), (3994, 38678, 100))}
        for eid, sources in cases.items():
            for uid, sid, percent in sources:
                for version, active, muted in ((4, True, False), (5, False, False),
                                               (5, True, False), (5, True, True)):
                    with self.subTest(sid=sid, uid=uid, version=version, active=active, muted=muted):
                        b, c = self.cast(uid, sid, version, first=active if eid == 986 else False,
                                         hit_muted=muted, multiplier=1.25)
                        if eid == 842:
                            c.user.stages.update(spe=2 if active else 0, atk=-1)
                        elif eid == 1439:
                            c.target.stages.update(acc=-2 if active else 0, atk=1)
                        elif eid == 1021:
                            c.target.stages.update(atk=0 if active else 1, spe=-1)
                        # 杰特洛 can have a separate soul multiplier.
                        with patch.object(trial_souls, 'prepare'):
                            registry.prepare(b, c)
                        factor = 1+percent/100 if version == 5 and active and not muted else 1
                        self.assertAlmostEqual(c.multiplier, 1.25*factor)
                        self.assertEqual(c.power, c.move.power)

    def test_1959_does_not_freeze_before_a_critical_strike_is_invalidated(self):
        from pvp.trial import missing
        for version in (4, 5):
            b = Battle([dict(uid=4942, panel={'hp': 3000, 'spe': 100})],
                       [dict(uid=3524, panel={'hp': 3000, 'spe': 300}), 3311, 3378, 2724],
                       experimental=True, seed=31, rules_version=4)
            b.rules_version = version
            log = b.step(38524, 29142)
            self.assertTrue(any('技能无效' in line for line in log))
            self.assertFalse(b.front(1).status)
            self.assertIn('禁换', b.front(1).effects)  # 2280 still applies.
            self.assertEqual('1959' in missing(4942, 38524, rules_version=version), version < 5)

    def test_1959_preserves_new_sleep_after_clearing_the_old_sleep(self):
        from pvp.state import CURRENT_RULES
        for version in range(4, min(5, CURRENT_RULES)+1):
            b, c = self.cast(4329, 36696, version)
            c.target.give('增伤', 2)
            c.target.status['睡眠'] = 100
            attack = b.execute(c.user, c.id, True)
            self.assertFalse(attack.invalid)
            self.assertEqual(bool(c.target.value('增伤')), version < 5)
            self.assertEqual(c.user.attempts, [('睡眠', 1)] if version == 5 else [])
            self.assertEqual(c.target.status.get('睡眠'), c.target.turn+1 if version == 5 else None)


class TrialHitRosterV5(TestCase):
    cast = staticmethod(TrialHitGrantsV5.cast)

    def test_22_uses_the_three_turn_duration_at_param_18_index_two(self):
        for uid, sid, pct in ((4355, 16769, 35), (4000, 14899, 30), (5000, 20499, 100)):
            for acted, immune, roll in ((False, False, pct-1), (True, False, pct-1),
                                       (False, False, pct), (False, True, 0)):
                with self.subTest(sid=sid, acted=acted, immune=immune, roll=roll):
                    b, c = self.cast(uid, sid)
                    v = c.target
                    v.acted = acted
                    v.charges['免异常'] = int(immune)
                    with patch.object(b.rng, 'random', return_value=min(.999, roll/100)):
                        b.resolve_hit(c)
                    self.assertEqual(c.user.attempts, [('疲惫', 3)])
                    success = not immune and (pct == 100 or roll < pct)
                    self.assertEqual(v.status.get('疲惫'), v.turn+3+acted if success else None)

    def test_481_affects_only_attacks_starting_next_turn(self):
        for uid, sid, turns, bonus in ((13311, 23687, 2, 1), (4840, 24001, 1, 1), (3532, 24508, 2, 2)):
            with self.subTest(sid=sid):
                b, c = self.cast(uid, sid)
                u = c.user
                attack = next(mid for mid, m in u.skills.items() if m.attack)
                prior, status = b.priority(0, attack), b.priority(0, sid)
                b.resolve_hit(c)
                for delta in (0, *([bonus]*turns), 0):
                    self.assertEqual((b.priority(0, attack), b.priority(0, sid)), (prior+delta, status))
                    u.turn += 1
                b.resolve_hit(c)
                b.purge(u)
                u.turn += 1
                self.assertEqual(b.priority(0, attack), prior)

    def test_901_boosts_exact_stages_only_after_successful_purge(self):
        cases = ((3740, 19861, (2, 0, 0, 0, 0, 0)), (3941, 37239, (0, 1, 2, 1, 2, 1)),
                 (4344, 35740, (0, 2, 0, 2, 0, 0)))
        for uid, sid, vector in cases:
            for case in ('active', 'empty', 'locked', 'blocked'):
                with self.subTest(sid=sid, case=case):
                    b, c = self.cast(uid, sid)
                    u, v = c.user, c.target
                    if case != 'empty':
                        v.give('增伤', 2)
                    if case == 'locked':
                        v.give('锁回合', 1)
                    if case == 'blocked':
                        u.give('禁止强化', 1)
                    b.resolve_hit(c)
                    self.assertEqual(bool(v.value('增伤')), case == 'locked')
                    self.assertEqual(tuple(u.stages.values()), vector if case == 'active' else (0,)*6)

    def test_626_randomly_boosts_distinct_stages_and_respects_boost_block(self):
        for sid, count in ((30906, 3), (30928, 3), (31114, 4)):
            with self.subTest(sid=sid):
                samples = set()
                for seed in range(4):
                    b, c = self.cast(3437, sid)
                    b.rng.seed(seed)
                    b.resolve_hit(c)
                    stages = tuple(c.user.stages.values())
                    self.assertEqual(sorted(stages), [0]*(6-count)+[1]*count)
                    samples.add(stages)
                self.assertGreater(len(samples), 1)
                b, c = self.cast(3437, sid)
                c.user.give('禁止强化', 1)
                b.resolve_hit(c)
                self.assertFalse(c.user.up)

    def roster(self, uid, sid, **flags):
        b, c = self.cast(uid, sid, bench=(4950, 4355, 4510, 4605, 4422), **flags)
        u, pair, pending, fallen, other, gone = b.teams[0]
        pair.hp = pending.hp = 0  # A living reserve counts once. A pending KO counts neither way.
        for ally in (fallen, other, gone):
            ally.hp, ally.out = 0, True
        gone.memory['消逝'] = 1
        u.hp, u.shield, u.cover = 100, 11, 17
        return b, c

    def test_2245_adds_to_existing_shield_and_cover_per_fallen_slot(self):
        for uid, sid, amount in ((4800, 38103, 65), (4706, 37647, 80), (4706, 37835, 100)):
            with self.subTest(sid=sid):
                b, c = self.roster(uid, sid)
                b.resolve_hit(c)
                self.assertEqual((c.user.shield, c.user.cover), (11+2*amount, 17+2*amount))
                b, c = self.cast(uid, sid)
                b.resolve_hit(c)
                self.assertEqual((c.user.shield, c.user.cover), (0, 0))

    def test_1305_living_heal_and_fallen_fixed_damage_are_independent(self):
        for uid, sid, heal, damage in ((4677, 28836, 100, 100), (3550, 31581, 100, 100), (4600, 37122, 120, 80)):
            for case in ('both', 'anti_heal', 'immune', 'all_alive'):
                with self.subTest(sid=sid, case=case):
                    if case == 'all_alive':
                        b, c = self.cast(uid, sid, bench=(4950, 4355))
                        c.user.hp = 100
                    else:
                        b, c = self.roster(uid, sid)
                    u, v = c.user, c.target
                    if case == 'anti_heal':
                        u.give('禁疗', 1)
                    if case == 'immune':
                        v.give('免固定', 1)
                    b.resolve_hit(c)
                    living = 3 if case == 'all_alive' else 2
                    self.assertEqual(u.hp, 100 if case == 'anti_heal' else 100+living*heal)
                    self.assertEqual(v.maxhp-v.hp, 0 if case in ('immune', 'all_alive') else 2*damage)

    def test_older_rules_and_muted_hits_skip_all_six_effects(self):
        for uid, sid in ((5000, 20499), (3532, 24508), (3941, 37239), (3437, 31114),
                         (4706, 37647), (4600, 37122)):
            for version in (4, 5):
                with self.subTest(sid=sid, version=version):
                    b, c = self.roster(uid, sid, version=version, hit_muted=version == 5)
                    u, v = c.user, c.target
                    v.give('增伤', 1)
                    b.resolve_hit(c)
                    self.assertTrue(v.value('增伤'))
                    self.assertFalse(u.up or u.attempts or '攻击先制' in u.effects)
                    self.assertEqual((u.hp, u.shield, u.cover, v.hp), (100, 11, 17, v.maxhp))


class TrialPresetChainsV5(TestCase):
    """Default moves with conditional clauses. Compare live state, not only coverage."""
    cast = staticmethod(TrialHitGrantsV5.cast)

    def test_only_observed_trial_clauses_are_enabled(self):
        from pvp import trial_effects as trial
        from pvp.terms import trigger_tag, trial_table
        from pvp.catalog import DEFAULT
        counts = {1117: 1, 2192: 1, 2242: 2, 709: 2, 803: 2, 945: 1, 955: 1, 995: 1,
                  1012: 2, 1034: 1, 1114: 2, 1207: 2, 1219: 2, 1347: 2, 1414: 3,
                  1451: 2, 1490: 3, 1669: 3, 1688: 2, 1771: 2, 1799: 2, 2034: 2,
                  2093: 3, 2096: 1, 2098: 2, 2274: 1}
        moves = {sid for key, pet in trial_table(ranked_only=True)['pets'].items() if int(key) not in DEFAULT
                 for sid, *_ in pet['moves']}
        seen = dict.fromkeys(counts, 0)
        for sid in sorted(moves):
            for i, (eid, _) in enumerate(references()['skills'][str(sid)]):
                if eid not in counts:
                    continue
                with self.subTest(sid=sid, eid=eid):
                    seen[eid] += 1
                    inherent = eid in (1117, 2192, 2242)
                    self.assertEqual(trigger_tag(eid), 'iconInherent' if inherent else 'iconHit')
                    self.assertEqual(trial.has(sid, eid, rules_version=5), inherent)
                    self.assertEqual([trial.covered(sid, rules_version=n)[i] for n in (5, 4, 1, 2, 3, 5)],
                                     [True, False, False, False, False, True])
        self.assertEqual(seen, counts)

    def test_1117_2192_and_2242_are_pure_skill_priority_queries(self):
        for uid, sid in ((3512, 25861), (4861, 38226), (4697, 28906), (4697, 37683)):
            with self.subTest(sid=sid):
                b, c = self.cast(uid, sid)
                u = c.user
                base = c.move.priority
                if uid == 3512:  # Soul 821's first-entry bonus is separate.
                    u.entries = 2
                for active in (True, False, True):
                    u.hp = u.maxhp//2 - int(active)
                    u.stages['def'] = -1 if active else 1
                    u.pp[sid] = c.move.pp - int(active)
                    before = b.snapshot(), b.rng.getstate()
                    for _ in range(2):
                        self.assertEqual(b.priority(0, sid), base + (2 if uid == 3512 else 1)*active)
                    self.assertEqual((b.snapshot(), b.rng.getstate()), before)
                    u.give('失先', 1)
                    self.assertEqual(b.priority(0, sid), 0)
                    u.effects.clear()
                    b.rules_version = 4
                    self.assertEqual(b.priority(0, sid), base)
                    b.rules_version = 5

    def test_2098_uses_cast_priority_not_action_order_or_newly_given_haste(self):
        for uid, sid in ((4586, 28535), (3740, 28972)):
            for priority in (-1, 0, 1):
                b, c = self.cast(uid, sid, first=priority <= 0)
                u = c.user
                u.temp['本招先制'] = priority
                b.resolve_hit(c)
                for expected in (0, 2 + (priority > 0), 2 + (priority > 0), 0):
                    self.assertEqual(u.value('先制'), expected)
                    u.turn += 1

    def test_2093_low_hp_double_drain_comes_before_blocked_heal_fallback(self):
        from pvp import trial_effects as trial
        for uid, sid in ((4586, 28535), (3407, 29361), (4942, 29445)):
            for hp, cover, loss in ((749, 0, 2000), (750, 0, 1000), (749, 1999, 1), (749, 2000, 0)):
                with self.subTest(sid=sid, hp=hp, cover=cover):
                    b, c = self.cast(uid, sid)
                    u, v = c.user, c.target
                    u.hp, v.cover, v.acted = hp, cover, True
                    u.give('禁疗', 2)
                    b.resolve_hit(c)
                    trial.used(b, c)
                    self.assertEqual((u.hp, v.maxhp-v.hp), (hp, loss))
                    self.assertFalse(v.value('受疗降低'))
                    for expected in (100, 100, 0):
                        v.turn += 1
                        self.assertEqual(v.value('受疗降低'), expected if not loss else 0)

    def test_2093_judges_the_foes_hp_after_a_revival(self):
        from pvp import trial_effects as trial
        b, c = self.cast(4586, 28535)
        u, v = c.user, c.target
        u.hp, v.hp, v.temp['无圣显'] = 100, 10, 1
        b.resolve_hit(c)
        trial.used(b, c)
        self.assertEqual((v.hp, u.hp), (v.maxhp, 110))
        self.assertEqual(v.value('受疗降低'), 100)

    def test_2093_expires_after_four_uses_and_can_be_purged(self):
        from pvp import trial_effects as trial
        for purged in (False, True):
            b, c = self.cast(4586, 28535)
            u, v = c.user, c.target
            b.resolve_hit(c)
            for index in range(5):
                if purged and index == 1:
                    b.purge(u)
                v.hp = v.maxhp
                trial.used(b, c)
                self.assertEqual(v.maxhp-v.hp, 1000 if index < (1 if purged else 4) else 0)
                u.turn += 1

    def test_945_and_2274_purge_and_restore_real_pp_including_the_spent_slot(self):
        for purge, spent, resist in ((False, 0, 0), (True, 3, 25), (False, 4, 100)):
            b, c = self.cast(4800, 29149)
            u, v = c.user, c.target
            u.hp = 100
            if purge:
                v.give('先制', 1)
            other = next(sid for sid in u.pp if sid != c.id)
            u.pp[other] -= spent
            v.resist['固定'] = resist
            # 972 has independent engine tests. Keep this assertion about 945 / 2274.
            with patch.object(b, 'grant_attack_immunity', create=True, return_value=True):
                b.execute(u, c.id, True)
                loss = (spent+1)*40*(100-resist)//100
                self.assertEqual(u.pp, {mid: m.pp for mid, m in u.skills.items()})
                self.assertEqual((u.hp, v.maxhp-v.hp), (u.maxhp if purge else 100+loss, loss))
                self.assertNotIn('先制', v.effects)
                v.hp = v.maxhp
                b.resolve_hit(c)  # Nothing to replenish when every slot is full.
                self.assertEqual(v.hp, v.maxhp)

    def test_803_failed_status_grants_both_healing_and_delayed_cap(self):
        for uid, sid, status, divisor, turns, cap in ((4762, 29047, '诅咒', 2, 3, 200),
                                                     (4861, 38226, '臣服', 3, 2, 300)):
            for immune, blocked in ((False, False), (True, False), (True, True)):
                b, c = self.cast(uid, sid)
                u, v = c.user, c.target
                u.hp, v.acted = 100, True
                if immune:
                    v.charges['免异常'] = 1
                if blocked:
                    u.give('禁疗', 1)
                b.resolve_hit(c)
                self.assertEqual(status in v.status, not immune)
                self.assertEqual(u.hp, 100 + (u.maxhp//divisor if immune and not blocked else 0))
                self.assertEqual(u.value('承伤上限'), 0)
                u.turn += turns
                self.assertEqual(u.value('承伤上限'), cap if immune else 0)
                u.turn += 1
                self.assertEqual(u.value('承伤上限'), 0)

    def test_955_requires_successful_reversal_and_drains_fixed_damage(self):
        for stage, locked in ((0, False), (-2, False), (-3, True)):
            b, c = self.cast(4853, 38172)
            u, v = c.user, c.target
            u.hp, u.stages['atk'], v.resist['固定'] = 200, stage, 25
            if locked:
                u.give('锁弱化', 1)
            b.resolve_hit(c)
            delta = 225 if stage and not locked else 0
            self.assertEqual(u.stages['atk'], stage if locked else -stage)
            self.assertEqual((u.hp, v.maxhp-v.hp), (200+delta, delta))

    def test_995_and_1219_have_independent_prerequisites_and_durations(self):
        for boosts, effects in ((True, False), (False, True), (True, True), (False, False)):
            b, c = self.cast(3512, 31502)
            u, v = c.user, c.target
            u.hp = 100
            v.stages['atk'] = int(boosts)
            if effects:
                v.give('先制', 1)
            b.resolve_hit(c)
            self.assertEqual((u.hp, v.maxhp-v.hp), (1100, 1000) if boosts else (100, 0))
            self.assertEqual(u.value('转化'), 0)
            u.turn += 1
            self.assertEqual(u.value('转化'), int(effects))
            b.damage(v, u, 30, '固定')
            self.assertEqual(u.hp, (1100 if boosts else 100) + (30 if effects else -30))
            u.turn += 1
            self.assertFalse(u.value('转化'))

    def test_1012_and_1207_steal_only_real_boosts_and_cap_each_stage(self):
        for uid, sid, double in ((4633, 37300, False), (4647, 37375, False),
                                 (4163, 34779, True), (3994, 38676, True)):
            for stage, locked in ((0, False), (2, True), (2, False)):
                with self.subTest(sid=sid, stage=stage, locked=locked):
                    b, c = self.cast(uid, sid)
                    u, v = c.user, c.target
                    v.stages.update(spe=stage, atk=-1)
                    u.stages.update(spe=3)
                    if locked:
                        v.give('锁强化', 1)
                    b.resolve_hit(c)
                    n = 0 if locked else stage
                    self.assertEqual(v.stages['spe'], stage-n)
                    self.assertEqual(u.stages['spe'], min(6, 3 + n*(1+double)))
                    self.assertEqual((v.stages['atk'], u.stages['atk']), (-1, 0))
                    # 34779 has an independent 1751 shield, even when steal fails.
                    self.assertEqual(u.shield, 400 if sid == 34779 else 300 if n and not double else 0)
                    self.assertFalse(v.value('降先制'))
                    v.turn += 1
                    self.assertEqual(v.value('降先制'), 3 if n and double else 0)

    def test_1034_and_1114_require_a_successful_purge(self):
        for uid, sid in ((4163, 34774), (3986, 33889)):
            for active, locked in ((False, False), (True, False), (True, True)):
                b, c = self.cast(uid, sid)
                u, v = c.user, c.target
                if active:
                    v.give('先制', 2)
                if locked:
                    v.give('锁回合', 1)
                before = b.rng.getstate()
                b.resolve_hit(c)
                success = active and not locked
                self.assertEqual(list(v.pp.values()).count(0), 2 if uid == 3986 and success else 0)
                self.assertEqual(before != b.rng.getstate(), uid == 3986 and success)
                self.assertFalse(u.value('免攻击'))
                u.turn += 1
                self.assertEqual(bool(u.value('免攻击')), uid == 4163 and success)
                u.turn += 1
                self.assertFalse(u.value('免攻击'))

    def test_1347_and_1771_respect_immunity_to_weakenings(self):
        for uid, sid, status, turns in ((4853, 38171, '烧伤', 0), (4000, 38420, '睡眠', 0),
                                        (4329, 35660, '', 2), (4933, 38493, '', 3)):
            for boost, immune in ((2, False), (0, False), (2, True)):
                with self.subTest(sid=sid, boost=boost, immune=immune):
                    b, c = self.cast(uid, sid)
                    v = c.target
                    v.stages['spe'] = boost
                    if immune:
                        v.give('免弱化', 3, removable=False)
                    b.resolve_hit(c)
                    expected = (0 if status else boost) if immune else -boost
                    self.assertEqual(v.stages['spe'], expected)
                    success = bool(boost and not immune)
                    self.assertEqual(status in v.status, bool(success and status))
                    self.assertEqual(bool(v.value('锁弱化')), bool(success and turns))
                    v.turn += turns
                    self.assertFalse(v.value('锁弱化'))

    def test_2034_does_not_require_two_successful_burn_rolls(self):
        for uid, sid, name in ((4853, 38171, '烧伤'), (4717, 37751, '束缚')):
            for purge, immune in ((False, False), (True, False), (True, True)):
                b, c = self.cast(uid, sid)
                u, v = c.user, c.target
                if purge:
                    v.give('增伤', 2)
                if immune:
                    v.charges['免异常'] = 1
                b.resolve_hit(c)
                applied = purge and not immune
                self.assertEqual(name in v.status, applied)
                self.assertEqual(u.value('减伤'), 0 if applied else .5)
                self.assertEqual(len(u.attempts), int(purge))

    def test_2096_immunity_to_the_attack_invalidates_all_of_it(self):
        for burn, immune in ((False, False), (True, False), (False, True)):
            b, c = self.cast(4853, 29215)
            u, v = c.user, c.target
            if burn:
                v.status['烧伤'] = 3
            if immune:
                v.give('免异常', 1)
            b.resolve_hit(c)
            self.assertEqual('焚烬' in v.status, not immune)
            self.assertEqual(bool(u.value('免攻')), burn or immune)
            self.assertFalse(u.value('免攻击'))
            v.status.clear()
            mid = next(mid for mid, m in v.skills.items() if m.attack)
            self.assertEqual(b.execute(v, mid, False).invalid, burn or immune)

    def test_1451_uses_raw_health_difference_and_equal_hp_grants_neither(self):
        for uid, sid, shield in ((4618, 28649, 300), (4647, 28735, 400)):
            for diff in (-1, 0, 1):
                b, c = self.cast(uid, sid)
                u, v = c.user, c.target
                u.hp, v.hp = 500+diff, 500
                b.resolve_hit(c)
                self.assertEqual(u.shield, shield if diff > 0 else 0)
                self.assertEqual(u.hp, 500+diff+(750 if diff < 0 else 0))

    def test_1669_living_slots_include_the_user_and_never_count_both_bodies(self):
        for uid, sid, percent in ((13311, 29503, 35), (4364, 27950, 20)):
            for extra, roll in ((0, 2*percent/100), (0, 2*percent/100-.001), (1, .99)):
                b, c = self.cast(uid, sid, bench=(4950, 4586))
                b.teams[0][2].hp = extra
                threshold = (2+extra)*percent/100
                with patch.object(b.rng, 'random', return_value=roll) as rng:
                    b.resolve_hit(c)
                    self.assertEqual(c.user.stages['atk'], 1 + (roll < threshold))
                    self.assertEqual(rng.call_count, int(threshold < 1))

    def test_1414_and_1688_remove_all_applicable_effects_before_the_reward(self):
        for uid, sid, name in ((4761, 29056, '沉默'), (4219, 27578, '烧伤'), (4921, 38450, '衰弱')):
            for active, locked in ((False, False), (True, True), (True, False)):
                b, c = self.cast(uid, sid)
                u, v = c.user, c.target
                u.hp = 100
                for p in (u, v):
                    if active:
                        p.give('减伤', 2)
                        p.stages['atk'] = 2
                    if locked:
                        p.give('锁强化', 1)
                        p.give('锁回合', 1)
                b.resolve_hit(c)
                success = active and not locked
                self.assertEqual(name in v.status, success)
                self.assertEqual(name in u.status, success and uid == 4761)
                self.assertEqual(bool(v.value('减伤')), active and locked)
                self.assertEqual(bool(v.up), active and (locked or uid == 4761))
                self.assertEqual(u.hp, 1100 if success and uid != 4761 else 100)

    def test_1490_only_checks_immunity_on_a_counter_type(self):
        from pvp.catalog import effectiveness
        for uid, sid, chance in ((4532, 36572, .5), (4502, 36572, .5), (4532, 36748, 1)):
            for counter, roll in ((False, 0), (True, .49), (True, .5)):
                b, c = self.cast(uid, sid)
                u, v = c.user, c.target
                v.element = next(p['element'] for p in data(experimental=True).values()
                                 if (effectiveness(p['element'], u.element) > 1) == counter)
                with patch.object(b.rng, 'random', return_value=roll):
                    b.resolve_hit(c)
                self.assertEqual('害怕' in v.status, counter and roll < chance)
                self.assertEqual(bool(v.value('属性命中失效')), counter and roll >= chance)

    def test_1799_only_a_failed_late_status_grants_the_attack_lock(self):
        for uid, sid, status in ((4749, 37881, '害怕'), (4921, 38452, '混乱')):
            for early, blocked in ((True, False), (False, False), (False, True)):
                b, c = self.cast(uid, sid, first=early)
                v = c.target
                if blocked:
                    v.charges['免异常'] = 1
                b.resolve_hit(c)
                self.assertEqual(status in v.status, not early and not blocked)
                self.assertEqual(v.charges['封攻'], int(not early and blocked))

    def test_709_after_ko_only_caps_positive_stages(self):
        for uid, sid in ((4163, 34778), (4421, 36131)):
            for ko, muted in ((True, False), (False, False), (True, True)):
                b, c = self.cast(uid, sid, hit_muted=muted)
                u, v = c.user, c.target
                u.stages.update(atk=4, spe=1, acc=-2)
                if ko:
                    v.hp = 0
                b.verdict(c)
                self.assertEqual((u.stages['atk'], u.stages['spe'], u.stages['acc']),
                                 (6, 2, -2) if ko and not muted else (4, 1, -2))


class TrialFormulaV5(TestCase):
    cast = staticmethod(TrialHitGrantsV5.cast)

    def test_exact_new_hit_rows_and_malformed_arguments(self):
        from pvp import trial_effects as trial
        from pvp.terms import trigger_tag
        sources = {2255: (28937,), 972: (29149, 31405), 2377: (38172, 38383),
                   882: (19230, 37324), 1103: (36572, 36748), 2100: (37203, 38162),
                   456: (19272, 24639), 1886: (28439, 28976, 29502), 921: (31661, 33205)}
        self.addCleanup(trial._plan.cache_clear)
        for eid, moves in sources.items():
            self.assertEqual(trigger_tag(eid), 'iconHit')
            for sid in moves:
                with self.subTest(sid=sid):
                    rows = references()['skills'][str(sid)]
                    i, = (i for i, (code, _) in enumerate(rows) if code == eid)
                    self.assertEqual([trial.covered(sid, rules_version=v)[i] for v in range(1, 6)],
                                     [False]*4 + [True])
                    with patch.dict(references()['skills'], {str(sid): [[eid, rows[i][1]+[123]]]}):
                        trial._plan.cache_clear()
                        self.assertEqual(trial.covered(sid, rules_version=5), (False,))
                    trial._plan.cache_clear()

    def test_2255_uses_target_type_before_the_change_ignoring_partial_names(self):
        from pvp import trial_effects as trial
        for element, dragon in (('神秘', False), ('龙', True), ('圣灵龙', True)):
            with self.subTest(element=element):
                b, c = self.cast(4712, 28937)
                v = c.target
                with patch.object(type(v), 'element', new=property(lambda _: element), create=True), patch.object(
                        b, 'override_element', create=True, return_value=element != '龙') as change:
                    c.hit_muted = True
                    trial.hit(b, c)
                    change.assert_not_called()
                    c.hit_muted = False
                    trial.hit(b, c)
                    change.assert_called_once_with(v, '龙')
                    self.assertEqual(v.charges['技能无效'], int(dragon))

    def test_972_captures_the_strict_comparison_before_healing_or_damage(self):
        from pvp import trial_effects as trial
        for uid, sid in ((4800, 29149), (3491, 31405)):
            for hp in (899, 900, 901):
                with self.subTest(sid=sid, hp=hp):
                    b, c = self.cast(uid, sid)
                    u, v = c.user, c.target
                    u.hp, v.hp = hp, 900
                    v.give('先制', 1)
                    with patch.object(b, 'grant_attack_immunity', create=True, return_value=True) as grant:
                        if c.move.attack:
                            trial.prepare(b, c)
                            v.hp = 400
                            c.damage = 500
                        trial.hit(b, c)
                        if sid == 29149:
                            self.assertEqual(u.hp, u.maxhp)
                        if hp < 900:
                            grant.assert_called_once_with(u, 1)
                        else:
                            grant.assert_not_called()
                        grant.reset_mock()
                        c.hit_muted = True
                        trial.hit(b, c)
                        grant.assert_not_called()

    def test_element_and_charge_reach_an_activated_engine(self):
        from pvp.state import CURRENT_RULES
        for version in range(4, min(5, CURRENT_RULES)+1):
            b, c = self.cast(4712, 28937, version)
            u, v = c.user, c.target
            original = v.element
            b.execute(u, c.id, True)
            self.assertEqual(v.element, '龙' if version == 5 else original)
            self.assertFalse(v.charges['技能无效'])
            b.execute(u, c.id, True)
            self.assertEqual(v.charges['技能无效'], int(version == 5))
            b.switch(1, 1)
            self.assertEqual(v.element, original)
            b, c = self.cast(4800, 29149, version)
            b.execute(c.user, c.id, True)
            self.assertEqual(c.user.charges['免攻击'], int(version == 5))
            self.assertFalse(c.user.charges['免攻'])

    def test_882_and_2377_count_stat_types_instead_of_levels(self):
        from pvp import trial_effects as trial
        for uid, sid, step, own in ((3022, 19230, 30, True), (4636, 37324, 10, True),
                                    (4853, 38172, 10, False), (4444, 38383, 30, False)):
            for muted in (True, False):
                with self.subTest(sid=sid, muted=muted):
                    b, c = self.cast(uid, sid, hit_muted=muted)
                    active = c.user if own else c.target
                    direction = 1 if own else -1
                    active.stages.update(atk=6*direction, spe=direction, acc=-direction)
                    before = c.power
                    trial.prepare(b, c)
                    self.assertEqual(c.power-before, 0 if muted else step*2)

    def test_1103_and_2100_use_enemy_boosts_and_own_shield_only(self):
        from pvp import trial_effects as trial
        for uid, sid, factor in ((4532, 36572, 1.75), (4532, 36748, 2),
                                 (4618, 37203, 2), (4840, 38162, 2)):
            for active in (False, True):
                with self.subTest(sid=sid, active=active):
                    b, c = self.cast(uid, sid)
                    c.user.cover = 500
                    c.user.shield = int(active if sid in (37203, 38162) else not active)
                    c.target.stages['def'] = 1 if not c.user.shield else -1
                    c.multiplier = 1.5
                    trial.prepare(b, c)
                    self.assertEqual(c.multiplier, 1.5*(factor if active else 1))

    def test_456_requires_positive_hp_strictly_below_threshold(self):
        from pvp import trial_effects as trial
        for uid, sid, threshold in ((3940, 19272, 280), (2987, 24639, 260)):
            for hp in (0, threshold-1, threshold, threshold+1):
                b, c = self.cast(uid, sid)
                v = c.target
                v.hp, v.shield = hp, 600
                trial.hit(b, c)
                self.assertEqual(v.hp, 0 if hp < threshold else hp)
                self.assertEqual(v.shield, 600)

    def test_1886_applies_only_after_an_active_removal_and_starts_next_turn(self):
        from pvp import trial_effects as trial
        for uid, sid, duration, ratio in ((4554, 28439, 2, .5), (4732, 28976, 2, .5),
                                         (13311, 29502, 1, 1)):
            for late in (False, True):
                b, c = self.cast(uid, sid)
                u, v = c.user, c.target
                v.acted = late
                trial.hit(b, c)
                self.assertTrue(b.purge(u))
                self.assertFalse(v.value('输出降低'))
                v.turn += 1
                self.assertEqual(v.value('输出降低'), 0 if late else ratio)
                v.turn += duration
                self.assertFalse(v.value('输出降低'))

    def test_921_rolls_once_and_keeps_the_fallback_behind_hit_validation(self):
        from pvp import trial_effects as trial
        for uid, sid, threshold in ((3541, 31661, .2), (3847, 33205, .25)):
            for roll in (threshold-.001, threshold):
                b, c = self.cast(uid, sid)
                v = c.target
                v.acted = True
                with patch.object(b.rng, 'random', return_value=roll) as draw:
                    c.hit_muted = True
                    trial.prepare(b, c)
                    draw.assert_not_called()
                    c.hit_muted = False
                    trial.prepare(b, c)
                    self.assertEqual(c.multiplier, 2 if roll < threshold else 1)
                    self.assertNotIn('封属', v.effects)
                    c.invalid = True
                    trial.hit(b, c)
                    self.assertNotIn('封属', v.effects)
                    c.invalid = False
                    trial.hit(b, c)
                    draw.assert_called_once_with()
                self.assertFalse(v.value('封属'))
                v.turn += 1
                self.assertEqual(bool(v.value('封属')), roll >= threshold)
                v.turn += 2
                self.assertFalse(v.value('封属'))
