// Production bindings for the specific Xbox 360 USA GameStop revision.
#include <cstdint>
#include "cpu/ppc_context.h"
#include "kernel/kernel.h"
#include "kernel/memory.h"
#include "core/log.h"
namespace gamma_movie { bool Tick(PPCContext&,uint8_t*); bool Drained(uint32_t); void Release(); }
namespace d3d { bool QueueFrameReady(uint32_t); bool QueueAfterGpu(uint32_t,uint32_t,uint32_t); }
namespace {
uint32_t ReadWord(uint32_t addr) {
    if (!addr || (addr & 3u) || !mem::IsCommitted(addr)) return 0xDEADDEADu;
    return kernel::R32(addr);
}
}
extern "C" void __imp__sub_82886858(PPCContext&,uint8_t*);
extern "C" void sub_82886858(PPCContext& ctx,uint8_t* base) {
    const auto flags=uint32_t(ctx.r[4]), cb=uint32_t(ctx.r[5]), data=uint32_t(ctx.r[6]);
    if(uint32_t(ctx.lr)==0x8263B2F0u && cb==0x8263B1E0u && flags==1 &&
       d3d::QueueFrameReady(data)){
        // The sole caller immediately assigns r3. Preserve the ring pointer.
        ctx.r[3]=ReadWord(uint32_t(ctx.r[3])+48u);
        return;
    }
    const auto caller=uint32_t(ctx.lr);
    // Each of the remaining four USA callers overwrites r3 before using
    // it. They need a completion in submission order, never a PM4 packet.
    const bool simple=caller==0x8263D050u ||
         ((caller==0x8288AFE4u||caller==0x8288B654u||caller==0x8289FBACu) && cb==0x8289E8A0u);
    const bool valid=cb&&!(cb&3u)&&mem::IsCommitted(cb);
    if(simple&&valid&&d3d::QueueAfterGpu(cb,data,flags)){
        ctx.r[3]=ReadWord(uint32_t(ctx.r[3])+48u);return;
    }
    __imp__sub_82886858(ctx,base);
    if(valid&&!d3d::QueueAfterGpu(cb,data,flags))
        LOGE("GAMMA: GPU callback enqueue failed at %08X",cb);
}
extern "C" void __imp__sub_8260C848(PPCContext&,uint8_t*);
extern "C" void sub_8260C848(PPCContext& ctx,uint8_t* base) {
    const auto obj=uint32_t(ctx.r[3]);
    if(gamma_movie::Tick(ctx,base))return;
    __imp__sub_8260C848(ctx,base);

    if(ctx.r[3] && gamma_movie::Drained(ReadWord(obj+88)))ctx.r[3]=0;
}
extern "C" void __imp__sub_825DDDC0(PPCContext&,uint8_t*);
extern "C" void sub_825DDDC0(PPCContext& ctx,uint8_t* base) {
    // At the regular EoR playback cleanup, the player has been destroyed.
    if(uint32_t(ctx.lr)==0x821ECC64u && !(uint32_t(ctx.r[31])&255)
          && !ReadWord(uint32_t(ctx.r[27])-8140u))gamma_movie::Release();
    __imp__sub_825DDDC0(ctx,base);
}
