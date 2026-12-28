// Native Windows implementation of the game's resource and transform helpers.
// The five entry points preserve the caller-visible registers. All data stays
// in the original tracked mapping, including first-write notifications.
#include "cpu/ppc_context.h"
#include "core/log.h"
#include <atomic>
#include <bit>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <immintrin.h>
#include <intrin.h>

namespace gamma_pc_data {
static_assert(sizeof(void*) == 8 && std::endian::native == std::endian::little);
namespace {
enum Operation { Tree, Key, Matrix, Ordered, Copy, Identity, Total };
constexpr const char* names[] = {"lookup", "key", "matrix-fma", "matrix-ordered", "copy", "identity"};
std::atomic<uint64_t> counts[Total]{};
#ifdef GAMMA_DATA_PROBE
constexpr bool record = true;
#else
const bool record = std::getenv("GAMMA_QA_MUTE") != nullptr;
#endif

__attribute__((noinline, cold)) void countCall(Operation op) {
    const auto n = counts[op].fetch_add(1, std::memory_order_relaxed) + 1;
    if (n == 1 || n == 4096 || n == 65536 || n == 1048576)
        LOGR("PC x64 data: %s %llu calls", names[op], static_cast<unsigned long long>(n));
}
inline void observe(Operation op) {
    if (__builtin_expect(record, 0)) countCall(op);
}

inline uint32_t raw(const uint8_t* p) {
    uint32_t n;
    std::memcpy(&n, p, sizeof(n));
    return n;
}
inline uint32_t word(const uint8_t* p) { return __builtin_bswap32(raw(p)); }
inline float real(const uint8_t* p) { return std::bit_cast<float>(word(p)); }
inline void writeRaw(uint8_t* p, uint32_t n) { std::memcpy(p, &n, sizeof(n)); }

// Separate virtual addresses can be views of the same physical allocation.
// Use the original forward word order whenever either span can wrap or both
// are in a shared window. Never hand a possible alias to memcpy or SIMD.
inline bool separate(uint32_t dst, uint32_t src) {
    // Signed address differences in [-63,63] map to [0,126] modulo 2^32.
    // Below 2 GiB neither operand can be a physical alias or wrap.
    if ((dst | src) < 0x80000000u) return uint32_t(dst - src + 63) >= 127u;
    if (dst > 0xffffffc0u || src > 0xffffffc0u) return false;
    if (dst > 0xa0000000u - 64 && src > 0xa0000000u - 64) return false;
    return dst + size_t(64) <= src || src + size_t(64) <= dst;
}

struct Alphabet {
    uint8_t data[256]{};
    constexpr Alphabet() {
        for (unsigned c = 0; c < 256; ++c)
            data[c] = c >= 'a' && c <= 'z' ? c - 32 :
                      (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ? c : '_';
    }
};
inline constexpr Alphabet alphabet{};

// The application also runs on x86-64-v2 machines. Gate the packed path on
// both CPU support and Windows saving XMM/YMM registers for the process.
bool checkFma() {
    int data[4];
    __cpuid(data, 1);
    constexpr unsigned required = (1u << 12) | (1u << 27) | (1u << 28);
    return (unsigned(data[2]) & required) == required && (_xgetbv(0) & 6) == 6;
}
const bool hasFma = checkFma();

// The two source matrices have 32 single-precision elements total. Convert
// byte order once per row. Lane order is the PC's x,y,z,w throughout.
inline __m128 swapWords(__m128 v) {
    const auto bytes = _mm_setr_epi8(3,2,1,0, 7,6,5,4, 11,10,9,8, 15,14,13,12);
    return _mm_castsi128_ps(_mm_shuffle_epi8(_mm_castps_si128(v), bytes));
}
inline __m128 row(const uint8_t* p) {
    return swapWords(_mm_castsi128_ps(_mm_loadu_si128(reinterpret_cast<const __m128i*>(p))));
}

struct LastColumn {
    float result, left2, right2, left1, right1, left3, right3;
};

// A row is accumulated in the game's 0,3,1,2 order. The first product rounds
// to float, then each accumulated term has exactly one FMA rounding.
__attribute__((target("fma"), noinline))
bool packedProduct(uint8_t* result, const uint8_t* left, const uint8_t* right, LastColumn& last) {
    const __m128 a[] = {row(left), row(left+16), row(left+32), row(left+48)};
    const __m128 b[] = {row(right), row(right+16), row(right+32), row(right+48)};
    // Keep non-finites and possible overflow on the scalar path, preserving
    // the CRT's operand-dependent NaN payload selection. Compare as integers.
    __m128i high = _mm_setzero_si128();
    for (unsigned i = 0; i < 4; ++i) {
        auto x = _mm_slli_epi32(_mm_castps_si128(a[i]), 1);
        auto y = _mm_slli_epi32(_mm_castps_si128(b[i]), 1);
        high = _mm_max_epu32(high, _mm_max_epu32(x, y));
    }
    if (_mm_movemask_epi8(_mm_cmpgt_epi32(_mm_srli_epi32(high, 1),
                                          _mm_set1_epi32(0x5d800000)))) return false;
    __m128 out{};
    for (unsigned i = 0; i < 4; ++i) {
        out = _mm_mul_ps(b[0], _mm_shuffle_ps(a[i], a[i], 0x00));
        out = _mm_fmadd_ps(b[3], _mm_shuffle_ps(a[i], a[i], 0xff), out);
        out = _mm_fmadd_ps(b[1], _mm_shuffle_ps(a[i], a[i], 0x55), out);
        out = _mm_fmadd_ps(b[2], _mm_shuffle_ps(a[i], a[i], 0xaa), out);
        _mm_storeu_si128(reinterpret_cast<__m128i*>(result+16*i), _mm_castps_si128(swapWords(out)));
    }
    last = {out[3], a[3][2], b[2][3], a[3][1], b[1][3], a[3][3], b[3][3]};
    return true;
}

// Keep the exact load-before-store order for in-place products. The caller
// may intentionally observe earlier writes through an alias. At the top of
// the address space the mapping has mirrored edges for signed displacements.
void orderedProduct(uint8_t* base, uint32_t dst, uint32_t a, uint32_t b, LastColumn& last) {
#pragma clang fp contract(off)
    for (unsigned i = 0; i < 4; ++i) {
        const auto* l = base + uint32_t(a + 16*i + 8);
        for (unsigned j = 0; j < 4; ++j) {
            const auto* r = base + uint32_t(b + 4*j + 32);
            float value = real(r-32) * real(l-8);
            const float b3 = real(r+16), a3 = real(l+4);
            const float b1 = real(r-16), a1 = real(l-4);
            const float b2 = real(r), a2 = real(l);
            value = __builtin_fmaf(b3, a3, value);
            value = __builtin_fmaf(b1, a1, value);
            value = __builtin_fmaf(b2, a2, value);
            writeRaw(base + dst, __builtin_bswap32(std::bit_cast<uint32_t>(value)));
            last = {value, a2, b2, a1, b1, a3, b3};
            dst += 4;
            __asm__ volatile("" ::: "memory");
        }
    }
}
} // namespace

void report() {
    if (!record) return;
    LOGR("PC x64 data totals: lookup=%llu key=%llu matrix-fma=%llu matrix-ordered=%llu copy=%llu identity=%llu",
         counts[Tree].load(), counts[Key].load(), counts[Matrix].load(), counts[Ordered].load(),
         counts[Copy].load(), counts[Identity].load());
}

// 826B0918. Walk current nodes, including animation controllers that can be
// removed during a frame. No stale mapping survives an erase or a pool reuse.
void lookup(PPCContext& ctx, uint8_t* base) {
    const auto key = uint32_t(ctx.r[4]), output = uint32_t(ctx.r[5]);
    const bool so = ctx.xer_so;
    auto address = word(base + uint32_t(ctx.r[3]) + 4);
    if (address) {
        uint8_t carry = ctx.xer_ca;
        while (true) {
            __asm__ volatile("" ::: "memory");
            const uint8_t* node = base + address;
            const uint32_t value = word(node + 20);
            if (value == key) {
                if (output) {
                    const auto data = raw(node + 24);
                    writeRaw(base + output, data);
                    ctx.r[11] = __builtin_bswap32(data);
                } else {
                    ctx.r[11] = key;
                }
                ctx.cr[6] = {false, output != 0, output == 0, so};
                break;
            }
            const bool smaller = key < value;
            carry = smaller;
            const uint32_t side = smaller ? 0u : 4u;
            address = word(base + uint32_t(address + side));
            if (!address) {
                ctx.r[11] = side;
                ctx.cr[6] = {smaller, !smaller, false, so};
                break;
            }
        }
        ctx.xer_ca = carry;
    }
    ctx.r[3] = address;
    ctx.cr[0] = {false, address != 0, address == 0, so};
    observe(Tree);
}

// 826B46B0. The running checksum uses the table's *stored* byte order.
// Shifting in that order removes a byte swap per character. Read from the
// mounted data, so edits or a later import cannot leave a cached table stale.
void resourceKey(PPCContext& ctx, uint8_t* base) {
    const auto* text = base + uint32_t(ctx.r[3]);
    const auto* table = base + 0x82e30c68u;
    const auto first = *text;
    const bool so = ctx.xer_so;
    ctx.r[7] = 0xffffffff82e30c68ull;
    ctx.r[8] = uint64_t(int64_t(int8_t(first)));
    ctx.r[11] = 0;
    if (!first) {
        ctx.r[3] = 0;
        ctx.r[9] = ~uint64_t(0);
        ctx.r[10] = 0xffffffff82e30000ull;
        ctx.cr[6] = {false, false, true, so};
        observe(Key);
        return;
    }
    uint32_t crc = first >= '0' && first <= '9' ? raw(table + 640) ^ 0xffffff00u : 0xffffffffu;
    uint32_t previous;
    uint8_t c = first;
    int last;
    do {
        __asm__ volatile("" ::: "memory");
        last = int8_t(c);
        previous = crc;
        const auto index = (crc >> 24) ^ alphabet.data[c];
        crc = raw(table + 4*index) ^ (crc << 8);
        if (++text == base + 0x100000000ull) text = base;
        c = *text;
    } while (c);
    const int limit = (last >= 'a' && last <= 'z') ? 'z' :
                      (last >= 'A' && last <= 'Z') ? 'Z' : last < '0' ? '0' : '9';
    ctx.cr[6] = {last < limit, last > limit, last == limit, so};
    ctx.cr[0] = {false, false, true, so};
    ctx.r[9] = __builtin_bswap32(crc);
    ctx.r[10] = __builtin_bswap32(previous) >> 8;
    ctx.r[3] = ~ctx.r[9];
    observe(Key);
}

// 826BD6F0. Resolve the three tags once for the normal non-aliasing path.
void multiply(PPCContext& ctx, uint8_t* base) {
    const auto d = ctx.r[3], a = ctx.r[4], b = ctx.r[5];
    LastColumn last;
    const bool packed = hasFma && separate(d, a) && separate(d, b) &&
        packedProduct(base + uint32_t(d), base + uint32_t(a), base + uint32_t(b), last);
    if (!packed) orderedProduct(base, d, a, b, last);
    ctx.r[6] = b + 32;
    ctx.r[7] = ctx.r[8] = 0;
    ctx.r[9] = d + 64;
    ctx.r[10] = a + 72;
    ctx.r[11] = b + 48;
    ctx.f[0] = last.result;
    ctx.f[8] = last.left2;
    ctx.f[9] = last.right2;
    ctx.f[10] = last.left1;
    ctx.f[11] = last.right1;
    ctx.f[12] = last.left3;
    ctx.f[13] = last.right3;
    ctx.cr[0] = {false, false, true, ctx.xer_so != 0};
    ctx.xer_ca = 1;
    observe(packed ? Matrix : Ordered);
}

// 826BD808. The release binary copies the first fifteen float payloads as
// raw words. Only the last value is observable as a widened float in f0.
void copyMatrix(PPCContext& ctx, uint8_t* base) {
    const auto d = uint32_t(ctx.r[3]), s = uint32_t(ctx.r[4]);
    auto* out = base + d;
    const auto* input = base + s;
    if (separate(d, s)) {
        std::memcpy(out, input, 64);
        ctx.f[0] = real(input + 60);
    } else {
        for (unsigned offset = 0; offset < 60; offset += 4) {
            writeRaw(out + offset, raw(input + offset));
            __asm__ volatile("" ::: "memory");
        }
        const uint32_t tail = raw(input + 60);
        writeRaw(out + 60, tail);
        ctx.f[0] = std::bit_cast<float>(__builtin_bswap32(tail));
    }
    observe(Copy);
}

// A caller may point into the game's constant area. Write the diagonal
// before reading zero, then fill the three gaps between diagonal entries.
static void customIdentity(PPCContext& ctx, uint8_t* base) {
    auto* out = base + uint32_t(ctx.r[3]);
    const auto one = raw(base + 0x82000428u);
    for (unsigned i = 0; i < 64; i += 20) writeRaw(out + i, one);
    const auto zero = raw(base + 0x820005a0u);
    const auto fill = _mm_set1_epi32(zero);
    for (unsigned i = 4; i < 64; i += 20)
        _mm_storeu_si128(reinterpret_cast<__m128i*>(out + i), fill);
    ctx.r[11] = 0xffffffff82000000ull;
    ctx.f[0] = std::bit_cast<float>(__builtin_bswap32(zero));
    ctx.f[13] = std::bit_cast<float>(__builtin_bswap32(one));
    observe(Identity);
}

// 826BDAA8. Supply four complete rows in stored byte order on the ordinary
// path. Keep custom constants and aliasing behavior available to mods.
void identity(PPCContext& ctx, uint8_t* base) {
    constexpr auto w = __builtin_bswap32(std::bit_cast<uint32_t>(1.0f));
    if (__builtin_expect(raw(base + 0x82000428u) != w || raw(base + 0x820005a0u) != 0 ||
                         uint32_t(ctx.r[3] - (0x820005a0u - 63u)) < 67u, 0))
        return customIdentity(ctx, base);
    static constexpr uint32_t rows[]{w,0,0,0, 0,w,0,0, 0,0,w,0, 0,0,0,w};
    std::memcpy(base + uint32_t(ctx.r[3]), rows, sizeof(rows));
    ctx.r[11] = 0xffffffff82000000ull;
    ctx.f[0] = 0.0;
    ctx.f[13] = 1.0;
    observe(Identity);
}
} // namespace gamma_pc_data
