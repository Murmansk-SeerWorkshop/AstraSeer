"""Exercise multi-stage and shared clauses through real casts and rule-5 replays."""
import unittest

from pvp import trial_effects, trial_extra_a, trial_extra_g
from pvp.catalog import loadout
from pvp.session import Match
from pvp.state import Cast
from tests.pvp.test_trial_extra_a import fixture
from tests.pvp.test_trial_session import record


def _lead(uid, hp, speed, replacements=()):
    moves = [m.id for m in loadout(uid, experimental=True)]
    moves[:len(replacements)] = replacements
    return dict(uid=uid, moves=moves, panel={'hp': hp, 'spe': speed})


def _match(uid, foe, *, side=0, hp=6000, foe_hp=6000, moves=(), seed=1, version=5):
    actor = [_lead(uid, hp, 500), 4586]
    if (uid, foe) == (4004, 3491):
        # Stay above the 300 pre-reduction sleep threshold of soul 1736.
        actor[0]['panel'].update(atk=900, spa=900)
    opponent = [_lead(foe, foe_hp, 250, moves), 3739]
    left, right = (opponent, actor) if side else (actor, opponent)
    return Match(left, right, rules_version=version, experimental=True, seed=seed)


def _play(game, side, mine, theirs):
    return game.play(theirs, mine) if side else game.play(mine, theirs)


def _rules(game, eid):
    return [r for step in game.steps for r in step['trace']['rules']
            if any(t['effect_id'] == eid for t in r.get('seerapi', ()))]


def _formula(trace, sid):
    event, = (e for e in trace['events'] if e['kind'] == '攻击' and e['skill'] == sid)
    return event['formula']


