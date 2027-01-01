"""Compile the five unmodified USA routines and the desktop implementation
as separate translation units using the actual game and host build flags.
This harness never starts the game. Use python -B next/data_pc_test.py.
"""
import argparse
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from next import data_pc
from source_edit import digest, one, source
from test_bench import (NATIVE, ROOT, TitleData, find_unit, low_priority, scratch, title_unit, unit_flags)

here = NATIVE


def reference():
    entries = {}
    for unit in (46, 47):
        for m in data_pc.FUNCTION.finditer(title_unit(unit)):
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
    low_priority()
    table = TitleData().read(0x82e30c68, 1024)
    guest, pc = unit_flags('ppc47'), unit_flags('+data_pc')
    with scratch('gamma-data-', args.temp) as temp:
        jobs = {}
        if args.candidate is not None:
            jobs['app/main'] = args.candidate / 'main.cpp'
            for i in range(128):
                if (args.candidate / f'pc_unit_{i}.cpp').is_file():
                    jobs[f'ppc{i}'] = find_unit(args.candidate, i, 'linked_unit', 'desktop_unit', 'pc_unit')
        data_pc.adapt(here, ROOT, jobs, source, temp.put, one, probe=args.candidate is not None)
        temp.run(guest + ['-fsyntax-only', jobs['ppc39']])
        temp.run(guest + ['-c', temp.put('original.cpp', reference()), '-o', temp / 'original.obj'])
        implementation = source(here / 'next/data_pc.cpp')
        # A second object forces the scalar path on a machine capable of FMA.
        scalar = one(implementation, 'const bool hasFma = checkFma();', 'const bool hasFma = false;')
        scalar = scalar.replace('namespace gamma_pc_data {', 'namespace gamma_pc_scalar {')
        app = temp.put('desktop.cpp', implementation)
        if args.candidate is not None and (args.candidate / 'data_pc.obj').exists():
            generated = args.candidate / 'data_pc.cpp'
            obj = args.candidate / 'data_pc.obj'
            checksum = digest(obj)
            manifest = json.loads(source(args.candidate / 'build.json'))
            if checksum != manifest['compiled']['+data_pc']:
                raise ValueError('Object does not match the candidate build manifest')
            if source(generated) != implementation:
                raise ValueError('Expected the current non-instrumented data module')
            print('Testing linked PC candidate object', checksum, flush=True)
            app = obj
        sources = [app, temp.put('scalar.cpp', scalar), here / 'next/data_pc_test.cpp']
        temp.run([temp.build('compare', pc, *sources, temp / 'original.obj')], input=table)


if __name__ == '__main__':
    run()
