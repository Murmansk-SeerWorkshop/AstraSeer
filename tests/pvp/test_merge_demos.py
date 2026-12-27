"""Only generated games and temporary files are used here."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pvp.rl.artifacts import fingerprint
from pvp.rl.demonstrations import read_games
from tests.pvp.test_rl_pipeline import synthetic_game
from tools import merge_demos


class MergeDemos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first = dict(synthetic_game(), fingerprint=fingerprint())
        cls.second = synthetic_game('validation')
        cls.third = synthetic_game('test')

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / 'private-fixtures'
        self.folder.mkdir()
        self.a, self.b = self.folder / 'first.jsonl', self.folder / 'last.jsonl'
        self.out = self.root / 'merged.jsonl'
        self.a.write_text(json.dumps(self.first), encoding='utf-8-sig')
        self.b.write_text(json.dumps(self.second) + '\r\n', encoding='utf-8-sig')

    def reject(self, *inputs, output=None):
        target = output or self.out
        stream = StringIO()
        with redirect_stdout(stream), redirect_stderr(stream), self.assertRaises(SystemExit) as raised:
            merge_demos.main([*map(str, inputs), '--output', str(target)])
        self.assertEqual(raised.exception.code, 2)
        for private in (str(self.root), self.folder.name, 'test-game-', 'test-source-',
                        'private-value', self.first['group_ids'][0][0], 'Traceback'):
            self.assertNotIn(private, stream.getvalue())
        self.assertFalse(self.out.exists())
        self.assertFalse(list(self.root.glob('.merged.jsonl.*')))

    def test_cli_standard_library_order_stamps_and_privacy(self):
        more = self.root / 'extra.jsonl'
        more.write_text('\n' + json.dumps(self.third), encoding='utf8')
        before = [path.read_bytes() for path in (self.a, self.b, more)]
        result = subprocess.run(
            [sys.executable, '-S', '-B', '-X', 'utf8', '-m', 'tools.merge_demos',
             str(more), str(self.folder), '--output', str(self.out)],
            cwd=Path(__file__).resolve().parents[2], capture_output=True, encoding='utf8')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), dict(files=3, games=3,
                         groups=dict(train=1, validation=1, test=1)))
        self.assertEqual(result.stderr, '')
        self.assertEqual([path.read_bytes() for path in (self.a, self.b, more)], before)
        self.assertEqual(self.out.read_bytes(), ''.join(
            json.dumps(row) + '\n' for row in (self.third, self.first, self.second)).encode())
        self.assertEqual([g.split for g in read_games(self.out)], ['test', 'train', 'validation'])
        if os.name != 'nt':
            self.assertEqual(self.out.stat().st_mode & 0o077, 0)

    def test_one_split_multiple_games_in_a_file_are_supported(self):
        # Same source within a split is legal, including multiple games in one file.
        with self.a.open('a', encoding='utf8') as out:
            out.write('\n' + json.dumps(synthetic_game(seed=3)))
        summary = merge_demos.merge([self.a], self.out)
        self.assertEqual(summary['groups'], dict(train=2, validation=0, test=0))
        self.assertEqual(len(read_games(self.out)), 2)

    def test_joint_validation_detects_renamed_replay_duplicate_ids_and_source_leakage(self):
        for row in (dict(self.first, game_id='changed', source_id='different', sides=[1]),
                    dict(self.second, game_id=self.first['game_id']),
                    dict(self.second, source_id=self.first['source_id'])):
            self.b.write_text(json.dumps(row), encoding='utf8')
            self.reject(self.a, self.b)

    def test_invalid_rows_fingerprint_and_identifiers_are_not_laundered(self):
        for change in (dict(confirmed=False), dict(pool='trial'), dict(steps=self.second['steps'][:-1]),
                       dict(fingerprint='private-value'), dict(fingerprint=None),
                       dict(source_id='private-value@example.org'), dict(game_id='private-value/user'),
                       dict(source_id='a' * 81), dict(group_ids=[['private-value'], ['wrong']])):
            self.b.write_text(json.dumps(dict(self.second, **change)), encoding='utf8')
            self.reject(self.folder)
        duplicate_key = '{"pool":"trial",' + json.dumps(self.second)[1:]
        for bad in (b'', b' \n', b'\xff', b'{', b'[]', duplicate_key.encode(),
                    b'[' * 1500 + b']' * 1500):
            self.b.write_bytes(bad)
            self.reject(self.folder)

    def test_conflicts_wrong_extensions_and_busy_or_empty_directory(self):
        original = self.a.read_bytes()
        self.reject(self.a, output=self.a)
        self.assertEqual(self.a.read_bytes(), original)
        self.reject(self.a, self.a)
        self.reject(self.a, self.folder)
        self.reject(self.folder, output=self.folder / 'combined.jsonl')
        self.assertFalse((self.folder / 'combined.jsonl').exists())
        self.reject(self.folder, output=self.folder / 'subdir' / 'merged.jsonl')
        self.assertFalse((self.folder / 'subdir').exists())
        self.reject(self.a, output=self.root / 'wrong.txt')
        empty = self.root / 'empty'
        empty.mkdir()
        self.reject(empty, self.a)
        lock = self.folder / '.record-demo.lock'
        lock.touch()
        self.reject(self.folder)
        self.assertTrue(lock.exists())

    def test_cli_accepts_interleaved_inputs_but_never_chooses_between_outputs(self):
        elsewhere = self.root / 'different.jsonl'
        stream = StringIO()
        with redirect_stdout(stream), redirect_stderr(stream):
            with self.assertRaises(SystemExit) as raised:
                merge_demos.main([str(self.a), '--output', str(self.out), '--output', str(elsewhere)])
            self.assertEqual(raised.exception.code, 2)
            self.assertFalse(self.out.exists() or elsewhere.exists())
            self.assertEqual(merge_demos.main(
                [str(self.a), '--output', str(self.out), str(self.b)]), 0)
        self.assertEqual(len(read_games(self.out)), 2)

    def test_directory_protection_uses_filesystem_identity(self):
        alias = self.root / self.folder.name.upper()
        if not alias.exists() or not alias.samefile(self.folder):
            self.skipTest('大小写敏感文件系统')
        output = alias / 'subfolder' / 'combined.jsonl'
        self.reject(self.folder, output=output)
        self.assertFalse(output.parent.exists())

    def test_directory_changes_before_commit_abort_the_merge(self):
        new_game = self.folder / 'appeared.jsonl'

        def changed(path):
            games = read_games(path)
            new_game.write_text(json.dumps(self.third), encoding='utf8')
            return games

        with patch.object(merge_demos, 'read_games', side_effect=changed):
            self.reject(self.folder)
        self.assertEqual(json.loads(new_game.read_text(encoding='utf8')), self.third)

    def test_first_file_cannot_hide_a_second_byte_order_mark(self):
        self.a.write_bytes(b'\xef\xbb\xbf' + self.a.read_bytes())
        self.reject(self.folder)

    def test_refuses_symlinks_including_broken_target_and_ancestor(self):
        alias = self.root / 'linked.jsonl'
        try:
            alias.symlink_to(self.a)
        except (NotImplementedError, OSError):
            self.skipTest('filesystem does not allow symlinks')
        self.reject(alias)
        self.reject(self.folder, output=alias)
        broken = self.root / 'broken.jsonl'
        broken.symlink_to(self.root / 'missing')
        self.reject(self.folder, output=broken)
        self.assertTrue(broken.is_symlink())
        indirect = self.root / 'link'
        indirect.symlink_to(self.folder, target_is_directory=True)
        self.reject(indirect)
        self.reject(indirect / self.a.name)
        (self.folder / 'alias.jsonl').symlink_to(self.a)
        self.reject(self.folder)

    def test_rejects_hardlinked_input_and_special_files(self):
        link = self.root / 'second-name.jsonl'
        os.link(self.a, link)
        self.reject(link)
        if hasattr(os, 'mkfifo'):
            fifo = self.root / 'pipe.jsonl'
            os.mkfifo(fifo)
            self.reject(fifo)

    def test_failed_link_and_concurrent_creation_leave_no_partial_output(self):
        with patch('pvp.rl.artifacts.os.link', side_effect=OSError('private-value')):
            self.reject(self.folder)
        real_link = os.link

        def racing_writer(src, dst):
            Path(dst).write_bytes(b'other writer')
            real_link(src, dst)

        with patch('pvp.rl.artifacts.os.link', side_effect=racing_writer):
            with self.assertRaises(FileExistsError):
                merge_demos.merge([self.folder], self.out)
        self.assertEqual(self.out.read_bytes(), b'other writer')
        self.assertFalse(list(self.root.glob('.merged.jsonl.*')))
