"""Differential replay of generated D3D12 code and headless WARP tests.
Run from native with python -B next/residency_test.py --baseline <out> --work <private-directory> --syntax
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys

sys.dont_write_bytecode = True
from residency import adapt

HERE = Path(__file__).resolve().parent
NATIVE = HERE.parent
ROOT = NATIVE.parents[1]
SDK = ROOT / 'build/_deps/hulk_xex_sdk-src/runtime'


def source(path):
    return Path(path).read_text(encoding='utf-8-sig')


def one(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError(f'expected unique marker {old[:120]!r}')
    return text.replace(old, new)


def part(text, start, end):
    a = text.index(start)
    return text[a:text.index(end, a + len(start))]


def fragment(text, candidate):
    def extract(a, b):
        return part(text, a, b)
    body = source(HERE / 'residency_test.cpp')
    sections = {
        'LIMITS': extract('constexpr int kFrames', 'constexpr uint32_t kConstBytes'),
        'RING': extract('struct UploadChunk {', '// the vertex bytes: a whole ring chunk')
            .replace('ID3D12Device* dev,', 'TestDevice* dev,'),
        'DESCRIPTORS': extract(('void D3D12Backend::ReserveViews(' if candidate else
                                'uint32_t D3D12Backend::AllocViews('), 'D3D12_CPU_DESCRIPTOR_HANDLE D3D12Backend::ViewCpu('),
        'DRAWBATCH': extract('void D3D12Backend::DrawBatch(', 'void D3D12Backend::Draw('),
        'PREFLIGHT': extract('    if (OnRenderThread()) {\n        ReserveViews(kViewsPerDraw);',
                             '    RingRoom(kDrawUploads, 16);') if candidate else '',
        'TEXTURES': extract('struct StreamPage {', '// everything a pipeline depends'),
        'TEX_LOOKUP': extract('Texture* D3D12Backend::EnsureTexture(', '// after new bytes or a texture setting change'),
        'TEX_BYTES': extract('void D3D12Backend::CheckBytes(', '// EnsureTexture once per fetch'),
        'PLACEMENT': extract('ComPtr<ID3D12Resource> D3D12Backend::PlaceTexture(',
                             'void D3D12Backend::RetireSurfaces(' if candidate
                             else 'void D3D12Backend::RetireTextures('),
        'ENSURETARGET': extract('uint64_t TargetMapKey(', '// want samples, fewer'),
        'RESOLVES': extract('bool Fits(const Resolved&', '// D3DX copies through guest memory'),
        'FINDRESOLVED': extract('bool FlatFetch(', 'void ReadFetch('),
        'RETIRE': extract('void D3D12Backend::RetireSurfaces(', '// Read only on the owner') if candidate else '',
        'READBACK': extract('void D3D12Backend::LatchCpuRead(', '// a host copy at scale'),
        'RETIRE_TEXTURES': extract('void D3D12Backend::RetireTextures(){', 'Texture* D3D12Backend::EnsureTexture('),
        'LAND': extract('void D3D12Backend::LandCpuReads(', 'void D3D12Backend::CopyResolve('),
        'BARRIERS': extract('void D3D12Backend::Transition(', '// Targets'),
        'KEPT': extract('constexpr size_t kKeptUploads', '// nothing wrote the kept stream')
                + extract('size_t KeptSlot(', 'struct Query {'),
        'RING_ROOM': extract('uint64_t D3D12Backend::RingRoom(', 'Alloc D3D12Backend::UploadTexels('),
        'RECYCLE_LANES': extract('void D3D12Backend::RecycleLanes()', '// a batch draw\'s targets'),
        'UPLOAD_STREAMS': extract('D3D12_GPU_VIRTUAL_ADDRESS D3D12Backend::UploadStreams(', '// float constants come big endian'),
        'STREAM_DECLARATION': extract('    D3D12_GPU_VIRTUAL_ADDRESS UploadStreams(', '\n'),
        'STREAM_CALL': (extract('    // Keep streams referenced by one draw', '    D3D12_VIEWPORT vp{0, 0, std::ceil(bound.w')
                        if '    // Keep streams referenced by one draw' in text else
                        extract('    BindConstants(s, UploadStreams(a', '    D3D12_VIEWPORT vp{0, 0, std::ceil(bound.w')),
    }
    for key, block in sections.items():
        body = one(body, '// @@' + key + '@@', block)
    ns = 'fixed' if candidate else 'prior'
    return ('\n#define FIXED ' + str(int(candidate)) + '\nnamespace ' + ns + ' {\n'
            + body + '\n}\n#undef FIXED\n')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--baseline', required=True, type=Path)
    parser.add_argument('--work', required=True, type=Path)
    parser.add_argument('--syntax', action='store_true')
    parser.add_argument('--input', default='next_display.cpp', choices=['next_display.cpp','skyline_display.cpp'])
    args = parser.parse_args()
    base, work = args.baseline.resolve(), args.work.resolve()
    if base == work or base in work.parents or work in base.parents or any((work / p).exists()
        for p in ['GAMMA.exe', 'HULK.SAV', 'Gamma', 'Gamma.version']):
        raise ValueError('Use a separate test directory')
    work.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TEMP=str(work), TMP=str(work))

    def put(name, data):
        path = work / name
        path.write_bytes(data.encode('utf-8'))
        return path

    def execute(command):
        p = sp.run(command, cwd=work, env=env, capture_output=True, timeout=160,
                   creationflags=sp.IDLE_PRIORITY_CLASS | sp.CREATE_NO_WINDOW)
        out = p.stdout.decode(errors='replace')
        if out:
            print(out, flush=True)
        if p.stderr:
            print(p.stderr.decode(errors='replace')[:5000], flush=True)
        if p.returncode:
            raise RuntimeError('Test command failed with ' + str(p.returncode))
        return out

    jobs = {'gpu/d3d12': base / args.input}
    before = source(jobs['gpu/d3d12'])
    adapt(NATIVE, jobs, source, put, one)
    after = source(jobs['gpu/d3d12'])
    plan = json.loads(sp.check_output(['ninja', '-C', ROOT / 'build', '-t', 'compdb', '-x'], env=env,
                                     creationflags=sp.IDLE_PRIORITY_CLASS | sp.CREATE_NO_WINDOW))
    [entry] = [p for p in plan if 'HulkXexNative.dir/' in p['output'] and p['output'].endswith('/gpu/d3d12.cpp.obj')]
    cc = entry['command'].split(' -MD -MT ')[0].split() + ['-DNOMINMAX']
    for path in (NATIVE / 'base', NATIVE, NATIVE / 'ui', NATIVE / 'base/ui', NATIVE / 'base/mods', SDK / 'gpu'):
        cc.extend(['-I', path])
    if args.syntax:
        execute(cc + ['-fsyntax-only', jobs['gpu/d3d12']])
        print('PASS syntax of full overlaid renderer', flush=True)
    code = source(HERE / 'residency_warp.inc')
    code = one(code, '// @@FORMATS@@', source(HERE / 'formats_data.inc'))
    code = one(code, '// @@SHARED@@', part(before, 'D3D12_RESOURCE_DESC BufferDesc(', '// D3D12 compare functions')
               + part(source(SDK / 'gpu/compiler.cpp'), 'uint64_t Hash64(', 'HlslKey KeyHlsl(')
               + part(before, 'uint64_t ResolvedKey(uint32_t base,', '// XEX_PERF:'))
    code = one(code, '// @@BOTH@@', fragment(before, False) + fragment(after, True))
    test = put('residency_compare.cpp', code)
    exe = work / 'residency_compare.exe'
    execute(cc + ['-UNDEBUG', '-O2', test, SDK / 'gpu/xenos_format.cpp', '-fuse-ld=lld', '-Xlinker', '/threads:1',
                  '-ld3d12', '-ldxgi', '-ldxguid', '-o', exe])
    result = execute([exe])
    if 'PASS residency' not in result:
        raise RuntimeError('missing final test marker')
    inputs = [base / args.input, jobs['gpu/d3d12'], test, exe, *sorted(HERE.glob('residency*.*'))]
    put('residency_comparison.json', json.dumps({'results':result.splitlines(), 'syntax':args.syntax,
        'sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs}}, indent=2))


if __name__ == '__main__':
    main()
