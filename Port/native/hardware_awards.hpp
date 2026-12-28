// Embedded by award_store.py inside xam's private namespace.
static_assert(sizeof(Unlock) == 16 && offsetof(Unlock, time) == 8);
namespace fs = std::filesystem;
using Text = std::map<uint16_t, std::string>;
using Catalogue = std::vector<Achievement>;
using Times = std::vector<uint64_t>;
Catalogue g_spanish, g_french;
std::map<uint32_t, size_t> g_lookups;
fs::path g_profile;
std::atomic<bool> toastReady{false};

bool AwardSpan(uint32_t va, uint32_t bytes, bool write = false) {
    uint64_t end = uint64_t(va) + bytes;
    if (!kernel::g_base || !va || !bytes || end > 0x100000000ull) return false;
    for (uint64_t p = va & ~(mem::kPage - 1); p < end; p += mem::kPage)
        if (!mem::IsCommitted(uint32_t(p))) return false;
    if (write) mem::Unwatch(va, bytes);
    auto address = reinterpret_cast<uintptr_t>(HostPtr(va));
    const auto limit = address + bytes;
    while (address < limit) {
        MEMORY_BASIC_INFORMATION block{};
        if (!VirtualQuery(reinterpret_cast<void*>(address), &block, sizeof(block)) ||
            block.State != MEM_COMMIT || (block.Protect & PAGE_GUARD)) return false;
        const DWORD writable = PAGE_READWRITE | PAGE_WRITECOPY | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY;
        if (!(block.Protect & (write ? writable : writable | PAGE_READONLY | PAGE_EXECUTE_READ))) return false;
        address = reinterpret_cast<uintptr_t>(block.BaseAddress) + block.RegionSize;
    }
    return true;
}

bool TableHeader(const uint8_t* src, uint32_t length, uint32_t tag) {
    // Both XACH and XSTR lengths in this title exclude the four-byte magic.
    return length >= kListHeader && Be32(src) == tag && Be32(src+4) == 1 && Be32(src+8) == length - 4;
}

bool ReadStrings(const uint8_t* src, uint32_t length, Text& strings) {
    if (!TableHeader(src, length, 0x58535452)) return false;
    uint32_t pos = kListHeader;
    const auto count = Be16(src + 12);
    for (unsigned i = 0; i < count; ++i) {
        if (length - pos < 4) return false;
        auto id = Be16(src+pos), n = Be16(src+pos+2);
        pos += 4;
        if (n > length - pos) return false;
        auto p = reinterpret_cast<const char*>(src + pos);
        if (n && (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, p, n, nullptr, 0) ||
                  std::memchr(p, 0, n))) return false;
        if (!strings.emplace(id, std::string(p, n)).second) return false;
        pos += n;
    }
    return pos == length;
}

