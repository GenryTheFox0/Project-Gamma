"""Use the common city set's authored second tier only on building visuals.

The original bounds object and all street, block, character, physics and
destruction owners remain unchanged. No new resource requests are introduced.
Requires a successful observation of both model keys in the shared dataset.
"""

def implementation(here,source,one):
    p=here/'next'
    return one(source(p/'distance_lod.inc'),'#include "distance_models.inc"',source(p/'distance_models.inc'))


def observer(unit,one,pin):
    pin(unit,'PPC_FUNC(__imp__sub_82671790) {',
        '510467db3b44bde1b5fc7aad056d3dc073560f2e89acf51838b4edc8a7d107e0')
    anchor='#include "ppc_recomp_shared.h"'
    unit=one(unit,anchor,anchor+'''
namespace gamma_city::buildings {void received(uint32_t,uint32_t);}''')
    # 82671790 resolves the archive owner from the name of the current
    # group. The two display component constructors use 82E67C6C (Models).
    anchor='// 82671964 or r4, r3, r3'
    return one(unit,anchor,'''if(uint32_t(r30)==0x82e67c6cu && uint32_t(r3)!=0 &&
       ppc_ld32(PPC_DISP(r3,8))==0x82e67c6cu &&
       ppc_ld32(PPC_DISP(r3,12))==ppc_ld32(PPC_DISP(r1,84)))
        gamma_city::buildings::received(ppc_ld32(PPC_DISP(r1,84)),ppc_ld32(PPC_DISP(r1,88)));
    '''+anchor)


def visual(unit,one,pin):
    pin(unit,'PPC_FUNC(__imp__sub_82356AA0) {',
        '2b774c871e628b6775b71ec294b8718352d7b730b80c3605bf716f6f6f7f7b84')
    entry='PPC_FUNC(__imp__sub_82356720) {'
    pin(unit,entry,'6f511e71fa05f8e04d95f09f0baa0ffb8c34e6005a81ebdaa2a5b57054e5b2cf')
    anchor='#include "ppc_recomp_shared.h"'
    unit=one(unit,anchor,anchor+'''
namespace gamma_city::buildings {
uint32_t choose(uint32_t,uint32_t);
void observed(uint32_t,uint32_t,uint32_t,uint32_t);
}''')
    unit=one(unit,entry,entry+'\n    uint32_t cityVisualId=0;')
    anchor='// 82356868 stw r26, 80(r1)\n\tppc_st32(PPC_DISP(r1, 80), r26);'
    unit=one(unit,anchor,'''// 82356868: only the temporary visual descriptor changes.
    cityVisualId=gamma_city::buildings::choose(uint32_t(r26),uint32_t(r28));
    ppc_st32(PPC_DISP(r1,80),cityVisualId);''')
    # 8225ADD0 already acquired the retail model in the bounds component.
    # The second attachment at 823568A0 normally assigns that same model
    # again. Keep its original reference when using a different visual.
    start=unit.index('// 823568A0 bl 0x8211E820')
    stop=unit.index('// 823568A4 lwz r4, 0(r31)',start)
    call=unit[start:stop]
    return one(unit,call,'''if(cityVisualId==uint32_t(r26)){
    '''+call+'''}else{
        const auto bounds=uint32_t(r3)?ppc_ld32(PPC_DISP(r3,148)):0;
        gamma_city::buildings::observed(uint32_t(r26),cityVisualId,
            uint32_t(r4)?ppc_ld32(PPC_DISP(r4,12)):0,bounds?ppc_ld32(PPC_DISP(bounds,12)):0);
    }
    ''')
