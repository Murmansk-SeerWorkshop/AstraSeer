"""检查双榜及扩展图鉴数据完整性。无需联网。"""
import hashlib
import json
import unittest
from copy import deepcopy
from data.roster.import_roster import validate, read, BUNDLE
from pvp import catalog, terms, trial


class RosterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=read(BUNDLE/'facts.json')
        cls.ref={x['id']:x for x in cls.rows}

    def test_input(self):
        self.assertEqual(validate(self.rows),'2026-12-25')
        self.assertEqual(len(self.ref),120)
        self.assertEqual(sum(len(x['skills']) for x in self.rows),2369)
        self.assertEqual(len({m['id'] for x in self.rows for m in x['skills']}),1955)
        self.assertEqual(sum(len(x['souls']) for x in self.rows),155)
        self.assertEqual([s['id'] for s in self.ref[3432]['souls']],[748,2150])
        self.assertEqual(self.ref[5000]['stats']['体力'],180)
        self.assertEqual(self.ref[3311]['base_total'],726)
        self.assertEqual(self.ref[13311]['base_total'],800)
        self.assertEqual((self.ref[4125]['base_total'],self.ref[4125]['total']),(745,790))
        for r in self.rows:
            for m in r['skills']:
                self.assertIsInstance(m['sure'],bool)
                self.assertIsInstance(m['accuracy'],int)

    def test_invalid_input(self):
        with self.assertRaises(ValueError):validate(self.rows[:-1]+[self.rows[0]])
        rows=deepcopy(self.rows)
        rows[0]['base_total']+=1
        with self.assertRaises(ValueError):validate(rows)


