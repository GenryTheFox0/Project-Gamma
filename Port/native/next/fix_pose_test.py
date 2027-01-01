"""CPU-only soldier regression. No game, profile, controller or save access."""
from pathlib import Path
import re
import struct

from next import fix_pose, soldier, native_entries
from source_edit import one, source
from test_bench import (candidate_arguments, GENERATED, GUEST_FLAGS, NATIVE, ROOT, RUNTIME, TITLE_PACK, TitleData, compiler, include,
                        low_priority, refused, scratch, title_function as routine, title_unit)

here = NATIVE


# Callbacks into the world and its physics, which only have to be counted.
WORLD = '''sub_825BA968 sub_825BAA90 sub_826FBD70 sub_826B39B8 sub_82621A40 sub_825B80A0 sub_82622278'''
# The tested routines must not reach these.
UNREACHED = '''sub_825B8550 sub_825F43A8 sub_829A29F8 local_sub_829A2C30 __imp__sub_82608390 sub_825F0DB0
    sub_825F2538 __imp__sub_825EFE08 sub_825F1FF8 sub_825F2B40 sub_826B2720 __imp__sub_82737FD0
    sub_825CBFD0 __imp__sub_825AF650 local_sub_825AE888 local_sub_825AE918 sub_825AE8D8 sub_825AED10
    sub_825B3E20 sub_825B7318 __imp__sub_825F0418 __imp__sub_825F23B8 local_sub_825EFE08 sub_825EFC40
    sub_825EFCB8 sub_826C3910 local_sub_825EF340 sub_826BE640 sub_826BE6D0 sub_826BE770 sub_829F4F5C
    sub_825F64D8'''


def payload(path):
    title = TitleData(path)
    const, events = title.block(0x82000400), title.block(0x82e10000)
    for offset, event, target in ((0x11540, b'StartEngagingRagdoll_z', 0x8249f8d0),
                                  (0x11554, b'FullyEngageRagdoll_z', 0x8249f9c0)):
        name, slot = struct.unpack_from('>II', events, offset - 4)
        assert const[name-0x82000400:].startswith(event + b'\0')
        assert title.target(slot) == target
    assert title.target(0x8217d6f0) == 0x8249fc58
    # Just the numeric constants and the ragdoll driver's method addresses.
    words = [1064, 1440, 1488, 1764, 4648, 6096, 9300, 14316, 0x51e74]
    words.extend(range(0x76f50, 0x76f78, 4))
    return b''.join(struct.pack('<I', x+0x82000000) + const[x-1024:x-1020] for x in words)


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
        unit = title_unit(i)
        for pc in pcs.split():
            prefix = 'local_sub_' if pc in ('826B0918', '826B1838', '826C3D98', '82621FD0') else 'sub_'
            if pc == '825F6430':
                prefix = '__imp__sub_'
            parts.append(routine(unit, pc, prefix + pc))
    code = '\n'.join(parts)
    names = set(re.findall(r'\b(\w*sub_[A-F0-9]{8})\(ctx, base\)', code))
    return ''.join(f'PPC_FUNC({n});\n' for n in sorted(names)) + code


def run():
    parser = candidate_arguments(__doc__)
    parser.add_argument('--pack', type=Path, default=TITLE_PACK)
    args = parser.parse_args()
    low_priority()
    raw = payload(args.pack)
    with scratch('soldier-pose-', args.temp) as temp:
        jobs = {}
        if args.candidate:
            for i in (21, 22, 25, 26, 39, 50):
                path = args.candidate / f'data_pc_unit_{i}.cpp'
                if path.exists():
                    jobs[f'ppc{i}'] = path
            assert all(f'ppc{i}' in jobs for i in (22, 25))
        stock = {i: source(jobs.get(f'ppc{i}', GENERATED / f'ppc_recomp.{i}.cpp')) for i in (22, 25)}
        reverse = dict(jobs)
        fix_pose.adapt(here, ROOT, jobs, source, temp.put, one)
        changed = {i: source(jobs[f'ppc{i}']) for i in stock}
        code = one(source(here / 'next/fix_pose_test.cpp'), '// INCLUDE GUARDS',
                   source(here / 'next/fix_pose.inc'))
        code = one(code, '// WORLD CALLBACKS', refused(*UNREACHED.split()) + ''.join(
            f'PPC_FUNC({name}) {{ ++callbacks; }}\n' for name in WORLD.split()))
        cpp = temp.put('compare.cpp', one(code, '// INCLUDE ROUTINES', fixtures(stock, changed)))
        cc = [compiler(), *GUEST_FLAGS, *include(RUNTIME, GENERATED)]
        temp.run([temp.build('compare', cc, cpp)], input=raw)

        soldier.adapt(here, ROOT, jobs, source, temp.put, one)
        traced = {i: source(jobs[f'ppc{i}']) for i in stock}
        soldier.adapt(here, ROOT, reverse, source, temp.put, one)
        fix_pose.adapt(here, ROOT, reverse, source, temp.put, one)
        for i in stock:
            assert fix_pose.TRACE.sub('', traced[i]).count('gamma_pose::') == changed[i].count('gamma_pose::')
            assert source(reverse[f'ppc{i}']).count('gamma_pose::') == changed[i].count('gamma_pose::')
        header = '#include "ppc_recomp_shared.h"'
        native = source(here / 'next/native_entries.hpp').split('#pragma once\n', 1)[1]
        for label, units in (('normal', changed), ('trace', traced)):
            for i, unit in units.items():
                linked = native_entries.CALL.sub(r'gamma_entry::call(ctx,base,\1)', unit)
                assert 'ppc_call(' not in linked
                path = temp.put(f'{label}_{i}.cpp', one(linked, header, header + '\n' + native))
                temp.run(cc + ['-w', '-fsyntax-only', path])
        print('PASS native dispatch syntax in units 22 and 25, with and without diagnostics')


if __name__ == '__main__':
    run()
