"""Add an independent controller prompt set. The ordinary Xbox and keyboard paths remain intact."""
import hashlib
from title_code import RENDERERS
def adapt(here,sdk,jobs,source,put,one):
    header='#ifndef NOMINMAX\n#define NOMINMAX\n#endif\n#include "b5/pspad.hpp"\n#include "b5/fury.hpp"\n'
    header+='// PS '+hashlib.sha256((here/'b5/pspad.hpp').read_bytes()+(here/'b5/fury.hpp').read_bytes()).hexdigest()+'\n'
    s=source(sdk/'core/input.cpp')
    mark='    SDL_SetHint(SDL_HINT_JOYSTICK_THREAD, "1");'
    s=one(s,mark,mark+'''
    SDL_SetHint(SDL_HINT_JOYSTICK_HIDAPI_PS4,"1");
    SDL_SetHint(SDL_HINT_JOYSTICK_HIDAPI_PS5,"1");''')
    mark='    int v = SDL_GetVersion();'
    s=one(s,mark,'''    if(gamma_pad::test()){
        SDL_VirtualJoystickDesc d{};SDL_INIT_INTERFACE(&d);
        d.type=SDL_JOYSTICK_TYPE_GAMEPAD;d.vendor_id=0x054c;
        d.product_id=std::atoi(std::getenv("GAMMA_QA_PS"))==4?0x09cc:0x0ce6;
        d.naxes=SDL_GAMEPAD_AXIS_COUNT;d.nbuttons=SDL_GAMEPAD_BUTTON_COUNT;
        d.name="GAMMA PS gamepad test";
        auto id=SDL_AttachVirtualJoystick(&d);
        auto* testPad=id?SDL_OpenGamepad(id):nullptr;
        if(testPad){
            auto* joy=SDL_GetGamepadJoystick(testPad);
            unsigned matches=0;
            for(auto pair:std::array<std::pair<SDL_GamepadButton,uint16_t>,4>{{
               {SDL_GAMEPAD_BUTTON_SOUTH,kA},{SDL_GAMEPAD_BUTTON_EAST,kB},
               {SDL_GAMEPAD_BUTTON_WEST,kX},{SDL_GAMEPAD_BUTTON_NORTH,kY}}}){
                SDL_SetJoystickVirtualButton(joy,int(pair.first),true);SDL_UpdateJoysticks();
                matches+=(Read(testPad).buttons&0xf000)==pair.second;
                SDL_SetJoystickVirtualButton(joy,int(pair.first),false);SDL_UpdateJoysticks();
            }
            LOGR("GAMMA PS virtual type=%d vid=%04x pid=%04x face=%u/4",int(SDL_GetGamepadType(testPad)),
                int(SDL_GetGamepadVendor(testPad)),int(SDL_GetGamepadProduct(testPad)),matches);
            SDL_CloseGamepad(testPad);
        }else LOGR("GAMMA PS virtual unavailable %s",SDL_GetError());
    }
'''+mark)
    s=one(s,'''        if (SDL_Gamepad* pad = PadOn(port)) {
            p = Read(pad);
        }''','''        SDL_Gamepad* pad = PadOn(port);
        if(pad)p=Read(pad);
        if(port==0){
            static SDL_JoystickID bound=0;
            static bool touch=false;
            const auto id=pad?SDL_GetGamepadID(pad):0;
            if(id!=bound){
                bound=id;touch=false;
                const auto type=pad?SDL_GetGamepadType(pad):SDL_GAMEPAD_TYPE_UNKNOWN;
                const bool sony=type==SDL_GAMEPAD_TYPE_PS3||type==SDL_GAMEPAD_TYPE_PS4||type==SDL_GAMEPAD_TYPE_PS5||
                    (pad && SDL_GetGamepadButtonLabel(pad,SDL_GAMEPAD_BUTTON_SOUTH)==SDL_GAMEPAD_BUTTON_LABEL_CROSS)||
                    (pad && SDL_GetGamepadVendor(pad)==0x054c);
                gamma_pad::sony.store(sony);
                LOGR("GAMMA pad type=%d PlayStation=%d",int(type),int(sony));
            }
            const bool now=pad&&gamma_pad::sony.load()&&SDL_GetGamepadButton(pad,SDL_GAMEPAD_BUTTON_TOUCHPAD);
            if(now&&!touch)gamma_fury::padRequest.store(true);
            touch=now;
        }''')
    jobs['core/input']=put('ps_devices.cpp','#include <array>\n'+header+s)
    s=source(jobs['+pc_host'])
    before='    const int gameLang=get(L"GameLanguage",get(L"Russian",1),0,2);'
    s=one(s,before,'''    gamma_pad::preference=get(L"PadIcons",0,0,2);
'''+before)
    s=one(s,'    if(port!=0||test)return;','''    if(port!=0||test)return;
    const bool transform=gamma_fury::padRequest.exchange(false);
    if(transform && app::Window() && GetForegroundWindow()==static_cast<HWND>(app::Window())
      && !gamma_menu::Visible()&&!photo::SuppressInput()) {use_keys=false;gamma_fury::key();}''')
    s=one(s,'std::abs(int(p.rx))>10240) use_keys=false;', '''std::abs(int(p.rx))>10240 ||
        std::abs(int(p.ly))>10240 || std::abs(int(p.ry))>10240) use_keys=false;''')
    s=one(s,'extern "C" int GammaUseKeys(){return int(gamma_pc::use_keys.load());}', '''extern "C" int GammaUseKeys(){
        if(gamma_pad::test())return 0;
        return int(gamma_pc::use_keys.load());
    }''')
    jobs['+pc_host']=put('ps_bind.cpp',header+s)
    s=source(jobs['+menu'])
    before=' if(onTitle && matches("Press START to Begin") && GammaUseKeys())tr=ru()?translated(pcStart):&pcStart;'
    s=one(s,before,before+'''
 else if(onTitle && matches("Press START to Begin") && gamma_pad::playstation()){
    static const std::string psTitle="Press OPTIONS to begin";
    static const std::string psShort="OPTIONS";
    tr=ru()?&psShort:&psTitle;
 }''')
    jobs['+menu']=put('ps_menu.cpp',header+s)
    for job in RENDERERS:
        s=source(jobs[job])
        s=one(s,'    bool GammaActive() const { return gamma_image && (!gamma_prompt || GammaUseKeys()); }','''    Texture* ps_image=nullptr;
    unsigned promptId=0;
    Texture* GammaImage() const {
        if(!gamma_prompt)return gamma_image;
        if(promptId==0x16feb6a7 && gamma_fury::qa())gamma_fury::play.prompt=true;
        if(GammaUseKeys())return gamma_image;
        return gamma_pad::playstation()?ps_image:nullptr;
    }''')
        s=one(s,'    tex.gamma_prompt = false;', '    tex.gamma_prompt = false;tex.ps_image=nullptr;tex.promptId=0;')
        start=s.index('        if(id) {',s.index('auto* icon=gamma_native::prompt('))
        stop=s.index('\n        }\n    }',start)
        block=s[start:stop]
        block=one(block,'        if(id) {','''        if(id) {
          tex.promptId=icon?id:0;
          for(unsigned style=0;style<(icon?2u:1u);++style){
            const auto* choice=icon;
            if(style){
                static const auto ps=gamma_native::loadKeys(L"ps-prompts.bin");
                const auto it=std::find_if(ps.begin(),ps.end(),[&](const auto& k){return k.id==id && k.hash==icon->hash;});
                if(it==ps.end())break;
                choice=&*it;
            }''')
        block=one(block,'(uint64_t(icon!=nullptr)<<32);','(uint64_t(icon!=nullptr)<<32)|(uint64_t(style)<<33);')
        block=one(block,'if(icon) pic=icon->pic;','if(choice) pic=choice->pic;')
        block=one(block,'icon?"key":"art"','style?"PlayStation":icon?"key":"art"')
        block=one(block,'tex.gamma_image=&it->second;', 'if(style)tex.ps_image=&it->second;else tex.gamma_image=&it->second;')
        block=one(block,'                return;','')
        s=s[:start]+block+'\n          }\n          if(tex.gamma_image||tex.ps_image)return;'+s[stop:]
        import re
        s=re.sub(r'if\s*\(tex && tex->GammaActive\(\)\)\s*\{\s*tex\s*=\s*tex->gamma_image;',r'if(auto* active=tex?tex->GammaImage():nullptr){\n        tex=active;',s)
        s=s.replace('if (tex->GammaActive()) tex=tex->gamma_image;', 'if (auto* active=tex->GammaImage()) tex=active;')
        assert 'GammaActive()' not in s and 'tex->gamma_image' not in s
        jobs[job]=put(job.replace('gpu/','ps_')+'.cpp',header+s)
    print('GAMMA PlayStation: SDL type, touchpad switch, keyboard / controller hot swap, GPC2 set',flush=True)

