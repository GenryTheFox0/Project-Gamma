"""Run with python -m unittest discover -s SDK -p test_hulk_import.py."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import json
import hulk_assets as assets
import struct

import numpy as np
from PIL import Image


class ExampleArchive:
    def __init__(self, folder):
        self.folder = folder
    groups = {"Objects": {12: assets.Record(12, 64, 4)}}

    def path(self, group):
        return self.folder / "OBJECTS.ARC"

    def read(self, group, record):
        return b"data"


class ImportTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.work = self.root / "work"
        self.work.mkdir()
        self.game = self.root / "game" / "data" / "xenon"
        self.game.mkdir(parents=True)
        (self.game / "OBJECTS.ARC").write_bytes(b"a" * 64 + b"data" + b"z" * 8)
        self.output = self.root / "MyMod"
        self.entry = dict(type="record", group="Objects", key=12, folder="xenon", sha256="unmodified")
        (self.work / "one.bin").write_bytes(b"test")

    def run_import(self, entries):
        (self.work / assets.STATE).write_text(json.dumps(entries))
        with patch.object(assets, "all_archives", return_value=[ExampleArchive(self.game)]), \
             patch.object(assets, "data_folder", return_value=self.game):
            return assets.import_assets(self.game, self.work, self.output, "ffmpeg", 720)

    def test_existing_mod_is_untouched(self):
        self.output.mkdir()
        for name in ("mod.json", "other.dds", "1110.USM"):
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
        self.assertEqual((self.output / "game/data/xenon/OBJECTS.ARC").read_bytes(), b"a" * 64 + b"test" + b"z" * 8)
        self.assertEqual(json.loads((self.output / "mod.json").read_text())["id"], "MyMod")
        self.assertEqual((self.game / "OBJECTS.ARC").read_bytes()[64:68], b"data")

    def test_mod_id(self):
        self.output = self.root / "not a mod id"
        with self.assertRaises(ValueError):
            self.run_import({"one.bin": self.entry})

    def test_partial_failure(self):
        (self.work / "two.bin").write_bytes(b"longer")
        self.assertEqual(self.run_import({"one.bin": self.entry, "two.bin": self.entry}), 1)
        self.assertFalse(self.output.exists())

    def test_invalid_folders(self):
        for entries in ({"../outside": self.entry}, {"one.bin": dict(self.entry, folder="../temp")}):
            with self.assertRaises(assets.AssetError):
                self.run_import(entries)
        self.assertFalse(self.output.exists())


class TextureTests(unittest.TestCase):
    def test_player_hash(self):
        """Values from Hash64 of the player, compiled from its source."""
        self.assertEqual(assets.player_hash(b""), 0x0000000000000000)
        self.assertEqual(assets.player_hash(b"Project GAMMA"), 0x512D6E79E20C82A8)
        self.assertEqual(assets.player_hash(bytes(range(64)), 7), 0xE21ED699AD7B5DC1)

    def test_full_chain(self):
        """The player rejects a replacement without every level, or with a wrong length."""
        mip = assets.Mip(False, 16, 8, 0, 32, 32)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "a.png"
            Image.fromarray(np.full((16, 32, 4), 200, np.uint8)).save(path)
            for label, block, size in (("BC1", 4, 8), ("BC3", 4, 16), ("RGBA8", 1, 4)):
                texture = assets.Texture("a", label, block, size, [mip])
                levels = assets.texture_levels(path, texture)
                self.assertEqual([level[:2] for level in levels], [(32, 16), (16, 8), (8, 4), (4, 2), (2, 1), (1, 1)])
                data = assets.dds(label, 32, 16, [level[2] for level in levels], extended=True)
                expected = 148 + sum(-(-max(1, 32 >> i) // block) * -(-max(1, 16 >> i) // block) * size for i in range(6))
                self.assertEqual(len(data), expected)
                self.assertEqual(struct.unpack_from("<I", data, 28)[0], 6)
                self.assertEqual(data[84:88], b"DX10")

    def test_colour_order(self):
        """The archives and the player keep 8-bit colour as blue, green, red, alpha."""
        texture = assets.Texture("a", "RGBA8", 1, 4, [assets.Mip(False, 4, 4, 0, 16, 16)])
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "a.png"
            Image.new("RGBA", (4, 4), (10, 20, 30, 40)).save(path)
            body = assets.texture_levels(path, texture)[0][2]
        self.assertEqual(body[:4], bytes((30, 20, 10, 40)))
        self.assertEqual(assets.to_image("RGBA8", 4, 4, body).getpixel((0, 0)), (10, 20, 30, 40))


if __name__ == "__main__":
    unittest.main()
