"""These tests use in-memory dummy archives only."""
from pathlib import Path
import io
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import prepare as p


def archive(*members):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as stream:
        for name, kind in members:
            entry = tarfile.TarInfo(p.PREFIX + name)
            if kind == "link":
                entry.type = tarfile.SYMTYPE
                entry.linkname = "../bad"
                stream.addfile(entry)
            else:
                entry.size = len(kind)
                stream.addfile(entry, io.BytesIO(kind))
    out.seek(0)
    return out


class Preparation(unittest.TestCase):
    def test_only_mechanics(self):
        good = "src/fsm/battleContext.cpp"
        archive_input = archive((good, b"input"), (p.DATABASE, b"db"),
                                ("../outside.cpp", b"x"), ("tools/file.py", b"x"),
                                ("src/server/main.cpp", b"x"), ("src/selfplay/main.cpp", b"x"),
                                ("resources/moves_lib/plugin.dll", b"x"),
                                ("resources/moves_lib/../../extra.cpp", b"x"))
        self.assertEqual(p.unpack(archive_input), {good: b"input", p.DATABASE: b"db"})

    def test_link_and_duplicate(self):
        with self.assertRaises(ValueError):
            p.unpack(archive((p.DATABASE, "link")))
        with self.assertRaises(ValueError):
            p.unpack(archive((p.DATABASE, b"1"), (p.DATABASE, b"2")))

    def test_reject_modified_dependency(self):
        with self.assertRaisesRegex(ValueError, "database"):
            p.verify({p.DATABASE: b"other"})
        with mock.patch.object(p, "DB_HASH", p.sha(b"db")):
            with self.assertRaisesRegex(ValueError, "source"):
                p.verify({p.DATABASE: b"db", "src/fsm/x.cpp": b"other"})

    def test_extraneous_code_stops_rebuild(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "src"
            files = {"src/fsm/one.cpp": b"first"}
            p.stage(dest, files)
            p.stage(dest, files)
            extra = dest / "src/fsm/two.cpp"
            extra.write_bytes(b"stale")
            with self.assertRaisesRegex(ValueError, "unexpected"):
                p.stage(dest, files)
            self.assertEqual(extra.read_bytes(), b"stale")


if __name__ == "__main__":
    unittest.main()
