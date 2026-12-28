// USA GameStop: the engine's frame-ready notification at 8263B2EC
// queues 8263B1E0 -> 826DD030 -> 828AB3F8 -> NtReleaseSemaphore.
// Take ownership of that same wait object before queueing work. No ring
// packet or guest-thread round-trip is needed on this single path.
bool QueueFrameReady(uint32_t address){
    if(!address || (address&3u) || !mem::IsCommitted(address))return false;
    auto ready=kernel::FromHandle(R32(address));
    if(!ready||ready->type!=kernel::ObjType::Semaphore)return false;
    std::lock_guard lock(g_lock);
    if(g_hulk_gpu_fence_failed.load(std::memory_order_acquire))return false;
    auto* backend=Backend();
    backend->Run([ready=std::move(ready)](gpu::Backend& renderer,uint64_t){
        if(!renderer.WaitForEventQuery()){
            g_hulk_gpu_fence_failed.store(true,std::memory_order_release);
            return;
        }
        uint32_t status=0;
        kernel::ReleaseSemaphore(*ready,1,status);
    });
    const auto marker=g_hulk_gpu_fence_barrier_value.fetch_add(1,std::memory_order_relaxed)+1;
    backend->Signal(&g_hulk_gpu_fence_barrier,__builtin_bswap32(marker));
    return true;
}
