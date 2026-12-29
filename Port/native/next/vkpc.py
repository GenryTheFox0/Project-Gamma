"""Native Windows Vulkan specialization after the PC graphics queue.

Reuse the title shader translator, the same target signatures and the existing
PC presentation service. Vulkan owns the device, command queue and swapchain.
"""
def between(t,a,b):
    s=t.index(a)
    return t[s:t.index(b,s+len(a))]

def adapt(here,root,jobs,source,put,one):
    path=root/'build/_deps/hulk_xex_sdk-src/runtime/gpu/vulkan.cpp'
    v=source(path)
    d12=source(jobs['gpu/d3d12'])
    shader=source(jobs['gpu/shaders'])
    shader=one(shader,'if (opt_.sampler_heap && op==kTextureFetch && t<32)',
               'if ((opt_.sampler_heap || Spirv()) && op==kTextureFetch && t<32)')
    v='#ifndef NOMINMAX\n#define NOMINMAX\n#endif\n#include <cstdlib>\n#include "coop/settings.h"\n'+v
    anchor='#include "gpu/xenos_format.h"'
    v=one(v,anchor,anchor+'\n'+source(here/'next/graphics_frame.inc'))
    # Publish health only between a fully successful Init and destruction.
    v=one(v,'namespace gpu {\n\nnamespace {','''namespace gamma_output {
namespace {
std::mutex vkpcLock;
gpu::Backend* vkpcActive=nullptr;
}
bool VulkanHealthy(){
    std::lock_guard lock(vkpcLock);
    return vkpcActive && !vkpcActive->Lost();
}
void VkpcSet(gpu::Backend* p,bool active){
    std::lock_guard lock(vkpcLock);
    if(active)vkpcActive=p;
    else if(vkpcActive==p)vkpcActive=nullptr;
}
}
namespace gpu {

namespace {''')
    v=one(v,'VulkanBackend::~VulkanBackend() {','VulkanBackend::~VulkanBackend() {\n    gamma_output::VkpcSet(this,false);')
    v=one(v,'    started_ = true;\n    return true;','    started_ = true;\n    gamma_output::VkpcSet(this,true);\n    return true;')
    v=one(v,'    void Present(const uint32_t front[6]) override;', '''    void Present(const uint32_t front[6]) override;
    void PresentDesktop(const DesktopFrameView& image);
    void SetGamma(const uint16_t* values) override {
        if(!values){has_ramp_=false;return;}
        for(unsigned i=0;i<256;++i) {
            auto code=[&](unsigned channel){return (uint32_t(values[channel*256+i])*1023u+32767u)/65535u;};
            ramp_[i]=code(0)|(code(1)<<10)|(code(2)<<20);
        }
        has_ramp_=std::getenv("GAMMA_QA_FLAT_RAMP")==nullptr;
    }
    uint32_t ramp_[256]{};
    bool has_ramp_=false;''')
    v=one(v,'    xenos::TextureFetch t = xenos::DecodeTextureFetch(front);','''    PresentDesktop(DecodeDesktopFrame(front));
}
void VulkanBackend::PresentDesktop(const DesktopFrameView& image) {
    if(lost_)return;
    const auto& t=image.source;
    if((image.sequence==1 || presents_==0 || presents_%600==0) && std::getenv("GAMMA_QA_MUTE"))
        LOGR("PC graphics: Vulkan frame=%llu source=%08X size=%ux%u draws=%u pipelines=%u",
             (unsigned long long)image.sequence,uint32_t(image.resolvedKey),image.width,image.height,g_perf.draws,g_perf.pipelines);''')
    v=one(v,'    latency::Submitted(latency_fence_, value_);','''    static const char* qa_time = std::getenv("GAMMA_QA_MUTE") ? std::getenv("GAMMA_QA_STOP") : nullptr;
    if(qa_time && *qa_time && std::atoi(qa_time)>0){
        static auto start=GetTickCount64();
        if(GetTickCount64()-start>1000ull*std::atoi(qa_time)){
            PostMessageW(static_cast<HWND>(app::Window()), WM_CLOSE, 0, 0);
            qa_time=nullptr;
        }
    }
    latency::Submitted(latency_fence_, value_);''')
    anchor='std::unique_ptr<Backend> CreateVulkanBackend()'
    v=one(v,anchor,'''bool HasVulkanDesktopPresenter(Backend& backend){
    return dynamic_cast<VulkanBackend*>(&backend)!=nullptr;
}
bool DispatchVulkanDesktopFrame(Backend& backend,const DesktopFrameView& image){
    if(auto* vk=dynamic_cast<VulkanBackend*>(&backend)){vk->PresentDesktop(image);return true;}
    return false;
}
'''+anchor)
    v=one(v,'    bool Async() const { return app::Get().async_shaders && !cap_; }',
          '    bool Async() const { return false; } // A new draw never drops a required pass while compiling.')
    v=v.replace('app::Get().vsync','gamma_menu::Sync()').replace('app::Get().aniso','gamma_menu::Filter()')
    v=v.replace('app::RenderScale(guest_h_)','(guest_h_?float(gamma_menu::Height())/guest_h_:1.f)')
    # Original Gamma EXPAND, DXT and live bloom policies. No platform-specific texture heap.
    v=v.replace('HostTextureFormat(t)','VkpcHostFormat(t)')
    anchor='Texture* VulkanBackend::EnsureTexture('
    v=one(v,anchor,'''static DXGI_FORMAT VkpcHostFormat(const xenos::TextureFetch& t){
    if(t.format==xenos::TexFormat::k_16_16_16_16_EXPAND && !std::getenv("GAMMA_QA_FIXED_EXPAND"))
        return DXGI_FORMAT_R16G16B16A16_FLOAT;
    return HostTextureFormat(t);
}
'''+anchor)
    v=one(v,'struct Resolved {','struct Resolved {\n    bool gamma_color=false;\n    uint64_t gamma_frame=0;')
    v=one(v,'        dst.copied = -1;', '''        dst.copied = -1;
        dst.gamma_color=!src->depth && r.dst_format==6 && r.dst_faces==1;
        dst.gamma_frame=presents_;''')
    filt=between(d12,'    const uint32_t fmt=uint32_t(t.format);','    uint32_t aniso = (min & 1) && mipped ? level : 0;')
    anchor='    uint32_t aniso = (min & 1) && mipped && aniso_ ? level : 0;'
    v=one(v,anchor,filt+anchor)
    v=one(v,'std::clamp(t.lod_bias / 32.0f,','std::clamp(t.lod_bias / 32.0f - (material ? 0.375f : 0.0f),')
    # Pixel-space alignment of texture resolves and R/G/B/A piecewise transfer.
    gamma=between(d12,'    static const bool gamma_decode =','    // the source factor of colour 0')
    v=one(v,'    if (!BindConstants(s, c)) return;', '''    c.input_shift=0;
    for(uint32_t slot=0;slot<std::min<size_t>(32,ps_info.textures.size());++slot){
        const auto& binding=ps_info.textures[slot];
        uint32_t words[6];ReadFetch(s,binding.fetch,words);
        auto tex=xenos::DecodeTextureFetch(words);
        auto* resolved=FindResolved(tex,binding);
        if(!resolved || resolved->faces>1 || resolved->scale<=1.f)continue;
        c.resolved_ps|=1u<<slot;
        const auto minmode=binding.min==kFilterFromFetch ? tex.min_filter:binding.min;
        const auto magmode=binding.mag==kFilterFromFetch ? tex.mag_filter:binding.mag;
        const bool glow=resolved->gamma_color && presents_-resolved->gamma_frame<=1 &&
                         (tex.width==320 || tex.width==160 || tex.width==80);
        if(!glow && !((minmode|magmode)&1u))c.point_ps|=1u<<slot;
        c.resolve_shift=(resolved->scale-1.f)*.5f;
    }
'''+gamma+'    if (!BindConstants(s, c)) return;')
    alias=between(d12,'static bool GammaParticlePass(const State& s) {','Target* D3D12Backend::ColorTarget(')
    anchor='Target* VulkanBackend::ColorTarget(const State& s, uint32_t i, uint32_t height) {'
    v=one(v,anchor,alias+anchor+'''
    if(i==0 && GammaParticlePass(s))return EnsureTarget(Edram{1024,0,1,GammaParticlePitch(s)},false,GammaParticlePitch(s),GammaParticleHeight(s));''')
    anchor='Target* VulkanBackend::DepthTarget(const State& s, uint32_t height) {'
    v=one(v,anchor,anchor+'''
    if(GammaParticlePass(s))return EnsureTarget(Edram{0,0,1,GammaParticlePitch(s)},true,GammaParticlePitch(s),GammaParticleHeight(s));''')
    anchor='    b.scale = b.rt ? b.rt->scale : ds->scale;'
    v=one(v,anchor,anchor+'\n    if(GammaParticlePass(s))b.scale*=2.f;')
    anchor='void VulkanBackend::Resolve(const State& s, const ResolveArgs& r) {'
    v=one(v,anchor,source(here/'next/skyline_resolve.inc')+'\n'+anchor)
    v=one(v,'if (dst.img.image) CopyResolve(*src, dst, r);','if (dst.img.image) CopyResolve(*src, dst, r, GammaSkylineResolve(s,*src,r));')
    anchor='CopyResolve(Target& src, Resolved& dst, const ResolveArgs& r)'
    if v.count(anchor)!=2:raise ValueError('Unexpected Vulkan resolve API')
    v=v.replace(anchor,anchor[:-1]+', bool skyline)')
    v=one(v,'    Pass pass = ms ? Pass::ResolveMs : Pass::Resolve;', '''    Pass pass = ms ? Pass::ResolveMs : skyline ? Pass::Skyline : Pass::Resolve;
    if(skyline && std::getenv("GAMMA_QA_MUTE")){
        static bool seen=false;
        if(!std::exchange(seen,true))LOGR("PC Vulkan skyline: %ux%u -> %ux%u 2x2",src.w,src.h,dst.width,dst.height);
    }''')
    v=one(v,'ResolveMs, ResolveFilter, Blit, Count','ResolveMs, ResolveFilter, Blit, Skyline, Count')
    v=one(v,'{"resolve", "resolve", "resolve", "blit"}','{"resolve", "resolve", "resolve", "blit", "resolve"}')
    anchor='    auto module = [&](const std::string& src, const wchar_t* profile) {'
    v=one(v,anchor,'    if(p==Pass::Skyline)defs+="#define GAMMA_SKYLINE 1\\n";\n'+anchor)
    skyline=between(d12,'#elif defined(GAMMA_SKYLINE)','#else\n    float4 c = img.Load(int3(at, 0));')
    anchor='#else\n    float4 c = img.Load(int3(at, 0));'
    v=one(v,anchor,skyline+anchor)
    ramp=between(d12,'float DisplayValue(uint index, uint shift) {','#endif')
    v=one(v,'uint4 swz; float4 colour; };','''uint4 swz; float4 colour;
#if FILTER
    uint4 display_ramp[64];
#endif
};
#if FILTER
'''+ramp+'#endif')
    v=one(v,'    return Swizzle(c);','''    c=Swizzle(c);
#if FILTER
    if(opts.x>1.0)c.rgb=float3(DisplayChannel(c.r,0),DisplayChannel(c.g,10),DisplayChannel(c.b,20));
#endif
    return c;''')
    v=one(v,'    float colour[4] = {};','    float colour[4] = {};\n    uint32_t ramp[256]{};')
    anchor='    c.opts[0] = 1;\n    c.swizzle[0] = swizzle;'
    v=one(v,anchor,'''    c.opts[0] = has_ramp_?2.f:1.f;
    if(has_ramp_)std::copy_n(ramp_,256,c.ramp);
    c.swizzle[0] = swizzle;''')
    # A bounded constant upload for non-display passes.
    v=one(v,'    Alloc cb = Take(CurrentFrame().consts, sizeof(c), ubo_align_);','''    const size_t passBytes=p==Pass::ResolveFilter?sizeof(c):offsetof(PassConstants,ramp);
    Alloc cb = Take(CurrentFrame().consts, passBytes, ubo_align_);''')
    v=one(v,'    std::memcpy(cb.cpu, &c, sizeof(c));','    std::memcpy(cb.cpu, &c, passBytes);')
    v=one(v,'    VkDescriptorBufferInfo buffer{cb.buffer, cb.offset, sizeof(c)};','    VkDescriptorBufferInfo buffer{cb.buffer, cb.offset, passBytes};')
    from next.vkpc_extended import panels,photo
    v=panels(here,v,d12,source,one)
    v=photo(here,v,d12,source,one)
    from next.vkpc_resources import warm,residency
    v=warm(here,v,source,one)
    v=residency(here,v,source,one)
    from next.vkpc_dds import adapt as dds
    v=dds(here,v,source,one)
    jobs['gpu/vulkan']=put('vkpc_display.cpp',v)
    jobs['gpu/shaders']=put('vkpc_shaders.cpp',shader)
    print('PC Vulkan: native queue, desktop presentation, EoR HDR and ramp, shared FX, 2x2 skyline',flush=True)






