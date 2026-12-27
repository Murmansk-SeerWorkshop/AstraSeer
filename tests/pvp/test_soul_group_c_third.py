"""Cross-owner and engine-boundary checks for the third C group review."""
from unittest import TestCase

from pvp import soul_group_c as group, trial_souls
from pvp.engine import Battle
from pvp.state import Cast
from pvp.trace import capture


def duel(*, version=5, audit=True, side=0):
    teams = [[dict(uid=4554, soul=1764, panel={'hp': 3000}), 3507],
             [dict(uid=3311, panel={'hp': 4500}), 4950]]
    b = Battle(teams[side], teams[1-side], experimental=True, rules_version=version, audit=audit)
    return b, b.front(side), b.front(1-side)


def strike(u, v):
    return Cast(u, v, u.skills[36851], True, damage=101, power=90)


class StanceProtection(TestCase):
    def test_choice_lock_runs_before_switching_then_expires_at_new_turn(self):
        for side in (0, 1):
            b, u, old = duel(side=side)
            clocks = []

            def observe(battle, phase):
                if phase == '切换':
                    clocks.append((u.value('锁强化'), u.value('锁回合')))

            b.phase_observer = observe
            b.step(*(('switch:1', 28442) if side else (28442, 'switch:1')))
            self.assertEqual(clocks, [(1, 1)])
            self.assertIsNot(b.enemy(u), old)
            self.assertFalse(u.value('锁强化') or u.value('锁回合'))
            self.assertEqual(u.memory['形态'], 1)

    def test_lock_blocks_real_steal_and_purge_only_for_nonskill_commands(self):
        for choice in ('switch:1', 'wait', 'skill'):
            b, u, v = duel()
            command = next(iter(v.skills)) if choice == 'skill' else choice
            u.give('增伤', 2, .3)
            u.stages['atk'] = 2
            b.trigger('selected', u, 36851, command)
            if command == 'switch:1':
                b.switch(1, 1)
                v = b.front(1)
            protected = not isinstance(command, int)
            # Check a single attempt before exercising two separate removals.
            # Each central removal may itself dispatch the same callback.
            self.assertEqual(group.prevent_removal(b, u, v, '回合'), protected)
            self.assertEqual(v.memory['邪诲'], int(protected))
            self.assertEqual(b.steal(v, u), not protected)
            self.assertEqual(b.purge(u), not protected)
            self.assertEqual(u.stages['atk'], 2 if protected else 0)

    def test_lock_preserves_prior_timers_and_does_not_follow_a_forced_return(self):
        b, u, v = duel()
        u.give('锁强化', 3)
        old = u.effects['锁强化']
        u.stages['atk'] = 1
        b.trigger('selected', u, 36851, 'wait')
        self.assertIs(u.effects['锁强化'], old)
        self.assertTrue(old.removable)
        self.assertFalse(group.prevent_removal(b, u, v, '强化'))
        b.switch(0, 1, entering=True)
        b.switch(0, 0, entering=True)
        u.stages['atk'] = 2
        self.assertFalse(group.prevent_removal(b, u, v, '强化'))
        self.assertTrue(b.steal(v, u))

    def test_real_attempt_protects_positive_stages_and_one_reverse_sigil_per_event(self):
        for side in (0, 1):
            for form in (0, 1):
                b, u, v = duel(side=side)
                protect = trial_souls.get_hook(b, u, 'prevent_removal')
                u.memory['形态'] = form
                sigil = ('邪诲', '圣诰')[form]
                u.stages.update(atk=3, spa=2, spe=-1)
                v.memory[sigil] = v.memory[sigil+'已触发'] = 2
                original = u.stages.copy()
                for _ in range(2):
                    self.assertTrue(protect(b, u, v, '强化', False))
                    self.assertEqual(u.stages, original)
                    self.assertEqual((v.memory[sigil], v.memory[sigil+'已触发']), (3, 2))
                self.assertFalse(protect(b, u, v, '弱化', False))
                self.assertFalse(protect(b, u, v, '强化', True))
                self.assertEqual(b.clear_stages(u), {'atk': 3, 'spa': 2})
                self.assertEqual(u.stages['spe'], -1)
                self.assertFalse(protect(b, u, v, '强化', False))

    def test_absent_target_independent_lock_and_unknown_choice_never_award_sigil(self):
        b, u, v = duel()
        protect = group.prevent_removal
        self.assertFalse(protect(b, u, v, '回合', False))
        u.give('增伤', 2, .3)
        u.give('锁回合', 1, removable=False)
        u.give('锁强化', 1, removable=False)
        u.stages['spa'] = 1
        for kind in ('回合', '强化'):
            self.assertFalse(protect(b, u, v, kind, False))
        u.effects.pop('锁回合')
        for choice in (True, None):
            self.assertFalse(protect(b, u, v, '回合', choice))
        self.assertFalse(v.memory['邪诲'])
        self.assertTrue(protect(b, u, v, '回合', False))
        self.assertEqual((v.memory['邪诲'], u.value('增伤')), (1, .3))
        self.assertTrue(b.purge(u))
        self.assertFalse(protect(b, u, v, '回合', False))

    def test_forced_incoming_unit_without_choice_does_not_override_locked_side_choice(self):
        b, u, old = duel()
        u.stages['atk'] = 1
        old.temp['选择技能'] = True
        b.switch(1, 1, entering=True)
        v = b.front(1)
        self.assertFalse(v.temp['选择技能'])
        self.assertFalse(group.prevent_removal(b, u, v, '强化', True))
        self.assertFalse(group.prevent_removal(b, u, old, '强化', False))
        self.assertTrue(group.prevent_removal(b, u, v, '强化', False))
        self.assertEqual((old.memory['邪诲'], v.memory['邪诲']), (0, 1))

    def test_reflected_drain_ends_at_first_fatal_packet_without_regrant(self):
        for audit in (False, True):
            b, u, v = duel(audit=audit)
            b.set_hp(u, 30, '减少')
            v.give('弹粉', 1)
            v.memory['邪诲'] = 3
            u.temp['选择技能'] = True
            c = strike(u, v)
            group.marked_attack(b, v, u, c)
            group.used(b, c)
            group.marked_attack(b, v, u, c)
            self.assertEqual((u.hp, v.hp), (0, 4500))
            self.assertEqual((v.memory['邪诲已触发'], v.memory['邪诲'], v.memory['圣诰']), (1, 3, 0))
            if audit:
                trace = capture(b)
                self.assertFalse(any(row['residual'] for row in trace['net']))
                self.assertEqual(sum(e['reason'] == '弹粉反伤' for e in trace['events']), 1)

    def test_form_immunity_query_has_no_rng_or_state_side_effects(self):
        b, u, v = duel()
        for form in (0, 1):
            u.memory['形态'] = form
            before = b.snapshot(), b.rng.getstate(), capture(b)
            for name in ('睡眠', '失明', '烧伤'):
                self.assertIs(group.blocks_status(b, u, v, name), form == 0)
            self.assertEqual((b.snapshot(), b.rng.getstate(), capture(b)), before)

    def test_no_unverified_removal_guard_or_immunity_outside_scope(self):
        for version in (1, 2, 3, 4, 5):
            b, u, v = duel(version=version)
            u.stages['atk'] = 2
            if version == 5:
                b.experimental = False
            before = b.snapshot()
            self.assertFalse(group.prevent_removal(b, u, v, '强化', False))
            self.assertFalse(group.blocks_status(b, u, v, '睡眠'))
            self.assertEqual(b.snapshot(), before)
        for state in ('gone', 'departed', 'dead', 'wrong_owner', 'wrong_eid'):
            b, u, v = duel()
            if state == 'gone':
                u.memory['消逝'] = 1
            elif state == 'departed':
                b.switch(0, 1)
            elif state == 'dead':
                u.hp = 0
            elif state == 'wrong_owner':
                u.uid = 4706
            else:
                u.soul_eid += 1
            u.stages['atk'] = 2
            self.assertFalse(group.prevent_removal(b, u, v, '强化', False), state)
            self.assertFalse(group.blocks_status(b, u, v, '烧伤'), state)
            self.assertFalse(v.memory['邪诲'])


