"""Vulkan ownership of GAMMA panel art, pause overlays and displayed screenshots."""
def piece(s,a,b):
    start=s.index(a)
    return s[start:s.index(b,start+len(a))]

def panels(here,v,d12,source,one):
    anchor='#include "gpu/backend.h"'
    v=one(v,anchor,anchor+'''
#include "coop/photo.h"
#include "audio/xaudio2.h"
#include "kernel/kernel.h"
#include "xam/xam.h"
#include "awards.h"
#include "gamma_textures.h"''')
    v=one(v,'    Texture* swap = nullptr;', '''    Texture* swap = nullptr;
    Texture* gamma_image=nullptr;
    bool gamma_prompt=false;
    bool GammaActive() const { return gamma_image && (!gamma_prompt || GammaUseKeys()); }''')
    v=one(v,'    std::unordered_map<uint64_t, Texture> textures_;','''    std::unordered_map<uint64_t, Texture> textures_;
    std::unordered_map<uint64_t, Texture> gamma_images_;
    static constexpr unsigned kAwardLimit=64;
    std::unordered_map<uint32_t,Texture> award_icons_;
    std::unordered_map<uint32_t,uintptr_t> award_views_;
    uintptr_t AwardIcon(uint32_t image);
    int preset_view_=-1;
    bool can_capture_=false, capture_swap_=false;
    std::atomic<bool> scene_composite_{false};
    uint64_t clean_frame_=~0ull,clean_key_=0;''')
    v=one(v,'        for (auto& [key, t] : textures_) DestroyImage(t.img);','''        for(auto& [key,t]:gamma_images_)DestroyImage(t.img);
        for(auto& [key,t]:award_icons_)DestroyImage(t.img);
        for (auto& [key, t] : textures_) DestroyImage(t.img);''')
    v=one(v,'            ImGui_ImplVulkan_Shutdown();','''            for(auto& [id,set]:award_views_)if(set)ImGui_ImplVulkan_RemoveTexture(reinterpret_cast<VkDescriptorSet>(set));
            ImGui_ImplVulkan_Shutdown();''')
    v=one(v,'    VkDescriptorPoolSize ps{VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 8};',
            '    VkDescriptorPoolSize ps{VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, kAwardLimit+8};')
    v=one(v,'    pi.maxSets = 8;','    pi.maxSets = kAwardLimit+8;')
    anchor='    if (!texturedumper::Covers(t, tex.format)) return;'
    ui=source(here/'ui/ui_bind.inc').replace('it->second.res','it->second.img.image').replace('D3D12 upload path','Vulkan staging path')
    v=one(v,anchor,ui+'\n'+anchor)
    v=one(v,'    if (tex && tex->swap) tex = tex->swap;', '''    if(tex && tex->GammaActive()){
        tex=tex->gamma_image;
        swizzle=kIdentitySwizzle;
    }else if (tex && tex->swap) tex = tex->swap;''')
    icon=piece(d12,'uintptr_t D3D12Backend::AwardIcon(uint32_t image) {','    if(!tex.res)return 0;')
    icon=icon.replace('D3D12Backend::','VulkanBackend::').replace('    const auto index=UINT(award_views_.size()+1);','    using Microsoft::WRL::ComPtr;')
    icon+='''    if(!tex.img.image || !tex.img.view)return 0;
    auto descriptor=ImGui_ImplVulkan_AddTexture(linear_,tex.img.view,kReadOnly);
    if(!descriptor)return 0;
    const auto ptr=reinterpret_cast<uintptr_t>(descriptor);
    award_views_[image]=ptr;
    return ptr;
}
'''
    v=one(v,'void VulkanBackend::RenderUi(uint32_t index) {',icon+'\nvoid VulkanBackend::RenderUi(uint32_t index) {')
    v=one(v,'    if (app::kGame.ui) app::kGame.ui(fps_);','''    if (app::kGame.ui) app::kGame.ui(fps_);
    gamma_awards::Render([&](uint32_t image){return AwardIcon(image);});''')
    return v

