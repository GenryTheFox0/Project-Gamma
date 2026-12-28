"""CPU-only carry regression. Supply --temp pointing at a separate test directory.

The title's scheduler and keyframe routines run against local QA data. The
test integrates the resulting commands without starting a world or the game.
"""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess as sp
import sys
import tempfile

sys.dont_write_bytecode = True
from doors import adapt

here = Path(__file__).resolve().parents[1]
root = here.parents[1]
tree = root / 'source/xexrecomp_port/generated/game'


def source(path):
    return Path(path).read_text(encoding='utf-8-sig')


def one(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Unexpected integration marker {old[:64]}')
    return text.replace(old, new)


def runtime_data():
    pack = (here.parent / 'QA/Awards/Gamma-PC.gdat').read_bytes()
    if hashlib.sha256(pack).hexdigest() != source(here / 'pcdata.sha256').strip():
        raise ValueError('USA data package changed')
    pos = 80 + (0x8219F920 - 0x82110000) // 4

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
            pos += 8 * count
    result = bytearray()
    for _ in range(word()):
        address, size = word(), word()
        if address in (0x82000400, 0x82e10000):
            result += struct.pack('<II', address, size) + pack[pos:pos + size]
        pos += size
    return result


def vehicles():
    bank = here.parent / 'QA/StaticCity/assets/data/xenon'
    index = (bank / 'index.ind').read_bytes()
    table = struct.unpack_from('>53I', index, 4)
    start, = (table[i+1] for i in range(0, 52, 2)
              if index[table[i]:table[i+1]].split(b'\0')[0] == b'Havoks')
    count = abs(struct.unpack_from('>i', index, start)[0])
    archive = (bank / 'HAVOKS.ARC').read_bytes()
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


def function(unit, name, local=False):
    signature = (f'static void local_sub_{name}(PPCContext& __restrict ctx, uint8_t* base) {{'
                 if local else f'PPC_FUNC(__imp__sub_{name}) {{')
    a = unit.index(signature)
    b = unit.index('\n}', a) + 2
    while unit.startswith('\n#undef ', b):
        b = unit.index('\n', b + 1)
    return unit[unit.rindex('#define PPC_SPILL', 0, a):b] + '\n'


def region(unit, entry, start, stop, result, name):
    text = function(unit, entry)
    head = text[:text.index('\t// ')]
    body = text[text.index('\t// ' + start):text.index(stop)]
    tail = text[text.index('\n#undef PPC_SPILL'):]
    return one(head, '__imp__sub_' + entry, name) + body + result + '\n}' + tail


def routines(stock, modified):
    sdk = {i: source(tree / f'ppc_recomp.{i}.cpp') for i in (27, 29, 31, 33, 40)}
    code = ''.join(function(sdk[i], name, local) for i, name, local in (
        (27, '824CBDE8', False), (29, '824F7828', False),
        (29, '824FA988', False), (29, '824FA998', False), (31, '82532BB0', False),
        (33, '82737A20', True), (33, '8256BE88', False),
        (33, '8256C490', False), (40, '82738B58', True)))
    code += function(stock, '824CBFC8', True)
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
    if not ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), sp.IDLE_PRIORITY_CLASS):
        raise ctypes.WinError()
    build = root / 'build'
    plan = json.loads(sp.check_output(['ninja', '-C', build, '-t', 'compdb', '-x']))

    def compiler(suffix):
        job, = (j for j in plan if 'HulkXexNative.dir/' in j['output'] and j['output'].endswith(suffix))
        return job['command'].split(' -MD -MT ')[0].split()

    payload = runtime_data() + vehicles()
    with tempfile.TemporaryDirectory(prefix='carry-', dir=args.temp) as folder:
        work = Path(folder)
        env = dict(os.environ, TMP=folder, TEMP=folder)
        env.pop('GAMMA_QA_DOORS', None)

        def put(name, text):
            path = work / name
            path.write_text(text, encoding='utf-8')
            return path

        def invoke(cmd, input=None):
            sp.run(cmd, check=True, input=input, cwd=work, env=env, timeout=180,
                   creationflags=sp.CREATE_NO_WINDOW | sp.IDLE_PRIORITY_CLASS)

        jobs = {}
        if args.candidate:
            jobs['ppc2'] = args.candidate / 'data_pc_unit_2.cpp'
        stock = source(jobs.get('ppc2', tree / 'ppc_recomp.2.cpp'))
        adapt(here, root, jobs, source, put, one)
        assert set(jobs) == {'ppc2', '+doors'}
        modified = source(jobs['ppc2'])
        test = one(source(here / 'next/doors_test.cpp'), '// TITLE ROUTINES', routines(stock, modified))
        invoke(compiler('/generated/game/ppc_recomp.2.cpp.obj') + ['-fsyntax-only', jobs['ppc2']])
        exe = work / 'compare.exe'
        invoke(compiler('/runtime/cpu/dispatch.cpp.obj') + ['-UNDEBUG', '-ffp-contract=off',
               jobs['+doors'], put('test.cpp', test), '-fuse-ld=lld', '-Xlinker', '/threads:1', '-o', exe])
        invoke([exe], payload)


if __name__ == '__main__':
    run()
