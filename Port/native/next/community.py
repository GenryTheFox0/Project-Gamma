"""Final integration pass for the Beta 4 PC host, after selecting renderers and UI."""
from pathlib import Path

def adapt(here,jobs,source,put,one):
    header = source(here/'next/community_view.hpp').replace('#pragma once','')
    header+="""
namespace gamma_view {
extern float mipDetail;
extern int effects;
}
"""
    for api in ('d3d12','d3d11','vulkan'):
        job='gpu/'+api
        code=source(jobs[job])
        code=one(code,'    float aspect = app::Widescreen() ? 16.0f / 9.0f : 4.0f / 3.0f;',
            '''    float aspect=gamma_view::scanout(app::Widescreen(),swap_w_,swap_h_);
    if(std::getenv("GAMMA_QA_MUTE")){
        static unsigned prevW=0,prevH=0;
        if(prevW!=swap_w_||prevH!=swap_h_){
            LOGR("PC viewport %ux%u ratio=%.6f",unsigned(swap_w_),unsigned(swap_h_),double(aspect));
            prevW=swap_w_;prevH=swap_h_;
        }
    }''')
        code=one(code,"material ? 0.375f : 0.0f","material ? gamma_view::mipDetail : 0.0f")
        code=one(code,'LOGR("G3 native material filter: DXT mips, bias -0.375");',
                 'LOGR("PC material detail: DXT bias %.3f",double(-gamma_view::mipDetail));')
        code=one(code,"float4 EotCubic(float2 texel, float2 size) {",
                 source(here/"next/community_fx.hlsl")+"\nfloat4 EotCubic(float2 texel, float2 size) {")
        token="else c=img.SampleLevel(ls,i.uv/size,0);" if api=="d3d11" else "else c=img.SampleLevel(ls, i.uv / size, 0);"
        code=one(code,token,token+"\n    [branch] if(photoOptions.w>0.5) c.rgb=GammaDisplayFX(c.rgb,i.uv,size,photoOptions.w);")
        key="display_" if api=="d3d12" else "c"
        code=one(code,key+".photo[0]=0.f;",key+".photo[0]=0.f;"+key+".photo[3]=float(gamma_view::effects);")
        jobs[job]=put('community_'+api+'.cpp',header+'\n'+code)
    code=source(jobs['+camera_hook'])
    code=one(code,'    Pose desired=original;', '''    // Camera data is a temporary scene copy. Tighten the horizontal
    // projection only when the output viewport actually uses 16:10.
    const float hScale=gamma_view::horizontal(value(c+projectionOffset),value(c+projectionOffset+20));
    if(hScale!=1.f){
        ppc_stf32(c+projectionOffset,value(c+projectionOffset)*hScale);
        for(unsigned row=0;row<4;++row){
            auto* element=c+vpOffset+16*row;
            ppc_stf32(element,value(element)*hScale);
        }
        ppc_stf32(c+544,1.6f);
        if(qa){
            static std::atomic_flag seen=ATOMIC_FLAG_INIT;
            if(!seen.test_and_set())LOGR("PC world 16:10 scale=%.5f ratio=%.5f",double(hScale),
                  double(value(c+projectionOffset+20)/value(c+projectionOffset)));
        }
    }
    Pose desired=original;''')
    jobs['+camera_hook']=put('community_camera.cpp',header+'\n'+code)
    for k,key in (('+pc_host','host'),('+menu','menu'),('+awards','awards'),('+photo','photo')):
        code=source(jobs[k])
        if k=='+photo':
            code=one(code,'app::Widescreen()?16.f/9.f:4.f/3.f','float(gamma_view::ratio(app::Widescreen(),size.x,size.y))')
        else:
            code=one(code,'float aspect=wide?16.f/9.f:4.f/3.f;', 'float aspect=float(gamma_view::ratio(wide,width,height));')
        if k=='+pc_host':
            code=source(here/'next/community_input.hpp').replace('#pragma once','')+'\n'+code
            code='namespace gamma_view {float mipDetail=0.375f;int effects=0;}\n'+code
            code=one(code,'bool test=false;', 'bool test=false,rawCounts=true;\nint axisFloor=0;')
            code=one(code,'    Sensitivity(get(L"Sensitivity",150,25,400));','''    Sensitivity(get(L"Sensitivity",150,25,400));
    constexpr float bias[]={-0.75f,0.375f,0.875f};
    gamma_view::mipDetail=bias[get(L"TextureDetail",1,0,2)];
    gamma_view::effects=get(L"Bloom",0,0,3)+4*get(L"Sharpen",0,0,3)+16*get(L"EdgeAA",0,0,2);
    LOGR("PC materials bias %.3f post flags %d",double(-gamma_view::mipDetail),gamma_view::effects);
    pointer::confine=get(L"ConfineCursor",1)!=0;
    rawCounts=get(L"RawMouse",1)!=0;
    axisFloor=get(L"MouseFloor",0,0,12000);''')
            code=one(code,'    if(!photo::SuppressInput()&&!gamma_menu::MuteInput()&&!gamma_mouse::active()&&','''    const bool menuCursor=!look.load()||photo::Visible()||gamma_menu::Visible()||
         gamma_awards::Active()||gamma_mouse::active()||gamma_front_pointer::active();
    if(menuCursor && pointer::clipped)pointer::restore();
    if(!photo::SuppressInput()&&!gamma_menu::MuteInput()&&!gamma_mouse::active()&&''')
            code=one(code,'if(msg==WM_INPUT && !photo::SuppressInput()', 'if(msg==WM_INPUT && !menuCursor && !photo::SuppressInput()')
            code=one(code,'pointer::process(hwnd,msg,wp,lp,!look.load()||photo::Visible()||gamma_menu::Visible()||gamma_awards::Active())',
                     'pointer::process(hwnd,msg,wp,lp,menuCursor)')
            code=one(code,'    if(now-sample>=12 || !look.load()){','''    if(rawCounts){
        // Consume once at the title input boundary. Polling a controller separately
        // does not change the mouse accumulator or repeat the last delta.
        int mx=dx.exchange(0), my=dy.exchange(0);
        const int percent=sensitivity.load();
        const bool active=look.load()&&!gamma_front_pointer::active();
        rx=active?gamma_look::axis(mx,percent,axisFloor):0;
        ry=active?-gamma_look::axis(my,percent,axisFloor):0;
        sample=now;
    }else if(now-sample>=12 || !look.load()){''')
        jobs[k]=put('community_'+key+'.cpp','#include "next/community_view.hpp"\n'+code)

    # Real hardware output choices are filtered through EnumDisplaySettings.
    for k,n in (('app/main','main'),('+settings','settings'),('+menu','menu')):
        code=source(jobs[k])
        if 'constexpr Size sizes[]=' in code:
            code=one(code,'{7680,4320}};', '{7680,4320},{1280,800},{1440,900},{1680,1050},{1920,1200},{2560,1600},{2880,1800},{3200,2000},{3840,2400}};')
        if k=='app/main':
            code=one(code,'    LONG_PTR visible = IsWindowVisible(g_hwnd)', '''    if(std::getenv("GAMMA_QA_MUTE")&&std::getenv("GAMMA_QA_PANEL")){
        // Hidden QA uses a client-sized window and never changes the desktop mode.
        s.display_mode=DisplayMode::Windowed;
        out.width=1280;out.height=800;
    }
    LONG_PTR visible = IsWindowVisible(g_hwnd)''')
        jobs[k]=put('panel_'+n+'.cpp',code)

    code=source(jobs['+client'])
    code=one(code,'    using namespace std::chrono_literals;\n    for (;;) {','''    using namespace std::chrono_literals;
    unsigned target=kQueue, stalls=0, healthy=0;
    bool primed=false;
    for (;;) {''')
    code=one(code,'            if (audio::QueuedBuffers() < kQueue) {','''            const auto queued=audio::QueuedBuffers();
            // The ring has 16 slots. Give streamed voices up to 32 ms of extra
            // room only after a real underrun, and decay after stable playback.
            if(queued>=kQueue)primed=true;
            if(primed && queued==0){
                target=target<12?target+2:12;
                primed=false;healthy=0;
                if(++stalls<=4||stalls%64==0)
                    LOGR("PCM queue empty count=%u packets=%u target=%u",stalls,client->packets,target);
            }
            if(queued>=target && target>kQueue && ++healthy>=3000){
                --target;healthy=0;
            }
            if (queued < target) {''')
    code=one(code,'if(audio::QueuedBuffers()>=kQueue)audio::WaitPlayback();','if(audio::QueuedBuffers()>=target)audio::WaitPlayback();')
    jobs['+client']=put('community_audio.cpp',code)
    print('Community: 16:10 camera + three presenters, raw mouse, guarded cursor, adaptive PCM queue',flush=True)
