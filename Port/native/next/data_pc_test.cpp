#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include "cpu/ppc_context.h"
#include "core/log.h"
#include <algorithm>
#include <array>
#include <bit>
#include <cassert>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <immintrin.h>
#include <io.h>
#include <random>

namespace logx {
void Write(Level, const char* fmt, ...) {
    va_list args;
    va_start(args, fmt);
    std::vprintf(fmt, args);
    va_end(args);
    std::puts("");
}
}

#define ROUTINE(name) extern "C" PPCFunc original_##name; namespace gamma_pc_data { void name(PPCContext&, uint8_t*); }
ROUTINE(lookup)
ROUTINE(resourceKey)
ROUTINE(copyMatrix)
ROUTINE(identity)
ROUTINE(multiply)
namespace gamma_pc_scalar { void multiply(PPCContext&, uint8_t*); }

namespace {
constexpr unsigned low = 0x10000, high = 0x82000000u, table = 0x82e30c68u;
constexpr uint64_t top = 0x100000000ull;
constexpr uint32_t src = low + 0x1000, rhs = low + 0x1100, dst = low + 0x1200;
std::mt19937 rng(76835);
uint64_t cases;
struct View {
    uint8_t* reservation = static_cast<uint8_t*>(
        VirtualAlloc(nullptr, top + 0x20000, MEM_RESERVE, PAGE_NOACCESS));
    uint8_t* data = reservation + 0x10000;
    void map(uint8_t* p, size_t n) {
        assert(VirtualAlloc(p, n, MEM_COMMIT, PAGE_READWRITE) == p);
    }
    View() {
        assert(reservation);
        map(reservation, 0x30000);
        map(data + high, 0x1000);
        map(data + (table & ~4095u), 0x2000);
        map(data + 0xa0000000, 0x1000);
        map(data + 0xc0000000, 0x1000);
        map(data + top - 0x10000, 0x20000);
    }
    ~View() { assert(VirtualFree(reservation, 0, MEM_RELEASE)); }
};

void store(uint8_t* p, uint32_t x) {
    x = __builtin_bswap32(x);
    std::memcpy(p, &x, 4);
}
uint32_t read(const uint8_t* p) {
    uint32_t x;
    std::memcpy(&x, p, 4);
    return __builtin_bswap32(x);
}
PPCContext registers(uint32_t d, uint32_t a, uint32_t b) {
    PPCContext ctx{};
    for (auto& r : ctx.r) r = uint64_t(rng()) << 32 | rng();
    for (auto& f : ctx.f) f = double(rng());
    for (auto& cr : ctx.cr)
        cr = {bool(rng() & 1), bool(rng() & 1), bool(rng() & 1), bool(rng() & 1)};
    ctx.xer_ca = rng() & 1;
    ctx.xer_so = rng() & 1;
    ctx.r[3] = (ctx.r[3] & 0xffffffff00000000ull) | d;
    ctx.r[4] = (ctx.r[4] & 0xffffffff00000000ull) | a;
    ctx.r[5] = (ctx.r[5] & 0xffffffff00000000ull) | b;
    return ctx;
}

void check(const char* type, PPCFunc original, PPCFunc candidate, PPCContext input,
           uint8_t* a, uint8_t* b, uint64_t first, size_t length) {
    ++cases;
    std::memcpy(b + first, a + first, length);
    PPCContext left, right;
    std::memcpy(&left, &input, sizeof(left));
    std::memcpy(&right, &input, sizeof(right));
    const auto csr = _mm_getcsr();
    original(left, a);
    _mm_setcsr(csr);
    candidate(right, b);
    _mm_setcsr(csr);
    const bool regs = !std::memcmp(&left, &right, sizeof(left));
    const bool memory = !std::memcmp(a + first, b + first, length);
    if (regs && memory) return;
    std::printf("FAIL %s case=%llu csr=%x d=%llx a=%llx b=%llx\n", type, cases, csr,
                input.r[3], input.r[4], input.r[5]);
    if (!regs) {
        const auto* l = reinterpret_cast<const uint8_t*>(&left);
        const auto* r = reinterpret_cast<const uint8_t*>(&right);
        for (size_t i = 0; i < sizeof(left); ++i)
            if (l[i] != r[i]) std::printf("ctx[%zu] %x != %x\n", i, l[i], r[i]);
    }
    if (!memory) {
        for (size_t i = 0; i + 4 <= length; i += 4)
            if (read(a + first + i) != read(b + first + i))
                std::printf("memory[%llx] %x != %x\n", first + i,
                            read(a + first + i), read(b + first + i));
    }
    std::fflush(stdout);
    std::exit(2);
}

void names(uint8_t* a, uint8_t* b) {
    assert(_setmode(_fileno(stdin), _O_BINARY) != -1);
    assert(std::fread(a + table, 1, 1024, stdin) == 1024);
    std::memcpy(b + table, a + table, 1024);
    const auto key = [&](unsigned len) {
        a[src + len] = 0;
        check("resource", original_resourceKey, gamma_pc_data::resourceKey,
              registers(src, 0, 0), a, b, src, len + 1);
    };
    key(0);
    for (unsigned i = 1; i < 256; ++i) {
        a[src] = uint8_t(i);
        key(1);
        for (unsigned j = 1; j < 256; ++j) {
            a[src+1] = uint8_t(j);
            key(2);
        }
    }
    for (unsigned i = 0; i < 500; ++i) {
        const unsigned n = 1 + rng() % 600;
        for (unsigned j = 0; j < n; ++j) a[src+j] = uint8_t(1 + rng()%255);
        const auto offset = table + (rng()%1024);
        a[offset] ^= 0x40;
        b[offset] ^= 0x40;
        key(n);
        a[offset] ^= 0x40;
        b[offset] ^= 0x40;
    }
    for (const char* text : {"EnclaveSoldier", "HitReactComplete", "Army_Soldier_01", "IsSoldierDead"}) {
        std::strcpy(reinterpret_cast<char*>(a+src), text);
        key(unsigned(std::strlen(text)));
        auto ctx = registers(src, 0, 0);
        gamma_pc_data::resourceKey(ctx, b);
        std::printf("resource %s=%08x\n", text, unsigned(ctx.r[3]));
    }
    for (unsigned i = 0; i < 12; ++i) a[top-12+i] = b[top-12+i] = 'A' + i;
    a[0] = b[0] = 'x';
    check("resource wrap", original_resourceKey, gamma_pc_data::resourceKey,
          registers(0xfffffff4u, 0, 0), a, b, 0, 2);
}

constexpr uint32_t root = low + 0x4000;
constexpr uint32_t node(unsigned i) { return root + 64 + i * 32; }
constexpr uint32_t keyAt(unsigned i) { return i * 0x01000000u; }
void trees(uint8_t* a, uint8_t* b) {
    store(a+root+4, 0);
    check("empty", original_lookup, gamma_pc_data::lookup,
          registers(root, 123, dst), a, b, root, 64);
    store(a+root+4, node(128));
    for (unsigned i = 1; i < 256; ++i) {
        const auto step = (i & -i) / 2;
        store(a + node(i), step ? node(i-step) : 0);
        store(a + node(i)+4, step ? node(i+step) : 0);
        store(a + node(i)+20, keyAt(i));
        store(a + node(i)+24, rng());
    }
    std::memcpy(b+root, a+root, 64+256*32);
    for (unsigned i = 0; i < 10000; ++i) {
        const unsigned n = 1 + rng() % 255;
        const unsigned out = (i & 2) ? 0u : (dst + i % 7);
        const unsigned key = i & 1 ? keyAt(n) : rng();
        const auto data = rng();
        store(a + node(n)+24, data);
        store(b + node(n)+24, data);
        check("tree", original_lookup, gamma_pc_data::lookup, registers(root, key, out),
              a, b, dst-16, 48);
    }
    check("tree output alias", original_lookup, gamma_pc_data::lookup,
          registers(root, keyAt(42), node(42)+24), a, b, node(42), 32);
}

constexpr uint32_t patterns[] = {0, 0x80000000, 1, 0x7fffff, 0x807fffff, 0x00800000, 0x3f800000,
    0x3fc00000, 0x3f800001, 0x979abe15, 0xbc800000, 0x7f7fffff, 0xff7fffff, 0x7f800000,
    0xff800000, 0x7f812345, 0xff843210, 0x7fc08010, 0xffc46010};

void matrices(uint8_t* a, uint8_t* b) {
    const auto saved = _mm_getcsr();
    for (unsigned mode = 0; mode < 8; ++mode) {
        _mm_setcsr(0x1f80 | (mode & 1 ? 0x8040 : 0) | (mode / 2 << 13));
        for (unsigned i = 0; i < 5000; ++i) {
            const uint32_t x = src + (rng() & 15), y = rhs + (rng() & 15);
            uint32_t z = dst + (rng() & 15);
            switch (i % 10) {
                case 0: z = x; break;
                case 1: z = y; break;
                case 2: z = x + 1 + rng()%63; break;
                case 3: z = y - 1 - rng()%63; break;
            }
            auto ctx = registers(z, x, y);
            for (auto start : {x, y}) for (unsigned j = 0; j < 16; ++j) {
                auto v = rng();
                if (i%7 == 0) v = patterns[rng()%std::size(patterns)];
                else if (i%7 <= 2) v = (v & 0x807fffffu) | (115u+rng()%28u)<<23;
                else if (i%7 <= 4) v = (v & 0x807fffffu) | (rng()%186u)<<23;
                else if (i%7 == 5) v = j%5 == 0 ? 0x3f800000u : 0;
                store(a + start + 4*j, v);
            }
            if (i%11 == 0) {
                store(a + y, 0x979abe15);
                store(a + y+48, 0x3f800001);
                store(a + x, 0x3f800000);
                store(a + x+12, 0x3fc00000);
                store(a + x+4, 0);
                store(a + x+8, 0);
            }
            for (auto fn : {gamma_pc_data::multiply, gamma_pc_scalar::multiply}) {
                check(fn == gamma_pc_data::multiply ? "multiply" : "scalar multiply",
                      original_multiply, fn, ctx, a, b, src-32, 0x290);
            }
            check("copy", original_copyMatrix, gamma_pc_data::copyMatrix, ctx, a, b, src-32, 0x290);
            const auto one = i%17 ? 0x3f800000u : rng();
            const auto nil = i%17 ? 0u : rng();
            store(a + high + 1064, one);
            store(b + high + 1064, one);
            store(a + high + 1440, nil);
            store(b + high + 1440, nil);
            check("identity", original_identity, gamma_pc_data::identity, ctx, a, b, src-32, 0x290);
        }
    }
    _mm_setcsr(saved);
    for (int i = -63; i < 4; ++i)
        check("identity alias", original_identity, gamma_pc_data::identity,
              registers(high + 1440 + i, 0, 0), a, b, high, 2048);
    for (unsigned i=0; i<128; ++i) {
        const auto value = rng();
        a[0xa0000000u+i] = b[0xa0000000u+i] = uint8_t(value);
        a[top-64+i] = b[top-64+i] = uint8_t(value);
        a[i] = b[i] = uint8_t(value);
        a[-64+int(i)] = b[-64+int(i)] = uint8_t(value);
    }
    std::memcpy(b+rhs, a+rhs, 64);
    for (uint32_t x : {0xffffffe0u, 0xfffffffcu, 0xa0000000u}) {
        check("edge input", original_multiply, gamma_pc_data::multiply,
              registers(0xc0000000, x, rhs), a, b, 0xc0000000u, 96);
        check("edge copy", original_copyMatrix, gamma_pc_data::copyMatrix,
              registers(0xc0000000, x, rhs), a, b, 0xc0000000u, 96);
    }
}

// Three actual Windows views of one backing allocation. The latter two
// deliberately alias the same offsets in both upper address windows.
struct AliasViews {
    HANDLE section = CreateFileMappingW(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0, 0x10000, nullptr);
    uint8_t* start;
    uint8_t* space;
    AliasViews() {
        assert(section);
        auto* hint = static_cast<uint8_t*>(
            VirtualAlloc(nullptr, 0x40010000u, MEM_RESERVE, PAGE_NOACCESS));
        assert(hint && uintptr_t(hint) > 0xa0000000u);
        assert(VirtualFree(hint, 0, MEM_RELEASE));
        start = hint;
        space = reinterpret_cast<uint8_t*>(uintptr_t(start)-0xa0000000u);
        for (size_t delta : {0u, 0x20000000u, 0x40000000u})
            assert(MapViewOfFileEx(section, FILE_MAP_WRITE, 0, 0, 0x10000, hint+delta) == hint+delta);
    }
    ~AliasViews() {
        for (size_t delta : {0u, 0x20000000u, 0x40000000u})
            assert(UnmapViewOfFile(start+delta));
        assert(CloseHandle(section));
    }
};

void aliases() {
    AliasViews a, b;
    constexpr uint32_t first = 0xa0002000u;
    for (unsigned i = 0; i < 128; ++i) {
        for (auto alias : {0xc0002000u, 0xe0002000u}) {
            const auto offset = unsigned(int(i)-64);
            for (unsigned n = 0; n < 128; ++n)
                store(a.space + first - 128 + 4*n, std::bit_cast<uint32_t>(float(rng() % 600)/64.f));
            const auto ctx = registers(alias+offset, first, first+200);
            check("alias copy", original_copyMatrix, gamma_pc_data::copyMatrix,
                  ctx, a.space, b.space, first-128, 512);
            check("alias multiply", original_multiply, gamma_pc_data::multiply,
                  ctx, a.space, b.space, first-128, 512);
        }
    }
}

double measure(PPCFunc fn, PPCContext& ctx, uint8_t* base, int runs, bool mutate=false, bool stream=false) {
    const auto input = ctx.r[3];
    auto start = std::chrono::steady_clock::now();
    for (int i = 0; i < runs; ++i) {
        ctx.r[3] = input + (stream ? (i & 511)*64u : 0u);
        if (mutate) ctx.r[4] = keyAt(1 + unsigned(i) % 255);
        fn(ctx, base);
    }
    auto stop = std::chrono::steady_clock::now();
    return std::chrono::duration<double, std::nano>(stop-start).count()/runs;
}
void bench(const char* label, PPCFunc before, PPCFunc after, PPCContext ctx, uint8_t* data,
           int runs=300000, bool mutate=false, bool stream=false) {
    std::array<double, 9> first{}, second{};
    PPCContext orig = ctx, pc = ctx;
    for (unsigned i = 0; i < first.size(); ++i) {
        orig = pc = ctx;
        if (i%2) second[i] = measure(after, pc, data, runs, mutate, stream);
        first[i] = measure(before, orig, data, runs, mutate, stream);
        if (!(i%2)) second[i] = measure(after, pc, data, runs, mutate, stream);
    }
    std::sort(first.begin(), first.end());
    std::sort(second.begin(), second.end());
    std::printf("median(ns) %-14s %8.2f -> %8.2f   %.2fx\n", label, first[4], second[4], first[4]/second[4]);
}
void timings(uint8_t* p) {
    store(p+high+1064, 0x3f800000);
    store(p+high+1440, 0);
    for (unsigned i = 0; i < 16; ++i) {
        store(p+src+4*i, std::bit_cast<uint32_t>(float(i)*.01f));
        store(p+rhs+4*i, std::bit_cast<uint32_t>(float(i)*.02f));
    }
    auto ctx = registers(dst, src, rhs);
    bench("matrix", original_multiply, gamma_pc_data::multiply, ctx, p, 40000);
    bench("matrix-scalar", original_multiply, gamma_pc_scalar::multiply, ctx, p, 40000);
    bench("copy", original_copyMatrix, gamma_pc_data::copyMatrix, ctx, p);
    bench("identity", original_identity, gamma_pc_data::identity, ctx, p);
    bench("tree", original_lookup, gamma_pc_data::lookup, registers(root, 0, dst), p, 200000, true);
    bench("identity[512]", original_identity, gamma_pc_data::identity, ctx, p, 300000, false, true);
    bench("copy[512]", original_copyMatrix, gamma_pc_data::copyMatrix, ctx, p, 300000, false, true);
    std::strcpy(reinterpret_cast<char*>(p+src), "ArmySoldier_BottlingFactory");
    bench("resource", original_resourceKey, gamma_pc_data::resourceKey, registers(src,0,0), p, 100000);
}
}

int main() {
    View left, right;
    names(left.data, right.data);
    trees(left.data, right.data);
    matrices(left.data, right.data);
    aliases();
    std::printf("PASS %llu calls: full %zu-byte contexts, writes, guard bytes, 8 FP modes, PC and forced scalar\n",
                cases, sizeof(PPCContext));
    timings(left.data);
}
