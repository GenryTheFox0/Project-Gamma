"""Checks of the shared test bench with synthetic input. Needs no compiler, build or game file."""
import hashlib
import struct
import tempfile
import unittest
from pathlib import Path

from source_edit import one, part
from test_bench import TitleData, private_work, title_body, title_function

UNIT = '''#define PPC_SPILL first
static void local_sub_82000010(PPCContext& __restrict ctx, uint8_t* base) {
\tlocal();
}
#undef PPC_SPILL
#define PPC_SPILL second
PPC_FUNC(__imp__sub_82000020) {
\tpublic_body();
}
#undef PPC_SPILL
PPC_WEAK_FUNC(sub_82000020, __imp__sub_82000020)
'''


def package(ranges, targets):
    """Write a data package with one import library, one resource and the given memory ranges."""
    jumps = bytearray((TitleData.END - TitleData.FIRST) // 4)
    for address, target in targets.items():
        struct.pack_into('<I', jumps, (address - TitleData.FIRST) // 4, target)
    name = b'kernel'
    imports = struct.pack('<2I', 1, len(name)) + name + struct.pack('<I', 2) + bytes(16)
    resources = struct.pack('<2I', 1, 3) + b'res' + bytes(8)
    blocks = b''.join(struct.pack('<2I', address, len(data)) + data for address, data in ranges)
    return bytes(TitleData.HEADER) + jumps + imports + resources + struct.pack('<I', len(ranges)) + blocks


class SourceEdit(unittest.TestCase):
    def test_marker_must_be_unique(self):
        self.assertEqual(one('a b', 'b', 'c'), 'a c')
        for text in ('a', 'b b'):
            with self.assertRaises(RuntimeError):
                one(text, 'b', 'c')

    def test_part_does_not_end_inside_its_start(self):
        self.assertEqual(part('xx ab ab end', 'ab', 'ab'), 'ab ')


class TitleCode(unittest.TestCase):
    def test_public_function_gets_a_new_name(self):
        body = title_function(UNIT, '82000020', 'renamed')
        self.assertTrue(body.startswith('#define PPC_SPILL second\nPPC_FUNC(renamed) {'))
        self.assertTrue(body.endswith('#undef PPC_SPILL\n'))

    def test_local_function_keeps_its_cleanup(self):
        self.assertEqual(title_body(UNIT, '82000010', local=True), UNIT[:UNIT.index('#define PPC_SPILL second')])


class Title(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'pack.gdat'
        data = package([(0x82000400, b'first range!'), (0x82E10000, b'second')], {0x82110010: 0x82200000})
        self.path.write_bytes(data)
        self.sha = hashlib.sha256(data).hexdigest()

    def test_ranges_and_jump_targets(self):
        title = TitleData(self.path, self.sha)
        self.assertEqual(title.block(0x82E10000), b'second')
        self.assertEqual(title.read(0x82000406, 5), b'range')
        self.assertEqual(title.target(0x82110010), 0x82200000)
        self.assertEqual(title.target(0x82300000), 0x82300000)
        with self.assertRaises(KeyError):
            title.read(0x82000300)

    def test_other_package_is_rejected(self):
        with self.assertRaises(ValueError):
            TitleData(self.path, '0' * 64)


class Work(unittest.TestCase):
    def test_work_folder_must_be_separate(self):
        with tempfile.TemporaryDirectory() as name:
            base = Path(name) / 'base'
            base.mkdir()
            for work in (base, base / 'inside', Path(name)):
                with self.assertRaises(ValueError):
                    private_work(base, work)
            _, work = private_work(base, Path(name) / 'work')
            self.assertEqual((work / 'a.txt'), work.put('a.txt', 'line\n'))
            self.assertEqual((work / 'a.txt').read_bytes(), b'line\n')


if __name__ == '__main__':
    unittest.main()
