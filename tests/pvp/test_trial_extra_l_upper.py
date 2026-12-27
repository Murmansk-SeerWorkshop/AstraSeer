"""Rule 5 trial group L. Isolate the original slot of each tested move."""
import unittest
from dataclasses import replace
from unittest.mock import patch

from pvp import Battle, trial_extra_l as extra
from pvp.terms import skill_args
from tests.pvp.test_trial_extra_l import isolated


class TrialUpperClausesL(unittest.TestCase):
    def test_2143_only_offsets_negative_net_priority_and_never_spends_charges(self):
        b, c = isolated(3886, 37810)
        u = c.user
        args = skill_args(c.id, 2143, 0)
        u.give('降先制', 1, 6)
        u.give('攻击先制', 1, 1)
        u.give('登场先制', 1, 1)
        u.charges['攻击先制'] = 1
        u.status['超频'] = 2
        for temp, delta in ((-1, 2), (0, 1), (1, 0), (2, 0)):
            u.temp['先制'] = temp
            before = b.snapshot(), dict(u.temp), b.rng.getstate()
            # Suppress the registry contribution even when this module is installed.
            with patch('pvp.registry.priority_bonus', return_value=0):
                raw = b.priority(0, c.id)
            for _ in range(2):
                change = extra.priority(b, u, c.id, 2143, args)
                self.assertEqual(change, delta)
                self.assertEqual(raw+change, max(0, raw))
            self.assertEqual((b.snapshot(), dict(u.temp), b.rng.getstate()), before)
        u.temp['先制'] = -4
        u.charges['后继技能强化'] = 1
        u.marks['后继技能先制'] = 3
        self.assertEqual(extra.priority(b, u, c.id, 2143, args), 2)
        self.assertEqual(u.charges['后继技能强化'], 1)
        u.status['束缚'] = 2
        self.assertEqual(extra.priority(b, u, c.id, 2143, args), 0)
        del u.status['束缚']
        u.give('失先', 1)
        self.assertEqual(extra.priority(b, u, c.id, 2143, args), 0)

    def test_2149_first_hit_purges_removable_effects_and_preserves_locks(self):
        for first, locked in ((True, False), (True, True), (False, False)):
            b, c = isolated(4644, 37354)
            c.first = first
            v = c.target
            v.give('先制', 1, later=True)
            v.give('停动', 1, removable=False)
            if locked:
                v.give('锁回合', 1)
            extra.hit(b, c, 2149, skill_args(c.id, 2149, 0))
            self.assertEqual('先制' in v.effects, locked or not first)
            self.assertEqual(v.value('停动'), 1)

    def test_2152_only_the_prepared_first_attack_can_receive_the_additive_bonus(self):
        b, c = isolated(4644, 37357, multiplier=2)
        u, v = c.user, c.target
        args = skill_args(c.id, 2152, 0)
        u.charges['构造IV'] = 1
        u.temp['增伤'] = .3

        def bonus(attack):
            return extra.damage_bonus(b, u, v, c.id, 2152, args, attack)

        self.assertEqual(bonus(c), 0)
        for stale in (replace(c, first=False), replace(c, hit_muted=True), replace(c, invalid=True),
                      replace(c, missed=True), replace(c, bonus=True)):
            self.assertIs(extra.prepare(b, stale, 2152, args), False)
            self.assertEqual(bonus(stale), 0)
        self.assertIs(extra.prepare(b, c, 2152, args), True)
        state = b.snapshot(), dict(u.temp), vars(c).copy()
        self.assertEqual([bonus(c), bonus(c), bonus(replace(c))], [.5, .5, 0])
        self.assertEqual((b.snapshot(), dict(u.temp), vars(c)), state)
        self.assertEqual((u.temp['增伤'], c.multiplier), (.3, 2))
        c.invalid = True
        self.assertEqual(bonus(c), 0)

    def test_2227_clear_success_locks_voluntary_switching_only_next_turn(self):
        for stage, locked in ((1, False), (1, True), (-1, False), (0, False)):
            b, c = isolated(4872, 38273)
            v = c.target
            v.stages['acc'] = stage
            if locked:
                v.give('锁强化', 1)
            success = stage > 0 and not locked
            self.assertIs(extra.hit(b, c, 2227, skill_args(c.id, 2227, 1)), success)
            self.assertEqual(v.stages['acc'], 0 if success else stage)
            self.assertFalse(v.value('禁换'))
            v.turn += 1
            self.assertEqual(bool(v.value('禁换')), success)
            v.turn += 1
            self.assertFalse(v.value('禁换'))

    def test_2406_fallback_includes_fifth_only_when_no_stage_falls(self):
        for speed, immune, paid in ((0, True, 3), (-6, False, 3), (-5, False, 0)):
            b, c = isolated(4866, 29255)
            v = c.target
            v.stages.update(dict.fromkeys(v.stages, -6), spe=speed)
            if immune:
                v.give('免弱化', 1)
            v.pp[36141] = 1
            before = v.pp.copy()
            self.assertIs(extra.hit(b, c, 2406, skill_args(c.id, 2406, 2)), True)
            self.assertEqual(v.stages['spe'], speed if immune else -6)
            self.assertEqual(v.pp, {sid: max(0, pp-paid) for sid, pp in before.items()})

    def test_2407_counts_current_pp_of_all_slots_after_use_and_only_a_deficit(self):
        for deficit, immune in ((-1, False), (0, False), (1, False), (4, False), (4, True)):
            b, c = isolated(4866, 38251)
            u, v = c.user, c.target
            u.pp.update(dict.fromkeys(u.pp, 4))
            v.pp.update(dict.fromkeys(v.pp, 4))
            u.spend_pp(c.id)
            v.pp[36147] = 3+min(deficit, 1)
            v.pp[36141] += max(0, deficit-1)
            if immune:
                v.give('免固定', 1)
            loss = 0 if immune else max(0, deficit)*20
            self.assertIs(extra.hit(b, c, 2407, skill_args(c.id, 2407, 2)), bool(loss))
            self.assertEqual(v.hp, v.maxhp-loss)


