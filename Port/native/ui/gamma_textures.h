#include "paths.h"
#pragma once
#include "ui_art.h"
#include <fstream>
#include <filesystem>
#include <array>
extern "C" int GammaUseKeys();
namespace gamma_native {
struct Key {
    uint32_t id=0;
    uint16_t w=0,h=0;
    uint64_t first=0,hash=0;
    Surface pic;
};
inline std::vector<Key> loadKeys(const wchar_t* name=L"pc-prompts.bin"){
    std::ifstream in(gamma_paths::assets()/name,std::ios::binary);
    auto get=[&](auto& value){return bool(in.read(reinterpret_cast<char*>(&value),sizeof(value)));};
    uint32_t count=0;
    char tag[4];
    if(!get(tag)||std::memcmp(tag,"GPC2",4)||!get(count)||count>64)return {};
    std::vector<Key> entries(count);
    for(auto& k:entries){
        uint32_t size=0;
        if(!get(k.id)||!get(k.w)||!get(k.h)||!get(k.first)||!get(k.hash)||!get(size))return {};
        if(!((k.w==32&&k.h==32&&size==65536)||(k.w==256&&k.h==64&&size==262144)))return {};
        k.pic.width=k.w==256?512:128;
        k.pic.height=128;
        k.pic.pixels.resize(size);
        if(!in.read(reinterpret_cast<char*>(k.pic.pixels.data()),size))return {};
    }
    return entries;
}
inline const Key* prompt(const uint8_t* src,size_t span,uint32_t w,uint32_t h){
    if(span<4096||!((w==32&&h==32)||(w==256&&h==64))) return nullptr;
    static const auto keys=loadKeys();
    const auto sig=fingerprint(src);
    for(const auto& key:keys) if(key.w==w && key.h==h && key.hash==sig) return &key;
    return nullptr;
}
}
