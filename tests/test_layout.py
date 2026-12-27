"""Check the source checkout and packaged offline menu use the same files."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import start
from tests import CORE_TESTS, DESKTOP_TESTS, SOURCE_ONLY_TESTS


class Layout(TestCase):
    def test_menu_includes_each_test_module_once(self):
        expected = CORE_TESTS + (DESKTOP_TESTS if start.FROZEN else ())
        self.assertEqual(start.TESTS, expected)
        if not start.FROZEN:
            installed = [
                '.'.join(p.relative_to(start.ROOT).with_suffix('').parts)
                for p in (start.ROOT / 'tests').rglob('test_*.py')
            ]
            self.assertCountEqual(installed, CORE_TESTS + DESKTOP_TESTS + SOURCE_ONLY_TESTS)
            self.assertTrue(set(SOURCE_ONLY_TESTS).isdisjoint(start.TESTS))

    def test_default_resources_and_existing_training_records(self):
        with TemporaryDirectory() as folder, patch.object(start, 'RECORDS', Path(folder)):
            for name, select, files in (
                ('双榜120', start.current_profile, ('profiles.json', 'weights.json')),
                ('事件实验', start.current_effects, ('profiles.json', 'weights.json', 'audit.json')),
            ):
                default = select()
                for path in files:
                    self.assertTrue((default / path).is_file(), default / path)
                previous = Path(folder) / '20261227' / name
                previous.mkdir(parents=True)
                for path in files:
                    (previous / path).touch()
                self.assertEqual(select(), default)
                (previous / '训练完成.txt').touch()
                self.assertEqual(select(), previous)

    def test_source_menu_uses_package_names_and_frozen_menu_uses_allowlist(self):
        with patch.object(start.subprocess, 'run') as run:
            start.run('legacy/play.py', '--auto')
        args = run.call_args.args[0][1:]
        expected = ['--tool', 'legacy/play.py'] if start.FROZEN else ['-B', '-m', 'legacy.play']
        self.assertEqual(args, [*expected, '--auto'])
        self.assertEqual(run.call_args.kwargs['cwd'], start.ROOT)
