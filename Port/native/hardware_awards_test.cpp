// Standalone test, launched twice by award_store.py in a temporary directory.
#include "pc_award_store.cpp"
#include "pc_host_addresses.cpp"
#include <cassert>
#include <fstream>

namespace fs = std::filesystem;
namespace logx { void Write(Level, const char*, ...) {} }
namespace kernel {
uint8_t* g_base = nullptr;
std::string location;
const std::string& DataDir() { return location; }
ExportFn registered[1024]{};
void RegisterExport(Library library, uint32_t ordinal, ExportFn fn) {
    assert(library == Library::Xam && ordinal < 1024 && !registered[ordinal]);
    registered[ordinal] = fn;
}
Thread* Current() { static Thread thread; return &thread; }
ObjectRef ready = std::make_shared<Object>(ObjType::Event);
ObjectRef FromHandle(uint32_t handle) { return handle == 42 ? ready : nullptr; }
int32_t SetEvent(Object& event) { return event.signal++; }
void QueueApc(Thread& thread, uint32_t fn, uint32_t rc, uint32_t length, uint32_t context) {
    thread.apcs.push_back({fn, rc, length, context});
}
void ReportMessage(uint32_t, uint32_t) { assert(false); }
}
namespace xam {
bool MusicMessage(uint32_t, uint32_t, uint32_t&) { return false; }
bool StatsMessage(uint32_t, uint32_t, uint32_t&) { return false; }
}
#include "award_dispatch.inc"
#include "award_wrapper.inc"

std::string utf8(const fs::path& path) {
    auto encoded = path.u8string();
    return {reinterpret_cast<const char*>(encoded.data()), encoded.size()};
}
std::string load(const fs::path& file) {
    std::ifstream in(file, std::ios::binary);
    return {std::istreambuf_iterator<char>(in), {}};
}

