#pragma once

#include <cstdint>

#include "cpu/ppc_context.h"
#include "xex/xex.h"

// The USA XDK 6534 image contains 16-byte function veneers in a range
// excluded by data_ranges. Their destination is an existing host function.
// Leave imports, ordinary compiled bodies and unknown calls untouched.
namespace gamma16 {
constexpr uint32_t kFirst = 0x82110000u;
constexpr uint32_t kEnd   = 0x8219F920u; // first registered import
constexpr uint32_t kText = 0x821B1FC8u;
constexpr uint32_t kCodeEnd = 0x82E09858u;

inline uint32_t BranchTarget(const xex::Image& image, uint32_t va) {
    if (va < kFirst || va >= kEnd || (va & 15u) ||
        image.title_id != 0x534507F1u || image.base != 0x82000000u ||
        image.entry != 0x824C6158u || !image.Contains(va, 16)) return 0;
    const uint32_t hi = image.U32(va);
    const uint32_t lo = image.U32(va + 4);
    if ((hi & 0xFFFF0000u) != 0x3D600000u || // lis  r11, imm16
        (lo & 0xFFFF0000u) != 0x396B0000u || // addi r11, r11, simm16
        image.U32(va + 8) != 0x7D6903A6u || // mtctr r11
        image.U32(va + 12) != 0x4E800420u) return 0; // bctr, no link
    const uint32_t dest = (hi << 16) + uint32_t(int32_t(int16_t(lo)));
    if (dest < kText || dest >= kCodeEnd || (dest & 3u) ||
        !image.Contains(dest, 4)) return 0;
    return dest;
}

template <typename Lookup, typename Observer>
inline bool CallBranch(PPCContext& ctx, uint8_t* base, uint32_t va,
                       const xex::Image& image, Lookup lookup, Observer observe) {
    const uint32_t dest = BranchTarget(image, va);
    if (!dest) return false;
    PPCFunc* fn = lookup(dest);
    if (!fn) return false;
    observe(va, dest);
    // lis sign-extends the high halfword. Destinations in this title are
    // all in 0x82xxxxxx. bctr leaves LR (the caller's return address) alone.
    ctx.r[11] = ctx.ctr = uint64_t(int64_t(int32_t(dest)));
    fn(ctx, base);
    return true;
}
} // namespace gamma16
