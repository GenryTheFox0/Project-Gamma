// Isolated tests, no access to the user's saves.
#include "out/pc_memory.cpp"
#include "voice_ranges.hpp"
#include <cassert>
#include <cstdio>
namespace logx {
void Write(Level l,const char* f,...){
    if(l!=Level::Error)return;
    va_list a;va_start(a,f);std::vfprintf(stderr,f,a);va_end(a);
}
}
int main(){
    using namespace mem;
    assert(Init());
    uint32_t first=0,bytes=0x10000;
    assert(AllocateVirtual(first,bytes,0x3000u,4)==0&&first);
    RegionInfo info{};
    assert(QueryVirtual(first,info)&&info.protect==PAGE_READWRITE);
    uint32_t ptr=first+4099,n=33,old=255;
    assert(ProtectDataPages(ptr,n,2,old)==0);
    assert(ptr==first+4096&&n==4096&&old==4);
    assert(QueryVirtual(first,info)&&info.size==4096&&info.protect==4);
    assert(QueryVirtual(ptr,info)&&info.size==4096&&info.protect==2&&info.alloc_protect==4);
    assert(QueryVirtual(ptr+4096,info)&&info.protect==4);
    MEMORY_BASIC_INFORMATION area{};
    assert(VirtualQuery(Base()+ptr,&area,sizeof(area))&&area.Protect==PAGE_READONLY);
    assert(ProtectDataPages(ptr,n,4,old)==0&&old==2);
    Base()[ptr]=19;assert(Base()[ptr]==19);
    uint32_t wrap=0xffff1000u,size=0xffff;
    assert(ProtectDataPages(wrap,size,4,old)!=0);
    assert(ProtectDataPages(ptr,n,0x40,old)!=0);
    uint32_t end=first+bytes-1,len=12;
    assert(ProtectDataPages(end,len,2,old)!=0);
    assert(FreeVirtual(first,bytes,0x8000u)==0);
    using namespace pc_voice;
    Packet raw{},temp;
    raw.fill(0x33);raw[0]=0x40;raw[1]=0;raw[2]=3;
    auto before=raw;
    unsigned tested=0;
    for(unsigned b=0;b<kPacketSize*8;++b){
        auto* p=slice(raw.data(),b,temp);
        if(b<=32)assert(p==raw.data());
        else{
            unsigned lead=(unsigned(p[0]&3)<<13)|(unsigned(p[1])<<5)|(p[2]>>3);
            assert(lead+32==b&&(p[0]&0xfc)==0x40&&(p[2]&7)==3);
            assert(std::memcmp(raw.data()+3,p+3,raw.size()-3)==0);
        }
        ++tested;
    }
    assert(before==raw);
    printf("PC permission range and restore tests passed. Checked %u XMA bit positions.\n",tested);
}
