"""Rule-5 group B middle clauses, isolated callbacks and engine dispatch."""
import unittest

from pvp import soul_group_b_middle as souls
from pvp.engine import Battle
from pvp.settlement import count_survivors
from pvp.state import Body, Cast
from pvp.terms import references
from pvp.trial_souls import get_hook


def battle(soul, *bench, seed=1):
    # No automatic rule-5 hooks in the opening, even once registered.
    b = Battle([dict(uid=souls.MARKS[soul][0], soul=soul, panel={'hp': 1200}), *bench],
               [dict(uid=2724, panel={'hp': 3000})], seed=seed, audit=True,
               experimental=True, rules_version=4)
    b.rules_version = 5
    return b, b.front(0), b.front(1)


def cast(u, v, attack=True, first=True, **kwargs):
    move = next(m for m in u.skills.values() if m.attack == attack)
    return Cast(u, v, move, first, power=move.power, **kwargs)


def advance(u):
    u.turn += 1
    u.reset_turn()


class TrialDarknessAndMaple(unittest.TestCase):
    def test_1204_purging_a_future_skill_does_not_erase_inherent_reflection(self):
        b, u, v = battle(1204)
        u.give('弹控', 4, later=True)
        souls.finish(b, u, v)
        self.assertTrue(b.purge(u))
        self.assertFalse(souls.reflect_status(b, u, v, '烧伤'))
        advance(u)
        self.assertFalse(b.inflict(v, u, '烧伤'))
        self.assertIn('烧伤', v.status)
        self.assertFalse(u.status)
        advance(u)
        self.assertTrue(souls.reflect_status(b, u, v, '烧伤'))
        advance(u)
        self.assertFalse(souls.reflect_status(b, u, v, '烧伤'))

    def test_1204_seed_skips_creation_turn_matures_at_four_and_ticks_once(self):
        b, u, v = battle(1204)
        original = sum(v.pp.values())
        souls.tick_darkness(b, u, v)
        self.assertNotIn('黑暗之种', v.memory)
        v.memory['黑暗之种'] = 0
        v.memory['黑暗之种附加回合'] = b.turn
        souls.tick_darkness(b, u, v)
        self.assertEqual(sum(v.pp.values()), original)
        for expected in (1, 2, 3, 4):
            b.turn += 1
            advance(v)
            souls.tick_darkness(b, u, v)
            souls.tick_darkness(b, u, v)
            self.assertEqual(v.memory['黑暗之种'], expected)
            self.assertEqual(sum(v.pp.values()), original - expected)
        b.turn += 1
        advance(v)
        before = v.pp.copy()
        souls.tick_darkness(b, u, v)
        self.assertEqual(v.memory['黑暗之种'], 4)
        self.assertEqual(v.pp, {sid: max(0, n-1) for sid, n in before.items()})
        self.assertEqual(souls.darkness_heal_reduction(b, u, v), 0)

    def test_1834_cause_ticks_transfer_only_slots_with_actual_loss(self):
        b, u, v = battle(1834, 4586)
        b.pp(u, -2)
        own = u.pp.copy()
        v.pp[next(iter(v.pp))] = 0
        original = v.pp.copy()
        v.memory['晦暗之因'] = 3
        souls.tick_darkness(b, u, v)
        souls.tick_darkness(b, u, v)
        self.assertEqual(v.memory['晦暗之因'], 4)
        self.assertEqual(v.pp, {sid: max(0, n-1) for sid, n in original.items()})
        self.assertEqual(list(u.pp.values()), [n + int(j < len(v.pp) and j > 0)
                                              for j, n in enumerate(own.values())])
        b.turn += 1
        advance(v)
        b.index[0] = 1
        prior = u.pp.copy()
        souls.tick_darkness(b, u, v)
        self.assertEqual(v.memory['晦暗之因'], 5)
        self.assertEqual(u.pp, prior)
        self.assertEqual(souls.darkness_heal_reduction(b, u, v), 25)
        b.turn += 1
        advance(v)
        prior = v.pp.copy()
        v.give('受疗降低', 2, 70)
        souls.tick_darkness(b, u, v)
        self.assertEqual(v.pp, prior)
        self.assertEqual(v.value('受疗降低'), 70)
        v.memory.pop('晦暗之因')
        self.assertEqual(souls.darkness_heal_reduction(b, u, v), 0)

    def test_darkness_rejects_wrong_identity_side_version_and_vanished_units(self):
        for condition in ('owner', 'target', 'wrong_side', 'wrong_eid', 'old', 'standard', 'benched'):
            with self.subTest(condition=condition):
                b = Battle([dict(uid=3941, soul=1834), 4586], [2724, 4586],
                           experimental=True, rules_version=4)
                b.rules_version = 5
                u, v = b.front(0), b.front(1)
                if condition == 'owner':
                    u.memory['消逝'] = 1
                elif condition == 'target':
                    v.memory['消逝'] = 1
                elif condition == 'wrong_side':
                    v = b.teams[0][-1]
                elif condition == 'wrong_eid':
                    u.soul_eid = 0
                elif condition == 'old':
                    b.rules_version = 4
                elif condition == 'standard':
                    b.experimental = False
                elif condition == 'benched':
                    b.index[1] = 1
                v.memory['晦暗之因'] = 2
                souls.tick_darkness(b, u, v)
                self.assertEqual(v.memory['晦暗之因'], 2)
                v.memory['晦暗之因'] = 5
                if condition != 'benched':
                    self.assertEqual(souls.darkness_heal_reduction(b, u, v), 0)

    def test_earlier_rules_and_wrong_eid_never_route_callbacks(self):
        for soul in souls.MARKS:
            b, u, v = battle(soul)
            for rev in range(1, 5):
                b.rules_version = rev
                for phase in ('start', 'on_attack', 'enemy_entry', 'used', 'defeated'):
                    self.assertIsNone(get_hook(b, u, phase, allow_dead=True))
            b.rules_version = 5
            self.assertIsNotNone(get_hook(b, u, 'start'))
            u.soul_eid = -1
            self.assertIsNone(get_hook(b, u, 'start'))

    def test_1834_only_reflects_actual_fear_and_timer_expires(self):
        b, u, v = battle(1834)
        self.assertFalse(souls.reflect_status(b, u, v, '害怕'))
        souls.start(b, u, v)
        self.assertFalse(souls.reflect_status(b, u, v, '麻痹'))
        self.assertFalse(b.inflict(v, u, '害怕'))
        self.assertIn('害怕', v.status)
        advance(u)
        self.assertTrue(souls.reflect_status(b, u, v, '害怕'))
        advance(u)
        self.assertFalse(souls.reflect_status(b, u, v, '害怕'))

    def test_timed_protection_under_longer_skill_purge(self):
        for soul, effect, duration in ((1204, '弹控', 2), (1246, '免弱化', 1)):
            b, u, v = battle(soul)
            u.give(effect, 5)
            if soul == 1204:
                souls.finish(b, u, v)
                advance(u)
            else:
                souls.start(b, u, v)
            self.assertTrue(b.purge(u))
            for _ in range(duration):
                self.assertTrue(u.value(effect))
                self.assertFalse(b.purge(u))
                advance(u)
            self.assertFalse(u.value(effect))

    def test_dark_successor_pp_clear_once_and_only_after_ko(self):
        for soul, layers, n in ((1204, None, 0), (1204, 0, 2), (1834, 0, 0), (1834, 3, 3)):
            b = Battle([dict(uid=3941, soul=soul)], [2724, 4586], seed=4,
                       experimental=True, rules_version=4)
            b.rules_version = 5
            u, v = b.front(0), b.front(1)
            if soul == 1834:
                u.memory['秽黯之根'] = layers
            elif layers is not None:
                v.memory['黑暗之种'] = layers
            c = cast(u, v, damage=5)
            souls.verdict(b, c, False)
            self.assertFalse(u.charges['暗王后继清气'])
            v.hp = 0
            souls.verdict(b, c, True)
            self.assertEqual(u.charges['暗王后继清气'], n)
            b.index[1] = 1
            successor = b.front(1)
            successor.entries = 1
            souls.enemy_entry(b, u, successor)
            self.assertEqual(sum(x == 0 for x in successor.pp.values()), n)
            b.pp(successor, 99)
            souls.enemy_entry(b, u, successor)
            self.assertTrue(all(successor.pp.values()))

    def test_dark_defeat_checks_seed_and_cause_skips_sacrifice(self):
        for soul, seeded, sacrifice in ((1204, True, False), (1204, False, False),
                                        (1834, False, False), (1834, False, True)):
            b, u, v = battle(soul)
            u.hp, u.out = 0, True
            if seeded:
                v.memory['黑暗之种'] = 0
            if sacrifice:
                u.sacrifice()
            v.memory['晦暗之因'] = 3
            souls.defeated(b, u, v)
            self.assertEqual('害怕' in v.status, not sacrifice and (seeded or soul == 1834))
            self.assertEqual(sum(x == 0 for x in v.pp.values()), 3 if soul == 1834 and not sacrifice else 0)
            self.assertEqual(sum(name == '诅咒' for name, _ in u.attempts),
                             3 if soul == 1834 and not sacrifice else 0)

    def test_1834_root_damage_uses_landed_cast_even_at_zero(self):
        b, u, v = battle(1834)
        u.memory['秽黯之根'] = 3
        for opts in (dict(missed=True), dict(invalid=True), dict(bonus=True), dict(attack=False)):
            souls.used(b, cast(u, v, **opts))
        self.assertEqual(v.hp, 3000)
        for damage in (0, 301):
            c = cast(u, v, hits=3, damage=damage)
            souls.prepare(b, c)
            souls.after_attack(b, c)
            souls.used(b, c)
        self.assertEqual(v.hp, 3000-2*240)

    def test_reviewed_arguments_and_owners(self):
        self.assertEqual(set(souls.MARKS), {1204, 1834, 1218, 1730, 1246, 1253, 2176, 2098, 1260, 2121})
        for soul, (uid, eid, args, active, missing) in souls.MARKS.items():
            with self.subTest(soul=soul):
                _, u, _ = battle(soul)
                self.assertEqual((u.uid, u.soul_eid), (uid, eid))
                self.assertEqual(references()['souls'][str(soul)], [eid, list(args)])
                self.assertTrue(active and missing)

    def test_huo_fear_or_drain_at_low_hp_not_half(self):
        for soul in (1204, 1834):
            with self.subTest(soul=soul):
                b, u, v = battle(soul)
                u.hp = 600
                souls.start(b, u, v)
                souls.finish(b, u, v)
                self.assertFalse(u.effects or v.status)
                u.hp = 100
                v.acted = True
                souls.finish(b, u, v)
                self.assertEqual(v.status.get('害怕'), v.turn + 2)
                self.assertEqual((u.hp, v.hp), (100, 3000))
                v.give('免异常', 1)
                v.resist['百分比'] = 20
                u.give('禁疗', 1)
                souls.finish(b, u, v)
                self.assertEqual((u.hp, v.hp), (900, 2200))
                v.hp = 0
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 900)

    def test_huo_1204_reflects_after_normal_end_or_interruption_once(self):
        for interrupted in (False, True):
            with self.subTest(interrupted=interrupted):
                b, u, v = battle(1204)
                if interrupted:
                    v.hp = 0
                else:
                    souls.finish(b, u, v)
                    u.hp = 1  # No second check before the status clock finishes.
                souls.after_turn(b, u, v)
                self.assertFalse(v.status)
                v.hp = v.maxhp
                for expected in (True, True, False):
                    advance(u)
                    b.purge(u)
                    self.assertEqual(bool(u.value('弹控')), expected)
                    if expected:
                        self.assertFalse(b.inflict(v, u, '烧伤'))
                        self.assertIn('烧伤', v.status)

    def test_huo_longer_reflection_is_preserved_and_1834_immunity_starts_now(self):
        b, u, v = battle(1204)
        u.give('弹控', 4)
        souls.finish(b, u, v)
        self.assertTrue(u.value('弹控'))
        self.assertEqual(u.effects['弹控'].stop, 5)
        b.purge(u)
        u.give('弹控', 1)
        souls.finish(b, u, v)
        self.assertTrue(u.value('弹控'))
        self.assertEqual(u.effects['弹控'].stop, 4)
        b, u, v = battle(1834)
        souls.start(b, u, v)
        for expected in (True, True, False):
            b.purge(u)
            self.assertEqual(b.immune(u, '异常'), expected)
            advance(u)
        u.hp = 1
        souls.after_turn(b, u, v)
        self.assertFalse(v.status)

    def test_maple_switches_between_crit_and_removal_at_start(self):
        for soul in (1218, 1730):
            with self.subTest(soul=soul):
                b, u, v = battle(soul)
                souls.start(b, u, v)
                b.purge(u)
                b.change(v, 1, ('def',))
                attack, status = cast(u, v), cast(u, v, attack=False)
                souls.prepare(b, attack)
                souls.prepare(b, status)
                self.assertTrue(attack.crit)
                self.assertFalse(status.crit)
                advance(u)
                b.change(v, -1, ('acc',))
                souls.start(b, u, v)
                self.assertEqual((v.up, v.down), (0, 1))
                self.assertIn('烧伤', v.status)
                attack = cast(u, v)
                souls.prepare(b, attack)
                self.assertFalse(attack.crit)

    def test_1730_only_purges_after_removal_then_failed_burn(self):
        for soul in (1218, 1730):
            for locked, converted in ((True, False), (False, True), (False, False)):
                with self.subTest(soul=soul, locked=locked, converted=converted):
                    b, u, v = battle(soul)
                    b.change(v, 2)
                    v.give('增伤', 1)
                    if locked:
                        v.give('锁强化', 1)
                    if converted:
                        b.party[v.side]['星执'] = '烧伤'
                    else:
                        v.give('免异常', 1)
                    souls.start(b, u, v)
                    self.assertEqual(bool(v.up), locked)
                    self.assertEqual(bool(v.value('增伤')), locked or soul == 1218)
                    self.assertEqual('星赐' in v.status, converted)

    def test_maple_pp_and_advanced_heal_only_with_status(self):
        for soul in (1218, 1730):
            with self.subTest(soul=soul):
                b, u, v = battle(soul)
                u.hp = 200
                original = v.pp.copy()
                souls.finish(b, u, v)
                self.assertEqual((u.hp, v.pp), (200, original))
                b.inflict(v, u, '害怕')
                souls.finish(b, u, v)
                self.assertEqual(u.hp, 500 if soul == 1730 else 200)
                self.assertEqual(v.pp, {sid: max(0, n-2) for sid, n in original.items()})


