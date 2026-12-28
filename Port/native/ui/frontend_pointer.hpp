#pragma once
#include "next/community_view.hpp"
#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstdlib>
#include <windows.h>
#include <windowsx.h>

namespace gamma_front_pointer {
// Coordinates in the game's 1280x720 title canvas. Use the actual client
// size, including pillar/letter boxing, and leave the footer outside.
inline int pick(int cx,int cy,int w,int h,bool wide=true){
    if(w<=0 || h<=0)return -1;
    const double asp=gamma_view::ratio(wide,w,h);
    const double vw=std::min(double(w),h*asp),vh=vw/asp;
    const double x=(cx-(w-vw)*.5)*(1280./vw),y=(cy-(h-vh)*.5)*(720./vh);
    if(x>=92 && x<490 && y>=518 && y<633)return y<557?0:y<595?1:2;
    if(x>=535 && x<966 && y>=537 && y<614)return y<576?3:4;
    return -1;
}

enum class Kind { Hover, Click, Wheel, Back, Cancel };
struct Event {unsigned id=0;Kind kind=Kind::Hover;int value=-1;};
inline std::atomic<unsigned> generation{0},producer{0},consumer{0};
inline Event events[16]{};
inline bool active(){return generation.load(std::memory_order_acquire)&1u;}
// Called only by the game thread. Stale input cannot cross a state change.
inline void enable(bool yes){
    if(yes==active())return;
    generation.fetch_add(1,std::memory_order_acq_rel);
    if(!yes)consumer.store(producer.load(std::memory_order_acquire),std::memory_order_release);
}
inline void push(unsigned id,Kind kind,int value){
    const unsigned p=producer.load(std::memory_order_relaxed);
    if(p-consumer.load(std::memory_order_acquire)>=16)return;
    events[p&15]={id,kind,value};
    producer.store(p+1,std::memory_order_release);
}
inline bool take(Event& result){
    auto c=consumer.load(std::memory_order_relaxed);
    while(c!=producer.load(std::memory_order_acquire)){
        auto item=events[(c++)&15];
        consumer.store(c,std::memory_order_release);
        if((item.id&1) && item.id==generation.load(std::memory_order_acquire)){
            result=item;return true;
        }
    }
    return false;
}
// Window thread only. No UI tree access and no game method calls here.
inline bool post(HWND hwnd,UINT msg,WPARAM wp,LPARAM lp,bool wide=true){
    const unsigned id=generation.load(std::memory_order_acquire);
    if(!(id&1))return false;
    static thread_local unsigned seen=0;
    static thread_local int last=-1,carry=0;
    if(seen!=id){seen=id;last=-1;carry=0;}
    if(msg==WM_KILLFOCUS || (msg==WM_ACTIVATEAPP&&!wp)){
        last=-1;carry=0;push(id,Kind::Cancel,-1);return false;
    }
    if(msg<WM_MOUSEFIRST || msg>WM_MOUSELAST)return false;
    if(msg==WM_RBUTTONDOWN){push(id,Kind::Back,-1);return true;}
    if(msg==WM_MOUSEWHEEL){
        carry+=GET_WHEEL_DELTA_WPARAM(wp);
        while(carry>=WHEEL_DELTA){push(id,Kind::Wheel,1);carry-=WHEEL_DELTA;}
        while(carry<=-WHEEL_DELTA){push(id,Kind::Wheel,2);carry+=WHEEL_DELTA;}
        return true;
    }
    if(msg==WM_MOUSEMOVE || msg==WM_LBUTTONDOWN){
        RECT area{};
        if(GetClientRect(hwnd,&area)){
            const int row=pick(GET_X_LPARAM(lp),GET_Y_LPARAM(lp),area.right,area.bottom,wide);
            if(msg==WM_LBUTTONDOWN){
                if(row>=0)push(id,Kind::Click,row);
            }else if(last!=row){
                push(id,Kind::Hover,row);
            }
            last=row;
        }
    }
    return true;
}

// The original EoR script owns selection 0..2. The two PC rows own visual
// focus only while active. Save the script's real selection for Left/Back.
struct Navigation {
    int extra=-1,anchor=-1,stick=0,target=-1;
    bool blockStick=false,click=false,release=false;
    uint64_t deadline=0,nextPulse=0;
    void clearRequest(){target=-1;click=false;deadline=nextPulse=0;}
    void request(int row,bool accept,uint64_t now){
        if(row<0 || row>=5){clearRequest();return;}
        if(target!=row)nextPulse=0;
        target=row;click=accept;deadline=now+1200;
    }
    int direction(int x,int y){
        int ax=std::abs(x),ay=std::abs(y);
        int current=stick;
        if(std::max(ax,ay)<9000)current=0;
        else if(std::max(ax,ay)>17000)
            current=ax>ay?(x>0?8:4):(y>0?1:2);
        if(current==stick)return 0;
        stick=current;blockStick=false;
        return current;
    }
    // Called once per input sample on the owner thread. A queued mouse
    // action is completed only after observing that row's actual focus.
    void process(int actual,uint16_t& buttons,uint16_t down,uint16_t& captured,
                 int16_t& lx,int16_t& ly,uint64_t now,auto&& change,auto&& activate){
        const int axis=direction(lx,ly);
        if(blockStick){lx=0;ly=0;}
        constexpr uint16_t commands=0x301f;
        auto consume=[&](){
            captured|=buttons&commands;
            blockStick=stick!=0;lx=0;ly=0;
        };
        auto pulse=[&](uint16_t bit){
            consume();
            buttons=uint16_t((buttons&~commands)|bit);
            captured&=uint16_t(~bit);
        };
        if(release){
            if((buttons&commands)||stick){consume();return;}
            release=false;
        }
        bool back=(down&0x2010)!=0;
        int dir=(down&15)?int(down&15):axis;
        bool wheel=false;
        if(now>deadline || dir || (down&commands))clearRequest();
        Event ev;
        while(take(ev)){
            if(ev.kind==Kind::Cancel){clearRequest();continue;}
            if(dir || (down&commands))continue;
            switch(ev.kind){
                case Kind::Click:request(ev.value,true,now);break;
                case Kind::Hover:if(!click)request(ev.value,false,now);break;
                case Kind::Wheel:clearRequest();dir=ev.value;wheel=true;break;
                case Kind::Back:clearRequest();back=true;break;
                default:break;
            }
            if(wheel || back)break;
        }
        auto transition=[&](int to){
            const int from=extra>=0?extra:actual;
            if(from<0 || from>=5 || to<0 || to>=5 || !change(from,to))return false;
            if(to>=3){
                if(extra<0)anchor=from;
                extra=to;
            }else extra=anchor=-1;
            return true;
        };
        auto open=[&](){
            consume();clearRequest();release=true;
            activate(extra);
        };
        if(target>=0){
            consume();
            if(actual<0 || actual>=5)return;
            if(actual==target){
                const bool confirm=click;
                clearRequest();
                if(confirm){
                    if(extra>=3)open();else pulse(0x1000);
                }
                return;
            }
            if(target>=3){
                if(extra!=target && !transition(target))clearRequest();
                return;
            }
            if(extra>=3){
                if(!transition(anchor))clearRequest();
                return;
            }
            if(actual<3 && now>=nextPulse){
                pulse(actual<target?2:1);
                nextPulse=now+135; // let EoR sample release and move first
            }
            return;
        }
        if(extra<0){
            if(actual<0 || actual>=3)return;
            if(back && !(down&0x2010)){pulse(0x2000);return;}
            if(dir==8 || (actual==2 && dir==2) || (actual==0 && dir==1)){
                const int to=dir==8?(actual==2?4:3):(dir==2?3:4);
                if(transition(to))consume();
            }else if(wheel)pulse(uint16_t(dir));
            return;
        }
        consume();
        if(down&0x1000){open();return;}
        if(back || dir==4){transition(anchor);return;}
        if(dir!=1 && dir!=2)return;
        const int desired=extra+(dir==1?-1:1);
        if(desired==3 || desired==4){transition(desired);return;}
        const int old=anchor,dest=desired==5?0:2;
        if(!transition(old) || old==dest)return;
        // The two outer native rows wrap normally. A horizontal transfer
        // from the middle row instead needs a single step in its own column.
        pulse(uint16_t(old==1?(dest==0?1:2):dir));
    }
};
} // namespace gamma_front_pointer
