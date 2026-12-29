// The title's start-up is a list of numbered steps: 1 load, 2 legal screen, 3 to 6 logo movies, 7 prepare the menu,
// 8 autosave notice, 9 open the title screen. Returning from a mission already jumps from 1 to 7. This makes the same
// jump at start-up and passes over step 8.
#include <cstdint>
#include "cpu/ppc_ops.h"
#include "core/log.h"

namespace gamma_startup {
extern bool skipIntro;

void step(PPCContext& ctx,uint8_t* base){
    if(!skipIntro)return;
    constexpr uint32_t kStep=44,kShown=48,kTimer=52;
    const uint32_t object=uint32_t(ctx.r[3]);
    const uint32_t now=ppc_ld32(base+object+kStep);
    const uint32_t next=now>=2&&now<=6?7:now==8?9:now;
    if(next==now)return;
    ppc_st32(base+object+kStep,next);
    ppc_stf32(base+object+kTimer,0.f);
    base[object+kShown]=0;
    LOGR("PC start-up: step %u -> %u",now,next);
}
}
