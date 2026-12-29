"""Optional jump to the title screen. The start-up state machine itself stays unchanged."""
import hashlib

ENTRY='PPC_FUNC(__imp__sub_821BC140) {'
PIN='7c6bb3b11f23b7c1699e3d7d2c65d3e321dd98bfce5375492dd9efa89b1ff6f0'


def adapt(here,root,jobs,source,put,one):
    from next.camera_hook import block
    original=root/'source/xexrecomp_port/generated/game/ppc_recomp.0.cpp'
    if hashlib.sha256(block(source(original),0x821BC140).encode()).hexdigest()!=PIN:
        raise RuntimeError('Unreviewed start-up function')
    unit=source(jobs.get('ppc0',original))
    unit=one(unit,ENTRY,ENTRY+'\n    gamma_startup::step(ctx,base);')
    header='#include "ppc_recomp_shared.h"'
    unit=one(unit,header,header+'\nnamespace gamma_startup {void step(PPCContext&,uint8_t*);}')
    jobs['ppc0']=put('skip_intro_unit_0.cpp',unit)
    jobs['+skip_intro']=put('skip_intro.cpp',source(here/'next/skip_intro.cpp'))
    host=source(jobs['+pc_host'])
    host=one(host,'    s.vsync=get(L"Vsync",1)!=0;','    s.vsync=get(L"Vsync",1)!=0;\n    gamma_startup::skipIntro=get(L"SkipIntro",0)!=0;')
    jobs['+pc_host']=put('skip_intro_host.cpp','namespace gamma_startup {bool skipIntro=false;}\n'+host)
    print('PC start-up: optional jump to the title screen',flush=True)
