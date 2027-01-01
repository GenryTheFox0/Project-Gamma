// Embedded inside namespace mem, in place of Reservation and its commit,
// permissions and allocation maps. g_lock serializes changes to pcGaps.
static uint64_t pcVirtualPages = 0;
static uint32_t pcImageBase = 0, pcImageBytes = 0;
static uintptr_t NativeAddress(uint32_t offset) { return reinterpret_cast<uintptr_t>(g_base) + offset; }
static uint32_t TitleOffset(const void* ptr) { return uint32_t(reinterpret_cast<uintptr_t>(ptr) - NativeAddress(0)); }
static bool IsImage(uint32_t va) { return va >= pcImageBase && va-pcImageBase < pcImageBytes; }
static HostGaps& FreePlaceholders(uint32_t va) { return pcGaps[va >= kStackBase ? 2 : va >= kLargeBase]; }
static uint32_t PageSize(uint32_t va) { return va >= kLargeBase ? kLargePage : kPage; }

bool PrepareNativeImage(uint32_t base, uint32_t size) {
    std::lock_guard<std::recursive_mutex> lock(g_lock);
    EnsureRanges();
    const uint32_t first = base & ~(kLargePage - 1);
    const auto end = (uint64_t(base) + size + kLargePage - 1) & ~uint64_t(kLargePage - 1);
    if (!size || first < kKernelDataBase+kKernelDataSize || end > kPhysical64k || !Commit(first, uint32_t(end-first))) {
        LOGE("PC memory: cannot map title data at %08X+%X", base, size);
        return false;
    }
    pcImageBase = first;
    pcImageBytes = uint32_t(end-first);
    return true;
}
void ReserveImage(uint32_t base, uint32_t size) { (void)PrepareNativeImage(base, size); }

using NativeRegion = WIN32_MEMORY_REGION_INFORMATION;
static bool WindowsRegion(uint8_t* address, NativeRegion& out) {
    if (pcRegion && pcRegion(GetCurrentProcess(), address, MemoryRegionInfo, &out, sizeof(out), nullptr))
        return true;
    // Some loader/API-set combinations expose no named region-info export.
    // Walk the same Windows allocation by contiguous protection runs.
    MEMORY_BASIC_INFORMATION info{};
    if (!VirtualQuery(address, &info, sizeof(info)) || info.Type != MEM_PRIVATE) return false;
    out = {};
    out.AllocationBase = info.AllocationBase;
    out.AllocationProtect = info.AllocationProtect;
    out.Private = 1;
    auto* p = static_cast<uint8_t*>(info.AllocationBase);
    while (VirtualQuery(p, &info, sizeof(info)) && info.AllocationBase == out.AllocationBase) {
        if (!info.RegionSize) return false;
        out.RegionSize += info.RegionSize;
        if (info.State == MEM_COMMIT) out.CommitSize += info.RegionSize;
        p += info.RegionSize;
    }
    return out.RegionSize != 0;
}

static bool Allocation(uint32_t va, NativeRegion& out, bool stack = false) {
    const auto first = stack ? kStackBase : (va >= kLargeBase ? kLargeBase : kVirtualBase);
    const auto end = stack ? kStackEnd : (va >= kLargeBase ? kLargeEnd : kVirtualEnd);
    if (va < first || va >= end || !WindowsRegion(g_base+va, out)) return false;
    const auto ptr = reinterpret_cast<uintptr_t>(out.AllocationBase);
    return out.Private && !FreePlaceholders(va).contains(ptr) &&
           ptr >= NativeAddress(first) && ptr + out.RegionSize <= NativeAddress(end);
}

static uint32_t NativeAllocationRemaining(uint32_t va) {
    if (IsImage(va)) return pcImageBytes - (va - pcImageBase);
    NativeRegion region{};
    if (!Allocation(va, region)) return 0;
    return uint32_t(region.RegionSize) - (va - TitleOffset(region.AllocationBase));
}

static DWORD DataProtection(uint32_t request) {
    // Code has already been compiled into this application. Console cache
    // flags and executable bits do not belong on these Windows data pages.
    switch (request & 0xFF) {
        case PAGE_READONLY: return PAGE_READONLY;
        case PAGE_NOACCESS: return PAGE_NOACCESS;
        default: return PAGE_READWRITE;
    }
}

static uint32_t ReportMapping(const void* where, size_t bytes, uint32_t& base, uint32_t& size) {
    base = TitleOffset(where);
    size = uint32_t(bytes);
    ChangedMapping();
    return 0;
}

