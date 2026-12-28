"""Share proof of committed backing pages across every physical alias."""
def adapt(here,jobs,source,put,one):
    memory=source(jobs['kernel/memory'])
    header=source(here/'pc_graphics/include/committed_pages.hpp').removeprefix('#pragma once\n')
    a=memory.index('bool IsCommitted(uint32_t va) {')
    b=memory.index('\n}',a)+2
    memory=header+'\n'+memory[:a]+'''static pc_graphics::SharedCommitment<kPhysicalSize,kPage> knownShared;
bool IsCommitted(uint32_t va) {
    if(!g_base)return false;
    const auto p=reinterpret_cast<uintptr_t>(g_base)+va;
    const bool shared=InPhysical(va);
    const uint32_t offset=shared?PhysicalFromVirtual(va):0;
    if(shared && knownShared.known(offset))return true;
    // Private mappings and negative answers have a bounded lifetime.
    const auto epoch=pcMapVersion.load(std::memory_order_acquire);
    thread_local pc_graphics::RangeLookup<1024> recent;
    bool answer;
    if(!shared && recent.find(p,epoch,answer))return answer;
    MEMORY_BASIC_INFORMATION info{};
    if(!VirtualQuery(reinterpret_cast<void*>(p),&info,sizeof(info)))return false;
    const bool ok=info.State==MEM_COMMIT;
    if(shared){
        if(ok)knownShared.publish(offset,1);
    }else if(pcMapVersion.load(std::memory_order_acquire)==epoch){
        recent.add(p,reinterpret_cast<uintptr_t>(info.BaseAddress),info.RegionSize,epoch,ok);
    }
    return ok;
}'''+memory[b:]
    memory=one(memory,'''            if (VirtualQuery(p, &info, sizeof(info)) && info.State == MEM_COMMIT &&
                info.Protect == PAGE_READWRITE && info.RegionSize >= length) return true;
            return VirtualAlloc(p, length, MEM_COMMIT, PAGE_READWRITE) == p;''','''            const bool prepared=(VirtualQuery(p,&info,sizeof(info)) && info.State==MEM_COMMIT &&
                info.Protect==PAGE_READWRITE && info.RegionSize>=length) ||
                VirtualAlloc(p,length,MEM_COMMIT,PAGE_READWRITE)==p;
            if(prepared)knownShared.publish(PhysicalFromVirtual(uint32_t(address-reinterpret_cast<uintptr_t>(g_base))),length);
            return prepared;''')
    jobs['kernel/memory']=put('pc_pages.cpp',memory)
