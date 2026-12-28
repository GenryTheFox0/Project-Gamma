// This code is embedded inside namespace mem. Low addresses remain
// contiguous for the compiled title, but every ordinary or large virtual
// allocation has its own real Windows AllocationBase and commitment.
using HostGaps = std::map<uintptr_t, size_t>;
static HostGaps pcGaps[3];  // ordinary, large, stacks. Only unallocated placeholders.
static FARPROC MemoryProc(const char* name) {
    for (auto dll : {L"kernel32.dll", L"kernelbase.dll"})
        if (auto h = GetModuleHandleW(dll)) if (auto proc = GetProcAddress(h, name)) return proc;
    return nullptr;
}
static auto pcAllocate = reinterpret_cast<decltype(&VirtualAlloc2)>(MemoryProc("VirtualAlloc2"));
static auto pcRegion = reinterpret_cast<decltype(&QueryVirtualMemoryInformation)>(MemoryProc("QueryVirtualMemoryInformation"));
static auto pcMap = reinterpret_cast<decltype(&MapViewOfFile3)>(MemoryProc("MapViewOfFile3"));

static bool MapWindowEnd(uint8_t* w, uint64_t size, HANDLE ram) {
    // 4 KiB-offset views wrap at physical page zero. The same bytes back
    // the 64 KiB and 16 MiB views and the below-zero displacement edge.
    const auto self = GetCurrentProcess();
    auto* last = w + size - kPage;
    if (!pcAllocate(self, w, size, MEM_RESERVE | MEM_RESERVE_PLACEHOLDER, PAGE_NOACCESS, nullptr, 0))
        return false;
    if (!VirtualFree(w, size-kPage, MEM_RELEASE | MEM_PRESERVE_PLACEHOLDER)) {
        VirtualFree(w, 0, MEM_RELEASE);
        return false;
    }
    if (!pcMap(ram, self, w, kPhysicalSize-size+kPage, size-kPage,
               MEM_REPLACE_PLACEHOLDER, PAGE_READWRITE, nullptr, 0)) {
        VirtualFree(w, 0, MEM_RELEASE);
        VirtualFree(last, 0, MEM_RELEASE);
        return false;
    }
    if (pcMap(ram, self, last, 0, kPage, MEM_REPLACE_PLACEHOLDER, PAGE_READWRITE, nullptr, 0)) return true;
    UnmapViewOfFile(w);
    VirtualFree(last, 0, MEM_RELEASE);
    return false;
}

static bool MapSpace(uint8_t* b, HANDLE ram) {
    if (!ram || !pcAllocate || !pcMap) return false;
    // Nothing below acquires C++ container storage after mapping begins.
    HostGaps gaps[3];
    try {
        gaps[0].emplace(reinterpret_cast<uintptr_t>(b+kVirtualBase), kVirtualEnd-kVirtualBase);
        gaps[1].emplace(reinterpret_cast<uintptr_t>(b+kLargeBase), kLargeEnd-kLargeBase);
        gaps[2].emplace(reinterpret_cast<uintptr_t>(b+kStackBase), kStackEnd-kStackBase);
    } catch (const std::bad_alloc&) {
        SetLastError(ERROR_NOT_ENOUGH_MEMORY);
        return false;
    }
    auto placeholder = [&](uint32_t first, uint32_t end) {
        return pcAllocate(GetCurrentProcess(), b+first, end-first, MEM_RESERVE | MEM_RESERVE_PLACEHOLDER,
                          PAGE_NOACCESS, nullptr, 0) == b+first;
    };
    const bool guard = VirtualAlloc(b, kVirtualBase, MEM_RESERVE, PAGE_NOACCESS) == b;
    const bool ordinary = guard && placeholder(kVirtualBase, kVirtualEnd);
    const bool large = ordinary && placeholder(kLargeBase, kLargeEnd);
    const bool stacks = large && placeholder(kStackBase, kStackEnd);
    const bool high = stacks && VirtualAlloc(b+kStackEnd, kPhysical64k-kStackEnd, MEM_RESERVE,
                                             PAGE_NOACCESS) == b+kStackEnd;
    const bool smallView = high && MapViewOfFileEx(ram, FILE_MAP_ALL_ACCESS, 0, 0,
                                                  kPhysicalSize, b+kPhysical64k) == b+kPhysical64k;
    const bool bigView = smallView && MapViewOfFileEx(ram, FILE_MAP_ALL_ACCESS, 0, 0,
                                                     kPhysicalSize, b+kPhysical16m) == b+kPhysical16m;
    const bool edge = bigView && VirtualAlloc(b+kSpace, kEdge, MEM_RESERVE, PAGE_NOACCESS) == b+kSpace;
    const bool wrapped = edge && MapWindowEnd(b+kPhysical4k, kPhysicalSize, ram);
    if (wrapped && MapWindowEnd(b-kEdge, kEdge, ram)) {
        for (unsigned i = 0; i < 3; ++i) pcGaps[i].swap(gaps[i]);
        return true;
    }
    const DWORD error = GetLastError();
    // A competing reservation may have won the race for the hint. Only
    // unwind ranges this attempt successfully claimed.
    if (wrapped) {
        UnmapViewOfFile(b+kPhysical4k);
        UnmapViewOfFile(b+kPhysical4k+kPhysicalSize-kPage);
    }
    if (edge) VirtualFree(b+kSpace, 0, MEM_RELEASE);
    if (bigView) UnmapViewOfFile(b+kPhysical16m);
    if (smallView) UnmapViewOfFile(b+kPhysical64k);
    if (high) VirtualFree(b+kStackEnd, 0, MEM_RELEASE);
    if (stacks) VirtualFree(b+kStackBase, 0, MEM_RELEASE);
    if (large) VirtualFree(b+kLargeBase, 0, MEM_RELEASE);
    if (ordinary) VirtualFree(b+kVirtualBase, 0, MEM_RELEASE);
    if (guard) VirtualFree(b, 0, MEM_RELEASE);
    SetLastError(error);
    return false;
}

// Called only before publication of g_base, with no private allocations.
static void DropInitialSpace(uint8_t* b) {
    for (auto* ptr : {b-kEdge, b-kPage, b+kPhysical64k, b+kPhysical16m, b+kPhysical4k,
                      b+kPhysical4k+kPhysicalSize-kPage}) UnmapViewOfFile(ptr);
    for (auto* ptr : {b, b+kVirtualBase, b+kLargeBase, b+kStackBase, b+kStackEnd, b+kSpace})
        VirtualFree(ptr, 0, MEM_RELEASE);
    for (auto& gaps : pcGaps) gaps.clear();
}