class JointG(unittest.TestCase):
    def check_replay(self, game):
        replay = Match.replay(record(game), experimental=True)
        self.assertEqual(game.battle.snapshot(), replay.battle.snapshot())
        self.assertEqual(game.battle.rng.getstate(), replay.battle.rng.getstate())
        for step in game.steps:
            self.assertTrue(all(n['residual'] == 0 for n in step['trace']['net']))

    @unittest.skipUnless('before_damage' in trial_effects.EXTRA_EVENTS, '需要伤害前分派接口')
    def test_2240_burn_removed_before_reusing_the_attack_roll(self):
        for side in (0, 1):
            for uid, sid, power in ((4717, 37751, 225), (4258, 38515, 224)):
                with self.subTest(side=side, sid=sid):
                    actor, target = [_lead(uid, 8000, 20)], [_lead(4649, 8000, 500, (10007,))]
                    left, right = (target, actor) if side else (actor, target)
                    game = Match(left, right, experimental=True, rules_version=5, seed=2)
                    _play(game, side, sid, 10007)
                    trace = game.steps[-1]['trace']
                    self.assertNotIn('烧伤', game.battle.front(side).status)
                    self.assertEqual(_formula(trace, sid)['power'], power)
                    self.assertEqual([r['triggered'] for r in _rules(game, 2240)], [True])
                    # The initial hit check, critical and formula RNG must be
                    # unchanged when the condition is absent in the old rules.
                    old = Match(left, right, experimental=True, rules_version=4, seed=2)
                    _play(old, side, sid, 10007)
                    self.assertFalse(_rules(old, 2240))
                    self.assertEqual(_formula(trace, sid)['roll'],
                                     _formula(old.steps[-1]['trace'], sid)['roll'])
                    self.check_replay(game)
                    self.check_replay(old)

    @unittest.skipUnless('before_damage' in trial_effects.EXTRA_EVENTS, '需要伤害前分派接口')
    def test_2336_counts_units_once_before_17226_can_reduce_damage(self):
        for side in (0, 1):
            game = _match(3532, 2724, side=side, hp=8000, foe_hp=8000)
            _play(game, side, 25916, 17226)
            u = game.battle.front(side)
            self.assertTrue(u.value('随招恢复') and u.value('随招吸取'))
            self.assertTrue(game.battle.enemy(u).value('受伤减半'))
            _play(game, side, 38064, 17226)
            trace = game.steps[-1]['trace']
            self.assertEqual(_formula(trace, 38064)['multiplier'], 3)
            self.assertEqual([r['triggered'] for r in _rules(game, 2336)], [True])
            self.assertFalse(u.value('随招恢复') or u.value('随招吸取'))
            self.check_replay(game)

    @unittest.skipUnless('before_damage' in trial_effects.EXTRA_EVENTS, '需要伤害前分派接口')
    def test_last_veto_preserves_burn_and_timed_effects(self):
        for uid, sid in ((4717, 37751), (4258, 38515), (3532, 38064)):
            for veto in ('抵暴', '技能无效', '命中失效'):
                with self.subTest(sid=sid, veto=veto):
                    b, source = fixture(uid, sid)
                    u, v = source.user, source.target
                    u.status['烧伤'] = 2
                    u.give('先制', 1)
                    u.give('必中', 1)
                    v.give('免异常', 1)
                    if veto == '抵暴':
                        u.give('必暴', 1)
                        v.charges['抵暴'] = 1
                    else:
                        u.charges[veto] = 1
                    c = b.execute(u, sid, True)
                    self.assertEqual((c.invalid, c.hit_muted), (veto != '命中失效', veto == '命中失效'))
                    self.assertTrue(u.value('先制') and v.value('免异常'))
                    self.assertIn('烧伤', u.status)

    @unittest.skipUnless(hasattr(Cast, 'ignored_positive_defense'), '需要正防御等级反馈')
    def test_1952_actual_formula_ignores_only_the_relevant_positive_stage(self):
        for stage, guard in ((-2, ''), (0, ''), (1, ''), (1, '免异常'),
                             (1, '命中失效'), (1, '技能无效'), (1, '抵暴')):
            with self.subTest(stage=stage, guard=guard):
                b, source = fixture(4599, 37087)
                u, v = source.user, source.target
                u.give('必中', 1)
                v.stages.update(spd=stage, atk=4)
                if guard in ('命中失效', '技能无效'):
                    u.charges[guard] = 1
                elif guard:
                    v.charges[guard] = 1
                    if guard == '抵暴':
                        u.give('必暴', 1)
                c = b.execute(u, source.id, True)
                self.assertEqual(c.invalid, guard in ('技能无效', '抵暴'))
                self.assertEqual('沉默' in v.status, stage > 0 and not guard)
                if not c.invalid:
                    ignored = stage > 0 and guard != '命中失效'
                    self.assertEqual(c.ignored_positive_defense, ignored)
                    self.assertEqual(v.stages['spd'], stage)
                    formula = _formula(b.ledger.report(b), source.id)
                    self.assertEqual(formula['defense'], v.stat('spd', ignore_boost=ignored))

    @unittest.skipUnless(hasattr(Cast, 'ignored_positive_defense'), '需要正防御等级反馈')
    def test_1952_keeps_the_positive_stage_but_uses_unboosted_defense(self):
        for side in (0, 1):
            actor, target = [_lead(4599, 8000, 20)], [_lead(3406, 8000, 500, (25580,))]
            left, right = (target, actor) if side else (actor, target)
            game = Match(left, right, experimental=True, rules_version=5, seed=1)
            v = game.battle.front(1-side)
            before = v.stat('spd')
            _play(game, side, 37087, 25580)
            trace = game.steps[-1]['trace']
            self.assertEqual(_formula(trace, 37087)['defense'], before)
            self.assertEqual(v.stages['spd'], 1)
            self.assertTrue(_rules(game, 1952)[-1]['triggered'])
            self.assertTrue(any(e['kind'] == '百分比' and e['loss'] == 1000
                                and e['phase'] == '回合结束后' for e in trace['events']))
            self.check_replay(game)

    def test_random_statuses_never_draw_or_award_fallback_for_a_failed_cast(self):
        for group, uid, sid, eid, args in (
            (trial_extra_a, 3491, 25810, 1116, (2,)),
            (trial_extra_g, 3847, 33207, 1078, (2, 2, 1)),
            (trial_extra_g, 3683, 26302, 1367, (2, 2)),
        ):
            for flag in ('missed', 'invalid', 'hit_muted', 'bonus', 'stale', 'old'):
                with self.subTest(eid=eid, flag=flag):
                    b, c = fixture(uid, sid, version=4 if flag == 'old' else 5)
                    v = c.target
                    v.give('免异常', 3)
                    if flag == 'stale':
                        v.entries += 1
                    elif flag != 'old':
                        setattr(c, flag, True)
                    before = b.snapshot(), b.rng.getstate()
                    self.assertFalse(group.hit(b, c, eid, args))
                    self.assertFalse(c.user.attempts)
                    self.assertEqual((b.snapshot(), b.rng.getstate()), before)

    def test_two_failed_ailments_against_entry_immunity_follow_source_order(self):
        for side in (0, 1):
            for uid, sid, expected in ((3847, 33207, [1221, 1078]), (3491, 25810, [191, 1005, 1116]),
                                       (3683, 26302, [585, 433, 971, 1367])):
                with self.subTest(side=side, sid=sid):
                    moves = (sid,) if uid == 3491 else ()
                    actor, foe = [_lead(uid, 4000, 500, moves)], [_lead(2724, 6000, 5)]
                    left, right = (foe, actor) if side else (actor, foe)
                    game = Match(left, right, experimental=True, rules_version=5, seed=1)
                    b = game.battle
                    u, v = b.front(side), b.front(1-side)
                    _play(game, side, sid, 17226)
                    self.assertTrue(v.value('固有免控'))
                    ids = [z['effect_id'] for r in game.steps[-1]['trace']['rules']
                           if r.get('skill') == sid and r['name'].startswith('试验·命中')
                           for z in r.get('seerapi', ())]
                    self.assertEqual(ids, expected)
                    if sid == 33207:
                        self.assertEqual([r['name'] for r in _rules(game, 1078)],
                                         ['试验·命中', '试验·回合开始'])
                        self.assertEqual((u.temp['先制'], u.temp['攻击先制']), (1, -1))
                    elif sid == 25810:
                        # First 1005 benefits from 17226's reduction, then 1116 purges it.
                        self.assertEqual((v.hp, v.value('受伤减半')), (5000, 0))
                    else:
                        self.assertEqual((v.effects['封属'].start, v.effects['封属'].stop), (2, 4))
                    self.check_replay(game)

    def test_926_reversal_stacks_with_843_until_purge_or_natural_expiry(self):
        for side in (0, 1):
            for purge in (False, True):
                with self.subTest(side=side, purge=purge):
                    game = _match(4971, 3516, side=side, moves=(19849, 31524))
                    u = game.battle.front(side)
                    _play(game, side, 38663, 19849)
                    self.assertEqual((u.stages['atk'], u.temp['先制']), (-3, 0))
                    _play(game, side, 29529, 19849)
                    self.assertEqual((u.temp['先制'], u.value('先制')), (1, 2))
                    _play(game, side, 38663, 31524 if purge else 19849)
                    self.assertEqual((u.temp['先制'], u.value('先制')), (0, 0) if purge else (1, 2))
                    _play(game, side, 38663, 19849)
                    self.assertFalse(u.temp['先制'] or u.value('先制'))
                    rows = _rules(game, 926)
                    self.assertEqual([r['name'] for r in rows], [
                        '试验·命中', '试验·回合开始', '试验·回合效果被消除' if purge else '试验·回合开始'])
                    self.assertTrue(all(r['source']['side'] == side and r['triggered'] for r in rows))
                    self.assertEqual([r['source_skill'] for r in rows[1:]], [29529, 29529])
                    self.check_replay(game)

    def test_926_previous_slot_can_remove_last_negative_level(self):
        b = _match(4971, 3516).battle
        u = b.front(0)
        u.stages['atk'] = -1
        c = b.execute(u, 29529, True)
        self.assertFalse(c.invalid or c.missed)
        # 885 raises all stats before 926 can check for a negative stage.
        self.assertFalse(u.down)
        self.assertNotIn('反转弱化先制', u.effects)
        self.assertEqual(u.effects['先制'].value, 2)

    def test_994_leaves_and_actual_uses_only_retract_their_own_bonus(self):
        for leave in (False, True):
            for side in (0, 1):
                with self.subTest(leave=leave, side=side):
                    game = _match(4004, 3491, side=side)
                    u = game.battle.front(side)
                    _play(game, side, 29412, 25811)
                    self.assertEqual((u.temp['先制'], u.value('先制')), (0, 2))
                    _play(game, side, 38471, 25811)
                    self.assertEqual((u.temp['先制'], u.value('先制')), (3, 2))
                    self.assertEqual(u.charges['消强下招先制'], 1)
                    _play(game, side, 'switch:1' if leave else 33992, 25811)
                    self.assertFalse(u.temp['先制'] or u.charges['消强下招先制'])
                    rows = _rules(game, 994)
                    self.assertEqual([r['name'] for r in rows], [
                        '试验·命中', '试验·回合开始', '试验·离场' if leave else '试验·出招后'])
                    self.assertEqual(rows[-1]['source_skill'], 38471)
                    if not leave:
                        self.assertEqual(rows[-1]['skill'], 33992)
                    self.check_replay(game)

    def test_994_denied_action_preserves_charge_but_miss_and_invalid_spend_it(self):
        for mode in ('denied', 'missed', 'invalid', 'refresh', 'muted'):
            with self.subTest(mode=mode):
                game = _match(4004, 3491)
                game.play(29412, 25811)
                game.play(38471, 25811)
                b = game.battle
                u, v = b.front(0), b.front(1)
                v.stages['atk'] = 2
                if mode == 'denied':
                    u.give('停动', 1)
                elif mode == 'missed':
                    v.give('闪避攻击', 1)
                elif mode == 'invalid':
                    u.charges['技能无效'] = 1
                elif mode == 'muted':
                    u.charges['命中失效'] = 1
                c = b.execute(u, 38471 if mode in ('refresh', 'muted') else 33992, True)
                if mode == 'denied':
                    self.assertIsNone(c)
                else:
                    self.assertEqual((c.missed, c.invalid, c.hit_muted),
                                     (mode == 'missed', mode == 'invalid', mode == 'muted'))
                self.assertEqual(u.charges['消强下招先制'], int(mode in ('denied', 'refresh')))
                self.assertEqual(u.temp['先制'], 3 if mode == 'denied' else 0)

    def test_1570_mirror_keeps_cast_snapshots_separate_in_either_seat(self):
        for side in (0, 1):
            game = _match(4344, 4344, side=side, hp=7000, seed=6)
            game.play(35742, 35742)
            rows = _rules(game, 1570)
            self.assertEqual([(r['source']['side'], r['triggered']) for r in rows],
                             [(side, True)] * 2 + [(1 - side, False)] * 2)
            self.assertEqual([r['name'] for r in rows], ['试验·攻击准备', '试验·命中'] * 2)
            damage = game.steps[0]['trace']['events']
            self.assertEqual([e['kind'] for e in damage], ['攻击', '百分比', '攻击'])
            self.assertEqual((damage[1]['source']['side'], damage[1]['loss']), (side, 2000))
            self.check_replay(game)

    def test_1570_no_retroactive_advantage_and_no_hit_stage_on_miss(self):
        for hp, seed, expected in ((6000, 1, [False, False]), (6001, 1, [True, True]), (7000, 8, [])):
            game = _match(4344, 4732, hp=hp, moves=(20017,), seed=seed)
            game.play(35742, 20017)
            self.assertEqual([r['triggered'] for r in _rules(game, 1570)], expected)
            first = game.steps[0]['trace']['events'][0]
            self.assertEqual(first['reason'] == '未命中', not expected)
            self.assertEqual('烧伤' in game.battle.front(1).status, expected == [True, True])
            self.check_replay(game)

    def test_1719_critical_ko_sets_two_turn_rate_after_replacement(self):
        for side in (0, 1):
            for seed, crit in ((1, False), (31, True)):
                with self.subTest(side=side, crit=crit):
                    game = _match(4732, 4732, side=side, hp=7000, foe_hp=1, moves=(20017,), seed=seed)
                    _play(game, side, 37812, 20017)
                    b, u = game.battle, game.battle.front(side)
                    self.assertEqual(b.enemy(u).uid, 3739)
                    self.assertEqual(game.steps[0]['trace']['events'][0]['crit'], crit)
                    self.assertEqual([r['name'] for r in _rules(game, 1719)], ['试验·命中', '试验·击败判定'])
                    for _ in range(2):
                        self.assertEqual(u.value('增伤'), 1 if crit else .5)
                        _play(game, side, 28976, 32662)
                    self.assertFalse(u.value('增伤'))
                    self.check_replay(game)

    def test_muted_and_invalid_moves_do_not_arm_or_commit_any_stage(self):
        for uid, sid in ((4004, 38471), (4971, 29529), (4344, 35742), (4732, 37812)):
            for key in ('技能无效', '首招附加失效', '抵暴'):
                if sid == 29529 and key == '抵暴':
                    continue  # Status move.
                with self.subTest(skill=sid, key=key):
                    b = _match(uid, 4732, hp=7000, moves=(20017,)).battle
                    u, v = b.front(0), b.front(1)
                    u.stages['atk'], v.stages['spe'] = -4, 3
                    if key == '抵暴':
                        u.give('必暴', 1)
                        v.charges[key] = 1
                    else:
                        u.charges[key] = 1
                    c = b.execute(u, sid, True)
                    self.assertEqual((c.invalid, c.hit_muted), (key != '首招附加失效', key == '首招附加失效'))
                    v.hp = 0
                    b.verdict(c)
                    self.assertFalse(u.charges['消强下招先制'])
                    self.assertFalse({'反转弱化先制', '增伤'}.intersection(u.effects))
                    self.assertNotIn('焚烬', v.status)
                    self.assertFalse(any(e['kind'] == '百分比' for e in b.ledger.report(b)['events']))

    def test_legacy_replay_has_no_listener_records_or_temp_priority(self):
        for version in range(1, 5):
            game = _match(4004, 3491, version=version)
            game.play(29412, 25811)
            game.play(38471, 25811)
            self.assertFalse(_rules(game, 994))
            self.assertFalse(game.battle.front(0).temp['先制'])
            self.check_replay(game)
