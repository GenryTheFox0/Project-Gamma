"""Compile the five unmodified USA routines and the desktop implementation
as separate translation units using the actual game and host build flags.
This harness never starts the game. Use python -B next/data_pc_test.py.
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
here = Path(__file__).resolve().parents[1]
root = here.parents[1]
build = root / 'build'
tree = root / 'source/xexrecomp_port/generated/game'
sys.path.insert(0, str(here))
from next import data_pc


def source(path):
    return Path(path).read_text(encoding='utf-8-sig')


def one(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Unexpected marker {old[:80]}')
    return text.replace(old, new)


def table():
    # Use the same verified data that the game consumes. Keep the table in
    # the private test process and never write an extracted copy to disk.
    pack = (here.parent / 'QA/Awards/Gamma-PC.gdat').read_bytes()
    if hashlib.sha256(pack).hexdigest() != source(here / 'pcdata.sha256').strip():
        raise ValueError('Data package changed')
    offset = 80 + (0x8219F920 - 0x82110000) // 4

    def read():
        nonlocal offset
        value = struct.unpack_from('<I', pack, offset)[0]
        offset += 4
        return value

    for kind in ('imports', 'resources'):
        for _ in range(read()):
            size = read()
            offset += size
            count = read() if kind == 'imports' else 1
            offset += count * 8
    address = 0x82e30c68
    for _ in range(read()):
        va, size = read(), read()
        if va <= address and address + 1024 <= va + size:
            i = offset + address - va
            return pack[i:i+1024]
        offset += size
    raise ValueError('Resource table missing from title data')


def reference():
    entries = {}
    for unit in (46, 47):
        for m in data_pc.FUNCTION.finditer(source(tree / f'ppc_recomp.{unit}.cpp')):
            if m['entry']:
                name = data_pc.ROUTINES[m['entry']][0]
                entries[name] = 'PPC_FUNC(original_' + name + ') {' + m['body'] + '\n}'
    assert len(entries) == len(data_pc.ROUTINES)
    return '#include "cpu/ppc_ops.h"\n' + '\n'.join(entries.values())


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument('--temp', type=Path)
    parser.add_argument('--candidate', type=Path)
    args = parser.parse_args()
    if not ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), sp.IDLE_PRIORITY_CLASS):
        raise ctypes.WinError()
    plan = json.loads(sp.check_output(['ninja', '-C', build, '-t', 'compdb', '-x']))

    def command(suffix):
        item, = (job for job in plan if job['output'].endswith(suffix)
                 and 'HulkXexNative.dir/' in job['output'])
        return item['command'].split(' -MD -MT ')[0].split()

    guest = command('/generated/game/ppc_recomp.47.cpp.obj')
    pc = command('/runtime/cpu/dispatch.cpp.obj')
    with tempfile.TemporaryDirectory(prefix='gamma-data-', dir=args.temp) as folder:
        temp = Path(folder)
        env = dict(os.environ, TEMP=folder, TMP=folder)
        env.pop('GAMMA_QA_MUTE', None)

        def execute(cmd, data=None):
            res = sp.run(cmd, input=data, creationflags=sp.IDLE_PRIORITY_CLASS | sp.CREATE_NO_WINDOW,
                         cwd=build, env=env, stdout=sp.PIPE, stderr=sp.STDOUT, timeout=120)
            print(res.stdout.decode(errors='replace').replace('\r\n', '\n'), end='', flush=True)
            res.check_returncode()

        def put(name, text):
            path = temp / name
            path.write_text(text, encoding='utf-8')
            return path

        jobs = {}
        if args.candidate is not None:
            jobs['app/main'] = args.candidate / 'main.cpp'
            for i in range(128):
                for prefix in ('linked_unit_', 'desktop_unit_', 'pc_unit_'):
                    path = args.candidate / f'{prefix}{i}.cpp'
                    if path.is_file():
                        jobs[f'ppc{i}'] = path
                        break
        data_pc.adapt(here, root, jobs, source, put, one, probe=args.candidate is not None)
        execute(guest + ['-fsyntax-only', jobs['ppc39']])
        execute(guest + ['-c', put('original.cpp', reference()), '-o', temp / 'original.obj'])
        implementation = source(here / 'next/data_pc.cpp')
        # A second object forces the scalar path on a machine capable of FMA.
        scalar = one(implementation, 'const bool hasFma = checkFma();', 'const bool hasFma = false;')
        scalar = scalar.replace('namespace gamma_pc_data {', 'namespace gamma_pc_scalar {')
        app = put('desktop.cpp', implementation)
        if args.candidate is not None and (args.candidate / 'data_pc.obj').exists():
            generated = args.candidate / 'data_pc.cpp'
            obj = args.candidate / 'data_pc.obj'
            digest = hashlib.sha256(obj.read_bytes()).hexdigest()
            manifest = json.loads(source(args.candidate / 'build.json'))
            if digest != manifest['compiled']['+data_pc']:
                raise ValueError('Object does not match the candidate build manifest')
            if source(generated) != implementation:
                raise ValueError('Expected the current non-instrumented data module')
            print('Testing linked PC candidate object', digest, flush=True)
            app = obj
        sources = [app, put('scalar.cpp', scalar), here / 'next/data_pc_test.cpp']
        exe = temp / 'compare.exe'
        execute(pc + ['-UNDEBUG', *sources, temp / 'original.obj', '-o', exe, '-fuse-ld=lld',
                      '-Xlinker', '/threads:1'])
        execute([exe], table())


if __name__ == '__main__':
    run()
