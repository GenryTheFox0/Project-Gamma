"""Differential replay of generated D3D12 code and headless WARP tests.
Run from native with python -B next/residency_test.py --baseline <out> --work <private-directory> --syntax
"""
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from next.residency import adapt
from source_edit import digest, one, part, source
from test_bench import NATIVE, RUNTIME as SDK, adapter_flags, overlay_arguments, private_work

HERE = NATIVE / 'next'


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
    parser = overlay_arguments(__doc__)
    parser.add_argument('--input', default='next_display.cpp', choices=['next_display.cpp','skyline_display.cpp'])
    args = parser.parse_args()
    base, work = private_work(args.baseline, args.work)
    jobs = {'gpu/d3d12': base / args.input}
    before = source(jobs['gpu/d3d12'])
    adapt(NATIVE, jobs, source, work.put, one)
    after = source(jobs['gpu/d3d12'])
    if args.syntax:
        work.check_syntax('gpu/d3d12', jobs['gpu/d3d12'])
    code = source(HERE / 'residency_warp.inc')
    code = one(code, '// @@FORMATS@@', source(HERE / 'formats_data.inc'))
    code = one(code, '// @@SHARED@@', part(before, 'D3D12_RESOURCE_DESC BufferDesc(', '// D3D12 compare functions')
               + part(source(SDK / 'gpu/compiler.cpp'), 'uint64_t Hash64(', 'HlslKey KeyHlsl(')
               + part(before, 'uint64_t ResolvedKey(uint32_t base,', '// XEX_PERF:'))
    code = one(code, '// @@BOTH@@', fragment(before, False) + fragment(after, True))
    test = work.put('residency_compare.cpp', code)
    exe = work.build('residency_compare', adapter_flags('gpu/d3d12') + ['-O2'], test, SDK / 'gpu/xenos_format.cpp',
                     '-ld3d12', '-ldxgi', '-ldxguid')
    result = work.run([exe])
    if 'PASS residency' not in result:
        raise RuntimeError('missing final test marker')
    inputs = [base / args.input, jobs['gpu/d3d12'], test, exe, *sorted(HERE.glob('residency*.*'))]
    work.put('residency_comparison.json', json.dumps({'results':result.splitlines(), 'syntax':args.syntax,
        'sha256':{p.name:digest(p) for p in inputs}}, indent=2))


if __name__ == '__main__':
    main()
