// Used only in the comparison executable. There is no boot, profile, file
// system access or live thread creation from the title in this fixture.
#include <bit>
#include <stdexcept>
#include <cstdarg>
#include "title_descriptor.hpp"

namespace app {
uint32_t BootLanguage() { return 11; }
}
namespace gamma_pc {
std::string ExecutableName() { return "system-test.exe"; }
}

struct Returned { uint32_t code; };
namespace kernel {
uint32_t RegisterData(Library, uint32_t, uint32_t n) {
    static uint32_t next = 0x1B000;
    uint32_t at = next;
    next += (n + 15) & ~15u;
    assert(next <= 0x1D000);
    return at;
}
int64_t GuestNs() { return 0; }
void InitCriticalSection(uint32_t) {}
Library LibraryFromName(const char* name) {
    if (!std::strcmp(name, "xboxkrnl.exe")) return Library::Kernel;
    if (!std::strcmp(name, "xam.xex")) return Library::Xam;
    return Library::Unknown;
}
uint32_t ExportAddress(Library lib, uint32_t ordinal) {
    return lib == Library::Kernel && ordinal == 0xCFu ? 0x9F0ABCD0u : 0u;
}
std::vector<ThreadRef> Threads() { return {CurrentRef()}; }
ThreadRef CreateThread(const ThreadStart&) { return {}; }
bool StartPcThread(ThreadRef) { assert(false); return false; }
void SetProcessor(Thread& t, uint8_t cpu) { t.processor = cpu; }
void Resume(Thread& t) { if (t.suspend > 0) --t.suspend; }
uint32_t Suspend(Thread& t) { return uint32_t(t.suspend++); }
[[noreturn]] void ExitThread(uint32_t code) { throw Returned{code}; }
[[noreturn]] void Shutdown(int code) { throw Returned{uint32_t(code)}; }
}
[[noreturn]] void ppc_trap(PPCContext&, uint32_t, const char*) { std::abort(); }

// INSERT TITLE

