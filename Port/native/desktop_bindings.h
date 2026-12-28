#pragma once
#include <windows.h>
#include <array>
#include <atomic>
#include <string>
#include <algorithm>
namespace gamma_keys {
// Keyboard actions are owned by the PC profile. Gamepad input stays separate.
struct Action { const wchar_t* name;unsigned key; };
constexpr Action actions[]={
    {L"MoveForward",'W'},{L"MoveBack",'S'},{L"MoveLeft",'A'},{L"MoveRight",'D'},
    {L"Jump",VK_SPACE},{L"Attack",VK_LBUTTON},{L"Grab",VK_RBUTTON},
    {L"Heavy",'Q'},{L"Use",'E'},{L"LeftAction",'C'},{L"RightAction",'R'},
    {L"LeftShoulder",'1'},{L"RightShoulder",'3'},{L"Focus",'F'}
};
constexpr int count=int(std::size(actions));
using Keys=std::array<unsigned,count>;
inline std::array<std::atomic<unsigned>,count> live{};
inline std::atomic<int> waiting{-1},received{0};
inline bool valid(unsigned k){
    return (k>='0'&&k<='9')||(k>='A'&&k<='Z'&&k!='I'&&k!='J'&&k!='K'&&k!='L'&&k!='M')||
           k==VK_SPACE||k==VK_LBUTTON||k==VK_RBUTTON||k==VK_XBUTTON1||k==VK_XBUTTON2||
           (k>=VK_NUMPAD0&&k<=VK_NUMPAD9);
}
inline unsigned get(int n){return live[n].load(std::memory_order_relaxed);}
inline Keys values(){Keys v;for(int n=0;n<count;++n)v[n]=get(n);return v;}
inline Keys defaults(){Keys v;for(int n=0;n<count;++n)v[n]=actions[n].key;return v;}
inline void apply(const Keys& v){for(int n=0;n<count;++n)live[n]=v[n];}
inline void load(const wchar_t* ini){
    auto v=defaults();
    for(int n=0;n<count;++n){
        unsigned key=GetPrivateProfileIntW(L"Controls",actions[n].name,v[n],ini);
        if(!valid(key)||std::find(v.begin(),v.begin()+n,key)!=v.begin()+n){apply(defaults());return;}
        v[n]=key;
    }
    apply(v);
}
inline void stop(){waiting=-1;received=0;}
inline void begin(int index){received=0;waiting=index;}
inline bool capture(UINT msg,WPARAM wp,LPARAM lp){
    if(waiting.load()<0)return false;
    unsigned key=0;
    switch(msg){
        case WM_KILLFOCUS:case WM_CANCELMODE:received=-1;return false;
        case WM_KEYDOWN:
            if(uintptr_t(lp)&(1ull<<30))return true;
            if(wp==VK_ESCAPE||wp==VK_BACK){received=-1;return true;}
            key=unsigned(wp);break;
        case WM_LBUTTONDOWN:key=VK_LBUTTON;break;
        case WM_RBUTTONDOWN:key=VK_RBUTTON;break;
        case WM_XBUTTONDOWN:key=HIWORD(wp)==XBUTTON1?VK_XBUTTON1:VK_XBUTTON2;break;
        case WM_KEYUP:case WM_LBUTTONUP:case WM_RBUTTONUP:case WM_XBUTTONUP:return true;
        default:return false;
    }
    int expected=0;
    received.compare_exchange_strong(expected,valid(key)?int(key):-2);
    return true;
}
inline std::string label(unsigned key){
    if(key==VK_LBUTTON)return "LMB";
    if(key==VK_RBUTTON)return "RMB";
    if(key==VK_XBUTTON1)return "Mouse 4";
    if(key==VK_XBUTTON2)return "Mouse 5";
    if(key==VK_SPACE)return "Space";
    if(key>=VK_NUMPAD0&&key<=VK_NUMPAD9)return "Num "+std::to_string(key-VK_NUMPAD0);
    return std::string(1,char(key));
}
}
