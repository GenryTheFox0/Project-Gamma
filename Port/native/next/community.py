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
        code=one(code,token,token+"\n    const bool enlarged=abs(ddx(i.uv.x))<0.99&&photoOptions.y<=0.5;"
                 "\n    [branch] if(photoOptions.w>63.5&&enlarged) c.rgb=GammaUpscale(i.uv,size);"
                 "\n    [branch] if(photoOptions.w>0.5) c.rgb=GammaDisplayFX(c.rgb,i.uv,size,photoOptions.w);")
        key="display_" if api=="d3d12" else "c"
        code=one(code,key+".photo[0]=0.f;",key+".photo[0]=0.f;"+key+".photo[3]=float(gamma_view::effects);")
        if api=='vulkan':
            old="""    if (Latch(binds_.viewport, vp)) vkCmdSetViewport(cmd, 0, 1, &vp);
    RECT sr = HostRect(GuestScissor(s, b.w, b.h), b.scale);"""
            code=one(code,old,"""    RECT sr = HostRect(GuestScissor(s, b.w, b.h), b.scale);
    gamma_view::center(s,b.w,vp.x,vp.width,sr);
    if (Latch(binds_.viewport, vp)) vkCmdSetViewport(cmd, 0, 1, &vp);""")
        else:
            old='    '+('D3D12_RECT' if api=='d3d12' else 'RECT')+' sc = HostRect(GuestScissor(s, bound.w, bound.h), bound.scale);'
            code=one(code,old,old+'\n    gamma_view::center(s,bound.w,vp.TopLeftX,vp.Width,sc);')
        if api=='d3d12':
            mark='    gamma_view::center(s,bound.w,vp.TopLeftX,vp.Width,sc);'
            code=one(code,mark,'''    // Also recognise equivalent bytecode variants from dynamic guest shader instances.
    gamma_view::center(s,bound.w,vp.TopLeftX,vp.Width,sc,
        k.ps==0xc9fd85e7633540cbull || k.ps==0x77897549b8358a56ull ||
        k.ps==0xad03d783eeb5a48full || k.ps==0x0b8cdf5ddca6f565ull ||
        (k.ps==0x21dbe2c5299228a3ull && a.prim==13));''')
        rect='D3D12_RECT' if api=='d3d12' else 'RECT'
        old='        '+rect+' host = HostRect(r, t->scale);'
        code=one(code,old,old+'''
        // The circular radar uses a separate partial depth/stencil clear
        // before any draw. Its old right edge would clip a centered radar.
        if(!whole&&(flags&kClearStencil)&&r.x1>=70&&r.x1<=82&&r.x2>=433&&r.x2<=445&&
           r.y1>=328&&r.y1<=340&&r.y2>=691&&r.y2<=703)
            gamma_view::radarClear(host,width,t->scale);''')
        old='    '+rect+' sc{0, 0, LONG(swap_w_), LONG(swap_h_)};'
        code=one(code,old,old+'\n    if(preset_view_<0)gamma_view::mapEdges(sc,swap_w_,swap_h_);')
        jobs[job]=put('community_'+api+'.cpp',header+'\n'+code)
    code=source(jobs['+camera_hook'])
    jobs['+camera_hook']=put('community_camera.cpp','#define GAMMA_VIEW_EMBEDDED\n'+header+'\n'+code)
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
    gamma_view::effects=get(L"Bloom",0,0,3)+4*get(L"Sharpen",0,0,3)+16*get(L"EdgeAA",0,0,2)+64*get(L"Upscaler",0,0,1);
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
        if k=='app/main':
            code=one(code,'    LONG_PTR visible = IsWindowVisible(g_hwnd)', '''    if(std::getenv("GAMMA_QA_MUTE")&&std::getenv("GAMMA_QA_PANEL")){
        // Hidden QA uses a client-sized window and never changes the desktop mode.
        s.display_mode=DisplayMode::Windowed;
        out.width=1280;out.height=800;
        const auto* panel=std::getenv("GAMMA_QA_PANEL");
        for(const auto& mode:gamma_screen::sizes){
            if(mode.w && (std::to_string(mode.w)+"x"+std::to_string(mode.h))==panel){
                out.width=mode.w;out.height=mode.h;break;
            }
        }
    }
    LONG_PTR visible = IsWindowVisible(g_hwnd)''')
            mark='    if (s.display_mode == DisplayMode::Windowed) {'
            code=one(code,mark,'''    if(std::getenv("GAMMA_QA_MUTE")&&std::getenv("GAMMA_QA_PANEL")){
        // QA: no framed window size limit and no physical monitor mode switch.
        SetWindowLongPtrW(g_hwnd,GWL_STYLE,WS_POPUP|visible);
        SetWindowPos(g_hwnd,nullptr,0,0,int(out.width),int(out.height),SWP_FRAMECHANGED|SWP_NOACTIVATE|SWP_NOZORDER);
        return;
    }
'''+mark)
            mark='LRESULT CALLBACK WndProc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp) {'
            code=one(code,mark,mark+'''
    if(msg==WM_GETMINMAXINFO&&lp&&std::getenv("GAMMA_QA_MUTE")&&std::getenv("GAMMA_QA_PANEL")){
        auto* m=reinterpret_cast<MINMAXINFO*>(lp);
        m->ptMaxTrackSize={8192,4608};m->ptMaxSize=m->ptMaxTrackSize;return 0;
    }''')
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
    print('Community: 16:10 and ultrawide + centered HUD + three presenters, raw mouse, guarded cursor, adaptive PCM queue',flush=True)
