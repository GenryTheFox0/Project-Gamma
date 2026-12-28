#include "app/app.h"
#include "cpu/dispatch.h"

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

#include <xmmintrin.h>

#include <algorithm>
#include <array>
#include <atomic>
#include <cstdlib>
#include <mutex>
#include <set>
#include <unordered_map>
#include <utility>
#include <vector>

#include "core/log.h"
#include "image_symbols.h"
#include "kernel/kernel.h"
#include "branch.h"

#if defined(_WIN32) && !defined(HULK_XEX_STATIC_BUILTIN)
// the C runtime functions the game code DLL calls, passed on to the DLLs that have them
#pragma comment(linker, "/EXPORT:memcpy=vcruntime140.memcpy")
#pragma comment(linker, "/EXPORT:memmove=vcruntime140.memmove")
#pragma comment(linker, "/EXPORT:memset=vcruntime140.memset")
#pragma comment(linker, "/EXPORT:_setjmp=vcruntime140.__intrinsic_setjmp")
#pragma comment(linker, "/EXPORT:fma=ucrtbase.fma")
#pragma comment(linker, "/EXPORT:fmaf=ucrtbase.fmaf")
#pragma comment(linker, "/EXPORT:exp2f=ucrtbase.exp2f")
#pragma comment(linker, "/EXPORT:log2f=ucrtbase.log2f")
#endif

namespace {

std::vector<PPCFunc*> g_table;  // one slot per code word
std::vector<PPCFunc*> g_imports;
uint32_t g_lo = 0;
uint32_t g_hi = 0;
uint32_t g_image_lo = 0;
uint32_t g_image_hi = 0;
#ifdef _WIN32
// the recompiled code's tables, exported by the game code DLL
const PPCFuncMapping* g_mappings = nullptr;
const PPCImport* g_import_list = nullptr;
PPCFunc* const* g_bodies = nullptr;
const uint8_t* g_exact = nullptr;
const uint32_t* g_symbols = nullptr;
uint32_t g_entry = 0;
#else
// the headless harness links them in
const PPCFuncMapping* g_mappings = PPCFuncMappings;
const PPCImport* g_import_list = PPCImports;
PPCFunc* const* g_bodies = PPCBodies;
const uint32_t* g_symbols = PPCSymbols;
uint32_t g_entry = PPCEntryPoint;
#endif

#ifdef IMAGE_LAYOUT_KEYS
static_assert(IMAGE_LAYOUT_KEYS <= dispatch::kMaxLayoutKeys);

// the image's layout values, its key count first; false when the executable was built for other keys
bool TakeLayout(const uint32_t* layout) {
    if (!layout || layout[0] != IMAGE_LAYOUT_KEYS) return false;
    std::copy_n(layout + 1, IMAGE_LAYOUT_KEYS, dispatch::g_layout);
    return true;
}
#endif

// host functions the guest reaches by address: kernel exports through import variables, callbacks the host hands out
constexpr uint32_t kHostThunkBase = 0x9F000000;
constexpr uint32_t kMaxHostThunks = 4096;
std::array<std::atomic<PPCFunc*>, kMaxHostThunks> g_host_thunks;
std::atomic<uint32_t> g_host_thunk_count{0};
std::mutex g_host_lock;

PPCFunc* HostThunkFn(uint32_t va) {
    if (va < kHostThunkBase || (va & 3)) return nullptr;
    uint32_t i = (va - kHostThunkBase) / 4;
    if (i >= g_host_thunk_count.load(std::memory_order_acquire)) return nullptr;
    return g_host_thunks[i].load(std::memory_order_relaxed);
}

struct Export {
    kernel::ExportFn fn = nullptr;
    uint32_t data = 0;
};

// filled by static initializers in every file, so built on first use
std::unordered_map<uint32_t, Export>& Exports() {
    static std::unordered_map<uint32_t, Export> exports;
    return exports;
}

uint32_t Key(kernel::Library lib, uint32_t ordinal) { return uint32_t(lib) << 16 | ordinal; }

const Export* FindEntry(kernel::Library lib, uint32_t ordinal) {
    auto it = Exports().find(Key(lib, ordinal));
    return it == Exports().end() ? nullptr : &it->second;
}

// A missing import traps when called. Each slot gets its own stub, so the trap names the export.
constexpr uint32_t kMaxImports = 2048;

[[noreturn]] void MissingImport(PPCContext& ctx, uint32_t slot) {
    const PPCImport& im = g_import_list[slot];
    LOGE("%s export 0x%X is not implemented, called from %08X", im.library, im.ordinal, uint32_t(ctx.lr));
    ppc_trap(ctx, uint32_t(ctx.lr), "unimplemented import");
}

template <uint32_t N>
void MissingStub(PPCContext& ctx, uint8_t*) {
    MissingImport(ctx, N);
}

template <uint32_t... N>
constexpr std::array<PPCFunc*, sizeof...(N)> MissingStubs(std::integer_sequence<uint32_t, N...>) {
    return {&MissingStub<N>...};
}

constexpr auto kMissingStubs = MissingStubs(std::make_integer_sequence<uint32_t, kMaxImports>{});

void BindImports() {
    size_t missing = 0;
    for (uint32_t i = 0; g_import_list[i].library; i++) {
        const PPCImport& im = g_import_list[i];
        kernel::Library lib = kernel::LibraryFromName(im.library);
        PPCFunc* fn = kernel::FindExport(lib, im.ordinal);
        if (!fn) {
            missing++;
            LOGR("imports: %s 0x%X is not implemented", im.library, im.ordinal);
            if (i >= kMaxImports) {
                LOGE("imports: more than %u imports, raise kMaxImports", kMaxImports);
                std::abort();
            }
            fn = kMissingStubs[i];
        }
        g_imports.push_back(fn);
    }
    LOGR("imports: %zu bound, %zu missing", g_imports.size() - missing, missing);
}

}  // namespace

