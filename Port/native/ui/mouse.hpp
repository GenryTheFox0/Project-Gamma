// Project 2099's UI pump pattern adapted to the seven EoR PC rows.
// The window thread only posts commands. PPC guest calls stay on the menu's owner thread.
#pragma once
#include "pointer_input.hpp"
#include <cstdint>
namespace gamma_mouse {
struct Event {unsigned epoch;int row,step;};
inline std::atomic<unsigned> epoch{0};
inline gamma_pointer::Queue<Event> ring;
inline std::atomic<bool> pauseStyle{true};
inline bool active(){return (epoch.load()&1)!=0;}
inline void enable(bool yes) {
    if(active()==yes)return;
    epoch.fetch_add(1);
    if(!yes)ring.clear();
}
inline int pick(int cx,int cy,int w,int h,bool wide=true){
    if(w<=0||h<=0)return -1;
    const auto [x,y]=gamma_pointer::canvas(cx,cy,w,h,wide);
    const double y0=pauseStyle?116.:344.;
    return (x>=78&&x<1100&&y>=y0&&y<y0+8*35.5)?int((y-y0)/35.5):-1;
}
inline void push(unsigned e,int row,int step){ring.push({e,row,step});}
inline bool take(Event& next){
    return ring.take(next,[](const Event& item){return item.epoch==epoch.load() && (item.epoch&1);});
}
inline bool post(HWND hwnd,UINT msg,WPARAM wp,LPARAM lp,bool wide=true) {
    const auto e=epoch.load();
    if(!(e&1))return false;
    if(msg==WM_RBUTTONDOWN){push(e,-2,0);return true;}
    if(msg==WM_LBUTTONDOWN||msg==WM_LBUTTONDBLCLK){
        gamma_pointer::row(hwnd,lp,wide,pick,[&](int row){if(row>=0)push(e,row,1);});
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
