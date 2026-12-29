"""Install one audited display-range hook after city_fix and before native_entries.

Only touches the already-created overlay for files and the normal 64-byte
visual builder in ppc49. No archive writes or extra resource requests.
"""
from next.city_fix import pin
from gamma_edition import EUROPE

PINS={
    2:{
        '821EFCE0':'0ddc4cadb42409ff7321fde02c5d4ab2905243c9b409eddb92a80d5220075720',
        '821F2370':'9da4d3d42fafeba42771448739ec34d9c6cdcd7a72e1b3fd54d90312c1e21d3f',
        '821EE670':'6a9c7f2ada6886ebc6fbcf0c5b4f90a7aa7d011e4ec8334fc4e1d40fa5666609',
    },
    37:{
        '825CB718':'84602c4b66e9f1d1c7e61b56b55f42730edfc223cc2100f106765316d399b9db',
        '825CB7F0':'846969b1dee2aca0f8d0c8e168cf05ec9af02c8d92e0547005dc1ab56db9b23e',
    },
    49:{
        '826FC780':'4407046191af5c27ad76d3bb725b4ace540897ed267690ec143c13a345761f2d',
        '826FBF18':'1a6ec126f13bf20abea56001b467252ab602e71878119605b129b8a08f4889ab',
    }
}
# The Europe disc has its own versions of the breakable's constructor and setup. Both were compared by hand with the
# hook below: same vtable (+0), stage (+226), display (+232) and far limit fields.
EUROPE_PINS={
    '821EFCE0':'6ed209e63ae9890b2a42a1bb450957493417b56c879c429ce009758ed3a2a60e',
    '821F2370':'4df67d0a917970e7b8e77472e86a7adfd0d8cbbc7abbe32eca70f62cf5c2c180',
}
def implementation(here,source,one):
    p=here/'next'
    return one(source(p/'street_props.inc'),'#include "street_props_models.inc"',
               source(p/'street_props_models.inc'))

def adapt(here,root,jobs,source,put,one):
    tree=root/'source/xexrecomp_port/generated/game'
    files=source(jobs['kernel/files'])
    if 'namespace gamma_city::street' in files or 'inline uint32_t chunkWord(' not in files:
        raise ValueError('Apply street_props exactly once after city_fix')
    for index,entries in PINS.items():
        unit=source(jobs.get(f'ppc{index}',tree/f'ppc_recomp.{index}.cpp'))
        for address,expected in entries.items():
            if EUROPE:expected=EUROPE_PINS.get(address,expected)
            pin(unit,f'PPC_FUNC(__imp__sub_{address}) {{',expected)
        if index==49: display=unit
    anchor='#include "ppc_recomp_shared.h"'
    declaration='namespace gamma_city::street { double farLimit(const uint8_t*,uint32_t,uint32_t,uint32_t,double); }'
    display=one(display,anchor,anchor+'\n'+declaration)
    display=one(display,'// 826FCA88 stfs f0, 4(r30)\n\tppc_stf32(PPC_DISP(r30, 4), f0);',
                '''// 826FCA88 stfs f0, 4(r30)
    ppc_stf32(PPC_DISP(r30, 4), gamma_city::street::farLimit(
        base,uint32_t(r28),uint32_t(r29),uint32_t(r30),f0));''')
    files+='\n'+implementation(here,source,one)
    jobs['ppc49']=put('street_props_unit_49.cpp',display)
    jobs['kernel/files']=put('street_props_files.cpp',files)
    print('PC street: 71 intact city models, render-only size tiers 100/300, CityBlockLOD',flush=True)

