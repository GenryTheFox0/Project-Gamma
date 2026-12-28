#pragma once
// Owned only by the game window thread. Never clear another application's clipping rectangle.
namespace gamma_pc::pointer {
constexpr UINT refresh = WM_APP + 0x4B;
inline bool hidden=false, clipped=false, moving=false, confine=true;
inline RECT owned{};
inline void releaseClip() {
    RECT current{};
    if(clipped && GetClipCursor(&current) && EqualRect(&current,&owned))ClipCursor(nullptr);
    clipped=false;
}
inline void restore() {
    releaseClip();
    if(hidden && !GetCursor())SetCursor(LoadCursorW(nullptr,MAKEINTRESOURCEW(32512)));
    hidden=false;
}
inline void sync(HWND hwnd,bool settings){
    if(GetForegroundWindow()!=hwnd||IsIconic(hwnd)||!IsWindowVisible(hwnd)||moving){restore();return;}
    RECT area{};
    if(!GetClientRect(hwnd,&area)||area.right<=area.left||area.bottom<=area.top){restore();return;}
    POINT a{area.left,area.top},b{area.right,area.bottom};
    if(!ClientToScreen(hwnd,&a)||!ClientToScreen(hwnd,&b)){restore();return;}
    RECT client{a.x,a.y,b.x,b.y};
    if(!settings && confine) {
        RECT current{};
        if(!clipped||!EqualRect(&client,&owned)||!GetClipCursor(&current)||!EqualRect(&owned,&current)){
            if(ClipCursor(&client)){owned=client;clipped=true;}
        }
    }else releaseClip();
    POINT pos{};
    if(!GetCursorPos(&pos)||WindowFromPoint(pos)!=hwnd||!PtInRect(&client,pos)){
        if(hidden && !GetCursor())SetCursor(LoadCursorW(nullptr,MAKEINTRESOURCEW(32512)));
        hidden=false;return;
    }
    SetCursor(settings?LoadCursorW(nullptr,MAKEINTRESOURCEW(32512)):nullptr);
    hidden=!settings;
}
inline bool process(HWND hwnd,UINT msg,WPARAM wp,LPARAM lp,bool settings) {
    if(msg==WM_KILLFOCUS||msg==WM_DESTROY||msg==WM_NCDESTROY||msg==WM_CLOSE||
       (msg==WM_ACTIVATE&&LOWORD(wp)==WA_INACTIVE)||(msg==WM_ACTIVATEAPP&&!wp)||
       (msg==WM_SHOWWINDOW&&!wp)||msg==WM_CANCELMODE||(msg==WM_SIZE&&wp==SIZE_MINIMIZED)){
        restore();return false;
    }
    if(msg==WM_ENTERSIZEMOVE){moving=true;restore();return false;}
    if(msg==WM_EXITSIZEMOVE)moving=false;
    if(msg==WM_SETCURSOR){
        if(reinterpret_cast<HWND>(wp)==hwnd && LOWORD(lp)==HTCLIENT && GetForegroundWindow()==hwnd){
            sync(hwnd,settings);return true;
        }
        restore();
    }else if(msg==WM_SETFOCUS||msg==WM_ACTIVATE||msg==WM_ACTIVATEAPP||(msg==WM_SHOWWINDOW&&wp)||
             msg==WM_EXITSIZEMOVE||msg==WM_SIZE||msg==WM_MOVE||msg==WM_DISPLAYCHANGE){
        if(!moving)PostMessageW(hwnd,refresh,0,0);
    }else if(msg==refresh){
        sync(hwnd,settings);return true;
    }else if((msg==WM_INPUT||msg==WM_MOUSEMOVE)&&((clipped&&settings)||(!settings&&!clipped&&confine))){
        sync(hwnd,settings);
    }
    return false;
}
}
