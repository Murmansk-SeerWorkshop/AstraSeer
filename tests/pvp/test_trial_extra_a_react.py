"""Timed trial reactions. Exercise the registered callbacks through real casts."""
import unittest
from unittest.mock import patch

from pvp import Battle, trial_extra_a as extra
from pvp.catalog import loadout
from pvp.session import Match
from pvp.state import Cast
from pvp.terms import references
from tests.pvp.clause_fixture import clause_battle
from tests.pvp.test_trial_session import record


CASES = ((4995, 20567, 44), (2724, 21028, 44), (4942, 21669, 152),
         (4125, 22560, 462), (4800, 38104, 525), (3507, 23455, 592),
         (3507, 23453, 614), (4258, 27639, 1645))


def actor(uid, sid):
    moves = [m.id for m in loadout(uid, experimental=True)]
    moves[1] = sid
    return dict(uid=uid, moves=moves, panel={'hp': 9000})


def setup(uid, sid, *, foe=4732, version=5):
    b = clause_battle([actor(uid, sid), 4586], [dict(uid=foe, panel={'hp': 9000})],
                      rules_version=version, experimental=True, audit=True)
    u, v = b.front(0), b.front(1)
    return b, Cast(u, v, u.skills[sid], True)


def arm(b, c, eid):
    args, = (tuple(a) for key, a in references()['skills'][str(c.id)] if key == eid)
    return extra.hit(b, c, eid, args)


def advance(b):
    b.turn += 1
    for side in (0, 1):
        unit = b.front(side)
        unit.turn = b.turn
        unit.reset_turn()