def photo(here,v,d12,source,one):
    # Reuse the desktop grade and nine-tap cubic reconstruction verbatim.
    hlsl=piece(d12,'#if FILTER\n// Four weights per axis.','float4 ps(O i) : SV_Target {')
    v=one(v,'float4 resolve(O i) : SV_Target {',hlsl+'float4 resolve(O i) : SV_Target {')
    v=one(v,'    uint4 display_ramp[64];','    uint4 display_ramp[64];\n    float4 photoGrade;\n    float4 photoOptions;')
    v=one(v,'    float4 c = img.SampleLevel(ls, i.uv / size, 0);','''    float4 c;
    [branch] if(photoOptions.y>0.5)c=EotCubic(i.uv,size);
    else c=img.SampleLevel(ls, i.uv / size, 0);''')
    anchor='    if(opts.x>1.0)c.rgb=float3(DisplayChannel(c.r,0),DisplayChannel(c.g,10),DisplayChannel(c.b,20));'
    v=one(v,anchor,anchor+'\n    if(photoOptions.x>0.5)c=EotGrade(c,i.uv,rect,photoGrade,photoOptions.z);')
    v=one(v,'    uint32_t ramp[256]{};','    uint32_t ramp[256]{};\n    float grade[4]{},photo[4]{};')
    setup=piece(d12,'    display_.rect[0]=display_.rect[1]=0.f;','    D3D12_GPU_VIRTUAL_ADDRESS addr = UploadConstants(&display_,sizeof(display_));')
    v=one(v,'    c.swizzle[0] = swizzle;',setup.replace('display_.','c.')+'    c.swizzle[0] = swizzle;')
    anchor='    VkViewport vp{(swap_w_ - vw) / 2, (swap_h_ - vh) / 2, vw, vh, 0, 1};'
    v=one(v,anchor,anchor+'''
    if(preset_view_>=0){
        auto a=photo::Layout(float(swap_w_),float(swap_h_));
        vp.x=a.left+std::round((22+51*preset_view_)*a.scale);
        vp.y=a.top+std::round(158*a.scale);
        vp.width=std::max(1.f,std::round(46*a.scale));
        vp.height=std::max(1.f,std::round(62*a.scale));
    }''')
    anchor='    if (!vs || (s.ps && !ps) || (!vs->info.fetches.empty() && !a.streams)) return;'
    v=one(v,anchor,anchor+'''
    if(s.ps && s.ps->hash==0x31ffdeda930c6278ull && s.vs->hash==0x8fbb49cb8e16e639ull)
        scene_composite_.store(true,std::memory_order_relaxed);''')
    anchor='        if (dst.img.image) CopyResolve(*src, dst, r, GammaSkylineResolve(s,*src,r));'
    v=one(v,anchor,anchor+'''
        if(scene_composite_.exchange(false,std::memory_order_relaxed)&&dst.img.image&&dst.gamma_color&&
           ((w==1280&&h==720)||(!app::Widescreen()&&w==640&&h==480))&&
           r.rect.x1==0&&r.rect.y1==0&&r.rect.x2==int32_t(w)&&r.rect.y2==int32_t(h)){
            clean_frame_=presents_;clean_key_=ResolvedKey(r.dst_base,0);
        }''')
    v=one(v,'    ci.imageUsage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT;','''    ci.imageUsage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT;
    can_capture_=bool(caps.supportedUsageFlags & VK_IMAGE_USAGE_TRANSFER_SRC_BIT);
    if(can_capture_)ci.imageUsage|=VK_IMAGE_USAGE_TRANSFER_SRC_BIT;''')
    anchor='    ClearSwapImage(bb);\n    auto resolved = resolved_.find(ResolvedKey(t.base, 0));'
    v=one(v,anchor,anchor+'''
    if(photo::Active() && photo::Clean() &&
       clean_frame_==presents_){
        auto scene=resolved_.find(clean_key_);
        if(scene!=resolved_.end() && scene->second.img.image && scene->second.gamma_frame==clean_frame_)
            resolved=scene;
    }''')
    anchor='    RenderUi(index);\n    Transition(bb, VK_IMAGE_LAYOUT_PRESENT_SRC_KHR);'
    v=one(v,anchor,'''    // Copy the graded main image before the preset grid/ImGui for photos,
    // and after the UI for QA. The actual submission consumes the acquire
    // semaphore, so no standalone submission touches an unacquired image.
    const bool shoot=photo::Take();
    const bool capture=std::exchange(capture_swap_,false);
    Buffer readback{};
    bool queued=false;
    auto copyBack=[&]{
        if(!can_capture_ || bb.format!=VK_FORMAT_B8G8R8A8_UNORM || !bb.w || !bb.h ||
           uint64_t(bb.w)*bb.h>(64ull<<20))return;
        if(!CreateBuffer(VkDeviceSize(bb.w)*bb.h*4,VK_BUFFER_USAGE_TRANSFER_DST_BIT,kHostRead,readback) ||
           !readback.mem.map)return;
        Transition(bb,kCopySource);
        VkBufferImageCopy copy{};
        copy.imageSubresource={VK_IMAGE_ASPECT_COLOR_BIT,0,0,1};
        copy.imageExtent={bb.w,bb.h,1};
        vkCmdCopyImageToBuffer(Cmd(),bb.image,kCopySource,readback.buffer,1,&copy);
        HostBarrier();
        queued=true;
    };
    if(shoot)copyBack();
    if(photo::Visible() && resolved!=resolved_.end() && resolved->second.img.image){
        auto& view=resolved->second;
        for(int i=0;i<7;++i){
            preset_view_=i;
            BlitToSwap(View(view.img,VK_IMAGE_VIEW_TYPE_2D,kIdentitySwizzle),Swizzle(t),
                       uint32_t(std::ceil(view.width*view.scale)),uint32_t(std::ceil(view.height*view.scale)),index);
        }
        preset_view_=-1;
    }
    RenderUi(index);
    if(capture && !shoot)copyBack();
    Transition(bb, VK_IMAGE_LAYOUT_PRESENT_SRC_KHR);''')
    v=one(v,'    Submit(false, &p);\n    if (lost_) return;', '''    Submit(false, &p);
    if(lost_){if(readback.buffer)Retire(readback);if(shoot)photo::Saved(false);return;}''')
    anchor='    VkResult r = vkQueuePresentKHR(queue_, &pi);'
    v=one(v,anchor,anchor+'''
    if(shoot || capture){
        bool saved=false;
        if(queued && r!=VK_ERROR_DEVICE_LOST && WaitValue(value_)){
            std::vector<uint8_t> bgra(readback.mem.map,readback.mem.map+size_t(bb.w)*bb.h*4);
            for(size_t p=3;p<bgra.size();p+=4)bgra[p]=255;
            if(shoot)saved=photo::Store(bgra.data(),bb.w,bb.h);
            else {
                WriteBmp(cap_dir_/"present.bmp",bb.w,bb.h,bgra);
                LOGR("PC Vulkan capture: displayed %ux%u",bb.w,bb.h);
            }
        }
        if(shoot)photo::Saved(saved);
        if(readback.buffer)Retire(readback);
    }''')
    anchor='        StartCapture();\n    }\n    if (lost_) return;\n    ShowFrame(t);'
    v=one(v,anchor,'''        StartCapture();
        if(cap_ && can_capture_ && std::getenv("GAMMA_QA_MUTE") && !std::getenv("GAMMA_CAPTURE_FULL")){
            std::fclose(cap_);cap_=nullptr;capture_swap_=true;
        }
    }
    if (lost_) return;
    ShowFrame(t);''')
    anchor='    if (texturedumper::Update()) ReleasePackTextures();'
    v=one(v,anchor,anchor+'''
    // Freeflight needs new title draws. Only the awards panel holds a frame.
    if(gamma_awards::Active()&&!lost_.load()){
        const HWND window=static_cast<HWND>(app::Window());
        audio::SetPaused(true);
        kernel::HoldGuestTime(true);
        while(gamma_awards::Active()&&!lost_.load()&&IsWindow(window)){
            std::this_thread::sleep_for(std::chrono::milliseconds(16));
            if(!gamma_awards::Active()||!IsWindow(window))break;
            if(IsIconic(window))continue;
            ShowFrame(t);
            if(lost_)break;
            ++frame_;
            if(!RecycleFrame(CurrentFrame())||!Begin())break;
        }
        kernel::HoldGuestTime(false);
        audio::SetPaused(false);
        if(lost_.load()||!IsWindow(window)){photo::Reset();gamma_awards::Reset();}
        fps_start_=std::chrono::steady_clock::now();fps_frames_=0;
    }
    scene_composite_.store(false,std::memory_order_relaxed);
    if(lost_)return;''')
    return v


