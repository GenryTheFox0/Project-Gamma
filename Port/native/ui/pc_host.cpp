#include "coop/settings.h"
#include "awards.h"
#include "coop/photo.h"
#include "paths.h"
#include "mods.hpp"
#include "pc_host.h"
#include "mouse.hpp"
#include "frontend_pointer.hpp"
#include "window_cursor.hpp"
#include "win_actions.h"
#include "desktop_bindings.h"
#include "core/log.h"
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <cstdlib>
#include <mutex>

namespace gamma_pc {
namespace {
std::atomic<bool> use_keys{true}, look{true};
std::atomic<int> sensitivity{150}, dx{0}, dy{0};
std::mutex poll_lock;
std::filesystem::path profile;
bool test=false;
DesktopKeys keyboard;
thread_local bool sample=false;
bool down(unsigned key){return keyboard.down(key,true);}

}
void ClearKeys(){keyboard.release();dx=0;dy=0;}
input::Pad ReadControls(int port){
    sample=true;
    auto p=input::Poll(port);
    sample=false;
    return p;
}
const wchar_t* Profile() {return profile.c_str();}
bool Sensitivity(int value) {sensitivity.store(std::clamp(value,25,400)); return true;}
bool IsMouseLookActive() {return look.load();}
void SetMouseLookActive(bool value) {
    look.store(value);ClearKeys();
    if (!test) if(auto w=static_cast<HWND>(app::Window())) PostMessageW(w,pointer::refresh,0,0);
}

void Init() {
    test=std::getenv("GAMMA_QA_MUTE")!=nullptr;
    profile=gamma_paths::profile();
    if(gamma_paths::installed()){
        const auto root=gamma_paths::home();
        const auto mods=root/L"Mods";
        gamma_mods::Pin base(mods,true);
        if(base)for(const auto& id:gamma_mods::enabled(root)){
            const auto mod=mods/id;
            gamma_mods::Pin parent(mod,true);
            if(!parent)continue;
            gamma_mods::Pin ui(mod/L"ui",true);
            if(!ui)continue;
            for(bool title:{false,true}){
                const auto asset=mod/L"ui"/(title?L"Title.png":L"Loading.png");
                gamma_mods::Pin file(asset,false);
                LARGE_INTEGER bytes{};
                if(file && GetFileSizeEx(file.get(),&bytes) && bytes.QuadPart>0 && bytes.QuadPart<=(64ll<<20)){
                    if(!_wputenv_s(title?L"GAMMA_UI_TITLE":L"GAMMA_UI_LOADING",asset.c_str()))
                        LOGR("PC mod %s mounted %s",id.c_str(),title?"Title.png":"Loading.png");
                }
            }
        }
    }
    auto get=[](const wchar_t* name,int def,int lo=0,int hi=1){
        return std::clamp(int(GetPrivateProfileIntW(L"PC",name,def,Profile())),lo,hi);
    };
    const int gameLang=get(L"GameLanguage",get(L"Russian",1),0,2);
    // The Russian text patch only fits the USA archives. A Europe installation has no translated copy.
    const bool noRussian=gamma_paths::installed() && !std::filesystem::exists(gamma_paths::home()/L"RU_Game");
    if(gameLang==1 && noRussian)LOGR("GAMMA PC: no Russian game data, using English");
    bool ru=gameLang==1 && !noRussian;
    _putenv_s("GAMMA_ENGLISH",ru?"":"1");
    auto& s=app::Get();
    s.language=gameLang==2?app::kFrench:app::kEnglish;
    gamma_menu::Init();
    const int mode=get(L"VideoMode",1,0,7);
    constexpr uint32_t modes[][3]={
        {1280,720,100},{1920,1080,100},{2560,1440,100},{1280,720,75},
        {1280,720,67},{1280,720,50},{800,600,100},{1024,768,100}
    };
    s.width=modes[mode][0];
    s.height=modes[mode][1];
    s.render_percent=modes[mode][2];
    s.fps_cap=get(L"TargetFPS",60,30,60)==60?60:30;
    s.vsync=get(L"Vsync",1)!=0;
    s.aniso=std::array<uint32_t,3>{0,4,16}[get(L"FilterMode",2,0,2)];
    s.display_mode=get(L"Fullscreen",0)?app::DisplayMode::Borderless:app::DisplayMode::Windowed;
    s.renderer=app::Renderer::D3D12;
    s.pause_on_focus_loss=!test;
    Sensitivity(get(L"Sensitivity",150,25,400));
    LOGR("GAMMA PC %ux%u target %u Hz filter=%u Russian=%d",s.width,s.height,s.fps_cap,s.aniso,int(ru));
}
void Window(void* ptr) {
    if(test) return;
    RAWINPUTDEVICE dev{0x01,0x02,0,static_cast<HWND>(ptr)};
    PostMessageW(static_cast<HWND>(ptr),pointer::refresh,0,0);
    if (!RegisterRawInputDevices(&dev,1,sizeof(dev))) LOGR("G3 mouse unavailable: %lu",GetLastError());
}
bool Message(void* ptr,uint32_t msg,uintptr_t wp,intptr_t lp,intptr_t* result) {
    if(test) return false;
    HWND hwnd=static_cast<HWND>(ptr);
    if(msg==WM_KILLFOCUS || (msg==WM_ACTIVATEAPP&&!wp)) ClearKeys();
    if(!photo::SuppressInput()&&!gamma_menu::MuteInput()&&!gamma_mouse::active()&&
       gamma_front_pointer::post(hwnd,msg,wp,lp,app::Widescreen())){*result=0;return true;}
    if(!photo::SuppressInput()&&!gamma_menu::MuteInput() && !(gamma_mouse::active() && msg>=WM_MOUSEFIRST && msg<=WM_MOUSELAST))
        keyboard.window(msg,wp,lp);
    if(msg==WM_INPUT && !photo::SuppressInput()&&!gamma_menu::MuteInput() && look.load() && hwnd==GetForegroundWindow()) {
        RAWINPUT data{};
        UINT len=sizeof(data);
        if (GetRawInputData(reinterpret_cast<HRAWINPUT>(lp),RID_INPUT,&data,&len,sizeof(data.header))==sizeof(data) &&
            data.header.dwType==RIM_TYPEMOUSE && !(data.data.mouse.usFlags & MOUSE_MOVE_ABSOLUTE)) {
            dx.fetch_add(data.data.mouse.lLastX);
            dy.fetch_add(data.data.mouse.lLastY);
        }
    }
    if(pointer::process(hwnd,msg,wp,lp,!look.load()||photo::Visible()||gamma_menu::Visible()||gamma_awards::Active())){*result=TRUE;return true;}
    if(gamma_mouse::post(hwnd,msg,wp,lp,app::Widescreen())){*result=0;return true;}
    return false;
}

void Pad(int port,input::Pad& p) {
    if(port!=0||test)return;
    p.connected=true;
    if(!sample)return;
    if(photo::SuppressInput()||gamma_menu::MuteInput()){
        dx=0;dy=0;
        bool connected=p.connected;p={};p.connected=connected;return;
    }
    if (p.buttons || p.left_trigger>32 || p.right_trigger>32 || std::abs(int(p.lx))>10240 || std::abs(int(p.rx))>10240) use_keys=false;
    HWND hwnd=static_cast<HWND>(app::Window());
    if(!hwnd || GetForegroundWindow()!=hwnd){p={};p.connected=true;return;}
    std::lock_guard guard(poll_lock);
    uint16_t b=0;
    using namespace input;
    auto hit=[&](int i){return down(gamma_keys::get(i));};
    if(down(VK_ESCAPE)) b|=kStart;
    if(down(VK_TAB)) b|=kBack;
    if(down(VK_RETURN)) b|=kA;
    if(down(VK_BACK)) b|=kB;
    if(down(VK_UP)) b|=kDpadUp;
    if(down(VK_DOWN)) b|=kDpadDown;
    if(down(VK_LEFT)) b|=kDpadLeft;
    if(down(VK_RIGHT)) b|=kDpadRight;
    if(down('K')||down(VK_MBUTTON)) b|=kRightThumb;
    if(gamma_mouse::active()){
        if(down(VK_SPACE))b|=kA;
        if(down('1'))b|=kLeftShoulder;
        if(down('3'))b|=kRightShoulder;
        p.buttons|=b;
        if(b)use_keys=true;
        return;
    }
    if(hit(4))b|=kA;
    if(hit(5))b|=kX;
    if(hit(6))b|=kB;
    if(hit(7))b|=kY;
    if(hit(8))b|=kB;
    if(hit(11))b|=kLeftShoulder;
    if(hit(12))b|=kRightShoulder;
    if(hit(13))b|=kLeftThumb;
    p.buttons|=b;
    bool lt=hit(9),rt=hit(10);
    if(lt) p.left_trigger=255;
    if(rt) p.right_trigger=255;
    int x=int(hit(3))-int(hit(2)), y=int(hit(0))-int(hit(1));
    int speed=(x&&y)?23170:32767;
    if(x||y){p.lx=int16_t(x*speed);p.ly=int16_t(y*speed);}
    static ULONGLONG sample=0;
    static int rx=0,ry=0;
    if(GetTickCount64()-sample>=100)rx=ry=0;
    auto now=GetTickCount64();
    if(now-sample>=12 || !look.load()){
        int mx=dx.exchange(0), my=dy.exchange(0);
        const double gain=std::clamp(sensitivity.load(),25,400)*7.0;
        rx=look.load()?int(std::clamp(double(mx)*gain,-32767.,32767.)):0;
        ry=look.load()?int(std::clamp(-double(my)*gain,-32767.,32767.)):0;
        sample=now;
    }
    const int hx=int(down('L'))-int(down('J')),hy=int(down('I'))-int(down('M'));
    if(rx||hx) p.rx=int16_t(hx?32767*hx:rx);
    if(ry||hy) p.ry=int16_t(hy?32767*hy:ry);
    if(x||y||b||lt||rt||rx||ry||hx||hy)use_keys=true;
}
} // namespace gamma_pc
extern "C" int GammaUseKeys(){return int(gamma_pc::use_keys.load());}
