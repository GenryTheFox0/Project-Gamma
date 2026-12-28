#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <io.h>
#include <cstdio>
#include <cstdint>
#include <algorithm>
#include <cstring>

namespace gamma_files {
// Only immutable game content uses this path. Windows pages the ARC and
// movie on demand; keeping a view does not preload the whole file.
class View {
    const uint8_t* bytes=nullptr;
    uint64_t length=0;
public:
    View()=default;
    View(const View&)=delete;
    View& operator=(const View&)=delete;
    ~View(){if(bytes)UnmapViewOfFile(bytes);}
    bool open(FILE* file){
        if(!file||bytes)return false;
        HANDLE handle=reinterpret_cast<HANDLE>(_get_osfhandle(_fileno(file)));
        LARGE_INTEGER size{};
        if(handle==INVALID_HANDLE_VALUE||!GetFileSizeEx(handle,&size)||size.QuadPart<4096)return false;
        HANDLE mapping=CreateFileMappingW(handle,nullptr,PAGE_READONLY,0,0,nullptr);
        if(!mapping)return false;
        bytes=static_cast<const uint8_t*>(MapViewOfFile(mapping,FILE_MAP_READ,0,0,0));
        CloseHandle(mapping);
        if(!bytes)return false;
        length=static_cast<uint64_t>(size.QuadPart);
        return true;
    }
    uint64_t size()const{return length;}
    bool ready()const{return bytes!=nullptr;}
    size_t read(uint64_t offset,void* out,uint32_t wanted)const{
        if(!bytes||!wanted||offset>=length)return 0;
        auto n=size_t(std::min<uint64_t>(length-offset,wanted));
        std::memcpy(out,bytes+offset,n);
        return n;
    }
};
}
