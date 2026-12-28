from pathlib import Path
here=Path(__file__).parent
def photos(d12,host,entry,one):
    header='#include "coop/settings.h"\n#include "coop/photo.h"\n'
    entry=header+one(entry,'    .ui = nullptr,','    .ui = &photo::Render,')
    host=header+one(host,'    ImGui_ImplWin32_Init(app::g_hwnd);','''    photo::InitFonts();
    ImGui_ImplWin32_Init(app::g_hwnd);''')
    host=one(host,'    input::NoteKey(msg, wp, lp);','''    if(photo::Message(msg,wp,lp))return 1;
    input::NoteKey(msg, wp, lp);''')
    d12=one(d12,'#include <algorithm>',header+'#include "audio/xaudio2.h"\n#include "kernel/kernel.h"\n#include <algorithm>')
    d12=one(d12,'    uint4 display_ramp[64];','''    uint4 display_ramp[64];
    float4 photoGrade;
    float4 photoOptions;''')
    lib=(here/'coop/photo_pass.h').read_text(encoding='utf-8')
    lib=lib.split('kDisplayHlsl[]=R"(')[1].split(')";')[0]
    d12=one(d12,'float4 ps(O i) : SV_Target {',lib+'\nfloat4 ps(O i) : SV_Target {')
    d12=one(d12,'    float4 c = img.SampleLevel(ls, i.uv / size, 0);','''    float4 c;
    [branch] if(photoOptions.y>0.5)c=EotCubic(i.uv,size);
    else c=img.SampleLevel(ls, i.uv / size, 0);''')
    d12=one(d12,'    // depth is held reversed\n    c = opts.y','''#if FILTER
    if(photoOptions.x>0.5)c=EotGrade(c,i.uv,src_rect,photoGrade,photoOptions.z);
#endif
    // depth is held reversed
    c = opts.y''')
    d12=one(d12,'        uint32_t ramp[256];','''        uint32_t ramp[256];
        float grade[4];
        float photo[4];''')
    d12=one(d12,'sizeof(DisplayConstants)==1056','sizeof(DisplayConstants)==1088')
    d12=one(d12,'    display_.rect[3]=float(h);','''    display_.rect[3]=float(h);
    display_.rect[0]=display_.rect[1]=0.f;
    display_.photo[0]=0.f;
    if(photo::Active()){
        auto p=photo::Get();
        display_.rect[2]/=p.zoom;display_.rect[3]/=p.zoom;
        display_.rect[0]=(float(w)-display_.rect[2])*.5f*(1.f+p.panX);
        display_.rect[1]=(float(h)-display_.rect[3])*.5f*(1.f+p.panY);
        display_.grade[0]=p.ev;display_.grade[1]=p.contrast;display_.grade[2]=p.saturation;display_.grade[3]=p.warmth;
        display_.photo[0]=1.f;display_.photo[2]=p.vignette;
    }
    display_.photo[1]=photo::Active() && display_.rect[2]*1.01f<vw ? 1.f : 0.f;''')
    d12=one(d12,'    bool capture_swap_ = false;', '''    bool capture_swap_ = false;
    std::atomic<bool> scene_composite_{false};
    uint64_t clean_frame_=~0ull,clean_key_=0;''')
    d12=one(d12,'    if (!vs || (s.ps && !ps) || (!vs->info.fetches.empty() && !a.streams)) return;', '''    if (!vs || (s.ps && !ps) || (!vs->info.fetches.empty() && !a.streams)) return;
    if(s.ps && s.ps->hash==0x31ffdeda930c6278ull && s.vs->hash==0x8fbb49cb8e16e639ull)
        scene_composite_.store(true,std::memory_order_relaxed);''')
    d12=one(d12,'        if (dst.res) CopyResolve(*src, dst, r);','''        if (dst.res) CopyResolve(*src, dst, r);
        if(scene_composite_.exchange(false,std::memory_order_relaxed) && dst.res && dst.gamma_color &&
           ((w==1280 && h==720) || (!app::Widescreen() && w==640 && h==480)) &&
           r.rect.x1==0 && r.rect.y1==0 && r.rect.x2==int32_t(w) && r.rect.y2==int32_t(h)){
            clean_frame_=presents_;clean_key_=ResolvedKey(r.dst_base,src->key);
        }''')
    d12=one(d12,'    auto resolved = resolved_.find(ResolvedKey(t.base, 0));','''    auto resolved = resolved_.find(ResolvedKey(t.base, 0));
    if(photo::Active() && photo::Clean() && (clean_frame_==presents_ || (photo_loop_ && clean_frame_+1==presents_))){
        auto scene=resolved_.find(clean_key_);
        if(scene!=resolved_.end() && scene->second.res && scene->second.gamma_frame==clean_frame_)
            resolved=scene;
    }''')
    d12=one(d12,'    bool capture_swap_ = false;','    bool capture_swap_ = false,photo_loop_=false;')
    # Save the graded scene before ImGui. The readback is only on F5.
    ro=(here/'swap_readback.inc').read_text()
    ro=ro[ro.index('    if (capture_swap_)'):]
    ro=ro.replace('if (capture_swap_)','if (photo::Take())').replace('        capture_swap_=false;', '        bool saved=false;')
    pos=ro.index('                WriteBmp(')
    ro=ro[:pos]+'''                saved=photo::Store(pixels.data(),w,h);
            }
            Transition(back,bs,D3D12_RESOURCE_STATE_RENDER_TARGET);
            L().cl->OMSetRenderTargets(1,&rh,FALSE,nullptr);
        }
        photo::Saved(saved);
    }
'''
    d12=one(d12,'    RenderUi();\n    // QA must see',ro+'    RenderUi();\n    // QA must see')
    d12=one(d12,'    Begin();\n    ResumeOpenQuerySegments();\n\n    fps_frames_++;',
        '    Begin();\n    photo_loop_=true;\n'+(here/'photo_hold.inc').read_text()+'\n    photo_loop_=false;\n    scene_composite_.store(false); \n    ResumeOpenQuerySegments();\n\n    fps_frames_++;')
    entry=entry[:entry.rindex('};')]+'    .languages = {app::kEnglish,app::kFrench},\n};\n'
    from panel import panel
    return panel(d12,one),host,entry
