"""D3D11 renderer forced to FL10_0 / FL10_1 with matching FXC shader models.

Invoke after dx11pc.adapt. These distinct feature-level paths keep the D3D11.1
streaming interfaces. The native D3D10 test device is not the game renderer.
"""


def adapt(here, root, jobs, source, put, one):
    d = source(jobs['gpu/d3d11'])
    utilities = source(here / 'next/legacy_pc_sm4.hpp').removeprefix('#pragma once\n')
    d = one(d, 'namespace gpu {', utilities + '\nnamespace gpu {')
    cls = 'class D3D11Backend final : public Backend {\npublic:'
    d = one(d, cls, cls + '''
    explicit D3D11Backend(D3D_FEATURE_LEVEL requested = D3D_FEATURE_LEVEL(0)) : level_(requested) {
        if (level_) max_size_ = 8192;
    }
    bool ProbeLevel() {
        return CreateDevice() && CreateRings();
    }
    const wchar_t* Profile(bool pixel) const {
        if (level_ == D3D_FEATURE_LEVEL_10_0) return pixel ? L"ps_4_0" : L"vs_4_0";
        if (level_ == D3D_FEATURE_LEVEL_10_1) return pixel ? L"ps_4_1" : L"vs_4_1";
        return pixel ? L"ps_5_0" : L"vs_5_0";
    }
private:
    const D3D_FEATURE_LEVEL level_;
public:''')
    d = one(d, '    const D3D_FEATURE_LEVEL levels[] = {D3D_FEATURE_LEVEL_11_1, D3D_FEATURE_LEVEL_11_0};',
            '''    const D3D_FEATURE_LEVEL normal[] = {D3D_FEATURE_LEVEL_11_1, D3D_FEATURE_LEVEL_11_0};
    const D3D_FEATURE_LEVEL* levels = level_ ? &level_ : normal;
    const UINT levelCount = level_ ? 1u : UINT(std::size(normal));''')
    d = one(d, 'flags, levels, UINT(std::size(levels)),', 'flags, levels, levelCount,')
    d = one(d, '        LOGE("D3D11: no feature level 11_0 device");',
            '        LOGE("D3D11: required feature level %x unavailable", unsigned(level_ ? level_ : D3D_FEATURE_LEVEL_11_0));')
    d = one(d, '    if (FAILED(dev.As(&dev_)) || FAILED(ctx.As(&ctx_))) {',
            '''    if (level_ && got != level_) return false;
    if (FAILED(dev.As(&dev_)) || FAILED(ctx.As(&ctx_))) {''')
    d = one(d, '    d.MiscFlags = D3D11_RESOURCE_MISC_BUFFER_ALLOW_RAW_VIEWS;',
            '    d.MiscFlags = level_ ? 0u : D3D11_RESOURCE_MISC_BUFFER_ALLOW_RAW_VIEWS;')
    d = one(d, '''    raw.Format = DXGI_FORMAT_R32_TYPELESS;
    raw.ViewDimension = D3D11_SRV_DIMENSION_BUFFEREX;
    raw.BufferEx.NumElements = kDataRing / 4;
    raw.BufferEx.Flags = D3D11_BUFFEREX_SRV_FLAG_RAW;''',
            '''    if (level_) {
        raw.Format = DXGI_FORMAT_R32_UINT;
        raw.ViewDimension = D3D11_SRV_DIMENSION_BUFFER;
        raw.Buffer.NumElements = kDataRing / 4;
    } else {
        raw.Format = DXGI_FORMAT_R32_TYPELESS;
        raw.ViewDimension = D3D11_SRV_DIMENSION_BUFFEREX;
        raw.BufferEx.NumElements = kDataRing / 4;
        raw.BufferEx.Flags = D3D11_BUFFEREX_SRV_FLAG_RAW;
    }''')
    # ShaderHost survives a renderer swap. A SM5 variant cannot be reused
    # after switching to SM4 or between the two SM4 linkage layouts.
    d = one(d, '    uint64_t key = Hash64(&opt, sizeof(opt), s->hash);',
            '''    uint64_t key = Hash64(&opt, sizeof(opt), s->hash);
    if (level_) key = Hash64(&level_, sizeof(level_), key);''')
    d = one(d, '    const wchar_t* profile = s->stage == ShaderStage::Vertex ? L"vs_5_0" : L"ps_5_0";',
            '''    const wchar_t* profile = Profile(s->stage != ShaderStage::Vertex);
    if (level_ && !gamma_legacy::sm4(hlsl, level_ == D3D_FEATURE_LEVEL_10_0)) {
        LOGE("FL10: unsupported shader linkage %016llx", (unsigned long long)s->hash);
        return v.get();
    }''')
    d = one(d, 'kPassHlsl, L"vs_5_0", code, ShaderTarget::Dxbc)', 'kPassHlsl, Profile(false), code, ShaderTarget::Dxbc)')
    d = one(d, '    if (!CompileHlsl(ps, L"ps_5_0", code, ShaderTarget::Dxbc)) return false;',
            '''    if (level_ && !gamma_legacy::sm4(ps, level_ == D3D_FEATURE_LEVEL_10_0, msaa_)) return false;
    if (!CompileHlsl(ps, Profile(true), code, ShaderTarget::Dxbc)) return false;''')
    refresh = '    if (app::Get().msaa != msaa_set_) {'
    d = one(d, refresh, refresh + '''
        if (level_ == D3D_FEATURE_LEVEL_10_0) pass_ps_[size_t(Pass::ResolveMs)].Reset();''')
    marker = 'std::unique_ptr<Backend> CreateD3D11Backend() { return std::make_unique<D3D11Backend>(); }'
    d = one(d, marker, marker + '''
std::unique_ptr<Backend> CreateD3D10LevelBackend(bool minor) {
    return std::make_unique<D3D11Backend>(minor ? D3D_FEATURE_LEVEL_10_1 : D3D_FEATURE_LEVEL_10_0);
}
bool SupportsD3D10Level(bool minor) {
    static const auto test = [](D3D_FEATURE_LEVEL level) {
        auto check = std::make_unique<D3D11Backend>(level);
        return check->ProbeLevel();
    };
    if (minor) {
        static const bool ok = test(D3D_FEATURE_LEVEL_10_1);
        return ok;
    }
    static const bool ok = test(D3D_FEATURE_LEVEL_10_0);
    return ok;
}
''')
    jobs['gpu/d3d11'] = put('legacy_pc_renderer.cpp', d)
    print('PC D3D11 FL10_0/FL10_1: exact hardware levels, FXC SM4.0/4.1, typed SRV',flush=True)
