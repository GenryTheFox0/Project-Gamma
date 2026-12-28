#pragma once

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>

namespace gamma16 {
constexpr unsigned kFrames = 256;
constexpr unsigned kChannels = 6;
using Pcm = std::array<float,kFrames*kChannels>;

// The guest sends six planar big-endian float channels. The host takes
// interleaved FL, FR, C, LFE, SL, SR in 256-frame packets.
template<typename ReadWord>
float ConvertPcm(ReadWord read, Pcm& out) {
    float peak = 0;
    for (unsigned c=0; c<kChannels; ++c) {
        for (unsigned n=0; n<kFrames; ++n) {
            float sample = std::bit_cast<float>(read((c*kFrames+n)*4));
            if (!std::isfinite(sample)) sample = 0;
            peak = std::max(peak,std::abs(sample));
            out[n*kChannels+c] = sample;
        }
    }
    return peak;
}
} // namespace gamma16
