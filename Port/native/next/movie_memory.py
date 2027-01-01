"""Let mods replace movies with larger pictures. Apply before the pause map adapter, which also edits unit 40."""
import hashlib
from gamma_edition import EUROPE

ENTRY='PPC_FUNC(__imp__sub_8260C3E8) {'
# The editions differ in one instruction: the virtual call at 8260C600 loads its method from +132 on USA and from +136
# on Europe. It runs after the allocation. The path (r4), the block size (r5) and the allocation itself are the same.
PIN='88770b26de0bfb6cd41a31ce6c76e22a9945de415157ce7c1400fe141a7d9b17' if EUROPE else \
    '9c259f66f68c3330f2d17950fbc96657df961ea9fd6d94daf8074ed75d05ee5f'


def adapt(here,root,jobs,source,put,one):
    from next.camera_hook import block
    original=root/'source/xexrecomp_port/generated/game/ppc_recomp.40.cpp'
    if hashlib.sha256(block(source(original),0x8260C3E8).encode()).hexdigest()!=PIN:
        raise RuntimeError('Unreviewed movie player function')
    unit=source(jobs.get('ppc40',original))
    unit=one(unit,ENTRY,ENTRY+'\n    gamma_movies::reserve(ctx,base);')
    header='#include "ppc_recomp_shared.h"'
    unit=one(unit,header,header+'\nnamespace gamma_movies {void reserve(PPCContext&,uint8_t*);}')
    jobs['ppc40']=put('movie_memory_unit_40.cpp',unit)
    jobs['+movie_memory']=put('movie_memory.cpp',source(here/'next/movie_memory.cpp'))
    print('PC movies: larger replacements from enabled mods',flush=True)
