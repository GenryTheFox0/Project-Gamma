// Project 2099's UI pump pattern adapted to the seven EoR PC rows.
// The window thread only posts commands. PPC guest calls stay on the menu's owner thread.
#pragma once
#include "next/community_view.hpp"
#include <windows.h>
#include <windowsx.h>
#include <atomic>
#include <algorithm>
#include <cstdint>
namespace gamma_mouse {
struct Event {unsigned epoch;int row,step;};
inline std::atomic<unsigned> epoch{0},producer{0},consumer{0};
inline Event ring[16]{};
inline std::atomic<bool> pauseStyle{true};
inline bool active(){return (epoch.load()&1)!=0;}
inline void enable(bool yes) {
    if(active()==yes)return;
    epoch.fetch_add(1);
    if(!yes)consumer.store(producer.load(std::memory_order_acquire),std::memory_order_release);
}
inline int pick(int cx,int cy,int w,int h,bool wide=true){
    if(w<=0||h<=0)return -1;
    const double asp=gamma_view::ratio(wide,w,h);
    const double vw=std::min(double(w),h*asp),vh=vw/asp;
    const double x=(cx-(w-vw)*.5)*(1280./vw),y=(cy-(h-vh)*.5)*(720./vh);
    const double y0=pauseStyle?116.:344.;
    return (x>=78&&x<1100&&y>=y0&&y<y0+8*35.5)?int((y-y0)/35.5):-1;
}
inline void push(unsigned e,int row,int step){
    unsigned p=producer.load(std::memory_order_relaxed);
    if(p-consumer.load(std::memory_order_acquire)>=16)return;
    ring[p%16]={e,row,step};producer.store(p+1,std::memory_order_release);
}
inline bool take(Event& next){
    unsigned p=consumer.load(std::memory_order_relaxed);
    while(p!=producer.load(std::memory_order_acquire)){
        auto item=ring[p++%16];
        consumer.store(p,std::memory_order_release);
        if(item.epoch==epoch.load() && (item.epoch&1)){next=item;return true;}
    }
    return false;
}
inline bool post(HWND hwnd,UINT msg,WPARAM wp,LPARAM lp,bool wide=true) {
    const auto e=epoch.load();
    if(!(e&1))return false;
    if(msg==WM_RBUTTONDOWN){push(e,-2,0);return true;}
    if(msg==WM_LBUTTONDOWN||msg==WM_LBUTTONDBLCLK){
        RECT r{};
        if(GetClientRect(hwnd,&r)){
            int row=pick(GET_X_LPARAM(lp),GET_Y_LPARAM(lp),r.right,r.bottom,wide);
            if(row>=0)push(e,row,1);
        }
        return true;
    }
    if(msg==WM_MOUSEWHEEL){
        static thread_local int carry=0;
        static thread_local unsigned previous=0;
        if(previous!=e){previous=e;carry=0;}
        carry+=GET_WHEEL_DELTA_WPARAM(wp);
        while(carry>=WHEEL_DELTA){push(e,-1,-1);carry-=WHEEL_DELTA;}
        while(carry<=-WHEEL_DELTA){push(e,-1,1);carry+=WHEEL_DELTA;}
        return true;
    }
    return false;
}
}
