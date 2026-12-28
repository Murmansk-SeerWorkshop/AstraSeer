"""Check the source checkout and packaged offline menu use the same files."""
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

    def test_application_resources(self):
        for name in ('LICENSE', 'data/roster/ranked120/双榜资料核对.html',
                     'replays/逐回合核对.html', 'liveboard/web/index.html',
                     'data/rules/draft/peak_pool.json'):
            self.assertTrue((start.ROOT / name).is_file(), name)
        self.assertIn('非商业', (start.ROOT / 'LICENSE').read_text(encoding='utf8'))

    def test_default_text_menu_selects_both_actions_manually(self):
        with patch('builtins.input', side_effect=['1', '', 'q']), patch('builtins.print'), \
                patch.object(start, 'run') as run:
            start.main()
        run.assert_called_once_with('pvp/__main__.py', '--choose')

    def test_source_menu_uses_package_names_and_frozen_menu_uses_allowlist(self):
        with patch.object(start.subprocess, 'run') as run:
            start.run('pvp/__main__.py', '--both')
        args = run.call_args.args[0][1:]
        expected = ['--tool', 'pvp/__main__.py'] if start.FROZEN else ['-B', '-m', 'pvp.__main__']
        self.assertEqual(args, [*expected, '--both'])
        self.assertEqual(run.call_args.kwargs['cwd'], start.ROOT)
