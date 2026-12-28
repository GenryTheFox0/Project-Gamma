// This isolated comparison is generated in a temporary directory.
#include "kernel/exports.h"
#include <cassert>
#include <cstdio>
#include <thread>
#include <array>
namespace logx { void Write(Level, const char*, ...) {} }
// INSERT MEMORY
namespace kernel {
uint8_t* g_base = nullptr;
ExportFn registered[1024]{};
void RegisterExport(Library lib, uint32_t ordinal, ExportFn fn) {
    assert(lib == Library::Kernel && ordinal < 1024 && !registered[ordinal]);
    registered[ordinal] = fn;
}
}
// INSERT EXPORTS

static FILE* trace;
static uint32_t Call(unsigned ordinal, std::initializer_list<uint32_t> args) {
    PPCContext ctx{};
    unsigned n = 3;
    for (auto v : args) ctx.r[n++] = v;
    assert(kernel::registered[ordinal]);
    kernel::registered[ordinal](ctx, kernel::g_base);
    return uint32_t(ctx.r[3]);
}
static unsigned sampled = 0, windowsOwned = 0;
static void Sample(uint32_t address) {
    mem::RegionInfo r{};
    assert(mem::QueryVirtual(address, r));
    auto stats = mem::Query();
    std::fprintf(trace, "%08X %08X %08X %08X %08X %08X %08X %08X %08X %08X %08X\n", address, r.base,
                 r.alloc_base, r.alloc_protect, r.size, r.state, r.protect, r.type, stats.virtual_committed,
                 mem::AllocationSize(address), unsigned(mem::IsCommitted(address)));
    if (r.state != MEM_FREE && address < mem::kLargeEnd) {
        MEMORY_BASIC_INFORMATION native{};
        assert(VirtualQuery(mem::Base()+address, &native, sizeof(native)));
        ++sampled;
        if (native.AllocationBase == mem::Base()+r.alloc_base) ++windowsOwned;
        assert(native.State == r.state && native.Protect == r.protect);
    }
}

