// Windows and standard headers of the offline C++ tests. The player never includes this file.
#pragma once
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <fcntl.h>
#include <immintrin.h>
#include <io.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <barrier>
#include <bit>
#include <cassert>
#include <chrono>
#include <cmath>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <functional>
#include <initializer_list>
#include <iterator>
#include <memory>
#include <mutex>
#include <random>
#include <set>
#include <string>
#include <thread>
#include <utility>
#include <vector>

// Run at idle priority and show output at once, even if the test stops early.
inline void startTest() {
    SetPriorityClass(GetCurrentProcess(), IDLE_PRIORITY_CLASS);
    std::setvbuf(stdout, nullptr, _IONBF, 0);
}
struct GuestRange { uint32_t address, size = 65536; };
// Reserve a title address space and commit only the ranges a test may touch.
inline uint8_t* reserveGuest(uint64_t size, std::initializer_list<GuestRange> ranges) {
    auto* base = static_cast<uint8_t*>(VirtualAlloc(nullptr, size, MEM_RESERVE, PAGE_NOACCESS));
    assert(base);
    for (const auto& range : ranges)
        assert(VirtualAlloc(base+range.address, range.size, MEM_COMMIT, PAGE_READWRITE));
    return base;
}
// Repeatable numbers for the allocator tests.
struct Xorshift {
    uint32_t seed = 0x534507F1u;
    uint32_t operator()() {
        seed ^= seed<<13; seed ^= seed>>17; seed ^= seed<<5;
        return seed;
    }
};
// Values that two versions of a service must produce alike. Scratch.trace reads this file.
inline void writeTrace(const std::vector<uint32_t>& values) {
    auto* file = std::fopen("memory_values.bin", "wb");
    assert(file && std::fwrite(values.data(), 4, values.size(), file) == values.size());
    assert(!std::fclose(file));
}
