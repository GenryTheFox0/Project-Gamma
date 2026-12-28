"""Quick moves use the existing game-report buttons after normal input and UI handling."""
import hashlib

def adapt(here,sdk,jobs,source,put,one):
    header='#include "b5/moves.hpp"\n// moves '+hashlib.sha256((here/'b5/moves.hpp').read_bytes()).hexdigest()+'\n'
    s=source(jobs['+pc_host'])
    before='    gamma_pad::preference=get(L"PadIcons",0,0,2);'
    s=one(s,before,before+'''
    gamma_moves::settings={
        unsigned(get(L"QuickJumpKey",VK_F8,0,254)),
        unsigned(get(L"QuickComboKey",VK_F9,0,254)),
        get(L"QuickJumpMs",720,120,2000),
        get(L"QuickPressMs",110,50,400),
        get(L"QuickGapMs",155,50,600)
    };''')
    mark='void ClearKeys(){keyboard.release();dx=0;dy=0;}'
    s=one(s,mark,'''void ClearKeys(){gamma_moves::cancel();keyboard.release();dx=0;dy=0;}
static bool allowQuickMoves(){
    const auto hwnd=static_cast<HWND>(app::Window());
    if(!hwnd||!gamma_fury::inGame.load()||gamma_fury::blocked.load())return false;
    if(test)return gamma_moves::qa();
    return GetForegroundWindow()==hwnd && look.load() && !gamma_map::active() &&
        !photo::Visible() && !photo::SuppressInput() && !gamma_awards::Active() &&
        !gamma_menu::Visible() && !gamma_menu::MuteInput() && !gamma_mouse::active() &&
        !gamma_front_pointer::active();
}
void quickReport(input::Pad& p){
    static_assert(input::kA==0x1000 && input::kX==0x4000 && (input::kStart|input::kBack)==0x30);
    if(gamma_moves::running.load())p.buttons|=gamma_moves::buttons(allowQuickMoves(),p.buttons);
}''')
    mark='    HWND hwnd=static_cast<HWND>(ptr);'
    s=one(s,mark,mark+'''
    if(msg==WM_KILLFOCUS || (msg==WM_ACTIVATEAPP&&!wp) || msg==WM_CANCELMODE ||
       (msg==WM_KEYDOWN && (wp==VK_ESCAPE || wp==VK_TAB || wp==VK_F7)))gamma_moves::cancel();
    if(msg==WM_KEYDOWN){
        auto action=gamma_moves::settings.key(unsigned(wp));
        if(action!=gamma_moves::Action::none && allowQuickMoves()){
            gamma_moves::key(action,(lp&(1ll<<30))!=0,true);
            *result=0;return true;
        }
    }''')
    jobs['+pc_host']=put('moves_host.cpp',header+s)
    s=source(jobs['xam/input'])
    s=one(s,'namespace gamma_pc {','namespace gamma_pc {\nvoid quickReport(input::Pad&);')
    mark='    if(port==0)p.buttons=GammaProcessUI(ctx,base,p.buttons,p.ly,p.lx);'
    s=one(s,mark,'''    if(port==0 && (p.buttons&0x0030))gamma_moves::cancel();
'''+mark)
    mark='    if(port==0)gamma_map::poll(p.buttons,p.lx,p.ly,p.ry);'
    s=one(s,mark,mark+'\n    if(port==0)quickReport(p);')
    jobs['xam/input']=put('moves_input.cpp',header+s)
    for api in ('d3d12','d3d11','vulkan'):
        job='gpu/'+api
        s=source(jobs[job])
        mark='    }))g_capture.store(true);'
        s=one(s,mark,mark+'''
    gamma_moves::afterReturn(gamma_fury::play.reverse && !gamma_fury::play.active &&
        !gamma_fury::play.red && gamma_fury::inGame.load(),[](unsigned vk){
        if(!vk)return;
        HWND w=static_cast<HWND>(app::Window());
        PostMessageW(w,WM_KEYDOWN,vk,1);
        PostMessageW(w,WM_KEYDOWN,vk,(1ll<<30)|1);
        PostMessageW(w,WM_KEYUP,vk,(3ll<<30)|1);
    });''')
        jobs[job]=put('moves_'+api+'.cpp',header+s)
    print('GAMMA quick moves: charged jump and three attack taps at the player input boundary',flush=True)

