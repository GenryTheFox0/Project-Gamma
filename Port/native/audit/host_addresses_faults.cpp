// This process has no access to the game session. Its job limit applies
// only to the probe itself. The executable and traces are temporary.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "kernel/exports.h"
#include <windows.h>
#include <cassert>
#include <cstdio>

namespace logx { void Write(Level, const char*, ...) {} }
void ppc_fpscr_changed(PPCContext&) { assert(false && "no title thread reaches execution in the failure probe"); }
enum class Fail { None, Mapping, Kernel, Watch, HostStack, SystemPool };
static Fail fault = Fail::None;

static void* ProbeVirtualAlloc(void* p, size_t bytes, DWORD how, DWORD mode) {
    if (how == MEM_COMMIT && ((fault == Fail::Kernel && bytes == mem::kKernelDataSize) ||
                              fault == Fail::SystemPool)) {
        SetLastError(ERROR_COMMITMENT_LIMIT);
        return nullptr;
    }
    return VirtualAlloc(p, bytes, how, mode);
}
static HANDLE ProbeCreateFileMappingW(HANDLE f, LPSECURITY_ATTRIBUTES sa, DWORD protect,
                                      DWORD high, DWORD low, LPCWSTR name) {
    if (fault == Fail::Mapping) { SetLastError(ERROR_NOT_ENOUGH_MEMORY); return nullptr; }
    return CreateFileMappingW(f, sa, protect, high, low, name);
}
static PVOID ProbeAddVectoredExceptionHandler(ULONG first, PVECTORED_EXCEPTION_HANDLER callback) {
    if (fault == Fail::Watch) { SetLastError(ERROR_NOT_ENOUGH_MEMORY); return nullptr; }
    return AddVectoredExceptionHandler(first, callback);
}
static HANDLE ProbeCreateThread(LPSECURITY_ATTRIBUTES sa, SIZE_T stack, LPTHREAD_START_ROUTINE fn,
                                LPVOID data, DWORD flags, LPDWORD id) {
    if (fault == Fail::HostStack) { SetLastError(ERROR_COMMITMENT_LIMIT); return nullptr; }
    return ::CreateThread(sa, stack, fn, data, flags, id);
}
#include "fault_memory.inc"
namespace kernel {
uint8_t* g_base = nullptr;
#include "fault_objects.inc"
std::mutex& DispatchLock() { static std::mutex guard; return guard; }
void SetSignal(Object& o,int32_t s) { o.signal=s; }
void SignalChanged() {}
uint64_t CallGuest(PPCContext&,uint32_t,const uint32_t*,size_t) { return 0; }
}
namespace dispatch {
PPCFunc* const* Table() { return nullptr; }
PPCFunc* const* Imports() { return nullptr; }
}
#include "fault_threads.inc"

static auto realMap = mem::pcMap;
static unsigned mappingStep = 0;
static PVOID WINAPI FailSecondPiece(HANDLE map, HANDLE process, PVOID at, ULONG64 offset, SIZE_T length,
                                    ULONG type, ULONG protect, MEM_EXTENDED_PARAMETER* ext, ULONG count) {
    if (++mappingStep % 2 == 0) { SetLastError(ERROR_COMMITMENT_LIMIT); return nullptr; }
    return realMap(map, process, at, offset, length, type, protect, ext, count);
}
static void FailedInit() {
    DWORD before = 0, after = 0;
    assert(GetProcessHandleCount(GetCurrentProcess(), &before));
    assert(!mem::Init() && !mem::Base());
    assert(GetProcessHandleCount(GetCurrentProcess(), &after));
    assert(before == after);
    for (auto& gaps : mem::pcGaps) assert(gaps.empty());
}

