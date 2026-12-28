#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include "cpu/ppc_ops.h"
#include <cassert>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <initializer_list>
#include <io.h>

// INCLUDE GUARDS

// The in-memory fixture contains one current clip and one physics driver.
// Only external interfaces are simulated. The two event handlers, both
// pickup routines, animation tree lookup, driver registration / removal,
// channel creation and blend evaluation come from the title.
namespace {
constexpr unsigned first = 0x10000, event = 0x10100, chain = 0x10200, owner = 0x10300;
constexpr unsigned actor = 0x11000, render = 0x12000, vtable = 0x12100, comp = 0x13000;
constexpr unsigned rig = 0x14000, manager = 0x15000, mainNode = 0x16000, clipNode = 0x16100;
constexpr unsigned mainTrack = 0x16200, clip = 0x16300, driver = 0x16400, driverNode = 0x16500;
constexpr unsigned mainKey = 0x7ffff800, clipKey = 0x29, soldier = 0x820384e8, other = 0x82038400;
constexpr unsigned frames = 0x82e2c804, stack = 0x1ff00;
unsigned starts{}, ends{}, complete{}, notify{}, callbacks{};
struct View {
    uint8_t* p = static_cast<uint8_t*>(VirtualAlloc(nullptr, 0x84000000u, MEM_RESERVE, PAGE_NOACCESS));
    View() {
        assert(p);
        for (auto tag : {first, 0x82000000u, 0x82030000u, 0x82050000u, 0x82070000u,
                         0x82e20000u, 0x82e60000u, 0x82e70000u})
            assert(VirtualAlloc(p+tag, 65536, MEM_COMMIT, PAGE_READWRITE) == p+tag);
        ppc_st32(p+soldier+184, 0x810);
        ppc_st32(p+other+184, 0x810);
    }
    ~View() { assert(VirtualFree(p, 0, MEM_RELEASE)); }
};

// Two small ordered maps, each with a list at +0 and tree root at +4.
void change(uint8_t* p, unsigned map, unsigned key, unsigned value) {
    assert(map == manager+48 || map == manager+56);
    assert(key == mainKey || key == clipKey);
    const unsigned c = clipNode + (map == manager+56 ? 32 : 0);
    const unsigned m = mainNode + (map == manager+56 ? 32 : 0);
    const unsigned n = key == mainKey ? m : c;
    ppc_st32(p+n+20, key);
    ppc_st32(p+n+24, value);
    const auto root = ppc_ld32(p+c+24) ? c : ppc_ld32(p+m+24) ? m : 0;
    const auto next = ppc_ld32(p+m+24) ? m : 0;
    ppc_st32(p+c+4, next);
    ppc_st32(p+c+16, next);
    ppc_st32(p+map, root);
    ppc_st32(p+map+4, root);
}
void prepare(uint8_t* p, unsigned hp, unsigned flags, unsigned ready, unsigned vt = soldier) {
    std::memset(p+first, 0, 65536);
    auto word = [&](unsigned a, unsigned v) { ppc_st32(p+a, v); };
    word(event, chain); word(chain, owner); word(owner+20, actor);
    word(actor, vt); word(actor+1216, hp); word(actor+192, 0xffffffffu);
    word(actor+396, comp); word(comp+44, ready); word(comp+4, rig); word(rig+32, manager);
    word(actor+340, render); word(render, vtable); word(vtable+80, 0x800);
    word(actor+1020, 0x18000); word(actor+376, clipKey);
    p[actor+976] = uint8_t(flags);
    p[rig] = p[manager+85] = 1;
    ppc_stf32(p+actor+84, 3.125);
    ppc_stf32(p+manager+68, 1);
    ppc_stf32(p+frames, 1.0 / 60);
    word(clip+72, clipKey); word(clip+144, 0xffffffffu); word(clip+168, 0x18000u);
    p[clip+210] = 1; p[clip+14] = 1;
    ppc_stf32(p+clip+24, .10); ppc_stf32(p+clip+100, 1); ppc_stf32(p+clip+120, 1);
    change(p, manager+48, clipKey, clip); change(p, manager+56, clipKey, clip);
    starts = ends = complete = notify = callbacks = 0;
}
PPCContext call(PPCFunc* routine, uint8_t* p, unsigned arg, unsigned param = 0) {
    PPCContext ctx{};
    ctx.r[1] = stack; ctx.r[3] = arg; ctx.r[4] = param;
    ctx.r[30] = 0xfedcba9876543210ull; ctx.r[31] = 0x1234567887654321ull;
    ctx.f[31] = -12.5; ctx.lr = 0x80334455; ctx.xer_so = 1;
    routine(ctx, p);
    assert(ctx.r[1] == stack && ctx.lr == 0x80334455);
    assert(ctx.r[30] == 0xfedcba9876543210ull && ctx.r[31] == 0x1234567887654321ull);
    assert(ctx.f[31] == -12.5);
    return ctx;
}
} // namespace

