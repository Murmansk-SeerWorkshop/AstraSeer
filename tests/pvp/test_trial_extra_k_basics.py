"""Group K callbacks and complete turns with the registered trial dispatcher."""
from dataclasses import replace
from unittest import TestCase

from pvp import Battle, trial_extra_k_basics as extra
from pvp.state import Cast
from tests.pvp.test_trial_extra_k import cast as isolated_cast, equipped


def cast(uid, sid, **flags):
    return isolated_cast(uid, sid, hp=1500, target=2724, target_hp=1500, **flags)


def match(uid, sid, *, rules=5, side=0):
    teams = [
        [equipped(uid, sid, hp=1500, spe=700), dict(uid=2724, panel={'hp': 1200})],
        [dict(uid=2724, panel={'hp': 2400}), dict(uid=4677, panel={'hp': 1200})],
    ]
    b = Battle(teams[side], teams[1-side], experimental=True, rules_version=rules, audit=True)
    b.teams[side][1].hp = 100
    return b, b.front(side), b.front(1-side)


def triggered(b, eid):
    return [r for r in b.ledger.report(b)['rules'] if r['triggered']
            and any(item['effect_id'] == eid for item in r.get('seerapi', ()))]


class TrialKTurns(TestCase):
    def test_69_marks_only_the_opponent_for_the_next_five_turns(self):
        for rules in range(1, 6):
            with self.subTest(rules=rules):
                b, u, v = match(4532, 28383, rules=rules)
                b.execute(u, 28383, True)
                key = '体力药剂反转'
                self.assertNotIn(key, u.effects)
                if rules < 5:
                    self.assertNotIn(key, v.effects)
                    continue
                self.assertEqual([r['seerapi'] for r in triggered(b, 69)], [[dict(effect_id=69, args=[5])]])
                for turn in range(1, 8):
                    v.turn = turn
                    self.assertEqual(bool(v.value(key)), 2 <= turn <= 6)

    def test_69_invalid_muted_purged_or_departed_target_lacks_marker(self):
        for mode in ('封属', '属性命中失效', 'purge', 'switch'):
            with self.subTest(mode=mode):
                b, u, v = match(4532, 28383, side=1)
                if mode in ('封属', '属性命中失效'):
                    u.give(mode, 1)
                b.step(12011, 28383)
                if mode in ('purge', 'switch'):
                    self.assertTrue(v.value('体力药剂反转'))
                    if mode == 'purge':
                        self.assertTrue(b.purge(v))
                    else:
                        b.switch(0, 1)
                self.assertNotIn('体力药剂反转', v.effects)
                self.assertNotIn('体力药剂反转', b.front(0).effects)

    def test_587_retaliates_once_before_automatic_replacement(self):
        for uid, sid in ((3954, 33755), (4677, 37559)):
            with self.subTest(sid=sid):
                b, u, v = match(uid, sid)
                u.hp = 1
                u.give('必中', 1)
                b.step(sid, 12011)
                self.assertTrue(u.out)
                self.assertIsNot(b.front(0), u)
                self.assertEqual([r.get('source_skill') for r in triggered(b, 587)], [None, sid])
                report = b.ledger.report(b)
                loss, = (e for e in report['events'] if e['kind'] == '扣除体力')
                self.assertEqual((loss['target']['uid'], loss['net_loss']), (v.uid, 500))
                self.assertFalse(any(row['residual'] for row in report['net']))

    def test_897_invalid_attack_preserves_the_charge_for_one_damage_event(self):
        for sid in (33756, 36670):
            with self.subTest(sid=sid):
                b, u, v = match(3954, sid)
                u.give('必中', 1)
                b.step(sid, 12011)
                self.assertEqual(u.charges['减半'], 1)
                u.give('封属', 3)
                v.give('封攻', 1)
                b.step(26949, 12011)
                self.assertEqual(u.charges['减半'], 1)
                for divisor in (2, 1):
                    b.step(26949, 12011)
                    event, = (e for e in b.ledger.report(b)['events'] if e['kind'] == '攻击')
                    self.assertEqual(event['adjusted'], event['raw']//divisor)
                    self.assertFalse(u.charges['减半'])

    def test_1101_dispatch_distinguishes_miss_invalid_suppression_and_legacy(self):
        for rules, mode in [(i, 'miss') for i in range(1, 6)] + [(5, 'invalid'), (5, 'muted'), (5, 'sure')]:
            with self.subTest(rules=rules, mode=mode):
                b, u, v = match(4942, 38523, rules=rules)
                if mode == 'invalid':
                    u.give('封攻', 1)
                elif mode == 'muted':
                    u.charges['命中失效'] = 1
                elif mode == 'sure':
                    u.give('必中', 1)
                b.step(38523, 12011)
                penalty = rules == 5 and mode == 'miss'
                self.assertEqual((u.out, v.out), (penalty, mode == 'sure'))
                self.assertEqual(sum(pp == 0 for pp in v.pp.values()), 3 if penalty else 0)
                self.assertEqual(len(triggered(b, 1101)), int(penalty or mode == 'sure'))

    def test_1299_expires_after_three_opponent_actions_including_zero_damage(self):
        b, u, v = match(3550, 25898)
        ally, foe = b.teams[0][1], b.teams[1][1]
        before = foe.hp  # Soul 849 has already applied its entry effect.
        v.give('封攻', 1)
        b.step(25898, 12011)
        self.assertEqual(foe.hp, before-100)
        # Suppress 25899's own bench heal for the remaining turns.
        u.give('封属', 3)
        u.give('闪避攻击', 3)
        b.step(25899, 12011)
        self.assertEqual(foe.hp, before-200)
        v.give('封属', 1)
        b.step(25899, 23977)
        self.assertEqual(ally.hp, 200)
        event, = triggered(b, 1299)
        self.assertEqual((event['source_skill'], event['skill']), (25898, 23977))
        b.step(25899, 12011)
        self.assertEqual(foe.hp, before-200)
        self.assertFalse(triggered(b, 1299))

    def test_1306_and_1307_zero_damage_hit_is_distinct_from_invalid_use(self):
        for valid in (False, True):
            with self.subTest(valid=valid):
                b, u, v = match(3550, 31582)
                ally, foe = b.teams[0][1], b.teams[1][1]
                before = foe.hp
                v.give('免攻击' if valid else '免攻', 1)
                b.step(31582, 12011)
                self.assertEqual((ally.hp, foe.hp), (200, before-100) if valid else (100, before))
                self.assertEqual([bool(triggered(b, code)) for code in (1306, 1307)], [valid, valid])

    def test_1702_both_switch_together_then_repeat_without_rearming(self):
        for side in (0, 1):
            with self.subTest(side=side):
                b, u, _ = match(4840, 38163, side=side)
                actions = (38163, 12011) if not side else (12011, 38163)
                b.step(*actions)
                for slot in (1, 0, 1):
                    b.step(f'switch:{slot}', f'switch:{slot}')
                ally = b.front(side)
                self.assertEqual((ally.uid, ally.entries, ally.hp), (2724, 2, 300))
                self.assertNotIn('星祈', u.marks)

    def test_2017_handover_suppresses_priority_for_one_real_turn(self):
        b, _, v = match(4762, 37913, side=1)
        v.effects.pop('幻影留命', None)
        v.hp = 1
        b.step(12011, 37913)
        self.assertEqual((b.front(0).uid, b.priority(0, 37515)), (4677, 0))
        b.step(37515, 37913)
        self.assertEqual(b.priority(0, 37515), 3)


class TrialKKnockout(TestCase):
    def test_587_binds_to_the_hit_and_consumes_once_at_defeat(self):
        for uid, sid in ((3954, 33755), (4677, 37559)):
            with self.subTest(sid=sid):
                b, c = cast(uid, sid)
                u, v = c.user, c.target
                row = (sid, 587, (3, 500))
                self.assertTrue(extra.hit(b, c, *row[1:]))
                self.assertFalse(extra.defeated(b, u, v, *row))
                u.hp = 0
                self.assertFalse(extra.defeated(b, u, v, 0, *row[1:]))
                u.turn += 2
                v.shield = v.cover = 300
                self.assertTrue(extra.defeated(b, u, v, *row))
                self.assertFalse(extra.defeated(b, u, v, *row))
                self.assertEqual((v.hp, v.shield, v.cover), (1000, 300, 300))

    def test_587_floor_expiry_purge_and_retirement(self):
        for case in ('low', 'expired', 'purged', 'sacrifice', 'unarmed', 'suppressed'):
            with self.subTest(case=case):
                b, c = cast(3954, 33755)
                u, v = c.user, c.target
                v.hp = 200
                if case != 'unarmed':
                    extra.hit(b, c, 587, (3, 500))
                if case == 'expired':
                    u.turn += 3
                if case == 'purged':
                    b.purge(u)
                if case == 'sacrifice':
                    b.sacrifice(u)
                if case == 'suppressed':
                    u.temp['不触发遗愿'] = 1
                u.hp = 0
                self.assertIs(extra.defeated(b, u, v, c.id, 587, (3, 500)), case == 'low')
                self.assertEqual(v.hp, 1 if case == 'low' else 200)

    def test_897_only_next_attack_after_non_ko_reduces_independently(self):
        for sid in (33756, 36670):
            with self.subTest(sid=sid):
                b, c = cast(3954, sid)
                u, v = c.user, c.target
                self.assertFalse(extra.verdict(b, c, 897, (1, 50), True))
                self.assertTrue(extra.verdict(b, c, 897, (1, 50), False))
                u.give('减伤', 1, .2)
                self.assertEqual(b.damage(v, u, 100, '真实'), 100)
                self.assertEqual(b.damage(v, u, 100, '攻击'), 40)
                self.assertEqual(b.damage(v, u, 100, '攻击'), 80)

    def test_1101_hit_or_miss_is_exclusive_and_miss_is_not_sacrifice(self):
        b, c = cast(4942, 38523)
        u, v = c.user, c.target
        row = (38523, 1101, (100, 3, 1))
        for other in (c, replace(c, missed=True, invalid=True), replace(c, missed=True, bypass=True),
                      replace(c, missed=True, hit_muted=True), replace(c, missed=True, move=u.skills[38522]),
                      replace(c, missed=True, move=replace(c.move, attack=False)),
                      Cast(v, u, v.skills[17226], True, missed=True)):
            self.assertFalse(extra.missed(b, u, v, *row, other))
        self.assertEqual(u.hp, u.maxhp)
        prior = b.rng.getstate()
        self.assertTrue(extra.hit(b, c, *row[1:]))
        self.assertEqual((v.hp, v.down, b.rng.getstate()), (0, 0, prior))
        self.assertTrue(all(v.pp.values()))
        b, c = cast(4942, 38523, missed=True)
        u, v = c.user, c.target
        self.assertTrue(extra.missed(b, u, v, *row, c))
        self.assertEqual((u.hp, u.temp['主动退场'], v.hp), (0, 0, v.maxhp))
        self.assertEqual(sum(pp == 0 for pp in v.pp.values()), 3)
        self.assertEqual(set(v.stages.values()), {-1})
        self.assertFalse(extra.missed(b, u, v, *row, c))

    def test_1147_respects_lock_and_leaves_negative_stages(self):
        b, c = cast(4947, 38539)
        v = c.target
        v.stages.update(atk=2, spe=-2)
        self.assertFalse(extra.verdict(b, c, 1147, (), True))
        v.give('锁强化', 1)
        self.assertFalse(extra.verdict(b, c, 1147, (), False))
        v.turn += 1
        self.assertTrue(extra.verdict(b, c, 1147, (), False))
        self.assertEqual((v.stages['atk'], v.stages['spe']), (0, -2))
        self.assertFalse(extra.verdict(b, c, 1147, (), False))

    def test_2017_next_entrant_loses_priority_for_first_turn(self):
        b, c = cast(4762, 37913, foes=(3954,))
        self.assertFalse(extra.verdict(b, c, 2017, (), False))
        self.assertFalse(extra.verdict(b, c, 2017, (), True))  # Already revived.
        c.target.hp = 0
        c.target.temp['主动退场'] = 1
        self.assertFalse(extra.verdict(b, c, 2017, (), True))
        del c.target.temp['主动退场']
        self.assertTrue(extra.verdict(b, c, 2017, (), True))
        b.switch(1, 1, replacement=True)
        self.assertEqual(b.priority(1, 33751), 0)
        self.assertFalse(b.party[1].get('后继失先'))
        b.front(1).turn += 1
        self.assertEqual(b.priority(1, 33751), 3)


class TrialKBench(TestCase):
    def test_1299_attack_threshold_includes_zero_and_excludes_attribute_moves(self):
        b, c = cast(3550, 25898, allies=(3954,), foes=(4677, 4422))
        u, v = c.user, c.target
        ally = b.teams[0][1]
        _, old, new = b.teams[1]
        old.entries, old.hp, new.hp, ally.hp = 1, 340, 30, 100
        row = (b, u, v, 25898, 1299, ())
        attack = Cast(v, u, v.skills[17226], False, damage=299)
        status = Cast(v, u, v.skills[23977], False)
        self.assertFalse(extra.opponent_used(*row, attack))
        self.assertFalse(extra.opponent_use(*row, status))
        self.assertTrue(extra.hit(b, c, 1299, ()))
        for other in (c, status, replace(attack, damage=300), replace(attack, bonus=True)):
            self.assertFalse(extra.opponent_used(*row, other))
        self.assertFalse(extra.opponent_used(*row, replace(status, move=replace(status.move, attack=True))))
        self.assertFalse(extra.opponent_use(*row, replace(attack, move=replace(attack.move, attack=False))))
        self.assertFalse(extra.opponent_use(*row, attack))
        self.assertTrue(extra.opponent_used(*row, attack))
        self.assertEqual((old.hp, new.hp, ally.hp), (240, 1, 100))
        # Glossary 598 assigns zero attack damage even to a missed move.
        self.assertTrue(extra.opponent_used(*row, replace(attack, missed=True, damage=0)))
        self.assertEqual((old.hp, new.hp), (140, 1))
        self.assertTrue(extra.opponent_use(*row, status))
        self.assertEqual(ally.hp, 200)
        self.assertTrue(b.purge(u))
        self.assertFalse(extra.opponent_use(*row, status))
        self.assertFalse(extra.opponent_used(*row, attack))

    def test_1299_late_cast_delays_three_opponent_turns_and_checks_entry(self):
        b, c = cast(3550, 25898, allies=(4677,))
        u, v = c.user, c.target
        ally = b.teams[0][1]
        ally.hp = 100
        v.acted = True
        extra.hit(b, c, 1299, ())
        status = Cast(v, u, v.skills[23977], True)
        row = (b, u, v, c.id, 1299, ())
        self.assertFalse(extra.opponent_use(*row, status))
        u.turn += 3
        self.assertTrue(extra.opponent_use(*row, status))
        v.entries += 1
        self.assertFalse(extra.opponent_use(*row, status))
        u.turn += 1
        self.assertFalse(extra.opponent_use(*row, replace(status)))
        self.assertEqual(ally.hp, 200)

    def test_1306_never_entered_only_respects_bench_protection_and_one_hp(self):
        b, c = cast(3550, 31582, foes=(3954, 4677, 4422, 4947), damage=350)
        front, old, low, normal, dead = b.teams[1]
        old.entries, old.hp, low.hp, normal.hp, dead.hp = 1, 350, 90, 400, 0
        self.assertFalse(extra.hit(b, c, 1306, ()))
        c.damage = 349
        old.memory['宁界之律'] = 5
        self.assertFalse(extra.hit(b, c, 1306, ()))
        old.memory.clear()
        self.assertTrue(extra.hit(b, c, 1306, ()))
        self.assertEqual([p.hp for p in b.teams[1]], [front.maxhp, 350, 1, 300, 0])

    def test_1307_heals_all_living_bench_only_on_non_ko(self):
        b, c = cast(3550, 31582, allies=(3954, 4677, 4422, 4947))
        front, old, normal, dead, blocked = b.teams[0]
        front.hp = old.hp = normal.hp = blocked.hp = 100
        old.entries, dead.hp = 1, 0
        blocked.give('禁疗', 1)
        self.assertFalse(extra.verdict(b, c, 1307, (100,), True))
        self.assertTrue(extra.verdict(b, c, 1307, (100,), False))
        self.assertEqual([p.hp for p in b.teams[0]], [100, 200, 200, 0, 100])

    def test_1381_reflection_needs_successful_purge_and_obeys_action_order(self):
        b, c = cast(4364, 35842)
        u, v = c.user, c.target
        v.acted = True
        v.effects.clear()
        self.assertFalse(extra.hit(b, c, 1381, (2,)))
        v.give('先制', 2)
        v.give('锁回合', 1)
        self.assertFalse(extra.hit(b, c, 1381, (2,)))
        v.turn += 1
        self.assertTrue(extra.hit(b, c, 1381, (2,)))
        self.assertFalse(v.value('先制') or u.value('弹控'))
        u.turn += 1
        self.assertFalse(b.inflict(v, u, '烧伤'))
        self.assertIn('烧伤', v.status)
        self.assertNotIn('烧伤', u.status)
        u.turn += 2
        self.assertFalse(u.value('弹控'))

    def test_1702_heals_once_on_voluntary_switch_only(self):
        for uid, sid, amount in ((4599, 28583, 300), (4840, 38163, 200)):
            for mode in ('voluntary', 'expelled', 'defeated'):
                with self.subTest(sid=sid, mode=mode):
                    b, c = cast(uid, sid, allies=(dict(uid=2724, panel={'hp': 1000}),))
                    ally = b.teams[0][1]
                    ally.hp = 100
                    self.assertTrue(extra.hit(b, c, 1702, (amount,)))
                    if mode == 'defeated':
                        c.user.hp = 0
                    b.switch(0, 1, entering=mode == 'expelled', replacement=mode == 'defeated')
                    self.assertEqual(ally.hp, 100 + (amount if mode == 'voluntary' else 0))
                    self.assertNotIn('星祈', c.user.marks)
