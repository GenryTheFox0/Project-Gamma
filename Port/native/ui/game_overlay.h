#pragma once
#include "paths.h"
#include "mods.hpp"
#include <atomic>
#include <map>
#include <optional>
#include <cwctype>
namespace gamma_pc {
namespace fs=std::filesystem;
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

inline std::wstring fold(const fs::path& p) {
    auto key=p.lexically_normal().generic_wstring();
    for(auto& c:key)c=std::towupper(c);
    return key;
}
struct Layers {
    std::vector<Pin> handles;
    std::map<std::wstring,fs::path> files;
    void scan(const fs::path& folder,const fs::path& relative,unsigned depth){
        if(depth>12 || handles.size()>=8192)return;
        Pin dir(folder,true);if(!dir)return;
        handles.push_back(std::move(dir));
        std::error_code ec;
        for(fs::directory_iterator it(folder,ec),end;!ec&&it!=end&&handles.size()<8192;it.increment(ec)){
            const auto leaf=it->path().filename();
            if(!allowed(leaf) || (depth==0 && fold(leaf)==L"GAMMADDS")) continue;
            const auto rel=relative/leaf;
            if(it->is_directory(ec)){
                scan(it->path(),rel,depth+1);
            } else if(it->is_regular_file(ec)){
                Pin file(it->path(),false);if(!file)continue;
                handles.push_back(std::move(file));
                files[fold(rel)]=it->path();
            }
        }
    }
    Layers(){
        const auto home=gamma_paths::home();
        const auto mods=home/L"Mods";
        Pin base(mods,true);if(!base)return;
        handles.push_back(std::move(base));
        for(auto& id:gamma_mods::enabled(home)){
            auto folder=mods/id;
            Pin mod(folder,true);if(!mod)continue;
            handles.push_back(std::move(mod));
            scan(folder/L"game",{},0);
        }
    }
};
// Set while a replacement movie does not fit in the title's heap.
inline std::atomic<bool> originalMovie{false};
inline std::optional<fs::path> asset(const std::vector<std::string>& parts){
    static const Layers layers;
    if(layers.files.empty())return {};
    fs::path rel;
    for(const auto& part:parts){
        if(!allowed(fs::path(part)))return {};
        rel/=part;
    }
    const auto key=fold(rel);
    if(originalMovie&&key.ends_with(L".USM"))return {};
    auto it=layers.files.find(key);
    if(it!=layers.files.end())return it->second;
    return {};
}
}
