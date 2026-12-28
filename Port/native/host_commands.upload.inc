// Native CPU -> renderer publication. The 6534 global points to a device
// slot (not necessarily the object passed as the first argument of Lock).
// Preserve the worker's atomic range summary in the title's memory, but use
// the same ordered PC queue as draws instead of writing WAIT_REG_MEM and
// coherency packets into an unused console ring.
namespace {
struct UploadSpan {
    uint32_t first, end;
    uint32_t page() const { return first & ~4095u; }
    uint32_t bytes() const { return ((end+4095u)&~4095u)-page(); }
};

// 82884E30. High word = greatest end, low word = smallest start. The
// title also drains it with a single 64-bit compare/exchange at 82884EA0.
void MergeUpload(uint32_t address,UploadSpan span) {
    auto* p=static_cast<uint64_t*>(HostPtr(address));
    auto before=__atomic_load_n(p,__ATOMIC_ACQUIRE);
    for(;;){
        const uint64_t old=__builtin_bswap64(before);
        const auto first=std::min(uint32_t(old),span.first);
        const auto end=std::max(uint32_t(old>>32),span.end);
        const auto next=__builtin_bswap64((uint64_t(end)<<32)|first);
        if(__atomic_compare_exchange_n(p,&before,next,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))return;
    }
}

bool RefreshUpload(uint32_t va,uint32_t count,uint32_t thread,uint32_t* result) {
    // Unknown address spaces and wrapped ranges stay with the original
    // routine. No partial publication before all checks have succeeded.
    if(!mem::InPhysical(va) || !count || va>=0xfffff000u)return false;
    const uint32_t first=mem::PhysicalFromVirtual(va);
    if(count>mem::kPhysicalSize-first)return false;
    const UploadSpan span{first,first+count};
    uint32_t summary=0;
    if(thread){
        const auto slot=R32(0x83100ADCu);
        if(!slot || !mem::IsCommitted(slot))return false;
        const auto dev=R32(slot);
        if(!dev || (dev&7u) || dev>UINT32_MAX-11832u ||
           !mem::IsCommitted(dev+10888) || !mem::IsCommitted(dev+11824))return false;
        if(R32(dev+10888)!=thread)summary=dev+11824;
    }
    if(summary)MergeUpload(summary,span);
    if(result)*result=summary;
    {
        std::lock_guard lock(g_lock);
        if(g_backend)gpu::RefreshUpload(*g_backend,span.page(),span.bytes());
        else mem::Unwatch(mem::VirtualFromPhysical(span.page()),span.bytes());
    }
    if(g_g3_qa){
        static std::atomic<uint64_t> count{0};
        const auto n=count.fetch_add(1,std::memory_order_relaxed)+1;
        if(n==1 || n%4096==0)
            LOGR("PC GPU: upload ranges=%llu first=%08X size=%u worker=%d",n,span.page(),span.bytes(),int(summary!=0));
    }
    return true;
}

bool RefreshForThread(PPCContext& ctx,uint32_t data,uint32_t bytes,uint32_t* result) {
    const auto pcr=uint32_t(ctx.r[13]);
    if(!pcr || pcr>UINT32_MAX-260 || !mem::IsCommitted(pcr+256))return false;
    const auto thread=R32(pcr+256);
    if(!thread || thread>UINT32_MAX-336 || !mem::IsCommitted(thread+332))return false;
    const auto id=R32(thread+332);
    return id && RefreshUpload(data,bytes,id,result);
}
} // namespace

// Lock still performs the game's fence check, returns the proper address
// alias, records its range and updates the resource's lock count. Replace
// just the embedded coherency command between those operations.
extern "C" bool GammaLockUpload(PPCContext& ctx,uint32_t data,uint32_t bytes) {
    return !::hulk::xex6534::g_host_services.Enabled() && RefreshForThread(ctx,data,bytes,nullptr);
}
