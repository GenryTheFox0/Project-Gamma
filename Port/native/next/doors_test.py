"""CPU-only carry regression. Supply --temp pointing at a separate test directory.

The title's scheduler and keyframe routines run against local QA data. The
test integrates the resulting commands without starting a world or the game.
"""
import argparse
from pathlib import Path
import struct
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from next.doors import adapt
from source_edit import one, source
from test_bench import (BANK, GENERATED, NATIVE, ROOT, TitleData, low_priority, private_input, scratch, title_body,
                        title_unit, unit_flags)


def runtime_data():
    title = TitleData()
    return b''.join(struct.pack('<II', address, len(block)) + block
                    for address, block in ((a, title.block(a)) for a in (0x82000400, 0x82e10000)))


def vehicles():
    index = private_input(BANK / 'index.ind').read_bytes()
    table = struct.unpack_from('>53I', index, 4)
    start, = (table[i+1] for i in range(0, 52, 2)
              if index[table[i]:table[i+1]].split(b'\0')[0] == b'Havoks')
    count = abs(struct.unpack_from('>i', index, start)[0])
    archive = (BANK / 'HAVOKS.ARC').read_bytes()
    fixtures = bytearray()
    cars = doors = bound = 0
    for i in range(count):
        off, size, _ = struct.unpack_from('>III', index, start + 4 + 4*count + 12*i)
        blob = archive[off:off+size]
        if b'hkpLimitedHingeConstraintData' not in blob or not blob[6:].startswith(b'v_'):
            continue
        assert blob[6:].split(b'\0')[0].endswith(b'_damaged')
        # Decode the local, global and virtual fixups of the Havok 5.1
        # packfile. Use original COM, hinge pivots and angular limits.
        hk = blob[blob.index(b'Havok-5.1.0-r1') - 40:]
        cs, = struct.unpack_from('>I', hk, 84)
        start_data, local, glob, virt, end = struct.unpack_from('>5I', hk, 132)
        data = hk[start_data:]

        def links(begin, finish, width):
            for pos in range(begin, finish - width*4 + 1, width*4):
                row = struct.unpack_from(f'>{width}I', data, pos)
                if row[0] != 0xffffffff:
                    yield row[0], row[-1]

        names = {p: data[q:].split(b'\0')[0] for p, q in links(local, glob, 2)}
        refs = dict(links(glob, virt, 3))
        types = {p: hk[cs+q:].split(b'\0')[0] for p, q in links(virt, end, 3)}
        body, = (p for p, t in types.items() if t == b'hkpRigidBody' and names.get(p+112) == b'damaged')
        for p, kind in types.items():
            if kind != b'hkpConstraintInstance' or b'door' not in names.get(p+32, b'').lower():
                continue
            assert types[refs[p+12]] == b'hkpLimitedHingeConstraintData'
            hinge = refs[p+12]
            fixtures += data[body:body+512] + data[hinge:hinge+224]
            doors += 1
            bound += refs.get(p+24) == body
        cars += 1
    assert (cars, doors, bound) == (11, 37, 30)
    print(f'QA assets: {cars} vehicles, {doors} door hinges, {bound} door links serialized '
          'to chassis. Test constructs both runtime array layouts for all fixtures.', flush=True)
    return struct.pack('<I', doors) + fixtures


def region(unit, entry, start, stop, result, name):
    text = title_body(unit, entry)
    head = text[:text.index('\t// ')]
    body = text[text.index('\t// ' + start):text.index(stop)]
    tail = text[text.index('\n#undef PPC_SPILL'):]
    return one(head, '__imp__sub_' + entry, name) + body + result + '\n}' + tail


def routines(stock, modified):
    sdk = {i: title_unit(i) for i in (27, 29, 31, 33, 40)}
    code = ''.join(title_body(sdk[i], name, local) for i, name, local in (
        (27, '824CBDE8', False), (29, '824F7828', False),
        (29, '824FA988', False), (29, '824FA998', False), (31, '82532BB0', False),
        (33, '82737A20', True), (33, '8256BE88', False),
        (33, '8256C490', False), (40, '82738B58', True)))
    code += title_body(stock, '824CBFC8', True)
    code += region(sdk[40], '82611740', '82611848', 'loc_82611934:',
                   'loc_8261195C:\nloc_82611964:\nctx.r[28] = r28;', 'plan_steps')
    for unit, name in ((stock, 'original'), (modified, 'candidate')):
        code += region(unit, '821F15E0', '821F1D2C', 'loc_821F1D58:', '', name)
    return code


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument('--temp', type=Path, required=True)
    parser.add_argument('--candidate', type=Path)
    args = parser.parse_args()
    low_priority()
    payload = runtime_data() + vehicles()
    with scratch('carry-', args.temp) as work:
        jobs = {}
        if args.candidate:
            jobs['ppc2'] = args.candidate / 'data_pc_unit_2.cpp'
        stock = source(jobs.get('ppc2', GENERATED / 'ppc_recomp.2.cpp'))
        adapt(NATIVE, ROOT, jobs, source, work.put, one)
        assert set(jobs) == {'ppc2', '+doors'}
        modified = source(jobs['ppc2'])
        test = one(source(NATIVE / 'next/doors_test.cpp'), '// TITLE ROUTINES', routines(stock, modified))
        work.run(unit_flags('ppc2') + ['-fsyntax-only', jobs['ppc2']])
        exe = work.build('compare', unit_flags('+doors') + ['-ffp-contract=off'], jobs['+doors'],
                         work.put('test.cpp', test))
        work.run([exe], input=payload)


if __name__ == '__main__':
    run()
