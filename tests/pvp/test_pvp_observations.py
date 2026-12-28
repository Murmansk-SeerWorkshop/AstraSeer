"""Checks for chronology, identity and sample provenance in the video comparator."""
import json
import unittest
from copy import deepcopy

from pvp import observations as im


class VideoData(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(im.FILE.read_text(encoding='utf8'))

    def test_provenance_and_chronology(self):
        corpus = im.read(self.doc)
        self.assertEqual(len(corpus.observations), 117)
        self.assertEqual(corpus.excluded['横幅不清'], 29)
        self.assertEqual(len(corpus.pairs)+sum(corpus.excluded.values()), 117)
        self.assertTrue(corpus.pairs)
        keys = [(x.segment, x.scene.turn) for x in corpus.pairs]
        self.assertEqual(len(keys), len(set(keys)))
        for x in corpus.pairs:
            self.assertLess(x.before, x.sec)
            self.assertGreater(x.scene.hp, 0)
            self.assertGreater(x.scene.foe_hp, 0)
            self.assertIn('BV12BS3zSEg2', x.url)
            self.assertTrue(im.name(x.scene.actor))
            self.assertTrue(im.move(x.scene.actor, x.skill))

    def test_hand_checked_r6_and_pre_switch_only(self):
        examples = {x.frame:x for x in im.read(self.doc).pairs}
        self.assertEqual(examples[12].scene, im.Scene(4950, 6, 73, 4422, 100))
        self.assertEqual((examples[12].skill,examples[12].before,examples[12].sec), (38567,69,72))
        # Opponent is different at the time the banner appears.
        self.assertEqual(examples[1028].scene.foe, 3586)
        self.assertEqual(examples[1028].scene.foe_hp, 49)
        self.assertNotIn(97,examples)
        self.assertNotIn(496,examples)

    def test_malformed_evidence_is_rejected(self):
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
                self.assertNotIn(12,[x.frame for x in im.read(doc).pairs])
        doc=deepcopy(self.doc)
        doc['observations'][0]['before']['hp']=157
        with self.assertRaises(ValueError):
            im.read(doc)



class VideoHistory(unittest.TestCase):
    def test_browse_all_identifiable_banners_without_inventing_context(self):
        data = im.corpus()
        archive = im.history()
        self.assertEqual(sum(len(v) for v in archive.actions.values()), 88)
        self.assertEqual(archive.pairs, data.pairs)
        self.assertTrue(any(x.segment >= 24 for x in archive.pairs))
        self.assertLess(len(archive.pairs), 88)
        self.assertEqual(archive.observed(123), {})
        for rows in archive.actions.values():
            seconds = [row['sec'] for row in rows]
            self.assertEqual(seconds, sorted(seconds))
