import hashlib
def adapt(jobs,here,text,one,qa=False):
    include='#ifndef NOMINMAX\n#define NOMINMAX\n#endif\n#include "b5/map_mouse.hpp"\n'
    include+='// view dependencies '+hashlib.sha256((text(here/'b5/map_mouse.hpp')+text(here/'next/community_view.hpp')).encode()).hexdigest()+'\n'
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
    maptest=text(here/'b5/map_qa.inc')
    maptest=one(maptest,'auto mouse=[&](UINT msg,WPARAM key,int x,int y){PostMessageW(win,msg,key,MAKELPARAM(x,y));};','''auto mouse=[&](UINT msg,WPARAM key,int x,int y){
                    RECT area{};GetClientRect(win,&area);
                    double a=gamma_view::ratio(app::Widescreen(),area.right,area.bottom);
                    double w=std::min(double(area.right),area.bottom*a),h=w/a;
                    int sx=int((area.right-w)*.5+x*w/1280.),sy=int((area.bottom-h)*.5+y*h/800.);
                    PostMessageW(win,msg,key,MAKELPARAM(sx,sy));
                };''')
    mark='        }else if (!gamma_qa_mission.load()) {'
    if 'GAMMA_QA_MAP' not in code:
        code=one(code,mark,"""        }else if(std::getenv("GAMMA_QA_MAP") && (gamma_map::active() || mapStarted)){
            if(!mapStarted)mapStarted=GetTickCount64();
            auto t=42000+GetTickCount64()-mapStarted;
            if(t<42600)p.buttons=0;
"""+maptest+"\n"+mark)
        code=one(code,'        static long long epoch=-1;', '        static unsigned long long mapStarted=0;\n        static long long epoch=-1;')
    jobs['xam/input']=include+code
