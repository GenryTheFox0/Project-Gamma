"""Convert the existing GAMMA PC page to the native title ABI."""
from pathlib import Path
import re
here=Path(__file__).parent
before=here.parent/'base/ui'
for name in ['menu.cpp','pc.inl']:
    src=(before/name).read_text(encoding='utf-8-sig')
    if name=='menu.cpp':
        src=src.replace('#include <rex/cvar.h>','#include "pc_host.h"\n#include <xmmintrin.h>\n#include "core/log.h"')
        src=src.replace('#include <rex/hook.h>','#include "cpu/ppc_context.h"')
        src=src.replace('__declspec(dllimport) ','')
        src=src.replace('b+a+(a>=0xe0000000?4096:0)','b+a')
        src=src.replace('std::ifstream in("../Assets/ru-gamma.dat",std::ios::binary);','std::ifstream in(app::ExeDir()/L"GammaResources/ru-gamma.dat",std::ios::binary);')
        src=src.replace('if(!ru())return dict;', 'if(!ru())return dict;')
        src=src.replace('log("TRACE RU vocabulary %zu\\n",dict.size());','LOGR("G3 RU dictionary: %zu",dict.size());')
        src=src.replace('static thread_local bool onTitle=false;','static std::atomic<bool> onTitle=false;')
        src=src.replace('if(matches("Press START to Begin"))onTitle=true;', 'if(matches("Press START to Begin"))onTitle=true;')
        src=src.replace('auto matches=[&]', 'auto matches=[&]')
        src=src.replace('   ctx.r4.u64=local.pointer;', '   ctx.r4.u64=local.pointer;')
    else:
        src=src[src.index('REX_EXTERN('):]
        src=src.replace('rex::input::mnk::','gamma_pc::')
        src=src.replace('ctx.fpscr.getcsr()', '_mm_getcsr()').replace('ctx.fpscr.setcsr(saved)', '_mm_setcsr(saved)')
        src=src.replace('rex::cvar::SetFlagByName("mnk_sensitivity",std::to_string(v*.01))','gamma_pc::Sensitivity(v)')
        src=src.replace('L"HighEffects"', 'L"Vsync"').replace('L"AA"', 'L"FilterMode"')
        src=src.replace('i==3?int(values[2]==2):defaults[i]', 'defaults[i]')
        src=src.replace('v==1?text("1080p Upscaled")','v==1?"1080p"')
        src=src.replace('case 3:return v?"1440p":"1080p";','case 3:return text(v?"ON":"OFF");')
        src=src.replace('case 5:return v?(v==1?"FXAA":"FXAA +"):text("OFF");','case 5:return v?(v==1?"4x":"16x"):text("OFF");')
        src=src.replace('"Effects","Frame rate","Anti-aliasing"', '"Vertical sync","Frame rate","Texture filtering"')
        src=src.replace('file=_wgetenv(L"GAMMA_PROFILE")','file=gamma_pc::Profile()')
        src=src.replace('    if(ru())if(auto* t=translated(en))return *t;','    if(ru())if(auto* t=translated(en))return *t;')
    src=re.sub(r'REX_EXTERN\((\w+)\);',r'extern "C" void \1(PPCContext&,uint8_t*);',src)
    src=re.sub(r'REX_HOOK_RAW\((\w+)\)',r'extern "C" void \1(PPCContext& ctx,uint8_t* base)',src)
    src=re.sub(r'(ctx|child)\.r(\d+)\.u32',r'uint32_t(\1.r[\2])',src)
    src=re.sub(r'(ctx|child)\.r(\d+)\.u64',r'\1.r[\2]',src)
    src=re.sub(r'ctx\.f(\d+)\.f64',r'ctx.f[\1]',src)
    assert 'rex::' not in src and 'REX_' not in src
    (here/name).write_text(src,encoding='utf-8')
