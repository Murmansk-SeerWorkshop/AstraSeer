"""Real rule-5 dispatch for J's high-numbered default and fifth-slot effects."""
import unittest

from pvp import Battle, trial_effects, trial_extra_j
from pvp.terms import references, trigger_tag


def duel(uid=4000, foe=2724, *, side=0, host=0, speed=500, version=5, bench=False):
    owner = [dict(uid=uid, panel={'hp': 2001, 'spe': speed})]
    if bench:
        owner.append(4800)
    rival = [dict(uid=foe, panel={'hp': 5000})] if isinstance(foe, int) else [foe]
    teams = owner, rival
    b = Battle(teams[side], teams[1-side], host=host, audit=True,
               experimental=True, rules_version=version)
    return b, b.front(side), b.front(1-side)


def effects(b, sid):
    return [(ref['effect_id'], rule['triggered']) for rule in b.ledger.report(b)['rules']
            if rule['skill'] == sid for ref in rule.get('seerapi', ())]


class PreviousAttack(unittest.TestCase):
    def test_exact_fourth_row_and_no_legacy_activation(self):
        self.assertEqual(references()['skills']['29371'][3], [2495, [26]])
        self.assertEqual(trigger_tag(2495), 'iconHit')
        self.assertEqual(trial_extra_j.compile_clause(29371, 2495, (26,)), ('hit', 'after_turn'))
        self.assertIsNone(trial_extra_j.compile_clause(29371, 2495, (25,)))
        for version in range(1, 6):
            b, u, v = duel(version=version)
            self.assertEqual(trial_effects.covered(29371, rules_version=version)[3], version == 5)
            b.step(29371, 23977)
            self.assertEqual((u.shield, u.cover), (0, 0))
            b.step(29371, 23977)
            self.assertEqual((u.shield, u.cover), (520, 520) if version == 5 else (0, 0))
            if version == 5:
                order = [row for row in effects(b, 29371) if row[0] in (2495, 1440)]
                self.assertEqual(order, [(2495, True), (1440, True)])

    def test_before_first_cast_and_order_independent_of_current_attack(self):
        # 23977 raises the opponent's speed from 262 to 524 on turn one.
        for side, host, speed in ((0, 0, 750), (1, 0, 100), (0, 1, 100), (1, 1, 750)):
            b, u, v = duel(side=side, host=host, speed=speed)
            commands = [38422, 23977]
            b.step(commands[side], commands[1-side])
            self.assertEqual((u.shield, u.cover), (0, 0))
            self.assertFalse(any(row.get('source_skill') == 29371 for row in b.ledger.report(b)['rules']))
            commands = [29371, 12011]
            b.step(commands[side], commands[1-side])
            self.assertEqual(u.cover, 520)
            # The same attack hits HP before the slower cast, shield after the faster cast.
            self.assertEqual(u.hp == u.maxhp, speed == 750)
            self.assertEqual(u.shield == 520, speed == 100)
            b.step(29371 if side == 0 else 23977, 23977 if side == 0 else 29371)
            self.assertEqual(u.cover, 1040 if speed == 750 else 520)

    def test_only_actual_attack_loss_counts_after_shield_and_conversion(self):
        for shield, convert, expected in ((0, False, 0), (1, False, 0), (500, False, 520), (0, True, 520)):
            b, u, v = duel()
            u.shield = shield
            if convert:
                u.give('攻击转化', 1)
            b.damage(v, u, 20, '固定')
            b.step(38422, 12011)
            remaining = u.shield
            b.step(29371, 23977)
            self.assertEqual((u.shield, u.cover), (remaining + expected, expected))

    def test_first_segment_hits_hp_then_later_segments_hit_shield(self):
        # 4800 has one shield-piercing attack on entry. 38100 rolls multiple segments.
        foe = dict(uid=4800, moves=[38100, 29149, 29150, 38087, 38088], panel={'hp': 5000})
        b, u, v = duel(foe=foe)
        u.shield = 4000
        b.step(38422, 38100)
        packets = [e for e in b.ledger.report(b)['events'] if e['skill'] == 38100 and e['kind'] == '攻击']
        self.assertGreater(len(packets), 1)
        self.assertGreater(packets[0]['loss'], 0)
        self.assertTrue(all(not e['loss'] and e['shield'] for e in packets[1:]))
        b.step(29371, 29149)
        self.assertEqual(u.cover, 0)

    def test_no_carry_after_return_and_no_activation_on_invalid_or_muted_status_move(self):
        for mode in ('封属', '属性命中失效', '返场'):
            b, u, v = duel(bench=True)
            b.step(38422, 23977)
            if mode == '返场':
                b.switch(0, 1)
                b.switch(0, 0)
            else:
                u.give(mode, 1)
            c = b.execute(u, 29371, True)
            self.assertFalse(c.move.attack)
            self.assertEqual((c.invalid, c.hit_muted), (mode == '封属', mode == '属性命中失效'))
            self.assertEqual((u.shield, u.cover), (0, 0))

    def test_learning_without_equipping_does_not_install_a_listener(self):
        b = Battle([dict(uid=4000, moves=[38420, 10047, 38421, 38422, 38423])], [2724],
                   experimental=True, audit=True, rules_version=5)
        u, v = b.front(0), b.front(1)
        self.assertNotIn(29371, [sid for sid, _ in trial_effects.listeners(u, 'after_turn', 5)])
        b.step(38422, 23977)
        self.assertFalse(trial_extra_j.after_turn(b, u, v, 29371, 2495, (26,)))
        self.assertNotIn('白皑之纷争·未受攻击伤害回合', u.charges)


