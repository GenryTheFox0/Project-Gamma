#pragma once
#include <bit>
#include <cstdint>
#include <cstring>
#include <immintrin.h>

namespace gamma_mixer {
constexpr unsigned frames = 256;
constexpr unsigned stride = sizeof(float) * frames;
constexpr unsigned speakers = 6;

// Each voice presents planar, big-endian floats. Only the loads and stores
// touch that representation. Samples in x64 registers run in playback order.
inline __m128 samples(const uint8_t* src) {
    const auto swap = _mm_setr_epi8(3,2,1,0, 7,6,5,4, 11,10,9,8, 15,14,13,12);
    auto packet = _mm_loadu_si128(reinterpret_cast<const __m128i*>(src));
    return _mm_castsi128_ps(_mm_shuffle_epi8(packet, swap));
}
inline void write(uint8_t* dst, __m128 value) {
    const auto swap = _mm_setr_epi8(3,2,1,0, 7,6,5,4, 11,10,9,8, 15,14,13,12);
    auto packet = _mm_shuffle_epi8(_mm_castps_si128(value), swap);
    _mm_storeu_si128(reinterpret_cast<__m128i*>(dst), packet);
}
inline float readGain(const uint8_t* p) {
    uint32_t bits;
    std::memcpy(&bits, p, sizeof(bits));
    return std::bit_cast<float>(__builtin_bswap32(bits));
}

// Match the single-rounding path of the original build on each CPU target.
// In x86-64-v2 the product and sum are evaluated as doubles before narrowing.
inline __m128 mix(__m128 source, __m128 gain, __m128 previous) {
#ifdef __FMA__
    return _mm_fmadd_ps(source, gain, previous);
#else
    auto pair = [](__m128 a, __m128 b, __m128 c) {
        return _mm_cvtpd_ps(_mm_add_pd(_mm_mul_pd(_mm_cvtps_pd(a), _mm_cvtps_pd(b)), _mm_cvtps_pd(c)));
    };
    auto hi = [](__m128 value) { return _mm_movehl_ps(value, value); };
    return _mm_movelh_ps(pair(source, gain, previous), pair(hi(source), hi(gain), hi(previous)));
#endif
}

inline void addUnity(uint8_t* dst, const uint8_t* src) {
    for (unsigned i = 0; i < stride; i += 16)
        write(dst + i, _mm_add_ps(samples(src + i), samples(dst + i)));
}

struct Fade {
    __m128 gains[4], advance;
    void start(__m128 initial, __m128 delta) {
        const auto twice = _mm_add_ps(delta, delta);
        advance = _mm_add_ps(twice, twice);
        gains[0] = initial;
        gains[1] = _mm_add_ps(initial, delta);
        gains[2] = _mm_add_ps(initial, twice);
        gains[3] = _mm_add_ps(initial, _mm_add_ps(twice, delta));
    }
    __m128 apply(unsigned group, __m128 src, __m128 dst) {
        const auto value = mix(src, gains[group], dst);
        gains[group] = _mm_add_ps(gains[group], advance);
        return value;
    }
};

inline void ramp(uint8_t* dst, const uint8_t* src, float from, float to, bool replace) {
    const float step = (to - from) * (1.f / frames);
    auto initial = mix(_mm_set1_ps(step), _mm_setr_ps(0.f, 1.f, 2.f, 3.f), _mm_set1_ps(from));
    const auto delta = _mm_set1_ps(step * 4.f);
    if (replace) {
        for (unsigned i = 0; i < stride; i += 16) {
            write(dst + i, _mm_mul_ps(samples(src + i), initial));
            initial = _mm_add_ps(initial, delta);
        }
        return;
    }

    // The accumulation routine advances four independent gain groups.
    // Recomputing from a single slope changes low bits on long fades.
    Fade fade;
    fade.start(initial, delta);
    for (unsigned i = 0; i < stride; i += 64) {
        for (unsigned g = 0; g < 4; ++g) {
            const auto offset = i + g * 16;
            write(dst + offset, fade.apply(g, samples(src + offset), samples(dst + offset)));
        }
    }
}

struct Planes {
    uint8_t* data;
    unsigned channels;
    uint8_t* operator[](unsigned index) const { return data + index * stride; }
};

// The USA master sends 36 routes to a six-channel destination. Mix a tile of
// 16 frames entirely in native floats. Load each plane once and store it once
// after every contribution, preserving the original per-destination order.
inline void surround(Planes src, Planes dst, uint8_t* routes) {
    struct Path { Fade fade; unsigned in, out; };
    Path paths[speakers * speakers];
    unsigned active = 0;
    for (unsigned i = 0; i < speakers*speakers; ++i, routes += 12) {
        if (routes[0] >= speakers || routes[1] >= speakers) continue;
        auto& p = paths[active++];
        p.in = routes[0];
        p.out = routes[1];
        const float from = readGain(routes+4);
        const float step = (readGain(routes+8)-from) * (1.f/frames);
        p.fade.start(mix(_mm_set1_ps(step), _mm_setr_ps(0.f,1.f,2.f,3.f), _mm_set1_ps(from)),
                     _mm_set1_ps(4.f * step));
        std::memcpy(routes+4, routes+8, 4);
    }
    for (unsigned offset = 0; offset < stride; offset += 64) {
        __m128 input[speakers][4], accum[speakers][4];
        for (unsigned c = 0; c < speakers; ++c)
            for (unsigned g = 0; g < 4; ++g) {
                input[c][g] = samples(src[c]+offset+16*g);
                accum[c][g] = samples(dst[c]+offset+16*g);
            }
        for (unsigned i = 0; i < active; ++i) {
            auto& p = paths[i];
            for (unsigned g = 0; g < 4; ++g)
                accum[p.out][g] = p.fade.apply(g, input[p.in][g], accum[p.out][g]);
        }
        for (unsigned c = 0; c < speakers; ++c)
            for (unsigned g = 0; g < 4; ++g) write(dst[c]+offset+16*g, accum[c][g]);
    }
}

inline void route(Planes src, Planes dst, uint8_t* routes, unsigned count, bool replace, bool sameDescriptor) {
    if (!count) {
        if (sameDescriptor) return;
        for (unsigned i = 0; i < dst.channels; ++i) {
            if (i < src.channels) {
                if (replace) std::memmove(dst[i], src[i], stride);
                else addUnity(dst[i], src[i]);
            } else if (replace) {
                // A missing input produces an empty lane only in overwrite mode.
                std::memset(dst[i], 0, stride);
            }
        }
        return;
    }
    for (unsigned n = 0; n < count; ++n, routes += 12) {
        unsigned in = routes[0], out = routes[1];
        if (out >= dst.channels) continue;
        if (in >= src.channels) {
            if (replace) std::memset(dst[out], 0, stride);
            continue;
        }
        ramp(dst[out], src[in], readGain(routes + 4), readGain(routes + 8), replace);
        // The target gain becomes the starting point of the next packet.
        std::memcpy(routes + 4, routes + 8, 4);
    }
}
} // namespace gamma_mixer