static uint32_t BindPrivate(uint32_t& base, uint32_t& size, uint32_t type, uint32_t protect, bool stack = false) {
    const bool large = base ? base >= kLargeBase : (type & kMemLargePages) != 0;
    const auto lo = stack ? kStackBase : (large ? kLargeBase : kVirtualBase);
    const auto hi = stack ? kStackEnd : (large ? kLargeEnd : kVirtualEnd);
    const auto requested = base & ~(kLargePage - 1);
    const uint64_t bytes = ((uint64_t(base) + size + kLargePage - 1) & ~uint64_t(kLargePage - 1)) - requested;
    auto& gaps = FreePlaceholders(lo);
    auto it = gaps.end();
    uintptr_t location = 0;
    if (base) {
        if (requested < lo || requested+bytes > hi) return kStatusConflictingAddresses;
        location = NativeAddress(requested);
        it = gaps.upper_bound(location);
        if (it == gaps.begin()) return kStatusConflictingAddresses;
        --it;
        if (location+bytes > it->first+it->second) return kStatusConflictingAddresses;
    } else {
        if (bytes > hi-lo) return kStatusNoMemory;
        if (type & kMemTopDown) {
            for (auto rev = gaps.rbegin(); rev != gaps.rend(); ++rev) {
                if (rev->second < bytes) continue;
                it = std::prev(rev.base());
                location = it->first + it->second - bytes;
                break;
            }
        } else {
            it = std::find_if(gaps.begin(), gaps.end(), [bytes](const auto& pair) { return pair.second >= bytes; });
            if (it != gaps.end()) location = it->first;
        }
        if (it == gaps.end()) return kStatusNoMemory;
    }
    // Preallocate any gap nodes before the Windows mapping changes.
    const auto [start, extent] = *it;
    const uintptr_t end = start+extent;
    HostGaps split;
    if (start < location) split.emplace(start, location-start);
    if (location+bytes < end) split.emplace(location+bytes, end-location-bytes);
    auto* const where = reinterpret_cast<void*>(location);
    if (!split.empty() && !VirtualFree(where, bytes, MEM_RELEASE | MEM_PRESERVE_PLACEHOLDER))
        return kStatusNoMemory;
    const DWORD flags = MEM_RESERVE | MEM_REPLACE_PLACEHOLDER | (type & kMemCommit);
    if (pcAllocate(GetCurrentProcess(), where, bytes, flags, DataProtection(protect), nullptr, 0) != where) {
        if (!split.empty() && !VirtualFree(reinterpret_cast<void*>(start), extent,
                                            MEM_RELEASE | MEM_COALESCE_PLACEHOLDERS)) {
            auto node = gaps.extract(it);
            node.key() = location;
            node.mapped() = bytes;
            gaps.insert(std::move(node));
            gaps.merge(split);
        }
        return kStatusNoMemory;
    }
    gaps.erase(it);
    gaps.merge(split);
    if (!stack && (flags & MEM_COMMIT)) pcVirtualPages += bytes / kPage;
    return ReportMapping(where, bytes, base, size);
}

static uint32_t ReturnPlaceholder(const NativeRegion& region, uint32_t& base, uint32_t& size) {
    auto& gaps = FreePlaceholders(base);
    const auto start = reinterpret_cast<uintptr_t>(region.AllocationBase);
    const auto bytes = region.RegionSize;
    auto [middle, fresh] = gaps.emplace(start, bytes);
    if (!fresh) return kStatusMemoryNotAllocated;
    if (!VirtualFree(region.AllocationBase, bytes, MEM_RELEASE | MEM_PRESERVE_PLACEHOLDER)) {
        gaps.erase(middle);
        return kStatusMemoryNotAllocated;
    }
    auto left = middle, right = std::next(middle);
    if (left != gaps.begin()) {
        auto prev = std::prev(left);
        if (prev->first+prev->second == start) left = prev;
    }
    auto end = start+bytes;
    if (right != gaps.end() && right->first == end) {
        end += right->second;
        ++right;
    }
    const auto length = end-left->first;
    if (length != bytes && VirtualFree(reinterpret_cast<void*>(left->first), length,
                                       MEM_RELEASE | MEM_COALESCE_PLACEHOLDERS)) {
        left->second = length;
        gaps.erase(std::next(left), right);
    }
    if (base < kStackBase) pcVirtualPages -= region.CommitSize / kPage;
    return ReportMapping(region.AllocationBase, bytes, base, size);
}

