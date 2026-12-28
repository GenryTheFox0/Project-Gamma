// The game's existing row and controller focus own this control. Only the
// track, thumb and drag preview are drawn by the Windows UI layer.
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <windows.h>
#include <windowsx.h>
namespace gamma_menu {bool SetLimit(int);uint32_t Fps();}
namespace gamma_cap {
inline std::atomic<int> view{0},preview{0},commit{0};
inline std::atomic_bool dragging{false};
inline void hide(){
    view=0;preview=0;commit=0;
}
inline void show(bool pause,bool selected){
    view.store((pause?1:-1)*(selected?2:1),std::memory_order_release);
}
constexpr float left=366.f,right=551.f;
struct Canvas {
    float x0=0,y0=0,w=0,h=0;
    Canvas(float width,float height,bool wide){
        float aspect=wide?16.f/9.f:4.f/3.f;
        w=std::min(width,height*aspect);h=w/aspect;
        x0=(width-w)*.5f;y0=(height-h)*.5f;
    }
    float x(float v)const{return x0+v*w/1280.f;}
    float y(int v)const{return y0+(v>0?205.5f:433.5f)*h/720.f;}
    float knob(int fps)const{return x(left+(right-left)*float(std::clamp(fps,30,240)-30)/210.f);}
    int value(float px)const{
        if(!w)return 60;
        const float u=std::clamp((px-x(left))/(x(right)-x(left)),0.f,1.f);
        return 30+int(std::lround(210.f*u));
    }
};
inline int displayCap(HWND w){
    MONITORINFOEXW mon{};mon.cbSize=sizeof(mon);
    DEVMODEW mode{};mode.dmSize=sizeof(mode);
    if(w && GetMonitorInfoW(MonitorFromWindow(w,MONITOR_DEFAULTTONEAREST),&mon)&&
       EnumDisplaySettingsW(mon.szDevice,ENUM_CURRENT_SETTINGS,&mode)&&mode.dmDisplayFrequency>=30)
        return std::clamp(int(mode.dmDisplayFrequency),30,240);
    return 60;
}
inline bool input(HWND w,UINT m,WPARAM key,LPARAM pos,bool wide,bool interactive) {
    auto state=view.load(std::memory_order_acquire);
    if(!state||!interactive||m==WM_KILLFOCUS||m==WM_CANCELMODE||m==WM_CAPTURECHANGED){
        if(dragging.exchange(false)&&GetCapture()==w)ReleaseCapture();
        preview=0;return false;
    }
    if(m!=WM_LBUTTONDOWN&&m!=WM_LBUTTONDBLCLK&&m!=WM_MOUSEMOVE&&m!=WM_LBUTTONUP&&m!=WM_MOUSEWHEEL)return false;
    RECT rect{};
    if(!GetClientRect(w,&rect)||rect.right<=0||rect.bottom<=0)return false;
    Canvas c(float(rect.right),float(rect.bottom),wide);
    POINT p{GET_X_LPARAM(pos),GET_Y_LPARAM(pos)};
    if(m==WM_MOUSEWHEEL)ScreenToClient(w,&p);
    const float tolerance=c.h*14.f/720.f;
    const bool hit=p.x>=c.x(left)-8&&p.x<=c.x(right)+8&&std::abs(float(p.y)-c.y(state))<=tolerance;
    if(m==WM_LBUTTONDBLCLK&&hit){
        commit=displayCap(w);
        return true;
    }
    if(m==WM_MOUSEWHEEL&&hit){
        int steps=GET_WHEEL_DELTA_WPARAM(key)/WHEEL_DELTA;
        if(steps)commit=std::clamp(int(gamma_menu::Fps())+steps,30,240);
        return true;
    }
    if(m==WM_LBUTTONDOWN&&hit){SetCapture(w);dragging=true;preview=c.value(float(p.x));return true;}
    if(!dragging)return false;
    if(m==WM_LBUTTONUP){
        commit=c.value(float(p.x));dragging=false;preview=0;
        if(GetCapture()==w)ReleaseCapture();
        return true;
    }
    if(m==WM_MOUSEMOVE){preview=c.value(float(p.x));return true;}
    return false;
}
}