int main() {
    using namespace mem;
    auto allocate = pcAllocate;
    pcAllocate = nullptr;
    FailedInit();
    pcAllocate = allocate;
    for (auto which : {Fail::Mapping, Fail::Kernel, Fail::Watch}) {
        fault = which;
        FailedInit();
    }
    fault = Fail::None;
    pcMap = FailSecondPiece;
    FailedInit();
    pcMap = realMap;
    assert(Init());
    kernel::g_base = Base();
    assert(IsCommitted(kKernelDataBase));
    assert(!PrepareNativeImage(0xFFFFFF00,0x200000));
    assert(!PrepareNativeImage(kKernelDataBase,0x10000));
    assert(!AllocSystem(UINT32_MAX) && !AllocPhysical(UINT32_MAX,4,0,UINT32_MAX,0));
    assert(!AllocStack(UINT32_MAX) && !AllocStack(0));
    std::puts("PASS: missing API, section, view, kernel and write-handler failures; no leaked handles, retry succeeded");

    // Test the fallback using only the ordinary VirtualQuery export.
    auto query = pcRegion;
    pcRegion = nullptr;
    auto initial = Query().virtual_committed;
    uint32_t va = 0, length = 0x30000;
    assert(!AllocateVirtual(va, length, kMemReserve, 4));
    uint32_t piece = va+4096, span = 8192, old = 0;
    assert(!AllocateVirtual(piece, span, kMemCommit, 4));
    assert(!ProtectDataPages(piece,span,PAGE_READONLY,old) && old == PAGE_READWRITE);
    assert(AllocationSize(piece) == length-4096 && Query().virtual_committed == initial+2);
    assert(!FreeVirtual(va,length,kMemRelease) && Query().virtual_committed == initial);
    for (unsigned i = 1; i <= 80; ++i) {
        const uint32_t requested = i*6789, rounded = (requested+65535u)&~65535u;
        auto top = AllocStack(requested);
        assert(top && IsCommitted(top-1) && IsCommitted(top-rounded));
        assert(!IsCommitted(top-rounded-1));
        MEMORY_BASIC_INFORMATION info{};
        assert(VirtualQuery(Base()+top-1,&info,sizeof(info)));
        assert(info.AllocationBase == Base()+top-rounded-65536);
        assert(info.RegionSize == 4096 && info.State == MEM_COMMIT);
        FreeStack(top-65536);
        assert(IsCommitted(top-1));
        FreeStack(top);
        assert(!IsCommitted(top-1));
    }
    assert(pcGaps[2].size()==1 && pcGaps[2].begin()->second==kStackEnd-kStackBase);
    pcRegion = query;
    std::puts("PASS: VirtualQuery fallback, 80 native stack reservations and low guards, full reuse");

    // Failure in setup, static TLS or the Windows thread launch must leave
    // no dangling start record, address binding, or private stack.
    kernel::ThreadStart start{};
    start.stack_size = 0x30000;
    const auto system = Query().system_used;
    fault = Fail::SystemPool;
    assert(!kernel::CreateThread(start) && kernel::g_by_ptr.empty());
    fault = Fail::None;
    kernel::SetTlsTemplate(0,0,UINT32_MAX);
    assert(!kernel::CreateThread(start) && kernel::g_by_ptr.empty());
    kernel::SetTlsTemplate(0,0,1024);
    auto thread = kernel::CreateThread(start);
    assert(thread && kernel::g_by_ptr.size() == 1);
    fault = Fail::HostStack;
    assert(!kernel::StartPcThread(thread));
    kernel::StartHostThread("private-failure", [](PPCContext&) { assert(false); });
    assert(kernel::Threads().empty() && kernel::g_by_ptr.empty() && kernel::g_start.empty());
    assert(!IsCommitted(thread->stack_top-1));
    assert(pcGaps[2].size()==1 && Query().system_used == system);
    fault = Fail::None;
    std::puts("PASS: PCR, TLS and host thread failures rolled back bindings, stack and system storage");

    // Real Windows commit failures under a local job. No background
    // pressure and no system-wide changes to pagefile or memory settings.
    HANDLE job = CreateJobObjectW(nullptr, nullptr);
    assert(job);
    JOBOBJECT_EXTENDED_LIMIT_INFORMATION cap{};
    cap.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_PROCESS_MEMORY;
    cap.ProcessMemoryLimit = 96u<<20;
    assert(SetInformationJobObject(job, JobObjectExtendedLimitInformation, &cap, sizeof(cap)));
    assert(AssignProcessToJobObject(job, GetCurrentProcess()));
    assert(!PrepareNativeImage(0x82000000u, 192u<<20));
    assert(!IsCommitted(0x82000000u));
    assert(!AllocStack(128u<<20));
    assert(pcGaps[2].size()==1 && pcGaps[2].begin()->second==kStackEnd-kStackBase);
    va=0; length=192u<<20;
    assert(AllocateVirtual(va,length,kMemReserve|kMemCommit,4)==kStatusNoMemory && !va);
    assert(pcGaps[0].size()==1 && pcGaps[0].begin()->second==kVirtualEnd-kVirtualBase);
    assert(PrepareNativeImage(0x82000000,0x14A0000));
    length=65536;
    assert(!AllocateVirtual(va,length,kMemReserve|kMemCommit,4));
    assert(!FreeVirtual(va,length,kMemRelease));
    ::CloseHandle(job);
    std::puts("PASS: Windows job limit 96 MiB rejected oversized image, stack and virtual allocation; normal retry succeeded");
}