bool ReadSpa(const uint8_t* src, uint32_t size) {
    if (size < kXdbfHeader || Be32(src) != 0x58444246 || Be32(src+4) != 0x10000) return false;
    const uint32_t entries = Be32(src+8), used = Be32(src+12), free = Be32(src+16);
    const uint64_t data = kXdbfHeader + uint64_t(entries) * kXdbfEntry + uint64_t(free) * kXdbfFree;
    if (used > entries || Be32(src+20) > free || data > size) return false;
    const uint8_t* list = nullptr;
    uint32_t count = 0;
    std::array<Text, 3> languages;
    decltype(g_images) pictures;
    for (uint32_t i = 0; i < used; ++i) {
        const auto* entry = src + kXdbfHeader + i*kXdbfEntry;
        const auto ns = Be16(entry);
        const auto id = Be64(entry+2);
        const auto offset = data + Be32(entry+10);
        const auto length = Be32(entry+14);
        if (offset > size || length > size-offset) return false;
        auto p = src + offset;
        if (ns == kNamespaceMetadata && id == kAchievementList) {
            if (list || !TableHeader(p, length, kAchievementList)) return false;
            count = Be16(p+12);
            if (!count || kListHeader + count*kAchievementBytes != length) return false;
            list = p + kListHeader;
        } else if (ns == kNamespaceStrings && (id == kEnglish || id == 5 || id == 4)) {
            auto& text = languages[id == kEnglish ? 0 : id == 5 ? 1 : 2];
            if (!text.empty() || !ReadStrings(p, length, text)) return false;
        } else if (ns == kNamespaceImage) {
            if (id > UINT32_MAX || !length || !pictures.try_emplace(uint32_t(id), p, p+length).second)
                return false;
        }
    }
    if (!list || languages[0].empty()) return false;
    std::array<Catalogue, 3> catalogues;
    decltype(g_lookups) lookups;
    for (uint32_t i = 0; i < count; ++i) {
        const auto* e = list + i*kAchievementBytes;
        const auto id = Be16(e);
        if (!lookups.emplace(id, i).second) return false;
        const auto name = Be16(e+2), desc = Be16(e+4), locked = Be16(e+6);
        if (!languages[0].contains(name) || !languages[0].contains(desc) || !languages[0].contains(locked))
            return false;
        for (size_t j = 0; j < languages.size(); ++j) {
            auto value = [&](uint16_t key) -> const std::string& {
                const auto it = languages[j].find(key);
                return it == languages[j].end() ? languages[0].at(key) : it->second;
            };
            Achievement a;
            a.id = id;
            a.image = Be32(e+8);
            a.gamerscore = Be16(e+12);
            a.name = value(name);
            a.description = value(desc);
            a.locked_description = value(locked);
            catalogues[j].push_back(std::move(a));
        }
    }
    g_list.swap(catalogues[0]);
    g_spanish.swap(catalogues[1]);
    g_french.swap(catalogues[2]);
    g_lookups.swap(lookups);
    g_images.swap(pictures);
    LOGR("PC achievements: %zu records, %zu pictures", g_list.size(), g_images.size());
    return true;
}

bool LoadSpa() {
    if (!g_list.empty()) return true;
    const auto& image = gamma_data::active;
    char name[9];
    std::snprintf(name, sizeof(name), "%08X", image.title_id);
    for (const auto& r : image.resources) {
        if (r.name != name) continue;
        if (r.va < image.base || uint64_t(r.va) + r.size > uint64_t(image.base) + image.length ||
            !AwardSpan(r.va, r.size)) return false;
        return ReadSpa(kernel::g_base + r.va, r.size);
    }
    return false;
}

// MountDefaults supplies hdd or hdd-profile-N via path::string() using
// the Windows code page. Explicit overrides may also be UTF-8.
fs::path WidePath(const std::string& value, bool nativeDirectory) {
    if (value.empty() || value.find('\0') != std::string::npos) return {};
    if (nativeDirectory) {
        const fs::path native(value);
        std::error_code ec;
        if (fs::is_directory(native, ec)) return native;
    }
    const int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, value.c_str(), -1, nullptr, 0);
    if (!n) return fs::path(value);
    std::wstring name(n, L'\0');
    if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, value.c_str(), -1, name.data(), n)) return {};
    name.pop_back();
    return fs::path(name);
}

fs::path ProfilePath() {
    if (!g_override.empty()) return WidePath(g_override, false);
    auto root = WidePath(DataDir(), true);
    return root.empty() ? fs::path{} : root / L"achievements.bin";
}

struct AwardFile {
    HANDLE handle;
    bool close() {
        auto h = std::exchange(handle, INVALID_HANDLE_VALUE);
        return h == INVALID_HANDLE_VALUE || ::CloseHandle(h);
    }
    ~AwardFile() { close(); }
};

