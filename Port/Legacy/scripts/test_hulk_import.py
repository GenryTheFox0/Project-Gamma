"""Run with python -m unittest discover -s scripts -p test_hulk_import.py."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import json
import hulk_assets as assets


class ExampleArchive:
    folder = Path("xenon")
    groups = {"Objects": {12: assets.Record(12, 64, 4)}}

    def path(self, group):
        return Path("OBJECTS.ARC")

    def read(self, group, record):
        return b"data"


class ImportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.work = self.root / "work"
        self.work.mkdir()
        self.game = self.root / "game"
        self.output = self.root / "Mods"
        self.entry = dict(type="record", group="Objects", key=12, folder="xenon", sha256="unmodified")
        (self.work / "one.bin").write_bytes(b"test")

    def run_import(self, entries):
        (self.work / assets.STATE).write_text(json.dumps(entries))
        with patch.object(assets, "all_archives", return_value=[ExampleArchive()]), \
             patch.object(assets, "data_folder", return_value=self.game):
            return assets.import_assets(self.game, self.work, self.output, "ffmpeg", 720)

    def test_existing_mod_is_untouched(self):
        self.output.mkdir()
        for name in ("other.gpatch", "textures.bin", "MOVIES_001.USM"):
            (self.output / name).write_bytes(b"keep")
        for entries in ({}, {"one.bin": self.entry}):
            with self.assertRaises(assets.AssetError):
                self.run_import(entries)
            self.assertEqual([x.read_bytes() for x in self.output.iterdir()], [b"keep"] * 3)

    def test_no_changes(self):
        self.assertEqual(self.run_import({}), 0)
        self.assertFalse(self.output.exists())

    def test_record(self):
        self.assertEqual(self.run_import({"one.bin": self.entry}), 0)
        self.assertEqual((self.output / "XENON_OBJECTS.ARC.gpatch").read_bytes()[-4:], b"test")

    def test_partial_failure(self):
        (self.work / "two.bin").write_bytes(b"longer")
        self.assertEqual(self.run_import({"one.bin": self.entry, "two.bin": self.entry}), 1)
        self.assertFalse(self.output.exists())

    def test_invalid_folders(self):
        for entries in ({"../outside": self.entry}, {"one.bin": dict(self.entry, folder="../temp")}):
            with self.assertRaises(assets.AssetError):
                self.run_import(entries)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
