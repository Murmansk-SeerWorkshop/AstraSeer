"""Rule 5 trial callbacks with the state shared by soulmarks 1678 and 1805."""
from functools import partial
import unittest

from pvp import Battle, attack_rules
from pvp.state import Cast
from pvp.terms import skill_args
from pvp.trial_extra_l import hit, prepare, priority
from tests.pvp.test_trial_extra_l import isolated


cast = partial(isolated, hp=1200, enemy_panel={'hp': 3000, 'spd': 400})


class TrialSealClauses(unittest.TestCase):
    def test_1899_and_1904_are_pure_and_do_not_use_the_opening_count(self):
        b, c = cast(4468, 36386)
        u, v = c.user, c.target
        u.give('回合初永昌玺', 1, 4, removable=False)
        for count in (0, 1, 6):
            u.charges['永昌玺'] = count
            for stage in (-3, 0, 2):
                v.stages['acc'] = stage
                before = u.info(), v.info(), b.rng.getstate()
                for _ in range(2):
                    self.assertEqual(priority(b, u, 36386, 1899, ()), count)
                    self.assertEqual(priority(b, u, 36391, 1904, ()), 3 if stage > 0 else 0)
                self.assertEqual((u.info(), v.info(), b.rng.getstate()), before)

    def test_1900_distinguishes_absence_from_failed_purge_or_failed_control(self):
        for case in ('empty', 'locked', 'immune', 'purged'):
            with self.subTest(case=case):
                b, c = cast(4468, 36386)
                u, v = c.user, c.target
                u.charges['永昌玺'] = 5
                v.give('留存', 1, removable=False)
                if case != 'empty':
                    v.give('增伤', 2, later=True)
                if case == 'locked':
                    v.give('锁回合', 1)
                if case == 'immune':
                    v.give('免异常', 1, removable=False)
                v.acted = True
                self.assertIs(hit(b, c, 1900, skill_args(c.id, 1900, 2)), case != 'locked')
                self.assertEqual('增伤' in v.effects, case == 'locked')
                self.assertEqual(v.value('留存'), 1)
                self.assertEqual(v.status.get('疲惫'), 3 if case == 'purged' else None)
                self.assertEqual(u.charges['永昌玺'], 6 if case == 'empty' else 5)

    def test_28212_strengthens_before_grant_then_drains_per_pair_of_seals(self):
        for before, after, step, loss in ((0, 2, 1, 221), (2, 4, 1, 442), (3, 5, 2, 442),
                                          (5, 6, 2, 663), (6, 6, 2, 663)):
            with self.subTest(before=before):
                b, c = cast(4468, 28212)
                u, v = c.user, c.target
                u.hp, u.charges['永昌玺'] = 300, before
                self.assertIs(hit(b, c, 1901, skill_args(c.id, 1901, 2)), True)
                self.assertIs(hit(b, c, 1902, skill_args(c.id, 1902, 1)), before != after)
                self.assertIs(hit(b, c, 1903, skill_args(c.id, 1903, 2)), True)
                self.assertEqual((set(u.stages.values()), u.charges['永昌玺']), ({step}, after))
                self.assertEqual((u.hp, v.hp), (300+loss, 3000-loss))

    def test_1903_respects_fixed_resistance_and_does_not_spend_seals(self):
        b, c = cast(4468, 28212)
        u, v = c.user, c.target
        args = skill_args(c.id, 1903, 2)
        u.hp, u.charges['永昌玺'] = 100, 1
        self.assertIs(hit(b, c, 1903, args), False)
        v.resist['固定'] = 50
        u.charges['永昌玺'] = 4
        self.assertIs(hit(b, c, 1903, args), True)
        self.assertEqual((u.hp, v.hp, u.charges['永昌玺']), (321, 2779, 4))
        v.give('免固定', 1)
        self.assertIs(hit(b, c, 1903, args), False)

    def test_1905_applies_only_to_this_cast_and_uses_the_stronger_existing_rate(self):
        for seals, charged, timed, defense in ((2, 0, 0, 400), (3, 0, 0, 252),
                                               (4, 25, 0, 252), (5, 50, 0, 200), (6, 0, 40, 240)):
            with self.subTest(seals=seals):
                b, c = cast(4468, 36391)
                u, v = c.user, c.target
                u.charges['永昌玺'] = seals
                c.hit_muted = True  # 1905 is inherent and still applies.
                if charged:
                    b.grant_next_ignore_defense(u, charged)
                if timed:
                    u.give('忽略双防', 1, timed)
                self.assertIs(prepare(b, c, 1905, ()), seals >= 3)
                self.assertEqual(attack_rules.stats(c, 'spa', 'spd', rules_version=5)[1], defense)
                self.assertEqual(u.charges['下次忽略双防'], 0)
                self.assertEqual((u.charges['永昌玺'], v.base['spd']), (seals, 400))
                self.assertIsNone(Cast(u, v, c.move, True).ignore_defense)

    def test_2106_transfers_before_comparison_and_checks_even_at_cap(self):
        for up in range(5):
            with self.subTest(up=up):
                b, c = cast(4599, 28583)
                u, v = c.user, c.target
                u.memory['命起'], u.memory['魂落'] = up, 4-up
                u.hp = 1100
                v.resist['百分比'] = 25
                self.assertIs(hit(b, c, 2106, skill_args(c.id, 2106, 1)), True)
                after = min(4, up+1)
                self.assertEqual((u.memory['命起'], u.memory['魂落']), (after, 4-after))
                self.assertEqual((u.hp, v.hp), (1200, 2100) if after > 2 else (1100, 3000))

    def test_2106_never_creates_soul_state_or_converts_blocked_healing_to_zero_damage(self):
        b, c = cast(4599, 28583)
        u, v = c.user, c.target
        u.memory.clear()
        args = skill_args(c.id, 2106, 1)
        self.assertIs(hit(b, c, 2106, args), False)
        self.assertFalse(u.memory)
        u.memory['命起'], u.memory['魂落'] = 2, 2
        u.hp = 500
        u.give('禁疗', 1)
        self.assertIs(hit(b, c, 2106, args), True)
        self.assertEqual((u.hp, v.hp), (500, 1800))