uint32_t ReadUnlocks(const fs::path& file, Times& times, bool& exists) {
    times.assign(g_list.size(), 0);
    exists = false;
    if (file.empty() || file.filename().empty()) return kErrorPathNotFound;
    const auto parent = file.has_parent_path() ? file.parent_path() : fs::path(L".");
    const DWORD dir = GetFileAttributesW(parent.c_str());
    if (dir == INVALID_FILE_ATTRIBUTES) return GetLastError();
    if (!(dir & FILE_ATTRIBUTE_DIRECTORY) || (dir & FILE_ATTRIBUTE_REPARSE_POINT)) return ERROR_ACCESS_DENIED;
    AwardFile in{CreateFileW(file.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                             FILE_FLAG_OPEN_REPARSE_POINT, nullptr)};
    if (in.handle == INVALID_HANDLE_VALUE) {
        const DWORD error = GetLastError();
        return error == ERROR_FILE_NOT_FOUND ? kErrorSuccess : error;
    }
    BY_HANDLE_FILE_INFORMATION info{};
    if (!GetFileInformationByHandle(in.handle, &info)) return GetLastError();
    if ((info.dwFileAttributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_REPARSE_POINT)) ||
        info.nNumberOfLinks != 1) return ERROR_ACCESS_DENIED;
    if (info.nFileSizeHigh || info.nFileSizeLow % sizeof(Unlock) ||
        info.nFileSizeLow > times.size()*sizeof(Unlock)) return ERROR_INVALID_DATA;
    exists = true;
    std::vector<Unlock> records(info.nFileSizeLow/sizeof(Unlock));
    DWORD read = 0;
    if (!records.empty() && (!ReadFile(in.handle, records.data(), info.nFileSizeLow, &read, nullptr) ||
                             read != info.nFileSizeLow)) return ERROR_READ_FAULT;
    for (const auto& record : records) {
        auto entry = g_lookups.find(record.id);
        if (entry == g_lookups.end() || record.unused || !record.time ||
            record.time > 253402300799ull || times[entry->second]) return ERROR_INVALID_DATA;
        times[entry->second] = record.time;
    }
    return kErrorSuccess;
}

uint32_t SaveUnlocks(const fs::path& file, const Times& times, bool exists) {
    std::vector<Unlock> records;
    for (size_t i = 0; i < times.size(); ++i)
        if (times[i]) records.push_back({g_list[i].id, 0, times[i]});
    const auto bytes = DWORD(records.size()*sizeof(Unlock));
    static unsigned serial = 0; // protected by g_lock
    auto tmp = file;
    tmp += L".new-" + std::to_wstring(GetCurrentProcessId()) + L"-" +
           std::to_wstring(GetTickCount64()) + L"-" + std::to_wstring(++serial);
    AwardFile out{CreateFileW(tmp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW,
                              FILE_ATTRIBUTE_NORMAL | FILE_FLAG_OPEN_REPARSE_POINT, nullptr)};
    if (out.handle == INVALID_HANDLE_VALUE) return GetLastError();
    DWORD wrote = 0;
    const bool ready = (!bytes || (WriteFile(out.handle, records.data(), bytes, &wrote, nullptr) && wrote == bytes))
                       && FlushFileBuffers(out.handle);
    const bool closed = out.close();
    DWORD error = ERROR_WRITE_FAULT;
    if (ready && closed) {
        const DWORD flags = MOVEFILE_WRITE_THROUGH | (exists ? MOVEFILE_REPLACE_EXISTING : 0);
        if (MoveFileExW(tmp.c_str(), file.c_str(), flags)) return kErrorSuccess;
        error = GetLastError();
    }
    DeleteFileW(tmp.c_str()); // only a temporary file we created ourselves
    return error;
}

void Publish(const Times& times) {
    for (size_t i = 0; i < times.size(); ++i) g_list[i].unlocked = times[i];
    g_loaded = true;
}

uint32_t LoadProfile() {
    if (!LoadSpa()) return ERROR_INVALID_DATA;
    auto file = ProfilePath();
    if (file != g_profile) {
        g_profile.swap(file);
        g_loaded = false;
        g_new.clear();toastReady.store(false,std::memory_order_release);
        for (auto& a : g_list) a.unlocked = 0;
    }
    if (g_loaded) return kErrorSuccess;
    Times times;
    bool exists;
    const auto error = ReadUnlocks(g_profile, times, exists);
    if (!error) Publish(times);
    return error;
}

