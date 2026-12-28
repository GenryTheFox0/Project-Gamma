// Compiled into d3d9.cpp after the desktop command adapters. Only one
// primary renderer is allowed by this title. Keep its ownership distinct
// from recording devices, debug observers and external command buffers.
namespace {
struct DesktopSubmission {
    uint32_t device=0;
    uint32_t status=0;              // CPU-visible fence and wait flag
    uint32_t primaryBytes=0,secondaryBytes=0,segmentBytes=0;
    uint32_t fallback=0;            // allocated only by an actual legacy writer
};
DesktopSubmission desktopSubmission;
std::atomic<uint32_t> desktopOwner{0};
std::atomic<uint32_t> lazyOwner{0};

bool DeviceWindow(uint32_t p,uint32_t bytes){
    if(!p || (p&3) || uint64_t(p)+bytes>0x100000000ull)return false;
    for(uint64_t a=p&~4095u;a<uint64_t(p)+bytes;a+=4096)
        if(!mem::IsCommitted(uint32_t(a)))return false;
    return true;
}

bool PcSubmissionActive(uint32_t dev){
    return dev && desktopOwner.load(std::memory_order_acquire)==dev;
}

// 828869C0's CPU contract is deliberately small. The query notifications
// and the Windows frame clock need these two records, not a second GPU.
bool StartDesktopSubmission(uint32_t dev,uint32_t config){
    if(!DeviceWindow(dev,22400) || !DeviceWindow(config,24) ||
       desktopOwner.load(std::memory_order_acquire) || (R8(dev+10940)&0x80) ||
       R32(dev+21532) || R32(dev+21676) || R32(dev+21652)==2 ||
       R32(config+8) || R32(config+16))return false;
    // A reconfigured or partially initialized device keeps its original
    // ownership and cleanup path. Never take over another allocator's data.
    for(unsigned off:{48u,52u,56u,10896u,10900u,10952u,14836u,14840u,14896u,14904u,14928u})
        if(R32(dev+off))return false;
    auto defaults=[](uint32_t val,uint32_t fallback){return val?val:fallback;};
    const uint32_t primary=defaults(R32(config+4),0x8000u);
    const uint32_t secondary=defaults(R32(config+12),0x200000u);
    const uint32_t slices=defaults(R32(config+20),32u);
    // Preserve the option to service an uncommon generated packet path.
    if(primary<4096 || (primary&(primary-1)) || primary>0x1000000u ||
       secondary>0x4000000u || secondary/slices<4096 || (secondary&3))return false;
    const uint32_t status=mem::AllocSystem(128,128);
    if(!status)return false;
    std::memset(HostPtr(status),0,128);
    const uint32_t next=defaults(R32(dev+10908),3);
    W32(dev+10896,status);
    W32(dev+10900,status+96);
    W32(dev+10908,next);
    W32(status,next-2);
    W32(status+4,R32(dev+14920)&3u);
    W16(dev+10924,1);W16(dev+10926,2048);
    desktopSubmission={dev,status,primary,secondary,secondary/slices,0};
    lazyOwner.store(dev,std::memory_order_release);
    desktopOwner.store(dev,std::memory_order_release);
    if(g_g3_qa)LOGR("PC graphics: device=%08X CPU status=%08X bytes=128 reservedRingBytes=0 deferred=%u+%u",
                    dev,status,primary,secondary);
    return true;
}

void RetireDesktopSubmission(uint32_t dev){
    const auto old=desktopSubmission;
    desktopOwner.store(0,std::memory_order_release);
    lazyOwner.store(0,std::memory_order_release);
    desktopSubmission={};
    W32(dev+10896,0);W32(dev+10900,0);
    if(old.fallback){
        for(unsigned off:{48u,52u,56u,10952u,14896u,14900u,14904u,14908u,
                          14912u,14916u,14924u,14928u,14936u})W32(dev+off,0);
    }
    // CPU writeback jobs already queued still reference status. Retire on
    // the render owner after those jobs instead of freeing it on this thread.
    auto release=[old]{
        if(old.fallback)mem::FreePhysical(old.fallback);
        mem::FreeSystem(old.status);
    };
    if(g_backend)g_backend->Run([release](gpu::Backend&,uint64_t){release();});
    else release();
    if(g_g3_qa)LOGR("PC graphics: retire device=%08X fallbackBytes=%u",dev,
                    old.fallback?old.primaryBytes+old.secondaryBytes:0u);
}
} // namespace

extern "C" bool GraphicsOwnsDevice(uint32_t dev){return PcSubmissionActive(dev);}

extern "C" bool GraphicsSetDevice(PPCContext& ctx){
    const auto dev=uint32_t(ctx.r[3]),config=uint32_t(ctx.r[4]);
    std::lock_guard lock(g_lock);
    if(PcSubmissionActive(dev)){
        RetireDesktopSubmission(dev);
        if(!config){ctx.r[3]=0;return true;}
    }
    if(!config || ::hulk::xex6534::g_host_services.Enabled() ||
       app::Get().renderer!=app::Renderer::D3D12 ||
       !StartDesktopSubmission(dev,config))return false;
    ctx.r[3]=0;
    return true;
}

// Re-establish actual writable storage before any unsupported packet path
// reads its cursor. This is separate from the desktop state machine. Merely
// querying capacity or finishing a native draw cannot open this path.
extern "C" void GraphicsRequireStorage(uint32_t dev,uint32_t pc){
    if(!dev || lazyOwner.load(std::memory_order_acquire)!=dev)return;
    std::lock_guard lock(g_lock);
    auto& d=desktopSubmission;
    if(d.device!=dev || d.fallback)return;
    const uint32_t bytes=d.primaryBytes+d.secondaryBytes;
    const uint32_t memory=mem::AllocPhysical(bytes,4,0,UINT32_MAX,4096);
    if(!memory){
        LOGE("PC graphics: compatibility allocation failed at %08X, size=%u",pc,bytes);
        gpu::NoRenderer();
        return;
    }
    const uint32_t base=memory+d.primaryBytes;
    const uint32_t end=base+d.secondaryBytes-4;
    const uint32_t limit=base+(d.segmentBytes&~3u);
    W32(end,0x0BADF00Du);
    W32(dev+14896,memory);W32(dev+14900,d.primaryBytes/4-1);
    W32(dev+14904,base);W32(dev+14908,end);W32(dev+14912,d.segmentBytes);
    W32(dev+14916,0);W32(dev+14924,base);W32(dev+14928,base);
    W32(dev+14936,d.secondaryBytes/4);
    W32(dev+52,limit);W32(dev+56,limit-160);
    W32(d.status+4,(base-4)|(R32(dev+14920)&3u));
    W32(dev+48,base-4);
    d.fallback=memory;
    lazyOwner.store(0,std::memory_order_release);
    LOGR("PC graphics: compatibility storage materialized at %08X bytes=%u",pc,bytes);
}