class Reactions(unittest.TestCase):
    def test_sources_require_hit_and_exact_args_in_rule_five(self):
        for uid, sid, eid in CASES:
            args, = (tuple(a) for key, a in references()['skills'][str(sid)] if key == eid)
            self.assertIn('hit', extra.compile_clause(sid, eid, args))
            self.assertIsNone(extra.compile_clause(sid, eid, (*args, 1)))
            for flag in ('missed', 'invalid', 'hit_muted', 'bonus', 'old'):
                b, c = setup(uid, sid, version=4 if flag == 'old' else 5)
                if flag != 'old':
                    setattr(c, flag, True)
                before = b.snapshot(), b.rng.getstate()
                self.assertFalse(arm(b, c, eid))
                self.assertEqual((b.snapshot(), b.rng.getstate()), before)

    def test_real_openings_and_replay_from_cast_to_listener(self):
        for uid, sid, eid in CASES:
            with self.subTest(sid=sid):
                if eid in (44, 462, 525, 592):
                    enemy = dict(uid=4697)
                    rival = 37685
                else:
                    enemy = dict(uid=4732, moves=[10008, 10037, 20002, 20017])
                    rival = 10008 if eid == 614 else 20017
                enemy['panel'] = {'hp': 9000, 'spe': 1}
                seed = {525: 3, 592: 22}.get(eid, 2)
                match = Match([actor(uid, sid)], [enemy], rules_version=5, experimental=True, seed=seed)
                match.play(sid, rival)
                if eid == 592:
                    match.play(31480, rival)
                trace = match.steps[-1]['trace']
                self.assertTrue(any(r.get('source_skill') == sid and r['triggered']
                                    and any(z['effect_id'] == eid for z in r.get('seerapi', []))
                                    for r in trace['rules']))
                self.assertTrue(all(n['residual'] == 0 for n in trace['net']))
                Match.replay(record(match), experimental=True)

    def test_44_precedes_816_reflection_and_does_not_reduce_twice(self):
        b, c = setup(4995, 20567, foe=4697)
        u, v = c.user, c.target
        for sid in (20567, 29463):
            self.assertFalse(b.execute(u, sid, True).invalid)
            advance(b)
        self.assertEqual(u.charges['免伤反真'], 1)
        source = b, u, v, 20567, 44, (3,)
        attack = Cast(v, u, v.skills[37683], True)
        self.assertEqual(extra.before_guard(*source, '攻击', 200, attack), 100)
        self.assertEqual(extra.incoming_damage(*source, '攻击', 200, attack), 200)
        self.assertEqual(b.damage(v, u, 200, '攻击', cast=attack), 0)
        self.assertEqual(v.hp, v.maxhp-100)
        self.assertEqual(b.damage(v, u, 200, '攻击', cast=Cast(v, u, attack.move, True)), 100)
        self.assertEqual(u.hp, u.maxhp-100)
        self.assertEqual([e.get('prevented') for e in b.ledger.report(b)['events']
                          if e['kind'] == '攻击'], [100, None])

    def test_44_requires_a_current_special_hit_and_an_active_source(self):
        b, c = setup(4995, 20567, foe=4697)
        u, v = c.user, c.target
        source = b, u, v, c.id, 44, (3,), '攻击', 200
        attack = Cast(v, u, v.skills[37683], True)
        self.assertEqual(extra.before_guard(*source, attack), 200)
        self.assertTrue(arm(b, c, 44))
        for flag in ('missed', 'invalid', 'bonus'):
            failed = Cast(v, u, attack.move, True)
            setattr(failed, flag, True)
            self.assertEqual(extra.before_guard(*source, failed), 200)
        self.assertEqual(extra.before_guard(*source, None), 200)
        self.assertEqual(extra.before_guard(*source, attack), 100)
        v.entries += 1
        self.assertEqual(extra.before_guard(*source, attack), 200)
        self.assertTrue(b.purge(u))
        self.assertEqual(extra.before_guard(*source, Cast(v, u, attack.move, True)), 200)

    def test_44_precedes_one_reflection_charge_across_every_special_segment(self):
        b, c = setup(4995, 20567, foe=4697)
        u, v = c.user, c.target
        for sid in (20567, 29463):
            b.execute(u, sid, True)
            advance(b)
        v.give('必中', 1)
        attack = b.execute(v, 37685, True)
        events = [e for e in b.ledger.report(b)['events'] if e['skill'] == 37685]
        reduced = [e['raw']//2 for e in events if e['kind'] == '攻击']
        reflected = [e['loss'] for e in events if e['kind'] == '真实' and e['reason'] == '免伤反真']
        self.assertGreater(attack.hits, 1)
        self.assertEqual((attack.damage, u.charges['免伤反真']), (0, 0))
        self.assertEqual(len(reduced), attack.hits)
        self.assertEqual(reflected, reduced)

    def test_44_816_match_reflects_only_the_reduced_special_attack(self):
        for side in (0, 1):
            owner = [actor(4995, 20567)]  # Also carries 29463 (816).
            # High PP prevents soul 2144's separate immunity from preceding 816.
            foe = [dict(uid=4697, moves=[20645, 20736, 10018, 37683],
                        panel={'hp': 8000, 'spe': 10})]
            left, right = (foe, owner) if side else (owner, foe)
            match = Match(left, right, experimental=True, seed=1, rules_version=5)
            for mine, theirs in ((20567, 20736), (29463, 20736), (38549, 37683)):
                commands = (theirs, mine) if side else (mine, theirs)
                match.play(*commands)
            trace = match.steps[-1]['trace']
            attack, reflected = (e for e in trace['events']
                                 if e['skill'] == 37683 and e['kind'] in ('攻击', '真实'))
            self.assertEqual((attack['loss'], reflected['kind']), (0, '真实'))
            self.assertGreater(attack['raw'], 0)
            self.assertEqual(attack['prevented'], attack['raw']//2)
            self.assertEqual(reflected['loss'], attack['prevented'])
            self.assertTrue(all(n['residual'] == 0 for n in trace['net']))
            replay = Match.replay(record(match), experimental=True)
            self.assertEqual(match.battle.rng.getstate(), replay.battle.rng.getstate())

    def test_44_special_only_before_shield_and_acted_clock(self):
        for uid, sid, turns in ((4995, 20567, 3), (2724, 21028, 5)):
            b, c = setup(uid, sid, foe=4697)
            u, v = c.user, c.target
            special = Cast(v, u, v.skills[37683], True)
            v.acted = True
            self.assertTrue(arm(b, c, 44))
            self.assertEqual(b.damage(v, u, 101, '攻击', cast=special), 101)
            advance(b)
            u.shield = 19
            self.assertEqual(b.damage(v, u, 101, '攻击', cast=special), 31)
            self.assertEqual(b.damage(v, u, 101, '固定'), 101)
            self.assertEqual(b.damage(v, u, 101, '百分比'), 101)
            self.assertEqual(b.damage(v, u, 101, '真实'), 101)
            special.ignore_reduction = .5
            self.assertEqual(b.damage(v, u, 100, '攻击', cast=special), 75)
            special.ignore_reduction = 0
            v.temp['减伤上限'] = 1
            self.assertEqual(b.damage(v, u, 100, '攻击', cast=special), 70)
            self.assertEqual(b.damage(v, u, 90, '攻击', cast=special), 63)
            special.ignore_reduction = .2
            self.assertEqual(b.damage(v, u, 125, '攻击', cast=special), 95)
            special.ignore_reduction = 1
            self.assertEqual(b.damage(v, u, 99, '攻击', cast=special), 99)
            special.ignore_reduction = 0
            for _ in range(turns-1):
                advance(b)
            self.assertEqual(b.damage(v, u, 101, '攻击', cast=special), 50)
            advance(b)
            self.assertEqual(b.damage(v, u, 101, '攻击', cast=special), 101)
        b, c = setup(4995, 20567)
        u, v = c.user, c.target
        arm(b, c, 44)
        physical = Cast(v, u, v.skills[37812], True)
        self.assertEqual(b.damage(v, u, 101, '攻击', cast=physical), 101)

    def test_152_and_614_match_class_even_if_actual_use_is_invalid(self):
        for uid, sid, eid, right, wrong, turns in ((4942, 21669, 152, 28976, 37812, 5),
                                                   (3507, 23453, 614, 37812, 28976, 2)):
            b, c = setup(uid, sid)
            u, v = c.user, c.target
            v.acted = True
            self.assertTrue(arm(b, c, eid))
            v.charges['技能无效'] = 4
            for mid in (right, wrong):
                self.assertTrue(b.execute(v, mid, False).invalid)
                self.assertFalse(v.status)
                advance(b)
            for _ in range(turns-2):
                advance(b)
            self.assertTrue(b.execute(v, right, False).invalid)
            self.assertIn('冻伤', v.status)
            self.assertEqual(u.attempts, [('冻伤', 1)])
            advance(b)
            self.assertTrue(b.execute(v, right, False).invalid)
            self.assertNotIn('冻伤', v.status)

    def test_462_one_reflection_per_landed_attack_including_zero_damage(self):
        for uid in (4125, 4532, 4502):
            b, c = setup(uid, 22560, foe=4697)
            u, v = c.user, c.target
            self.assertTrue(arm(b, c, 462))
            v.give('必中', 2)
            v.charges['技能无效'] = 1
            self.assertTrue(b.execute(v, 37685, False).invalid)
            self.assertEqual(v.hp, v.maxhp)
            u.give('免攻击', 1)
            attack = b.execute(v, 37685, False)
            self.assertGreater(attack.hits, 1)
            self.assertEqual((attack.damage, u.hp, v.hp), (0, u.maxhp, v.maxhp-100))
            v.give('弹粉', 2)
            b.execute(v, 37685, False)
            self.assertEqual((u.hp, v.hp), (u.maxhp, v.maxhp-100))
            reflected = [e for e in b.ledger.report(b)['events'] if e['kind'] == '固定']
            self.assertEqual([e['raw'] for e in reflected], [100, 100])
            self.assertEqual([e['loss'] for e in reflected], [100, 0])
            self.assertTrue(b.purge(u))
            self.assertTrue(b.purge(v))
            b.execute(v, 37685, False)
            self.assertEqual(v.hp, v.maxhp-100)

    def test_525_single_roll_for_multihit_and_new_roll_for_second_cast(self):
        b, c = setup(4800, 38104, foe=4697)
        u, v = c.user, c.target
        self.assertTrue(arm(b, c, 525))
        v.give('必中', 1)
        chance, rolls = b.chance, iter((.6499, .65))

        def draw(p, **options):
            return next(rolls) < p if p == .65 else chance(p, **options)

        with patch.object(b, 'chance', side_effect=draw):
            self.assertEqual(b.damage(v, u, 40, '固定'), 40)
            self.assertEqual(b.damage(v, u, 40, '攻击'), 40)
            v.charges['技能无效'] = 1
            self.assertTrue(b.execute(v, 37685, False).invalid)
            first = b.execute(v, 37685, False)
            self.assertGreater(first.hits, 1)
            self.assertFalse(first.invalid)
            self.assertEqual(first.damage, 0)
            second = b.execute(v, 37685, False)
            self.assertGreater(second.damage, 0)
            self.assertTrue(b.purge(u))
            self.assertGreater(b.execute(v, 37685, False).damage, 0)
        self.assertIsNone(next(rolls, None))

    def test_525_failed_source_does_not_draw_on_later_attacks(self):
        for key, flag in (('避特攻', 'missed'), ('技能无效', 'invalid'), ('命中失效', 'hit_muted')):
            b, c = setup(4800, 38104, foe=4697)
            u, v = c.user, c.target
            if flag == 'missed':
                v.give(key, 1)
            else:
                u.charges[key] = 1
                u.give('必中', 1)
            self.assertTrue(getattr(b.execute(u, c.id, True), flag))
            with patch.object(b, 'chance', wraps=b.chance) as draws:
                self.assertGreater(b.execute(v, 37685, False).damage, 0)
                self.assertFalse(any(call.args[0] == .65 for call in draws.call_args_list))

    def test_525_mirrored_first_use_rolls_are_independent(self):
        team = [actor(4800, 38104)]
        b = clause_battle(team, team, rules_version=5, experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        for owner, target in ((u, v), (v, u)):
            owner.give('必中', 1)
            self.assertTrue(arm(b, Cast(owner, target, owner.skills[38104], True), 525))
        chance, results = b.chance, iter((True, False))

        def draw(p, **options):
            return next(results) if p == .65 else chance(p, **options)

        with patch.object(b, 'chance', side_effect=draw):
            self.assertEqual(b.execute(u, 38104, True).damage, 0)
            self.assertGreater(b.execute(v, 38104, False).damage, 0)
        self.assertIsNone(next(results, None))

    def test_592_next_three_turns_roll_once_per_turn_even_on_miss_or_invalid(self):
        b, c = setup(3507, 23455)
        u, v = c.user, c.target
        rec = (b, u, v, 23455, 592, (3, 40, 15))
        attack = Cast(u, v, u.skills[31480], False)
        self.assertFalse(extra.used(*rec, attack))
        self.assertTrue(arm(b, c, 592))
        with patch.object(b.rng, 'random', side_effect=(.40, .399, .1)) as roll:
            self.assertFalse(extra.used(*rec, attack))
            for flag, ok in (('invalid', False), ('missed', True), ('hit_muted', True)):
                advance(b)
                self.assertFalse(extra.used(*rec, c))
                test = Cast(u, v, attack.move, False)
                setattr(test, flag, True)
                self.assertIs(extra.used(*rec, test), ok)
                self.assertEqual('冰封' in v.status, ok)
                b.cleanse(v)
                self.assertFalse(extra.used(*rec, attack))
            advance(b)
            self.assertFalse(extra.used(*rec, attack))
            self.assertEqual(roll.call_count, 3)

    def test_1645_coexists_with_716_and_preserves_an_already_granted_charge(self):
        b, c = setup(4258, 27639)
        u, v = c.user, c.target
        self.assertFalse(b.execute(u, c.id, True).invalid)
        v.charges['技能无效'] = 2
        self.assertTrue(b.execute(v, 37812, False).invalid)
        self.assertEqual(list(v.pp.values()).count(0), 1)
        self.assertFalse(u.charges['下次攻击减伤'])
        status = next(mid for mid, m in v.skills.items() if not m.attack and v.pp[mid])
        self.assertTrue(b.execute(v, status, False).invalid)
        self.assertEqual(u.charges['下次攻击减伤'], 1)
        self.assertTrue(b.purge(u))
        self.assertEqual(b.damage(v, u, 100, '固定'), 100)
        self.assertEqual(b.damage(v, u, 101, '攻击'), 50)
        self.assertEqual(b.damage(v, u, 101, '攻击'), 101)
        b.execute(v, status, False)
        self.assertFalse(u.charges['下次攻击减伤'])

    def test_1645_shares_one_charge_with_1265_until_departure(self):
        spec = actor(4258, 27639)
        spec['moves'][2] = 27637
        for order in ((27637, 27639), (27639, 27637)):
            b = clause_battle([spec, 4586], [4732], rules_version=5, experimental=True)
            u, v = b.front(0), b.front(1)
            for sid in order:
                self.assertFalse(b.execute(u, sid, True).invalid)
                if sid == 27639:
                    v.charges['技能无效'] = 1
                    self.assertTrue(b.execute(v, 28976, False).invalid)
                self.assertEqual(u.charges['下次攻击减伤'], 1)
            self.assertTrue(b.purge(u))
            self.assertEqual(u.charges['下次攻击减伤'], 1)
            b.switch(0, 1)
            b.switch(0, 0)
            self.assertFalse(u.charges['下次攻击减伤'])

    def test_1645_is_ordinary_across_segments_and_combines_with_extra_half(self):
        for extra_half in (False, True):
            b, c = setup(4258, 27639, foe=4697)
            u, v = c.user, c.target
            b.execute(u, c.id, True)
            v.charges['技能无效'] = 1
            self.assertTrue(b.execute(v, 28906, False).invalid)
            b.purge(u)
            self.assertEqual((u.charges['下次攻击减伤'], u.charges['减半']), (1, 0))
            u.give('减伤', 2, .2)
            if extra_half:
                u.charges['减半'] = 1
            v.give('必中', 1)
            attack = b.execute(v, 37685, True)
            events = [e for e in b.ledger.report(b)['events']
                      if e['skill'] == 37685 and e['kind'] == '攻击']
            self.assertGreater(attack.hits, 1)
            self.assertEqual(len(events), attack.hits)
            self.assertEqual([e['loss'] for e in events],
                             [e['raw'] * 30 // 100 // (2 if extra_half else 1) for e in events])
            self.assertFalse(u.charges['减半'] or u.charges['下次攻击减伤'])
            self.assertEqual(b.damage(v, u, 100, '攻击'), 80)

    def test_live_mirror_sources_do_not_survive_switch_or_cross_sides(self):
        team = [actor(4942, 21669), 4732]
        b = Battle(team, team, experimental=True, rules_version=5, audit=True)
        left, right = b.front(0), b.front(1)
        self.assertFalse(b.execute(left, 21669, True).invalid)
        self.assertFalse(b.execute(right, 21669, False).invalid)
        self.assertIn('冻伤', right.status)
        self.assertNotIn('冻伤', left.status)
        self.assertFalse(b.execute(left, 21669, True).invalid)
        self.assertIn('冻伤', left.status)
        b.switch(0, 1)
        b.switch(0, 0)
        b.cleanse(right)
        self.assertFalse(b.execute(right, 21669, False).invalid)
        self.assertNotIn('冻伤', right.status)
