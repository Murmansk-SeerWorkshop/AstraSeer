"""Rule-5, trial-only checks for the recipient's 1764 mark counters."""
from unittest import TestCase
from unittest.mock import patch

from pvp import registry, soul_group_c as group, trial_souls
from pvp.engine import Battle
from pvp.state import Cast
from pvp.trace import capture


def arena(*, version=5, seed=1, target=3311, audit=True):
    me = dict(uid=4554, soul=1764, panel={'hp': 2200})
    foe = dict(uid=target, panel={'hp': 4500})
    reserves = [uid for uid in (3507, 2724, 3311) if uid != target]
    b = Battle([me, 4422], [foe, *reserves], experimental=True, rules_version=version,
               seed=seed, audit=audit)
    u, v = b.front(0), b.front(1)
    u.hp = 400
    return b, u, v


def cast(u, v, *, mid=36851, damage=101, **kwargs):
    return Cast(u, v, u.skills[mid], True, damage=damage, power=u.skills[mid].power, **kwargs)


class RecipientLayers(TestCase):
    def test_selected_hit_adds_once_after_existing_layers_even_if_zero_damage(self):
        b, u, v = arena()
        u.temp['选择技能'] = 1
        c = cast(u, v, damage=0)
        group.used(b, c)
        group.used(b, c)
        self.assertEqual(v.memory['圣诰'], 1)
        self.assertEqual(v.memory['圣诰已触发'], 0)
        v.memory['邪诲'] = 1
        hp = u.hp, v.hp
        with patch.object(b, 'chance', wraps=b.chance) as chance:
            group.used(b, cast(u, v, damage=0, hit_muted=True))
        chance.assert_any_call(.7)
        self.assertIn('疲惫', v.status)
        self.assertEqual((v.memory['圣诰已触发'], v.memory['邪诲已触发']), (1, 1))
        self.assertEqual((v.memory['圣诰'], v.memory['邪诲']), (2, 1))
        self.assertEqual((u.hp, v.hp), hp)

    def test_immune_and_failed_roll_spend_one_trial_and_never_retry(self):
        for seed, target in ((2, 3311), (1, 2724)):
            with self.subTest(seed=seed, target=target):
                b, u, v = arena(seed=seed, target=target)
                v.memory['圣诰'] = 1
                group.used(b, cast(u, v))
                self.assertNotIn('疲惫', v.status)
                self.assertEqual(v.memory['圣诰已触发'], 1)
                before = b.rng.getstate()
                group.used(b, cast(u, v))
                self.assertEqual(before, b.rng.getstate())

    def test_percent_drain_heals_only_residual_after_cover_and_resistance(self):
        b, u, v = arena()
        v.memory['邪诲'] = 1
        v.resist['百分比'] = 20
        v.cover = 20
        u.give('禁疗', 1)  # Only skill recovery is suppressed by this marker.
        group.used(b, cast(u, v))
        self.assertEqual((u.hp, v.hp, v.cover), (436, 4464, 0))
        self.assertEqual((v.memory['邪诲'], v.memory['邪诲已触发']), (1, 1))
        group.used(b, cast(u, v))
        self.assertEqual((u.hp, v.hp), (436, 4464))
        v.memory['邪诲'] += 1
        v.give('免百分比', 1)
        group.used(b, cast(u, v))
        self.assertEqual((u.hp, v.hp), (436, 4464))
        self.assertEqual(v.memory['邪诲已触发'], 2)

    def test_annihilation_contract_keeps_remaining_spent_layers_and_new_work(self):
        b, u, v = arena()
        v.memory.update(圣诰=3, 邪诲=3, 圣诰已触发=2, 邪诲已触发=1)
        # Emulate one pair removed by the skill owner, spent layer first.
        for key in ('圣诰', '邪诲'):
            v.memory[key] -= 1
            v.memory[key+'已触发'] -= 1
        group.used(b, cast(u, v))
        self.assertEqual((u.hp, v.hp), (540, 4360))
        for key in ('圣诰', '邪诲'):
            self.assertEqual((v.memory[key], v.memory[key+'已触发']), (2, 2))
        v.memory['邪诲'] += 1
        group.used(b, cast(u, v))
        self.assertEqual(v.memory['邪诲已触发'], 3)
        self.assertEqual((u.hp, v.hp), (610, 4290))
        self.assertNotIn('圣诰', u.memory)
        self.assertNotIn('邪诲', u.memory)

    def test_multisegment_engine_use_runs_one_post_hit_check_on_sum(self):
        b, u, v = arena()
        v.memory['邪诲'] = 1
        original = registry.prepare

        def three(battle, c):
            original(battle, c)
            c.hits = 3

        # 4554 does not naturally equip a confirmed three-hit skill. Keep
        # the actual engine segmentation, damage and soul dispatch intact.
        with patch.object(registry, 'prepare', three):
            c = b.execute(u, 36851, True)
        events = capture(b)['events']
        attacks = [e for e in events if e['kind'] == '攻击']
        extra = [e for e in events if e['kind'] == '百分比']
        self.assertEqual(len(attacks), 3)
        self.assertEqual(c.damage, sum(e['loss'] for e in attacks))
        self.assertEqual([e['raw'] for e in extra], [c.damage*70//100])
        self.assertEqual(v.memory['邪诲已触发'], 1)
        self.assertEqual(u.hp, 400 + extra[0]['loss'])

    def test_invalid_miss_bonus_attribute_or_previous_entry_never_trigger(self):
        b, u, v = arena()
        v.memory.update(圣诰=1, 邪诲=1)
        for args in (dict(invalid=True, bypass=True), dict(missed=True), dict(bonus=True),
                     dict(mid=28441)):
            with self.subTest(args=args):
                group.used(b, cast(u, v, **args))
        c = cast(u, v)
        b.switch(1, 1)
        group.used(b, c)
        self.assertFalse(b.front(1).memory['圣诰已触发'])
        b.switch(1, 0)
        group.used(b, c)
        self.assertEqual((v.memory['圣诰已触发'], v.memory['邪诲已触发']), (0, 0))
        group.used(b, cast(u, v))
        b.switch(1, 1)
        b.switch(1, 0)
        group.used(b, cast(u, v))
        self.assertEqual((v.memory['圣诰已触发'], v.memory['邪诲已触发']), (1, 1))
        self.assertEqual(u.hp, 470)

    def test_fatal_drain_stops_remaining_checks_and_grants_no_new_sigil(self):
        b, u, v = arena(target=3507)
        v.memory['邪诲'] = 3
        v.hp = 19
        u.temp['选择技能'] = 1
        group.used(b, cast(u, v))
        self.assertEqual((u.hp, v.hp), (419, 0))
        self.assertEqual(v.memory['邪诲已触发'], 1)
        self.assertFalse(v.memory['圣诰'])
        b.resolve_ko()
        self.assertEqual(b.pending, (1,))
        b.switch(1, 2, replacement=True)
        self.assertFalse(b.front(1).memory['邪诲'])
        self.assertFalse(b.front(1).memory['邪诲已触发'])

    def test_external_recipient_hook_for_ally_is_explicit_and_battle_local(self):
        b, owner, v = arena()
        v.memory['邪诲'] = 1
        b.switch(0, 1)
        ally = b.front(0)
        ally.hp -= 100
        mid = next(m.id for m in ally.skills.values() if m.attack)
        c = cast(ally, v, mid=mid)
        owner.soul_eid = 0
        group.marked_attack(b, v, ally, c)
        self.assertFalse(v.memory['邪诲已触发'])
        owner.soul_eid = 2148
        group.marked_attack(b, v, ally, c)
        self.assertEqual(v.memory['邪诲已触发'], 1)
        self.assertEqual(ally.hp, ally.maxhp-30)
        self.assertEqual(owner.hp, 400)
        v.memory['邪诲'] += 1
        group.marked_attack(b, v, ally, c)
        self.assertEqual(v.memory['邪诲已触发'], 1)

    def test_recipient_hook_and_soul_usage_do_not_retroactively_spend_a_fresh_layer(self):
        b, u, v = arena()
        v.memory['圣诰'] = 1
        u.temp['选择技能'] = 1
        c = cast(u, v)
        group.marked_attack(b, v, u, c)
        group.used(b, c)
        group.marked_attack(b, v, u, c)
        self.assertEqual((v.memory['圣诰'], v.memory['圣诰已触发']), (2, 1))

    def test_combined_marks_between_standard_fronts_in_trial_ignore_erased_sources(self):
        for removed, damage, healing in [(None, 120, 70), (0, 50, 0), (1, 70, 70)]:
            with self.subTest(removed=removed):
                b = Battle([4554, 4647, 4950], [dict(uid=3311, panel={'hp': 4500}), 2724],
                           experimental=True, rules_version=5)
                b.switch(0, 1)
                b.switch(0, 2)
                u, v = b.front(0), b.front(1)
                self.assertFalse(u.trial_only or v.trial_only)
                for i, source in enumerate(b.teams[0][:2]):
                    source.hp = 0
                    source.out = True
                    if i == removed:
                        source.memory['消逝'] = 1
                v.memory['邪诲'] = 1
                v.give('星芳之缠', 3, removable=False)
                u.hp -= 150
                mid = next(m.id for m in u.skills.values() if m.attack)
                c = cast(u, v, mid=mid)
                # Both prior owners have retired. Each marker is independent.
                group.marked_attack(b, v, u, c)
                group.marked_attack(b, v, u, c)
                self.assertEqual(v.hp, 4500-damage)
                self.assertEqual(u.hp, u.maxhp-150+healing)
                self.assertEqual(v.memory['邪诲已触发'], int(removed != 0))

    def test_isolated_from_legacy_rules_standard_and_inactive_owners(self):
        for version in range(1, 5):
            b, u, v = arena(version=version)
            v.memory['邪诲'] = 1
            self.assertIsNone(trial_souls.get_hook(b, u, 'used'))
            group.marked_attack(b, v, u, cast(u, v))
            self.assertFalse(v.memory['邪诲已触发'])
        for flag in ('disabled', 'gone', 'fallen', 'target_dead', 'mismatch'):
            b, u, v = arena()
            v.memory['邪诲'] = 1
            if flag == 'disabled':
                b.experimental = False
            elif flag == 'gone':
                u.memory['消逝'] = 1
            elif flag == 'fallen':
                u.hp = 0
            elif flag == 'target_dead':
                v.hp = 0
            else:
                u.soul_eid = 0
            c = cast(u, v)
            group.used(b, c)
            group.marked_attack(b, v, u, c)
            self.assertFalse(v.memory['邪诲已触发'], flag)