class TrialGuardianAndTeam(unittest.TestCase):
    def test_2098_element_packets_independent_attack_notifications_once_per_cast(self):
        b, u, v = battle(2098, 4586)
        v.temp['使用技能'] = 1
        u.hp = 650
        souls.element_loss(b, u, v, 100)
        self.assertEqual((u.hp, v.hp), (1050, 3000))
        souls.element_loss(b, u, v, 10)
        self.assertEqual((u.hp, v.hp), (1200, 2935))
        c = cast(v, u, damage=40, hits=3)
        souls.on_attack(b, u, v, c)
        souls.on_attack(b, u, v, c)
        self.assertEqual(v.hp, 2935-104)

    def test_2098_reflection_uses_the_heal_before_a_post_heal_drain(self):
        b, u, v = battle(2098, 4586)
        u.give('星火之灼', 1)
        souls.element_loss(b, u, v, 1)
        self.assertEqual(v.hp, 3000)
        u.effects.pop('星火之灼')
        u.hp -= 100
        heal = b.heal

        def drain(p, amount, **kwargs):
            gain = heal(p, amount, **kwargs)
            p.hp -= 30
            return gain

        b.heal = drain
        souls.element_loss(b, u, v, 1)
        self.assertEqual((u.hp, v.hp), (1170, 3000-78))

    def test_2098_element_loss_rejects_zero_wrong_source_fallen_and_legacy(self):
        b, u, v = battle(2098, 4586)
        u.hp = 900
        for value in (0, -2, True, 1.5):
            souls.element_loss(b, u, v, value)
        souls.element_loss(b, u, b.teams[0][1], 1)
        v.hp = 0
        souls.element_loss(b, u, v, 1)
        v.hp = 3000
        b.rules_version = 4
        souls.element_loss(b, u, v, 1)
        b.rules_version = 5
        b.teams[0][1].memory['消逝'] = 1
        souls.element_loss(b, u, v, 1)
        self.assertEqual((u.hp, v.hp), (900, 3000))
        u.hp = 0
        b.teams[0][1].memory.pop('消逝')
        souls.element_loss(b, u, v, 1)
        self.assertEqual((u.hp, v.hp), (0, 3000))

    def test_2098_reflection_cannot_reenter_and_guard_releases_on_error(self):
        b, u, v = battle(2098, 4586)
        original = b.damage
        def nested(src, dst, amount, kind, **kwargs):
            self.assertTrue(kwargs['reflected'])
            self.assertEqual(kind, '真实')
            souls.element_loss(b, u, v, 1)
            raise RuntimeError('受伤回调中断')

        b.damage = nested
        with self.assertRaisesRegex(RuntimeError, '受伤回调中断'):
            souls.element_loss(b, u, v, 1)
        b.damage = original
        souls.element_loss(b, u, v, 1)
        self.assertEqual(v.hp, 2896)

    def test_2098_immediate_weakening_query_requires_real_adjacent_defeat(self):
        b, u, v = battle(2098, 4586, 2724)
        _, adjacent, distant = b.teams[0]
        distant.hp, distant.out = 0, True
        adjacent.hp = 0
        self.assertFalse(souls.blocks_weakening(b, u))
        adjacent.out = True
        adjacent.reserve = Body('副位', 1, {})
        self.assertFalse(souls.blocks_weakening(b, u))
        adjacent.reserve = None
        original = b.snapshot()
        self.assertTrue(souls.blocks_weakening(b, u))
        self.assertEqual(b.snapshot(), original)
        adjacent.memory['消逝'] = 1
        self.assertFalse(souls.blocks_weakening(b, u))

    def test_2098_newly_fallen_slots_block_packets_and_status_before_next_start(self):
        b, u, v = battle(2098, 4586, 2724)
        souls.enter(b, u, v)
        self.assertIsNone(souls.incoming_damage(b, u, v, '固定', 50, None))
        self.assertFalse(souls.blocks_status(b, u, v, '中毒'))
        b.teams[0][-1].hp = 0
        self.assertFalse(souls.blocks_status(b, u, v, '中毒'))
        self.assertIsNone(souls.incoming_damage(b, u, v, '固定', 50, None))
        b.teams[0][-1].out = True
        self.assertTrue(souls.blocks_status(b, u, v, '中毒'))
        self.assertEqual(souls.incoming_damage(b, u, v, '固定', 50, None), 0)
        self.assertIsNone(souls.incoming_damage(b, u, v, '百分比', 50, None))
        self.assertIsNone(souls.incoming_damage(b, u, v, '真实', 50, None))
        self.assertIsNone(souls.incoming_damage(b, u, v, '属性', 50, None))

    def test_2098_defeat_dispatch_filters_suppression_and_vanishing(self):
        for suppressed, vanished in ((False, False), (True, False), (False, True)):
            # Check the grant while replacement is pending. A lone automatic
            # replacement can immediately consume its mark on entry.
            b, u, v = battle(2098, 4586, 4766)
            u.hp = 0
            if suppressed:
                u.temp['不触发遗愿'] = 1
            if vanished:
                u.memory['消逝'] = 1
            b.resolve_ko()
            self.assertIn(u.side, b.pending)
            for ally in b.teams[u.side][1:]:
                self.assertEqual(bool(ally.marks.get('黄金万象')), not (suppressed or vanished))

    def test_vanished_slot_does_not_trigger_death_or_move_neighbors(self):
        b, u, v = battle(2098, 4586, 4766)
        _, adjacent, last = b.teams[0]
        adjacent.hp, adjacent.out = 0, True
        adjacent.memory['消逝'] = 1
        souls.enter(b, u, v)
        self.assertFalse(u.value('免弱化'))
        self.assertFalse(souls.damage_bonus(b, u, v, cast(u, v)))
        last.hp, last.out = 0, True
        souls.start(b, u, v)
        self.assertTrue(u.value('固有免控') and u.value('免固定'))
        self.assertFalse(u.value('免弱化'))

    def test_1246_seal_needs_voluntary_switch_and_same_entry(self):
        b, u, v = battle(1246)
        v.stay = 1
        souls.enemy_entry(b, u, v)
        self.assertFalse(v.memory['神印'])
        for n, loss in enumerate((150, 200, 300, 300), 1):
            v.entries += 1
            v.temp['已切换'] = 1
            before = v.hp
            souls.enemy_entry(b, u, v)
            souls.finish(b, u, v)
            souls.finish(b, u, v)
            self.assertEqual(v.memory['神印'], min(3, n))
            self.assertEqual(before - v.hp, loss)
        v.entries += 1
        souls.enemy_entry(b, u, v)
        before = v.hp
        v.entries += 1
        souls.finish(b, u, v)
        self.assertEqual(v.hp, before)

    def test_2098_adjacent_and_gap_living_then_dead(self):
        b, u, v = battle(2098, 4586, 2724)
        souls.enter(b, u, v)
        for target, other in ((v, u), (u, v)):
            self.assertFalse(b.inflict(other, target, '烧伤'))
            self.assertTrue(b.inflict(other, target, '烧伤'))
        self.assertTrue(b.change(u, -1))
        for ally in b.teams[0][1:]:
            ally.hp = 0
        souls.start(b, u, v)
        self.assertFalse(b.change(u, -1))
        self.assertFalse(b.inflict(v, u, '麻痹'))
        u.reset_field()
        for ally in b.teams[0][1:]:
            ally.hp = 1
        souls.enter(b, u, v)
        self.assertTrue(b.immune(u, '异常') and b.immune(u, '弱化'))

    def test_2098_heal_only_for_damage_and_adjusted_overflow(self):
        for reduced, overflow in ((False, 78), (True, 26)):
            b, u, v = battle(2098, 4586)
            u.hp = 1100
            if reduced:
                v.give('减疗', 1)
            for opts in (dict(damage=0), dict(damage=5, invalid=True), dict(damage=1, missed=True)):
                souls.on_attack(b, u, v, cast(v, u, **opts))
            self.assertEqual((u.hp, v.hp), (1100, 3000))
            souls.on_attack(b, u, v, cast(v, u, damage=100, hits=3))
            self.assertEqual((u.hp, v.hp), (1200, 3000-overflow))
            b.teams[0][1].hp = 0
            u.hp = 100
            souls.on_attack(b, u, v, cast(v, u, damage=100))
            self.assertEqual(u.hp, 100)

    def test_2098_team_loss_query_and_gold_for_living_survivors(self):
        b, u, v = battle(2098, dict(uid=4586, panel={'hp': 1200}), dict(uid=2724, panel={'hp': 1200}))
        ally, dead = b.teams[0][1:]
        ally.hp, dead.hp = 600, 0
        c = cast(u, v)
        for _ in range(2):
            self.assertEqual(souls.damage_bonus(b, u, v, c), .5)
        self.assertFalse(u.temp['增伤'])
        u.hp, u.out = 0, True
        self.assertFalse(souls.damage_bonus(b, u, v, c))
        souls.defeated(b, u, v)
        self.assertFalse(u.marks.get('黄金万象') or dead.marks.get('黄金万象'))
        self.assertEqual(ally.marks['黄金万象'], 1)
        self.assertEqual(count_survivors([p.info() for p in b.teams[0]]), 2)
        ally.hp = 0
        self.assertEqual(count_survivors([p.info() for p in b.teams[0]]), 0)

    def test_1246_own_lead_shield_and_three_hp_states(self):
        b, u, v = battle(1246)
        souls.enter(b, u, v)
        self.assertEqual(u.shield, 360)
        souls.start(b, u, v)
        b.purge(u)
        self.assertFalse(b.inflict(v, u, '麻痹'))
        self.assertFalse(b.change(u, -1))
        advance(u)
        u.hp = 600
        souls.start(b, u, v)
        self.assertFalse(b.immune(u, '异常') or b.immune(u, '弱化'))
        self.assertEqual(u.shield, 360)
        u.hp = 599
        souls.start(b, u, v)
        self.assertEqual(u.shield, 720)
        u.reset_field()
        u.entries += 1
        souls.enter(b, u, v)
        self.assertEqual(u.shield, 0)

    def test_2098_last_slot_responds_to_use_and_stops_when_dead(self):
        b, u, v = battle(2098, 4586)
        original = u.pp.copy()
        b.pp(u, -2)
        souls.opponent_used(b, u, cast(v, u, attack=False))
        self.assertEqual(u.pp, {k: n-1 for k, n in original.items()})
        souls.opponent_used(b, u, cast(v, u, missed=True))
        self.assertEqual(u.pp, original)
        b.pp(u, -1)
        b.teams[u.side][-1].hp = 0
        souls.opponent_used(b, u, cast(v, u))
        self.assertEqual(u.pp, {k: n-1 for k, n in original.items()})
        self.assertFalse(b.immune(u, '固定'))
        souls.start(b, u, v)
        self.assertTrue(b.immune(u, '固定'))
        self.assertFalse(b.immune(u, '百分比'))

    def test_2098_first_slot_loss_and_return_preserve_immunity(self):
        b = Battle([2724, 4000, 4586], [2724], experimental=True, rules_version=4)
        b.rules_version = 5
        b.index[0] = 1
        u, v = b.front(0), b.front(1)
        first = b.teams[0][0]
        first.hp = 0
        souls.enter(b, u, v)
        self.assertEqual(b.damage(v, u, 100, '百分比'), 0)
        self.assertEqual(b.damage(v, u, 100, '固定'), 100)
        u.reset_field()
        first.hp = 1
        souls.enter(b, u, v)
        self.assertTrue(b.immune(u, '百分比'))


