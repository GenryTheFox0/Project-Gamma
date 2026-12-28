// Calls used by the title's imports that used to end at a missing export.
// These adapters operate on the PC allocator and the live title handle set.
namespace mem {uint32_t ProtectDataPages(uint32_t&,uint32_t&,uint32_t,uint32_t&);}
namespace kernel {
KERNEL_EXPORT(0x10D, ObOpenObjectByName) {
    if(!a[0]||!a[3])return kInvalidParameter;
    std::string name;auto existing=Named(a[0],name);
    if(name.empty())return kObjectNameInvalid;
    if(!existing)return kObjectNameNotFound;
    W32(a[3],NewHandle(std::move(existing)));
    return kSuccess;
}
KERNEL_EXPORT(0xE1, NtProtectVirtualMemory){
    if(!a[0]||!a[1]||!a[3]||a[4])return kInvalidParameter;
    uint32_t address=R32(a[0]),length=R32(a[1]),old{};
    uint32_t status=mem::ProtectDataPages(address,length,a[2],old);
    if(status)return status;
    W32(a[0],address);W32(a[1],length);W32(a[3],old);
    return kSuccess;
}

KERNEL_EXPORT(0x196, XexGetModuleSection) {
    if(a[0]!=g_title_module)return kInvalidHandle;
    if(!a[1]||!a[2]||!a[3])return kInvalidParameter;
    std::string name=ReadCString(a[1]);
    for(auto& resource:gamma_data::active.resources){
        if(name!=resource.name)continue;
        W32(a[2],resource.va);W32(a[3],resource.size);return kSuccess;
    }
    return kObjectNameNotFound;
}
KERNEL_EXPORT(0x1A2, XexUnloadImageAndExitThread) {
    // All supported modules are statically owned by the player. A retiring
    // worker must never free the executable of the other running threads.
    ExitThread(a[1]);
}
KERNEL_EXPORT(0xE3, NtQueueApcThread){
    auto owner=FromHandle(a[0]);
    if(!owner)return kInvalidHandle;
    if(owner->type!=ObjType::Thread)return kObjectTypeMismatch;
    if(!a[1])return kInvalidParameter;
    QueueApc(*static_cast<Thread*>(owner.get()),a[1],a[2],a[3],a[4]);
    return kSuccess;
}
KERNEL_EXPORT(0xAE, KeTryToAcquireSpinLockAtRaisedIrql){
    return AtomicCompareSwap32(a[0],0,Current()->kthread)?1u:0u;
}
KERNEL_EXPORT(0x0A, ExAllocatePoolWithTag){
    auto bytes=a[0];
    if(!bytes||bytes>mem::kSystemEnd-mem::kSystemBase)return 0;
    return mem::AllocSystem(bytes,bytes>=4096?4096:64);
}
KERNEL_EXPORT(0x0F, ExFreePool){
    if(a[0]>=mem::kSystemBase&&a[0]<mem::kSystemEnd)mem::FreeSystem(a[0]);
    return 0;
}
KERNEL_EXPORT(0xB9, MmAllocatePhysicalMemory){
    return mem::AllocPhysical(a[1],a[2],0,UINT32_MAX,0);
}
KERNEL_EXPORT(0x11A, RtlCompareMemory){
    // Number of matching bytes in the common prefix.
    const auto src=a[0],dst=a[1],size=a[2];
    if(size==0||src==dst)return size;
    if(uint64_t(src)+size>0x100000000ull||uint64_t(dst)+size>0x100000000ull)return 0;
    const auto* x=g_base+src;
    const auto* y=g_base+dst;
    uint32_t offset=0;
    while(size-offset>=16 && !std::memcmp(x+offset,y+offset,16))offset+=16;
    while(offset<size&&x[offset]==y[offset])++offset;
    return offset;
}
}
