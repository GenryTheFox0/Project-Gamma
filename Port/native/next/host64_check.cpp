#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "kernel/exports.h"
#include "title_descriptor.hpp"
#include <windows.h>
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdio>
#include <thread>
#include <vector>

namespace logx { void Write(Level,const char*,...) {} }
static unsigned privateCalls=0, sharedCalls=0;
static bool failPrivate=false, failShared=false;
static void* ProbeAlloc(void* pointer,size_t bytes,DWORD type,DWORD protect) {
    if (type==MEM_COMMIT && mem::Base()) {
        const auto displacement=uintptr_t(pointer)-uintptr_t(mem::Base());
        if (displacement>=mem::kSystemBase && displacement<0x7FC80000) {
            ++privateCalls;
            if (failPrivate) return nullptr;
        }
        if (displacement>=mem::kPhysical64k && displacement<mem::kPhysical16m) {
            ++sharedCalls;
            if (failShared) return nullptr;
        }
    }
    return VirtualAlloc(pointer,bytes,type,protect);
}
// INSERT MEMORY

namespace kernel {
uint8_t* g_base=nullptr;
void ForgetUnstartedThread(Thread*) { assert(false); }
constexpr uint32_t kdata_XexExecutableModuleHandle=mem::kKernelDataBase;
// INSERT STARTUP
}

