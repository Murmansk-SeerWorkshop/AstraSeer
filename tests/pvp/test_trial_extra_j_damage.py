"""J damage listeners on the five reviewed real moves."""
import unittest
from unittest.mock import patch

from pvp import trial_effects, trial_extra_j as group, trial_extra_j_damage as damage
from pvp.state import Cast
from pvp.terms import references, trigger_tag
from tests.pvp.test_trial_extra_d import bound
from tests.pvp.test_trial_extra_d_late import battle


def opposing_cast(c, *, status=False, **flags):
    u, v = c.user, c.target
    move = v.skills[23977 if status else 12011]
    return Cast(v, u, move, not c.first, power=move.power, **flags)


class EngineDamage(unittest.TestCase):
    def test_1792_uses_current_shield_and_actual_element_loss_before_1695_pulse(self):
        for side in (0, 1):
            for shield, hp, base, expected in ((0, 5000, 300, 1200), (10, 5000, 150, 600),
                                               (900, 5000, 150, 900), (0, 73, 300, 72)):
                b, u, v = battle(4355, 27925, foe=2724, side=side)
                u.shield, v.hp = shield, hp
                b.execute(u, 27925, True)
                packets = [e for e in b.ledger.report(b)['events']
                           if e['kind'] in ('属性', '百分比') and e['loss']]
                self.assertEqual(packets[0]['kind'], '属性')
                self.assertEqual(packets[0]['formula'], dict(base=base, element='光暗影', factor=4))
                # 128 now retains one HP even against elemental damage.
                self.assertEqual(packets[0]['loss'], min(hp - 1, base * 4))
                self.assertEqual(u.shield, expected)
                self.assertEqual([e['kind'] for e in packets[1:]], ['百分比'] if hp > 73 else [])

    def test_1792_lethal_overkill_gives_exact_loss_and_1695_cannot_deal_more(self):
        b, u, v = battle(4355, 27925, foe=2724)
        v.effects.pop('幻影留命', None)
        v.hp = 73
        b.execute(u, 27925, True)
        self.assertEqual((u.shield, v.hp), (73, 0))
        self.assertEqual([(e['kind'], e['loss']) for e in b.ledger.report(b)['events']],
                         [('属性', 73), ('百分比', 0)])

    def test_1792_no_shield_from_immune_or_unlanded_cast(self):
        for mode in ('immune', 'invalid', 'muted', 'old'):
            b, u, v = battle(4355, 27925, foe=2724, version=4 if mode == 'old' else 5)
            if mode == 'immune':
                v.give('免属性', 1)
            if mode == 'muted':
                u.give('属性命中失效', 1)
            if mode == 'invalid':
                u.give('封属', 1)
            b.execute(u, 27925, True)
            self.assertFalse(u.shield)
            self.assertFalse(any(e['kind'] == '属性' and e['loss']
                                 for e in b.ledger.report(b)['events']))

    def test_1792_checks_active_shield_but_preserves_the_suspended_balance(self):
        for tears, base in ((2, 150), (3, 300), (4, 300)):
            b, u, v = battle(4355, 27925, foe=2724)
            u.memory['蚀砚之泪'] = tears
            u.shield = 1500
            b.execute(u, 27925, True)
            packet, = (e for e in b.ledger.report(b)['events'] if e['kind'] == '属性')
            self.assertEqual(packet['formula']['base'], base)
            self.assertEqual(u.shield, 1500)
            self.assertEqual(b.effective_shield(u), 1500 if tears == 2 else 0)

    def test_four_tears_disable_850_but_not_127_and_never_reroll_850(self):
        for uid, sid, active, exposed in ((3378, 25501, 0, 101), (2724, 17226, 50, 50)):
            b, u, v = battle(uid, sid, foe=2724, seed=1)
            u.give('必中', 1)
            b.execute(u, sid, True)
            for tears, loss in ((3, active), (4, exposed), (0, active)):
                u.memory['蚀砚之泪'] = tears
                self.assertEqual(b.damage(v, u, 101, '攻击'), loss)

    def test_127_does_not_halve_element_damage_or_true_damage(self):
        b, u, v = battle(2724, 17226, foe=4355)
        u.give('必中', 1)
        b.execute(u, 17226, True)
        self.assertEqual(b.element_damage(v, u, 100, '光暗影'), 400)
        self.assertEqual(b.damage(v, u, 400, '真实'), 400)

    def test_feedback_after_real_loss_not_shield_and_no_second_bounce(self):
        for side in (0, 1):
            b, u, v = battle(4355, 35796, foe=4355, side=side)
            b.execute(u, 35796, True)
            b.execute(v, 35796, False)  # Spends u's charge first, then arms v.
            b.execute(u, 35796, True)   # v's feedback resolves before u rearms.
            u.shield = 40
            old = v.hp
            self.assertEqual(b.damage(v, u, 40, '攻击'), 0)
            self.assertEqual(b.damage(v, u, 40, '固定', reflected=True), 40)
            self.assertEqual(v.hp, old)
            self.assertEqual(b.damage(v, u, 80, '真实'), 80)
            self.assertEqual(v.hp, old)
            self.assertEqual(b.damage(v, u, 80, '攻击'), 80)
            self.assertEqual(v.hp, old - 80)
            self.assertEqual(b.damage(v, u, 81, '攻击'), 81)
            self.assertEqual(v.hp, old - 80)

    def test_864_follows_verdict_and_lasts_exactly_the_next_turn(self):
        for uid, sid in ((2987, 19102), (4947, 38540)):
            b, u, v = battle(uid, sid, foe=2724)
            b.step(sid, 23977)
            old = v.hp
            self.assertEqual(b.damage(v, u, 155, '攻击'), 155)
            self.assertEqual(v.hp, old - 77)
            b.turn += 1
            b.start()
            old = v.hp
            self.assertEqual(b.damage(v, u, 155, '攻击'), 155)
            self.assertEqual(v.hp, old)

    def test_mirror_feedback_does_not_consume_the_other_armed_source(self):
        b, u, v = battle(4947, 29457, foe=4947)
        b.step(29457, 29457)
        # 1475 in slot 3 can absorb ordinary percentage damage. Keep each
        # 855 charge through the purge, then exercise both directions.
        b.purge(u)
        b.purge(v)
        start = u.hp, v.hp
        b.damage(u, v, 31, '攻击')
        self.assertEqual((u.hp, v.hp), (start[0] - 62, start[1] - 31))
        b.damage(v, u, 20, '攻击')
        self.assertEqual((u.hp, v.hp), (start[0] - 82, start[1] - 71))

    def test_1068_after_shield_and_at_one_hp_including_true_damage(self):
        b, u, v = battle(4618, 37202, foe=2724)
        b.step(37202, 23977)
        u.hp, u.shield = 120, 100
        self.assertEqual(b.damage(v, u, 200, '攻击'), 100)
        self.assertEqual(b.damage(v, u, 20, '固定'), 19)
        self.assertEqual(b.damage(v, u, 100, '真实'), 0)
        self.assertEqual(b.element_damage(v, u, 400, '光'), 0)
        self.assertEqual(u.hp, 1)
        b.purge(u)
        self.assertEqual(b.damage(v, u, 1, '真实'), 1)
        self.assertEqual(u.hp, 0)