static uint32_t ChangeCommit(const NativeRegion& region, uint32_t& base, uint32_t& size, bool commit) {
    const uint32_t page = PageSize(base);
    const uint32_t first = base & ~(page - 1);
    const uint32_t start = TitleOffset(region.AllocationBase);
    const uint64_t limit = start + region.RegionSize;
    const uint64_t end = size ? ((uint64_t(base)+size+page-1) & ~uint64_t(page-1)) : limit;
    if (first < start || end <= first || end > limit) return kStatusConflictingAddresses;
    if (commit) {
        if (!VirtualAlloc(g_base+first, end-first, MEM_COMMIT, region.AllocationProtect))
            return kStatusNoMemory;
    } else if (!VirtualFree(g_base+first, end-first, MEM_DECOMMIT)) {
        return kStatusNotCommitted;
    }
    NativeRegion updated{};
    ChangedMapping();
    if (!Allocation(first, updated)) return kStatusNotCommitted;
    pcVirtualPages -= region.CommitSize / kPage;
    pcVirtualPages += updated.CommitSize / kPage;
    base = first;
    size = uint32_t(end-first);
    return 0;
}

uint32_t AllocateVirtual(uint32_t& base, uint32_t& size, uint32_t type, uint32_t protect) {
    std::lock_guard<std::recursive_mutex> lock(g_lock);
    EnsureRanges();
    if (!size || base >= kLargeEnd) return kStatusInvalidParameter;
    if ((type & kMemReserve) || (!base && (type & kMemCommit))) {
        try { return BindPrivate(base, size, type, protect); }
        catch (const std::bad_alloc&) { return kStatusNoMemory; }
    }
    if (!(type & kMemCommit)) return kStatusInvalidParameter;
    NativeRegion region{};
    if (!Allocation(base, region)) return kStatusNotCommitted;
    return ChangeCommit(region, base, size, true);
}

uint32_t FreeVirtual(uint32_t& base, uint32_t& size, uint32_t type) {
    std::lock_guard<std::recursive_mutex> lock(g_lock);
    NativeRegion region{};
    if (!Allocation(base, region)) return kStatusMemoryNotAllocated;
    if (type & kMemRelease) {
        try { return ReturnPlaceholder(region, base, size); }
        catch (const std::bad_alloc&) { return kStatusNoMemory; }
    }
    if (!(type & kMemDecommit)) return kStatusInvalidParameter;
    return ChangeCommit(region, base, size, false);
}

uint32_t ProtectDataPages(uint32_t& address, uint32_t& length, uint32_t mode, uint32_t& old) {
    constexpr uint32_t badProtection = 0xC0000045u;
    if (!length || address < kVirtualBase || uint64_t(address)+length > kLargeEnd)
        return kStatusInvalidParameter;
    if (mode != PAGE_READONLY && mode != PAGE_NOACCESS && mode != PAGE_READWRITE) return badProtection;
    const auto first = address & ~(kPage-1u), end = (address+length+kPage-1u) & ~(kPage-1u);
    std::lock_guard<std::recursive_mutex> lock(g_lock);
    NativeRegion region{};
    if (!Allocation(first, region) || end > TitleOffset(region.AllocationBase)+region.RegionSize)
        return kStatusConflictingAddresses;
    DWORD previous = 0;
    if (!VirtualProtect(g_base+first, end-first, mode, &previous))
        return region.CommitSize < region.RegionSize ? kStatusNotCommitted : badProtection;
    address = first;
    length = end-first;
    old = previous;
    ChangedMapping();
    return 0;
}

bool QueryVirtual(uint32_t addr, RegionInfo& out) {
    std::lock_guard<std::recursive_mutex> lock(g_lock);
    out = {};
    if (addr >= kLargeEnd && !IsImage(addr)) return false;
    MEMORY_BASIC_INFORMATION native{};
    if (!VirtualQuery(g_base+addr, &native, sizeof(native))) return false;
    out.base = TitleOffset(native.BaseAddress);
    out.size = uint32_t(native.RegionSize);
    if (addr < kVirtualBase || (addr < kLargeEnd &&
        FreePlaceholders(addr).contains(reinterpret_cast<uintptr_t>(native.AllocationBase)))) {
        if (addr < kVirtualBase) {
            auto next = pcGaps[0].find(NativeAddress(kVirtualBase));
            if (next != pcGaps[0].end()) out.size += uint32_t(next->second);
        }
        out.state = MEM_FREE;
        out.protect = PAGE_NOACCESS;
        return true;
    }
    out.state = native.State;
    out.protect = native.Protect;
    out.type = native.Type;
    out.alloc_base = TitleOffset(native.AllocationBase);
    out.alloc_protect = native.AllocationProtect;
    if (IsImage(addr)) {
        out.alloc_base = pcImageBase;
        out.alloc_protect = PAGE_READWRITE;
        out.size = std::min(out.size, pcImageBase+pcImageBytes-out.base);
    }
    return true;
}