def _match(uid, side, *, reserve=None, enemy_hp=9400):
    team = [dict(uid=uid, panel={'hp': 2400, 'spe': 330})]
    if reserve:
        team.append(reserve)
    enemy = [dict(uid=2724, panel={'hp': enemy_hp, 'spe': 301, 'spd': 400})]
    left, right = (team, enemy) if side == 0 else (enemy, team)
    b = Battle(left, right, experimental=True, rules_version=5, seed=2, audit=True)
    return b, b.front(side), b.front(1-side)


def _step(b, u, move, opponent=12011):
    b.step(*((move, opponent) if u.side == 0 else (opponent, move)))
    report = b.ledger.report(b)
    triggered = [row['effect_id'] for rule in report['rules']
                 if rule['triggered'] and rule['skill'] == move
                 for row in rule.get('seerapi', ())]
    return triggered, [e for e in report['events'] if e['skill'] == move]


class TrialSealBattles(unittest.TestCase):
    def test_seals_across_five_turns_with_a_buffed_target_on_either_side(self):
        for side in (0, 1):
            with self.subTest(side=side):
                b, u, v = _match(4468, side)
                u.hp = 1000
                self.assertEqual((b.priority(side, 36386), b.priority(side, 36391)), (2, 0))
                # 天下一国先读2方强化、再按4方吸取，战阶末因对方出招扣1方。
                effects, events = _step(b, u, 28212, 23977)
                self.assertEqual(effects, [1901, 1902, 1903, 843])
                self.assertEqual((set(u.stages.values()), u.hp, u.charges['永昌玺']), ({1}, 1442, 3))
                self.assertEqual(events[0]['loss'], 442)
                self.assertEqual((b.priority(side, 36386), b.priority(side, 36391)), (5, 5))
                self.assertLess(u.stat('spe'), v.stat('spe'))
                _, events = _step(b, u, 28212)
                self.assertEqual(b.initiative[0], side)
                self.assertEqual((u.stages['spa'], events[0]['loss'], u.charges['永昌玺']), (3, 442, 4))
                self.assertEqual(b.priority(side, 36386), 6)
                # 化蝶魅影特防+2。命中效果被抑制，固有穿防与魂印附伤仍各自生效。
                u.charges['命中失效'] = 1
                effects, events = _step(b, u, 36391)
                self.assertIn(1905, effects)
                self.assertEqual(events[0]['formula']['defense'], 504)
                self.assertEqual((events[1]['reason'], events[1]['raw']), ('永昌玺', 148))
                self.assertIn('弹控', v.effects)
                # 君命先消弹控再疲惫。未能行动使魂印加1方，下一次空消得1方再扣1方。
                effects, events = _step(b, u, 36386)
                self.assertEqual(effects, [1900, 761])
                self.assertEqual(events[0]['formula']['defense'], 800)
                self.assertNotIn('弹控', v.effects)
                self.assertEqual((v.uses[12011], u.charges['永昌玺']), (2, 4))
                self.assertEqual((b.priority(side, 36386), b.priority(side, 36391)), (4, 3))
                _step(b, u, 36386)
                self.assertEqual((v.uses[12011], u.charges['永昌玺']), (3, 4))

    def test_1900_immunity_and_locked_effects_never_grant_the_empty_purge_seal(self):
        for locked in (False, True):
            with self.subTest(locked=locked):
                b, u, v = _match(4468, 1)
                _step(b, u, 28212, 23977)
                self.assertTrue(v.value('固有免控'))
                if locked:
                    v.give('锁回合', 1)
                effects, _ = _step(b, u, 36386)
                self.assertEqual(1900 in effects, not locked)
                self.assertEqual('弹控' in v.effects, locked)
                self.assertEqual((v.uses[12011], u.charges['永昌玺']), (1, 2))

    def test_muted_or_invalid_cast_does_not_grant_seals_or_drain(self):
        for blocked in ('属性命中失效', '封属'):
            with self.subTest(blocked=blocked):
                b, u, v = _match(4468, 0)
                u.give(blocked, 1)
                self.assertEqual(_step(b, u, 28212), ([], []))
                self.assertEqual((u.charges['永昌玺'], u.stages['spa'], v.hp), (1, 0, v.maxhp))
                u.charges['命中失效'] = 1
                self.assertEqual(_step(b, u, 36386)[0], [])
                self.assertEqual((u.charges['永昌玺'], b.priority(0, 36386)), (0, 0))
                effects, events = _step(b, u, 36391)
                self.assertNotIn(1905, effects)
                self.assertEqual(events[0]['formula']['defense'], 400)

    def test_2106_uses_real_soul_state_across_switches_and_resistance(self):
        for side in (0, 1):
            with self.subTest(side=side):
                b, u, v = _match(4599, side, reserve=4468)
                v.resist['百分比'] = 25
                u.give('属性命中失效', 1)
                self.assertNotIn(2106, _step(b, u, 28583)[0])
                self.assertEqual((u.memory['命起'], u.memory['魂落'], v.hp), (2, 2, v.maxhp))
                effects, events = _step(b, u, 28583)
                self.assertEqual(effects[0], 2106)
                self.assertEqual([e['kind'] for e in events[:2]], ['恢复', '百分比'])
                self.assertEqual((events[1]['raw'], events[1]['loss']), (2400, 1800))
                _step(b, u, 'switch:1')
                _step(b, u, 'switch:0')
                self.assertEqual((u.entries, u.memory['命起'], u.memory['魂落']), (2, 3, 1))
                _, events = _step(b, u, 28583, 23977)
                self.assertEqual((u.memory['命起'], u.memory['魂落'], events[1]['loss']), (4, 0, 1800))
