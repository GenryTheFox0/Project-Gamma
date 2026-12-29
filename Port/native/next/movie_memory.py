"""Let mods replace movies with larger pictures. Apply before the pause map adapter, which also edits unit 40."""
import hashlib

ENTRY='PPC_FUNC(__imp__sub_8260C3E8) {'
PIN='88770b26de0bfb6cd41a31ce6c76e22a9945de415157ce7c1400fe141a7d9b17'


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
