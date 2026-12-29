"""Resolve the distant city drawn on the shared, double-size D3D12 target."""


def adapt(here, root, jobs, source, put, one):
    unit = source(jobs['gpu/d3d12'])
    # gamma_fx maps a 640 x 360 4x surface onto the 1280 x 720 single-sample
    # surface. Only the distant layer resolves *from* that alias. The particle
    # pass goes back to a normal full-size source before resolving.
    for anchor in ('if (i==0 && GammaParticlePass(s))',
                   'if(native_fx)b.scale*=2.0f;',
                   'return EnsureTarget(Surface{1024,0,1,GammaParticlePitch(s)},false,GammaParticlePitch(s),GammaParticleHeight(s));'):
        if unit.count(anchor) != 1:
            raise RuntimeError('Unexpected D3D12 alias mapping: ' + anchor)
    resolve = 'void D3D12Backend::Resolve(const State& s, const ResolveArgs& r) {'
    unit = one(unit, resolve, source(here/'next/skyline_resolve.inc') + '\n' + resolve)
    site = '        if (dst.res) CopyResolve(*src, dst, r);'
    unit = one(unit, site, '''        if (dst.res) {
            const bool skyline = GammaSkylineResolve(s, *src, r);
            CopyResolve(*src, dst, r, skyline);
        }''')
    params = 'CopyResolve(Target& src, Resolved& dst, const ResolveArgs& r)'
    for suffix in (';', ' {'):
        unit = one(unit, params + suffix, params[:-1] + ', bool skyline)' + suffix)
    unit = one(unit, 'EnsureResolvePipeline(dst.format, ms);',
               'EnsureResolvePipeline(dst.format, ms, false, skyline);')
    unit = one(unit, 'EnsureResolvePipeline(DXGI_FORMAT rtv, bool ms, bool filter = false);',
               'EnsureResolvePipeline(DXGI_FORMAT rtv, bool ms, bool filter = false, bool skyline = false);')
    unit = one(unit, 'EnsureResolvePipeline(DXGI_FORMAT rtv, bool ms, bool filter) {',
               'EnsureResolvePipeline(DXGI_FORMAT rtv, bool ms, bool filter, bool skyline) {')
    key = 'uint64_t key = uint64_t(rtv) << 2 | uint64_t(filter) << 1 | ms;'
    unit = one(unit, key, key[:-1] + ' | uint64_t(skyline) << 48;')
    unit = one(unit, '                      kResolveHlsl;',
               '                      (skyline ? "#define GAMMA_SKYLINE 1\\n" : "") + kResolveHlsl;')
    unit = one(unit, '#else\n    float4 c = img.Load(int3(at, 0));',
               '''#elif defined(GAMMA_SKYLINE)
    // The title resolves all four samples of every skyline texel. The host
    // stores these in a 2 x 2 square on the full-resolution scene target.
    uint width, height;
    img.GetDimensions(width, height);
    int2 last = int2(width, height) - 1;
    int2 lo = min(2 * at, last);
    int2 hi = min(lo + 1, last);
    float4 c = (img.Load(int3(lo, 0)) + img.Load(int3(hi.x, lo.y, 0)) +
                img.Load(int3(lo.x, hi.y, 0)) + img.Load(int3(hi, 0))) * 0.25;
#else
    float4 c = img.Load(int3(at, 0));''')
    anchor = '    if (!pso) return;\n    uint32_t views = AllocViews(kPsTextures);'
    start = unit.index('void D3D12Backend::CopyResolve(')
    end = unit.index('\n}', start)
    block = one(unit[start:end], anchor, '''    if (!pso) return;
    if (skyline) {
        static const bool logged = [&] {
            if (std::getenv("GAMMA_QA_MUTE"))
                LOGR("PC skyline: %ux%u shared target -> %ux%u full 2x2 resolve, scale %.3f",
                     src.w, src.h, dst.width, dst.height, double(src.scale));
            return true;
        }();
        (void)logged;
    }
    uint32_t views = AllocViews(kPsTextures);''')
    unit = unit[:start] + block + unit[end:]
    jobs['gpu/d3d12'] = put('skyline_display.cpp', unit)