class InterruptedCast(TestCase):
    def test_interrupted_attempt_still_counts_as_use_but_never_as_a_hit(self):
        for uid in (4364, 4618, 4444):
            b = Battle([uid], [3311], experimental=True, rules_version=5)
            u, v = b.front(0), b.front(1)
            u.hp -= 300
            attack = next(m for m in v.skills.values() if m.attack)
            c = Cast(v, u, attack, True)
            b.trigger('opponent_use', u, c)
            c.interrupted = True
            c.bypass = True
            before = u.hp
            if uid == 4364:
                v.hp = 0  # A pre-impact reaction knocked out the attacker.
            group.opponent_used(b, u, c)
            self.assertEqual(u.hp, before)
            if uid == 4364:
                self.assertEqual(u.charges['群辉加护'], 1)
                self.assertNotIn('群辉待验', u.temp)
            elif uid == 4618:
                self.assertFalse(v.memory['窥目'])
            else:
                self.assertTrue(u.value('鬼祰·魑'))

    def test_no_hit_reward_even_if_bypass_is_set(self):
        for uid, mid in ((4421, 36127), (4586, 28534), (4644, 37354), (4697, 37683)):
            b = Battle([uid], [3311], experimental=True, rules_version=5)
            u, v = b.front(0), b.front(1)
            c = Cast(u, v, u.skills[mid], True)
            c.interrupted = c.bypass = True
            before = b.snapshot(), b.rng.getstate()
            group.used(b, c)
            self.assertEqual((b.snapshot(), b.rng.getstate()), before)
            self.assertFalse(u.charges['构造I'])


