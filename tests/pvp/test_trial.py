"""Coverage and isolation of the opt-in 120-pet catalogue."""
import json
import unittest
from unittest.mock import patch

from pvp import Battle, trial_effects, trial_souls
from pvp.advice import rank
from pvp.catalog import DEFAULT, data, loadout, profile, skill
from pvp.session import Match, canonical
from pvp.state import CURRENT_RULES, Cast, Unit
from pvp.terms import ROOT, combat, explain, references, trigger_tag, trial_table
from pvp.trial import missing, skill_detail, skill_note, soul_note
from pvp.trial_effects import covered, used
from tools import audit_trial


class TrialReport(unittest.TestCase):
    def test_phase_counts_are_separate_from_current_totals_until_dispatch(self):
        report = audit_trial.report()
        self.assertEqual('规则 3 候选待联调' in report, CURRENT_RULES < 3)
        for phase, counts in (('击败判定', (28, 18, 34)), ('回合结束', (5, 1, 10)), ('先制计算', (11, 3, 14))):
            row, = (line for line in report.splitlines() if line.startswith(f'| {phase} |'))
            self.assertEqual(tuple(map(int, row.split('|')[3:6])), counts)
        for sid, eid in ((38009, 2105), (36391, 1767), (38541, 1156)):
            index, = (i for i, (code, _) in enumerate(references()['skills'][str(sid)]) if code == eid)
            self.assertFalse(covered(sid, rules_version=3)[index])

    def test_historical_coverage_repeats_without_leaking_newer_skill_or_soul_notes(self):
        pool = {uid: p for uid, p in data(experimental=True).items() if uid not in DEFAULT}
        defaults = {m.id: m for uid in pool for m in loadout(uid, experimental=True)}
        groups = (defaults, {s for s, m in defaults.items() if m.fifth},
                  {m['id'] for p in pool.values() for m in p['skills']})
        for version, totals in ((2, (758, 101, 1842)), (1, (673, 84, 1748)), (2, (758, 101, 1842))):
            counts = tuple(sum(sum(covered(s, rules_version=version)) for s in ids) for ids in groups)
            self.assertEqual(counts, totals)
        for version in (3, 1, 2, 3):
            old = version < 3
            self.assertEqual('1821' in missing(3541, 38372, rules_version=version), old)
            self.assertEqual('433' in skill_detail(3577, 26032, rules_version=version), old)
            self.assertEqual('2302' in skill_note(4933, 38492, rules_version=version), old)
            text = explain('skill', 38372, rules_version=version)
            self.assertIn('效果 1821 · 命中 · 新增精灵'+('未实现' if old else '已接入'), text)
            for uid, soul in ((4605, 1810), (4732, 1930)):
                self.assertEqual('部分接入' in soul_note(uid, soul, rules_version=version), not old)
                self.assertEqual('部分接入' in explain('soul', soul, rules_version=version), not old)
            self.assertEqual('形态免弱化' in soul_note(3577, 881, rules_version=version), not old)
            self.assertEqual('光之惩戒形态与圣光祝福' in soul_note(3577, 881, rules_version=version),
                             version == 2)
        self.assertEqual(trial_souls.PARTIAL, trial_souls.partial_for(CURRENT_RULES))

    def test_partial_souls_are_identified_separately_from_skill_coverage(self):
        from pvp.trial_souls import PARTIAL
        report = audit_trial.report()
        self.assertIn(f'{len(PARTIAL)} 个仅部分接入', report)
        self.assertEqual(report.count('（部分接入）'), len(PARTIAL))
        for sid, mark in PARTIAL.items():
            self.assertEqual(references()['souls'][str(sid)], [mark.eid, list(mark.expected)])
            self.assertIn(f'| {mark.eid} | {mark.active} | {mark.missing} |', report)

    def test_coverage_includes_separate_default_fifth_subset(self):
        lines = audit_trial.report().splitlines()
        self.assertIn('## 默认配招高频缺失词条', lines)
        trial = {uid: p for uid, p in data(experimental=True).items() if uid not in DEFAULT}
        defaults = [m for uid in trial for m in loadout(uid, experimental=True)]
        groups = {
            '默认配招': {m.id for m in defaults},
            '默认第五技能': {m.id for m in defaults if m.fifth},
            '全部可选招式': {m['id'] for p in trial.values() for m in p['skills']},
        }
        for label, ids in groups.items():
            total = sum(len(references()['skills'][str(sid)]) for sid in ids)
            done = sum(sum(covered(sid)) for sid in ids)
            row = f'| {label} | {len(ids)} | {done} / {total} | {total-done} | {done/total:.2%} |'
            self.assertIn(row, lines)

    def test_frequent_missing_counts_rows_once_per_skill_and_all_owners(self):
        rows = {'1': [[20, []], [20, []], [10, []], [30, []], [30, []], [30, []]],
                '2': [[20, []], [20, []], [10, []], [10, []], [10, []], [30, []], [40, []]],
                '3': [[40, []]] * 4}
        flags = {1: (False,) * 6, 2: (False,) * 5 + (True, False), 3: (False,) * 4}
        owners = {1: {1, 2}, 2: {1}, 3: {3}}
        with patch.object(audit_trial, 'references', return_value={'skills': rows}), \
             patch.object(audit_trial, 'covered', side_effect=flags.__getitem__):
            ranked = audit_trial.frequent_missing(owners, {2})
        self.assertEqual(ranked, [(40, 5, 1, 2), (10, 4, 3, 2), (20, 4, 2, 2)])