class ExpansionTags(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {int(uid): catalog.profile(int(uid), experimental=True)
                    for uid in terms.expansion()['pets']}

    def test_catalogue_sources_stay_out_of_replay_versions(self):
        from tools.import_seerapi_expansion import TAG_HASHES
        extra = terms.expansion()
        self.assertEqual(extra['tag_resource_hash'], TAG_HASHES)
        self.assertFalse(extra['tag_resource_hash'].keys() & trial.source_versions().keys())
        for kind, key in (('skills', 'skill_tags'), ('souls', 'soul_tags')):
            entries = [entry for row in self.rows.values() for entry in row[kind]]
            self.assertEqual(set(extra[key]), {str(entry['id']) for entry in entries})
            for entry in entries:
                self.assertEqual(entry['tag_source'], 'seerapi')
                self.assertEqual(entry['tags'], extra[key][str(entry['id'])])

    def test_skill_coverage_includes_shared_and_fifth_moves(self):
        pairs = {(uid, m['id']): m['tags'] for uid, row in self.rows.items() for m in row['skills']}
        by_id = {}
        for (_, sid), tags in pairs.items():
            self.assertEqual(tags, by_id.setdefault(sid, tags), sid)
            self.assertEqual(len(tags), len(set(tags)), sid)
        self.assertEqual((len(pairs), sum(map(bool, pairs.values()))), (2355, 2069))
        self.assertEqual((len(by_id), sum(map(bool, by_id.values()))), (1957, 1814))
        self.assertEqual(sum(map(len, by_id.values())), 5380)
        default = {(uid, m.id): m for uid in self.rows for m in catalog.loadout(uid, experimental=True)}
        self.assertEqual((len(default), sum(m.fifth for m in default.values())), (605, 121))
        self.assertEqual([pair for pair in default if not pairs[pair]], [(3670, 14741)])
        self.assertFalse(default[3670, 14741].fifth)
        self.assertEqual(pairs[4450, 36303], ['必中'])  # Only the panel supplies a tag for this fifth.
        self.assertIn('先制', pairs[3670, 36535])

    def test_explain_keeps_classification_separate_from_resolution(self):
        self.assertIn('扩展图鉴分类（SeerAPI） · 减PP、恢复、必中', terms.explain('skill', 24833))
        self.assertIn('扩展图鉴分类（SeerAPI） · 先制、控制、封属', terms.explain('soul', 864))
        self.assertNotIn('扩展图鉴分类', terms.explain('soul', 2072))
        for sid, state in ((14741, '已接入'), (37124, '未实现')):
            text = terms.explain('skill', sid, rules_version=13)
            self.assertIn('扩展图鉴分类（SeerAPI） · 未标注', text)
            self.assertIn('新增精灵' + state, text)
        old = terms.explain('soul', 1769, rules_version=13)
        self.assertIn('规则 13 只提示灵魂干涉，暂不结算疲惫', old)
        self.assertNotIn('100% 尝试使对手疲惫', old)
        current = terms.explain('soul', 1769, rules_version=14)
        self.assertIn('100% 尝试使对手疲惫', current)
        self.assertNotIn('攻击伤害大于零', current)
        self.assertNotIn('待核未实现', current)

    def test_same_skill_keeps_ranked_tags_and_untagged_moves_keep_their_own_rules(self):
        def tags(uid, sid):
            row = catalog.profile(uid, experimental=True)
            return next(m['tags'] for m in row['skills'] if m['id'] == sid)

        self.assertEqual(tags(4676, 24833), ['减PP', '必中'])
        self.assertEqual(tags(3816, 24833), ['减PP', '恢复', '必中'])
        for uid, sid, eid, skipped in ((3670, 14741, 195, ()), (4604, 37124, 1767, ('1767',))):
            self.assertEqual(tags(uid, sid), [])
            self.assertEqual(terms.trigger_tag(eid), 'iconInherent')
            self.assertEqual(trial.missing(uid, sid, rules_version=13), skipped)

    def test_soul_tags_are_keyed_by_mark_even_when_eids_match(self):
        marks = {s['id']: s for row in self.rows.values() for s in row['souls']}
        self.assertEqual(len(marks), 146)
        self.assertTrue(all(s['tags'] for s in marks.values()))
        self.assertEqual(sum(len(s['tags']) for s in marks.values()), 419)
        self.assertEqual(len({tag for s in marks.values() for tag in s['tags']}), 20)
        self.assertIn('减PP', marks[393]['tags'])
        self.assertEqual([s['id'] for s in self.rows[3564]['souls']], [864, 912])
        for sid, chance in ((864, 60), (912, 70)):
            self.assertEqual(marks[sid]['effect_id'], 1151)
            self.assertEqual(marks[sid]['tags'], ['先制', '控制', '封属'])
            self.assertEqual(terms.references()['souls'][str(sid)][1][0], chance)

    def test_control_tag_does_not_determine_hero_layers(self):
        from pvp import Battle
        for uid, sid, layers in ((3434, 750, 0), (3488, 796, 1), (4001, 1257, None)):
            with self.subTest(uid=uid, soul=sid):
                mark = next(s for s in self.rows[uid]['souls'] if s['id'] == sid)
                self.assertIn('控制', mark['tags'])
                battle = Battle([4800, dict(uid=uid, soul=sid)], [4950], experimental=True,
                                seed=17, rules_version=13)
                self.assertEqual(battle.front(0).memory.get('英雄之耀'), layers)
                self.assertEqual(any('跳过英雄之耀' in line for line in battle.opening), layers is None)

    def test_tags_never_supply_tactical_roles_or_change_default_moves(self):
        presets = []
        for uid in sorted(self.rows):
            for m in self.rows[uid]['skills']:
                if not m['fifth']:
                    self.assertIsNone(m['role'], (uid, m['id']))
            bars = [catalog.loadout(uid, advanced=a, experimental=True) for a in (False, True)]
            presets.append([uid, [m.id for m in bars[0]], [m.id for m in bars[1]]])
        # 121 pets on 9533a55, fixed order for both base and advanced five-slot loadouts.
        data = json.dumps(presets, separators=(',', ':')).encode('ascii')
        self.assertEqual(hashlib.sha256(data).hexdigest(),
                         '9c0ca0a68bcea65d7aace4ac199de469a1bbfcda1b10aa0472ed5255460ac7dc')