namespace dispatch {

#if defined(_WIN32) && !defined(HULK_XEX_STATIC_BUILTIN)
// Optional development loader. The shipped Hulk target compiles this path out.
bool Load(const std::filesystem::path& dll) {
    HMODULE m = LoadLibraryW(dll.c_str());
    if (!m) return false;
    g_mappings = reinterpret_cast<const PPCFuncMapping*>(GetProcAddress(m, "PPCFuncMappings"));
    g_import_list = reinterpret_cast<const PPCImport*>(GetProcAddress(m, "PPCImports"));
    auto* lo = reinterpret_cast<const uint32_t*>(GetProcAddress(m, "PPCCodeBase"));
    auto* hi = reinterpret_cast<const uint32_t*>(GetProcAddress(m, "PPCCodeEnd"));
    auto* image_lo = reinterpret_cast<const uint32_t*>(GetProcAddress(m, "PPCImageBase"));
    auto* image_hi = reinterpret_cast<const uint32_t*>(GetProcAddress(m, "PPCImageEnd"));
    auto* entry = reinterpret_cast<const uint32_t*>(GetProcAddress(m, "PPCEntryPoint"));
    g_bodies = reinterpret_cast<PPCFunc* const*>(GetProcAddress(m, "PPCBodies"));
    g_exact = reinterpret_cast<const uint8_t*>(GetProcAddress(m, "PPCExactCallees"));
    g_symbols = reinterpret_cast<const uint32_t*>(GetProcAddress(m, "PPCSymbols"));
    if (!g_mappings || !g_import_list || !lo || !hi || !image_lo || !image_hi ||
        !entry || !g_bodies || !g_exact || !g_symbols) return false;
#ifdef IMAGE_LAYOUT_KEYS
    if (!TakeLayout(reinterpret_cast<const uint32_t*>(GetProcAddress(m, "PPCLayout")))) return false;
#endif
    g_lo = *lo;
    g_hi = *hi;
    g_image_lo = *image_lo;
    g_image_hi = *image_hi;
    g_entry = *entry;
    if (g_image_hi <= g_image_lo || g_lo < g_image_lo || g_hi > g_image_hi ||
        g_hi <= g_lo || g_entry < g_lo || g_entry >= g_hi)
        return false;
    return true;
}
#endif

#if defined(_WIN32) && defined(HULK_XEX_STATIC_BUILTIN)
// The generated PPC tables and bodies are part of this executable. Bind the
// exact link-time symbols; no LoadLibrary/GetProcAddress or sidecar game DLL.
bool LoadBuiltin() {
    g_mappings = PPCFuncMappings;
    g_import_list = PPCImports;
    g_bodies = PPCBodies;
    g_exact = PPCExactCallees;
    g_symbols = PPCSymbols;
    g_lo = PPCCodeBase;
    g_hi = PPCCodeEnd;
    g_image_lo = PPCImageBase;
    g_image_hi = PPCImageEnd;
    g_entry = PPCEntryPoint;
    if (!g_mappings[0].host || g_image_hi <= g_image_lo ||
        g_lo < g_image_lo || g_hi > g_image_hi || g_hi <= g_lo ||
        (g_lo & 3u) || (g_hi & 3u) ||
        g_entry < g_lo || g_entry >= g_hi || (g_entry & 3u))
        return false;
#ifdef IMAGE_LAYOUT_KEYS
    if (!TakeLayout(PPCLayout)) return false;
#endif
    return true;
}
#endif

uint32_t EntryPoint() { return g_entry; }
uint32_t ImageBase() { return g_image_lo; }
uint32_t ImageEnd() { return g_image_hi; }
bool InCode(uint32_t va) { return va >= g_lo && va < g_hi; }
PPCFunc* const* Table() { return g_table.data(); }
PPCFunc* const* Imports() { return g_imports.data(); }

static void folded_8287BFC0(PPCContext& ctx, uint8_t* base) {
    uint64_t r3=ctx.r[3], r4=ctx.r[4], r11=ctx.r[11];
    PPCCr cr6=ctx.cr[6];
    uint8_t xer_so=ctx.xer_so;
	// 8287BFC0 lwz r11, 10568(r3)
	r11 = ppc_ld32(PPC_DISP(r3, 10568));
	// 8287BFC4 rlwimi r11, r4, 3, 21, 28
	r11 = (ppc_rotl32(r4, 3) & 0x7F8ull) | (r11 & 0xFFFFFFFFFFFFF807ull);
	// 8287BFC8 stw r11, 10568(r3)
	ppc_st32(PPC_DISP(r3, 10568), r11);
	// 8287BFCC ld r11, 16(r3)
	r11 = ppc_ld64(PPC_DISP(r3, 16));
	// 8287BFD0 ori r11, r11, 0x40
	r11 = r11 | 0x40ull;
	// 8287BFD4 std r11, 16(r3)
	ppc_st64(PPC_DISP(r3, 16), r11);
	// 8287BFD8 bclr 20, 0
	if (true) { ctx.r[3] = r3; ctx.r[11] = r11; return; }
}
static void folded_8287C800(PPCContext& ctx, uint8_t* base) {
    uint64_t r3=ctx.r[3], r4=ctx.r[4], r11=ctx.r[11];
    PPCCr cr6=ctx.cr[6];
    uint8_t xer_so=ctx.xer_so;
	// 8287C800 lwz r11, 12456(r3)
	r11 = ppc_ld32(PPC_DISP(r3, 12456));
	// 8287C804 stw r4, 11880(r3)
	ppc_st32(PPC_DISP(r3, 11880), r4);
	// 8287C808 cmpli cr6, r11, 0
	cr6 = ppc_cmpu(uint32_t(r11), 0u, xer_so);
	// 8287C80C bc 4, 26, 0x8287C814
	if (!cr6.eq) goto loc_8287C814;
	// 8287C810 addi r4, r0, 0
	r4 = 0ull;
loc_8287C814:
	// 8287C814 lwz r11, 10548(r3)
	r11 = ppc_ld32(PPC_DISP(r3, 10548));
	// 8287C818 rlwimi r11, r4, 0, 31, 31
	r11 = (ppc_rotl32(r4, 0) & 0x1ull) | (r11 & 0xFFFFFFFFFFFFFFFEull);
	// 8287C81C stw r11, 10548(r3)
	ppc_st32(PPC_DISP(r3, 10548), r11);
	// 8287C820 ld r11, 16(r3)
	r11 = ppc_ld64(PPC_DISP(r3, 16));
	// 8287C824 ori r11, r11, 0x800
	r11 = r11 | 0x800ull;
	// 8287C828 std r11, 16(r3)
	ppc_st64(PPC_DISP(r3, 16), r11);
	// 8287C82C oris r11, r11, 0x2
	r11 = r11 | 0x20000ull;
	// 8287C830 std r11, 16(r3)
	ppc_st64(PPC_DISP(r3, 16), r11);
	// 8287C834 bclr 20, 0
	if (true) { ctx.r[3] = r3; ctx.r[4] = r4; ctx.r[11] = r11; ctx.cr[6] = cr6; return; }
}
static void folded_8287CDF0(PPCContext& ctx, uint8_t* base) {
    uint64_t r3=ctx.r[3], r4=ctx.r[4], r11=ctx.r[11];
    PPCCr cr6=ctx.cr[6];
    uint8_t xer_so=ctx.xer_so;
	// 8287CDF0 stw r4, 11884(r3)
	ppc_st32(PPC_DISP(r3, 11884), r4);
	// 8287CDF4 bclr 20, 0
	if (true) { ctx.r[3] = r3; return; }
}
void Init() {
#ifndef _WIN32
    g_lo = PPCCodeBase;
    g_hi = PPCCodeEnd;
    g_image_lo = PPCImageBase;
    g_image_hi = PPCImageEnd;
    if (g_image_hi <= g_image_lo || g_lo < g_image_lo ||
        g_hi > g_image_hi || g_hi <= g_lo)
        std::abort();
#ifdef IMAGE_LAYOUT_KEYS
    if (!TakeLayout(PPCLayout)) std::abort();
#endif
#endif
    g_table.assign((g_hi - g_lo) / 4, nullptr);
    size_t n = 0;
    for (const PPCFuncMapping* m = g_mappings; m->host; m++, n++) {
        if (InCode(m->guest)) g_table[(m->guest - g_lo) / 4] = m->host;
#ifdef _WIN32
        // the recompiler stored and reloaded around calls to it by what the body touches
        if (g_exact[n] && m->host != m->body) {
            LOGE("dispatch: sub_%08X has a host override the recompiler did not see, name it in [symbols]", m->guest);
            std::abort();
        }
#endif
    }
    LOGR("dispatch: %zu functions over %08X..%08X", n, g_lo, g_hi);
    if (InCode(0x8287BFC0u) && !Find(0x8287BFC0u))
        g_table[(0x8287BFC0u - g_lo)/4] = folded_8287BFC0;
    if (InCode(0x8287C800u) && !Find(0x8287C800u))
        g_table[(0x8287C800u - g_lo)/4] = folded_8287C800;
    if (InCode(0x8287CDF0u) && !Find(0x8287CDF0u))
        g_table[(0x8287CDF0u - g_lo)/4] = folded_8287CDF0;
    // The title reads its interrupt status and current video mode directly.
    // Match the native kernel's widescreen and standard display dimensions.
    constexpr uint32_t port = 0x7FC80000u;
    for (uint32_t page : {0x0000u, 0x3000u, 0x6000u})
        if (!mem::Commit(port + page, mem::kPage)) std::abort();
    const uint32_t height = app::Widescreen() ? 720u : 480u;
    const uint32_t width = app::Widescreen() ? 1280u : 640u;
    kernel::W32(port + 0x6530, height);
    kernel::W32(port + 0x6544, 1);
    kernel::W32(port + 0x6584, (width << 16) | height);
    kernel::W32(port + 0x3C00, 0x08100748);
    kernel::W32(port + 0x3C04, 0x0000200E);
    // See runtime/xdk/xma.cpp. Native XMA context handles are separate
    // allocations, with no guest physical context array. MMIO 0x600 reads 0.
    if (!mem::Commit(0x7FEA1000u, mem::kPage)) std::abort();
    kernel::W32(0x7FEA1800u, 0);
    LOGR("GAMMA Native16: guest status page %ux%u", width, height);
    BindImports();
}

PPCFunc* Body(uint32_t index) { return g_bodies[index]; }

uint32_t Symbol(uint32_t index) { return g_symbols[index]; }

uint32_t g_layout[kMaxLayoutKeys] = {};

PPCFunc* Find(uint32_t guest) {
    if (!InCode(guest) || (guest & 3)) return nullptr;
    return g_table[(guest - g_lo) / 4];
}

uint32_t HostThunk(PPCFunc* fn) {
    std::lock_guard<std::mutex> lock(g_host_lock);
    uint32_t count = g_host_thunk_count.load(std::memory_order_relaxed);
    for (uint32_t i = 0; i < count; i++)
        if (g_host_thunks[i].load(std::memory_order_relaxed) == fn) return kHostThunkBase + i * 4;
    if (count == kMaxHostThunks) {
        LOGE("dispatch: more than %u host thunks", kMaxHostThunks);
        std::abort();
    }
    g_host_thunks[count].store(fn, std::memory_order_relaxed);
    g_host_thunk_count.store(count + 1, std::memory_order_release);
    return kHostThunkBase + count * 4;
}

}  // namespace dispatch