class TrialLightning(unittest.TestCase):
    def test_2176_leave_and_early_boundary_restore_cast_bonus(self):
        for switch in (False, True):
            b, u, v = battle(2176)
            souls.enter(b, u, v)
            souls.start(b, u, v)
            u.temp['增伤'] = .25
            c = cast(u, v)
            souls.pre_use(b, u, v, c)
            souls.prepare(b, c)
            self.assertAlmostEqual(u.temp['增伤'], 1.45)
            if switch:
                souls.leave(b, u, v, '驱逐')
                u.reset_field()
                u.entries += 1
                souls.used(b, c)
            else:
                souls.action_end(b, u, v)
            self.assertEqual(u.temp['增伤'], .25)

    def test_1253_first_extra_packet_reflected_ko_stops_remaining_bonus(self):
        b, u, v = battle(1253)
        u.hp = 100
        v.give('弹粉', 1)
        souls.enter(b, u, v)
        souls.start(b, u, v)
        c = cast(u, v, damage=400, hits=4)
        souls.prepare(b, c)
        souls.after_attack(b, c)
        self.assertEqual((u.hp, v.hp), (0, 3000))
        packets = [ev['raw'] for ev in b.ledger.report(b)['events'] if ev['kind'] == '百分比']
        self.assertEqual(packets, [200, 200])

    def test_2121_status_conversion_is_not_an_infliction(self):
        b, u, v = battle(2121)
        souls.enter(b, u, v)
        u.hp = 600
        u.status['烧伤'] = u.turn+1
        self.assertTrue(b.convert_status(u, '麻痹'))
        b.change(v, 1)
        souls.finish(b, u, v)
        souls.after_turn(b, u, v)
        self.assertIn('麻痹', u.status)
        self.assertTrue(v.up)

    def test_2121_extending_existing_paralysis_is_not_a_new_status(self):
        b, u, v = battle(2121)
        u.status['麻痹'] = u.turn+1
        souls.start(b, u, v)
        self.assertTrue(b.inflict(v, u, '麻痹', turns=2))
        souls.finish(b, u, v)
        souls.after_turn(b, u, v)
        self.assertIn('麻痹', u.status)

    def test_2176_pre_use_spends_once_and_real_attack_does_not_grow_twice(self):
        b, u, v = battle(2176)
        u.memory['狂怒之雷'] = 2
        souls.enter(b, u, v)
        for opts in (dict(attack=False), dict(bonus=True)):
            souls.pre_use(b, u, v, cast(u, v, **opts))
        self.assertEqual((u.element, u.charges['狂怒必暴']), ('电战斗', 2))
        c = cast(u, v)
        souls.pre_use(b, u, v, c)
        self.assertEqual((u.element, u.charges['狂怒必暴']), ('电', 1))
        souls.prepare(b, c)
        self.assertTrue(c.crit)
        self.assertEqual(u.charges['狂怒必暴'], 1)
        souls.used(b, c)
        souls.action_end(b, u, v)
        self.assertEqual(u.memory['狂怒之雷'], 4)

    def test_lightning_early_exit_does_not_affect_replacement(self):
        for soul in (2176, 2121):
            b, u, v = battle(soul)
            souls.enter(b, u, v)
            c = cast(u, v)
            souls.pre_use(b, u, v, c)
            v.entries += 1  # The pre-attack reaction aborted the use.
            souls.action_end(b, u, v)
            souls.action_end(b, u, v)
            self.assertEqual(u.memory['狂怒之雷'], 2 if soul == 2176 else 0)
            self.assertFalse(u.charges['神圣之霆'] or v.status or v.memory['鸣銮之罚'])

    def test_2121_early_exit_and_normal_use_do_not_duplicate_layer_gain(self):
        for early in (True, False):
            b, u, v = battle(2121)
            souls.enter(b, u, v)
            c = cast(u, v)
            souls.pre_use(b, u, v, c)
            c.invalid = True
            if not early:
                souls.used(b, c)
            souls.action_end(b, u, v)
            souls.action_end(b, u, v)
            self.assertEqual(u.memory['神圣之霆增量'], 1)
            self.assertEqual(v.memory['荣光之裁'], 1)
            self.assertIn('麻痹', v.status)

    def test_2121_purge_scheduled_for_original_entry_only(self):
        b, u, v = battle(2121)
        souls.enter(b, u, v)
        u.temp['圣光受到麻痹'] = u.entries
        u.status['烧伤'] = u.turn+2
        souls.finish(b, u, v)
        v.entries += 1
        v.give('免异常', 1)
        b.change(v, 1)
        souls.after_turn(b, u, v)
        self.assertFalse(u.status)
        self.assertTrue(v.up and v.value('免异常'))

    def test_engine_zero_damage_guard_separates_landed_hits_from_damage(self):
        for sid, mid, loss in ((1834, 37239, 160), (1253, 33950, 800), (2176, 38677, 960)):
            with self.subTest(soul=sid):
                b, u, v = battle(sid, seed=4)
                u.hp = 400
                if sid == 1834:
                    u.memory['秽黯之根'] = 2
                souls.enter(b, u, v)
                souls.start(b, u, v)
                self.assertTrue(b.grant_attack_immunity(v, 1))
                c = b.execute(u, mid, True)
                self.assertFalse(c.invalid or c.missed or c.damage)
                self.assertTrue(c.immunity_guard)
                self.assertEqual(v.hp, 3000-loss)

    def test_engine_2121_opponent_use_before_invalid_ignores_immunity_on_conversion(self):
        b, u, v = battle(2121)
        souls.enter(b, u, v)
        v.status['烧伤'] = v.turn+2
        v.give('免异常', 1)
        v.give('技能无效', 1)
        c = b.execute(v, cast(v, u).id, True)
        self.assertTrue(c.invalid)
        self.assertEqual(v.status, {'麻痹': v.turn+7})
        self.assertFalse(v.charges['圣光攻击转化'])
        self.assertTrue(v.charges['圣光属性麻痹'])

    def test_lightning_landed_zero_differs_from_missed_and_invalid(self):
        for soul, loss in ((1253, 800), (2176, 960), (1260, 0)):
            b, u, v = battle(soul)
            souls.enter(b, u, v)
            u.hp = 400
            souls.start(b, u, v)
            for opts in (dict(missed=True), dict(invalid=True), dict(bonus=True)):
                c = cast(u, v, **opts)
                souls.prepare(b, c)
                souls.used(b, c)
            self.assertEqual((v.hp, v.status), (3000, {}))
            c = cast(u, v, hits=3)
            souls.prepare(b, c)
            souls.after_attack(b, c)
            souls.used(b, c)
            self.assertEqual(v.hp, 3000-loss)
            self.assertEqual('麻痹' in v.status, soul == 1260)

    def test_2176_consumption_first_zero_no_second_without_fighting_type(self):
        for kwargs in (dict(damage=0), dict(missed=True), dict(invalid=True)):
            b, u, v = battle(2176)
            souls.enter(b, u, v)
            c = cast(u, v, **kwargs)
            souls.prepare(b, c)
            souls.used(b, c)
            self.assertEqual((u.element, u.memory['狂怒之雷']), ('电', 2))
            self.assertFalse(v.memory['鸣銮之罚'])
            c = cast(u, v)
            souls.prepare(b, c)
            souls.used(b, c)
            self.assertEqual(u.memory['狂怒之雷'], 2)
            u.reset_field()
            self.assertEqual(u.element, '电战斗')
            u.memory['狂怒之雷'] = 4
            souls.enter(b, u, v)
            c = cast(u, v)
            souls.prepare(b, c)
            souls.used(b, c)
            u.reset_field()
            self.assertEqual((u.element, u.memory['狂怒之雷']), ('电', 6))

    def test_2176_mingluan_uses_aggregate_crit_once_then_guards_swaps(self):
        for swapped in (True, False):
            b, u, v = battle(2176)
            souls.enter(b, u, v)
            c = cast(u, v, hits=3, damage=503)
            souls.prepare(b, c)
            self.assertEqual((u.element, c.crit), ('电', True))
            souls.after_attack(b, c)
            souls.used(b, c)
            self.assertEqual((v.memory['鸣銮之罚'], v.hp), (1, 3000))
            if swapped:
                v.entries += 1
            souls.action_end(b, u, v)
            souls.action_end(b, u, v)
            self.assertEqual((v.memory['鸣銮之罚'], v.hp), (1, 3000) if swapped else (0, 2900))

    def test_2176_critical_source_threshold_counted_before_spending(self):
        for high in (True, False):
            for third in (True, False):
                b, u, v = battle(2176)
                souls.enter(b, u, v)
                if third:
                    u.give('必暴', 1)
                if not high:
                    u.hp = 400
                souls.start(b, u, v)
                c = cast(u, v, first=False, damage=50)
                souls.prepare(b, c)
                factor = 2 if third else 1
                self.assertEqual(u.temp['增伤'], .6*factor if high else 0)
                souls.after_attack(b, c)
                souls.used(b, c)
                self.assertEqual(v.hp, 3000 if high else 3000-480*factor)
                self.assertFalse(u.temp['增伤'])

    def test_2176_switch_marks_departing_opponent_without_spending(self):
        b = Battle([dict(uid=3994, soul=2176)], [2724, 4586], experimental=True, rules_version=4)
        b.rules_version = 5
        u, old = b.front(0), b.front(1)
        u.memory['狂怒之雷'] = 2
        souls.enter(b, u, old)
        souls.start(b, u, old)
        souls.enemy_entry(b, u, old)
        self.assertFalse(old.memory['鸣銮之罚'])
        b.index[1], b.previous[1] = 1, old.slot
        new = b.front(1)
        new.entries = 1
        souls.enemy_entry(b, u, new)
        souls.enemy_entry(b, u, new)
        self.assertEqual((old.memory['鸣銮之罚'], new.memory['鸣銮之罚'], u.charges['狂怒必暴']), (2, 0, 2))
        new.hp = 0
        b.index[1], b.previous[1] = old.slot, new.slot
        souls.enemy_entry(b, u, old)
        self.assertFalse(new.memory['鸣銮之罚'])

    def test_2121_independent_opponent_uses_even_when_invalid(self):
        b, u, v = battle(2121)
        souls.enter(b, u, v)
        v.give('免异常', 1)
        v.status.update(烧伤=v.turn+2, 冻伤=v.turn+1)
        souls.opponent_use(b, u, v, cast(v, u, invalid=True))
        self.assertEqual(v.status, {'麻痹': v.turn+7})
        b.cleanse(v)
        v.status['烧伤'] = v.turn+2
        souls.opponent_use(b, u, v, cast(v, u))
        self.assertEqual(v.status, {'烧伤': v.turn+2})
        b.purge(v)
        souls.opponent_use(b, u, v, cast(v, u, attack=False, missed=True))
        self.assertEqual(v.status['麻痹'], v.turn+2)
        b.cleanse(v)
        souls.opponent_use(b, u, v, cast(v, u, attack=False))
        self.assertFalse(v.status)

    def test_2121_no_stale_target_and_no_conversion_when_empty(self):
        b, u, v = battle(2121)
        souls.enter(b, u, v)
        souls.opponent_use(b, u, v, cast(v, u))
        v.status['烧伤'] = v.turn+1
        souls.opponent_use(b, u, v, cast(v, u))
        self.assertEqual(v.status, {'烧伤': v.turn+1})
        stale = cast(v, u, attack=False)
        v.entries += 1
        souls.opponent_use(b, u, v, stale)
        self.assertNotIn('麻痹', v.status)
        v.reset_field()
        souls.opponent_use(b, u, v, cast(v, u, attack=False))
        self.assertFalse(v.status)

    def test_2121_use_after_miss_and_invalid_spends_a_charge(self):
        for kwargs in (dict(missed=True), dict(invalid=True)):
            b, u, v = battle(2121)
            souls.enter(b, u, v)
            souls.used(b, cast(u, v, **kwargs))
            self.assertFalse(u.charges['神圣之霆'])
            self.assertIn('麻痹', v.status)

    def test_rage_hp_checked_only_at_start_and_additive_bonus_scoped_to_cast(self):
        for soul, rate in ((1253, 50), (2176, 60)):
            for first in (True, False):
                with self.subTest(soul=soul, first=first):
                    b, u, v = battle(soul)
                    souls.start(b, u, v)
                    u.hp = 401
                    u.temp['增伤'] = .25
                    attack = cast(u, v, first=first)
                    souls.prepare(b, attack)
                    self.assertAlmostEqual(u.temp['增伤'], .25 + rate*(2 if first else 1)/100)
                    b.strike(attack)
                    self.assertGreater(attack.damage, 0)
                    hp = v.hp
                    souls.after_attack(b, attack)
                    souls.used(b, attack)
                    self.assertEqual((v.hp, u.temp['增伤']), (hp, .25))
                    advance(u)
                    u.hp = 600
                    souls.start(b, u, v)
                    attack = cast(u, v, damage=50)
                    souls.prepare(b, attack)
                    souls.after_attack(b, attack)
                    self.assertEqual((v.hp, u.temp['增伤']), (hp, 0))

    def test_rage_after_attack_only_handles_positive_damage_and_current_loss(self):
        for soul, rate in ((1253, 50), (2176, 60)):
            for first in (True, False):
                with self.subTest(soul=soul, first=first):
                    b, u, v = battle(soul)
                    u.hp = 100
                    souls.start(b, u, v)
                    u.hp = 801
                    for bad in (dict(damage=0), dict(invalid=True, damage=1),
                                dict(missed=True, damage=1), dict(attack=False, damage=1)):
                        souls.after_attack(b, cast(u, v, **bad))
                    self.assertEqual(v.hp, 3000)
                    attack = cast(u, v, first=first, damage=100)
                    souls.after_attack(b, attack)
                    self.assertEqual(v.hp, 3000 - 399*rate*(2 if first else 1)//100)

    def test_1253_first_attack_crit_and_extra_damage_roll_on_return(self):
        for seed, success in ((1, True), (2, False)):
            with self.subTest(seed=seed):
                b, u, v = battle(1253, seed=seed)
                for entry in (1, 2):
                    u.entries = entry
                    u.reset_field()
                    souls.enter(b, u, v)
                    for kwargs in (dict(attack=False), dict(missed=True), dict(invalid=True)):
                        bad = cast(u, v, **kwargs)
                        souls.prepare(b, bad)
                        self.assertFalse(bad.crit)
                    attack = cast(u, v, damage=201)
                    souls.prepare(b, attack)
                    self.assertEqual(attack.crit, entry == 1 or success)
                    hp = v.hp
                    souls.after_attack(b, attack)
                    self.assertEqual(hp-v.hp, 100 if attack.crit else 0)
                    second = cast(u, v, damage=201)
                    souls.prepare(b, second)
                    self.assertFalse(second.crit)
                self.assertEqual(len(b.rng.draws), 1)

    def test_2176_entry_thresholds_and_reset(self):
        b, u, v = battle(2176, 4586)
        ally = b.teams[0][-1]
        original = v.element, ally.element
        for entry in range(1, 8):
            u.reset_field()
            u.entries = entry
            souls.enter(b, u, v)
            self.assertEqual(u.memory['狂怒之雷'], min(6, entry))
            self.assertEqual(u.element, '电' if entry >= 6 else '电战斗')
            self.assertEqual((v.element, ally.element), original)
            self.assertEqual(u.charges['狂怒必暴'], 1 + min(6, entry)//3)
            for n in range(4):
                attack = cast(u, v)
                souls.prepare(b, attack)
                self.assertEqual(attack.crit, entry >= 6 or n < 1 + entry//3)

    def test_1260_entry_paralysis_and_low_hp_fallback(self):
        b, u, v = battle(1260)
        souls.enter(b, u, v)
        attack = cast(u, v, damage=1)
        souls.prepare(b, attack)
        souls.after_attack(b, attack)
        self.assertIn('麻痹', v.status)
        b.cleanse(v)
        attack = cast(u, v, damage=1)
        souls.prepare(b, attack)
        souls.after_attack(b, attack)
        self.assertNotIn('麻痹', v.status)
        v.give('免异常', 1)
        u.hp = 600
        souls.finish(b, u, v)
        self.assertTrue(v.value('免异常'))
        u.hp = 599
        souls.finish(b, u, v)
        self.assertFalse(v.value('免异常'))

    def test_1260_high_hp_random_boost_lasts_one_turn(self):
        b, u, v = battle(1260)
        souls.finish(b, u, v)
        for expected in (0, .58, 0):  # Random(1).randint(50, 100) = 58.
            b.purge(u)
            attack = cast(u, v)
            souls.prepare(b, attack)
            self.assertAlmostEqual(u.temp['增伤'], expected)
            souls.used(b, attack)
            advance(u)

    def test_2121_entry_stacks_only_spend_on_attacks_and_immunity_triggers_late_purge(self):
        b, u, v = battle(2121)
        souls.enter(b, u, v)
        souls.start(b, u, v)
        self.assertEqual(v.memory['荣光之裁'], 1)
        v.give('免异常', 1)
        b.change(v, 1)
        b.inflict(v, u, '烧伤')
        souls.used(b, cast(u, v, attack=False))
        self.assertEqual(u.charges['神圣之霆'], 1)
        souls.used(b, cast(u, v, damage=100))
        self.assertEqual((u.charges['神圣之霆'], v.memory['荣光之裁']), (0, 2))
        souls.finish(b, u, v)
        self.assertTrue(v.up and u.status and v.effects)
        souls.after_turn(b, u, v)
        self.assertFalse(v.up or u.status or v.effects)
        for expected in (.5, 0):
            attack = cast(u, v)
            souls.prepare(b, attack)
            self.assertEqual(u.temp['增伤'], expected)
            souls.used(b, attack)

    def test_2121_entry_after_success_and_unrelated_failed_reapplication(self):
        b, u, v = battle(2121)
        souls.enter(b, u, v)
        souls.start(b, u, v)
        souls.used(b, cast(u, v, damage=100))
        self.assertIn('麻痹', v.status)
        u.hp = 599
        b.change(v, 1)
        souls.finish(b, u, v)
        souls.after_turn(b, u, v)
        self.assertTrue(v.up)  # Same duration is not proof of immunity.
        u.reset_field()
        souls.enter(b, u, v)
        self.assertEqual((u.charges['神圣之霆'], v.memory['荣光之裁']), (2, 3))

    def test_2121_only_new_paralysis_and_living_targets(self):
        for new in (True, False):
            b, u, v = battle(2121)
            u.hp = 600
            if not new:
                b.inflict(v, u, '麻痹', turns=2)
                # An already active status belongs to the previous turn.
                # A successful application earlier *this* start still counts.
                advance(u)
                advance(v)
                b.turn += 1
            souls.start(b, u, v)
            if new:
                b.inflict(v, u, '麻痹')
            b.change(v, 1)
            souls.finish(b, u, v)
            self.assertNotIn('麻痹', v.status)
            v.hp = 0
            souls.after_turn(b, u, v)
            self.assertEqual(bool(u.status), not new)
            self.assertTrue(v.up)

    def test_2121_six_charges_persist_and_do_not_follow_a_switched_target(self):
        b, u, v = battle(2121)
        u.memory['神圣之霆增量'] = 5
        souls.enter(b, u, v)
        stale = cast(u, v, damage=1)
        v.entries += 1
        souls.used(b, stale)
        self.assertFalse(v.status)
        souls.used(b, cast(u, v, damage=1))
        self.assertIn('麻痹', v.status)
        self.assertEqual(u.charges['神圣之霆'], 6)
        self.assertEqual((u.memory['神圣之霆增量'], v.memory['荣光之裁']), (5, 3))
