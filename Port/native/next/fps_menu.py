"""Use the existing pause screen, font and input owner. All APIs share the same slider."""
def adapt(here,jobs,source,put,one):
    header=source(here/'next/fps_widget.inc')
    host=one(source(jobs['+pc_host']),'    if(pointer::process(hwnd,msg,wp,lp,','''    if(gamma_cap::input(hwnd,msg,wp,lp,app::Widescreen(),
       !photo::SuppressInput()&&!gamma_menu::MuteInput()&&gamma_mouse::active())){*result=0;return true;}
    if(pointer::process(hwnd,msg,wp,lp,''')
    jobs['+pc_host']=put('frame_pointer.cpp',header+'\n'+host)
    ui=source(jobs['+menu'])
    ui=one(ui,'    if(open==mouse_open)return;', '    if(!open)gamma_cap::hide();\n    if(open==mouse_open)return;')
    ui=one(ui,'    if(tab==0&&row==5){','''    if(tab==0&&row==2&&accept){
        confirm=-1;
        if(!gamma_menu::SetLimit(gamma_cap::displayCap(static_cast<HWND>(app::Window()))))notify(1);
        return;
    }
    if(tab==0&&row==5){''')
    ui=one(ui,' const bool dirty=state.page.Active() && (state.requestedRow>=0 || state.lastFocus==-2 ||',''' const int fpsRequest=gamma_cap::commit.exchange(0);
 const bool setLimit=state.page.Active() && state.tab==0 && fpsRequest>=30 && fpsRequest<=240;
 const bool dirty=state.page.Active() && (setLimit || state.requestedRow>=0 || state.lastFocus==-2 ||''')
    ui=one(ui,'    if(down&0x0320 || shortcut){','''    if(setLimit){
        state.requestedRow=-1;
        if(!gamma_menu::SetLimit(fpsRequest))state.notify(1);
    }else if(down&0x0320 || shortcut){''')
    ui=one(ui,'   state.mouse(true);','''   state.mouse(true);
   if(state.tab==0)gamma_cap::show(gamma_mouse::pauseStyle.load(),focus==2);
   else gamma_cap::hide();''')
    jobs['+menu']=put('frame_menu.cpp',header+'\n'+ui)
    ui=source(jobs['+awards'])
    ui=one(ui,'namespace gamma_awards {',source(here/'next/fps_draw.inc')+'\nnamespace gamma_awards {')
    ui=one(ui,'    ui.draw(c,now);','    gamma_cap::drawTrack();\n    ui.draw(c,now);')
    jobs['+awards']=put('frame_overlay.cpp',header+'\n#include "coop/settings.h"\n'+ui)
