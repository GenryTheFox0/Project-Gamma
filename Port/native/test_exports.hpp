// Registry of the host services under test. Include it after the kernel headers.
#pragma once
#include "test_headers.hpp"
#include "kernel/exports.h"
#include "kernel/memory.h"

namespace kernel {
uint8_t* g_base = nullptr;
std::array<std::array<ExportFn, 1024>, 2> registered{};
void RegisterExport(Library lib, uint32_t ordinal, ExportFn fn) {
    auto& entry = registered.at(unsigned(lib)).at(ordinal);
    assert(!entry);
    entry = fn;
}
// Call a service with up to eight register arguments.
inline uint64_t callExport(Library lib, uint32_t ordinal, std::initializer_list<uint64_t> args) {
    PPCContext ctx{};
    unsigned index = 3;
    for (auto value : args) ctx.r[index++] = value;
    auto fn = registered.at(unsigned(lib)).at(ordinal);
    assert(fn);
    fn(ctx, g_base);
    return ctx.r[3];
}
}
inline void startMemory() {
    assert(mem::Init());
    kernel::g_base = mem::Base();
}
