// Standalone "python -B hardware_tiles.py" proof. This translation unit is
// never linked into the game. The test process uses its own temporary cwd.
#include "hardware_tiles.cpp"
#include "pc_host_addresses.cpp"
#include "pc_award_store.cpp"
#include <cassert>
#include <cstdio>
#include <fstream>

namespace logx { void Write(Level, const char*, ...) {} }
namespace kernel {
uint8_t* g_base = nullptr;
ExportFn registered[2][1024]{};
void RegisterExport(Library lib, uint32_t ordinal, ExportFn fn) {
    assert(ordinal < 1024 && !registered[unsigned(lib)][ordinal]);
    registered[unsigned(lib)][ordinal] = fn;
}
const std::string& DataDir() { static std::string dir = "."; return dir; }
ObjectRef ready = std::make_shared<Object>(ObjType::Event);
ObjectRef FromHandle(uint32_t handle) { return handle == 42 ? ready : nullptr; }
int32_t SetEvent(Object& event) { return event.signal++; }
Thread* Current() { static Thread thread; return &thread; }
void QueueApc(Thread& thread, uint32_t fn, uint32_t rc, uint32_t count, uint32_t context) {
    thread.apcs.push_back({fn, rc, count, context});
}
}
namespace xam {
using namespace kernel;
#include "complete.inc"
}

int main(int argc, char** argv) {
    using namespace kernel;
    constexpr uint32_t base = 0x10000, dest = 0x12000, ov = 0x10800, key = 0x10400;
    constexpr uint32_t spa = 0x8340E180, title = 0x534507F1, bytes = 547622;
    assert(argc == 2 && mem::Init());
    uint32_t first = base, region = 0x10000;
    assert(!mem::AllocateVirtual(first, region, mem::kMemReserve | mem::kMemCommit, PAGE_READWRITE));
    mem::ReserveImage(0x82000000, 0x14A0000);
    kernel::g_base = mem::Base();
    gamma_data::active.title_id = title;
    gamma_data::active.base = 0x82000000;
    gamma_data::active.length = 0x14A0000;
    gamma_data::active.resources.push_back({"534507F1", spa, bytes});
    std::ifstream input(argv[1], std::ios::binary);
    assert(input.read(reinterpret_cast<char*>(HostPtr(spa)), bytes));
    auto call = [](unsigned ordinal, std::initializer_list<uint64_t> args, Library lib = Library::Xam) {
        PPCContext ctx{};
        unsigned index = 3;
        for (auto v : args) ctx.r[index++] = v;
        auto fn = registered[unsigned(lib)][ordinal];
        assert(fn);
        fn(ctx, kernel::g_base);
        return ctx.r[3];
    };
    W8(key, 4); W32(key + 8, 50); W32(key + 12, key + 32);
    const char* text = "534507f10002000200010002";
    for (unsigned i = 0; i <= 24; ++i) W16(key + 32 + 2 * i, text[i]);
    assert(call(778, {key, base, base+4, base+8}) == 0);
    assert(R32(base) == title && R32(base+4) == 0x20002 && R32(base+8) == 0x10002);
    W32(base, 0x1234);
    assert(call(778, {key, base, 0, 0xFFFF'FFFC}) == 87 && R32(base) == 0x1234);
    W16(key + 32, 'g');
    assert(call(778, {key, base, 0, 0}) == 87 && R32(base) == 0x1234);
    W16(key + 32, '5'); W32(key + 8, 46);
    assert(call(778, {key, base, 0, 0}) == 87 && R32(base) == 0x1234);
    W32(key + 8, 48);
    assert(call(778, {key, 0, base+4, base+8}) == 0);
    assert(!call(757, {9, title, R32(base+4), 254, dest, 256, 64, 0}));
    assert(R32(dest + 32*256 + 32*4) == 0xFF493A1D);
    assert(!call(757, {9, title, R32(base+8), 254, dest, 128, 32, 0}));
    assert(R32(dest + 16*128 + 16*4) == 0xFF3C2F19);
    std::ifstream ref("reference.bin", std::ios::binary);
    uint32_t spec[3]{}, images = 0, pixels = 0;
    constexpr uint32_t pitch = 320;
    while (ref.read(reinterpret_cast<char*>(spec), sizeof(spec))) {
        const auto [kind, id, side] = spec;
        assert(side == 64 || side == 32);
        std::vector<uint8_t> rgba(side*side*4);
        assert(ref.read(reinterpret_cast<char*>(rgba.data()), rgba.size()));
        std::memset(HostPtr(dest), 0xDD, pitch * 65);
        assert(!call(757, {kind, kind == 9 ? title : 0u, id, kind == 9 ? 254u : 0u, dest, pitch, 64, 0}));
        for (uint32_t y = 0; y < 65; ++y) {
            for (uint32_t x = 0; x < pitch/4; ++x) {
                uint32_t expected = 0xDDDDDDDD;
                if (y < side && x < side) {
                    auto* p = rgba.data() + (y * side + x) * 4;
                    expected = uint32_t(p[3])<<24 | uint32_t(p[0])<<16 | uint32_t(p[1])<<8 | p[2];
                    ++pixels;
                }
                assert(R32(dest + y*pitch + x*4) == expected);
            }
        }
        ++images;
    }
    assert(images == 57);
    W32(ov+12, 42); W32(ov+16, 0x1234); W32(ov+20, 0x5678);
    assert(call(757, {0, 0, 1, 0, dest, 0, 64, ov}) == 997);
    assert(R32(ov) == 0 && R32(ov+24) == 0 && ready->signal == 1 && Current()->apcs.size() == 1);
    assert(R32(dest + 32*256 + 32*4) == 0xFF637F34);
    assert(call(757, {0, 0, 0xFFFF, 0, dest, 0, 64, ov}) == 997);
    assert(R32(ov) == 1168 && R32(ov+24) == 1168 && Current()->apcs.size() == 2);
    W32(dest, 0xCAFEBABE);
    assert(call(757, {0, 0, 1, 0, dest, 252, 64, 0}) == 122);
    assert(call(757, {2, 0, 0, 0, dest, 256, 32, 0}) == 122);
    assert(call(757, {3, 0, 0, 0, 0xFFFF'FF00, 128, 32, 0}) == 87);
    assert(call(757, {3, 0, 0, 0, 0x1FF00, 128, 32, 0}) == 87);
    assert(call(757, {3, 0, 0, 0, dest, 128, 32, 0xFFFF'FFFC}) == 87);
    assert(call(757, {0, 0, 0x100000001ull, 0, dest, 256, 64, 0}) == 87);
    uint32_t protect = dest+4096, size = 4096;
    DWORD previous = 0;
    assert(VirtualProtect(HostPtr(protect), size, PAGE_READONLY, &previous));
    assert(call(757, {2, 0, 0, 0, dest, 256, 64, 0}) == 87 && R32(dest) == 0xCAFEBABE);
    assert(VirtualProtect(HostPtr(protect), size, previous, &previous));
    assert(call(456, {0}, Library::Kernel) == kNotSupported);
    assert(call(472, {dest}, Library::Kernel) == kNotSupported);
    assert(call(509, {dest, 0}, Library::Kernel) == 0x80004001u && R32(dest) == 0xCAFEBABE);
    std::printf("PASS: %u SPA pictures + 2 Gamma icons, %u exact ARGB pixels, padding, key, async, "
                "memory guard checks, three unsupported driver calls.\n", images-2, pixels);
}