class DamageListeners(unittest.TestCase):
    def test_five_pinned_slots_and_legacy_isolation(self):
        slots = {29457: 4, 35796: 2, 19102: 2, 38540: 5, 37202: 4}
        self.assertEqual(len(damage.CLAUSES), 5)
        for (sid, eid, args), (primary, event) in damage.CLAUSES.items():
            index = slots[sid] - 1
            self.assertEqual(references()['skills'][str(sid)][index], [eid, list(args)])
            self.assertEqual(trigger_tag(eid), 'iconHit')
            self.assertEqual(primary, 'verdict' if eid == 864 else 'hit')
            self.assertEqual(event, 'lethal_damage' if eid == 1068 else 'after_damage')
            self.assertEqual(group.compile_clause(sid, eid, args), (primary, event))
            self.assertIsNone(group.compile_clause(sid, eid, args + (1,)))
            for version in range(1, 5):
                self.assertFalse(trial_effects.covered(sid, rules_version=version)[index])

    def test_group_gate_refuses_suppressed_or_old_sources_and_stale_verdicts(self):
        for uid, sid, eid in ((4355, 35796, 855), (2987, 19102, 864), (4618, 37202, 1068)):
            for flags in ({'version': 4}, {'hit_muted': True}, {'missed': True},
                          {'invalid': True}, {'bonus': True}, {'stale': True}):
                with self.subTest(sid=sid, flags=flags):
                    b, c, args = bound(uid, sid, eid, **{k: v for k, v in flags.items() if k != 'stale'})
                    if flags.get('stale'):
                        c.target.entries += 1
                    before = c.user.info(), b.rng.getstate()
                    fired = (group.verdict(b, c, eid, args, False) if eid == 864
                             else group.hit(b, c, eid, args))
                    self.assertFalse(fired)
                    self.assertEqual((c.user.info(), b.rng.getstate()), before)

    def test_registered_feedback_and_reflection_can_coexist_on_4947(self):
        b, c, feedback = bound(4947, 29457, 855)
        u, v = c.user, c.target
        self.assertTrue(group.hit(b, c, 855, feedback))
        attack = Cast(u, v, u.skills[38540], False)
        self.assertTrue(group.verdict(b, attack, 864, (1, 2), False))
        u.turn += 1
        packet = '攻击', 51, opposing_cast(c), False
        self.assertFalse(group.after_damage(b, u, v, 29457, 855, (100,), *packet))
        for sid, eid, args in ((29457, 855, feedback), (38540, 864, (1, 2))):
            self.assertTrue(group.after_damage(b, u, v, sid, eid, args, *packet))
        self.assertEqual(v.maxhp - v.hp, 102 + 25)
        self.assertFalse(group.after_damage(b, u, v, 29457, 855, feedback, *packet))
        self.assertTrue(group.after_damage(b, u, v, 38540, 864, (1, 2), *packet))

    def test_group_lethal_gate_retains_one_without_healing_or_wrong_args(self):
        b, c, args = bound(4618, 37202, 1068)
        u, v = c.user, c.target
        self.assertTrue(group.hit(b, c, 1068, args))
        u.turn += 1
        key = b, u, v, c.id, 1068
        self.assertEqual(group.lethal_damage(*key, (3, 2), '真实', u.hp, None), u.hp)
        self.assertEqual(group.lethal_damage(*key, args, '真实', u.hp, None), u.hp - 1)
        self.assertEqual(u.hp, u.maxhp)
        self.assertFalse(b.ledger.report(b)['events'])

    def test_feedback_once_by_source_and_actual_loss_not_raw_damage(self):
        for uid, sid, percent in ((4355, 35796, 100), (4947, 29457, 200)):
            b, c, args = bound(uid, sid, 855)
            u, v = c.user, c.target
            packet = opposing_cast(c)
            packet.raw = 900
            payload = b, u, v, sid, 855, args, '攻击', 37, packet, False
            self.assertFalse(damage.after_damage(*payload))
            self.assertTrue(damage.hit(b, c, 855, args))
            self.assertTrue(damage.hit(b, c, 855, args))
            v.cover = 5
            self.assertTrue(damage.after_damage(*payload))
            self.assertEqual(v.maxhp - v.hp, 37 * percent // 100 - 5)
            self.assertEqual(u.hp, u.maxhp)
            self.assertFalse(damage.after_damage(*payload))
            event, = b.ledger.report(b)['events']
            self.assertEqual((event['kind'], event['cover']), ('百分比', 5))

    def test_feedback_rejects_bounce_zero_bonus_stale_and_reversed_casts(self):
        b, c, args = bound(4355, 35796, 855)
        u, v = c.user, c.target
        self.assertTrue(damage.hit(b, c, 855, args))
        key = b, u, v, c.id, 855, args
        bad = opposing_cast(c)
        bad.user_entry -= 1
        other = opposing_cast(c)
        other.target_entry -= 1
        for packet in (bad, other, c, opposing_cast(c, bonus=True)):
            self.assertFalse(damage.after_damage(*key, '攻击', 30, packet, False))
        self.assertFalse(damage.after_damage(*key, '攻击', 0, None, False))
        self.assertFalse(damage.after_damage(*key, '攻击', 30, None, True))
        self.assertFalse(damage.after_damage(b, u, v, 29457, 855, (200,), '固定', 30, None, False))
        for kind in ('固定', '百分比', '属性', '真实'):
            self.assertFalse(damage.after_damage(*key, kind, 30, None, False))
        self.assertFalse(damage.after_damage(*key, '攻击', 30, opposing_cast(c, status=True), False))
        self.assertTrue(damage.after_damage(*key, '攻击', 30, opposing_cast(c), False))
        self.assertEqual(v.maxhp - v.hp, 30)

    def test_charge_is_spent_before_nested_damage_even_when_immune(self):
        b, c, args = bound(4355, 35796, 855)
        u, v = c.user, c.target
        damage.hit(b, c, 855, args)
        # 弹粉 keeps its immunity, but cannot send this packet back.
        v.give('弹粉', 1)
        packet = b, u, v, c.id, 855, args, '攻击', 21, None, False
        resolve = b.damage

        def nested(*a, **kw):
            self.assertTrue(kw['reflected'])
            self.assertFalse(damage.after_damage(*packet))
            return resolve(*a, **kw)

        with patch.object(b, 'damage', side_effect=nested) as call:
            self.assertFalse(damage.after_damage(*packet))
            self.assertEqual(call.call_count, 1)
        self.assertEqual(u.hp, u.maxhp)
        b.purge(v)
        self.assertFalse(damage.after_damage(*packet))
        self.assertEqual(v.hp, v.maxhp)

    def test_855_and_864_independent_on_same_owner_and_removed_differently(self):
        b, c, args = bound(4947, 29457, 855)
        u, v = c.user, c.target
        later = Cast(u, v, u.skills[38540], False)
        self.assertTrue(damage.hit(b, c, 855, args))
        self.assertTrue(damage.verdict(b, later, 864, (1, 2), False))
        u.turn += 1
        self.assertTrue(b.purge(u))
        self.assertFalse(damage.after_damage(b, u, v, 38540, 864, (1, 2), '攻击', 61, None, False))
        self.assertTrue(damage.after_damage(b, u, v, c.id, 855, args, '攻击', 61, None, False))
        self.assertEqual(v.maxhp - v.hp, 122)
        damage.hit(b, c, 855, args)
        u.reset_field()
        self.assertFalse(damage.after_damage(b, u, v, c.id, 855, args, '攻击', 61, None, False))

    def test_failed_ko_arms_next_turn_only_and_each_nonreflected_packet(self):
        for uid, sid in ((2987, 19102), (4947, 38540)):
            for first in (False, True):
                b, c, args = bound(uid, sid, 864, first=first)
                u, v = c.user, c.target
                key = b, u, v, sid, 864, args
                self.assertFalse(damage.verdict(b, c, 864, args, True))
                self.assertFalse(u.effects)
                self.assertTrue(damage.verdict(b, c, 864, args, False))
                self.assertFalse(damage.after_damage(*key, '属性', 13, None, False))
                u.turn += 1
                self.assertFalse(damage.after_damage(*key, '百分比', 13, None, True))
                self.assertFalse(damage.after_damage(*key, '攻击', 1, None, False))
                for kind in ('固定', '百分比', '属性', '真实'):
                    self.assertFalse(damage.after_damage(*key, kind, 13, None, False))
                for _ in range(5):
                    self.assertTrue(damage.after_damage(*key, '攻击', 13, None, False))
                self.assertEqual(v.maxhp - v.hp, 30)
                u.turn += 1
                self.assertFalse(damage.after_damage(*key, '攻击', 13, None, False))

    def test_1068_exact_lethality_three_following_turns_and_repeated_packets(self):
        b, c, args = bound(4618, 37202, 1068)
        u, v = c.user, c.target
        u.hp = 100
        key = b, u, v, c.id, 1068, args
        self.assertTrue(damage.hit(b, c, 1068, args))
        for offset in range(5):
            active = 1 <= offset <= 3
            for kind in ('攻击', '固定', '百分比', '属性', '真实'):
                for amount in (98, 99, 100, 1000):
                    self.assertEqual(damage.lethal_damage(*key, kind, amount, None),
                                     99 if active and amount >= 100 else amount)
            self.assertEqual(u.hp, 100)
            u.turn += 1

    def test_1068_one_hp_purge_stale_and_extra_actions(self):
        b, c, args = bound(4618, 37202, 1068)
        u, v = c.user, c.target
        key = b, u, v, c.id, 1068, args, '攻击', 123
        u.hp = 1
        damage.hit(b, c, 1068, args)
        u.turn += 1
        stale = opposing_cast(c)
        stale.target_entry -= 1
        for packet in (opposing_cast(c, bonus=True), stale, c):
            self.assertEqual(damage.lethal_damage(*key, packet), 123)
        self.assertEqual(damage.lethal_damage(*key, opposing_cast(c)), 0)
        self.assertTrue(b.purge(u))
        self.assertEqual(damage.lethal_damage(*key, None), 123)
