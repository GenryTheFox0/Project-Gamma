def adapt(jobs,here,text,one,qa=False):
    include='#ifndef NOMINMAX\n#define NOMINMAX\n#endif\n#include "b5/map_mouse.hpp"\n'
    menu=one(jobs['+menu'],'void watchSettings(uint8_t*b,uint32_t text){',
             text(here/'b5/map_watch.inc')+'\nvoid watchSettings(uint8_t*b,uint32_t text){')
    menu=one(menu,' std::string t=peek(b,addr);',''' std::string t=peek(b,addr);
 if(t.size()<110)observeMap(b,uint32_t(ctx.r[3]));''')
    menu=one(menu,' static thread_local bool starting=false;', ' checkMap(base);\n static thread_local bool starting=false;')
    jobs['+menu']=include+menu
    player=jobs['+pc_host']
    player=one(player,'    if(test) return false;\n    HWND hwnd=static_cast<HWND>(ptr);','''    HWND hwnd=static_cast<HWND>(ptr);
    if((!test||gamma_map::qa())&&gamma_map::post(hwnd,msg,wp,lp)){*result=0;return true;}
    if(test)return false;''')
    player=one(player,'const bool menuCursor=!look.load()', 'const bool menuCursor=gamma_map::active()||!look.load()')
    player=one(player,'const bool active=look.load()&&!gamma_front_pointer::active();','const bool active=look.load()&&!gamma_front_pointer::active()&&!gamma_map::active();')
    jobs['+pc_host']=include+player
    code=jobs['xam/input']
    code=one(code,'    auto& r=reports[port];','''    if(port==0)gamma_map::poll(p.buttons,p.lx,p.ly,p.ry);
    auto& r=reports[port];''')
    jobs['xam/input']=include+code
