// Driver callback recovered from 828DD248 -> 828BC518. The Windows
// output thread owns the single-mix cycle and the 256-frame queue.
// A worker owns the per-voice CPU state in multithreaded graphs. Dispatch
// it directly using the title's existing synchronization objects, without
// a copied wait-list, a simulated interrupt or a second set of voice owners.
extern "C" void sub_828DD508(PPCContext&,uint8_t*);
extern "C" void sub_828BBA18(PPCContext&,uint8_t*);
extern "C" void sub_828BBB88(PPCContext&,uint8_t*);
extern "C" void sub_828C0920(PPCContext&,uint8_t*);
#include "voice_events.inc"
namespace gamma_pc {
bool MixCycle(PPCContext& ctx,uint32_t mixer) {
    using namespace kernel;
    constexpr uint32_t gate=0x82e43adcu;
    auto& section=*static_cast<pc_sync::Critical*>(HostPtr(gate));
    auto* thread=Current();
    section.enter(thread->kthread);
    const auto workers=R32(mixer+304);
    if(workers>1 || !R32(mixer+64)){
        section.leave();return false;
    }
    const auto sp=uint32_t(ctx.r[1])-192;
    W32(sp,uint32_t(ctx.r[1]));
    PPCContext job=ctx;
    job.r[1]=sp;
    job.lr=0;
    W32(mixer+300,R32(uint32_t(ctx.r[13])+256));
    bool output=true;
    if(workers==1){
        auto lane=voiceJob.load();
        if(lane&&lane->mixer==mixer)output=lane->submit();
        else{
            kernel::SetEvent(*FromPointer(0x8307dd80u));
            output=Wait({FromPointer(0x8307dd70u),FromPointer(0x8307dd4cu)},false,INT64_MAX,false)==0;
        }
    }else{
        job.r[3]=mixer; sub_828BBA18(job,g_base);
        job.r[3]=mixer;job.r[4]=1;sub_828BBB88(job,g_base);
    }
    const uint32_t mixBus=R32(mixer+64);
    const uint32_t send=mixBus?R32(R32(mixBus)+68):0;
    if(output&&send){
        uint32_t result;
        if(send==0x828dd508u){
            job.r[3]=mixBus;
            sub_828DD508(job,g_base);
            result=uint32_t(job.r[3]);
        }else result=uint32_t(CallGuest(job,send,{mixBus}));
        if(int32_t(result)<0)AtomicAdd32(0x8307dd98u,1);
    }
    W32(mixer+300,0);
    sub_828C0920(job,g_base);
    section.leave();
    static std::atomic_flag once=ATOMIC_FLAG_INIT;
    if(!once.test_and_set()&&std::getenv("GAMMA_QA_MUTE"))
        LOGR("GAMMA Windows voice mix active: workers=%u, bus=%08X",workers,send);
    return true;
}
}
