// Save, restore and compare one block of title memory around two versions of a routine.
#pragma once
#include "test_headers.hpp"

namespace kernel { uint8_t* g_base = nullptr; }

template<uint32_t First, uint32_t Extent> struct GuestBlock {
    using State = std::array<uint8_t, Extent>;
    static void save(State& state) { std::memcpy(state.data(), kernel::g_base+First, Extent); }
    static void restore(const State& state) { std::memcpy(kernel::g_base+First, state.data(), Extent); }
    static void expect(const State& state, unsigned test = 0) {
        const auto* actual = kernel::g_base+First;
        if (!std::memcmp(actual, state.data(), Extent)) return;
        unsigned at = 0;
        while (state[at] == actual[at]) ++at;
        std::printf("FAIL case %u byte %04X wanted %02X actual %02X\n", test, at, state[at], actual[at]);
        std::exit(2);
    }
};
