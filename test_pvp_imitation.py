"""Checks for leakage, identity and sample provenance in the video comparator."""
import json
import unittest
from copy import deepcopy
from dataclasses import replace
from unittest.mock import patch

from pvp import imitation as im


class VideoData(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(im.FILE.read_text(encoding='utf8'))

    def test_provenance_and_temporal_split(self):
        corpus = im.read(self.doc)
        self.assertEqual(len(corpus.observations), 117)
        self.assertEqual(corpus.excluded['横幅不清'], 29)
        self.assertEqual(len(corpus.fit)+len(corpus.test)+sum(corpus.excluded.values()), 117)
        self.assertTrue(corpus.fit and corpus.test)
        self.assertLess(max(x.segment for x in corpus.fit), 24)
        self.assertGreaterEqual(min(x.segment for x in corpus.test), 24)
        keys = [(x.segment, x.scene.turn) for x in corpus.fit+corpus.test]
        self.assertEqual(len(keys), len(set(keys)))
        for x in corpus.fit+corpus.test:
            self.assertLess(x.before, x.sec)
            self.assertGreater(x.scene.hp, 0)
            self.assertGreater(x.scene.foe_hp, 0)
            self.assertIn('BV12BS3zSEg2', x.url)
            self.assertTrue(im.name(x.scene.actor))
            self.assertTrue(im.move(x.scene.actor, x.skill))

    def test_hand_checked_r6_and_pre_switch_only(self):
        examples = {x.frame:x for x in im.read(self.doc).fit}
        self.assertEqual(examples[12].scene, im.Scene(4950, 6, 73, 4422, 100))
        self.assertEqual((examples[12].skill,examples[12].before,examples[12].sec), (38567,69,72))
        # Opponent is different at the time the banner appears.
        self.assertEqual(examples[1028].scene.foe, 3586)
        self.assertEqual(examples[1028].scene.foe_hp, 49)
        self.assertNotIn(97,examples)
        self.assertNotIn(496,examples)

    def test_bad_data_never_becomes_supervision(self):
        for bad in ({'bvid':'BV1LQSTzsE1y'}, {'mid':123}, {'holdout_from':33}, {'schema':2},
                    {'published':'2026-01-01'}, {'cid':1}, {'index_sha256':'0'*64}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                im.read({**self.doc,**bad})
        for bad in ({'skill':31897},{'skill':None},{'actor':True},{'sec':-1},{'segment':24},
                    {'turn':0},{'alignment':float('nan')},{'player_action':'switch:2'}):
            doc=deepcopy(self.doc)
            doc['observations'][0].update(bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                im.read(doc)
        doc=deepcopy(self.doc)
        doc['observations'].append(doc['observations'][0])
        with self.assertRaises(ValueError):
            im.read(doc)
        doc=deepcopy(self.doc)
        doc['observations'][1]['turn']=6
        with self.assertRaises(ValueError):
            im.read(doc)

    def test_unsuitable_previous_frame_cannot_reenter(self):
        for bad in ({'turn':7}, {'sec':72}, {'sec':80}, {'sec':52},{'actor':None},
                    {'clock':0},{'hp':0},{'hp':None},{'foe_hp':0},{'foe_hp':None},
                    {'segment':2}):
            doc=deepcopy(self.doc)
            doc['observations'][0]['before'].update(bad)
            with self.subTest(bad=bad):
                self.assertNotIn(12,[x.frame for x in im.read(doc).fit])
        doc=deepcopy(self.doc)
        doc['observations'][0]['before']['hp']=157
        with self.assertRaises(ValueError):
            im.read(doc)


class Estimator(unittest.TestCase):
    def test_history_preserves_skill_counts_without_inventing_context(self):
        d=im.corpus()
        model=im.History(d)
        self.assertEqual(sum(len(v) for v in model.actions.values()),51)
        self.assertEqual(len(model.actions[4950]),10)
        self.assertEqual(len(model.pairs),17)
        self.assertTrue(all(row['segment']<24 for rows in model.actions.values() for row in rows))
        self.assertEqual(model.observed(4950),{38566:4,38567:3,29467:2,29466:1})
        self.assertEqual(model.observed(123),{})
        allowed = [29466,38567]
        votes=model.compare(im.Scene(4950,6,73,4422,100),allowed)
        self.assertEqual([r.skill for r in votes], [38567,29466])
        self.assertEqual((votes[0].total,votes[0].paired,votes[0].nearest.frame),(3,1,12))
        self.assertIsNone(votes[1].nearest)
        self.assertFalse(model.compare(im.Scene(4950,6,73,4422,100),[]))

    def test_history_isolation_and_skills_missing_in_fit(self):
        d=im.corpus()
        stripped=replace(d,observations=tuple(r for r in d.observations if r['segment']<24),test=())
        self.assertEqual(im.History(d).actions,im.History(stripped).actions)
        with self.assertRaises(ValueError):
            im.History(replace(d,fit=d.fit+d.test))
        report=im.history_score(d)
        self.assertEqual(report['action_test'],37)
        self.assertEqual(report['paired_test'],12)
        self.assertEqual(report['unseen_pair'],8)
        self.assertLessEqual(report['hits'],report['top2'])
        self.assertLessEqual(report['top2'],12)
        self.assertEqual(im.history_score(stripped)['action_test'],0)

    def test_no_cross_species_no_illegal_no_simulated_turns(self):
        sample=im.corpus().fit[0]
        with patch('pvp.engine.Battle.step', side_effect=AssertionError):
            self.assertFalse(im.rank(replace(sample.scene,actor=3291)))
            self.assertFalse(im.rank(sample.scene,allowed=[]))
            vote=im.rank(sample.scene,allowed=[38567])
        self.assertEqual([x.skill for x in vote],[38567])
        self.assertEqual(vote[0].nearest.frame,12)
        self.assertEqual(im.rank(sample.scene),im.rank(sample.scene,examples=im.corpus().fit))
        self.assertEqual(im.rank(sample.scene,examples=[]),())
        self.assertTrue(all(x.nearest.segment < 24 for x in im.rank(sample.scene)))

    def test_similarity_beats_frequency_for_close_scene(self):
        a=im.corpus().fit[0]
        b=replace(a,skill=38566,scene=im.Scene(4950,40,10,3586,10))
        examples=[a,b,replace(b,segment=2)]
        vote=im.rank(a.scene,examples=examples)
        self.assertEqual((vote[0].skill,vote[0].count),(38567,1))
        self.assertEqual(im.rank(a.scene,examples=examples,frequency=True)[0].skill,38566)
        self.assertEqual(im.rank(b.scene,examples=examples)[0].skill,38566)
        self.assertEqual(im.rank(a.scene,examples=examples[::-1]),vote)

    def test_accuracy_includes_unseen_and_full_score_denominator(self):
        a=im.corpus().fit[0]
        unknown=replace(a,segment=24,scene=replace(a.scene,actor=3291),skill=30381)
        score=im.evaluate([a],[unknown,replace(a,segment=25)])
        self.assertEqual((score.tested,score.covered,score.hits,score.top2,score.baseline),(2,1,1,1,1))
        self.assertEqual(im.evaluate([],[]).tested,0)
        with self.assertRaises(ValueError):
            im.evaluate([a],[a])
        with self.assertRaises(ValueError):
            im.evaluate([a],[replace(a,frame=888)])
        score=im.evaluate(im.corpus().fit,im.corpus().test)
        self.assertLessEqual(score.hits,score.top2)
        self.assertLessEqual(score.top2,score.covered)
        self.assertEqual(score.tested,len(im.corpus().test))
