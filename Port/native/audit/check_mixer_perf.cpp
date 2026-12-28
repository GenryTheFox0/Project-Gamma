#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <cassert>
#include <thread>
#include <cstdio>
#include "kernel/exports.h"
#include "mix.h"

// OUTPUT TIMING
namespace mem {
bool IsCommitted(uint32_t p) { return p >= 0x10000 && p < 0x13000; }
void Unwatch(uint32_t, uint32_t) {}
}
namespace kernel {
uint8_t* g_base;
ExportFn query;
void RegisterExport(Library lib, uint32_t ord, ExportFn fn) {
    assert(lib == Library::Kernel && ord == 0x1FD && !query);
    query = fn;
}
// BUFFER CHECK
// PERFORMANCE
}
using namespace kernel;
using namespace gamma_mixer;
constexpr uint32_t dest = 0x10FF0;
uint64_t call(uint32_t out = dest, uint32_t mode = 0) {
    PPCContext ctx{};
    ctx.r[3]=out; ctx.r[4]=mode;
    query(ctx,g_base);
    return ctx.r[3];
}
int main() {
    g_base=static_cast<uint8_t*>(VirtualAlloc(nullptr,0x14000,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE));
    assert(g_base && query);
    std::memset(g_base,0xAE,0x14000);
    constexpr uint64_t freq = 50000000;
    outputTiming.start();
    outputTiming.packet(100,135,210); // 35 and 75
    outputTiming.packet(400,430,480); // 30 and 50
    DWORD old;
    assert(VirtualProtect(g_base+0x11000,4096,PAGE_READONLY,&old));
    for (auto invalid : {0u, 0x10001u, 0x10FF4u, 0x12FF8u, 0xFFFFFFF8u, dest})
        assert(call(invalid)==uint32_t(E_POINTER));
    assert(VirtualProtect(g_base+0x11000,4096,PAGE_READWRITE|PAGE_GUARD,&old));
    assert(call()==uint32_t(E_POINTER));
    assert(VirtualProtect(g_base+0x11000,4096,PAGE_READWRITE,&old));
    for (auto mode : {1u,2u,3u,4u,5u,UINT32_MAX}) assert(call(dest,mode)==uint32_t(E_NOTIMPL));
    for (uint32_t i=0;i<0x14000;i++) assert(g_base[i]==0xAE);
    assert(call()==freq);
    assert(R64(dest)==30 && R64(dest+8)==47 && R64(dest+16)==75);
    assert(R64(dest+24)>0 && R64(dest+32)==freq && R64(dest+40)==4);
    assert(g_base[dest+7]==30 && g_base[dest+15]==47 && g_base[dest+23]==75);
    for (uint32_t i=0;i<0x14000;i++)
        if (i<dest || i>=dest+48) assert(g_base[i]==0xAE);
    assert(call()==freq);
    assert(!R64(dest) && !R64(dest+8) && !R64(dest+16) && !R64(dest+40));
    std::atomic<bool> done{};
    std::thread producer([&]{
        for(unsigned n=0;n<20000;++n) outputTiming.packet(10,30,70);
        done=true;
    });
    uint64_t total = 0;
    do {
        assert(call()==freq);
        auto count=R64(dest+40);
        if(count) assert(R64(dest)==20 && R64(dest+8)==30 && R64(dest+16)==40 && !(count&1));
        total+=count;
    } while(!done);
    producer.join();
    assert(call()==freq); total+=R64(dest+40); assert(total==40000);
    // Measure real PCM conversion and output dynamics with synthetic samples.
    constexpr float matrix[] = {1,0,.7071f,0,.7071f,0, 0,1,.7071f,0,0,.7071f};
    gamma_audio::Headroom headroom;
    float data[1536];
    for(unsigned i=0;i<1536;++i)W32(0x10000+i*4,std::bit_cast<uint32_t>(float(int(i%9)-4)*.205f));
    outputTiming.start();
    for(unsigned i=0;i<512;++i){
        const auto start=DriverCounter::now();
        const auto peak=gamma_audio::decode(g_base+0x10000,data,256);
        const auto split=DriverCounter::now();
        headroom.process(data,256,matrix,2);
        outputTiming.packet(start,split,DriverCounter::now());
        assert(peak>0.8f && data[0]!=0);
    }
    assert(call()==freq && R64(dest+40)==1024 && R64(dest+8)>0);
    assert(R64(dest)<=R64(dest+8) && R64(dest+8)<=R64(dest+16));
    std::printf("PASS ordinal 509, 48 BE bytes, bounds/permissions/reset, 40000 concurrent samples. "
                "PCM/dynamics ticks: min=%llu avg=%llu max=%llu time=%llu Hz=%llu n=%llu\n",
                R64(dest),R64(dest+8),R64(dest+16),R64(dest+24),R64(dest+32),R64(dest+40));
    VirtualFree(g_base,0,MEM_RELEASE);
}
