"""Native PC D3D11 overlay. Keep the queue's standard Present fallback."""
import sys

def dxbc(sh,one):
    # DXBC has no descriptor heap. Its b4 already carries the post-filter
    # swizzle per texture. Keep the component PWL mask in its upper bits.
    return one(sh,'''    return float4(c[m & 7], c[(m >> 3) & 7], c[(m >> 6) & 7], c[(m >> 9) & 7]);''','''    float4 ft = float4(c[m & 7], c[(m >> 3) & 7], c[(m >> 6) & 7], c[(m >> 9) & 7]);
    uint pwl = m >> 16;
    [branch] if (pwl != 0u) {
        float4 u = saturate(ft) * 255.0;
        float4 a = step(64.0, u), b = step(96.0, u), d = step(192.0, u);
        float4 slope = 1.0 + a + 2.0*b + 4.0*d;
        float4 x = u * slope - (64.0*a + 192.0*b + 768.0*d);
        float4 linearColor = (x + trunc(x*slope*(1.0/1024.0))) * (1.0/1023.0);
        ft = select((uint4(1,2,4,8) & pwl) != 0u,linearColor,ft);
    }
    return ft;''')

def adapt(here, root, jobs, source, put, one):
    from material_filter import filters
    sdk=root/'build/_deps/hulk_xex_sdk-src/runtime'
    d=source(sdk/'gpu/d3d11.cpp')
    d=one(d,'#include "eor_original_blend.h"','#include "gpu/eor_original_blend.h"\n#include "coop/settings.h"\n#include <cstdlib>')
    d=one(d,'namespace gpu {', '''namespace gamma_output {
namespace {
std::mutex g_dx11Lock;
Microsoft::WRL::ComPtr<ID3D11Device> g_dx11Device;
void SetDX11(ID3D11Device* p){
    std::lock_guard lock(g_dx11Lock); g_dx11Device=p;
}
}
bool D3D11Healthy(){
    std::lock_guard lock(g_dx11Lock);
    return g_dx11Device && SUCCEEDED(g_dx11Device->GetDeviceRemovedReason());
}
}
namespace gpu {''')
    d=one(d,'D3D11Backend::~D3D11Backend() {','D3D11Backend::~D3D11Backend() {\n    if(started_)gamma_output::SetDX11(nullptr);')
    d=one(d,'    started_ = true;', '    started_ = true;\n    gamma_output::SetDX11(dev_.Get());')
    assert d.count('app::RenderScale(guest_h_)')==2
    d=d.replace('app::RenderScale(guest_h_)','(guest_h_ ? float(gamma_menu::Height()) / guest_h_ : 1.f)')
    d=one(d,'bool vsync = app::Get().vsync;', 'bool vsync = gamma_menu::Sync();')
    d=one(d,'app::Get().aniso','desktop_aniso_')
    d=one(d,'    uint32_t msaa_ = 1;', '    uint32_t desktop_aniso_ = 1;\n    uint32_t msaa_ = 1;')
    d=one(d,'    guest_h_ = height;','    guest_h_ = height;\n    desktop_aniso_ = gamma_menu::Filter();')
    d=one(d,'void D3D11Backend::ApplySettings() {','void D3D11Backend::ApplySettings() {\n    desktop_aniso_ = gamma_menu::Filter();')
    d=filters(d,one)
    d=d.replace('HostTextureFormat(t)','GammaTextureFormat(t)')
    d=one(d,'Texture* D3D11Backend::EnsureTexture(','''static DXGI_FORMAT GammaTextureFormat(const xenos::TextureFetch& t) {
    if(t.format==xenos::TexFormat::k_16_16_16_16_EXPAND && !std::getenv("GAMMA_QA_FIXED_EXPAND"))
        return DXGI_FORMAT_R16G16B16A16_FLOAT;
    return HostTextureFormat(t);
}
Texture* D3D11Backend::EnsureTexture(''')
    d=one(d,'        swizzles[i] = Swizzle(xenos::DecodeTextureFetch(fetch));','''        swizzles[i] = Swizzle(xenos::DecodeTextureFetch(fetch));
        static const bool pwl = !std::getenv("GAMMA_QA_RAW_COLOUR");
        const uint32_t signs = (fetch[0] >> 2) & 255u;
        if(pwl && (signs & (signs>>1) & 0x55u)){
            for(uint32_t c=0;c<4;++c){
                const uint32_t src=(swizzles[i]>>(c*3))&7u;
                if(src<4 && ((signs>>(2*src))&3u)==3u)swizzles[i]|=1u<<(16+c);
            }
        }''')
    fx=source(here/'gamma_fx.py')
    helper=fx[fx.index('static bool GammaParticlePass'):fx.index('Target* D3D12Backend::ColorTarget',fx.index('static bool GammaParticlePass'))]
    marker='Target* D3D11Backend::ColorTarget(const State& s, uint32_t i, uint32_t height) {'
    d=one(d,marker,helper+marker+'''
    if(i==0 && GammaParticlePass(s))
        return EnsureTarget(Edram{1024,0,1,GammaParticlePitch(s)},false,GammaParticlePitch(s),GammaParticleHeight(s));''')
    marker='Target* D3D11Backend::DepthTarget(const State& s, uint32_t height) {'
    d=one(d,marker,marker+'''
    if(GammaParticlePass(s))
        return EnsureTarget(Edram{0,0,1,GammaParticlePitch(s)},true,GammaParticlePitch(s),GammaParticleHeight(s));''')
    marker='    b.scale = b.rt ? b.rt->scale : ds->scale;'
    d=one(d,marker,marker+'\n    if(GammaParticlePass(s)) b.scale*=2.f;')
    r='void D3D11Backend::Resolve(const State& s, const ResolveArgs& r) {'
    d=one(d,r,source(here/'next/skyline_resolve.inc')+'\n'+r)
    d=one(d,'if (dst.tex) CopyResolve(*src, dst, r);','if (dst.tex) CopyResolve(*src, dst, r, GammaSkylineResolve(s,*src,r));')
    signature='CopyResolve(Target& src, Resolved& dst, const ResolveArgs& r)'
    assert d.count(signature)==2
    d=d.replace(signature,signature[:-1]+', bool skyline)')
    d=one(d,'    c.opts[3] = bias;', '    c.opts[3] = bias;\n    c.swizzle[1] = skyline ? 1u : 0u;')
    d=one(d,'''#else
    float4 c = img.Load(int3(at, 0));''','''#else
    float4 c;
    [branch] if(swz.y!=0u) {
        uint w,h;
        img.GetDimensions(w,h);
        int2 last=int2(w,h)-1;
        int2 lo=min(2*at,last),hi=min(lo+1,last);
        c=(img.Load(int3(lo,0))+img.Load(int3(hi.x,lo.y,0))+
           img.Load(int3(lo.x,hi.y,0))+img.Load(int3(hi,0)))*0.25;
    } else c = img.Load(int3(at, 0));''')
    d=one(d,'    ShowFrame(t);', '''    ShowFrame(t);
    if((presents_==0 || presents_%600==0) && std::getenv("GAMMA_QA_MUTE"))
        LOGR("PC graphics: D3D11 frame=%llu source=%08X size=%ux%u scale=%.3f", (unsigned long long)presents_+1,t.base,t.width,t.height,double(scale_));
    static const char* qa_time = std::getenv("GAMMA_QA_MUTE") ? std::getenv("GAMMA_QA_STOP") : nullptr;
    if(qa_time && std::atoi(qa_time)>0){
        static const auto start=GetTickCount64();
        if(GetTickCount64()-start>1000ull*std::atoi(qa_time)){
            PostMessageW(static_cast<HWND>(app::Window()),WM_CLOSE,0,0);qa_time=nullptr;
        }
    }''')
    from next.dx11pc_display import display
    d=display(here,d,source(jobs['gpu/d3d12']),source,one)
    warm=one(source(here/'next/dx11pc_warm.inc'),'// DX11_SHADER_RECIPES',
             source(here/'shader_list.inc')+'\n'+source(here/'next/street_shaders.inc'))
    d=one(d,'class D3D11Backend final : public Backend {',warm+'\nclass D3D11Backend final : public Backend {')
    d=one(d,'    gamma_output::SetDX11(dev_.Get());','    gamma_output::SetDX11(dev_.Get());\n    Dx11Warm();')
    d=one(d,'    bool Async() const { return app::Get().async_shaders && !cap_; }',
          '    bool Async() const { return false; } // A cold miss must still draw the current material.')
    shader=dxbc(source(jobs['gpu/shaders']),one)
    jobs['gpu/shaders']=put('dx11pc_shaders.cpp',shader)
    jobs['gpu/d3d11']=put('dx11pc_renderer.cpp',d)
    print('PC D3D11: FXC 5.0, PWL, EXPAND, shared particles and skyline, desktop scale and filtering',flush=True)
