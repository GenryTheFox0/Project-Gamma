"""All tests use synthetic files. Never launch or read a game."""
import contextlib
import io
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import tempfile
import unittest
from unittest import mock
import warnings
import zipfile
import zlib

import gamma_mod as sdk


def manifest(name="TestMod"):
    return json.dumps(dict(id=name,schema=1,name="Example",version="1.0")).encode()


def png(w,h):
    def chunk(tag, data):
        return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data))
    return (b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0)) +
            chunk(b"IDAT",zlib.compress(bytes((3*w+1)*h))) + chunk(b"IEND",b""))


class TestSDK(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.app = self.root/"Play"
        self.mods = self.app/"Mods"
        self.order = self.mods/"enabled.txt"
        self.marker = self.app/"Gamma/Direct/GAMMA.exe"
        self.marker.parent.mkdir(parents=True)
        self.marker.write_bytes(b"synthetic marker")
        self.output = self.root/"test.zip"

    def cli(self, *args, fail=False):
        result = io.StringIO()
        with contextlib.redirect_stdout(result), contextlib.redirect_stderr(result):
            code = sdk.main(list(map(str,args)))
        self.assertEqual(code,1 if fail else 0,msg=result.getvalue())
        return result.getvalue()

    def archive(self, *entries, metadata=None):
        with warnings.catch_warnings(), zipfile.ZipFile(self.output,"w") as z:
            warnings.simplefilter("ignore", UserWarning)
            z.writestr("mod.json",metadata if metadata is not None else manifest())
            for name,data in entries:
                # Windows zipfile normalizes backslashes on creation. Keep
                # original bytes to exercise validation of foreign archives.
                if isinstance(name,str) and "\\" in name:
                    info = zipfile.ZipInfo(name)
                    info.filename = name
                    name = info
                z.writestr(name,data)
        return self.output

    def install(self, fail=False):
        return self.cli("install",self.output,"--root",self.app,"--enable",fail=fail)

    def test_roundtrip(self):
        source = self.root/"Mod_1-hi"
        self.cli("init",source)
        self.cli("check",source)
        self.cli("pack",source,"-o",self.output)
        self.cli("check",self.output)
        self.cli("install",self.output,"--root",self.app)
        self.assertIn("[off] Mod_1-hi",self.cli("list","--root",self.app))
        self.cli("--root",self.app,"enable","mod_1-hi")
        self.assertEqual(self.order.read_bytes(),b"Mod_1-hi\n")
        self.cli("disable","Mod_1-hi","--root",self.app)
        self.assertEqual(self.order.read_bytes(),b"")
        self.assertTrue((self.mods/"Mod_1-hi/game/data/xenon/gamma-sdk-sample.txt").is_file())
        self.install(fail=True)
        self.cli("pack",source,"-o",self.output,fail=True)
        self.cli("init",source,fail=True)
        self.assertEqual(self.marker.read_bytes(),b"synthetic marker")

    def assertNoConflict(self):
        self.assertNotIn("CONFLICT",self.cli("list","--root",self.app))

    def assertRejected(self):
        self.install(fail=True)
        self.assertFalse((self.mods/"TestMod").exists())

    def test_priority_and_comments(self):
        self.archive(("game/data/example.txt",b"a"))
        self.install()
        self.archive(("game/DATA/Example.txt",b"b"),metadata=manifest("Other"))
        self.install()
        self.order.write_text("# priority\nTestMod # author\nOther\ntestmod\n",encoding="utf-8-sig")
        listing = self.cli("list","--root",self.app)
        self.assertIn("CONFLICT",listing)
        self.assertIn("winner=TestMod",listing)
        self.cli("enable","other","--root",self.app)
        self.assertIn("winner=Other",self.cli("list","--root",self.app))
        self.cli("disable","TestMod","--root",self.app)
        self.assertEqual(self.order.read_bytes(),b"# priority\n# author\nOther\n")
        self.assertNoConflict()

    def test_manual_install(self):
        folder = self.mods/"Manual"/"game"
        folder.mkdir(parents=True)
        (folder/"readme.txt").write_text("OK")
        self.cli("--root",self.app,"enable","Manual")
        self.assertIn("Manual",self.cli("--root",self.app,"list"))

    def test_windows_paths(self):
        for name in ("../escape.txt", "/game/dev.txt","game\\a.txt","game/a\\..\\b.txt",
                     "C:/x.txt","game/C:/x.txt","//server/share/data.txt","game/../outside.txt",
                     "game/foo//test.txt","game/a.txt:notes.txt","game/CON.txt","game/COM1.txt",
                     "game/COM¹.txt","game/NUL .txt","game/PRN/archive.txt","game/aux/x.txt",
                     "game/lpt0.txt","game/X./Y.txt","game/.","game/x.txt ","game/tab\tx.txt",
                     "game/fi*le.txt","game/long~1.txt","game/f:stream.txt","game/./pic.txt",
                     "game/.. /foo.txt","ui/Other.png","file.txt","mods/enabled.txt",
                     "game/Backups/status.txt","game/SAVES/slot.txt","game/settings.ini",
                     "game/data/mod.sav/file.txt","game/data/mod.header/file.txt"):
            with self.subTest(name=name):
                self.archive((name,b"oops"))
                self.assertRejected()
                self.assertFalse((self.root/"escape.txt").exists())

    def test_block_code(self):
        for ext in "exe XEX dll cmd ps1 vbs sh py com lnk hta js jar lua msi url asi scr bat".split():
            with self.subTest(extension=ext):
                self.archive(("game/data/mod."+ext,b"bad"))
                self.install(fail=True)
        for header in (b"MZ",b"XEX2",b"#!",b"\xef\xbb\xbf#!/bin/sh",b"\x7fELF"):
            self.archive(("game/renamed.bin",header+b"test"))
            self.install(fail=True)
        self.archive(("game/renamed.exe.txt",b"text"))
        self.install(fail=True)

    def test_duplicate_and_shadowed_paths(self):
        for a,b in (("game/test.txt","game/Test.txt"),("game/f/a.txt","game/F/b.txt"),
                    ("game/t.txt","game/t.txt"),("game/t.txt","game/t.txt/a.txt"),
                    ("game/t.txt/child.txt","game/t.txt"),("game/t.txt/","game/t.txt")):
            with self.subTest(a=a,b=b):
                self.archive((a,b""),(b,b""))
                self.install(fail=True)

    def test_bad_ids(self):
        for name in ("", "a"*49, "bad id", "тест", "COM1","Aux","LPT0","..","/a","f/g",".hack",
                     "a\nb","x#b",42):
            with self.subTest(name=name):
                self.archive(("game/demo.txt",b"a"),metadata=manifest(name))
                self.install(fail=True)

    def test_png_assets(self):
        img,loading = png(1280,720),png(1360,752)
        for bad in (b"png",img[:-2],img[:-1]+b"\0",img+b"trailing",loading):
            self.archive(("ui/Title.png",bad))
            self.install(fail=True)
        self.archive(("ui/Title.png",img),("ui/Loading.png",loading))
        self.install()
        self.assertEqual((self.mods/"TestMod/ui/Title.png").read_bytes(),img)

    def test_links_in_archive(self):
        for attr in ((stat.S_IFLNK|0o777)<<16,(stat.S_IFIFO|0o644)<<16,0x400):
            entry=zipfile.ZipInfo("game/test.txt")
            entry.external_attr=attr
            self.archive((entry,b"../outside.txt"))
            self.install(fail=True)

    def test_studio_thumbnail_is_not_an_override(self):
        image=png(192,108)
        self.archive(("preview.png",image))
        self.install(fail=True)
        self.archive(("preview.png",image),("game/one.txt",b"data"))
        self.install()
        self.archive(("preview.png",image),("game/two.txt",b"data"),metadata=manifest("Other"))
        self.install()
        self.assertNoConflict()

    def test_hardlink_on_disk(self):
        folder = self.mods/"Manual"/"game"
        folder.mkdir(parents=True)
        original = self.root/"note.txt"
        original.write_bytes(b"synthetic file")
        os.link(original,folder/"note.txt")
        self.cli("--root",self.app,"enable","Manual",fail=True)
        self.cli("check",folder.parent,fail=True)

    def test_reparse_ancestor(self):
        outside=self.root/"outside"
        outside.mkdir()
        try:
            self.mods.symlink_to(outside,target_is_directory=True)
        except OSError:
            if os.name!="nt":
                self.skipTest("directory links unavailable")
            subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",
                            "New-Item -ItemType Junction -Path ./Play/Mods -Target ./outside -ErrorAction Stop | Out-Null"],
                            cwd=self.root,check=True)
        self.archive(("game/a.txt",b"x"))
        self.install(fail=True)
        self.assertFalse(list(outside.iterdir()))

    def test_bad_zip_and_crc_do_not_publish(self):
        self.output.write_bytes(b"broken")
        self.install(fail=True)
        self.archive(("game/foo.txt",b"hello world"))
        self.output.write_bytes(self.output.read_bytes().replace(b"hello world",b"hello World"))
        self.assertRejected()
        self.assertFalse(self.order.exists())
        self.assertFalse(list(self.mods.glob(".gamma-*")))

    def test_limits_and_manifest(self):
        self.archive(("game/demo.txt",b"a"),metadata=b'{"schema":1,"id":"z","id":"y"}')
        self.install(fail=True)
        self.archive(("game/demo.txt",b"testing"))
        with mock.patch.object(sdk,"MAX_TOTAL",4):
            self.install(fail=True)
        with mock.patch.object(sdk,"MAX_FILES",1):
            self.install(fail=True)
        self.cli("install",self.output,"--root",self.root,fail=True)

    def test_corrupt_enabled_untouched(self):
        self.mods.mkdir()
        self.order.write_bytes(b"../escape\n")
        self.archive(("game/file.txt",b"ok"))
        self.install(fail=True)
        self.assertEqual(self.order.read_bytes(),b"../escape\n")
        self.assertFalse((self.mods/"TestMod").exists())

    def test_quick_order_read_without_copying_archives(self):
        self.archive(("game/data/xenon/test.arc",b"x"*4096))
        self.install()
        self.assertIn("[1] TestMod",self.cli("list","--root",self.app))
        self.cli("install",self.output,"--root",self.app,fail=True)
        self.assertEqual(self.order.read_bytes(),b"TestMod\n")

    def test_file_directory_conflict(self):
        self.archive(("game/foo.txt",b"data"))
        self.install()
        self.archive(("game/foo.txt/note.txt",b"data"),metadata=manifest("Other"))
        self.install()
        self.assertIn("FILE/DIRECTORY CONFLICT game/foo.txt",self.cli("list","--root",self.app))

    def test_case_alias_reinstall(self):
        self.archive(("game/demo.txt",b"first"))
        self.install()
        self.archive(("game/demo.txt",b"second"),metadata=manifest("TESTMOD"))
        self.install(fail=True)
        self.assertEqual((self.mods/"TestMod/game/demo.txt").read_bytes(),b"first")
        self.assertEqual(self.order.read_bytes(),b"TestMod\n")

    def test_synthetic_large_source_and_unicode(self):
        path=self.root/"Example"
        self.cli("init",path)
        f=path/"game/data/xenon/данные.txt"
        f.write_bytes(b"abc123"*(sdk.MIB//3))
        self.cli("pack",path,"-o",self.output)
        self.cli("check",self.output)
        self.install()
        self.assertEqual((self.mods/"Example"/f.relative_to(path)).read_bytes(),f.read_bytes())


if __name__=="__main__":
    unittest.main()