namespace kernel {

uint8_t* g_base = nullptr;

Library LibraryFromName(const char* name) {
    if (!std::strcmp(name, "xboxkrnl.exe")) return Library::Kernel;
    if (!std::strcmp(name, "xam.xex")) return Library::Xam;
    if (!std::strcmp(name, "xbdm.xex")) return Library::Xbdm;
    return Library::Unknown;
}

void RegisterExport(Library lib, uint32_t ordinal, ExportFn fn) {
    Export& e = Exports()[Key(lib, ordinal)];
    e.fn = fn;
}

// bump allocated in the kernel data megabyte, which holds nothing else
uint32_t RegisterData(Library lib, uint32_t ordinal, uint32_t size) {
    static uint32_t next = mem::kKernelDataBase;
    Export& e = Exports()[Key(lib, ordinal)];
    if (e.data) return e.data;
    e.data = next;
    next += (size + 15) & ~15u;
    return e.data;
}

ExportFn FindExport(Library lib, uint32_t ordinal) {
    const Export* e = FindEntry(lib, ordinal);
    return e ? e->fn : nullptr;
}

uint32_t ExportAddress(Library lib, uint32_t ordinal) {
    const Export* e = FindEntry(lib, ordinal);
    if (!e) return 0;
    if (e->data) return e->data;
    return e->fn ? dispatch::HostThunk(e->fn) : 0;
}

// HULK/XBOX-ORDER: one guest-order lock; the depth gates the outermost frame per host thread.
std::mutex g_guest_exec;
thread_local int t_guest_depth = 0;
static void GuestEnter() { if (++t_guest_depth == 1) g_guest_exec.lock(); }
static void GuestLeave() { if (--t_guest_depth == 0) g_guest_exec.unlock(); }
int GuestParkBegin() {
    int d = t_guest_depth;
    t_guest_depth = 0;
    if (d > 0) g_guest_exec.unlock();
    return d;
}
void GuestParkEnd(int d) {
    if (d > 0) g_guest_exec.lock();
    t_guest_depth = d;
}

// the callee gets a frame with its back chain and the stack argument slots, and the registers Args reads come back
uint64_t CallGuest(PPCContext& ctx, uint32_t fn, const uint32_t* args, size_t count) {
    GuestEnter();
    constexpr uint32_t kLinkArea = 0x50;
    uint64_t saved_args[kRegisterArgs];
    std::memcpy(saved_args, &ctx.r[3], sizeof(saved_args));
    uint64_t saved_lr = ctx.lr;
    uint64_t saved_sp = ctx.r[1];
    uint32_t stack_args = count > kRegisterArgs ? uint32_t(count) - kRegisterArgs : 0;
    uint32_t frame = (kLinkArea + stack_args * kStackSlot + 15) & ~15u;
    uint32_t sp = uint32_t(saved_sp) - frame;
    W32(sp, uint32_t(saved_sp));
    for (uint32_t i = 0; i < count; i++) {
        if (i < kRegisterArgs) {
            ctx.r[3 + i] = args[i];
            continue;
        }
        uint32_t slot = sp + kFirstStackArg - 4 + (i - kRegisterArgs) * kStackSlot;
        W64(slot, args[i]);
    }
    ctx.r[1] = sp;
    ctx.lr = 0;  // never a target: the callee's blr returns through the host stack
    ppc_icall(ctx, g_base, fn);
    uint64_t result = ctx.r[3];
    std::memcpy(&ctx.r[3], saved_args, sizeof(saved_args));
    ctx.lr = saved_lr;
    ctx.r[1] = saved_sp;
    GuestLeave();
    return result;
}

void LogGuestStack(PPCContext& ctx, int frames) {
    LOGE("  r1 %08X lr %08X ctr %08X r3 %08X r4 %08X r5 %08X r6 %08X", uint32_t(ctx.r[1]), uint32_t(ctx.lr),
         uint32_t(ctx.ctr), uint32_t(ctx.r[3]), uint32_t(ctx.r[4]), uint32_t(ctx.r[5]), uint32_t(ctx.r[6]));
    uint32_t sp = uint32_t(ctx.r[1]);
    for (int i = 0; i < frames && mem::IsCommitted(sp); i++) {
        uint32_t back = R32(sp);
        if (back <= sp || !mem::IsCommitted(back - 8)) break;
        uint32_t ret = R32(back - 8);
        if (dispatch::InCode(ret)) LOGE("  frame %08X returns to %08X", back, ret);
        sp = back;
    }
}

}  // namespace kernel

