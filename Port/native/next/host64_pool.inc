// Native host pointers throughout both pools. The 32-bit interfaces below
// translate only at the title boundary. The physical pool uses one canonical
// Windows view; other views stay aliases, never separate owners.
static_assert(sizeof(uintptr_t) == 8 && sizeof(size_t) == 8);
constexpr uint32_t kSystemLimit = 0x7FC80000u; // leave the original service area untouched

class HostArena {
    using Intervals = std::map<uintptr_t, size_t>;
    Intervals free_, live_;
    uintptr_t origin_ = 0;
    size_t bytes_ = 0;
    bool shared_ = false;

    static uintptr_t down(uintptr_t value) noexcept { return value & ~uintptr_t(kPage-1); }
    static uintptr_t up(uintptr_t value) noexcept { return down(value + kPage-1); }

    // For private memory, only the complete pages inside an existing free
    // span can require commitment. Boundary pages with another live block
    // are already present and must retain their data and protection.
    bool prepare(uintptr_t first, uintptr_t last, uintptr_t address, size_t length) const {
        if (shared_) {
            auto* p = reinterpret_cast<uint8_t*>(address);
            // The canonical address is also the address Unwatch accepts.
            Unwatch(uint32_t(address-reinterpret_cast<uintptr_t>(g_base)), uint32_t(length));
            MEMORY_BASIC_INFORMATION info{};
            if (VirtualQuery(p, &info, sizeof(info)) && info.State == MEM_COMMIT &&
                info.Protect == PAGE_READWRITE && info.RegionSize >= length) return true;
            return VirtualAlloc(p, length, MEM_COMMIT, PAGE_READWRITE) == p;
        }
        const auto begin = std::max(up(first), down(address));
        const auto end = std::min(down(last), up(address+length));
        if (begin >= end) return true;
        auto* p = reinterpret_cast<void*>(begin);
        if (VirtualAlloc(p, end-begin, MEM_COMMIT, PAGE_READWRITE) != p) return false;
        ChangedMapping();
        return true;
    }

    uint8_t* claim(Intervals::iterator gap, uintptr_t address, size_t length) {
        const uintptr_t first = gap->first, last = first + gap->second;
        // Stage every potentially throwing allocation before acquiring any
        // pages. Exchange map nodes, so neither rollback nor release needs
        // a fresh metadata allocation, even on a depleted host heap.
        Intervals pieces;
        if (first < address) pieces.emplace(first, address-first);
        if (address+length < last) pieces.emplace(address+length, last-address-length);
        if (!prepare(first, last, address, length)) return nullptr;
        auto owner = free_.extract(gap);
        owner.key() = address;
        owner.mapped() = length;
        live_.insert(std::move(owner));
        free_.merge(pieces);
        bytes_ += length;
        auto* data = reinterpret_cast<uint8_t*>(address);
        std::memset(data, 0, length);
        return data;
    }

public:
    HostArena() = default;
    HostArena(uint8_t* origin, size_t skip, size_t end, bool shared)
        : origin_(reinterpret_cast<uintptr_t>(origin)), shared_(shared) {
        free_.emplace(origin_+skip, end-skip);
    }

    // 'low' and 'end' are offsets at the ABI boundary, not addresses.
    // Alignment is relative to the original view, even when ASLR chooses
    // a host base that is not a multiple of the requested alignment.
    uint8_t* allocate(size_t size, size_t alignment, size_t low, size_t end) {
        if (!size || !alignment || (alignment & (alignment-1)) || low >= end || size > end-low)
            return nullptr;
        const uintptr_t minimum = origin_+low, maximum = origin_+end;
        try {
            if (shared_) {
                for (auto it = free_.lower_bound(maximum); it != free_.begin();) {
                    --it;
                    const auto last = std::min(it->first+it->second, maximum);
                    if (last < minimum+size) break;
                    if (last < it->first+size) continue;
                    const auto address = origin_ + ((last - origin_ - size) & ~(alignment-1));
                    if (address < it->first || address < minimum) continue;
                    return claim(it, address, size);
                }
            } else {
                for (auto it = free_.begin(); it != free_.end() && it->first < maximum; ++it) {
                    if (it->second < size) continue;
                    const auto off = std::max(it->first, minimum) - origin_;
                    const auto address = origin_ + ((off + alignment-1) & ~(alignment-1));
                    if (address + size <= std::min(it->first+it->second, maximum))
                        return claim(it, address, size);
                }
            }
        } catch (const std::bad_alloc&) {}
        return nullptr;
    }

    void release(uint8_t* address) {
        auto at = live_.find(reinterpret_cast<uintptr_t>(address));
        if (at == live_.end()) return;
        const auto first = at->first, last = first+at->second;
        bytes_ -= at->second;
        auto hole = free_.insert(live_.extract(at)).position;
        auto right = std::next(hole);
        if (right != free_.end() && right->first == last) {
            hole->second += right->second;
            free_.erase(right);
        }
        if (hole != free_.begin()) {
            auto left = std::prev(hole);
            if (left->first + left->second == first) {
                left->second += hole->second;
                free_.erase(hole);
                hole = left;
            }
        }
        // SEC_RESERVE backing is shared with the renderer and stays mapped.
        // For private storage decommit exactly the pages newly made empty.
        if (shared_) return;
        const auto begin = std::max(up(hole->first), down(first));
        const auto end = std::min(down(hole->first+hole->second), up(last));
        if (begin < end && VirtualFree(reinterpret_cast<void*>(begin), end-begin, MEM_DECOMMIT))
            ChangedMapping();
    }

    size_t size(const uint8_t* p) const {
        const auto it = live_.find(reinterpret_cast<uintptr_t>(p));
        return it == live_.end() ? 0 : it->second;
    }
    size_t bytes() const noexcept { return bytes_; }
};

static HostArena pcSystem, pcPhysical;
static void InitHostPools(uint8_t* base) {
    // Both arenas are staged, so a failed loader retry cannot reuse
    // pointers from an abandoned mapping.
    HostArena system(base, kSystemBase, kSystemLimit, false);
    HostArena physical(base+kPhysical64k, kLargePage, kPhysicalSize, true);
    pcSystem = std::move(system);
    pcPhysical = std::move(physical);
}