uint32_t CommitAwards(uint32_t args, bool reset) {
    if (auto rc = LoadProfile()) return rc;
    // Refresh before committing. A damaged or unreadable old file must
    // survive intact, even if the UI had already loaded a valid copy.
    Times times;
    bool exists;
    if (auto rc = ReadUnlocks(g_profile, times, exists)) return rc;
    auto notifications = g_new;
    const size_t before = notifications.size();
    if (reset) {
        std::fill(times.begin(), times.end(), 0);
        notifications.clear();
    } else {
        if ((args & 3) || !AwardSpan(args, 8)) return kErrorInvalidParameter;
        const uint32_t count = R32(args), entries = R32(args+4);
        if (!count || count > 1024 || (entries & 3) || !AwardSpan(entries, count*kWrittenBytes))
            return kErrorInvalidParameter;
        const auto now = std::chrono::system_clock::now().time_since_epoch();
        auto seconds = std::chrono::duration_cast<std::chrono::seconds>(now).count();
        if (seconds <= 0) return kErrorFunctionFailed;
        for (uint32_t i = 0; i < count; ++i) {
            const auto entry = entries + i*kWrittenBytes;
            if (R32(entry) != 0) return kErrorNoSuchUser;
            const auto it = g_lookups.find(R32(entry+4));
            if (it == g_lookups.end()) return kErrorNotFound;
            if (!times[it->second]) {
                times[it->second] = uint64_t(seconds);
                notifications.push_back(g_list[it->second].id);
            }
        }
    }
    if (reset || notifications.size() != before) {
        if (auto rc = SaveUnlocks(g_profile, times, exists)) return rc;
    }
    Publish(times);
    g_new.swap(notifications);
    toastReady.store(!g_new.empty(),std::memory_order_release);
    for (size_t i = before; i < g_new.size(); ++i) LOGR("PC achievement unlocked: %u", unsigned(g_new[i]));
    return kErrorSuccess;
}
}  // namespace

bool AchievementsMessage(uint32_t message, uint32_t args, uint32_t& result) {
    if (message != kMsgWriteAchievements) return false;
    std::lock_guard lock(g_lock);
    try { result = CommitAwards(args, false); }
    catch (...) { result = kErrorFunctionFailed; }
    if (result) LOGE("PC achievements: write failed (%u)", result);
    return true;
}

std::vector<Achievement> GammaLocalizedAwards(int lang) {
    std::lock_guard lock(g_lock);
    try {
        auto rc = LoadProfile();
        if (rc) LOG_FIRST(1, "PC achievements: read failed (%u)", rc);
        if (lang != 2 && lang != 4) return g_list;
        auto copy = lang == 2 ? g_spanish : g_french;
        for (size_t i = 0; i < copy.size(); ++i) copy[i].unlocked = g_list[i].unlocked;
        return copy;
    } catch (...) { return {}; }
}

std::vector<Achievement> Achievements() { return GammaLocalizedAwards(0); }

std::vector<uint8_t> AchievementImage(uint32_t image) {
    std::lock_guard lock(g_lock);
    if (!LoadSpa()) return {};
    auto it = g_images.find(image);
    return it != g_images.end() ? it->second : std::vector<uint8_t>();
}

std::vector<uint16_t> TakeUnlocked() {
    // The render thread can always pick up a committed event next frame.
    // It must never stall behind profile validation, disk I/O or an fsync.
    if(!toastReady.load(std::memory_order_acquire))return {};
    std::unique_lock lock(g_lock,std::try_to_lock);
    if(!lock)return {};
    toastReady.store(false,std::memory_order_release);
    return std::exchange(g_new, {});
}

void ResetAchievements() {
    std::lock_guard lock(g_lock);
    try {
        if (auto rc = CommitAwards(0, true)) LOGE("PC achievements: reset failed (%u)", rc);
    } catch (...) { LOGE("PC achievements: reset failed"); }
}

void UseAchievementsFile(const std::string& path) {
    std::lock_guard lock(g_lock);
    g_override = path;
    g_loaded = false;
    g_new.clear();toastReady.store(false,std::memory_order_release);
    for (auto& item : g_list) item.unlocked = 0;
}
}  // namespace xam

namespace kernel {
bool CheckAwardIO(uint32_t overlapped, uint32_t bytes) {
    return (!bytes || bytes >= 8) &&
           (!overlapped || (!(overlapped & 3) && xam::AwardSpan(overlapped, 28, true)));
}
uint32_t FinishAwardIO(uint32_t overlapped, uint32_t result) {
    if (overlapped) return xam::Complete(overlapped, result);
    // sub_824C63F8 reads the current KTHREAD's last-error slot at 0x160.
    if (auto* t = Current(); t && t->kthread && t->kthread <= 0xFFFFFE9Cu &&
        xam::AwardSpan(t->kthread + 0x160, 4, true)) W32(t->kthread + 0x160, result);
    return result ? uint32_t(HRESULT_FROM_WIN32(result)) : 0u;
}
}  // namespace kernel
