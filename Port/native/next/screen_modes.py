"""Independent display mode selection and scene rendering resolution."""
def adapt(here,jobs,source,put,one):
    header='''#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <atomic>
#include <algorithm>
#include <iterator>
'''+source(here/'next/screen_modes.inc')+'\n'
    config=source(jobs['+settings'])
    config=one(config,'    val=session=read();','''    val=session=read();
    gamma_screen::refresh(nullptr);
    auto output=GetPrivateProfileIntW(L"PC",L"ScreenMode",0,gamma_pc::Profile());
    if(output<gamma_screen::count&&gamma_screen::available(int(output)))gamma_screen::selected=int(output);''')
    config=one(config,'    bool ok=true;','    bool ok=WritePrivateProfileStringW(L"PC",L"ScreenMode",to_wstring(gamma_screen::selected.load()).c_str(),tmp.c_str())!=FALSE;')
    config=one(config,'bool SelectProfile(int id){','''bool SelectOutput(int dir){
    std::lock_guard g(mutex);
    const auto old=val;
    const auto mode=gamma_screen::selected.load();
    const int next=gamma_screen::next(val[2]?mode:-1,dir);
    val[2]=next>=0;
    gamma_screen::selected=next>0?next:0;
    if(!commit(old,bindings)){gamma_screen::selected=mode;return false;}
    if(old[2]==val[2])app::ApplyDisplay();
    return true;
}
bool SelectProfile(int id){''')
    jobs['+settings']=put('pc_screen_settings.cpp',header+config)
    main=source(jobs['app/main'])
    main=one(main,'    Mode out = Output();','''    gamma_screen::refresh(mi.szDevice);
    const int requested=gamma_screen::selected.load();
    if(gamma_menu::Fullscreen()&&gamma_screen::explicitMode()&&!std::getenv("GAMMA_QA_MUTE")){
        s.width=gamma_screen::sizes[requested].w;
        s.height=gamma_screen::sizes[requested].h;
        s.display_mode=DisplayMode::Fullscreen;
    }
    Mode out = Output();''')
    a=main.index('        DEVMODEW dm{};',main.index('void ApplyNow()'))
    b=main.index('        GetMonitorInfoW(mon, &mi);',a)
    main=main[:a]+'''        g_mode_changed=gamma_screen::apply(mi.szDevice,requested);
        if(!g_mode_changed){
            LOGR("PC output unavailable: %ux%u, using desktop",s.width,s.height);
            gamma_screen::selected=0;
        }
'''+main[b:]
    main=one(main,'Get().display_mode == DisplayMode::Fullscreen && Get().width && Get().height && !g_mode_changed',
                   'gamma_menu::Fullscreen() && gamma_screen::explicitMode() && !g_mode_changed')
    jobs['app/main']=put('pc_screen_main.cpp',header+main)
    menu=source(jobs['+menu'])
    menu=one(menu,'    if(tab==0&&row==2&&accept){','''    if(tab==0&&row==1){
        if(!gamma_menu::SelectOutput(dir))notify(1);
        return;
    }
    if(tab==0&&row==2&&accept){''')
    menu=one(menu,'        row(0,"Resolution","Разрешение",mode[std::clamp(v[3],0,7)]);',
                  '        row(0,"3D resolution","Разрешение 3D",mode[std::clamp(v[3],0,7)]);')
    menu=one(menu,'        row(1,"Display","Режим экрана",uiText(v[2]?native("Во весь экран","Fullscreen"):native("Оконный","Windowed")));','''        auto m=gamma_screen::selected.load();
        const auto output=gamma_screen::sizes[gamma_screen::available(m)?m:0];
        row(1,"Screen","Экран",!v[2]?uiText(native("Оконный","Windowed")):
            output.w?std::to_string(output.w)+" x "+std::to_string(output.h):uiText(native("Во весь экран","Fullscreen")));''')
    jobs['+menu']=put('pc_screen_menu.cpp',header+'namespace gamma_menu {bool SelectOutput(int);}\n'+menu)