namespace probe {
using namespace kernel;
constexpr uint32_t scratch = 0x12000, buffer = 0x13000, fmt = 0x14000, wide = 0x14800, text = 0x15000;
constexpr uint32_t stack = 0x1F000, tls = 0x18400, record = 0x18800;
std::array<bool, 1024> covered{};

void bytes(uint32_t pos, size_t count) {
    for (size_t i = 0; i < count; ++i) sample(R8(pos + uint32_t(i)));
}
void values(uint64_t value) { sample(uint32_t(value >> 32)); sample(uint32_t(value)); }
void stringAt(uint32_t pos, const char* s) { std::memcpy(HostPtr(pos), s, std::strlen(s) + 1); }
PPCContext context(std::initializer_list<uint64_t> args) {
    PPCContext ctx{};
    for (unsigned i = 0; i < 32; ++i) ctx.r[i] = 0xACED000000000000ull | (uint64_t(i + 1) << 32);
    ctx.r[1] = stack;
    ctx.r[13] = tls;
    ctx.lr = 0x82F40020;
    unsigned reg = 3;
    for (uint64_t value : args) ctx.r[reg++] = value;
    return ctx;
}
void save(PPCContext& ctx) {
    for (auto v : ctx.r) values(v);
    values(ctx.lr);
    for (const auto& cr : ctx.cr) sample(cr.lt | (cr.gt << 1) | (cr.eq << 2) | (cr.so << 3));
}
uint64_t send(unsigned ordinal, std::initializer_list<uint64_t> args) {
    auto before = context(args);
    auto after = before;
    auto fn = titleEntry(ordinal);
    assert(fn && probes[0][ordinal]);
    covered[ordinal] = true;
    fn(after, g_base);
    before.r[3] = after.r[3];
    assert(std::memcmp(&before, &after, sizeof(after)) == 0);
    sample(ordinal);
    values(after.r[3]);
    return after.r[3];
}
void fragment(PPCFunc* fn, std::initializer_list<uint64_t> args) {
    auto ctx = context(args);
    fn(ctx, g_base);
    assert(ctx.r[1] == stack && ctx.lr == 0x82F40020);
    save(ctx);
    bytes(stack - 128, 128);
}

void fields() {
    // Includes non-calendar input, an old date and signed negative ticks.
    for (auto y : {0, 1599, 1601, 1900, 1969, 1970, 2000, 2024, 2100, 2400, 30000})
        for (auto month : {0, 1, 2, 4, 6, 12, 13})
            for (auto day : {0, 1, 28, 29, 30, 31, 32}) {
                W16(scratch, uint16_t(y)); W16(scratch + 2, uint16_t(month)); W16(scratch + 4, uint16_t(day));
                W16(scratch + 6, 23); W16(scratch + 8, 59); W16(scratch + 10, 59); W16(scratch + 12, 999);
                assert(send(0x13F, {scratch, buffer}) == 1); values(R64(buffer));
                assert(send(0x140, {buffer, scratch + 32}) == 0); bytes(scratch + 32, 16);
            }
    uint64_t ticks = 1;
    for (unsigned i = 0; i < 4096; ++i) {
        ticks = ticks * 6364136223846793005ull + 1;
        W64(buffer, ticks);
        assert(!send(0x140, {buffer, scratch})); bytes(scratch, 16);
        if (i < 32) { fragment(__imp__sub_828AEEB8, {buffer, scratch + 32}); bytes(scratch + 32, 16); }
    }
    W64(buffer, 116444736000000000ull);
    assert(!send(0x140, {buffer, scratch}));
    assert(R16(scratch) == 1970 && R16(scratch + 2) == 1 && R16(scratch + 14) == 4);
    assert(send(0x13F, {scratch, buffer + 8}) == 1 && R64(buffer + 8) == R64(buffer));
}

void strings() {
    stringAt(text, "pc/file.sav");
    assert(!send(0x12C, {scratch, text})); bytes(scratch, 8);
    assert(!send(0x12C, {scratch, 0})); bytes(scratch, 8);
    fragment(__imp__sub_828ACFB8, {scratch, scratch + 16, text}); bytes(scratch, 24);
    for (unsigned i = 0; i < 256; ++i) W8(text + i, uint8_t(i));
    for (unsigned n = 0; n <= 260; ++n) {
        std::memset(HostPtr(wide), 0xA5, 550);
        assert(!send(0x133, {wide, 2*n + (n & 1), scratch, text, 256}));
        sample(R32(scratch)); bytes(wide, 2*n + 2);
        W16(wide + 2, 0x042F);
        std::memset(HostPtr(buffer), 0xA5, 280);
        assert(!send(0x143, {buffer, n, scratch, wide, 512}));
        sample(R32(scratch)); bytes(buffer, n + 2);
    }
    W16(scratch + 36, 200); W32(scratch + 40, wide);
    W16(scratch + 66, 100); W32(scratch + 68, buffer);
    fragment(__imp__sub_828AD330, {scratch, scratch + 64}); bytes(scratch + 64, 8); bytes(buffer, 100);
    for (unsigned n = 0; n <= 96; ++n) {
        const auto src = 0x20000u - n;  // next virtual page is uncommitted
        std::memcpy(HostPtr(src), HostPtr(text), n);
        for (unsigned i = 0; i <= n; ++i) {
            if (i < n) W8(src + i, 0xFE);
            assert(send(0x11A, {src, text, n}) == i);
            if (i < n) W8(src + i, uint8_t(i));
        }
    }
    assert(send(0x11A, {0xFFFFFFFEu, text, 4}) == 0);
    assert(send(0x11A, {text, text, 0xFFFFFFFEu}) == 0xFFFFFFFEu);
    stringAt(text, "hello");
    W16(wide, 'W'); W16(wide + 2, 'I'); W16(wide + 4, 0);
    stringAt(fmt, "%d | %s %S %016I64X %.3f %p %u %u");
    W64(stack + 0x50, 0x8A3); W64(stack + 0x58, 0x13245);
    const auto pi = std::bit_cast<uint64_t>(3.125);
    send(0x13B, {buffer, fmt, uint32_t(-32), text, wide, 0xFE123456789ABCDEull, pi, scratch});
    bytes(buffer, 128);
    assert(std::strstr(static_cast<const char*>(HostPtr(buffer)), "FE123456789ABCDE 3.125"));
    stringAt(fmt, "%d | %016I64X | %.3f | %u | %p | %u | %u | %u | %u");
    for (unsigned i = 0; i < 10; ++i) W64(scratch + i*8, 0xACED321000000000ull + i);
    W64(scratch + 16, pi);
    for (uint32_t size : {0u, 1u, 5u, 16u, 32u, 64u, 128u}) {
        std::memset(HostPtr(buffer), 0xA5, 150);
        auto n = send(0x14D, {buffer, size, fmt, scratch}); bytes(buffer, 150);
        if (size <= 32) assert(n == 0xFFFFFFFFull && R8(buffer + size) == 0xA5);
    }
    send(0x14E, {buffer, fmt, scratch}); bytes(buffer, 150);
    fragment(__imp__sub_828ABC70, {buffer, fmt, scratch}); bytes(buffer, 150);
    stringAt(fmt, "%016I64X:%u:%p:%p:%u:%u:%u:%u:%u");
    send(0x14D, {0x1234000000000000ull | buffer, 128, fmt, 0, 4, 5, 6, 7}); bytes(buffer, 150);
    send(0x14E, {0x1234000000000000ull | buffer, fmt, 0, 3, 4, 5, 6, 7}); bytes(buffer, 150);
    assert(!send(0x3, {fmt, 1, 2, 3, 4, 5, 6, 7}));
}

void memory() {
    W32(scratch, 0); W32(scratch + 4, 0x2032);
    assert(!send(0xCC, {scratch, scratch + 4, mem::kMemReserve | mem::kMemCommit, 4}));
    const auto at = R32(scratch); sample(at); sample(R32(scratch + 4));
    assert(!send(0xEE, {at, buffer})); bytes(buffer, 28);
    assert(send(0xC4, {at}) == 4);
    assert(!send(0xE1, {scratch, scratch + 4, 2, scratch + 8, 0})); sample(R32(scratch + 8));
    assert(send(0xE1, {0, 0, 4, 0, 1}) == kInvalidParameter);
    W32(scratch + 4, 0);
    assert(!send(0xDC, {scratch, scratch + 4, mem::kMemRelease}));
    W32(scratch, 0); W32(scratch + 4, 16384);
    fragment(__imp__sub_824C72B8, {scratch, scratch + 4, mem::kMemReserve | mem::kMemCommit, 4});
    sample(R32(scratch)); sample(R32(scratch + 4));
    W32(scratch + 4, 0);
    assert(!send(0xDC, {scratch, scratch + 4, mem::kMemRelease}));
    W32(scratch, 0x100); assert(!send(0xC6, {scratch})); bytes(scratch, 28);
    W32(scratch, 0); assert(send(0xC6, {scratch}) == kBufferTooSmall);
    for (auto n : {1u, 64u, 4095u, 4096u, 65536u}) {
        auto body = uint32_t(send(0x0A, {n, 123}));
        assert(body && send(0xC5, {body}) >= n);
        if (n & 1) fragment(__imp__sub_828B3DB0, {0, body});
        else assert(!send(0x0F, {body}));
        for (auto kind : {0xB9u, 0xBAu}) {
            auto physical = uint32_t(send(kind, {99, n, 4, 0, UINT32_MAX, 0}));
            assert(physical && send(0xC5, {physical}) >= n);
            send(0xBE, {physical});
            assert(!send(0xBD, {99, physical}));
        }
    }
}

void handles() {
    assert(!send(0xD1, {scratch, 0, 1, 0}));
    auto h = R32(scratch);
    assert(!send(0x110, {h, 0, scratch + 4}));
    auto p = R32(scratch + 4);
    fragment(__imp__sub_828B37A0, {p}); sample(R32(p + 4));
    fragment(__imp__sub_828B37D0, {p, 0, 0}); sample(R32(p + 4));
    assert(send(0xB0, {p, 0, 0, 0, zero}) == kTimeout);
    W32(scratch + 8, p);
    assert(send(0xAF, {1, scratch + 8, 0, 0, 0, 0, zero}) == kTimeout);
    assert(!send(0x105, {p})); assert(!send(0xCF, {h}));
    auto t = CurrentRef();
    auto body = mem::AllocSystem(0x400, 64);
    t->id = 0x40; t->kthread = body; W8(body, 6); Bind(t, body);
    auto thread = NewHandle(t);
    assert(!send(0x10B, {t->id, scratch}) && R32(scratch) == body);
    assert(send(0x10B, {0xBAD, scratch}) == kInvalidParameter);
    assert(!send(0x99, {body, 0xFFFFFFF0u}));
    assert(send(0x81, {body}) == 0xFFFFFFF0ull);
    assert(send(0x99, {body, 17}) == 0xFFFFFFF0ull);
    assert(!send(0x97, {body, 8, scratch}) && R32(scratch) == 1 && t->processor == 3);
    assert(!send(0xFC, {thread, scratch}) && !R32(scratch));
    assert(send(0x92, {body}) == 1);
    assert(!send(0xFC, {thread, scratch}));
    assert(!send(0xF5, {thread, scratch}) && R32(scratch) == 1);
    assert(send(0xE3, {thread, 0}) == kInvalidParameter);
    assert(!send(0xCF, {thread}));
    assert(send(0x0D, {scratch, 0, scratch + 4, 0, 0, 0, 0}) == kNoMemory);
    ForgetUnstartedThread(t.get()); mem::FreeSystem(body); t->kthread = 0x7F000040;
    for (auto o : {0x19u, 0x1A2u, 0x28u}) {
        try { send(o, {84, 99}); assert(false); }
        catch (Returned r) { assert(r.code == (o == 0x19 ? 84u : o == 0x28 ? 0u : 99u)); sample(r.code); }
    }
}

void settings() {
    for (auto o : {0x15, 0x5F, 0x7D, 0x6B, 0x6C, 0x5D, 0x1DF, 0xC7, 0x9C, 0x119, 0x1})
        assert(!send(o, {0xABCD123456780000ull}));
    assert(send(0x66, {}) == 1 && send(0x83, {}) == 50000000);
    for (auto item : {0u, 9u, 15u})
        for (auto length : {0u, 1u, 3u, 4u, 8u}) {
            std::memset(HostPtr(buffer), 0xA5, 12);
            assert(!send(0x10, {0x120003u, 0xBA000000u | item, buffer, length, scratch}));
            if (item == 9 && length >= 4) assert(R32(buffer) == app::BootLanguage());
            sample(R16(scratch)); bytes(buffer, 12);
        }
    W32(tls + 256, record); W32(tls + 336, 0);
    for (uint32_t code : {0u, 0x103u, 0x102u, 0xC0000008u, 0xC0000022u, 0xDEADBEEFu}) {
        auto expected = send(0x135, {code});
        fragment(__imp__sub_824C63C0, {code}); assert(R32(record + 352) == expected);
    }
    for (unsigned i = 0; i < 64; ++i) {
        fragment(__imp__sub_824C2300, {buffer + i}); sample(R8(buffer + i));
        fragment(__imp__sub_824C25C0, {});
        fragment(__imp__sub_824C2810, {});
    }
    fragment(__imp__sub_828AD388, {0, 0});
    W64(scratch, uint64_t(-20000ll));
    auto start = std::chrono::steady_clock::now();
    assert(!send(0x5A, {1, 0x100, scratch}));
    assert(std::chrono::steady_clock::now() - start >= std::chrono::milliseconds(2));
    W64(scratch, 1); assert(!send(0x5A, {1, 1, scratch}));
    apcsBeforeDelivery = 2;
    W64(scratch, uint64_t(-500000ll));
    assert(send(0x5A, {1, 1, scratch}) == kUserApc && !apcsBeforeDelivery);
    apcsBeforeDelivery = 1;
    assert(send(0x5A, {1, 1, scratch}) == kUserApc && !apcsBeforeDelivery);
    stringAt(text, "xboxkrnl.exe");
    assert(!send(0x195, {text, scratch}));
    auto module = R32(scratch);
    assert(module && !send(0x199, {text, 0, 0, scratch}) && R32(scratch) == module);
    assert(!send(0x197, {module, 0xCF, scratch}) && R32(scratch) == 0x9F0ABCD0u);
    assert(!send(0x1A1, {module}));
    assert(send(0x196, {module, text, scratch, scratch + 4}) == kInvalidHandle);
    assert(!send(0x12B, {0x111, 0x40006}));
    assert(!send(0x194, {10}));
    mem::FreeSystem(module);  // release fixture's single process-lifetime library descriptor
}

void systemCases() {
    fields(); strings(); memory(); handles(); settings();
    unsigned checked = 0;
    for (unsigned i = 0; i < covered.size(); ++i) if (titleEntry(i)) {
        if (!covered[i]) { std::fprintf(stderr, "untested ordinal %X\n", i); std::abort(); }
        ++checked;
    }
    assert(checked == 82);
#ifdef GAMMA_TEST_PC_DELAY
    // The old interval conversion overflows before it can poll a second
    // time. Exercise the corrected edge in the PC candidate only.
    apcsBeforeDelivery = 2;
    auto c = context({UINT32_MAX, 1});
    __imp__sub_828AD388(c, g_base);
    assert(c.r[3] == kUserApc && !apcsBeforeDelivery);
    apcsBeforeDelivery = 2;
    W64(scratch, INT64_MAX);
    c = context({0, 1, scratch});
    titleEntry(0x5A)(c, g_base);
    assert(c.r[3] == kUserApc && !apcsBeforeDelivery);
#endif
}
}  // namespace probe
