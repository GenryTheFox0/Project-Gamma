// Standalone comparison for memory_check.py. This program never loads a
// title, executable image, user profile, save or game asset.
#include "xam/xam.h"
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <thread>
#include <chrono>
#include <array>
#include <barrier>

namespace logx { void Write(Level, const char*, ...) {} }
namespace kernel {
uint8_t* g_base = nullptr;
ExportFn probes[2][1024]{};
void RegisterExport(Library lib, uint32_t ordinal, ExportFn fn) {
    assert(unsigned(lib)<2 && ordinal<1024 && !probes[unsigned(lib)][ordinal]);
    probes[unsigned(lib)][ordinal]=fn;
}
ThreadRef CurrentRef() {
    thread_local ThreadRef t = std::make_shared<Thread>();
    t->kthread = 0x7F000040;
    return t;
}
Thread* Current() { return CurrentRef().get(); }
void SuspendPoint() {}
bool RunApcs(Thread&) { return false; }
void LogGuestStack(PPCContext&, int) { assert(false); }
void StartHostThread(const char*, std::function<void(PPCContext&)>) { assert(false); }
void QueueApc(Thread&,uint32_t,uint32_t,uint32_t,uint32_t) { assert(false); }
uint64_t CallGuest(PPCContext&,uint32_t,const uint32_t*,size_t) { assert(false); return 0; }
}
// INSERT LINKED SERVICES
#include "out/pc_host_addresses.cpp"

