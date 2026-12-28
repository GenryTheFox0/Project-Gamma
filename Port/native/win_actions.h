#pragma once
#include <windows.h>
#include <atomic>
#include <array>
namespace gamma_pc {
class DesktopKeys {
    // Events enter on the window thread and are sampled once per game
    // input report, including any down/up pair shorter than a frame.
    static constexpr unsigned Held=1, Pulse=2;
    std::array<std::atomic<unsigned>,256> keys{};
public:
    void release(){
        for(auto& k:keys)k.store(0,std::memory_order_relaxed);
    }
    void event(unsigned code,bool press,bool repeat=false){
        if(code>=keys.size())return;
        if(!press)keys[code].fetch_and(~Held,std::memory_order_relaxed);
        else if(!repeat)keys[code].store(Held|Pulse,std::memory_order_relaxed);
    }
    bool down(unsigned code,bool pulse) {
        if(code>=keys.size())return false;
        auto& bit=keys[code];
        auto state=bit.load(std::memory_order_relaxed);
        if(state&Pulse)state=bit.fetch_and(~Pulse,std::memory_order_acq_rel);
        return (state&Held)||(pulse&&(state&Pulse));
    }
    void window(UINT msg,WPARAM wp,LPARAM lp) {
        switch(msg){
        case WM_LBUTTONDOWN:case WM_LBUTTONDBLCLK:event(VK_LBUTTON,true);break;
        case WM_LBUTTONUP:event(VK_LBUTTON,false);break;
        case WM_RBUTTONDOWN:case WM_RBUTTONDBLCLK:event(VK_RBUTTON,true);break;
        case WM_RBUTTONUP:event(VK_RBUTTON,false);break;
        case WM_XBUTTONDOWN:case WM_XBUTTONDBLCLK:event(HIWORD(wp)==XBUTTON1?VK_XBUTTON1:VK_XBUTTON2,true);break;
        case WM_XBUTTONUP:event(HIWORD(wp)==XBUTTON1?VK_XBUTTON1:VK_XBUTTON2,false);break;
        case WM_MBUTTONDOWN:case WM_MBUTTONDBLCLK:event(VK_MBUTTON,true);break;
        case WM_MBUTTONUP:event(VK_MBUTTON,false);break;
        case WM_KEYDOWN:case WM_KEYUP:event(unsigned(wp),msg==WM_KEYDOWN,(uintptr_t(lp)&(1ull<<30))!=0);break;
        case WM_KILLFOCUS:case WM_CANCELMODE:release();break;
        case WM_ACTIVATEAPP:if(!wp)release();break;
        case WM_CAPTURECHANGED:
            event(VK_LBUTTON,false);event(VK_RBUTTON,false);event(VK_MBUTTON,false);event(VK_XBUTTON1,false);event(VK_XBUTTON2,false);break;
        }
    }
};
}