int main() {
    using namespace mem;
    using kernel::W32;
    using kernel::R32;
    assert(Init());
    kernel::g_base = Base();
    trace = std::fopen("trace.txt", "wb");
    assert(trace);
    ReserveImage(0x82000000u, 0x14A0000u);
    Sample(0x82004001);
    Sample(0x8340E180);
    Sample(0x10000);
    Sample(kLargeBase+7);
    const uint32_t args = AllocSystem(256);
    assert(args && IsCommitted(args));
    const auto initial = Query().virtual_committed;
    assert(initial == 0x14A0000u/kPage);
    // Real kernel exports with big-endian arguments and output structures.
    W32(args, 0x421234); W32(args+4, 0x12000);
    assert(!Call(0xCC,{args,args+4,kMemReserve,4,0}));
    auto start = R32(args), bytes = R32(args+4);
    assert(start == 0x420000 && bytes == 0x20000);
    Sample(start);
    assert(!IsCommitted(start+4096));
    W32(args,start+4100); W32(args+4,0x5101);
    assert(!Call(0xCC,{args,args+4,kMemCommit,4,0}) && R32(args)==start+4096 && R32(args+4)==0x6000);
    assert(IsCommitted(start+4096) && !IsCommitted(start+0x7000));
    assert(Call(0xC5,{start+0x1000}) == 0x1F000);
    assert(!Call(0xEE,{start+4100,args+64}) && R32(args+64)==start+4096 && R32(args+76)==0x6000);
    W32(args+128,0x1c);
    assert(!Call(0xC6,{args+128}) && R32(args+148)==(initial+6)*4096);
    W32(args,start+0x2005); W32(args+4,113);
    assert(!Call(0xE1,{args,args+4,PAGE_READONLY,args+8,0}) && R32(args+8)==4);
    if (HOST_ADDRESS_TEST) assert(Call(0xC4,{start+0x2000}) == PAGE_READONLY);
    for (auto at : {0, 0x1000, 0x2001, 0x3008, 0x7000, 0x1ffff}) Sample(start+at);
    assert(!Call(0xE1,{args,args+4,PAGE_READWRITE,args+8,0}) && R32(args+8)==2);
    W32(start+8192,0xBADBEEF);
    assert(!Call(0xDC,{args,args+4,kMemDecommit}));
    assert(!IsCommitted(start+8192));
    Sample(start+8192);
    assert(!Call(0xCC,{args,args+4,kMemCommit,4}) && !R32(start+8192));
    Sample(start+8192);
    assert(!Call(0xDC,{args,args+4,kMemRelease}) && R32(args)==start && R32(args+4)==bytes);
    assert(Query().virtual_committed == initial);
    Sample(start);

    uint32_t seed = 0x534507F1u;
    auto next = [&] {
        seed ^= seed<<13; seed ^= seed>>17; seed ^= seed<<5;
        return seed;
    };
    struct Slot { uint32_t address = 0, size = 0; };
    std::array<Slot, 96> slots{};
    unsigned allocations = 0;
    for (unsigned i = 0; i < 4096; ++i) {
        auto& current = slots[next()%slots.size()];
        const uint32_t random = next();
        if (!current.address) {
            uint32_t type = kMemReserve;
            if (random & 1) type |= kMemLargePages;
            if (random & 2) type |= kMemTopDown;
            if (random & 4) type |= kMemCommit;
            current.size = 1 + (next() % 0x50000);
            assert(!AllocateVirtual(current.address, current.size, type, 4));
            ++allocations;
            Sample(current.address);
            Sample(current.address+current.size-7);
            continue;
        }
        const uint32_t granule = current.address >= kLargeBase ? kLargePage : kPage;
        uint32_t offset = (next() % (current.size / granule)) * granule;
        uint32_t where = current.address + offset + 13, length = granule - 27;
        switch (random%6) {
            case 0:
            case 1:
                assert(!FreeVirtual(where, length, kMemRelease));
                assert(where == current.address && length == current.size);
                current = {};
                Sample(where);
                break;
            case 2:
                assert(!FreeVirtual(where, length, kMemDecommit));
                assert(!IsCommitted(where));
                Sample(where);
                break;
            case 3:
                if (!IsCommitted(where)) {
                    uint32_t old = 0;
                    assert(ProtectDataPages(where,length,PAGE_READONLY,old) == 0xC000002Du);
                    break;
                }
                {
                    uint32_t old = 0;
                    assert(!ProtectDataPages(where,length,PAGE_READONLY,old) && old == PAGE_READWRITE);
                    Sample(where);
                    assert(!ProtectDataPages(where,length,PAGE_READWRITE,old) && old == PAGE_READONLY);
                }
                break;
            default:
                assert(!AllocateVirtual(where,length,kMemCommit,4) && IsCommitted(where));
                assert(where == current.address + offset && length == granule);
                W32(where, i); assert(R32(where) == i);
                Sample(where);
                break;
        }
        if (current.address) Sample(current.address+current.size-19);
    }
    for (auto& s : slots)
        if (s.address) assert(!FreeVirtual(s.address,s.size,kMemRelease));
    assert(Query().virtual_committed == initial);
    Sample(kVirtualBase);
    Sample(kLargeBase);

    // A fully coalesced window can be reserved again in one operation
    // without committing any of its pages.
    for (auto [addr, span] : {Slot{kVirtualBase,kVirtualEnd-kVirtualBase}, Slot{kLargeBase,kLargeEnd-kLargeBase}}) {
        assert(!AllocateVirtual(addr,span,kMemReserve,4));
        Sample(addr+123);
        assert(!FreeVirtual(addr,span,kMemRelease));
    }
    auto stack = AllocStack(0xA000);
    assert(stack && IsCommitted(stack-1) && !IsCommitted(stack-0x10001));
    FreeStack(stack);
    assert(!IsCommitted(stack-1));
    // The device views must still alias after closing the mapping handle.
    const uint32_t va = AllocPhysical(0x20000,kMemLargePages,0,UINT32_MAX,0);
    assert(va && IsCommitted(va));
    const auto pa = PhysicalFromVirtual(va);
    const auto big = kPhysical16m + pa, small = kPhysical4k+pa-kPage;
    W32(va,0x12345678);
    assert(R32(big)==0x12345678 && R32(small)==0x12345678);
    const auto changed = Writes();
    assert(Watch(pa, 4096));
    W32(small,0xAABBCCDD);
    assert(Writes()==changed+1 && R32(va)==0xAABBCCDD && R32(big)==0xAABBCCDD);
    assert(Watch(pa,4096));
    Unwatch(va, 4096);
    assert(Writes()==changed+2);
    FreePhysical(va);
    if (HOST_ADDRESS_TEST) {
        assert(sampled == windowsOwned);
        // Avoid intentionally sending these across the old unchecked range
        // arithmetic. Native reservations must stay separate on rejection.
        uint32_t first = 0, len = 0x10000;
        assert(!AllocateVirtual(first,len,kMemReserve|kMemCommit,4));
        uint32_t second = first+len, len2 = 0x10000;
        assert(!AllocateVirtual(second,len2,kMemReserve|kMemCommit,4));
        W32(second,0xA77A33u);
        uint32_t point = first+len-8, range = 4096, previous = 0;
        assert(FreeVirtual(point,range,kMemDecommit) != 0 && R32(second)==0xA77A33u);
        assert(ProtectDataPages(point,range,PAGE_READONLY,previous) != 0 && R32(second)==0xA77A33u);
        assert(AllocateVirtual(point,range,kMemCommit,4) != 0);
        range = UINT32_MAX;
        assert(AllocateVirtual(point,range,kMemReserve,4) != 0 && R32(second)==0xA77A33u);
        assert(!FreeVirtual(first,len,kMemRelease) && !FreeVirtual(second,len2,kMemRelease));
    } else assert(!windowsOwned);
    // Independent workers using the same two address spaces.
    std::array<std::thread,4> threads;
    for (auto& t : threads) t = std::thread([] {
        for (unsigned i = 0; i < 96; ++i) {
            uint32_t at = 0, length = 20000;
            assert(!AllocateVirtual(at,length,kMemCommit|(i%2 ? kMemLargePages : 0),4));
            assert(IsCommitted(at));
            kernel::W32(at,i);
            assert(kernel::R32(at) == i);
            assert(!FreeVirtual(at,length,kMemRelease));
        }
    });
    for (auto& t : threads) t.join();
    assert(Query().virtual_committed == initial);
    FreeSystem(args);
    assert(!std::fclose(trace));
    std::printf("PASS: %s, %u allocations, native AllocationBase %u/%u, 4 workers, aliases, writes and guard pages\n",
                HOST_ADDRESS_TEST ? "Windows" : "baseline", allocations, windowsOwned, sampled);
}
