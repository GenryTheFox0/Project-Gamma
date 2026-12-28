// An immutable table of x64 functions grouped by the original address tag.
// No pointer value is truncated, and unused instruction slots take one bit.
// The tag is only used to consume an existing 32-bit vtable/branch operand.
#pragma once
#include <cstdint>
namespace gamma_entry {
inline constexpr uint32_t first=0x82110000u,code=0x8219F920u,end=0x82E09858u;
inline constexpr uint64_t pageCount=(end-code+255u)/256u;
inline constexpr uint64_t edges=(code-first)/16;
using Entry=PPCFunc*;
struct Page { uint64_t bits=0;Entry* start=nullptr; };
struct Branch { Entry fn=nullptr;uint32_t token=0; };
static_assert(sizeof(Entry)==8 && sizeof(Page)==16 && sizeof(Branch)==16);
extern Page pages[pageCount];
extern Branch branches[edges];
inline unsigned count(uint64_t n)noexcept{return unsigned(__builtin_popcountll(n));}
inline Entry plain(uint32_t token)noexcept {
    const uint32_t delta=token-code;
    if(delta>=end-code || (delta&3u))return nullptr;
    const auto& page=pages[delta>>8];
    const uint64_t bit=uint64_t(1)<<((delta>>2)&63u);
    if(!(bit&page.bits))return nullptr;
    return page.start[count(page.bits&(bit-1))];
}
inline Entry resolve(PPCContext& ctx,uint32_t token)noexcept {
    if(token>=code)return plain(token);
    const auto delta=token-first;
    if(delta>=code-first || (delta&15u))return nullptr;
    const auto& jump=branches[delta>>4];
    if(!jump.fn)return nullptr;
    // A compiled call through a veneer exposes these two values to its
    // callee. The actual host call uses a complete 64-bit function pointer.
    ctx.r[11]=ctx.ctr=uint64_t(int64_t(int32_t(jump.token)));
    return jump.fn;
}
inline void call(PPCContext& ctx,uint8_t* mem,uint32_t token) {
    if(const auto fn=resolve(ctx,token))return fn(ctx,mem);
    ppc_icall(ctx,mem,token);
}
} // namespace gamma_entry
