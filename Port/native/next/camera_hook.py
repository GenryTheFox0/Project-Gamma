"""World-only, per-render-pass free camera. Run after data_pc and city_fix,
before native_entries. The host supplies overridePose and holdWorld.
"""
import hashlib

# Functions that give meaning to the ECamera fields used by the adapter.
PINS={
    (0,0x821BD408):'5e8760294f4f28322038255a9a5195fef6b2ad4744bf67f271d535d236834c05',
    (38,0x825E3338):'bddbd2e2d9f90291a037cb8142c8038ca3620ca8996c5c76d37afed67454732f',
    (38,0x825E2128):'5f2bcc30c11b54c621b6c5cb1b0802f9b4f3c124014216bf834b82b0e9f4f8b7',
    (38,0x825E2530):'4d54b7ac73e4c25c49fbf8bd8b556407026b6ffb320fc780e1d96846055cb9ad',
    (47,0x826BDC88):'60ce30c78eed5f693454f41e611a8e072c1f80cded3caa60ba3e3ade3d5339cf',
}
# The destination offset is the render state's +16 ECamera field. HUD and
# menu copies in 82353760, 82354D68, 82354E98 and 822C31F0 are excluded.
SCENES={
    7:(0,0x8229A5C0,0x8229A628,96,2144),
    11:(1,0x82305B28,0x82305B74,112,2176),
    14:(2,0x823539A8,0x82353B38,96,2480),
}
DECL='''
namespace gamma_camera {
void submit(PPCContext&,uint8_t*,uint32_t,unsigned);
bool skipUpdate();
}
'''


def block(text,address):
    marker=f'PPC_FUNC(__imp__sub_{address:08X}) {{'
    if text.count(marker)!=1:raise RuntimeError('Missing camera anchor '+marker)
    p=text.index(marker)
    return text[p:text.index('\n}',p)+2]


def scene(text,i,one):
    site,entry,pc,offset,stack=SCENES[i]
    fn=block(text,entry)
    for check in (f'stwu r1, -{stack}(r1)',f'addi r3, r1, {offset}',
                  f'// {pc-4:08X} lwz r4, 316(r11)',f'// {pc:08X} bl 0x821110C0',
                  f'lr = 0x{pc+4:08X}ull;','bl 0x825E7668'):
        if check not in fn:raise RuntimeError('Unverified world camera '+check)
    copy='ppc_icall(ctx, base, 0x821110C0u); PPC_RELOAD;'
    changed=one(fn,copy,copy+f'\n    gamma_camera::submit(ctx,base,uint32_t(r1),{site});')
    return one(text,fn,changed)


def adapt(here,jobs,source,put,one):
    from gamma_workspace import build_root
    tree=build_root()/'source/xexrecomp_port/generated/game'
    keep={}
    def read(i):
        if i not in keep:
            keep[i]=source(jobs.get(f'ppc{i}',tree/f'ppc_recomp.{i}.cpp'))
        return keep[i]
    for (i,pc),sha in PINS.items():
        if hashlib.sha256(block(read(i),pc).encode()).hexdigest()!=sha:
            raise RuntimeError(f'Unreviewed ECamera function at {pc:08X}')
    units={i:scene(read(i),i,one) for i in SCENES}
    unit=read(9)
    # This title has distinct update and render callbacks. Skip only the
    # former, on an accepted photo, before marking a scene as updating.
    tick=block(unit,0x822D56E0)
    draw=block(unit,0x822D5B48)
    if not all(s in tick for s in ('822D56F4 stb r27, 5(r31)','822D590C bcctrl 20, 0',
                                   '822D5994 bl 0x82620FB0','822D5A60 stb r25, 5(r31)')) or \
       not all(s in draw for s in ('822D5BA0 bcctrl 20, 0','822D5BA8 bl 0x8211C230')):
        raise RuntimeError('Different simulation or render callbacks')
    mark='PPC_FUNC(__imp__sub_822D56E0) {'
    units[9]=one(unit,mark,mark+'\n    if(gamma_camera::skipUpdate())return;')
    anchor='#include "ppc_recomp_shared.h"'
    for i,code in units.items():
        jobs[f'ppc{i}']=put(f'camera_hook_unit_{i}.cpp',one(code,anchor,anchor+'\n'+DECL))
    impl=one(source(here/'next/camera_hook.cpp'),'#include "next/camera_pose.h"',
             source(here/'next/camera_pose.h').removeprefix('#pragma once'))
    jobs['+camera_hook']=put('camera_hook.cpp',impl)
    print('PC world camera: 3 scene-local ECamera owners, independent update gate, original culling planes',flush=True)
