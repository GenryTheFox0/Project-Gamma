"""Verify that the optional trace leaves generated behavior unchanged.
No game process, player data, archives or saves are used.
"""
import argparse
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from next import soldier
from source_edit import one, source
from test_bench import (GENERATED, GUEST_FLAGS, NATIVE, ROOT, RUNTIME, compiler, include, low_priority, scratch,
                        title_function, title_unit)


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument('--temp', type=Path)
    args = parser.parse_args()
    low_priority()
    with scratch('gamma-soldier-', args.temp) as temp:
        jobs = {}
        soldier.adapt(NATIVE, ROOT, jobs, source, temp.put, one)
        slices = [soldier.HEADER]
        for i, addresses in [(22, ['82430AC0']), (25, ['8249F8D0', '8249F9C0', '8249FC58'])]:
            before = title_unit(i)
            after = source(jobs[f'ppc{i}'])
            for pc in addresses:
                slices += [title_function(before, pc, 'before_' + pc), title_function(after, pc, 'after_' + pc)]
        code = one(source(NATIVE / 'next/soldier_test.cpp'), '// INCLUDE ROUTINES', '\n'.join(slices))
        code = one(code, '// INCLUDE REPLAY', source(NATIVE / 'next/replay_soldier.inc'))
        cc = [compiler(), *GUEST_FLAGS, *include(RUNTIME, GENERATED)]
        temp.run(cc + ['-w', '-fsyntax-only', *(jobs[f'ppc{i}'] for i in soldier.SITES)])
        exe = temp.build('check', cc, temp.put('soldier_test.cpp', code), jobs['+soldier_trace'])
        for mute, sample, variant in (('0','0','0'), ('0','1','0'), ('1','0','0'),
                                      ('1','1','0'), ('1','1','1'), ('1','1','2')):
            temp.run([exe, str(int(mute == sample == '1'))], env=dict(
                GAMMA_QA_MUTE=mute, GAMMA_QA_SOLDIER=sample, GAMMA_QA_SOLDIER_VARIANT=variant))


if __name__ == '__main__':
    run()