namespace probe {
using namespace mem;
static std::vector<uint32_t> trace;
static unsigned sys, shared;
static void capture(uint32_t address) {
    const auto s=Query();
    trace.insert(trace.end(), {address,AllocationSize(address),s.system_used,s.virtual_committed,
                               s.physical_used,s.available_pages});
}
static bool committed(uint32_t addr) {
    MEMORY_BASIC_INFORMATION info{};
    assert(VirtualQuery(Base()+addr,&info,sizeof(info)));
    return info.State==MEM_COMMIT;
}
static void privatePage() {
    std::array<uint32_t,256> addresses;
    const auto before=privateCalls;
    for(unsigned i=0;i<addresses.size();++i) {
        auto p=addresses[i]=AllocSystem(16,16);
        assert(p==kSystemBase+i*16 && AllocationSize(p)==16);
        assert(!kernel::R32(p));
        kernel::W32(p,0xCC000000u+i);
        capture(p);
    }
    sys=privateCalls-before;
    for(unsigned i=0;i<addresses.size();i+=2) FreeSystem(addresses[i]);
    assert(committed(kSystemBase));
    for(unsigned i=1;i<addresses.size();i+=2) {
        assert(kernel::R32(addresses[i])==0xCC000000u+i);
        FreeSystem(addresses[i]);
    }
    assert(committed(kSystemBase)==!HOST64_PROBE);
    assert(IsCommitted(kSystemBase)==!HOST64_PROBE);
    capture(kSystemBase);
    // The middle allocation straddles both neighbors' pages. Decommit
    // only the page that becomes fully free; preserve both live marks.
    const auto a=AllocSystem(64,16), b=AllocSystem(2*kPage,16), c=AllocSystem(112,16);
    assert(c==b+2*kPage);
    kernel::W32(a,0x44CC1122); kernel::W32(c,0x55661122);
    FreeSystem(b);
    assert(committed(a) && committed(c) && committed(b+kPage)==!HOST64_PROBE);
    assert(kernel::R32(a)==0x44CC1122 && kernel::R32(c)==0x55661122);
    assert(AllocSystem(2*kPage,16)==b);
    assert(kernel::R32(a)==0x44CC1122 && kernel::R32(c)==0x55661122);
    assert(!kernel::R32(b) && !kernel::R32(b+kPage));
    FreeSystem(a); FreeSystem(c); FreeSystem(b);
    failPrivate=true;
    assert(!AllocSystem(4096,16));
    failPrivate=false;
    assert(AllocSystem(4096,16)==kSystemBase);
    FreeSystem(kSystemBase);
#if HOST64_PROBE
    assert(!AllocateSystemStorage(size_t(1)<<35,16));
    assert(!AllocateSystemStorage(16,size_t(1)<<39));
    assert(!SystemAddress(reinterpret_cast<uint8_t*>(uintptr_t(Base())+(1ull<<32)+kSystemBase)));
    auto* p=AllocateSystemStorage(77,64);
    assert(p==Base()+kSystemBase && uintptr_t(p)>UINT32_MAX && pcSystem.size(p)==80);
    assert(SystemAddress(p)==kSystemBase);
    ReleaseSystemStorage(p);
    assert(!pcSystem.bytes());
#endif
}
static void physicalViews() {
    const auto before=sharedCalls;
    for(unsigned i=0;i<96;++i) {
        auto a=AllocPhysical(1024,4,0,UINT32_MAX,0);
        assert(a && !kernel::R32(a));
        const uint32_t pa=PhysicalFromVirtual(a);
        const std::array<uint32_t,3> views{kPhysical64k+pa,kPhysical16m+pa,kPhysical4k+pa-kPage};
        const auto prior=Writes();
        assert(Watch(pa,4));
        kernel::W32(views[i%3],0xAA550001u+i);
        for (auto v:views) {
            assert(kernel::R32(v)==0xAA550001u+i && AllocationSize(v)==kPage);
            assert(PhysicalFromVirtual(v)==pa && IsCommitted(v));
            capture(v);
        }
        assert(Writes()==prior+1);
        trace.push_back(uint32_t(WriteSum(pa,4)));
        FreePhysical(views[(i+1)%3]);
        assert(!AllocationSize(a));
    }
    shared=sharedCalls-before;
    failShared=true;
    assert(!AllocPhysical(8192,4,0x30000,0x4FFFF,0));
    failShared=false;
    auto fixed=AllocPhysical(8192,4,0x30000,0x4FFFF,0);
    assert(fixed && PhysicalFromVirtual(fixed)==0x4E000);
    capture(fixed);
    FreePhysical(fixed);
    auto big=AllocPhysical(1,kMem16mbPages,0x1000000,0x2ffffff,0);
    assert(big==kPhysical16m+0x2000000 && AllocationSize(big)==0x1000000);
    kernel::W32(big+0xfffffc,0xF00DBAAD);
    assert(kernel::R32(kPhysical64k+0x2fffffc)==0xF00DBAAD);
    capture(big);
    FreePhysical(big);
    assert(!AllocPhysical(4096,4,0x11000,0x11FFE,0));
    assert(!AllocPhysical(UINT32_MAX,4,0,UINT32_MAX,0));
}
struct Live { uint32_t va=0, extent=0, mark=0; bool shared=false; };
static void verify(const Live& entry) {
    assert(AllocationSize(entry.va)==entry.extent);
    assert(kernel::R32(entry.va)==entry.mark && kernel::R32(entry.va+entry.extent-4)==~entry.mark);
}
static void churn() {
    uint32_t seed=0x534507F1u;
    auto random=[&] {seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;return seed;};
    std::array<Live,96> slots{};
    auto release=[](Live& block) {
        verify(block);
        if (block.shared) FreePhysical(block.va); else FreeSystem(block.va);
        assert(!AllocationSize(block.va));
        block={};
    };
    for(unsigned iteration=0;iteration<4096;++iteration) {
        auto& current=slots[random()%slots.size()];
        if (current.va) {
            auto old=current.va;
            release(current); capture(old);
        } else {
            const auto v=random();
            current.shared=(v&1)!=0;
            auto bytes=random()%24576;
            if (current.shared) {
                uint32_t kind=(v&2)?kMemLargePages:4;
                uint32_t lo=(v&4)?0x10800:0;
                uint32_t hi=(v&8)?0x5FFABCDu:UINT32_MAX;
                current.va=AllocPhysical(bytes,kind,lo,hi,4096u<<(random()%5));
            } else {
                current.va=AllocSystem(bytes,16u<<(random()%10));
            }
            assert(current.va);
            current.extent=AllocationSize(current.va);
            assert(current.extent>=bytes && current.extent>=16);
            assert(!kernel::R32(current.va) && !kernel::R32(current.va+current.extent-4));
            current.mark=v;
            kernel::W32(current.va,v);
            kernel::W32(current.va+current.extent-4,~v);
            capture(current.va);
        }
        if ((iteration%31)==0) for(const auto& item:slots) if(item.va) verify(item);
    }
    for(auto& item:slots) if(item.va) release(item);
    assert(!Query().system_used && !Query().physical_used);
}
static void bootstrap() {
    uint32_t area=0, bytes=65536;
    assert(!AllocateVirtual(area,bytes,kMemReserve|kMemCommit,4));
    for(unsigned i=0;i<31;++i) Base()[area+i]=uint8_t(137+i);
    kernel::SetTlsTemplate(area,31,96);
    kernel::Thread thread;
    thread.id=0xC0FFEE; thread.processor=3;
    assert(kernel::SetupGuestBlocks(thread,0x32000));
    assert(kernel::R32(thread.pcr)==thread.tls && kernel::R32(thread.pcr+0x100)==thread.kthread);
    assert(kernel::R8(thread.pcr+0x10C)==3 && kernel::R8(thread.kthread)==6);
    assert(kernel::R32(thread.kthread+0x14C)==thread.id);
    assert(!std::memcmp(Base()+area,Base()+thread.tls,31));
    for(unsigned i=31;i<96;++i) assert(!Base()[thread.tls+i]);
    for(auto addr:{thread.pcr,thread.kthread,thread.tls})capture(addr);
    kernel::ReleaseUnstarted(thread);
    assert(!FreeVirtual(area,bytes,kMemRelease));
    gamma_data::DesktopTitle image{};
    image.base=0x82000000u; image.length=0x14A0000u;
    for(unsigned i=0;i<image.id.size();++i) image.id[i]=uint8_t(2*i+1);
    kernel::PutTitleModule(image);
    auto module=kernel::g_title_module,record=kernel::g_execution_record;
    assert(kernel::R32(kernel::kdata_XexExecutableModuleHandle)==module);
    assert(kernel::R32(module+kernel::kLdrDllBase)==image.base);
    assert(kernel::R32(module+kernel::kLdrImageSize)==image.length);
    assert(kernel::R32(module+kernel::kLdrXexHeaderBase)==record);
    assert(!std::memcmp(Base()+record,image.id.data(),image.id.size()));
    capture(record); capture(module);
    FreeSystem(record); FreeSystem(module);
}
}

int main() {
    using namespace probe;
    assert(GetPriorityClass(GetCurrentProcess())==IDLE_PRIORITY_CLASS);
    assert(mem::Init());
    kernel::g_base=mem::Base();
    assert(uintptr_t(mem::Base())>UINT32_MAX && (uintptr_t(mem::Base())&0xFFFFFFu)!=0);
    privatePage();
    physicalViews();
    churn();
    bootstrap();
    auto* file=std::fopen("memory_values.bin","wb");
    assert(file && std::fwrite(trace.data(),4,trace.size(),file)==trace.size());
    assert(!std::fclose(file));
    std::printf("{\"samples\":%zu,\"sys_commit\":%u,\"shared_commit\":%u,\"base\":\"%llx\"}\n",
                trace.size(),sys,shared,(unsigned long long)uintptr_t(mem::Base()));
}
