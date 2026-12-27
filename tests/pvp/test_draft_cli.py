"""Smoke tests through the documented source entry point with no site packages."""
import json
from pathlib import Path
import subprocess
import sys
import unittest


def cli(*args):
    return subprocess.run([sys.executable, '-X', 'utf8', '-B', '-S', '-m', 'tools.draft', *args],
                          cwd=Path(__file__).resolve().parents[2],
                          capture_output=True, encoding='utf8')


class DraftCommand(unittest.TestCase):
    def test_json_has_separate_reproducible_steps_and_rankings(self):
        args = ('--ours', '帝皇之戎', '--theirs', '4766', '--banned', '3788',
                '--available', '4797，3432 3056', '--revealed', '4797,3432',
                '--team-size', '3', '--limit', '1', '--json')
        p = cli(*args)
        self.assertEqual(p.returncode, 0, p.stderr)
        report = json.loads(p.stdout)
        self.assertEqual(p.stdout, cli(*args).stdout)
        self.assertEqual(report['team'], [4950, 4797, 3432])
        self.assertTrue(report['complete'])
        self.assertFalse(report['experimental'])
        self.assertEqual(len(report['completion']), 2)
        self.assertEqual(len(report['picks']), 1)
        self.assertEqual(report['bans'][0]['uid'], 3432)
        self.assertEqual(report['leads'][0]['uid'], 4950)
        self.assertEqual(report['picks'][0]['example']['move'], 38019)
        self.assertNotIn('win_rate', p.stdout)

    def test_bad_ids_or_values_fail_cleanly_instead_of_falling_back(self):
        for args in (('--ours', '幻影蝶'), ('--limit', '0'), ('--team-size', '7'),
                     ('--theirs', '4950,帝皇之戎'), ('--ours', '4950', '--banned', '4950'),
                     ('--experimental', '--ours', '4000', '--season', '2026-12-11')):
            with self.subTest(args=args):
                p = cli(*args)
                self.assertEqual(p.returncode, 2)
                self.assertFalse(p.stdout)
                self.assertNotIn('Traceback', p.stderr)

    def test_unknown_season_and_shortage_are_visible_in_text(self):
        p = cli('--experimental', '--season', '未知周期', '--available', '2724', '--limit', '1')
        self.assertEqual(p.returncode, 0, p.stderr)
        for label in ('试验', '未知', '不足', '幻影蝶', '出场', '禁用', '首发', '补齐', '2026-12-25'):
            self.assertIn(label, p.stdout)

    def test_list_and_mirror_switch_are_explicit(self):
        p = cli('--list')
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('帝皇之戎', p.stdout)
        self.assertNotIn('幻影蝶', p.stdout)
        p = cli('--allow-mirror', '--team-size', '1', '--ours', '4950', '--theirs', '4950',
                '--season', '2026-12-11', '--json')
        self.assertEqual(p.returncode, 0, p.stderr)
        r = json.loads(p.stdout)
        self.assertEqual(r['season'], '2026-12-11')
        self.assertEqual(r['team'], [4950])
        self.assertEqual(r['bans'], [])