PPC_FUNC(sub_82686470);
PPC_FUNC(sub_829A1960);
void ppc_jump_ctr(PPCContext& ctx, uint8_t* base) {
    ppc_icall(ctx, base, uint32_t(ctx.ctr));
}
void ppc_icall(PPCContext& ctx, uint8_t* base, uint32_t target) {
    ++callbacks;
    switch(target) {
    case 0x800: ctx.r[3] = manager; break;
    case 0x810: case 0x821588b0: case 0x8212dd00: case 0x82122da0:
    case 0x82110220: case 0x82127dc0: break;
    case 0x8212b100: ctx.r[3] = 1; break;
    case 0x8218d260:
        assert(ctx.r[3] == actor && uint32_t(ctx.r[4]) == 0x8203a514 && ctx.r[5] == 0);
        ++complete;
        break;
    case 0x82715cd0: case 0x82715cd8: case 0x82715ce0: ctx.r[3] = 1; break;
    case 0x82715ce8: ctx.r[3] = 0; break;
    case 0x82686470: sub_82686470(ctx, base); break;
    case 0x829a1960: sub_829A1960(ctx, base); break;
    case 0x829a1660: assert(ctx.r[3] == driver); ++starts; break;
    case 0x829a1638: assert(ctx.r[3] == driver); ++ends; break;
    case 0x82715cf8: assert(ctx.r[3] == driver); break;
    default: std::fprintf(stderr, "Unexpected callback %08x\n", target); std::abort();
    }
}
PPC_FUNC(sub_826B29A0) {
    assert(ctx.r[3] == 48 || ctx.r[3] == 212);
    const auto dst = ctx.r[3] == 48 ? driver : mainTrack;
    std::memset(base+dst, 0, ctx.r[3]);
    ctx.r[3] = dst;
}
PPC_FUNC(sub_826B1938) { change(base, ctx.r[3], ctx.r[4], ctx.r[5]); }
PPC_FUNC(sub_826B19A8) { change(base, ctx.r[3], ctx.r[4], 0); }
PPC_FUNC(sub_826B16D8) {
    change(base, ctx.r[3], clipKey, 0);
    change(base, ctx.r[3], mainKey, 0);
}
PPC_FUNC(local_sub_826C3B50) {
    assert(ctx.r[3] == rig+60 && ctx.r[4] == driver && !ppc_ld32(base+rig+60));
    ctx.r[3] = 0;
}
PPC_FUNC(sub_826C3828) {
    assert(ctx.r[3] == rig+60 && ctx.r[4] == driver);
    ppc_st32(base+rig+60, driverNode);
    ppc_st32(base+driverNode, driver);
}
PPC_FUNC(sub_826C3760) {
    assert(ctx.r[3] == rig+60 && ctx.r[4] == driverNode);
    ppc_st32(base+rig+60, 0);
}
PPC_FUNC(sub_825F6560) { base[ctx.r[3]+210] = 0; }
PPC_FUNC(sub_825B8038) { ++notify; }
PPC_FUNC(sub_826B9708) { ctx.r[3] = 0; }
PPC_FUNC(local_sub_826B46B0) { ctx.r[3] = 1; }
#define EXTERNAL(name) PPC_FUNC(name) { ++callbacks; }
EXTERNAL(sub_825BA968) EXTERNAL(sub_825BAA90) EXTERNAL(sub_826FBD70)
EXTERNAL(sub_826B39B8) EXTERNAL(sub_82621A40) EXTERNAL(sub_825B80A0)
EXTERNAL(sub_82622278) // World bounds update belongs to the physics engine.
#define UNREACHED(name) PPC_FUNC(name) { std::fprintf(stderr, "Unexpected " #name "\n"); std::abort(); }
UNREACHED(sub_825B8550) UNREACHED(sub_825F43A8) UNREACHED(sub_829A29F8)
UNREACHED(local_sub_829A2C30) UNREACHED(__imp__sub_82608390) UNREACHED(sub_825F0DB0)
UNREACHED(sub_825F2538) UNREACHED(__imp__sub_825EFE08) UNREACHED(sub_825F1FF8)
UNREACHED(sub_825F2B40) UNREACHED(sub_826B2720) UNREACHED(__imp__sub_82737FD0)
UNREACHED(sub_825CBFD0) UNREACHED(__imp__sub_825AF650) UNREACHED(local_sub_825AE888)
UNREACHED(local_sub_825AE918) UNREACHED(sub_825AE8D8) UNREACHED(sub_825AED10)
UNREACHED(sub_825B3E20) UNREACHED(sub_825B7318)
UNREACHED(__imp__sub_825F0418) UNREACHED(__imp__sub_825F23B8)
UNREACHED(local_sub_825EFE08) UNREACHED(sub_825EFC40) UNREACHED(sub_825EFCB8)
UNREACHED(sub_826C3910) UNREACHED(local_sub_825EF340) UNREACHED(sub_826BE640)
UNREACHED(sub_826BE6D0) UNREACHED(sub_826BE770) UNREACHED(sub_829F4F5C)
UNREACHED(sub_825F64D8)
#define ppc_call(ctx, base, target, lo, size) ppc_icall(ctx, base, target)
// INCLUDE ROUTINES
#undef ppc_call

