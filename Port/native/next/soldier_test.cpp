#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include "cpu/ppc_ops.h"
#include "core/log.h"
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <xmmintrin.h>

namespace {
constexpr unsigned first = 0x10000, event = 0x10100, chain = 0x10200, owner = 0x10300;
constexpr unsigned actor = 0x11000, render = 0x12000, vtable = 0x12100, comp = 0x13000;
constexpr unsigned rig = 0x14000, manager = 0x15000, mainNode = 0x16000, clipNode = 0x16100;
constexpr unsigned mainTrack = 0x16200, clip = 0x16300, result = 0x17000;
unsigned writes{}, calls{};
bool sawWeight{}, sawComplete{}, sawDelayed{}, sawReused{}, sawExtent{};
struct View {
    uint8_t* p = static_cast<uint8_t*>(VirtualAlloc(nullptr, 0x84000000u, MEM_RESERVE, PAGE_NOACCESS));
    View() {
        assert(p);
        for (auto tag : {first, 0x82000000u, 0x82e68000u})
            assert(VirtualAlloc(p+tag, 0x10000, MEM_COMMIT, PAGE_READWRITE) == p+tag);
    }
    ~View() { assert(VirtualFree(p, 0, MEM_RELEASE)); }
};
void prepare(uint8_t* p, unsigned hp, unsigned flags, unsigned ready) {
    std::memset(p+first, 0, 0x10000);
    auto word = [&](unsigned a, unsigned v) { ppc_st32(p+a, v); };
    word(event, chain); word(chain, owner); word(owner+20, actor);
    word(event+12, actor); word(event+4, result);
    word(actor+1216, hp); word(actor+192, 0x10203040);
    word(actor+396, comp); word(comp+44, ready); word(comp+4, rig); word(rig+32, manager);
    word(actor+340, render); word(render, vtable); word(vtable+80, 0x800);
    p[actor+976] = uint8_t(flags);
    p[comp+52] = bool(flags & 0x20u);
    ppc_stf32(p+actor+84, 3.125);
    word(manager+52, mainNode); word(manager+56, mainNode);
    word(mainNode, clipNode); word(mainNode+20, 0x7ffff800u); word(mainNode+24, mainTrack);
    word(mainTrack+72, 0x7ffff800u); p[mainTrack+210] = 1;
    ppc_stf32(p+mainTrack+100, 1.0);
    word(actor+376, 0x110u); word(clipNode+20, 0x110u); word(clipNode+24, clip);
    word(clip+72, 0x110u); p[clip+210] = 1; ppc_stf32(p+clip+100, 1.0);
}
}

namespace logx {
void Write(Level, const char* fmt, ...) {
    char msg[2048];
    va_list args;
    va_start(args, fmt);
    std::vsnprintf(msg, sizeof(msg), fmt, args);
    va_end(args);
    ++writes;
    if (std::strstr(msg, "rag=00016200/1/1")) sawWeight = true;
    if (std::strstr(msg, " complete ")) sawComplete = true;
    if (std::strstr(msg, " delayed ")) sawDelayed = true;
    if (std::strstr(msg, " retired ")) sawReused = true;
    if (std::strstr(msg, " bodies=2/2 span=2.000,5.000,0.000")) sawExtent = true;
    // The observer must restore the caller's Windows thread state.
    _mm_setcsr(_mm_getcsr() | 0x20);
    SetLastError(999);
}
}

// Stub only the external callbacks. The condition, flag updates, branches,
// output bytes, stack spills and callback ordering are the game's own code.
void ppc_icall(PPCContext& ctx, uint8_t*, uint32_t target) {
    ++calls;
    if (target == 0x800) ctx.r[3] = manager;
    else if (target == 0x8212b100) ctx.r[3] = 1;
    else assert(target == 0x8218d260);
}
PPC_FUNC(sub_827161B8) { ++calls; base[uint32_t(ctx.r[3])+52] = 1; }
PPC_FUNC(sub_825F4360) { ++calls; base[clip+210] = 0; }
PPC_FUNC(sub_825F5FC8) { ++calls; ppc_stf32(base+clip+100, ctx.f[1]); }
PPC_FUNC(sub_825B8038) { ++calls; }
PPC_FUNC(sub_826B29A0) { std::abort(); }
static void local_sub_826B0918(PPCContext& ctx, uint8_t*) { ++calls; ctx.r[3] = clipNode; }

// INCLUDE ROUTINES
namespace gamma_soldier { void delayed(const uint8_t*, uint64_t); }
namespace gamma_pc { void SoldierObservations(const uint8_t*); }