void ppc_icall(PPCContext& ctx, uint8_t* base, uint32_t target) {
    if (PPCFunc* f = dispatch::Find(target)) return f(ctx, base);
    if (PPCFunc* f = HostThunkFn(target)) return f(ctx, base);
    if (gamma16::CallBranch(ctx, base, target, kernel::LoadedImage(), dispatch::Find,
             [](uint32_t slot, uint32_t dest) {
                 static std::atomic_flag first = ATOMIC_FLAG_INIT;
                 if (!first.test(std::memory_order_relaxed) && !first.test_and_set(std::memory_order_relaxed))
                     LOGR("GAMMA Native16: .xidata branch %08X -> %08X", slot, dest);
             })) return;
    LOGE("indirect call to %08X has no recompiled function (lr %08X)", target, uint32_t(ctx.lr));
    LOGE("add 0x%X to [functions] in the image's config/*.toml and rebuild", target);
    ppc_trap(ctx, target, "indirect call to unknown code");
}

// a jump through ctr returns to whoever called the jumping function, as a call from here does
void ppc_jump_ctr(PPCContext& ctx, uint8_t* base) { ppc_icall(ctx, base, uint32_t(ctx.ctr)); }

void ppc_trap(PPCContext& ctx, uint32_t va, const char* what) {
    LOGE("guest trap at %08X: %s", va, what);
    kernel::LogGuestStack(ctx, 32);
    logx::Flush();
#ifdef _WIN32
    __debugbreak();
#endif
    std::abort();
}

