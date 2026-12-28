"""Offline regression tests with synthetic indexed records."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import gamma_slots as gs


class Slots(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.base = self.root / "base"
        self.base.mkdir()
        self.file = self.base / "MODELS.ARC"
        self.file.write_bytes(b"00aaa--bbb!!")
        self.slots = {"MODELS/00000001": ("MODELS", 2, 3),
                      "MODELS/00000002": ("MODELS", 7, 3)}
        mock = patch.object(gs, "layout", return_value=({"MODELS": self.file}, self.slots))
        mock.start()
        self.addCleanup(mock.stop)
        self.out = self.root / "Merged"

    def make(self, name, data):
        mod = self.root / name
        (mod / gs.SUB).mkdir(parents=True)
        meta = dict(schema=1, id=name, name=name, author="Creator", version="1.0")
        (mod / "mod.json").write_text(json.dumps(meta), encoding="utf-8")
        (mod / gs.SUB / self.file.name).write_bytes(data)
        out = self.root / (name + ".gslots")
        gs.make(self.base, mod, out)
        return out

    def test_roundtrip(self):
        p = self.make("First", b"00XYZ--bbb!!")
        gs.compose(self.base, [p], self.out)
        self.assertEqual((self.out / gs.SUB / self.file.name).read_bytes(), b"00XYZ--bbb!!")
        self.assertEqual(json.loads((self.out / "mod.json").read_text())["author"], "Creator")
        self.assertEqual(self.file.read_bytes(), b"00aaa--bbb!!")

    def test_merge_and_identical(self):
        a = self.make("A", b"00XXX--bbb!!")
        b = self.make("B", b"00aaa--YYY!!")
        gs.compose(self.base, [a, b, a], self.out)
        self.assertEqual((self.out / gs.SUB / self.file.name).read_bytes(), b"00XXX--YYY!!")

    def test_conflict(self):
        a = self.make("A", b"00XXX--bbb!!")
        b = self.make("B", b"00YYY--bbb!!")
        for out in (None, self.out):
            with self.assertRaisesRegex(ValueError, "Conflict MODELS/00000001"):
                gs.compose(self.base, [a, b], out)
        self.assertFalse(self.out.exists())

    def test_unindexed_edit(self):
        with self.assertRaisesRegex(ValueError, "outside"):
            self.make("Gap", b"00aaa++bbb!!")
        self.assertFalse((self.root / "Gap.gslots").exists())

    def test_size_changed(self):
        with self.assertRaisesRegex(ValueError, "Size changed"):
            self.make("Big", b"00aaa--bbb!!+")

    def test_base_changed(self):
        p = self.make("First", b"00XXX--bbb!!")
        self.file.write_bytes(b"00aaa--zzz!!")
        with self.assertRaisesRegex(ValueError, "Base archive"):
            gs.compose(self.base, [p], self.out)
        self.assertFalse(self.out.exists())

    def test_unexpected_member(self):
        p = self.make("First", b"00XXX--bbb!!")
        with zipfile.ZipFile(p, "a") as z:
            z.writestr("../other", b"x")
        with self.assertRaisesRegex(ValueError, "Unknown or wrong-sized"):
            gs.compose(self.base, [p])
        self.assertFalse((self.root / "other").exists())

    def test_no_overwrite(self):
        p = self.make("First", b"00XXX--bbb!!")
        self.out.mkdir()
        with self.assertRaisesRegex(ValueError, "Already exists"):
            gs.compose(self.base, [p], self.out)

    def test_corrupt_delta(self):
        p = self.make("First", b"00XXX--bbb!!")
        bad = self.root / "bad.gslots"
        with zipfile.ZipFile(p) as src, zipfile.ZipFile(bad, "w") as dst:
            for name in src.namelist():
                dst.writestr(name, b"000" if name.startswith("MODELS/") else src.read(name))
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            gs.compose(self.base, [bad], self.out)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
