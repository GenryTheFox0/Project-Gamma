"""Verify that the optional trace leaves generated behavior unchanged.
No game process, player data, archives or saves are used.
"""
import argparse
import ctypes
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

sys.dont_write_bytecode = True
here = Path(__file__).resolve().parents[1]
root = here.parents[1]
tree = root / 'source/xexrecomp_port/generated/game'
runtime = root / 'build/_deps/hulk_xex_sdk-src/runtime'
sys.path.insert(0, str(here))
from next import soldier


def source(path):
    return Path(path).read_text(encoding='utf-8-sig')


def one(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Unexpected marker {old[:80]}')
    return text.replace(old, new)


def body(unit, address, name):
    start = unit.index('PPC_FUNC(__imp__sub_' + address + ')')
    start = unit.rindex('#define PPC_SPILL', 0, start)
    stop = unit.index(f'PPC_WEAK_FUNC(sub_{address},', start)
    return one(unit[start:stop], '__imp__sub_' + address, name + address)


def run():
    parser = argparse.ArgumentParser()
    parser.add_argument('--temp', type=Path)
    args = parser.parse_args()
    if not ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1), sp.IDLE_PRIORITY_CLASS):
        raise ctypes.WinError()
    with tempfile.TemporaryDirectory(prefix='gamma-soldier-', dir=args.temp) as folder:
        temp = Path(folder)
        env = dict(os.environ, TEMP=folder, TMP=folder)

        def execute(cmd):
            res = sp.run(cmd, creationflags=sp.IDLE_PRIORITY_CLASS | sp.CREATE_NO_WINDOW,
                         cwd=folder, env=env, stdout=sp.PIPE, stderr=sp.STDOUT, timeout=120)
            print(res.stdout.decode(errors='replace').replace('\r\n', '\n'), end='', flush=True)
            res.check_returncode()

        def put(name, text):
            path = temp / name
            path.write_text(text, encoding='utf-8')
            return path

        jobs = {}
        soldier.adapt(here, root, jobs, source, put, one)
        slices = [soldier.HEADER]
        for i, addresses in [(22, ['82430AC0']), (25, ['8249F8D0', '8249F9C0', '8249FC58'])]:
            before = source(tree / f'ppc_recomp.{i}.cpp')
            after = source(jobs[f'ppc{i}'])
            for pc in addresses:
                slices += [body(before, pc, 'before_'), body(after, pc, 'after_')]
        code = one(source(here / 'next/soldier_test.cpp'), '// INCLUDE ROUTINES', '\n'.join(slices))
        code = one(code, '// INCLUDE REPLAY', source(here / 'next/replay_soldier.inc'))
        cpp = put('soldier_test.cpp', code)
        compiler = Path(os.environ['ProgramFiles']) / 'LLVM/bin/clang++.exe'
        cc = [compiler, '-O2', '-march=x86-64-v2', '-fno-strict-aliasing', '-ffp-contract=off',
              '-fno-math-errno', '-D_CRT_SECURE_NO_WARNINGS', '-std=gnu++20',
              '-DHULK_XEX_STATIC_BUILTIN', '-I', runtime, '-I', tree]
        execute(cc + ['-w', '-fsyntax-only', *(jobs[f'ppc{i}'] for i in soldier.SITES)])
        exe = temp / 'check.exe'
        execute(cc + [cpp, jobs['+soldier_trace'], '-o', exe, '-fuse-ld=lld', '-Xlinker', '/threads:1'])
        for mute, sample, variant in (('0','0','0'), ('0','1','0'), ('1','0','0'),
                                      ('1','1','0'), ('1','1','1'), ('1','1','2')):
            env.update(GAMMA_QA_MUTE=mute, GAMMA_QA_SOLDIER=sample, GAMMA_QA_SOLDIER_VARIANT=variant)
            execute([exe, str(int(mute == sample == '1'))])


if __name__ == '__main__':
    run()