class DefeatInteractions(TestCase):
    def test_trace_checks_the_actual_surviving_target_after_both_damage_packets(self):
        # In builds with A/128, 2724's first two turns retain one HP. An
        # ordinary simultaneous KO is independently covered by 3507.
        for uid, turn in ((2724, 1), (2724, 2), (2724, 3), (3507, 1)):
            with self.subTest(uid=uid, turn=turn):
                b = Battle([4502, 3311, 4950], [uid, 4377, 4422], experimental=True, rules_version=5,
                           audit=True)
                u, v = b.front(0), b.front(1)
                for _ in range(1, turn):
                    b.turn += 1
                    b.start()
                v.stages.update(atk=4, spa=-2)
                survival = uid == 2724 and turn <= 2
                self.assertEqual(bool(v.value('幻影留命')), survival)
                b.damage(u, v, v.hp, '真实')
                b.damage(v, u, u.hp, '真实')
                self.assertEqual(v.hp, int(survival))
                b._defeated_at()
                self.assertEqual(v.stages['atk'], 4)
                b.resolve_ko()
                self.assertEqual(b.pending, (0,) if survival else (0, 1))
                self.assertEqual(v.stages['atk'], -4 if survival else 4)
                self.assertEqual(v.stages['spa'], -2)
                self.assertFalse(any(row['residual'] for row in capture(b)['net']))


class CarrierContracts(TestCase):
    def test_status_snapshot_tracks_only_the_actual_previous_entry_in_this_team(self):
        for count in (0, 1, 4):
            b = Battle([4950, 4599, 4422], [3311], experimental=True, rules_version=5)
            old, u, other = b.teams[0]
            v = b.front(1)
            old.marks['离场异常'] = ('寄生',)
            states = ('睡眠', '烧伤', '流血', '麻痹')[:count]
            old.status = {name: 4 for name in states}
            group.carrier_leave(b, other, v, '主动')
            self.assertNotIn('离场异常', other.marks)
            group.carrier_leave(b, old, v, '主动')
            b.switch(0, 1)
            self.assertEqual(tuple(old.marks['离场异常']), states)
            self.assertEqual(group.blocks_status(b, u, v, '睡眠'), count >= 1)
            self.assertEqual(group.blocks_status(b, u, v, '寄生'), count == 4)
            self.assertEqual(b.inflict(v, u, '害怕'), count < 4)

    def test_no_snapshot_when_out_of_scope_or_source_has_vanished(self):
        for version in (1, 2, 3, 4, 5):
            b = Battle([4950, 4599], [3311], experimental=True, rules_version=version)
            old, u = b.teams[0]
            if version == 5:
                u.memory['消逝'] = 1
            old.status['寄生'] = 3
            group.carrier_leave(b, old, b.front(1), '驱逐')
            self.assertNotIn('离场异常', old.marks)

    def test_unattributed_packet_cannot_claim_an_outgoing_bonus(self):
        b = Battle([dict(uid=4364, soul=2080)], [3311], experimental=True, rules_version=5)
        u, v = b.front(0), b.front(1)
        u.charges.update(群芳加护=2, 群芳附伤=2)
        for kind in ('固定', '百分比'):
            self.assertIsNone(group.extra_damage_bonus(b, u, v, kind))
            self.assertEqual(group.extra_damage_bonus(b, u, v, kind, True), .4)
            self.assertFalse(group.extra_damage_bonus(b, u, u, kind, True))
            self.assertEqual(b.damage(u, u, 10, kind), 10)
            self.assertEqual(b.damage(u, v, 10, kind, reflected=True), 10)
        self.assertIsNone(group.extra_damage_bonus(b, u, v, '真实', True))
