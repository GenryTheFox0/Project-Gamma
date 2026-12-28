"""Verify the skyline overlay and its actual D3D12 shaders outside the game.

python -B next/skyline_test.py --baseline <candidate out> --work <private folder>
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

here = Path(__file__).resolve().parents[1]
root = here.parents[1]
sys.path.insert(0, str(here))
from next import skyline


def source(path):
    return path.read_text(encoding='utf-8-sig')


def one(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Unexpected marker {old}')
    return text.replace(old, new)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', required=True, type=Path)
    parser.add_argument('--work', required=True, type=Path)
    args = parser.parse_args()
    out, work = args.baseline.resolve(), args.work.resolve()
    if out == work or out in work.parents or (work/'GammaBeta4.exe').exists():
        raise ValueError('Use a private working directory')
    work.mkdir(parents=True, exist_ok=True)

    def put(name, data):
        path = work/name
        path.write_bytes(data.encode('utf-8'))
        return path

    def run(*cmd, split=False):
        env = dict(os.environ, TEMP=str(work), TMP=str(work))
        env.pop('GAMMA_COMPARE_SPLIT_FX', None)
        if split:
            env['GAMMA_COMPARE_SPLIT_FX'] = '1'
        p = subprocess.run(cmd, capture_output=True, env=env, cwd=work, timeout=90,
                           creationflags=subprocess.CREATE_NO_WINDOW | subprocess.IDLE_PRIORITY_CLASS)
        for data in (p.stdout, p.stderr):
            if data:
                print(data.decode(errors='replace'), end='', flush=True)
        p.check_returncode()

    jobs = {'gpu/d3d12': out/'next_display.cpp'}
    skyline.adapt(here, root, jobs, source, put, one)
    overlay = jobs['gpu/d3d12']
    unit = source(overlay)
    code = unit.split('const char* kResolveHlsl = R"(', 1)[1].split(')";', 1)[0]
    hlsl = put('skyline.hlsl', code)
    for mode, ms, filtered in [('skyline', 0, 0), ('stock', 0, 0), ('filter', 0, 1), ('msaa', 1, 0)]:
        flags = [f'-DMS={ms}', f'-DFILTER={filtered}']
        if mode == 'skyline':
            flags.append('-DGAMMA_SKYLINE=1')
        for stage in ('vs', 'ps'):
            run('dxc', '-T', stage+'_6_0', '-E', stage, *flags, '-Fo', mode+'_'+stage+'.dxil', hlsl)
        print('PASS DXC', mode, flush=True)

    plan = json.loads(subprocess.check_output(['ninja', '-C', root/'build', '-t', 'compdb', '-x']))
    [entry] = [e for e in plan if 'HulkXexNative.dir/' in e['output']
               and e['output'].endswith('/gpu/d3d12.cpp.obj')]
    cc = entry['command'].split(' -MD -MT ')[0].split() + ['-DNOMINMAX']
    for path in (here/'base', here, here/'ui', here/'base/ui', here/'base/mods',
                 root/'build/_deps/hulk_xex_sdk-src/runtime/gpu'):
        cc += ['-I', path]
    run(*cc, '-fsyntax-only', overlay)
    print('PASS D3D12 overlay syntax', flush=True)
    funcs = []
    for intro in ('uint32_t Bits(', 'uint32_t SurfacePitch(', 'uint32_t SurfaceSamples(',
                  'uint32_t ColorInfo(', 'static bool GammaParticlePass(', 'static bool GammaSkylineResolve('):
        tail = unit[unit.index(intro):]
        block = tail.split('\n}', 1)[0] + '\n}' if intro.startswith('static ') else tail.split('\n', 1)[0]
        funcs.append(block)
    test = one(source(here/'next/skyline_test.cpp'), '// STATE_FUNCTIONS', '\n'.join(funcs))
    exe = work/'skyline_test.exe'
    run(*cc, '-UNDEBUG', put('skyline_test.cpp', test), '-fuse-ld=lld', '-Xlinker', '/threads:1',
        '-ld3d12', '-ldxgi', '-o', exe)
    run(exe, split=True)
    run(exe)


if __name__ == '__main__':
    main()
