"""D3D11 scan-out and GAMMA menus, WIC artwork, photo filters and readback."""
def between(text,start,stop):
    i=text.index(start)
    return text[i:text.index(stop,i+len(start))]

def display(here,d,d12,source,one):
    d=one(d,'#include "coop/settings.h"','''#include "coop/settings.h"
#include "coop/photo.h"
#include "awards.h"
#include "xam/xam.h"
#include "audio/xaudio2.h"
#include "kernel/kernel.h"
#include "ui/gamma_textures.h"''')
    d=one(d,'    void Present(const uint32_t front[6]) override;', '''    void Present(const uint32_t front[6]) override;
    void SetGamma(const uint16_t* values) override {
        for(unsigned i=0;i<256;++i){
            auto code=[&](unsigned channel){
                return (uint32_t(values[channel*256+i])*1023u+32767u)/65535u;
            };
            ramp_[i]=code(0)|(code(1)<<10)|(code(2)<<20);
        }
        use_ramp_=!std::getenv("GAMMA_QA_FLAT_RAMP");
        if(std::getenv("GAMMA_QA_MUTE")) LOGR("D3D11 display ramp: %s (%u %u %u %u)",
            use_ramp_?"enabled":"off",ramp_[0]&1023,ramp_[64]&1023,ramp_[128]&1023,ramp_[255]&1023);
    }''')
    d=one(d,'    void RenderUi();','''    void RenderUi();
    bool ReadSwap(bool toPhoto);
    uintptr_t AwardIcon(uint32_t image);
    std::unordered_map<uint32_t, Texture> award_icons_;
    std::unordered_map<uint64_t, Texture> gamma_images_;
    uint32_t ramp_[256]{};
    bool use_ramp_=false,capture_swap_=false,scene_composite_=false;
    int preset_view_=-1;
    uint64_t clean_frame_=~0ull,clean_key_=0;''')
    # Match the PC frame composition path. Swizzling is performed by shader
    # in DXBC, and by the view in DX12. Apply it first on the display pass.
    ramp=between(d12,'float DisplayValue(uint index, uint shift) {','#endif')
    grade=between(d12,'float4 EotCubic(float2 texel, float2 size) {','#endif')
    d=one(d,'uint4 swz; float4 colour; };','''uint4 swz; float4 colour;
#if FILTER
    uint4 display_ramp[64];
    float4 photoGrade;
    float4 photoOptions;
#endif
};
#if FILTER
'''+ramp+'#endif')
    marker='float4 resolve(O i) : SV_Target {'
    d=one(d,marker,'#if FILTER\n'+grade+'#endif\n'+marker)
    d=one(d,'    float4 c = img.SampleLevel(ls, i.uv / size, 0);','''    float4 c;
    [branch] if(photoOptions.y>0.5)c=EotCubic(i.uv,size);
    else c=img.SampleLevel(ls,i.uv/size,0);''')
    d=one(d,'    return Swizzle(c);','''    c=Swizzle(c);
#if FILTER
    if(opts.x>1.0)c.rgb=float3(DisplayChannel(c.r,0),DisplayChannel(c.g,10),DisplayChannel(c.b,20));
    if(photoOptions.x>0.5)c=EotGrade(c,i.uv,rect,photoGrade,photoOptions.z);
#endif
    return c;''')
    d=one(d,'    float colour[4] = {};','''    float colour[4] = {};
    uint32_t ramp[256]{};
    float grade[4]{};
    float photo[4]{};''')
    d=one(d,'''    Alloc a = Upload(consts_, sizeof(c), kCbAlign);
    if (a.cpu) std::memcpy(a.cpu, &c, sizeof(c));
    Unmap();
    UINT first = a.offset / 16;
    UINT count = kCbAlign / 16;''','''    static_assert(offsetof(PassConstants,ramp)==64 && sizeof(PassConstants)==1120);
    const UINT bytes=p==Pass::ResolveFilter?sizeof(c):offsetof(PassConstants,ramp);
    const UINT aligned=(bytes+kCbAlign-1)&~(kCbAlign-1);
    Alloc a = Upload(consts_, aligned, kCbAlign);
    if(a.cpu)std::memcpy(a.cpu,&c,bytes);
    Unmap();
    UINT first = a.offset / 16;
    UINT count = aligned / 16;''')
    adjustments=between(d12,'    display_.rect[0]=display_.rect[1]=0.f;','    D3D12_GPU_VIRTUAL_ADDRESS addr = UploadConstants(&display_,sizeof(display_));')
    port=between(d12,'    if(preset_view_>=0){\n        auto a=photo::Layout','    D3D12_RECT sc')
    d=one(d,'    c.opts[0] = 1;\n    c.swizzle[0] = swizzle;', '''    c.opts[0] = use_ramp_?2.f:1.f;
    if(use_ramp_)std::copy_n(ramp_,256,c.ramp);
    c.swizzle[0] = swizzle;
'''+adjustments.replace('display_.','c.'))
    anchor='    RECT sc{0, 0, LONG(swap_w_), LONG(swap_h_)};'
    d=one(d,anchor,port+anchor)
    d=one(d,'    g_perf.draws++;','''    if(s.ps && s.ps->hash==0x31ffdeda930c6278ull && s.vs->hash==0x8fbb49cb8e16e639ull)
        scene_composite_=true;
    g_perf.draws++;''')
    anchor='        if (dst.tex) CopyResolve(*src, dst, r, GammaSkylineResolve(s,*src,r));'
    d=one(d,anchor,anchor+'''
        if(std::exchange(scene_composite_,false) && dst.tex && dst.gamma_color &&
           ((w==1280 && h==720) || (!app::Widescreen() && w==640 && h==480)) &&
           !r.rect.x1 && !r.rect.y1 && r.rect.x2==int32_t(w) && r.rect.y2==int32_t(h)){
            clean_frame_=presents_;clean_key_=ResolvedKey(r.dst_base,0);
        }''')
    anchor='    ctx_->ClearRenderTargetView(bb_rtv_.Get(), black);\n    auto resolved = resolved_.find(ResolvedKey(t.base, 0));'
    d=one(d,anchor,anchor+'''
    if(photo::Active() && photo::Clean() && clean_frame_==presents_){
        auto scene=resolved_.find(clean_key_);
        if(scene!=resolved_.end() && scene->second.srv && scene->second.gamma_frame==clean_frame_)
            resolved=scene;
    }''')
    d=one(d,'    RenderUi();\n    bool vsync = gamma_menu::Sync();','''    // Photo output includes the display transform but excludes the PC panels.
    if(photo::Take())photo::Saved(ReadSwap(true));
    if(photo::Visible() && resolved!=resolved_.end() && resolved->second.srv){
        auto& view=resolved->second;
        for(int i=0;i<7;++i){
            preset_view_=i;
            BlitToSwap(view.srv.Get(),Swizzle(t),uint32_t(std::ceil(view.width*view.scale)),
                       uint32_t(std::ceil(view.height*view.scale)));
        }
        preset_view_=-1;
    }
    RenderUi();
    if(std::exchange(capture_swap_,false) && !ReadSwap(false))
        LOGE("D3D11: failed to capture composed swap image");
    bool vsync = gamma_menu::Sync();''')
    d=one(d,'    auto resolved = resolved_.find(ResolvedKey(front.base, 0));','''    capture_swap_=true;
    auto resolved = resolved_.find(ResolvedKey(front.base, 0));''')
    d=one(d,'        CapSave(r.srv.Get(), 1, false, w, h, "present");','        if(std::getenv("GAMMA_CAPTURE_FULL")) CapSave(r.srv.Get(), 1, false, w, h, "raw_front");')
    d=one(d,'        StartCapture();\n    }\n    ResizeSwap();','''        StartCapture();
        if(cap_ && !std::getenv("GAMMA_CAPTURE_FULL"))FinishCapture(t);
    }
    ResizeSwap();''')
    capture=source(here/'next/dx11pc_capture.inc')
    part=between(source(here/'award_icon.inc'),'    auto bytes=xam::AchievementImage(image);','    Transition(tex.res.Get()')
    capture=one(capture,'    // DECODE_ACHIEVEMENT',part)
    d=one(d,'void D3D11Backend::RenderUi() {', capture+'\nvoid D3D11Backend::RenderUi() {')
    d=one(d,'    ImGui::Render();','''    gamma_awards::Render([&](uint32_t image){return AwardIcon(image);});
    ImGui::Render();''')
    d=one(d,'    if (diag::Perf()) LogPerf();','''    if (diag::Perf()) LogPerf();
    scene_composite_=false;
    if(gamma_awards::Active() && !lost_.load()){
        const HWND window=static_cast<HWND>(app::Window());
        audio::SetPaused(true);
        kernel::HoldGuestTime(true);
        while(gamma_awards::Active() && !lost_.load() && IsWindow(window)){
            std::this_thread::sleep_for(std::chrono::milliseconds(16));
            if(!gamma_awards::Active() || !IsWindow(window))break;
            if(IsIconic(window))continue;
            ResizeSwap();
            if(lost_.load())break;
            ShowFrame(t);
        }
        kernel::HoldGuestTime(false);
        audio::SetPaused(false);
        if(lost_.load() || !IsWindow(window)){photo::Reset();gamma_awards::Reset();}
        fps_start_=std::chrono::steady_clock::now();fps_frames_=0;
    }''')
    d=one(d,'    Texture* swap = nullptr;','''    Texture* swap = nullptr;
    Texture* gamma_image = nullptr;
    bool gamma_prompt = false;
    bool GammaActive() const { return gamma_image && (!gamma_prompt || GammaUseKeys()); }''')
    anchor='    if (!texturedumper::Covers(t, tex.format)) return;'
    ui=source(here/'ui/ui_bind.inc').replace('D3D12','D3D11')
    d=one(d,anchor,ui+'\n'+anchor)
    sig='TextureView(const TextureBinding& b, const uint32_t fetch[6])'
    assert d.count(sig)==2
    d=d.replace(sig,sig[:-1]+', bool& native_ui)')
    d=one(d,'    if (tex && tex->swap) tex = tex->swap;','''    if(tex && tex->GammaActive()){
        tex=tex->gamma_image;
        native_ui=true;
    } else if (tex && tex->swap) tex = tex->swap;''')
    d=one(d,'        views[i] = TextureView(b, fetch);','''        bool native_ui=false;
        views[i] = TextureView(b, fetch, native_ui);''')
    d=one(d,'        swizzles[i] = Swizzle(xenos::DecodeTextureFetch(fetch));','        swizzles[i] = native_ui ? kIdentitySwizzle : Swizzle(xenos::DecodeTextureFetch(fetch));')
    return d
