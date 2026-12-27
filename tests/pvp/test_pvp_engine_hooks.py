"""Exercise versioned battle events independently of the skill and soul catalogues."""
import unittest
from unittest.mock import patch

from pvp import Battle, registry, trial_effects, trial_souls
from pvp.advice import fork
from pvp.catalog import loadout, skill
from pvp.state import Cast


def panel(uid, hp=12000, **options):
    return dict(uid=uid, panel={'hp': hp}, **options)


def attack_pair(uid, sid, version=5):
    moves = [m.id for m in loadout(uid, experimental=True)]
    if sid not in moves:
        moves[-1 if skill(uid, sid, experimental=True).fifth else 0] = sid
    b = Battle([dict(uid=uid, moves=moves, panel={'hp': 12000, 'atk': 401, 'spa': 301})],
               [dict(uid=2724, panel={'hp': 30000, 'def': 401, 'spd': 451})],
               experimental=True, audit=True, seed=1, rules_version=version)
    return b, b.front(0), b.front(1)


class InherentAttacks(unittest.TestCase):
    def setUp(self):
        # Even a false positive in the trial catalogue must require a matching source row.
        self.enterContext(patch.object(trial_effects, 'has',
                                       side_effect=lambda sid, eid, **kw: eid in (494, 1750, 2554, 1508)))
        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))
        self.enterContext(patch.object(trial_effects, 'prepare'))
        self.enterContext(patch.object(trial_effects, 'hit'))

    @staticmethod
    def formula(b, sid, *, bonus=False):
        u, v = b.front(0), b.front(1)
        c = Cast(u, v, u.skills[sid], True, power=70, hit_muted=True, checked_crit=True, bonus=bonus)
        b.strike(c)
        return b.ledger.report(b)['events'][-1]['formula']

    def test_494_projects_positive_defenses_only_and_never_clears_stages(self):
        for uid, mid in ((4258, 35288), (4421, 36130), (4329, 36696), (4765, 37917), (3994, 38676)):
            b, u, v = attack_pair(uid, mid)
            base = 451 if u.skills[mid].special else 401
            for stage, expected in ((2, base), (0, base), (-2, base//2)):
                v.stages.update({'def': stage, 'spd': stage, 'acc': 2, 'spe': 3})
                prev = v.stages.copy()
                self.assertEqual(self.formula(b, mid)['defense'], expected)
                self.assertEqual(v.stages, prev)

    def test_1750_preserves_positive_stages_and_applies_to_accuracy(self):
        for uid, mid, base in ((4329, 35664, 301), (3994, 38677, 401)):
            b, u, v = attack_pair(uid, mid)
            for stage, expected in ((-2, base), (0, base), (2, 2*base)):
                u.stages.update(atk=stage, spa=stage)
                self.assertEqual(self.formula(b, mid)['attack'], expected)
                self.assertEqual((u.stages['atk'], u.stages['spa']), (stage, stage))
        b, u, v = attack_pair(4329, 35664)
        u.stages.update(acc=-2, spa=-2, spe=-2)
        u.charges['命中失效'] = 1
        c = b.execute(u, 35664, True)
        self.assertTrue(c.hit_muted and not c.missed)
        self.assertEqual(c._formula['accuracy']['probability'], .97)
        self.assertEqual((c._formula['attack'], u.stage('acc'), u.stage('spe')), (301, -2, -2))

    def test_2554_sums_individually_scaled_stats_but_keeps_original_damage_type(self):
        for mid in (38492, 38493, 38494):
            b, u, v = attack_pair(4933, mid)
            u.stages.update(atk=2, spa=-2)
            first = self.formula(b, mid)
            self.assertEqual((first['attack'], first['defense']), (802+150, 451 if mid == 38493 else 401))
            u.give('强化失效', 1)
            self.assertEqual(self.formula(b, mid)['attack'], 401+150)
            self.assertEqual((u.base['atk'], u.base['spa']), (401, 301))

    def test_1508_first_only_neither_spends_nor_removes_a_guard(self):
        for uid, mid in ((4125, 34590), (4355, 35796), (4749, 37881)):
            b, u, v = attack_pair(uid, mid)
            u.give('必中', 1)
            u.charges['命中失效'] = 3
            u.charges['穿免攻'] = v.charges['免攻'] = 1
            c = b.execute(u, mid, True)
            self.assertTrue(c.pierce and c.broke_guard and c.hit_muted)
            self.assertEqual((u.charges['穿免攻'], v.charges['免攻']), (1, 1))
            self.assertTrue(b.execute(u, mid, False).pierce)
            self.assertFalse(u.charges['穿免攻'])
            self.assertTrue(b.execute(u, mid, False).blocked)
            self.assertFalse(v.charges['免攻'])

    def test_new_intrinsics_exclude_old_rules_bonus_and_missing_rows(self):
        for version in range(1, 5):
            b, u, v = attack_pair(3994, 38676, version)
            u.stages['atk'], v.stages['def'] = -2, 2
            self.assertEqual(self.formula(b, 38676)['defense'], 802)
            self.assertEqual(self.formula(b, 38677)['attack'], 200)
            b, u, v = attack_pair(4933, 38493, version)
            self.assertEqual(self.formula(b, 38493)['attack'], 301)
            b, u, v = attack_pair(4749, 37881, version)
            v.charges['免攻'] = 1
            self.assertTrue(b.execute(u, 37881, True).blocked)
        b, u, v = attack_pair(3994, 38676)
        u.stages['atk'], v.stages['def'] = -2, 2
        self.assertEqual(self.formula(b, 38676)['attack'], 200)
        self.assertEqual(self.formula(b, 38677)['defense'], 802)
        self.assertEqual(self.formula(b, 38676, bonus=True)['defense'], 802)
        with patch.object(trial_effects, 'has', return_value=False):
            self.assertEqual(self.formula(b, 38676)['defense'], 802)


class TrialSkillEvents(unittest.TestCase):
    """Supply listeners without importing any particular skill group."""

    def setUp(self):
        self.handlers = {}

        def dispatch(game, owner, phase, *args):
            self.assertTrue(owner.trial_only and game.experimental and owner.hp)
            self.assertIs(owner, game.front(owner.side))
            self.assertGreaterEqual(game.rules_version, 5)
            if phase in self.handlers:
                return self.handlers[phase](game, owner, *args)

        self.enterContext(patch.object(trial_souls, 'get_hook', return_value=None, create=True))
        self.enterContext(patch.object(trial_effects, 'events', dispatch, create=True))
        self.enterContext(patch.object(trial_effects, 'prepare'))
        self.enterContext(patch.object(trial_effects, 'hit'))
        self.enterContext(patch.multiple(trial_effects, create=True, on_opponent_use=None, damage_bonus=None))

    def test_event_gate_only_allows_live_active_trial_owners_in_new_rules(self):
        self.handlers['probe'] = lambda b, u, *payload: (u, payload)
        for version in range(1, 6):
            b = Battle([3541, 3022], [3586], experimental=True, rules_version=version)
            u, spare = b.teams[0]
            self.assertIsNone(registry.trial_event(b, b.front(1), 'probe'))
            self.assertIsNone(registry.trial_event(b, spare, 'probe'))
            self.assertEqual(registry.trial_event(b, u, 'probe', 1, 'a'),
                             (u, (1, 'a')) if version >= 5 else None)
            u.hp = 0
            self.assertIsNone(registry.trial_event(b, u, 'probe'))
        with patch.object(trial_effects, 'events', None):
            b = Battle([3541], [2724], experimental=True)
            self.assertIsNone(registry.trial_event(b, b.front(0), 'probe'))

    def test_opponent_use_once_after_pp_before_invalid_and_accuracy_checks(self):
        seen = []

        def watch(game, owner, c):
            self.assertIs(owner, c.target)
            self.assertFalse(c.missed or c.invalid)
            seen.append(('group', c.id, c.user.pp[c.id]))

        self.handlers['opponent_use'] = watch
        with patch.object(trial_effects, 'on_opponent_use',
                          side_effect=lambda b, c: seen.append(('direct', c.id, c.user.pp[c.id]))):
            for mid, reason in ((31661, 'missed'), (31663, 'invalid'), (29016, 'attribute')):
                b, u, v = attack_pair(3541, mid)
                old_pp = u.pp[mid]
                if reason == 'missed':
                    v.temp['闪避'] = 1
                if reason == 'invalid':
                    u.charges['技能无效'] = 1
                c = b.execute(u, mid, True)
                self.assertEqual((c.missed, c.invalid), (reason == 'missed', reason == 'invalid'))
                self.assertEqual(seen, [('direct', mid, old_pp-1), ('group', mid, old_pp-1)])
                seen.clear()

    def test_opponent_use_can_invalidate_the_cast_or_end_it_through_a_fall(self):
        for mode in ('invalid', 'ko', 'switch'):
            b = Battle([3541, 3586], [2724], experimental=True)
            u = b.front(0)

            def reply(game, owner, c):
                if mode == 'invalid':
                    c.invalid = True
                elif mode == 'ko':
                    game.ko(owner, c.user)
                else:
                    game.switch(c.user.side, 1)

            self.handlers['opponent_use'] = reply
            with patch.object(b, 'after_use', wraps=b.after_use) as after:
                c = b.execute(u, 31663, True)
            self.assertTrue(c.invalid)
            self.assertEqual((c.damage, after.call_count), (0, int(mode == 'invalid')))
        b, u, v = attack_pair(3541, 31663)
        self.handlers['opponent_use'] = lambda *args: self.fail('stale listener')
        with patch.object(trial_effects, 'on_opponent_use', side_effect=lambda b, c: b.ko(c.target, c.user)):
            self.assertTrue(b.execute(u, 31663, True).invalid)

    def test_no_use_event_for_unavailable_actions_or_supplementary_strikes(self):
        self.handlers['opponent_use'] = lambda *args: self.fail('not a skill use')
        b, u, v = attack_pair(3541, 31663)
        u.status['睡眠'] = u.turn+2
        self.assertIsNone(b.execute(u, 31663, True))
        u.status.clear()
        u.pp[31663] = 0
        self.assertIsNone(b.execute(u, 31663, True))
        b.strike(Cast(u, v, u.skills[31663], True, power=60, bonus=True))
        b = Battle([3541, 2724], [3577, 3022], experimental=True)
        b.step('switch:1', 'switch:1')

    def test_ordinary_damage_bonus_is_additive_before_extra_multipliers(self):
        def direct(b, c):
            c.multiplier *= 1.5
            return .25

        def group(b, u, c):
            self.assertIs(u, c.user)
            return .5 if c.crit else 0

        self.handlers['damage_bonus'] = group
        with patch.object(trial_effects, 'damage_bonus', direct):
            b, u, v = attack_pair(3541, 31663)
            u.give('增伤', 1, .25)
            u.give('额外增伤', 1, 1)
            u.give('必暴', 1)
            c = b.execute(u, 31663, True)
            self.assertTrue(c.crit)
            self.assertEqual((c.multiplier, c._formula['multiplier']), (6, 6))
            bonus = Cast(u, v, c.move, True, power=60, bonus=True)
            b.strike(bonus)
            self.assertEqual(bonus.multiplier, 2.5)

    def test_bonus_hooks_reject_negative_nonfinite_and_nonnumeric_results(self):
        for bad in (-.1, True, '1', float('nan'), float('inf')):
            self.handlers['damage_bonus'] = lambda *args: bad
            b, u, v = attack_pair(3541, 31663)
            with self.assertRaisesRegex(ValueError, '增伤'):
                b.execute(u, 31663, True)

    def test_1717_is_outgoing_attack_only_before_percent_reduction(self):
        for version in (4, 5):
            b = Battle([3586], [panel(2724)], experimental=True, rules_version=version)
            u, v = b.front(0), b.front(1)
            u.give('攻击伤害减少', 1, 80, later=True)
            v.give('减伤', 2, .5)
            self.assertEqual(b.damage(u, v, 200, '攻击'), 100)
            u.turn += 1
            self.assertEqual(b.damage(u, v, 200, '攻击'), 60 if version == 5 else 100)
            self.assertEqual(b.damage(u, v, 50, '攻击'), 0 if version == 5 else 25)
            for kind in ('固定', '百分比', '真实'):
                self.assertEqual(b.damage(u, v, 200, kind), 200)
            b.purge(u)
            self.assertEqual(b.damage(u, v, 200, '攻击'), 100)


class SoulEvents(unittest.TestCase):
    def setUp(self):
        self.hooks = {}

        def resolve(b, u, phase, *, allow_dead=False):
            if phase not in ('defeated', 'opponent_action_end', 'reflect_status',
                             'before_extra_damage', 'after_extra_damage'):
                return
            self.assertGreaterEqual(b.rules_version, 5)
            self.assertTrue(u.trial_only and (u.hp or allow_dead))
            self.assertIs(b.front(u.side), u)
            self.assertEqual(allow_dead, phase in ('defeated', 'opponent_action_end'))
            return self.hooks.get((u.soul, phase))

        self.enterContext(patch.object(trial_souls, 'get_hook', resolve, create=True))

    def test_death_grants_only_the_selected_successor_two_actual_uses(self):
        def grant(b, u, v):
            self.assertTrue(u.out and not u.hp)
            self.assertTrue(b.grant_successor_boost(u, 2, 2, 2))

        self.hooks[707, 'defeated'] = grant
        for slot, attack, attr in ((1, 31894, 26056), (2, 31663, 29016)):
            b = Battle([3389, 3586, 3541], [panel(2724)], experimental=True)
            b.ko(b.front(1), b.front(0))
            b.resolve_ko()
            self.assertEqual(b.pending, (0,))
            b.step('switch:'+str(slot), 'wait')
            u = b.front(0)
            self.assertEqual(b.priority(0, attack), u.skills[attack].priority+2)
            self.assertEqual(b.priority(0, attr), u.skills[attr].priority+2)
            u.status['束缚'] = u.turn+1
            self.assertEqual(b.priority(0, attack), 0)
            u.status.clear()
            u.status['睡眠'] = u.turn+1
            self.assertIsNone(b.execute(u, attack, True))
            u.status.clear()
            u.pp[attack] = 0
            self.assertIsNone(b.execute(u, attack, True))
            u.pp[attack] = 3
            self.assertEqual(b.execute(u, attack, True).multiplier, 2)
            self.assertEqual(b.priority(0, attr), u.skills[attr].priority+2)
            u.charges['技能无效'] = 1
            self.assertTrue(b.execute(u, attr, True).invalid)
            self.assertEqual(b.priority(0, attack), u.skills[attack].priority)
            self.assertEqual(b.execute(u, attack, True).multiplier, 1)
            self.assertFalse(b.teams[0][3-slot].charges['后继技能强化'])

    def test_successor_multi_hit_is_one_use_and_switch_ends_the_benefit(self):
        self.hooks[707, 'defeated'] = lambda b, u, v: b.grant_successor_boost(u, 2, 2, 2)
        b = Battle([3389, 4422, 3541], [panel(2724, 50000)], experimental=True, audit=True)
        b.ko(b.front(1), b.front(0))
        b.resolve_ko()
        b.step('switch:1', 'wait')
        branch = fork(b, 9)
        branch.execute(branch.front(0), 36147, True)
        self.assertEqual(branch.front(0).charges['后继技能强化'], 1)
        self.assertEqual(b.front(0).charges['后继技能强化'], 2)
        c = b.execute(b.front(0), 36147, True)
        hits = [e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击']
        self.assertEqual((c.hits, b.priority(0, 36147)), (14, 2))
        self.assertEqual([e['formula']['multiplier'] for e in hits], [2]*14)
        b.switch(0, 2)
        self.assertEqual(b.priority(0, 31663), 0)
        b.switch(0, 1)
        self.assertEqual(b.priority(0, 36147), 0)
        self.assertEqual(b.execute(b.front(0), 36147, True).multiplier, 1)

    def test_successor_grant_rejects_live_bench_old_rules_and_blocked_wishes(self):
        def reject(*args):
            self.fail('blocked death reached the trial hook')

        self.hooks[707, 'defeated'] = reject
        for version, block in ((1, None), (2, None), (3, None), (4, None), (5, '消逝'), (5, '不触发遗愿')):
            b = Battle([3389, 3022], [3586], experimental=True, rules_version=version)
            u, bench = b.teams[0]
            self.assertFalse(b.grant_successor_boost(u, 2, 2, 2))
            self.assertFalse(b.grant_successor_boost(bench, 2, 2, 2))
            if block:
                (u.memory if block == '消逝' else u.temp)[block] = 1
            b.ko(b.front(1), u)
            for args in ((True, 2, 2), (0, 2, 2), (2, -1, 2), (2, 2, 1)):
                self.assertFalse(b.grant_successor_boost(u, *args))
            b.resolve_ko()
            self.assertEqual(b.priority(0, 19229), 0)

    def test_opposing_action_end_after_skill_effects_precedes_interruption(self):
        b = Battle([3541], [3532], experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        u.give('先制', 1, 10)
        order = []

        def act(actor, mid, first):
            order.append(('act', actor.uid))
            if first:
                b.ko(actor, v)

        def revive(game, owner, actor):
            self.assertEqual((owner, actor, owner.hp, game.phase), (v, u, 0, '行动结束'))
            order.append(('restore', owner.uid))
            game.set_hp(owner, owner.maxhp, '重置')

        self.hooks[841, 'opponent_action_end'] = revive
        with patch.object(b, 'execute', act), patch.object(
                trial_effects, 'action_end', create=True,
                side_effect=lambda game, actor, foe: order.append(('end', actor.uid))):
            b.step(31663, 25916)
        self.assertEqual(order, [('act', 3541), ('end', 3541), ('restore', 3532),
                                 ('act', 3532), ('end', 3532)])
        self.assertEqual((b.done, b.turn), (False, 2))
        self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_reflected_status_can_be_immune_but_cannot_bounce_again(self):
        calls = []

        def reflect(game, owner, foe, status):
            self.assertIs(foe, game.enemy(owner))
            calls.append((owner.side, status))
            return True

        self.hooks[841, 'reflect_status'] = reflect
        b = Battle([3532], [3532], experimental=True)
        u, v = b.front(0), b.front(1)
        state = b.rng.getstate()
        self.assertFalse(b.inflict(u, v, '睡眠', 3))
        self.assertEqual(calls, [(1, '睡眠'), (0, '睡眠')])
        self.assertFalse(u.status or v.status)
        self.assertEqual((u.attempts, v.attempts), ([('睡眠', 3)], []))
        self.assertEqual(state, b.rng.getstate())

    def test_reflection_after_attempt_probability_and_existing_reflection_charges(self):
        calls = []
        self.hooks[841, 'reflect_status'] = lambda b, u, v, key: calls.append(key) or False
        b = Battle([2724], [3532], experimental=True)
        u, v = b.front(0), b.front(1)
        self.assertFalse(b.inflict(u, v, '麻痹', chance=0))
        v.charges['反弹异常'] = 1
        self.assertFalse(b.inflict(u, v, '麻痹'))
        self.assertIn('麻痹', u.status)
        self.assertTrue(b.inflict(v, v, '烧伤'))
        self.assertTrue(b.inflict(u, v, '疲惫'))
        self.assertEqual(calls, ['疲惫'])

    def test_fixed_and_percentage_reductions_after_resistance_before_cover(self):
        records = []

        def reduce(game, owner, foe, kind, amount):
            records.append(('before', owner, foe, kind, amount, owner.cover))
            return amount//2

        def respond(game, owner, foe, kind, loss):
            records.append(('after', owner, foe, kind, loss, owner.cover))

        for soul, kind in ((2052, '固定'), (2101, '百分比')):
            self.hooks[soul, 'before_extra_damage'] = reduce
            self.hooks[soul, 'after_extra_damage'] = respond
            b = Battle([2724], [panel(4866, soul=soul, resist={kind: 25})], experimental=True, audit=True)
            u, v = b.front(0), b.front(1)
            v.cover = 50
            v.give('减粉', 1, .5)
            self.assertEqual(b.damage(u, v, 800, kind), 100)
            self.assertEqual(records, [('before', v, u, kind, 300, 50), ('after', v, u, kind, 100, 0)])
            records.clear()
            hit = b.ledger.report(b)['events'][-1]
            self.assertEqual((hit['raw'], hit['adjusted'], hit['cover'], hit['loss']), (800, 150, 50, 100))

    def test_after_extra_requires_a_surviving_front_and_real_loss(self):
        records = []
        self.hooks[2101, 'after_extra_damage'] = lambda b, u, v, kind, loss: records.append((kind, loss))
        b = Battle([2724], [4866, 3586], experimental=True)
        u, v = b.front(0), b.front(1)
        v.cover = 30
        self.assertEqual(b.damage(u, v, 30, '固定'), 0)
        v.charges['转化'] = 1
        self.assertEqual(b.damage(u, v, 20, '百分比'), 0)
        for kind in ('攻击', '真实'):
            self.assertEqual(b.damage(u, v, 20, kind), 20)
        self.assertEqual(b.damage(u, v, 0, '固定'), 0)
        self.assertEqual(b.damage(u, v, 20, '固定', cast=Cast(u, v, u.skills[12011], True, bonus=True)), 20)
        b.switch(1, 1)
        b.damage(u, v, 20, '固定')
        b.switch(1, 0)
        self.assertEqual(b.damage(u, v, 20, '固定'), 20)
        b.damage(u, v, v.hp, '百分比')
        self.assertEqual(records, [('固定', 20)])

    def test_extra_reduction_never_sees_converted_true_damage_or_earlier_immunity(self):
        records = []
        self.hooks[2101, 'before_extra_damage'] = lambda b, u, v, kind, n: records.append(n) or 0
        b = Battle([3311], [4866], experimental=True)
        u, v = b.front(0), b.front(1)
        v.give('免固定', 1)
        self.assertEqual(b.damage(u, v, 20, '固定'), 0)
        self.assertEqual(b.damage(u, v, 30, '百分比'), 0)
        u.element = '神灵'
        self.assertEqual(b.damage(u, v, 40, '固定'), 40)
        self.assertEqual(records, [30])

    def test_extra_reduction_rejects_invalid_return_values(self):
        b = Battle([3586], [4866], experimental=True)
        for invalid in (True, -1, 1.5, 121):
            self.hooks[2101, 'before_extra_damage'] = lambda *args: invalid
            with self.assertRaisesRegex(ValueError, '魂印减伤'):
                b.damage(b.front(0), b.front(1), 120, '百分比')

    def test_nested_extra_reactions_use_actual_damage_and_keep_ledger_balanced(self):
        def drain_once(game, owner, foe, kind, loss):
            if not owner.temp['命中反击']:
                owner.temp['命中反击'] = 1
                game.drain(owner, foe, loss)

        self.hooks[2101, 'after_extra_damage'] = drain_once
        b = Battle([4866], [4866], experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        self.assertEqual(b.damage(u, v, 120, '固定'), 120)
        report = b.ledger.report(b)
        self.assertEqual([e['kind'] for e in report['events']], ['固定', '百分比', '百分比', '恢复', '恢复'])
        self.assertEqual((u.hp, v.hp), (u.maxhp, v.maxhp-120))
        self.assertFalse(any(e['residual'] for e in report['net']))

    def test_unavailable_hooks_and_ordinary_owners_have_no_side_effects(self):
        b = Battle([3532], [4866], experimental=True)
        with patch.object(trial_souls, 'get_hook', None):
            self.assertEqual(b.damage(b.front(0), b.front(1), 40, '固定'), 40)
            self.assertTrue(b.inflict(b.front(1), b.front(0), '睡眠'))
        for uid, version in ((3586, 5), (4866, 1), (4866, 2), (4866, 3), (4866, 4)):
            b = Battle([uid], [uid], rules_version=version, experimental=True)
            b.action_end(b.front(0))
            b.damage(b.front(0), b.front(1), 40, '固定')
            b.inflict(b.front(0), b.front(1), '睡眠')
