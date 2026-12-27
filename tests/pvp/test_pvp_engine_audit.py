"""Rule 5 audit cases for attack reactions and direct HP loss on the bench."""
import unittest

from pvp import Battle
from pvp.catalog import loadout
from pvp.session import FORMAT, Match, canonical, outcome
from pvp.state import Cast
from pvp.terms import source_versions


def with_move(uid, mid, *, speed=None):
    moves = [m.id for m in loadout(uid)]
    if mid not in moves:
        moves[0] = mid
    return dict(uid=uid, moves=moves, panel={'spe': speed} if speed else {})


class ReceivedAttack(unittest.TestCase):
    def play(self, left, right, seed, *turns, version=5):
        match = Match([left], [right], seed=seed, rules_version=version)
        b = match.battle
        for commands in turns:
            for side, move in enumerate(commands):
                self.assertIn(move, b.actions(side))
            match.play(*commands)
            trace = match.steps[-1]['trace']
            self.assertFalse(any(e['residual'] for e in trace['net']))
        record = dict(format=FORMAT, seerapi=source_versions(), setup=match.setup,
                      opening=b.opening, opening_trace=match.opening_trace,
                      steps=match.steps, result=outcome(b))
        replay = Match.replay(canonical(record))
        self.assertEqual(b.rng.getstate(), replay.battle.rng.getstate())
        attacks = [e for e in trace['events'] if e['kind'] == '攻击' and e['source']['side'] == 1]
        self.assertEqual(len(attacks), 1)
        return b.front(1), attacks[0]

    def test_1322_a_miss_cannot_trigger_the_failed_sleep_penalty(self):
        attacker, hit = self.play(3673, 3586, 1, (26274, 38119))
        self.assertEqual(hit['reason'], '未命中')
        self.assertEqual(attacker.down, 0)

    def test_1200_no_paralysis_on_miss_but_old_tapes_keep_it(self):
        for version in range(1, 6):
            attacker, hit = self.play(4946, 3056, 2, (29455, 19368), version=version)
            self.assertEqual(hit['reason'], '未命中')
            self.assertEqual('麻痹' in attacker.status, version < 5)

    def test_164_a_miss_cannot_inflict_fatigue(self):
        attacker, hit = self.play(with_move(3311, 23686), 3056, 15, (23686, 19368))
        self.assertEqual(hit['reason'], '未命中')
        self.assertNotIn('疲惫', attacker.status)

    def test_190_boosts_survive_a_miss(self):
        attacker, hit = self.play(with_move(4354, 24930, speed=900), 3056, 17,
                                  (24930, 19369), (24930, 19368))
        self.assertEqual(hit['reason'], '未命中')
        self.assertEqual((attacker.stages['atk'], attacker.stages['spe']), (2, 2))

    def test_1126_a_prior_miss_is_not_an_extra_pp_clear(self):
        for version in (4, 5):
            attacker, hit = self.play(with_move(3311, 30468, speed=1), 3056, 15,
                                      (30468, 19368), version=version)
            self.assertEqual(hit['reason'], '未命中')
            self.assertEqual(sum(n == 0 for n in attacker.pp.values()), 3 if version == 4 else 2)

    def test_1322_still_works_on_a_hit(self):
        attacker, hit = self.play(3673, 3056, 1, (26274, 19368))
        self.assertGreater(hit['loss'], 0)
        self.assertIn('睡眠', attacker.status)

    def test_zero_damage_and_muted_hit_clauses_still_count_as_an_attack_that_landed(self):
        for mode in ('shield', 'immune', 'muted'):
            b = Battle([3056], [dict(uid=4422, panel={'hp': 8000})], seed=1)
            u, v = b.front(0), b.front(1)
            v.give('鸣天', 1)
            u.give('必中', 1)
            if mode == 'shield':
                v.shield = 8000
            elif mode == 'immune':
                b.grant_attack_immunity(v, 1)
            else:
                u.charges['命中失效'] = 1
            c = b.execute(u, 19368, True)
            self.assertFalse(c.invalid or c.missed)
            self.assertEqual(c.damage == 0, mode != 'muted')
            self.assertEqual(v.temp['被攻击'], 1)
            self.assertIn('麻痹', u.status)

    def test_invalid_attacks_and_misses_never_consume_the_reaction_draw(self):
        for flag in ('invalid', 'missed', 'bonus'):
            b = Battle([3056], [4422], seed=3)
            u, v = b.front(0), b.front(1)
            v.give('受击疲惫', 1, .6)
            v.give('地岩装甲', 1)
            u.stages['atk'] = 2
            rng = b.rng.getstate()
            b.after_use(Cast(u, v, u.skills[19368], True, **{flag: True}))
            self.assertEqual(b.rng.getstate(), rng)
            self.assertEqual((u.stages['atk'], v.temp['被攻击']), (2, 0))

    def test_attack_use_responses_are_independent_of_landing(self):
        for flag in ('invalid', 'missed'):
            for marker in ('六芒', '霸威', '生命长河', '繁荫', None):
                b = Battle([3056], [4422 if marker else 3586], seed=3)
                u, v = b.front(0), b.front(1)
                if marker:
                    v.give(marker, 1)
                b.after_use(Cast(u, v, u.skills[19368], True, **{flag: True}))
                if marker in ('繁荫', '生命长河'):
                    self.assertIn('感染', u.status)
                elif marker == '霸威':
                    self.assertEqual(set(v.stages.values()), {1})
                else:
                    self.assertEqual(sum(n == 0 for n in u.pp.values()), 2 if marker else 1)
                self.assertEqual(v.temp['被攻击'], 0)

    def test_direct_call_defaults_to_a_landed_attack(self):
        b = Battle([3056], [4422])
        u, v = b.front(0), b.front(1)
        v.give('鸣天', 1)
        b.on_attacked(u, v, 0)
        self.assertIn('麻痹', u.status)


