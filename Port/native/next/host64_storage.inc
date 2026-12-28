uint32_t AllocPhysical(uint32_t size, uint32_t protect, uint32_t lowest, uint32_t highest, uint32_t align) {
    std::lock_guard<std::recursive_mutex> lock(g_lock);
    if (!g_base || size > kPhysicalSize || align > kPhysicalSize) return 0;
    const uint32_t page = PhysicalPage(protect);
    const size_t count = std::max((size_t(size)+page-1) & ~size_t(page-1), size_t(page));
    const size_t alignment = std::max(align,page);
    auto* p = pcPhysical.allocate(count, alignment, lowest, std::min<size_t>(size_t(highest)+1,kPhysicalSize));
    if (!p) {
        LOGE("PC memory: cannot allocate %zu shared bytes in %08X..%08X, alignment %zu", count, lowest, highest, alignment);
        return 0;
    }
    const auto offset = uintptr_t(p)-uintptr_t(g_base+kPhysical64k);
    return WindowAddress(page, uint32_t(offset));
}

static uint8_t* CanonicalView(uint32_t va) {
    return g_base + kPhysical64k + PhysicalFromVirtual(va);
}
void FreePhysical(uint32_t va) {
    if (!InPhysical(va)) return;
    std::lock_guard<std::recursive_mutex> lock(g_lock);
    pcPhysical.release(CanonicalView(va));
}

uint8_t* AllocateSystemStorage(size_t bytes, size_t alignment) {
    if (!g_base || bytes > kSystemLimit-kSystemBase || alignment > (size_t(1)<<32)) return nullptr;
    std::lock_guard<std::recursive_mutex> lock(g_lock);
    const size_t rounded = std::max<size_t>((bytes + 15) & ~size_t(15), 16);
    return pcSystem.allocate(rounded, std::max<size_t>(alignment,16), kSystemBase, kSystemLimit);
}
void ReleaseSystemStorage(uint8_t* data) {
    if (!data) return;
    std::lock_guard<std::recursive_mutex> lock(g_lock);
    pcSystem.release(data);
}
uint32_t SystemAddress(const uint8_t* data) {
    const auto offset = uintptr_t(data) - uintptr_t(g_base);
    return offset >= kSystemBase && offset < kSystemLimit ? uint32_t(offset) : 0u;
}

// 32-bit compatibility entry points for caller-visible allocations.
uint32_t AllocSystem(uint32_t size, uint32_t align) {
    return SystemAddress(AllocateSystemStorage(size, align));
}
void FreeSystem(uint32_t va) {
    if (g_base && va >= kSystemBase && va < kSystemLimit) ReleaseSystemStorage(g_base+va);
}
