#pragma once
#include <windows.h>
#include <windowsx.h>
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <mutex>
#include <chrono>
#include <cstdlib>
#include "app/app.h"
#include "core/log.h"
#include "next/community_view.hpp"

namespace gamma_map {
enum class Page : unsigned {closed, status, map};
inline std::atomic<Page> current{Page::closed};
constexpr UINT refresh=WM_APP+0x4B;
inline bool active(){return current.load()!=Page::closed;}
inline bool qa(){static const bool on=std::getenv("GAMMA_QA_MUTE")&&std::getenv("GAMMA_QA_MAP");return on;}
using Clock=std::chrono::steady_clock;
struct Commands{
    double x=0,y=0;
    int wheel=0,zoom=0;
    unsigned short key=0;
    ULONGLONG until=0,keyUntil=0;
    int16_t ax=0,ay=0;
    Clock::time_point last{};
};
inline Commands cmd;
inline std::mutex lock;
inline std::atomic<unsigned> generation{0};
inline void select(Page mode) {
    if(mode==current.load())return;
    {std::lock_guard guard(lock);cmd={};generation++;current.store(mode);gamma_view::mapOpen.store(mode==Page::map);}
    if(qa())LOGR("Map control page=%u",unsigned(mode));
    if(auto w=static_cast<HWND>(app::Window()))PostMessageW(w,refresh,0,0);
}
inline bool post(HWND w,UINT msg,WPARAM wp,LPARAM lp) {
    // All pointer coordinates and capture belong to the window thread.
    static thread_local bool dragging=false,owns=false;
    static thread_local POINT last{};
    static thread_local unsigned epoch=0;
    auto stop=[&](){
        bool release=owns;dragging=owns=false;
        if(release&&GetCapture()==w)ReleaseCapture();
    };
    unsigned phase=generation.load();
    if(epoch!=phase){epoch=phase;stop();}
    const auto page=current.load();
    if(page==Page::closed)return false;
    if(msg==WM_KILLFOCUS||msg==WM_DESTROY||msg==WM_CANCELMODE||
       (msg==WM_ACTIVATEAPP&&!wp)||msg==WM_CAPTURECHANGED){
        if(msg==WM_CAPTURECHANGED){dragging=owns=false;return false;}
        stop();std::lock_guard guard(lock);cmd={};return false;
    }
    if(!qa()&&GetForegroundWindow()!=w)return false;
    if(msg!=WM_LBUTTONDOWN&&msg!=WM_LBUTTONUP&&msg!=WM_LBUTTONDBLCLK&&msg!=WM_MOUSEMOVE&&
       msg!=WM_RBUTTONDOWN&&msg!=WM_RBUTTONUP&&msg!=WM_MOUSEWHEEL)return false;
    RECT rc{};
    if(!GetClientRect(w,&rc)||rc.right<2||rc.bottom<2)return false;
    double aspect=gamma_view::ratio(app::Widescreen(),rc.right,rc.bottom);
    double width=std::min(double(rc.right),rc.bottom*aspect),height=width/aspect;
    POINT pt{GET_X_LPARAM(lp),GET_Y_LPARAM(lp)};
    double x=(pt.x-(rc.right-width)*.5)*1280./width,y=(pt.y-(rc.bottom-height)*.5)*720./height;
    if(msg==WM_LBUTTONUP){stop();return true;}
    if(msg==WM_RBUTTONUP)return true;
    if(msg==WM_MOUSEMOVE){
        if(!dragging)return false;
        if(!(wp&MK_LBUTTON)){stop();return true;}
        std::lock_guard guard(lock);
        if(phase==generation.load()&&page==Page::map){
            cmd.x=std::clamp(cmd.x+double(pt.x-last.x)*1280./width,-180.,180.);
            cmd.y=std::clamp(cmd.y+double(pt.y-last.y)*720./height,-180.,180.);
        }
        last=pt;return true;
    }
    if(msg==WM_MOUSEWHEEL){
        if(page!=Page::map)return false;
        std::lock_guard guard(lock);
        cmd.wheel+=GET_WHEEL_DELTA_WPARAM(wp);
        int steps=cmd.wheel/WHEEL_DELTA;cmd.wheel%=WHEEL_DELTA;
        if(steps){
            auto now=GetTickCount64();
            int dir=steps>0?1:-1;
            cmd.until=std::min(now+650,(dir==cmd.zoom?std::max(now,cmd.until):now)+160ull*std::abs(steps));
            cmd.zoom=dir;
            if(qa())LOGR("Map wheel direction=%d",dir);
        }
        return true;
    }
    auto send=[&](unsigned short code){
        stop();std::lock_guard guard(lock);cmd.key=code;cmd.keyUntil=GetTickCount64()+92;
        if(qa())LOGR("Map click button=%04X",unsigned(code));
    };
    if(msg==WM_RBUTTONDOWN){send(0x2000);return true;}
    if(y>=28&&y<=88){
        if(x>90&&x<425)send(0x0100);
        else if(x>845&&x<1195)send(0x0200);
        return true;
    }
    if(page==Page::status)return false;
    if(y>582&&y<652){
        if(x>75&&x<175)send(0x0004);
        else if(x>1105&&x<1205)send(0x0008);
        return true;
    }
    if(y>=652){if(x<290)send(0x2000);return true;}
    if(x>=0&&x<1280&&y>=88&&y<=582){
        last=pt;dragging=true;
        if(!qa()){SetCapture(w);owns=GetCapture()==w;}
        if(qa())LOGR("Map drag begin %d %d",int(pt.x),int(pt.y));
    }
    return true;
}
inline void poll(uint16_t& buttons,int16_t& lx,int16_t& ly,int16_t& ry){
    if(!active())return;
    std::lock_guard guard(lock);
    if(cmd.key && GetTickCount64()<cmd.keyUntil)buttons|=cmd.key;else cmd.key=0;
    if(current.load()!=Page::map)return;
    const auto now=Clock::now();
    const double gap=std::chrono::duration<double>(now-cmd.last).count();
    if(gap<.0035){
        if(cmd.ax||cmd.ay){lx=cmd.ax;ly=cmd.ay;}
        if(cmd.until>GetTickCount64())ry=int16_t(cmd.zoom*30000);
        return;
    }
    const double dt=std::clamp(gap,.0035,.05);
    cmd.ax=cmd.ay=0;
    cmd.last=now;
    const auto amount=std::hypot(cmd.x,cmd.y);
    if(amount>.3){
        const double step=std::min(amount,dt*720.);
        const auto axis=std::clamp(0.225+0.775*step/(dt*715.),.32,1.)*32767./amount;
        lx=cmd.ax=int16_t(std::lround(-cmd.x*axis));ly=cmd.ay=int16_t(std::lround(cmd.y*axis));
        cmd.x*=1.-step/amount;cmd.y*=1.-step/amount;
    }
    if(cmd.until>GetTickCount64())ry=int16_t(cmd.zoom*30000);
}
}