namespace {
bool active(uint8_t* p) {
    return p[comp+52] && p[mainTrack+210] && ppc_ld32(p+mainNode+24) == mainTrack &&
           ppc_ld32(p+mainNode+32+24) == mainTrack && ppc_ld32(p+rig+64) == 1;
}
void step(uint8_t* p, unsigned hz) {
    ppc_stf32(p+frames, 1.0 / hz);
    for (auto obj : {clip, mainTrack})
        if (p[obj+210] && p[obj+204]) call(sub_825F38D0, p, manager, obj);
}
void followBody(uint8_t* p) {
    // Recorded root-body positions from Soldier3. Feed the body data to
    // the game's animation manager and verify its physical channel reads
    // each new position via 825F5CC8 -> 825F4B48 -> 82686470 -> 829A1960.
    constexpr float samples[][3] = {{-5.943f,2.131f,25.534f}, {4.909f,.645f,6.815f},
                                    {27.445f,2.886f,2.119f}, {50.527f,.481f,21.448f}};
    constexpr unsigned bones = 0x17000, body = 0x17400;
    ppc_st32(p+rig+88, 0);
    ppc_st32(p+rig+92, bones|1);
    ppc_st32(p+rig+96, 1);
    ppc_st32(p+bones+56, body);
    assert(!p[clip+210] && active(p));
    for (auto& sample : samples) {
        for (unsigned i=0; i<3; ++i) ppc_stf32(p+body+272+i*4, sample[i]);
        const auto elapsed = ppc_ldf32(p+driver+44);
        call(sub_825F5CC8, p, manager);
        assert(ppc_ldf32(p+driver+44) > elapsed);
        assert(!std::memcmp(p+driver+16, p+body+272, 12));
    }
}
void verifyBlend(uint8_t* p, unsigned hz) {
    assert(active(p) && ppc_ldf32(p+mainTrack+120) == 1);
    assert(ppc_ldf32(p+mainTrack+100) == 0 && p[mainTrack+204] == 1);
    double previous = 0;
    for (unsigned i=0; i<hz; ++i) {
        step(p, hz);
        const auto w = ppc_ldf32(p+mainTrack+100);
        assert(w > 0 && w >= previous && w <= 1 && active(p));
        previous = w;
    }
    assert(previous == 1 && p[mainTrack+204] == 0);
    assert(ppc_ld32(p+actor+1216) == 0 && (p[actor+976] & 0x60) == 0x60);
    followBody(p);
}
void split(uint8_t* p, unsigned hz) {
    prepare(p, 0, 0x83, 5);
    call(old_8249F9C0, p, event);
    assert(!ppc_ld32(p+manager+56) && !active(p) && !p[clip+210]);
    assert(starts == 0 && complete == 1 && notify == 1);
    prepare(p, 0, 0x83, 5);
    call(sub_8249F9C0, p, event);
    assert(p[clip+210] && ppc_ldf32(p+clip+100) == 1 && ppc_ldf32(p+clip+120) == 0);
    assert(ppc_ldf32(p+actor+1004) == 3.125);
    call(sub_8249F8D0, p, event); // late Start
    call(sub_8249F9C0, p, event); // repeated Full
    call(sub_8249FC58, p, actor); // AIEnclaveDead
    assert(starts == 1 && complete == 1 && notify == 1);
    verifyBlend(p, hz);
    assert(!p[clip+210] && ppc_ld32(p+manager+56) == mainNode+32);
    std::printf("PASS %u Hz Full before Start: stock empty, direct fade 0 -> 1, one completion\n", hz);
}
void pickup(uint8_t* p, PPCFunc* before, PPCFunc* after, unsigned hz) {
    for (auto routine : {before, after}) {
        prepare(p, 0, 0x82, 5);
        call(sub_8249F8D0, p, event);
        assert(active(p) && starts == 1);
        call(routine, p, actor+932);
        assert(!ppc_ld32(p+manager+56) && !ppc_ld32(p+manager+52));
        assert((p[actor+976] & 0x10) != 0 && !ppc_ld32(p+actor+1216));
        // 824A1058..60 clears the attached bit, 824A1290 calls 8249FC58.
        p[actor+976] &= 0xef;
        if (routine == before) {
            assert(ends == 0 && p[comp+52] && ppc_ld32(p+rig+64) == 1);
            call(old_8249FC58, p, actor);
            assert(!active(p) && !ppc_ld32(p+manager+56) && starts == 1);
        } else {
            assert(ends == 1 && !p[comp+52] && !ppc_ld32(p+rig+64));
            call(sub_8249FC58, p, actor);
            assert(starts == 2 && complete == 1);
            verifyBlend(p, hz);
        }
    }
}
void stale(uint8_t* p, unsigned hz) {
    prepare(p, 0, 0xa2, 5);
    call(old_8249FC58, p, actor);
    for (unsigned i=0; i<hz; ++i) step(p, hz);
    assert(!active(p) && !ppc_ld32(p+manager+56));
    prepare(p, 0, 0xa2, 5);
    call(sub_8249FC58, p, actor);
    assert(starts == 1 && complete == 1);
    verifyBlend(p, hz);
    std::printf("PASS %u Hz two interrupted pickups and stale Started bit, one driver per released actor\n", hz);
}
void unchanged(uint8_t* left, uint8_t* right) {
    struct Pair { PPCFunc *old, *updated; unsigned arg; };
    Pair pairs[] = {{old_8249FC58, sub_8249FC58, actor}, {old_8249F9C0, sub_8249F9C0, event},
                    {old_824A0DF8, sub_824A0DF8, actor+932}, {old_8243A4D8, sub_8243A4D8, actor+932}};
    unsigned tests = 0;
    for (const auto& pair : pairs)
        for (auto hp : {0u, 1u, 20u, 0xffffffffu})
            for (auto vt : {soldier, other})
                for (auto ready : {0u, 1u, 4u, 5u})
                    for (unsigned flags = 0; flags < 256; ++flags) {
                        if (!hp && vt == soldier && (ready&1) && (flags&0x80) &&
                            !(flags&0x18) && pair.arg != actor+932) continue;
                        prepare(left, hp, flags, ready, vt);
                        std::memcpy(right+first, left+first, 65536);
                        auto a = call(pair.old, left, pair.arg);
                        const unsigned nc = callbacks, ns = starts, nf = complete, nn = notify;
                        callbacks = starts = complete = notify = 0;
                        auto b = call(pair.updated, right, pair.arg);
                        assert(callbacks == nc && starts == ns && complete == nf && notify == nn);
                        assert(!std::memcmp(&a, &b, sizeof(a)));
                        assert(!std::memcmp(left+first, right+first, 65536));
                        assert(ppc_ld32(right+actor+1216) == hp);
                        ++tests;
                    }
    // SoldierEnc's four authored hit clips put Full 6, 7, 7 or 10 frames
    // after Start. Include even a same-tick dispatch, plus longer gaps.
    for (unsigned hz : {30u, 60u, 120u}) {
        for (unsigned gap=0; gap<=20; ++gap) {
            prepare(left, 0, 0x83, 5);
            call(sub_8249F8D0, left, event);
            for (unsigned i=0; i<gap; ++i) step(left, hz);
            std::memcpy(right+first, left+first, 65536);
            auto a = call(old_8249F9C0, left, event);
            auto b = call(sub_8249F9C0, right, event);
            assert(!std::memcmp(&a, &b, sizeof(a)));
            assert(!std::memcmp(left+first, right+first, 65536));
            assert(starts == 1 && complete == 2 && active(right));
            for (unsigned i=0; i<hz; ++i) step(right, hz);
            assert(ppc_ldf32(right+mainTrack+100) == 1);
            ++tests;
        }
    }
    // Disabled or occupied components must not be reinitialized. Include
    // both render and rig teardown, with the original clip still in scope.
    for (unsigned reason=0; reason<6; ++reason) {
        prepare(left, 0, 0xa2, 5);
        switch (reason) {
        case 0: left[rig] = 0; break;
        case 1: left[manager+85] = 0; break;
        case 2: left[comp+52] = 1; break;
        case 3: ppc_st32(left+rig+64, 1); break;
        case 4: ppc_st32(left+rig+60, driverNode); break;
        case 5: ppc_st32(left+rig+32, 0); break;
        }
        std::memcpy(right+first, left+first, 65536);
        auto a = call(old_8249FC58, left, actor);
        auto b = call(sub_8249FC58, right, actor);
        assert(!std::memcmp(&a, &b, sizeof(a)));
        assert(!std::memcmp(left+first, right+first, 65536));
        assert(starts == 0);
        ++tests;
    }
    // A real zero-weight fade is in progress. Repeated direct calls must
    // do nothing, regardless of controller weight or the current frame.
    for (auto flags : {0x80, 0x81, 0x82, 0x83}) {
        prepare(left, 0, flags, 5);
        std::memcpy(right+first, left+first, 65536);
        auto oldCall = call(old_8249FC58, left, actor);
        starts = complete = notify = 0;
        auto newCall = call(sub_8249FC58, right, actor);
        assert(!std::memcmp(&oldCall, &newCall, sizeof(oldCall)));
        assert(!std::memcmp(left+first, right+first, 65536));
        ++tests;
        for (int i=0; i<10; ++i) {
            std::memcpy(right+first, left+first, 65536);
            auto a = call(old_8249FC58, left, actor);
            auto b = call(sub_8249FC58, right, actor);
            assert(!std::memcmp(&a, &b, sizeof(a)));
            assert(!std::memcmp(left+first, right+first, 65536));
            assert(starts == 1 && complete == 1 && active(left));
            step(left, 60);
            ++tests;
        }
    }
    std::printf("PASS %u differential calls, identical title registers, callbacks and 64 KiB state\n", tests);
}
} // namespace

int main() {
    _setmode(_fileno(stdin), _O_BINARY);
    View left, right;
    unsigned addr, value, count = 0;
    while (std::fread(&addr, 4, 1, stdin)) {
        assert(std::fread(&value, 4, 1, stdin) == 1);
        assert(addr >= 0x82000400 && addr <= 0x82076f74);
        for (auto* p : {left.p, right.p}) std::memcpy(p+addr, &value, 4);
        ++count;
    }
    assert(count == 19);
    for (unsigned hz : {30u, 60u, 120u}) {
        split(left.p, hz);
        pickup(left.p, old_8243A4D8, sub_8243A4D8, hz);
        pickup(left.p, old_824A0DF8, sub_824A0DF8, hz);
        stale(left.p, hz);
    }
    std::puts("PASS original manager applied four recorded root-body positions in all 12 transitions");
    unchanged(left.p, right.p);
}