namespace gamma_pc {
struct TestPad { int16_t lx, ly; uint16_t buttons; };
TestPad input(int t, const uint8_t* base) {
    TestPad p{};
    // INCLUDE REPLAY
    return p;
}
void checkRoute(const uint8_t* base) {
    const int variant = std::atoi(std::getenv("GAMMA_QA_SOLDIER_VARIANT"));
    for (unsigned hz : {30u, 60u}) {
        unsigned attack = 0, heavy = 0, grab = 0, tutorial = 0;
        for (unsigned i=0; i<90*hz; ++i) {
            const auto time = i * 1000 / hz;
            const auto pad = input(12200+time, base);
            attack += pad.buttons == 0x4000;
            heavy += pad.buttons == 0x8000;
            grab += pad.buttons == 0x2000;
            tutorial += time >= 30700 && time < 33800 && pad.buttons == 0x1000;
        }
        assert(attack && heavy && (grab > 0) == (variant == 2) && tutorial >= 4);
        std::printf("PASS controller %u Hz variant=%d A=%u X=%u Y=%u B=%u\n",
                    hz, variant, tutorial, attack, heavy, grab);
    }
}
}

int main(int argc, char** argv) {
    assert(argc == 2);
    const bool enabled = std::atoi(argv[1]) != 0;
    assert(enabled == gamma_soldier::enabled);
    View left, right;
    unsigned tests = 0;
    struct Pair { PPCFunc *old, *updated; unsigned argument; };
    Pair functions[] = {{before_82430AC0, after_82430AC0, event},
                        {before_8249F8D0, after_8249F8D0, event},
                        {before_8249F9C0, after_8249F9C0, event},
                        {before_8249FC58, after_8249FC58, actor}};
    for (const auto& pair : functions)
        for (auto hp : {0u, 1u, 40u, 0xffffffffu})
            for (auto flags : {0u, 1u, 0x20u, 0x40u, 0x60u, 0x80u, 0xa0u, 0xc0u, 0xffu})
                for (auto ready : {0u, 1u, 4u, 5u}) {
                    prepare(left.p, hp, flags, ready);
                    std::memcpy(right.p+first, left.p+first, 0x10000);
                    PPCContext a{}, b{};
                    a.r[1] = first + 0xff00;
                    a.r[3] = pair.argument;
                    a.lr = 0x80334455;
                    a.xer_so = 1;
                    std::memcpy(&b, &a, sizeof(a));
                    calls = 0;
                    pair.old(a, left.p);
                    unsigned expected = calls;
                    calls = 0;
                    pair.updated(b, right.p);
                    assert(calls == expected);
                    assert(!std::memcmp(&a, &b, sizeof(a)));
                    assert(!std::memcmp(left.p+first, right.p+first, 0x10000));
                    ++tests;
                }
    // Check an unreadable optional link and a cyclic tree without altering
    // the actor or entering an unbounded walk.
    prepare(left.p, 0, 0x40u, 1);
    ppc_st32(left.p+mainNode, mainNode);
    ppc_st32(left.p+rig+96, 7);
    ppc_st32(left.p+rig+92, 0x64000000u);
    std::memcpy(right.p+first, left.p+first, 0x10000);
    _mm_setcsr(0x1f80);
    SetLastError(457);
    for (unsigned i=0; i<1000; ++i)
        gamma_soldier::sample(right.p, actor, 0x824A4004u, 0, 0);
    assert(GetLastError() == 457 && _mm_getcsr() == 0x1f80);
    assert(!std::memcmp(left.p+first, right.p+first, 0x10000));
    for (auto *base : {left.p, right.p}) {
        ppc_st32(base+rig+96, 2);
        ppc_st32(base+rig+92, 0x18001);
        ppc_st32(base+0x18000+56, 0x18100);
        ppc_st32(base+0x18000+60+56, 0x18300);
        ppc_stf32(base+0x18100+272, 2.0);
        ppc_stf32(base+0x18300+276, -5.0);
    }
    gamma_soldier::sample(right.p, actor, 0x8243400Cu, 0, 0);
    gamma_pc::SoldierObservations(right.p);
    const uint64_t now = GetTickCount64();
    gamma_soldier::delayed(right.p, now + 251);
    ppc_st32(right.p+actor+1216, 40);
    gamma_soldier::delayed(right.p, now + 1001);
    assert(sawDelayed == enabled && sawReused == enabled && sawExtent == enabled);
    assert(GetLastError() == 457 && _mm_getcsr() == 0x1f80);
    ppc_st32(right.p+actor+1216, 0);
    assert(!std::memcmp(left.p+first, right.p+first, 0x10000));
    assert((writes > 0) == enabled && sawWeight == enabled && sawComplete == enabled);
    if (enabled) gamma_pc::checkRoute(right.p);
    std::printf("PASS soldier trace enabled=%u, %u differential calls, 1000 ticks, "
                "%u logs, external callbacks simulated\n", unsigned(enabled), tests, writes);
}
