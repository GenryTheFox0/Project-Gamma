// Title side of the audio mixer tests: the graph lock and its imports, and calls of original routines.
// The including test defines first, extent, pcr and sp, and includes the mixer headers before this file.
#pragma once
#include "test_guest_block.hpp"
#include "test_refused_calls.hpp"

namespace kernel {
uint8_t TakeDisplayLock(uint32_t address) {
    assert(address == gamma_mixer::graph && !R32(address));
    W32(address, pcr);
    return 1;
}
void DropDisplayLock(uint32_t address, uint8_t prior) {
    assert(address == gamma_mixer::graph && R32(address) == pcr && prior == 1);
    W32(address, 0);
}
}
using Block = GuestBlock<first, extent>;
using State = Block::State;
std::array<PPCFunc*, 402> imports{};
void installLocks() {
    imports[296] = [](PPCContext& c, uint8_t*) { c.r[3] = 1; };
    imports[297] = [](PPCContext& c, uint8_t*) { assert(c.r[3] == 1); c.r[3] = 2; };
    imports[231] = [](PPCContext& c, uint8_t*) { kernel::TakeDisplayLock(uint32_t(c.r[3])); c.r[3] = 0; };
    imports[230] = [](PPCContext& c, uint8_t*) { kernel::DropDisplayLock(uint32_t(c.r[3]), 1); c.r[3] = 0; };
}
uint32_t runTitle(PPCFunc* routine, PPCFunc** table, uint32_t a, uint32_t b = 0, uint32_t c = 0) {
    PPCContext ctx{};
    ctx.imports = imports.data(); ctx.table = table;
    ctx.r[1] = sp; ctx.r[3] = a; ctx.r[4] = b; ctx.r[5] = c; ctx.r[13] = pcr;
    routine(ctx, kernel::g_base);
    assert(ctx.r[1] == sp && ctx.r[13] == pcr);
    return uint32_t(ctx.r[3]);
}
