// Stop a test when the title code under test leaves the functions that were given to it.
#pragma once
#include "test_headers.hpp"
#include "cpu/ppc_ops.h"

void ppc_icall(PPCContext&, uint8_t*, uint32_t target) {
    std::fprintf(stderr, "Unexpected call %08X\n", target);
    std::abort();
}
void ppc_jump_ctr(PPCContext&, uint8_t*) { std::abort(); }
[[noreturn]] void ppc_trap(PPCContext&, uint32_t, const char*) { std::abort(); }