class UpperFullTurns(unittest.TestCase):
    """Actual rule-5 entries, skill selection, slot order and soul callbacks."""

    @staticmethod
    def duel(side, uid, opponent=2724, *, version=5, reserves=False):
        teams = [[dict(uid=uid, panel={'hp': 6000, 'spe': 600})],
                 [dict(uid=opponent, panel={'hp': 6000, 'spe': 100})]]
        if reserves:
            for team in teams:
                team.append(4422)
        b = Battle(teams[side], teams[1-side], experimental=True, rules_version=version,
                   seed=4, audit=True)
        return b, b.front(side), b.front(1-side)

    def play(self, b, side, mid, other=12011):
        actions = (mid, other) if side == 0 else (other, mid)
        b.step(*actions)
        report = b.ledger.report(b)
        self.assertFalse(any(row['residual'] for row in report['net']))
        return report

    def test_2143_applies_before_speed_comparison_even_if_hit_effects_are_muted(self):
        for side in (0, 1):
            for version in range(1, 6):
                b, u, v = self.duel(side, 3886, version=version)
                u.give('降先制', 1, 5)
                u.charges['命中失效'] = 1
                if version == 5:
                    u.charges['后继技能强化'] = 1
                    u.marks.update(后继技能先制=2, 后继攻击倍率=2)
                self.assertEqual(b.priority(side, 37810), 0 if version == 5 else -5)
                self.play(b, side, 37810)
                self.assertEqual(b.initiative[0], side if version == 5 else v.side)
                self.assertFalse(u.charges['后继技能强化'])

    def test_2149_and_2152_share_structure_count_but_only_boost_the_current_attack(self):
        for side in (0, 1):
            b, u, v = self.duel(side, 4644, reserves=True)
            v.give('锁强化', 3)
            v.stages['acc'] = 1
            u.stages['spe'] = -1
            report = self.play(b, side, 37354)
            rows = [ref['effect_id'] for row in report['rules'] if row['skill'] == 37354
                    for ref in row.get('seerapi', [])]
            self.assertEqual(rows, [2149, 1398, 1876])
            self.assertEqual((v.stages['acc'], v.stages['spe']), (0, -1))
            self.assertEqual(u.charges['构造I'], 1)
            for muted, bonus in ((False, 1.5), (False, 1.8), (True, 1.3)):
                if muted:
                    u.charges['命中失效'] = 1
                report = self.play(b, side, 37357)
                attack, = [row for row in report['events']
                           if row['skill'] == 37357 and row['kind'] == '攻击']
                self.assertAlmostEqual(attack['formula']['multiplier'], bonus)
                self.assertEqual((u.charges['构造IV'], u.value('德莱赫默激发')), (1, 1))
            self.play(b, side, 'switch:1', 23977)
            self.play(b, side, 'switch:0', 23977)
            self.assertEqual((u.charges['构造I'], u.charges['构造IV'], u.value('德莱赫默激发')),
                             (0, 0, 0))

    def test_2152_invalid_or_muted_attack_does_not_award_a_structure(self):
        for side in (0, 1):
            for blocked in (True, False):
                b, u, v = self.duel(side, 4644)
                if blocked:
                    v.charges['免攻'] = 1
                else:
                    u.charges['命中失效'] = 1
                report = self.play(b, side, 37357)
                attack, = [row for row in report['events'] if row['skill'] == 37357]
                self.assertEqual(attack['reason'], '技能无效' if blocked else '')
                self.assertFalse(u.charges['构造IV'])

    def test_2152_following_four_enemy_hits_is_still_a_second_attack(self):
        for side in (0, 1):
            b, u, v = self.duel(side, 4644, 4219)
            v.stages.update(atk=1, acc=1)
            u.stages['def'] = -1
            report = self.play(b, side, 37357, 35067)
            attacks = [row for row in report['events'] if row['kind'] == '攻击']
            self.assertEqual([row['skill'] for row in attacks], [35067]*4 + [37357])
            for segment in attacks[:-1]:
                self.assertEqual(segment['loss'], int(segment['raw'] * .6))
            self.assertEqual(attacks[-1]['formula']['multiplier'], 1)
            self.assertFalse(u.charges['构造IV'])

    def test_781_removes_only_an_unprotected_lock_before_2227_checks_for_a_clear(self):
        for side in (0, 1):
            for removable in (True, False):
                b, u, v = self.duel(side, 4872, reserves=True)
                v.give('锁强化', 3, removable=removable)
                v.stages['acc'] = 1
                self.play(b, side, 38273)
                self.assertEqual(v.stages['acc'], int(not removable))
                self.assertEqual('switch:1' in b.actions(v.side), not removable)
                self.play(b, side, 38274)
                self.assertIn('switch:1', b.actions(v.side))

    def test_2227_cannot_clear_or_lock_on_missed_special_attack(self):
        for side in (0, 1):
            b, _, v = self.duel(side, 4872, reserves=True)
            v.give('避特攻', 1)
            v.stages['acc'] = 1
            report = self.play(b, side, 38273)
            attack, = [row for row in report['events'] if row['skill'] == 38273]
            self.assertEqual(attack['reason'], '未命中')
            self.assertEqual(v.stages['acc'], 1)
            self.assertIn('switch:1', b.actions(v.side))

    def test_2406_runs_after_pp_sync_and_before_1450_and_end_of_turn_recovery(self):
        for side in (0, 1):
            for immune in (False, True):
                b, u, v = self.duel(side, 4866, 4422)
                if immune:
                    v.give('免弱化', 2, removable=False)
                report = self.play(b, side, 29255, 36141)
                pp = [row['after'] for row in report['pp']
                      if row['skill'] == 29255 and row['target']['side'] == v.side]
                self.assertEqual(pp, [4]*5 + ([1]*5 if immune else []))
                drain, = [row for row in report['events']
                          if row['skill'] == 29255 and row['kind'] == '固定']
                self.assertEqual(drain['raw'], 640 if immune else 320)
                self.assertEqual(set(v.pp.values()), {2 if immune else 5})

    def test_2406_muted_status_move_spends_pp_without_lowering_enemy_stages_or_pp(self):
        for side in (0, 1):
            b, u, v = self.duel(side, 4866)
            u.give('属性命中失效', 1)
            before = v.stages.copy()
            report = self.play(b, side, 29255)
            changes = [row for row in report['pp'] if row['skill'] == 29255]
            self.assertEqual([(row['target']['side'], row['after']) for row in changes],
                             [(side, 4)])
            self.assertEqual(v.stages, before)

    def test_2407_mirror_spends_pp_before_damage_and_triggers_one_soul_response(self):
        for side in (0, 1):
            b, u, v = self.duel(side, 4866, 4866)
            self.assertEqual(sum(u.pp.values()), sum(v.pp.values()))
            report = self.play(b, side, 38251, 29256)
            loss, = [row for row in report['events'] if row['kind'] == '固定']
            self.assertEqual((loss['raw'], loss['loss'], loss['target']['side']), (20, 10, v.side))
            self.assertEqual([(row['target']['side'], row['move'], row['after'])
                              for row in report['pp'] if row['skill'] == 38251],
                             [(side, 38251, 14), (side, 38251, 15), (v.side, 38250, 24)])
