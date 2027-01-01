// Mouse input that the game menus share: the 1280x720 canvas and the queue from the window thread to the game thread.
#pragma once
#include "next/community_view.hpp"
#include <windows.h>
#include <windowsx.h>
#include <algorithm>
#include <atomic>

namespace gamma_pointer {
struct Point {double x,y;};
// Map a client position to the game's canvas, including pillar and letter boxing. Needs a non-empty client area.
inline Point canvas(int cx,int cy,int w,int h,bool wide){
    const double asp=gamma_view::ratio(wide,w,h);
    const double vw=std::min(double(w),h*asp),vh=vw/asp;
    return {(cx-(w-vw)*.5)*(1280./vw),(cy-(h-vh)*.5)*(720./vh)};
}
// Pass the position of a mouse message and the client size to pick, then its row to use.
template<class Pick,class Use>
void row(HWND hwnd,LPARAM lp,bool wide,Pick&& pick,Use&& use){
    RECT area{};
    if(GetClientRect(hwnd,&area))use(pick(GET_X_LPARAM(lp),GET_Y_LPARAM(lp),area.right,area.bottom,wide));
}
// One producer and one consumer. A full queue drops new events.
template<class Event>
class Queue {
    std::atomic<unsigned> producer{0},consumer{0};
    Event events[16]{};
public:
    void push(const Event& event){
        const unsigned p=producer.load(std::memory_order_relaxed);
        if(p-consumer.load(std::memory_order_acquire)>=16)return;
        events[p%16]=event;
        producer.store(p+1,std::memory_order_release);
    }
    // Return the next event that is still current and drop the older ones.
    template<class Current>
    bool take(Event& result,Current&& current){
        unsigned c=consumer.load(std::memory_order_relaxed);
        while(c!=producer.load(std::memory_order_acquire)){
            const auto item=events[c++%16];
            consumer.store(c,std::memory_order_release);
            if(current(item)){result=item;return true;}
        }
        return false;
    }
    void clear(){consumer.store(producer.load(std::memory_order_acquire),std::memory_order_release);}
};
} // namespace gamma_pointer
