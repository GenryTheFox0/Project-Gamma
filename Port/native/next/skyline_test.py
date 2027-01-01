"""Verify the skyline overlay and its actual D3D12 shaders outside the game.

python -B next/skyline_test.py --baseline <candidate out> --work <private folder>
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from next import skyline
from source_edit import one, source
from test_bench import NATIVE, ROOT, adapter_flags, overlay_arguments, private_work


def main():
    args = overlay_arguments(__doc__).parse_args()
    out, work = private_work(args.baseline, args.work)
    jobs = {'gpu/d3d12': out/'next_display.cpp'}
    skyline.adapt(NATIVE, ROOT, jobs, source, work.put, one)
    overlay = jobs['gpu/d3d12']
    unit = source(overlay)
    code = unit.split('const char* kResolveHlsl = R"(', 1)[1].split(')";', 1)[0]
    hlsl = work.put('skyline.hlsl', code)
    for mode, ms, filtered in [('skyline', 0, 0), ('stock', 0, 0), ('filter', 0, 1), ('msaa', 1, 0)]:
        flags = [f'-DMS={ms}', f'-DFILTER={filtered}']
        if mode == 'skyline':
            flags.append('-DGAMMA_SKYLINE=1')
        for stage in ('vs', 'ps'):
            work.run(['dxc', '-T', stage+'_6_0', '-E', stage, *flags, '-Fo', mode+'_'+stage+'.dxil', hlsl])
        print('PASS DXC', mode, flush=True)

    work.check_syntax('gpu/d3d12', overlay)
    funcs = []
    for intro in ('uint32_t Bits(', 'uint32_t SurfacePitch(', 'uint32_t SurfaceSamples(',
                  'uint32_t ColorInfo(', 'static bool GammaParticlePass(', 'static bool GammaSkylineResolve('):
        tail = unit[unit.index(intro):]
        block = tail.split('\n}', 1)[0] + '\n}' if intro.startswith('static ') else tail.split('\n', 1)[0]
        funcs.append(block)
    test = one(source(NATIVE/'next/skyline_test.cpp'), '// STATE_FUNCTIONS', '\n'.join(funcs))
    exe = work.build('skyline_test', adapter_flags('gpu/d3d12'), work.put('skyline_test.cpp', test), '-ld3d12', '-ldxgi')
    work.run([exe], env={'GAMMA_COMPARE_SPLIT_FX': '1'})
    work.run([exe])


if __name__ == '__main__':
    main()
