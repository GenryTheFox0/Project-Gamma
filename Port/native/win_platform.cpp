// Direct Win32 services. No guest event handles or guest TLS arrays.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include "kernel/kernel.h"
#include "pc_locks.hpp"
#include <algorithm>
#include <array>
#include <cstring>

namespace kernel {
void InitCriticalSection(uint32_t address){
    static_assert(kCriticalSectionSize==sizeof(pc_sync::Critical));
    static_cast<pc_sync::Critical*>(HostPtr(address))->initialize(address);
}
}
namespace gamma_pc {
std::string ExecutableName(){
    wchar_t path[32768];
    const auto count=GetModuleFileNameW(nullptr,path,DWORD(std::size(path)));
    if(!count||count>=std::size(path))return "GAMMA.exe";
    std::wstring_view full(path,count);
    std::wstring_view file=full.substr(full.find_last_of(L"/\\")+1);
    char out[256]{};
    const int size=WideCharToMultiByte(CP_UTF8,WC_ERR_INVALID_CHARS,file.data(),int(file.size()),out,255,nullptr,nullptr);
    return size>0?std::string(out,size):"GAMMA.exe";
}
namespace {
pc_sync::LocalSlots locals;
pc_sync::Critical& lock(uint8_t* mem,uint32_t addr){return *reinterpret_cast<pc_sync::Critical*>(mem+addr);}
void init(PPCContext& c,uint8_t* b){kernel::InitCriticalSection(uint32_t(c.r[3]));c.r[3]=0;}
void enter(PPCContext& c,uint8_t* b){lock(b,uint32_t(c.r[3])).enter(kernel::Current()->kthread);c.r[3]=0;}
void leave(PPCContext& c,uint8_t* b){lock(b,uint32_t(c.r[3])).leave();c.r[3]=0;}
void attempt(PPCContext& c,uint8_t* b){c.r[3]=lock(b,uint32_t(c.r[3])).tryEnter(kernel::Current()->kthread);}
void localCreate(PPCContext& c,uint8_t*){c.r[3]=locals.acquire();}
void localRead(PPCContext& c,uint8_t*){c.r[3]=locals.read(uint32_t(c.r[3]));}
void localWrite(PPCContext& c,uint8_t*){c.r[3]=locals.write(uint32_t(c.r[3]),uint32_t(c.r[4]));}
void localFree(PPCContext& c,uint8_t*){c.r[3]=locals.release(uint32_t(c.r[3]));}
void wallClock(PPCContext& c,uint8_t*){
    FILETIME time;GetSystemTimePreciseAsFileTime(&time);
    kernel::W64(uint32_t(c.r[3]),(uint64_t(time.dwHighDateTime)<<32)|time.dwLowDateTime);
    c.r[3]=0;
}
void fillWords(PPCContext& c,uint8_t* b){
    auto start=uint32_t(c.r[3]);auto value=__builtin_bswap32(uint32_t(c.r[5]));
    auto count=uint32_t(c.r[4])>>2;
    if((start&3)==0&&uint64_t(start)+uint64_t(count)*4<=0x100000000ull)
        std::fill_n(reinterpret_cast<uint32_t*>(b+start),count,value);
    else for(uint32_t i=0;i<count;++i)std::memcpy(b+uint32_t(start+4*i),&value,4);
    c.r[3]=0;
}
void compareWords(PPCContext& c,uint8_t* b){
    uint32_t offset=uint32_t(c.r[3]),size=uint32_t(c.r[4])&~3u;
    uint32_t expected=__builtin_bswap32(uint32_t(c.r[5])),done=0;
    while(done<size){
        uint32_t data;std::memcpy(&data,b+uint32_t(offset+done),4);
        if(data!=expected)break;
        done+=4;
    }
    c.r[3]=done;
}
struct Binding{uint32_t id;PPCFunc* function;};
constexpr Binding services[]={
    {0x12E,init},{0x12F,init},{0x125,enter},{0x130,leave},{0x141,attempt},
    {0x152,localCreate},{0x153,localFree},{0x154,localRead},{0x155,localWrite},
    {0x84,wallClock},{0x126,fillWords},{0x11B,compareWords}
};
const bool installed=[]{
    for(auto& row:services)kernel::RegisterExport(kernel::Library::Kernel,row.id,row.function);
    return true;
}();
}
PPCFunc* HostService(uint32_t ordinal){
    for(auto& row:services)if(row.id==ordinal)return row.function;
    return nullptr;
}
}