void ppc_trace(PPCContext& ctx, uint32_t va, bool entry) {
    if (!entry) {
        LOGR("trace %08X returned %08llX", va, (unsigned long long)ctx.r[3]);
        return;
    }
    LOGR("trace %08X from %08X (%08X, %08X, %08X, %08X)", va, uint32_t(ctx.lr), uint32_t(ctx.r[3]), uint32_t(ctx.r[4]),
         uint32_t(ctx.r[5]), uint32_t(ctx.r[6]));
}

void ppc_syscall(PPCContext& ctx, uint8_t*) { ppc_trap(ctx, uint32_t(ctx.lr), "sc in title code"); }

void ppc_note(const char* what) { LOGR("note: %s", what); }

// an SPR a title touches that the runtime does not keep, reported once each
static void ReportSpr(const char* access, uint32_t spr) {
    static std::mutex lock;
    static std::set<uint32_t> seen;
    std::lock_guard<std::mutex> guard(lock);
    if (seen.insert(spr).second) LOGR("%s of SPR %u ignored", access, spr);
}

constexpr uint32_t kSprPir = 1023;

uint64_t ppc_mfspr(PPCContext&, uint32_t spr) {
    if (spr == kSprPir) return kernel::CurrentProcessor();
    ReportSpr("mfspr", spr);
    return 0;
}

void ppc_mtspr(PPCContext&, uint32_t spr, uint64_t) { ReportSpr("mtspr", spr); }

// the console's time base counts at 50 MHz
constexpr uint64_t kTimebaseHz = 50000000;

uint64_t ppc_timebase() {
    auto ns = uint64_t(kernel::GuestNs());
    uint64_t sec = ns / 1000000000ull;
    uint64_t rem = ns % 1000000000ull;
    return sec * kTimebaseHz + rem * kTimebaseHz / 1000000000ull;
}

// FPSCR RN (nearest, zero, +inf, -inf) as MXCSR RC, and NI as flush to zero with denormals as zero
void ppc_fpscr_changed(PPCContext& ctx) {
    constexpr uint32_t kRounding[] = {0x0000, 0x6000, 0x4000, 0x2000};
    constexpr uint32_t kRoundingMask = 0x6000;
    constexpr uint32_t kFlush = 0x8040;
    constexpr uint32_t kFpscrNi = 0x4;
    uint32_t csr = _mm_getcsr() & ~(kRoundingMask | kFlush);
    csr |= kRounding[ctx.fpscr & 3];
    if (ctx.fpscr & kFpscrNi) csr |= kFlush;
    _mm_setcsr(csr);
}