class RegisteredHighRows(unittest.TestCase):
    def test_muted_fifth_keeps_inherent_2458_but_not_swap_2459(self):
        b, u, v = duel(3541, 3389)
        u.charges['命中失效'] = 1
        v.stages['spa'] = 1
        c = b.execute(u, 38372, True)
        self.assertTrue(c.hit_muted)
        self.assertEqual((c.factor, u.stages['spa'], v.stages['spa']), (.5, 0, 1))
        self.assertEqual(b.damage(u, v, 100, '固定'), 150)

    def test_damage_query_hits_only_with_full_or_ailment_conditions(self):
        for uid, sid, rates in ((4186, 38148, (1.5, 1.3, 1.3)), (3683, 38526, (3, 2, 1))):
            for mode, rate in enumerate(rates):
                b, u, v = duel(uid)
                if mode == 1:
                    v.hp -= 1
                    v.status.clear()
                if mode == 2:
                    u.charges['命中失效'] = 1
                c = b.execute(u, sid, True)
                self.assertEqual(c.hit_muted, mode == 2)
                self.assertAlmostEqual(c._formula['multiplier'], rate)

    def test_invalid_retry_is_one_damage_calculation_without_hit_clauses(self):
        b, u, v = duel()
        u.give('封攻', 1)
        b.step(38421, 23977)
        packets = [e for e in b.ledger.report(b)['events'] if e['skill'] == 38421 and e['loss']]
        self.assertEqual([e['formula']['power'] for e in packets], [100])
        # Soul 2098 may restore the single spent PP after the opponent acts.
        spent = [e for e in b.ledger.report(b)['pp'] if e['move'] == 38421 and e['reason'] == '出招']
        self.assertEqual([(e['before'], e['after']) for e in spent], [(5, 4)])
        self.assertEqual((u.uses[38421], u.up), (1, 0))
        self.assertEqual(effects(b, 38421), [(2501, True)])

    def test_one_shot_element_selector_clears_after_the_actual_fifth(self):
        b, u, v = duel()
        c = b.execute(u, 38423, True)
        self.assertEqual((c.factor, c._formula['stab']), (2, True))
        self.assertNotIn('择系', u.marks)
        self.assertNotIn('择系', u.charges)
        self.assertEqual(b.execute(u, 38421, False).factor, .5)

    def test_2492_after_real_attack_seals_later_action_and_next_switch(self):
        for side in (0, 1):
            b, u, v = duel(side=side)
            u.shield = v.cover = 80
            commands = 38420, 23977
            b.step(commands[side], commands[1-side])
            self.assertEqual((u.shield, v.cover), (0, 0))
            self.assertEqual((v.effects['禁换'].start, v.effects['封属'].start), (2, 1))
            self.assertFalse(v.up)
            order = [row for row in effects(b, 38420) if row[0] in (1347, 2492, 2228)]
            expected = [(1347, False), (2492, True)]
            if trial_effects.covered(38420, rules_version=5)[4]:
                expected.append((2228, True))
            self.assertEqual(order, expected)

    def test_prior_purge_raise_changes_freeze_quota_before_slot_five(self):
        b, u, v = duel(4911, speed=230)
        for speed, attempts in ((230, 1), (345, 2), (460, 2)):
            b.step(38419, 23977)
            self.assertEqual(u.stat('spe'), speed)
            self.assertEqual(u.charges['偕行世界的尽头·冰封次数'], attempts)
            self.assertNotIn('冰封', v.status)

    def test_2638_priority_uses_current_hp_and_2653_includes_pp_just_spent(self):
        b, u, v = duel(3994)
        v.hp = u.maxhp
        self.assertEqual(b.priority(0, 38677), 0)
        v.hp -= 1
        self.assertEqual(b.priority(0, 38677), 1)
        v.hp = v.maxhp
        v.give('封攻', 1)
        u.pp[38677] = 1
        b.execute(u, 38678, True)
        self.assertEqual((u.pp[38677], u.pp[38678]), (5, 5))
        self.assertNotIn('封攻', v.effects)
