"""Public release safeguards. All history fixtures stay inside temporary local repositories."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from tools import check_bundle as bundle
from tools import check_public as guard


class PublicBoundary(unittest.TestCase):
    def test_cpp_release_is_limited_to_reviewed_battle_sources(self):
        for name in ('engine/src/fsm/battleFsm.cpp', 'engine/include/astra_priority.h',
                     'session.hpp', 'tests/mechanics.cpp', 'CMakeLists.txt', 'prepare.py'):
            guard.validate_name('cpp/sbs/' + name)
        for name in ('cpp/other.cpp', 'cpp/sbs/extra.md', 'cpp/sbs/engine/extra.cpp',
                     'cpp/sbs/model.cpp', 'cpp/sbs/tests/capture.json', 'cpp/sbs/engine.dll',
                     'native/sbs/worker.cpp', 'cpp/sbs/engine/../session.hpp',
                     'cpp/sbs/database.sqlite', 'cpp/sbs/SESSION.HPP', 'src/battle.cpp'):
            with self.subTest(path=name), self.assertRaises(guard.Blocked):
                guard.validate_name(name)
        for raw in (b'#include <tor' + b'ch/script.h>', b'#include "onnx' + b'runtime_cxx_api.h"',
                    b'namespace x { auto a = tor' + b'ch::empty({2}); }', b'\x00',
                    b'// ghp_' + b'z' * 40):
            with self.subTest(raw=raw[:14]), self.assertRaises(guard.Blocked):
                guard.validate_text('cpp/sbs/session.hpp', raw)

    def test_forbidden_paths_and_disguised_data(self):
        for path in ('/'.join(('pvp', 'rl', 'test.py')), 'my_checkpoint.pt', 'docs/Policy.MD', 'assets/encoder.NPZ',
                     'trai' + 'ning/data/core.jsonl', 'stuff.7z', '.env.dev', 'private/run.py',
                     '模型权重.json', 'pvp/advice.py', 'private-key.pem', 'a/b\\c.txt', 'dist/app.exe'):
            with self.subTest(path=path), self.assertRaises(guard.Blocked):
                guard.validate_name(path)
        for raw in (b'\0binary', b'\x81\xfe', b'import ' + b'torch', b'from pvp import ' + b'rl',
                    b'{"weigh' + b'ts":[1,2]}', b'version https://git-lfs.github.com/spec/v1\n',
                    b'self.rnn = nn.' + b'GRU(3, 4)', b'ghp_' + b'a' * 36):
            with self.subTest(sample=raw[:10]), self.assertRaises(guard.Blocked):
                guard.validate_text('harmless.py', raw)

    def test_archives_must_match_the_public_manifest(self):
        files = {*bundle.ASSETS, bundle.HELPER}
        bundle.review_files(files)
        self.assertEqual(len(files), len(bundle.ASSETS) + 1)
        for bad in (files - {'LICENSE'}, files | {'replays/snapshot.json'},
                    files | {'data/old/weights.json'}, files | {'resources/q.onnx'}):
            with self.assertRaises(guard.Blocked):
                bundle.review_files(bad)
        for name in ('training', '.'.join(('torch', 'nn')), 'pvp.unknown', 'liveboard.odds', 'legacy.play'):
            with self.assertRaises(guard.Blocked):
                bundle.review_modules([name], set())

    def test_public_assets_are_explicit(self):
        for path in bundle.ASSETS:
            guard.validate_name(path)
            self.assertTrue((Path(__file__).resolve().parents[1] / path).is_file(), path)
            self.assertNotIn('*', path)


@unittest.skipUnless(shutil.which('git'), 'Git is required to test local hooks')
class GitObjects(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        self.script = Path(guard.__file__).resolve()
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Local test')
        self.git('config', 'user.email', 'local@example.invalid')
        self.git('config', 'core.hooksPath', 'disabled-for-test-fixtures')
        self.git('config', 'commit.gpgSign', 'false')
        self.git('config', 'core.autocrlf', 'false')
        for p in guard.REQUIRED:
            self.put(p, b'public\n')
        self.git('update-index', '--chmod=+x', '.githooks/pre-commit', '.githooks/pre-push')
        self.base = self.commit()
        self.git('update-ref', 'refs/remotes/origin/main', self.base)

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.dir, env=self.env).decode().strip()

    def put(self, path, data):
        f = self.dir / path
        f.parent.mkdir(exist_ok=True, parents=True)
        f.write_bytes(data)
        self.git('add', '--', path)

    def commit(self):
        self.git('commit', '-qm', 'fixture')
        return self.git('rev-parse', 'HEAD')

    def check(self, *args, updates='', ok=False):
        result = subprocess.run([sys.executable, '-I', '-B', '-S', '-X', 'utf8', str(self.script), *args],
                                cwd=self.dir, env=self.env, input=updates.encode(),
                                stderr=subprocess.PIPE, stdout=subprocess.PIPE)
        self.assertEqual(result.returncode == 0, ok, result.stderr.decode(errors='replace'))
        self.assertNotIn(b'Traceback', result.stderr)

    def test_index_and_push_cover_hidden_intermediate_changes(self):
        self.check('pre-commit', ok=True)
        self.put('readme.txt', b'import ' + b'torch\n')
        (self.dir / 'readme.txt').write_bytes(b'safe\n')
        self.check('pre-commit')
        self.commit()
        self.put('readme.txt', b'safe\n')
        clean = self.commit()
        self.check('pre-commit', ok=True)
        self.check('pre-push', 'origin', next(iter(guard.DESTINATIONS)),
                   updates=f'refs/heads/main {clean} refs/heads/main {self.base}\n')

    def test_media_replacement_and_missing_rules_block_commit(self):
        self.put(next(iter(guard.MEDIA)), b'changed\n')
        self.check('pre-commit')
        self.git('rm', '--cached', '--', next(iter(guard.MEDIA)), 'LICENSE')
        self.check('pre-commit')

    def test_cpp_set_and_content_checked_even_when_a_blob_has_an_alias(self):
        # A shared blob can appear in documentation before it becomes a C++ header.
        # Every file in the C++ module must pass the stricter dependency checks.
        for path in guard.SBS:
            target = self.dir / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b'// public test fixture\n')
        self.git('add', '--', 'cpp/sbs')
        self.check('pre-commit', ok=True)
        self.git('rm', '--cached', '--', 'cpp/sbs/NOTICE.txt')
        self.check('pre-commit')
        self.git('add', '--', 'cpp/sbs/NOTICE.txt')
        raw = b'#include <tor' + b'ch/script.h>\n'
        self.put('z.txt', raw)
        self.put('cpp/sbs/session.hpp', raw)
        self.check('pre-commit')

    def test_ref_and_destination_rules(self):
        self.put('readme.txt', b'safe\n')
        tip = self.commit()
        public = 'https://github.com/Yozakur4/AstraSeer.git'
        update = f'refs/heads/main {tip} refs/heads/main {self.base}\n'
        for url in (public, 'git@github.com:Yozakur4/AstraSeer.git',
                    'ssh://git@github.com/yozakur4/astraseer'):
            with self.subTest(url=url):
                self.check('pre-push', 'origin', url, updates=update, ok=True)
        for url in (public.replace('AstraSeer', 'seer-pvp-ai'), public + '/extra',
                    public.replace('Yozakur4', 'someone-else')):
            with self.subTest(url=url):
                self.check('pre-push', 'origin', url, updates=update)
        self.check('pre-push', 'origin', public, updates=update.replace('main', 'codex/rl-paused'))
        self.check('pre-push', 'origin', public, updates=update.replace(tip, '0' * 40))
        self.check('pre-push', 'origin', public, updates=update.replace(tip, self.base).replace(
            self.base + '\n', tip + '\n'))
        self.check('pre-push', 'origin', public, updates=update.replace('main', 'codex/pets', 1))
        tag = 'refs/tags/v2026.12.28-1000'
        self.check('pre-push', 'origin', public,
                   updates=f'{tag} {tip} {tag} {"0" * 40}\n', ok=True)