namespace probe {
using namespace kernel;
constexpr uint32_t result = 0x10000, previous = result+8, limit = result+16, zero = result+32;
constexpr uint32_t ptr = result+48, second = result+64, attrs = result+80, list = result+144;
uint64_t trace = 14695981039346656037ull;
unsigned samples = 0;
std::vector<uint32_t> observed;
void sample(uint32_t value) {
    observed.push_back(value);
    trace = (trace ^ value) * 1099511628211ull;
    ++samples;
}
uint32_t invoke(uint32_t ordinal,std::initializer_list<uint32_t> args,Library lib=Library::Kernel) {
    PPCContext ctx{};
    unsigned n=3;
    for (auto v:args) ctx.r[n++]=v;
    auto fn=probes[unsigned(lib)][ordinal];
    assert(fn);
    fn(ctx,kernel::g_base);
    return uint32_t(ctx.r[3]);
}
uint32_t call(uint32_t ordinal,std::initializer_list<uint32_t> args,Library lib=Library::Kernel) {
    auto rc=invoke(ordinal,args,lib);
    sample(ordinal); sample(rc);
    return rc;
}
void close(uint32_t h) { assert(!call(0xCF,{h})); }
void awaitRegistration(const ObjectRef& ref) {
    for(int i=0;i<5000;i++) {
        { std::lock_guard lock(DispatchLock()); if (!ref->waiters.empty()) return; }
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    assert(false);
}
void sampleBody(uint32_t va,unsigned type,unsigned words,int32_t state) {
    assert(va && R8(va)==type && R8(va+2)==words && R32(va+4)==uint32_t(state));
    assert(R32(va+8)!=0 && R32(va+12)==0x4A424F4B);
    sample(R32(va)); sample(R32(va+4)); sample(R32(va+12));
    sample(mem::AllocationSize(va));
}
void eventCases() {
    for (uint32_t type:{0,1}) {
        assert(!call(0xD1,{result,0,type,0}));
        const auto h=R32(result);
        assert(!call(0xF6,{h,previous}) && R32(previous)==0);
        assert(!call(0xF6,{h,previous}) && R32(previous)==1);
        assert(!call(0xFD,{h,0,0,zero}));
        assert(call(0xFD,{h,0,0,zero})==(type?kTimeout:kSuccess));
        if(GAMMA_MEMORY_PROBE) assert(!FromHandle(h)->guest);
        assert(!call(0x110,{h,0,ptr}));
        auto p=R32(ptr);
        sampleBody(p,type,4,type?0:1);
        assert(!call(0xDA,{h,second,0}));
        auto h2=R32(second);
        assert(!call(0x110,{h2,0,second}) && R32(second)==p);
        assert(call(0x8F,{p})==(type?0:1) && R32(p+4)==0);
        assert(!call(0x9D,{p}) && R32(p+4)==1);
        assert(!call(0x105,{p}));
        close(h); close(h2);
        assert(!call(0x10E,{p,second}));
        auto reopened=R32(second);
        assert(FromHandle(reopened)==FromPointer(p));
        assert(!call(0x105,{p}));
        assert(!call(0x110,{reopened,0,ptr}) && R32(ptr)==p);
        assert(!call(0xCE,{reopened}) && !R32(p+4));
        close(reopened);
        assert(mem::AllocationSize(p)==16);
        assert(!call(0x105,{p}));
        if(GAMMA_MEMORY_PROBE) assert(!mem::AllocationSize(p));
        assert(call(0xCF,{h})==kInvalidHandle);
    }
}
void dispatcherCases() {
    assert(call(0xD5,{result,0,4,3})==kInvalidParameter);
    assert(!call(0xD5,{result,0,1,3}));
    auto sem=R32(result);
    assert(!call(0xF3,{sem,2,previous}) && R32(previous)==1);
    assert(call(0xF3,{sem,1,previous})==kSemaphoreLimitExceeded);
    assert(!call(0xFD,{sem,0,0,zero}));
    assert(!call(0x110,{sem,0,ptr}));
    auto p=R32(ptr);
    sampleBody(p,5,5,2);
    assert(R32(p+16)==3);
    assert(call(0x88,{p,0,1,0})==2 && R32(p+4)==3);
    assert(!call(0x105,{p})); close(sem);
    assert(!call(0xD4,{result,0,1}));
    auto mutex=R32(result);
    assert(!call(0xFD,{mutex,0,0,zero}));
    assert(!call(0x110,{mutex,0,ptr}));
    p=R32(ptr); sampleBody(p,2,8,0);
    assert(!call(0xF2,{mutex,previous}) && !R32(p+4));
    assert(!call(0xF2,{mutex,previous}) && R32(p+4)==1);
    assert(call(0xF2,{mutex,previous})==kMutantNotOwned);
    assert(!call(0x105,{p}));close(mutex);
    for(uint32_t type:{0,1}) {
        assert(!call(0xD7,{result,0,type}));
        auto timer=R32(result);
        assert(!call(0x110,{timer,0,ptr}));
        p=R32(ptr);sampleBody(p,8+type,10,0);
        W64(previous,uint64_t(-20000ll));
        assert(!call(0xFA,{timer,previous,0,0,0,0,0,0}));
        assert(!call(0xFD,{timer,0,0,limit}));
        assert(R32(p+4)==(type?0:1));
        assert(!call(0xCD,{timer,previous}));
        assert(!call(0x105,{p}));close(timer);
    }
    assert(!call(0x316,{result},Library::Xam));
    auto session=R32(result);
    assert(!call(0x317,{session,ptr},Library::Xam));
    p=R32(ptr);
    sampleBody(p,0,0,0);
    assert(!call(0x317,{session,second},Library::Xam) && R32(second)==p);
    close(session);
    assert(!call(0x105,{p}) && mem::AllocationSize(p)==16);
    assert(!call(0x105,{p}));
    if(GAMMA_MEMORY_PROBE)assert(!mem::AllocationSize(p));
}
void namedCases() {
    W32(attrs+4,attrs+12); W16(attrs+12,6); W32(attrs+16,attrs+24);
    std::memcpy(HostPtr(attrs+24),"sample",6);
    assert(!call(0xD1,{result,attrs,0,1}));
    const auto first=R32(result);
    assert(call(0xD1,{second,attrs,1,0})==kObjectNameExists);
    assert(FromHandle(first)==FromHandle(R32(second)));
    assert(!call(0x10D,{attrs,0,0,ptr}));
    assert(FromHandle(first)==FromHandle(R32(ptr)));
    close(first);close(R32(second));close(R32(ptr));
    if(GAMMA_MEMORY_PROBE){
        assert(invoke(0x10D,{attrs,0,0,ptr})==kObjectNameNotFound);
        assert(!invoke(0xD1,{result,attrs,1,0}));
        assert(invoke(0xFD,{R32(result),0,0,zero})==kTimeout);
        assert(!invoke(0xCF,{R32(result)}));
    }
}
void waitCases() {
    assert(!call(0xD1,{result,0,1,0}));
    const auto h=R32(result);
    assert(!call(0xD1,{second,0,1,0}));
    const auto h2=R32(second);
    W32(list,h);W32(list+4,h2);
    assert(!call(0xF6,{h2,0}));
    assert(call(0xFE,{2,list,1,0,0,zero})==1);
    assert(call(0xFE,{2,list,0,0,0,zero})==kTimeout);
    assert(!call(0xF6,{h,0}) && !call(0xF6,{h2,0}));
    assert(!call(0xFE,{2,list,0,0,0,zero}));
    auto first = FromHandle(h);
    uint32_t status=kTimeout;
    std::thread worker([&] {status=invoke(0xFD,{h,0,0,limit});});
    awaitRegistration(first);
    assert(!call(0xE2,{h,previous}));
    worker.join(); assert(status==0); sample(status);
    std::thread other([&] {status=invoke(0xFD,{h,0,0,limit});});
    awaitRegistration(first);
    close(h);
    assert(!SetEvent(*first));
    other.join(); assert(!status); sample(status);
    close(h2);
}
void callerOwned() {
    auto address=mem::AllocSystem(0x400,64);
    auto thread=std::make_shared<Thread>();
    thread->kthread=address;
    W8(address,6); Bind(thread,address);
    auto h=NewHandle(thread);
    assert(!call(0x110,{h,0,ptr}) && R32(ptr)==address);
    assert(!call(0x105,{address})); close(h);
    assert(FromPointer(address)==thread && mem::AllocationSize(address)==0x400);
    ForgetUnstartedThread(thread.get()); mem::FreeSystem(address);
    constexpr uint32_t guest=0x16000;
    assert(!call(0x74,{guest,1,3}));
    assert(!call(0x10E,{guest,result}));
    h=R32(result);
    assert(!call(0x110,{h,0,ptr}) && R32(ptr)==guest);
    assert(!call(0x105,{guest})); close(h);
    assert(call(0x88,{guest,0,1,0})==1 && R32(guest+4)==2);
    assert(!mem::AllocationSize(guest) || mem::AllocationSize(guest)==0xA000);
}
void stress() {
    constexpr uint32_t count=2048;
    for (unsigned i=0; i<count; ++i) {
        for (auto code : {0xD1,0xD4,0xD5,0xD7,0x316}) {
            const auto lib=code==0x316?Library::Xam:Library::Kernel;
            assert(!call(code,{result,0,i&1,2},lib));
            auto handle=R32(result);
            if (GAMMA_MEMORY_PROBE) assert(!FromHandle(handle)->guest);
            assert(!call(0xDA,{handle,second,1}));
            assert(!FromHandle(handle));
            close(R32(second));
        }
    }
}
#if GAMMA_MEMORY_PROBE
void ownershipStress() {
    // Test an actual exhausted 12.5 MiB system pool, without pressuring
    // other processes or changing any Windows resource limits.
    constexpr uint32_t poolBytes=0x7FC80000u-mem::kSystemBase;
    const auto full=mem::AllocSystem(poolBytes);
    assert(full==mem::kSystemBase && mem::g_system.Used()==poolBytes);
    assert(invoke(0xD1,{0,0,0,0})==kInvalidParameter);
    assert(!invoke(0xD1,{result,0,1,1}));
    auto event=R32(result);
    W32(ptr,0xF00DBEEF);
    assert(invoke(0x110,{event,0,ptr})==kNoMemory);
    assert(R32(ptr)==0xF00DBEEF && !FromHandle(event)->guest && !exportedBodies.load());
    assert(!invoke(0xFD,{event,0,0,zero}));
    assert(invoke(0xFD,{event,0,0,zero})==kTimeout);
    mem::FreeSystem(full);
    assert(!invoke(0x110,{event,0,ptr}) && R32(ptr)==mem::kSystemBase);
    assert(!invoke(0x105,{R32(ptr)}) && exportedBodies.load()==1);
    assert(!invoke(0xCF,{event}) && !exportedBodies.load());
    assert(mem::g_system.Used()==0);
    assert(!invoke(0xD1,{result,0,0,0}));
    event=R32(result);
    std::array<std::thread,4> workers;
    std::array<uint32_t,4> addresses{};
    std::barrier gate(5);
    for (unsigned i=0;i<workers.size();++i) workers[i]=std::thread([&,i]{
        const auto location=0x17000u+16*i;
        gate.arrive_and_wait();
        assert(!invoke(0x110,{event,0,location}));
        addresses[i]=R32(location);
        gate.arrive_and_wait();
        gate.arrive_and_wait();
        assert(FromPointer(addresses[i])->type==ObjType::Event);
        assert(!invoke(0x105,{addresses[i]}));
    });
    gate.arrive_and_wait();
    gate.arrive_and_wait();
    for(auto at:addresses) assert(at==addresses[0] && at);
    assert(exportedBodies.load()==1 && mem::g_system.Used()==16);
    assert(!invoke(0xCF,{event}));
    assert(!invoke(0x9D,{addresses[0]}) && R32(addresses[0]+4)==1);
    gate.arrive_and_wait();
    for(auto& worker:workers)worker.join();
    assert(!exportedBodies.load() && !mem::g_system.Used() && g_by_ptr.size()==1);
    for (uint32_t i=0;i<512;++i) {
        assert(!invoke(0xD5,{result,0,0,5}));
        auto h=R32(result);
        assert(!invoke(0x110,{h,0,ptr}));
        const auto p=R32(ptr);
        assert(R32(p+4)==0 && R32(p+16)==5);
        assert(!invoke(0xF3,{h,2,0}) && R32(p+4)==2);
        if (i & 1) {
            assert(!invoke(0xCF,{h}));
            assert(!invoke(0x105,{p}));
        } else {
            assert(!invoke(0x105,{p}));
            assert(!invoke(0xCF,{h}));
        }
        assert(!exportedBodies.load() && !mem::g_system.Used());
    }
}
#endif
}  // namespace probe

int main() {
    using namespace probe;
    assert(GetPriorityClass(GetCurrentProcess())==IDLE_PRIORITY_CLASS);
    assert(mem::Init());
    kernel::g_base=mem::Base();
    uint32_t va=0x10000, length=65536;
    assert(!mem::AllocateVirtual(va,length,mem::kMemReserve|mem::kMemCommit,4));
    kernel::W64(limit,uint64_t(-50000000ll));
    kernel::W64(zero,0);
    eventCases(); dispatcherCases(); namedCases(); waitCases(); callerOwned();
    if(GAMMA_MEMORY_PROBE) assert(!mem::g_system.Used() && kernel::g_by_ptr.size()==1);
#if GAMMA_MEMORY_PROBE
    ownershipStress();
#endif
    const auto before=mem::g_system.Used(), pointers=kernel::g_by_ptr.size();
    stress();
    assert(kernel::g_handles.empty());
    auto* stream=std::fopen("memory_values.bin","wb");
    assert(stream && std::fwrite(observed.data(),4,observed.size(),stream)==observed.size());
    assert(!std::fclose(stream));
    std::printf("{\"samples\":%u,\"trace\":\"%016llx\",\"bytes\":%llu,\"retained\":%zu}\n",
                samples, (unsigned long long)trace, (unsigned long long)(mem::g_system.Used()-before),
                kernel::g_by_ptr.size()-pointers);
    std::fflush(stdout);
    // The production timer thread is process-lifetime. Avoid running static
    // destructors concurrently with it at the end of this throwaway probe.
    std::quick_exit(0);
}
