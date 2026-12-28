"""CPU-only soldier regression. No game, profile, controller or save access."""
import argparse
import ctypes
import hashlib
import os
from pathlib import Path
import re
import struct
import subprocess as sp
import sys
import tempfile

sys.dont_write_bytecode = True
here = Path(__file__).resolve().parents[1]
root = here.parents[1]
tree = root / 'source/xexrecomp_port/generated/game'
runtime = root / 'build/_deps/hulk_xex_sdk-src/runtime'
sys.path.insert(0, str(here))
from next import fix_pose, soldier, native_entries


def source(path):
    return Path(path).read_text(encoding='utf-8-sig')


def one(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Unexpected marker {old[:80]}')
    return text.replace(old, new)


def payload(path):
    pack = path.read_bytes()
    if hashlib.sha256(pack).hexdigest() != source(here / 'pcdata.sha256').strip():
        raise ValueError('USA data package changed')
    pos = 80 + (0x8219f920 - 0x82110000) // 4

    def word():
        nonlocal pos
        x, = struct.unpack_from('<I', pack, pos)
        pos += 4
        return x

    for imports in (True, False):
        for _ in range(word()):
            n = word()
            pos += n
            count = word() if imports else 1
            pos += count * 8
    data = {}
    for _ in range(word()):
        address, size = word(), word()
        if address in (0x82000400, 0x82e10000):
            data[address] = pack[pos:pos + size]
        pos += size
    const, events = data[0x82000400], data[0x82e10000]
    for offset, event, target in ((0x11540, b'StartEngagingRagdoll_z', 0x8249f8d0),
                                  (0x11554, b'FullyEngageRagdoll_z', 0x8249f9c0)):
        name, slot = struct.unpack_from('>II', events, offset - 4)
        assert const[name-0x82000400:].startswith(event + b'\0')
        assert struct.unpack_from('<I', pack, 80 + (slot-0x82110000)//4)[0] == target
    assert struct.unpack_from('<I', pack, 80 + (0x8217d6f0-0x82110000)//4)[0] == 0x8249fc58
    # Just the numeric constants and the ragdoll driver's method addresses.
    words = [1064, 1440, 1488, 1764, 4648, 6096, 9300, 14316, 0x51e74]
    words.extend(range(0x76f50, 0x76f78, 4))
    return b''.join(struct.pack('<I', x+0x82000000) + const[x-1024:x-1020] for x in words)


def routine(unit, address, name):
    start = unit.index('PPC_FUNC(__imp__sub_' + address + ')')
    start = unit.rindex('#define PPC_SPILL', 0, start)
    stop = unit.index('PPC_WEAK_FUNC(sub_' + address + ',', start)
    return one(unit[start:stop], '__imp__sub_' + address, name)


def fixtures(stock, changed):
    parts = []
    for i, pcs in ((22, ('8243A4D8',)), (25, ('8249F9C0', '8249FC58', '824A0DF8'))):
        for pc in pcs:
            parts += [routine(stock[i], pc, 'old_' + pc), routine(changed[i], pc, 'sub_' + pc)]

    # Real manager, controller, clip, blend, pickup and handoff code. Only
    # the containers, allocator, world callbacks and physics are simulated.
    common = {
        25: '8249F8D0',
        38: '825F2A18 825F2B70 825F0A48 825F2CE8',
        39: '825F3728 825F3860 825F38D0 825F3A48 825F4288 825F42D8 825F4360 '
            '825F4528 825F58E8 825F5FC8 825F62F8 825F6430 825F65D0 825F4B48 825F5CC8',
        40: '82621B30 82622418 82621FD0',
        45: '82686470',
        46: '826B0918 826B1838',
        47: '826C3D98 826C3A30',
        50: '82715E58 827160B0 827161B8',
        74: '829A1960',
    }
    for i, pcs in common.items():
        unit = source(tree / f'ppc_recomp.{i}.cpp')
        for pc in pcs.split():
            prefix = 'local_sub_' if pc in ('826B0918', '826B1838', '826C3D98', '82621FD0') else 'sub_'
            if pc == '825F6430':
                prefix = '__imp__sub_'
            parts.append(routine(unit, pc, prefix + pc))
    code = '\n'.join(parts)
    names = set(re.findall(r'\b(\w*sub_[A-F0-9]{8})\(ctx, base\)', code))
    return ''.join(f'PPC_FUNC({n});\n' for n in sorted(names)) + code


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument('--temp', type=Path, required=True)
    parser.add_argument('--candidate', type=Path)
    parser.add_argument('--pack', type=Path, default=here.parent / 'QA/Awards/Gamma-PC.gdat')
    args = parser.parse_args()
    if not ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), sp.IDLE_PRIORITY_CLASS):
        raise ctypes.WinError()
    raw = payload(args.pack)
    with tempfile.TemporaryDirectory(prefix='soldier-pose-', dir=args.temp) as folder:
        temp = Path(folder)
        env = dict(os.environ, TEMP=folder, TMP=folder)

        def put(name, text):
            path = temp / name
            path.write_text(text, encoding='utf-8')
            return path

        def execute(cmd):
            sp.run(cmd, check=True, input=raw, creationflags=sp.IDLE_PRIORITY_CLASS | sp.CREATE_NO_WINDOW,
                   cwd=folder, env=env, timeout=120)

        jobs = {}
        if args.candidate:
            for i in (21, 22, 25, 26, 39, 50):
                path = args.candidate / f'data_pc_unit_{i}.cpp'
                if path.exists():
                    jobs[f'ppc{i}'] = path
            assert all(f'ppc{i}' in jobs for i in (22, 25))
        stock = {i: source(jobs.get(f'ppc{i}', tree / f'ppc_recomp.{i}.cpp')) for i in (22, 25)}
        reverse = dict(jobs)
        fix_pose.adapt(here, root, jobs, source, put, one)
        changed = {i: source(jobs[f'ppc{i}']) for i in stock}
        code = one(source(here / 'next/fix_pose_test.cpp'), '// INCLUDE GUARDS',
                   source(here / 'next/fix_pose.inc'))
        cpp = put('compare.cpp', one(code, '// INCLUDE ROUTINES', fixtures(stock, changed)))
        compiler = Path(os.environ['ProgramFiles']) / 'LLVM/bin/clang++.exe'
        cc = [compiler, '-O2', '-march=x86-64-v2', '-fno-strict-aliasing', '-ffp-contract=off',
              '-fno-math-errno', '-D_CRT_SECURE_NO_WARNINGS', '-std=gnu++20',
              '-DHULK_XEX_STATIC_BUILTIN', '-I', runtime, '-I', tree]
        exe = temp / 'compare.exe'
        execute(cc + [cpp, '-o', exe, '-fuse-ld=lld', '-Xlinker', '/threads:1'])
        execute([exe])

        soldier.adapt(here, root, jobs, source, put, one)
        traced = {i: source(jobs[f'ppc{i}']) for i in stock}
        soldier.adapt(here, root, reverse, source, put, one)
        fix_pose.adapt(here, root, reverse, source, put, one)
        for i in stock:
            assert fix_pose.TRACE.sub('', traced[i]).count('gamma_pose::') == changed[i].count('gamma_pose::')
            assert source(reverse[f'ppc{i}']).count('gamma_pose::') == changed[i].count('gamma_pose::')
        header = '#include "ppc_recomp_shared.h"'
        native = source(here / 'next/native_entries.hpp').split('#pragma once\n', 1)[1]
        for label, units in (('normal', changed), ('trace', traced)):
            for i, unit in units.items():
                linked = native_entries.CALL.sub(r'gamma_entry::call(ctx,base,\1)', unit)
                assert 'ppc_call(' not in linked
                path = put(f'{label}_{i}.cpp', one(linked, header, header + '\n' + native))
                execute(cc + ['-w', '-fsyntax-only', path])
        print('PASS native dispatch syntax in units 22 and 25, with and without diagnostics')


if __name__ == '__main__':
    run()
