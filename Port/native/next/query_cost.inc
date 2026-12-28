#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <atomic>
#include <cstdio>
#include <iterator>
#include <cstdint>
namespace {
struct Cost {std::atomic<uint64_t> count{0},ticks{0};std::atomic<unsigned> slow{0};};
Cost samples[32];
const char* sites[]={/* SITES */};
}
extern "C" unsigned long long CheckCostMemory(unsigned id,const void* p,void* out,unsigned long long n){
    LARGE_INTEGER before{},after{};
    QueryPerformanceCounter(&before);
    const auto ret=VirtualQuery(p,static_cast<MEMORY_BASIC_INFORMATION*>(out),n);
    auto err=GetLastError();
    QueryPerformanceCounter(&after);
    auto& c=samples[id];
    c.count.fetch_add(1,std::memory_order_relaxed);
    auto diff=after.QuadPart-before.QuadPart;
    c.ticks.fetch_add(diff,std::memory_order_relaxed);
    if(diff>5000)c.slow.fetch_add(1,std::memory_order_relaxed);
    SetLastError(err);
    return ret;
}
extern "C" void ReportQueryUse(unsigned long long frame){
    static FILE* f=std::fopen("queries.csv","w");
    LARGE_INTEGER freq{};QueryPerformanceFrequency(&freq);
    if(!f)return;
    for(unsigned i=0;i<std::size(sites);++i){
        auto& stat=samples[i];
        auto calls=stat.count.exchange(0);auto ticks=stat.ticks.exchange(0);auto slow=stat.slow.exchange(0);
        if(calls)std::fprintf(f,"%llu,%s,%llu,%.4f,%u\n",frame,sites[i],calls,double(ticks)*1000.0/freq.QuadPart,slow);
    }
    std::fflush(f);
}
