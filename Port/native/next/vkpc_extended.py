"""Vulkan ownership of GAMMA panel art, pause overlays and displayed screenshots."""
from source_edit import part
from renderer_text import (AWARD_MEMBERS,hold_frames,keep_clean_frame,photo_presets,render_awards,sample_cubic,
                           show_clean_frame,texture_members)

def panels(here,v,d12,source,one):
    anchor='#include "gpu/backend.h"'
    v=one(v,anchor,anchor+'''
#include "coop/photo.h"
#include "audio/xaudio2.h"
#include "kernel/kernel.h"
#include "xam/xam.h"
#include "awards.h"
#include "gamma_textures.h"''')
    v=texture_members(v,one)
    anchor='    std::unordered_map<uint64_t, Texture> gamma_images_;'
    v=one(v,anchor,anchor+'\n'+AWARD_MEMBERS+'''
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
    icon=part(d12,'uintptr_t D3D12Backend::AwardIcon(uint32_t image) {','    if(!tex.res)return 0;')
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
    v=render_awards(v,one)
    return v

def photo(here,v,d12,source,one):
    # Reuse the desktop grade and nine-tap cubic reconstruction verbatim.
    hlsl=part(d12,'#if FILTER\n// Four weights per axis.','float4 ps(O i) : SV_Target {')
    v=one(v,'float4 resolve(O i) : SV_Target {',hlsl+'float4 resolve(O i) : SV_Target {')
    v=one(v,'    uint4 display_ramp[64];','    uint4 display_ramp[64];\n    float4 photoGrade;\n    float4 photoOptions;')
    v=sample_cubic(v,one)
    anchor='    if(opts.x>1.0)c.rgb=float3(DisplayChannel(c.r,0),DisplayChannel(c.g,10),DisplayChannel(c.b,20));'
    v=one(v,anchor,anchor+'\n    if(photoOptions.x>0.5)c=EotGrade(c,i.uv,rect,photoGrade,photoOptions.z);')
    v=one(v,'    uint32_t ramp[256]{};','    uint32_t ramp[256]{};\n    float grade[4]{},photo[4]{};')
    setup=part(d12,'    display_.rect[0]=display_.rect[1]=0.f;','    D3D12_GPU_VIRTUAL_ADDRESS addr = UploadConstants(&display_,sizeof(display_));')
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
    v=one(v,anchor,anchor+keep_clean_frame('scene_composite_.exchange(false,std::memory_order_relaxed)','dst.img.image'))
    v=one(v,'    ci.imageUsage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT;','''    ci.imageUsage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT;
    can_capture_=bool(caps.supportedUsageFlags & VK_IMAGE_USAGE_TRANSFER_SRC_BIT);
    if(can_capture_)ci.imageUsage|=VK_IMAGE_USAGE_TRANSFER_SRC_BIT;''')
    anchor='    ClearSwapImage(bb);\n    auto resolved = resolved_.find(ResolvedKey(t.base, 0));'
    v=one(v,anchor,anchor+show_clean_frame('img.image'))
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
'''+photo_presets('img.image','View(view.img,VK_IMAGE_VIEW_TYPE_2D,kIdentitySwizzle),Swizzle(t)',',index')+'''    RenderUi(index);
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
'''+hold_frames('gamma_awards::Active()','''            ShowFrame(t);
            if(lost_)break;
            ++frame_;
            if(!RecycleFrame(CurrentFrame())||!Begin())break;
''','{photo::Reset();gamma_awards::Reset();}')+'''
    scene_composite_.store(false,std::memory_order_relaxed);
    if(lost_)return;''')
    return v


