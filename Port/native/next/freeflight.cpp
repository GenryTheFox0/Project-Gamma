// Input and position live only in the PC photo session. No write to
// the player or to the game's persistent camera controller is needed.
#include "next/freeflight.h"
#include "next/camera_pose.h"
#include "coop/photo.h"
#include "app/app.h"
#include "core/input.h"
#include "core/log.h"
#include <algorithm>
#include <array>
#include <atomic>
#include <cmath>
#include <mutex>
#include <chrono>
#include <cstdlib>
#ifndef NOMINMAX
#define NOMINMAX
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
namespace gamma_camera {
namespace {
using Clock=std::chrono::steady_clock;
constexpr float limit=1.55334f;
const bool qa=std::getenv("GAMMA_QA_MUTE")!=nullptr;
struct Session {
    bool active=false,linked=false,fly=true,aim=false;
    Pose initial{},eye{};
    float yaw=0,pitch=0,roll=0,mouseX=0,mouseY=0,speed=10.f;
    float dragX=0,dragY=0;
    uint64_t rawTime=0;
    std::array<bool,256> held{};
    std::array<float,3> velocity{};
    Clock::time_point last{};
};
Session s;
std::mutex guard;
void clearMotion(){
    s.held={};s.velocity={};s.aim=false;
    s.mouseX=s.mouseY=0;
}
void home(){
    s.eye=s.initial;
    s.pitch=std::asin(std::clamp(s.eye.forward[1],-1.f,1.f));
    s.yaw=std::atan2(s.eye.forward[0],-s.eye.forward[2]);
    float sinR=s.eye.right[1];
    float cosR=s.eye.up[1];
    s.roll=std::atan2(sinR,cosR);
    clearMotion();
    s.last=Clock::now();
}
void orient(){
    float c=std::cos(s.yaw), d=std::sin(s.yaw);
    float h=std::sin(s.pitch), f=std::cos(s.pitch);
    float a=std::cos(s.roll), b=std::sin(s.roll);
    float right[]{c,0,d};
    float up[]{-d*h,f,c*h};
    float forward[]{d*f,h,-c*f};
    for(int k=0;k<3;k++){
        s.eye.forward[k]=forward[k];
        s.eye.right[k]=a*right[k]+b*up[k];
        s.eye.up[k]=a*up[k]-b*right[k];
    }
}
float stick(int x){
    constexpr float dead=6300.f;
    auto m=std::max(0.f,(float(std::abs(x))-dead)/(32767.f-dead));
    return std::copysign(m*m,float(x));
}
}
void start(){
    std::lock_guard g(guard);
    s=Session{};s.active=true;s.last=Clock::now();
}
void stop(){std::lock_guard g(guard);s=Session{};}
void recenter(){std::lock_guard g(guard);if(s.linked)home();}
void switchPanel(){std::lock_guard g(guard);clearMotion();s.fly=!s.fly;}
bool holdWorld(){return photo::Active();}
Indicator status(){
    std::lock_guard g(guard);
    return {s.linked,s.fly,s.aim,s.speed,s.linked?s.eye.position[1]-s.initial.position[1]:0.f};
}
bool overridePose(const Pose& original,Pose& desired){
    if(!photo::Active())return false;
    std::lock_guard g(guard);
    if(!s.active)return false;
    if(!s.linked){
        s.initial=original;s.linked=true;home();
        if(qa)LOGR("PC camera controls: acquired %.3f %.3f %.3f",double(s.eye.position[0]),double(s.eye.position[1]),double(s.eye.position[2]));
    }
    desired=s.eye;
    return true;
}
bool message(uint32_t msg,uintptr_t wp,intptr_t lp){
    if(!photo::Active())return false;
    if(msg==WM_KILLFOCUS||(msg==WM_ACTIVATEAPP&&!wp)||msg==WM_CANCELMODE){
        std::lock_guard g(guard);clearMotion();return false;
    }
    const bool key=msg==WM_KEYDOWN||msg==WM_KEYUP;
    const bool once=(uintptr_t(lp)&(1ull<<30))==0;
    if(key&&wp=='F'){
        if(msg==WM_KEYDOWN&&once)switchPanel();
        return true;
    }
    if(key&&wp=='R'&&msg==WM_KEYDOWN&&once)recenter();
    std::lock_guard g(guard);
    if(!s.fly)return false;
    if(key&&wp<256){
        switch(wp){
        case 'W':case 'A':case 'S':case 'D':case 'Q':case 'E':
        case 'Z':case 'X':case VK_LEFT:case VK_RIGHT:case VK_UP:case VK_DOWN:
        case VK_SHIFT:case VK_CONTROL:
            s.held[wp]=msg==WM_KEYDOWN;return true;
        }
    }
    if(msg==WM_RBUTTONDOWN || msg==WM_RBUTTONDBLCLK){
        s.aim=true;s.rawTime=0;
        s.dragX=float(short(LOWORD(lp)));s.dragY=float(short(HIWORD(lp)));return true;
    }
    if(msg==WM_RBUTTONUP){s.aim=false;return true;}
    if(msg==WM_INPUT&&s.aim){
        RAWINPUT packet{};UINT bytes=sizeof(packet);
        if(GetRawInputData(reinterpret_cast<HRAWINPUT>(lp),RID_INPUT,&packet,&bytes,sizeof(RAWINPUTHEADER))==sizeof(packet)
          &&packet.header.dwType==RIM_TYPEMOUSE&&!(packet.data.mouse.usFlags&MOUSE_MOVE_ABSOLUTE)){
            s.mouseX+=float(packet.data.mouse.lLastX);
            s.mouseY+=float(packet.data.mouse.lLastY);s.rawTime=GetTickCount64();
        }
        // Keep the normal WM_INPUT cleanup path in the window procedure.
        return false;
    }
    if(msg==WM_MOUSEMOVE&&s.aim){
        if(!(wp&MK_RBUTTON)){s.aim=false;return false;}
        float x=float(short(LOWORD(lp))),y=float(short(HIWORD(lp)));
        if(!s.rawTime||GetTickCount64()-s.rawTime>80){s.mouseX+=x-s.dragX;s.mouseY+=y-s.dragY;}
        s.dragX=x;s.dragY=y;
        return true;
    }
    return false;
}
void tick(){
    if(!photo::Active())return;
    bool focused=qa||GetForegroundWindow()==static_cast<HWND>(app::Window());
    input::Pad pad{};
    if(!qa&&focused)pad=input::Poll(0);
    std::lock_guard g(guard);
    const auto now=Clock::now();
    const float dt=std::clamp(std::chrono::duration<float>(now-s.last).count(),0.f,.06667f);
    s.last=now;
    if(!s.active||!s.linked||!s.fly||!focused)return;
    const auto axis=[](int a,int b){return float(int(s.held[a])-int(s.held[b]));};
    const float dyaw=dt*(axis(VK_RIGHT,VK_LEFT)*1.5f+stick(pad.rx)*2.1f)+s.mouseX*.00235f;
    const float dpitch=dt*(axis(VK_UP,VK_DOWN)*1.25f+stick(pad.ry)*1.6f)-s.mouseY*.00235f;
    const float droll=dt*axis('X','Z')*.86f;
    s.mouseX=s.mouseY=0;
    if(dyaw||dpitch||droll){
        s.yaw=std::remainder(s.yaw+dyaw,6.28318531f);
        s.pitch=std::clamp(s.pitch+dpitch,-limit,limit);
        s.roll=std::remainder(s.roll+droll,6.28318531f);
        orient();
    }
    const float motion=axis('W','S')+stick(pad.ly);
    const float side=axis('D','A')+stick(pad.lx);
    const float lift=axis('E','Q')+(float(pad.right_trigger)-float(pad.left_trigger))/255.f;
    s.speed=(s.held[VK_CONTROL]||pad.buttons&input::kLeftShoulder)?1.65f:
         (s.held[VK_SHIFT]||pad.buttons&input::kRightShoulder)?55.f:10.f;
    float intent[3];float len=0;
    for(int i=0;i<3;i++){
        intent[i]=s.eye.forward[i]*motion+s.eye.right[i]*side+(i==1?lift:0.f);
        len+=intent[i]*intent[i];
    }
    const float rate=s.speed/std::max(1.f,std::sqrt(len)),blend=1.f-std::exp(-dt*24.f);
    float radius=0;
    for(int i=0;i<3;i++){
        float& v=s.velocity[i];
        v+=(rate*intent[i]-v)*blend;
        if(std::abs(v)<.0008f)v=0;
        s.eye.position[i]+=v*dt;
        const float delta=s.eye.position[i]-s.initial.position[i];radius+=delta*delta;
    }
    // Preserve finite world matrices if the player holds a key for minutes.
    if(radius>1.0e6f){
        float factor=1000.f/std::sqrt(radius);
        for(int i=0;i<3;i++)s.eye.position[i]=s.initial.position[i]+(s.eye.position[i]-s.initial.position[i])*factor;
    }
}
} // namespace gamma_camera