int main(int argc, char** argv) {
    using namespace kernel;
    constexpr uint32_t spa = 0x8340E180, bytes = 547622, args = 0x10000, list = 0x11000, ov = 0x12000;
    assert(argc == 2 && mem::Init());
    uint32_t region = args, span = 0x10000;
    assert(!mem::AllocateVirtual(region, span, mem::kMemReserve | mem::kMemCommit, PAGE_READWRITE));
    mem::ReserveImage(0x82000000, 0x14A0000);
    kernel::g_base = mem::Base();
    Current()->kthread = 0x14000;
    gamma_data::active.title_id = 0x534507F1;
    gamma_data::active.base = 0x82000000;
    gamma_data::active.length = 0x14A0000;
    gamma_data::active.resources.push_back({"534507F1", spa, bytes});
    const auto blob = load("catalogue.xdbf");
    assert(blob.size() == bytes);
    const auto restore = [&] { std::memcpy(HostPtr(spa), blob.data(), bytes); };
    const auto root1 = fs::absolute(fs::path(L"Игрок-1 \U0001F7E2"));
    const auto root2 = fs::absolute(fs::path(L"Игрок-2 \U0001F7E3"));
    const auto first = root1/L"achievements.bin", second = root2/L"achievements.bin";
    fs::create_directories(root1);
    fs::create_directories(root2);
    location = utf8(root1);
    restore();
    for (const auto offset : {0, 8, 12, 16, 20, 34, 38, 24+18*66+10}) {
        W32(spa + offset, 0xFFFFFFFFu);
        assert(xam::Achievements().empty() && xam::AchievementImage(1).empty());
        restore();
    }
    const auto data = spa + 24 + R32(spa+8)*18 + R32(spa+16)*8;
    for (const auto offset : {44u+12, 41656u+16}) {
        W16(data + offset, 0xFFFF);
        assert(xam::Achievements().empty());
        restore();
    }
    auto& resource = gamma_data::active.resources.front();
    --resource.size;
    assert(xam::Achievements().empty());
    ++resource.size;
    auto en = xam::GammaLocalizedAwards(0), ru = xam::GammaLocalizedAwards(1);
    auto es = xam::GammaLocalizedAwards(2), pt = xam::GammaLocalizedAwards(3), fr = xam::GammaLocalizedAwards(4);
    assert(en.size() == 50 && ru.size() == 50 && es.size() == 50 && pt.size() == 50 && fr.size() == 50);
    assert(en[0].name == "Surprise!" && es[0].name == "¡Sorpresa!" && fr[1].name == "Où est mon Gros Boum?");
    unsigned score = 0;
    for (size_t i = 0; i < en.size(); ++i) {
        score += en[i].gamerscore;
        assert(ru[i].name == en[i].name && pt[i].description == en[i].description);
        assert(en[i].id == es[i].id && en[i].id == fr[i].id && en[i].image == fr[i].image);
        assert(!es[i].description.empty() && !fr[i].locked_description.empty());
        assert(!xam::AchievementImage(en[i].image).empty());
    }
    assert(score == 1000);
    auto titleWrite = [&](uint32_t award, uint32_t overlapped = 0) {
        PPCFunc* imports[36]{};
        imports[35] = registered[503];
        PPCContext ctx{};
        ctx.imports = imports;
        ctx.r[1] = 0x1F000;
        ctx.r[13] = 0x15000;
        W32(0x15100, Current()->kthread);
        W32(list, 0); W32(list+4, award);
        ctx.r[3] = 1; ctx.r[4] = list; ctx.r[5] = overlapped;
        __imp__sub_824C4C50(ctx, kernel::g_base);
        assert(ctx.r[1] == 0x1F000);
        return uint32_t(ctx.r[3]);
    };
    auto send = [&](unsigned ordinal, std::initializer_list<uint32_t> ids, uint32_t complete = 0,
                    uint32_t user = 0, uint32_t length = 8) {
        W32(args, uint32_t(ids.size())); W32(args+4, list);
        unsigned i = 0;
        for (auto id : ids) {
            W32(list+8*i, user); W32(list+8*i+4, id); ++i;
        }
        PPCContext ctx{};
        ctx.r[3] = 0xFB; ctx.r[4] = 0xB0008;
        if (ordinal == 500 || ordinal == 502) ctx.r[5] = args;
        else { ctx.r[5] = complete; ctx.r[6] = args; ctx.r[7] = length; }
        assert(registered[ordinal]);
        registered[ordinal](ctx, kernel::g_base);
        return ctx.r[3];
    };
    if (std::string(argv[1]) == "write") {
        assert(!fs::exists(first) && !en[0].unlocked && xam::TakeUnlocked().empty());
        assert(!send(500, {2,2}));
        assert(xam::TakeUnlocked() == std::vector<uint16_t>{2});
        auto prior = load(first);
        assert(prior.size() == 16);
        HANDLE lock = CreateFileW(first.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
        assert(lock != INVALID_HANDLE_VALUE);
        assert(!send(502, {2}) && xam::TakeUnlocked().empty());
        assert(int32_t(send(503,{3})) < 0 && R32(Current()->kthread+0x160) != 0);
        assert(titleWrite(3) == 1627);
        assert(!xam::Achievements()[1].unlocked && xam::TakeUnlocked().empty());
        assert(send(508, {3}, ov) == 997 && R32(ov) && R32(ov+24) == R32(ov));
        assert(load(first) == prior && xam::TakeUnlocked().empty());
        ::CloseHandle(lock);
        assert(!titleWrite(3) && R32(Current()->kthread+0x160) == 0);
        assert(titleWrite(3, ov) == 997 && R32(ov) == 0);
        W32(ov+12,42); W32(ov+16,77); W32(ov+20,99);
        assert(send(508,{4},ov)==997 && R32(ov)==0 && ready->signal==1 && Current()->apcs.size()==1);
        assert(!send(502, {5}) && !send(500, {2,3,4,5}));
        assert((xam::TakeUnlocked() == std::vector<uint16_t>{3,4,5}));
        assert(xam::TakeUnlocked().empty() && load(first).size() == 64);
        assert(send(500,{6,0xFFFF}) == 1168 && !xam::Achievements()[4].unlocked);
        assert(send(500,{6},0,1) == 1317 && !xam::Achievements()[4].unlocked);
        assert(send(508,{6},0,0,4) == 0x80070057u);
        assert(send(503,{6},0xFFFFFFFC) == 0x80070057u);
        uint32_t rc = 0;
        W32(args, 0xFFFFFFFF);
        assert(xam::AchievementsMessage(0xB0008,args,rc) && rc == 87);
        W32(args,2); W32(args+4,0xFFFFFFF8);
        assert(xam::AchievementsMessage(0xB0008,args,rc) && rc == 87);
        assert(xam::TakeUnlocked().empty());
        std::puts("PASS: XDBF bounds, 50 awards / 1000 points, EN/ES/FR, four XMsg routes, title wrapper 1627/0/997");
    } else {
        assert(en[0].unlocked && en[3].unlocked && !en[4].unlocked && es[0].unlocked == en[0].unlocked);
        assert(!send(503, {2,3,4,5}) && xam::TakeUnlocked().empty());
        auto original = load(first);
        location = utf8(root2);
        xam::UseAchievementsFile("");
        assert(!xam::Achievements()[0].unlocked && !send(500,{6}));
        assert(load(second).size() == 16 && !xam::Achievements()[0].unlocked && xam::Achievements()[4].unlocked);
        xam::UseAchievementsFile(utf8(first));
        assert(xam::TakeUnlocked().empty() && xam::Achievements()[0].unlocked && !xam::Achievements()[4].unlocked);
        xam::UseAchievementsFile("");
        assert(xam::Achievements()[4].unlocked);
        xam::ResetAchievements();
        assert(!xam::Achievements()[4].unlocked && load(second).empty());
        for (auto bad : {original.substr(0, 15), original.substr(0,16)+original.substr(0,16),
                         std::string(16, 0), std::string(16*51, 'x')}) {
            { std::ofstream out(second,std::ios::binary); out.write(bad.data(),bad.size()); }
            xam::UseAchievementsFile("");
            assert(send(500,{6}) == ERROR_INVALID_DATA && xam::TakeUnlocked().empty());
            assert(load(second)==bad);
        }
        assert(load(first) == original);
        std::puts("PASS: fresh process, Unicode paths, independent profiles, reset and damaged-file preservation");
    }
}