class BenchDirectLoss(unittest.TestCase):
    def test_1724_blocks_direct_loss_from_either_bag_and_keeps_an_audit_event(self):
        for left, right in (([3056], [3673, 4500]), ([3056, 4500], [3673, 4422])):
            b = Battle(left, right, audit=True)
            u, v = b.front(0), b.teams[1][1]
            original = v.hp
            for kind in ('扣除体力', '直接扣除', '汲取'):
                amount = v.maxhp//4
                b.set_hp(v, max(1, v.hp-amount), kind, src=u)
                self.assertEqual(v.hp, original)
                event = b.ledger.report(b)['events'][-1]
                self.assertEqual((event['kind'], event['reason'], event['raw']), (kind, '场下保护', amount))
                self.assertEqual((event['loss'], event['net_loss']), (0, 0))
                self.assertEqual((event['source']['side'], event['target']['slot']), (0, 1))
            self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_1724_does_not_protect_the_active_slot_or_block_increases_consumption_and_caps(self):
        b = Battle([3056, 4500], [3673, 4422], audit=True)
        u, active, spare = b.front(0), b.front(1), b.teams[1][1]
        b.set_hp(active, 200, '扣除体力', src=u)
        self.assertEqual(active.hp, 200)
        b.set_hp(spare, 100, '消耗')
        self.assertEqual(spare.hp, 100)
        b.set_hp(spare, 200, '增加体力')
        self.assertEqual(spare.hp, 200)
        b.limit_hp(spare, 150)
        self.assertEqual((spare.hp, spare.maxhp), (150, 150))
        self.assertFalse(any(e['residual'] for e in b.ledger.report(b)['net']))

    def test_unprotected_direct_debit_and_old_versions_retain_the_one_hp_floor(self):
        for version in range(1, 6):
            b = Battle([3056, 4500] if version < 5 else [3056], [3673, 4422],
                       rules_version=version, audit=True)
            u, v = b.front(0), b.teams[1][1]
            b.set_hp(v, 10, '消耗')
            b.set_hp(v, max(1, v.hp-v.maxhp//4), '扣除体力', src=u)
            self.assertEqual(v.hp, 1)
            self.assertEqual(b.ledger.report(b)['events'][-1]['loss'], 9)