class TrialAttackSouls(unittest.TestCase):
    @staticmethod
    def attack(uid, mid, damage, soul=None, **flags):
        b = Battle([dict(uid=uid, soul=soul, panel={'hp': 1800})],
                   [dict(uid=2724, panel={'hp': 1200})], experimental=True, audit=True)
        u, v = b.front(0), b.front(1)
        u.hp = 500
        return b, Cast(u, v, u.skills[mid], True, damage=damage, **flags)

    def test_oscar_recovery_and_one_turn_bonus_for_each_version(self):
        for soul, bonus in ((740, .5), (1030, 1)):
            for damage in (598, 600):
                with self.subTest(soul=soul, damage=damage):
                    b, c = self.attack(3425, 31056, damage, soul)
                    u = c.user
                    u.give('禁疗', 3)
                    used(b, c)
                    self.assertEqual(u.hp, 500+damage//2)
                    self.assertFalse(u.value('增伤'))
                    b.purge(u)
                    u.turn += 1
                    self.assertEqual(u.value('增伤'), bonus if damage < 600 else 0)
                    used(b, c)
                    self.assertEqual(u.hp, 500+damage//2+(damage if damage < 600 else damage//2))
                    u.turn += 1
                    self.assertFalse(u.value('增伤'))
        b, c = self.attack(3425, 31056, 600)
        c.user.hp = 1799
        used(b, c)
        c.user.turn += 1
        self.assertEqual(c.user.value('增伤'), 1)

    def test_attack_thresholds_are_strict_and_use_different_damage_kinds(self):
        for uid, mid, threshold in ((3577, 31846, 280), (3739, 32664, 300)):
            for delta in (-1, 0, 1):
                with self.subTest(uid=uid, delta=delta):
                    b, c = self.attack(uid, mid, threshold+delta)
                    u, v = c.user, c.target
                    v.resist.update(固定=20, 百分比=25)
                    used(b, c)
                    if uid == 3577:
                        self.assertEqual(v.hp, 900 if delta else 1200)
                        self.assertEqual(u.hp, 800 if delta < 0 else 500)
                    else:
                        self.assertEqual((u.hp, v.hp), (740, 960) if delta > 0 else (500, 1200))
                    self.assertFalse(v.value('封属') or u.value('必暴'))
                    u.turn += 1
                    v.turn += 1
                    self.assertEqual(bool(v.value('封属')), uid == 3577 and delta > 0)
                    self.assertEqual(bool(u.value('必暴')), delta < 0)

    def test_soul_requires_positive_attack_damage_and_correct_owner_and_eid(self):
        for uid, atk, status in ((3577, 31846, 26032), (3425, 31056, 25635), (3739, 32664, 26426)):
            for mid, damage, flags in ((status, 400, {}), (atk, 0, {}), (atk, 200, {'missed': True}),
                                       (atk, 400, {'invalid': True})):
                b, c = self.attack(uid, mid, damage, **flags)
                before = b.snapshot()
                used(b, c)
                self.assertEqual(b.snapshot(), before)
        for key in ('uid', 'soul', 'soul_eid', 'trial_only'):
            b, c = self.attack(3577, 31846, 100)
            setattr(c.user, key, 0)
            before = b.snapshot()
            used(b, c)
            self.assertEqual(b.snapshot(), before)

    def test_real_attack_and_audit_distinguish_partial_soul_from_skill(self):
        b, c = self.attack(3577, 31846, 0)
        c.user.give('必中', 1)
        attack = b.execute(c.user, c.id, True)
        self.assertGreater(attack.damage, 0)
        self.assertEqual(c.target.hp, 1200-attack.damage-400)
        rules = [r for r in b.ledger.report(b)['rules'] if r.get('soul') == 881]
        self.assertEqual([r['eid'] for r in rules], [1164])
        for uid, soul in ((3425, 740), (3425, 1030), (3577, 881), (3739, 1017)):
            self.assertIn('部分接入', soul_note(uid, soul))
            self.assertIn('未实现', explain('soul', soul))
            self.assertIn('部分接入', explain('soul', soul))
        self.assertIn('未实现', soul_note(4586, 1791))
        self.assertIn('未实现', soul_note(4586, 881))
        self.assertEqual(soul_note(4950, 2149), '')

    def test_next_turn_soul_bonus_does_not_remove_an_existing_longer_effect(self):
        for damage, key in ((281, '封属'), (279, '必暴')):
            b, c = self.attack(3577, 31846, damage)
            unit = c.target if damage > 280 else c.user
            unit.give(key, 3)
            used(b, c)
            self.assertTrue(unit.value(key))
            unit.turn += 2
            self.assertTrue(unit.value(key))


class TrialStandingSouls(unittest.TestCase):
    @staticmethod
    def setup_cast(uid, mid, allies=(), version=3):
        b = Battle([uid, *allies], [2724], experimental=True, audit=True, rules_version=2)
        b.rules_version = version
        u = b.front(0)
        return b, Cast(u, b.front(1), u.skills[mid], True, power=u.skills[mid].power)

    def test_1810_uses_battle_clock_and_grants_priority_to_status_moves_too(self):
        for turn in (1, 9, 10, 19, 20):
            for mid in (37132, 28610):
                b, c = self.setup_cast(4605, mid)
                b.turn = turn
                before = b.snapshot(), b.rng.getstate(), list(b.log)
                for _ in range(2):
                    self.assertEqual(trial_effects.priority_bonus(b, c.user, mid), turn//10)
                self.assertEqual((b.snapshot(), b.rng.getstate(), b.log), before)
                trial_effects.prepare(b, c)
                self.assertEqual(c.power, 85+5*turn if mid == 37132 else 0)

    def test_881_priority_is_bound_to_the_form_and_never_added_to_older_rules(self):
        for version in (1, 2, 3):
            b, c = self.setup_cast(3577, 31846, version=version)
            for mid in c.user.skills:
                self.assertEqual(trial_effects.priority_bonus(b, c.user, mid), int(version == 3))
        c.user.soul_eid = 0
        self.assertEqual(trial_effects.priority_bonus(b, c.user, c.id), 0)

    def test_1930_counts_other_living_slots_and_heals_once_after_damage(self):
        b, c = self.setup_cast(4732, 37813, (4950, 3577, 4605, 4808))
        u, pair, _, fallen, gone = b.teams[0]
        self.assertIsNotNone(pair.reserve)
        fallen.hp, gone.memory['消逝'] = 0, 1
        u.hp = 100
        u.give('禁疗', 1)
        c.damage = 399
        trial_effects.prepare(b, c)
        self.assertAlmostEqual(c.multiplier, 1.1)
        self.assertEqual(u.hp, 100)
        used(b, c)
        self.assertEqual(u.hp, 139)
        self.assertEqual(len([r for r in b.ledger.report(b)['rules'] if r.get('soul') == 1930]), 2)

    def test_1930_does_not_heal_a_miss_status_or_solo_attacker(self):
        for mid, allies, miss in ((37813, (), False), (28976, (4950,), False), (37813, (4950,), True)):
            b, c = self.setup_cast(4732, mid, allies)
            c.user.hp, c.damage, c.missed = 100, 399, miss
            trial_effects.prepare(b, c)
            used(b, c)
            self.assertEqual((c.multiplier, c.user.hp), (1, 100))

    def test_new_standing_effects_require_the_right_eid_and_version(self):
        for uid, mid in ((4605, 37132), (4732, 37813)):
            for version in (1, 2, 3):
                b, c = self.setup_cast(uid, mid, (4950,), version)
                b.turn, c.damage, c.user.hp = 10, 400, 100
                if version == 3:
                    c.user.soul_eid = 0
                trial_effects.prepare(b, c)
                used(b, c)
                self.assertEqual((c.power, c.multiplier, c.user.hp), (c.move.power, 1, 100))
                self.assertEqual(trial_effects.priority_bonus(b, c.user, mid), 0)

    def test_execute_1930_multiplies_attack_and_heals_once_from_actual_damage(self):
        for version in (2, 3, 2):
            with self.subTest(version=version):
                b, c = self.setup_cast(4732, 37813, (4950, 3896), version)
                c.user.hp = 100
                c.user.give('必中', 1)
                c.target.shield = 50
                attack = b.execute(c.user, c.id, True)
                events = b.ledger.report(b)['events']
                formula, = (e['formula'] for e in events if e['kind'] == '攻击')
                self.assertAlmostEqual(formula['multiplier'], 1.1 if version == 3 else 1)
                self.assertEqual(attack.raw, int(formula['base'] * formula['multiplier']))
                self.assertGreater(attack.damage, 0)
                self.assertEqual(attack.damage, attack.raw-50)
                recovered = [e['recovered'] for e in events if e['kind'] == '恢复']
                self.assertEqual(recovered, [attack.damage//10] if version == 3 else [])
                self.assertEqual(c.user.hp, 100+sum(recovered))

    def test_execute_1810_uses_versioned_power_once_in_damage_formula(self):
        damage = {}
        for version, power in ((2, 85), (3, 135)):
            b, c = self.setup_cast(4605, 37132, version=version)
            b.turn = 10
            b.start()
            c.user.give('必中', 1)
            attack = b.execute(c.user, c.id, True)
            report = b.ledger.report(b)
            formula, = (e['formula'] for e in report['events'] if e['kind'] == '攻击')
            self.assertEqual((attack.power, formula['power']), (power, power))
            self.assertEqual(c.move.power, 85)
            self.assertEqual([r['eid'] for r in report['rules'] if r.get('soul') == 1810],
                             [2203] if version == 3 else [])
            damage[version] = attack.damage
        self.assertGreater(damage[3], damage[2])

    def test_execute_rejects_valid_soul_and_eid_from_the_wrong_owner(self):
        for uid, mid, soul, eid in ((4605, 37132, 1930, 2346), (4732, 37813, 1810, 2203)):
            with self.subTest(uid=uid):
                b, c = self.setup_cast(uid, mid, (4950,))
                b.turn = 10
                b.start()
                c.user.soul, c.user.soul_eid = soul, eid
                c.user.hp = 100
                c.user.give('必中', 1)
                attack = b.execute(c.user, c.id, True)
                self.assertGreater(attack.damage, 0)
                self.assertEqual((attack.power, attack.multiplier, c.user.hp), (c.move.power, 1, 100))
                self.assertEqual(trial_effects.priority_bonus(b, c.user, mid), 0)
                self.assertFalse(any('soul' in r for r in b.ledger.report(b)['rules']))

    def test_execute_original_attack_souls_dispatch_once_from_rules_two_onward(self):
        for uid, soul, mid in ((3425, 740, 31056), (3425, 1030, 31056),
                               (3577, 881, 31846), (3739, 1017, 32664)):
            for version in (1, 2, 3):
                with self.subTest(soul=soul, version=version):
                    b = Battle([dict(uid=uid, soul=soul)], [dict(uid=2724, panel={'hp': 2000})],
                               experimental=True, audit=True, rules_version=min(version, CURRENT_RULES))
                    b.rules_version = version
                    u = b.front(0)
                    u.hp = 100
                    u.give('必中', 1)
                    attack = b.execute(u, mid, True)
                    self.assertGreater(attack.damage, 0)
                    applied = [r['soul'] for r in b.ledger.report(b)['rules'] if 'soul' in r]
                    self.assertEqual(applied, [] if version == 1 else [soul])


class TrialPool(unittest.TestCase):
    def test_standard_does_not_silently_accept_a_trial_unit(self):
        for marker in (1, 'true', None, []):
            with self.assertRaises(ValueError):
                Battle([4586], [4950], experimental=marker)
        with self.assertRaises(ValueError):
            Battle([dict(uid=4586, experimental=True)], [4950])
        with self.assertRaises(ValueError):
            Battle([4586], [4950])
        with self.assertRaises(ValueError):
            Unit(4586, 0, 0)
        self.assertEqual(len(data()), 24)
        self.assertEqual(len(data(experimental=True)), 120)
        self.assertEqual(set(data()), set(DEFAULT))
        self.assertNotIn(4586, DEFAULT)

    def test_membership_panels_and_effect_order(self):
        chart = json.loads((ROOT / 'facts.json').read_text(encoding='utf8'))
        table = trial_table()
        pool = data(experimental=True)
        self.assertEqual(list(pool), [r['id'] for r in chart])
        self.assertEqual(sum(len(p['souls']) for p in pool.values()), 155)
        self.assertFalse(set(combat()['skills']) & set(table['skills']))
        known = set()
        for uid, row in pool.items():
            source = table['pets'][str(uid)]
            self.assertEqual({s['id'] for s in row['souls']}, set(source['souls']))
            self.assertEqual(len(row['skills']), len(source['moves']))
            for sid, fifth, _, _ in source['moves']:
                m = skill(uid, sid, experimental=True)
                self.assertEqual(m.fifth, fifth)
                known.add(sid)
                self.assertNotIn(str(sid), references()['conflicts'])
                if uid in DEFAULT:
                    continue
                raw = references()['skills'][str(sid)]
                self.assertEqual(len(covered(sid)), len(raw))
                self.assertEqual(len(table['hints'].get(str(sid), [])), len(raw))
                for eid, _ in raw:
                    self.assertIn(trigger_tag(eid), ('iconHit', 'iconInherent', 'iconComp', 'unmarked'))
                self.assertEqual(bool(skill_note(uid, sid)), bool(skill_detail(uid, sid)))
        self.assertEqual(len(known), 1972)
        self.assertIn('冲突', explain('skill', 38236))
        with self.assertRaises(ValueError):
            skill(4861, 38236, experimental=True)

    def test_every_default_team_has_an_attack_and_checked_fifth(self):
        for uid, row in data(experimental=True).items():
            for s in row['souls']:
                with self.subTest(uid=uid, soul=s['id']):
                    u = Unit(uid, 0, 0, soul=s['id'], experimental=True)
                    self.assertEqual(len(u.skills), 4 if uid == 2724 else 5)
                    self.assertTrue(any(m.attack and m.power for m in u.skills.values()))
                    self.assertEqual(sum(m.fifth for m in u.skills.values()), int(uid != 2724))
                    self.assertEqual(bool(soul_note(uid, u.soul)), uid not in DEFAULT)
                    self.assertEqual(u.soul_eid, references()['souls'][str(s['id'])][0])
                    if uid in DEFAULT:
                        self.assertEqual(u.skills, Unit(uid, 0, 0, soul=s['id']).skills)

    def test_two_owners_of_same_eid_do_not_receive_another_soul(self):
        for s in (752, 1209):
            b = Battle([dict(uid=3437, soul=s)], [4586], experimental=True, audit=True)
            self.assertEqual((b.front(0).soul, b.front(0).soul_eid), (s, 1035))
            self.assertTrue(any(f'魂印 {s}' in line for line in b.opening))
            self.assertFalse(any('hook' in item for item in b.timeline))

    def test_explicit_skips_are_visible_in_trace_and_query(self):
        b = Battle([4586], [2724], experimental=True, audit=True)
        u = b.front(0)
        detail = skill_detail(4586, 37005)
        self.assertIn('2094', detail)
        self.assertIn('真实伤害', detail)
        self.assertIn('未实现', explain('skill', 37005))
        self.assertIn('未实现', explain('soul', u.soul))
        self.assertIn('星界圣令', explain('skill', 38525))
        self.assertTrue(b.execute(u, 37005, True))
        self.assertTrue(any('2094' in line and '跳过' in line for line in b.log))
        self.assertTrue(any('2094' in r.get('skipped', []) for r in b.ledger.report(b)['rules']))
        self.assertIn('2094', missing(4586, 37005))

    def test_no_fifth_and_evaluation_isolation(self):
        from pvp import blade, sand
        m = Match([2724, 4586], [4903, 4354], experimental=True)
        b = m.battle
        u, v = b.front(0), b.front(1)
        self.assertIsNone(sand.fifth_factor(u, v))
        self.assertEqual(blade.pp_gap(v, u), 0)
        snapshot = canonical([b.snapshot(), b.ledger.report(b), b.rng.draws, b.timeline])
        self.assertTrue(rank(b, 0))
        self.assertEqual(snapshot, canonical([b.snapshot(), b.ledger.report(b), b.rng.draws, b.timeline]))
        with self.assertRaises(ValueError):
            loadout(2724, (*u.skills, 38567), experimental=True)
        self.assertNotIn('trial_presets', profile(4950))
