// Read-only game: layering for Project GAMMA. The SDK's populated host tree
// owns all entries. No host files are copied, renamed, installed or executed.
#pragma once
#include "mods.hpp"
#include <atomic>
#include <cstdlib>
#include <memory>
#include <rex/filesystem/devices/host_path_device.h>
#include <rex/filesystem/devices/host_path_entry.h>
#include <rex/logging.h>
#include <rex/math.h>

namespace rex::filesystem::gamma_overlay {
namespace fs = std::filesystem;
using gamma_mods::Pin;

inline bool allowed(const fs::path& name) {
  const auto& text = name.native();
  if (text.empty() || text.back() == L'.' || text.back() == L' ' ||
      text.find_first_of(L"<>:\"/\\|?*") != std::wstring::npos ||
      std::any_of(text.begin(), text.end(), [](wchar_t c) { return c < 32; }) ||
      gamma_mods::reserved(text)) return false;
  for (auto excluded : {L"Saves", L"Backups", L"default.xex", L"settings.ini"})
    if (!_wcsicmp(text.c_str(), excluded)) return false;
  for (auto suffix : {L".dll",L".asi",L".exe",L".xex",L".xbe",L".com",L".scr",L".sys",
                      L".bat",L".cmd",L".ps1",L".lnk",L".url",L".vbs",L".js",L".msi",
                      L".sav",L".header"}) {
    if (text.size() >= std::wcslen(suffix) &&
        !_wcsicmp(text.c_str() + text.size() - std::wcslen(suffix), suffix)) return false;
  }
  return true;
}

class Asset final : public HostPathEntry {
 public:
  Asset(HostPathEntry* parent, const fs::path& source, const FileInfo& info, const std::string& id,
        Pin&& pin)
      : HostPathEntry(parent->device(), parent,
                      rex::string::utf8_join_guest_paths(parent->path(), rex::path_to_utf8(info.name)),
                      source), id_(id), pin_(std::move(pin)) {
    create_timestamp_ = info.create_timestamp;
    access_timestamp_ = info.access_timestamp;
    write_timestamp_ = info.write_timestamp;
    if (info.type == FileInfo::Type::kDirectory) {
      attributes_ = kFileAttributeDirectory;
    } else {
      attributes_ = kFileAttributeNormal | kFileAttributeReadOnly;
      size_ = info.total_size;
      allocation_size_ = rex::round_up(size_, device()->bytes_per_sector());
    }
  }
  X_STATUS Open(uint32_t desired, File** out) override {
    if (desired & (FileAccess::kGenericWrite | FileAccess::kGenericAll | FileAccess::kFileWriteData |
                   FileAccess::kFileAppendData)) return X_STATUS_ACCESS_DENIED;
    auto status = HostPathEntry::Open(desired,out);
    if (status == X_STATUS_SUCCESS) record();
    return status;
  }
  std::unique_ptr<memory::MappedMemory> OpenMapped(memory::MappedMemory::Mode mode,
                                                  size_t off, size_t len) override {
    if (mode != memory::MappedMemory::Mode::kRead) return nullptr;
    auto view = HostPathEntry::OpenMapped(mode,off,len);
    if (view) record();
    return view;
  }
 private:
  X_STATUS RenameEntryInternal(const std::vector<std::string_view>&) override {
    return X_STATUS_ACCESS_DENIED;
  }
  void record() {
    if (!(attributes_ & kFileAttributeDirectory) && !recorded_.exchange(true))
      REXFS_INFO("GAMMA MOD opened id={} game:\\{} bytes={}", id_, path(), size());
  }
  std::string id_;
  Pin pin_;
  std::atomic<bool> recorded_{false};
};

class Root final : public HostPathEntry {
 public:
  using HostPathEntry::HostPathEntry;
  bool layered() const { return layered_; }
  template <class Children> void mount(const fs::path& play, Children children) {
    const auto mods = play / L"Mods";
    Pin root(mods,true);
    if (!root) return;
    auto ids = gamma_mods::enabled(play);
    if (ids.empty()) return;
    dirs_.push_back(std::move(root));
    for (const auto& id : ids) {
      const auto folder = mods / id;
      Pin mod(folder,true);
      if (!mod) continue;
      const auto game = folder / L"game";
      Pin game_root(game,true);
      if (!game_root) continue;  // UI-only mod or invalid game directory
      dirs_.push_back(std::move(mod));
      dirs_.push_back(std::move(game_root));
      Stats count;
      merge(this,game,id,0,children,count);
      REXFS_INFO("GAMMA MOD mounted id={} added={} replaced={} skipped={}",
                 id,count.added,count.replaced,count.skipped);
    }
  }
 private:
  struct Stats { size_t added{}, replaced{}, skipped{}; };
  template <class Children>
  void merge(HostPathEntry* parent, const fs::path& dir, const std::string& id, unsigned depth,
             Children& children, Stats& count) {
    for (auto info : ListFiles(dir)) {
      if (!allowed(info.name) || depth >= 64) { ++count.skipped; continue; }
      const auto full = dir / info.name;
      const bool folder = info.type == FileInfo::Type::kDirectory;
      Pin pin(full,folder);
      if (!pin || !GetInfo(full,&info)) { ++count.skipped; continue; }
      auto* old = static_cast<HostPathEntry*>(parent->GetChild(rex::path_to_utf8(info.name)));
      if (old && bool(old->attributes() & kFileAttributeDirectory) != folder) {
        ++count.skipped;
        continue;  // no file-to-directory or directory-to-file masking
      }
      if (folder && old) {
        dirs_.push_back(std::move(pin));
        merge(old,full,id,depth+1,children,count);
        continue;
      }
      auto next = std::make_unique<Asset>(parent,full,info,id,std::move(pin));
      auto* current = next.get();
      auto& entries = children(parent);
      if (old) {
        auto slot = std::find_if(entries.begin(),entries.end(),
                                 [old](const auto& e) { return e.get() == old; });
        if (slot == entries.end()) { ++count.skipped; continue; }
        *slot = std::move(next);
        ++count.replaced;
      } else {
        entries.push_back(std::move(next));
        if (!folder) ++count.added;
      }
      layered_ = true;
      if (folder) merge(current,full,id,depth+1,children,count);
    }
  }
  bool layered_ = false;
  std::vector<Pin> dirs_;
};
}  // namespace rex::filesystem::gamma_overlay
