// GAMMA Beta 2. Shared by the game: asset overlay and the UI loader.
// The caller supplies the launcher's Play root, never a path from a mod.
#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <algorithm>
#include <filesystem>
#include <string>
#include <string_view>
#include <unordered_set>
#include <vector>

namespace gamma_mods {
namespace fs = std::filesystem;
inline bool reserved(std::wstring_view component) {
  auto stem = component.substr(0, component.find(L'.'));
  while (!stem.empty() && stem.back() == L' ') stem.remove_suffix(1);
  auto eq = [](std::wstring_view a, std::wstring_view b) {
    return a.size() == b.size() && CompareStringOrdinal(a.data(), int(a.size()), b.data(),
                                                        int(b.size()), TRUE) == CSTR_EQUAL;
  };
  if (eq(stem,L"CON") || eq(stem,L"NUL") || eq(stem,L"AUX") || eq(stem,L"PRN") ||
      eq(stem,L"CONIN$") || eq(stem,L"CONOUT$")) return true;
  if (stem.size() != 4) return false;
  const auto prefix = stem.substr(0,3);
  return (eq(prefix,L"COM") || eq(prefix,L"LPT")) &&
         std::wstring_view(L"0123456789\u00B9\u00B2\u00B3").find(stem[3]) != std::wstring_view::npos;
}
inline bool valid_id(std::string_view id) {
  if (id.empty() || id.size() > 48) return false;
  for (char c : id)
    if (!(('a' <= c && c <= 'z') || ('A' <= c && c <= 'Z') ||
          ('0' <= c && c <= '9') || c == '-' || c == '_')) return false;
  return !reserved(std::wstring(id.begin(), id.end()));
}

// Pin every component from Mods down, in order. Never follow the final
// component. The handle lifetime prevents rename/delete between indexing and
// the game's ordinary lazy host opens. Reject hardlinked and non-disk files.
class Pin {
 public:
  Pin(const fs::path& path, bool directory) {
    h_ = CreateFileW(path.c_str(), directory ? FILE_READ_ATTRIBUTES : GENERIC_READ,
                     FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                     FILE_FLAG_OPEN_REPARSE_POINT | FILE_FLAG_BACKUP_SEMANTICS, nullptr);
    if (!*this) return;
    BY_HANDLE_FILE_INFORMATION info{};
    if (GetFileType(h_) != FILE_TYPE_DISK || !GetFileInformationByHandle(h_, &info) ||
        (info.dwFileAttributes & (FILE_ATTRIBUTE_REPARSE_POINT | FILE_ATTRIBUTE_DEVICE)) ||
        bool(info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != directory ||
        (!directory && info.nNumberOfLinks != 1)) {
      CloseHandle(h_);
      h_ = INVALID_HANDLE_VALUE;
    }
  }
  Pin(const Pin&) = delete;
  Pin& operator=(const Pin&) = delete;
  Pin(Pin&& other) noexcept : h_(other.h_) { other.h_ = INVALID_HANDLE_VALUE; }
  ~Pin() { if (*this) CloseHandle(h_); }
  explicit operator bool() const { return h_ != INVALID_HANDLE_VALUE; }
  HANDLE get() const { return h_; }
 private:
  HANDLE h_;
};

// Lowest priority first. A repeated ID (including different ASCII casing) is
// mounted just once, at its final position. A missing or empty list disables all.
inline std::vector<std::string> enabled(const fs::path& play) {
  const fs::path mods = play / L"Mods";
  Pin root(mods, true);
  if (!root) return {};
  Pin list(mods / L"enabled.txt", false);
  LARGE_INTEGER size{};
  if (!list || !GetFileSizeEx(list.get(), &size) || size.QuadPart <= 0 ||
      size.QuadPart > 65536) return {};
  std::string bytes(size_t(size.QuadPart), '\0');
  DWORD got = 0;
  if (!ReadFile(list.get(), bytes.data(), DWORD(bytes.size()), &got, nullptr) ||
      got != bytes.size()) return {};
  std::string_view text(bytes);
  if (text.starts_with("\xEF\xBB\xBF")) text.remove_prefix(3);
  std::vector<std::string> ids;
  while (!text.empty()) {
    auto line = text.substr(0, text.find('\n'));
    text.remove_prefix(line.size() + (line.size() < text.size()));
    line = line.substr(0, line.find('#'));
    const auto start = line.find_first_not_of(" \t\r");
    if (start == line.npos) continue;
    line = line.substr(start, line.find_last_not_of(" \t\r") - start + 1);
    if (valid_id(line)) ids.emplace_back(line);
  }
  std::unordered_set<std::string> seen;
  std::vector<std::string> unique;
  for (auto it = ids.rbegin(); it != ids.rend(); ++it) {
    auto key = *it;
    for (auto& ch : key) if (ch >= 'A' && ch <= 'Z') ch += 'a' - 'A';
    if (seen.insert(key).second && Pin(mods / *it, true)) unique.push_back(*it);
  }
  std::reverse(unique.begin(), unique.end());
  return unique;
}
}  // namespace gamma_mods
