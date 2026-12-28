// One private Windows reservation per translated stack, including the
// inaccessible low 64 KiB. No shadow map of stack tops or allocation sizes.
uint32_t AllocStack(uint32_t size) {
    if (!size || size > kStackEnd-kStackBase-kLargePage) return 0;
    std::lock_guard<std::recursive_mutex> lock(g_lock);
    uint32_t first = 0, span = size + kLargePage;
    try {
        if (BindPrivate(first, span, kMemReserve | kMemCommit, PAGE_READWRITE, true)) return 0;
    } catch (const std::bad_alloc&) { return 0; }
    if (!VirtualFree(g_base+first, kLargePage, MEM_DECOMMIT)) {
        FreeStack(first+span);
        return 0;
    }
    ChangedMapping();
    return first+span;
}

void FreeStack(uint32_t top) {
    if (top <= kStackBase || top > kStackEnd || (top & (kLargePage-1))) return;
    std::lock_guard<std::recursive_mutex> lock(g_lock);
    NativeRegion region{};
    if (!Allocation(top-1, region, true) ||
        TitleOffset(region.AllocationBase) + region.RegionSize != top) return;
    uint32_t start = TitleOffset(region.AllocationBase), span = uint32_t(region.RegionSize);
    try {
        if (!ReturnPlaceholder(region, start, span)) return;
    } catch (const std::bad_alloc&) {}
    // A failed placeholder merge must not retain committed stack pages.
    Decommit(start, span);
    LOGE("PC memory: could not restore stack placeholder at %08X", start);
}
