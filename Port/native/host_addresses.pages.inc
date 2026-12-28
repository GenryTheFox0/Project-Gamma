// The shared Windows section reports its committed pages in all views.
// Only write-watch history remains separate from the Windows page table.
static std::atomic<uint64_t> pcMapVersion{1};
static void ChangedMapping() { pcMapVersion.fetch_add(1, std::memory_order_release); }

bool Commit(uint32_t va, uint32_t size) {
    if (!size || InPhysical(va)) return true;
    if (uint64_t(va) + size > kPhysical64k) return false;
    std::lock_guard<std::recursive_mutex> lock(g_lock);
    if (!VirtualAlloc(g_base+va, size, MEM_COMMIT, PAGE_READWRITE)) return false;
    ChangedMapping();
    return true;
}

void Decommit(uint32_t va, uint32_t size) {
    if (!size || uint64_t(va) + size > kPhysical64k) return;
    std::lock_guard<std::recursive_mutex> lock(g_lock);
    if (VirtualFree(g_base+va, size, MEM_DECOMMIT)) ChangedMapping();
}

bool IsCommitted(uint32_t va) {
    // Private spans expire on mapping changes. Committed shared backing
    // stays committed for the process lifetime even when a block is freed.
    // Never cache a negative result for a physical view.
    struct LastRange { uintptr_t start, limit; uint64_t version; bool committed; };
    thread_local LastRange ranges[9]{};
    const bool physical = InPhysical(va);
    auto& last = ranges[physical ? 1 + ((va >> 20) & 7) : 0];
    const auto p = reinterpret_cast<uintptr_t>(g_base) + va;
    const auto version = physical ? 0 : pcMapVersion.load(std::memory_order_acquire);
    if (version == last.version && p >= last.start && p < last.limit) return last.committed;
    MEMORY_BASIC_INFORMATION info{};
    if (!g_base || !VirtualQuery(reinterpret_cast<void*>(p), &info, sizeof(info))) return false;
    if (physical && info.State != MEM_COMMIT) return false;
    const auto start = reinterpret_cast<uintptr_t>(info.BaseAddress);
    last = {start, start+info.RegionSize, version, info.State == MEM_COMMIT};
    return last.committed;
}
