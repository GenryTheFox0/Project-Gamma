// Compare the previous layout and compact PC table for every aligned
// address in the supported image, plus invalid keys and indirect jumps.
#include "cpu/ppc_ops.h"
#include <cassert>
#include <cstdio>
#include <vector>
#include <chrono>
#include <array>
#include <algorithm>
#include <cstdint>
#include "native_entries.hpp"
#include "native_entries.inc"
namespace {
int called=0;
void a(PPCContext& c,uint8_t*){c.r[3]=11;++called;}
void b(PPCContext& c,uint8_t*){c.r[3]=12;++called;}
void c(PPCContext& c,uint8_t*){c.r[3]=13;++called;}
std::array<uint32_t,gamma_entry::edges> links{};
uint32_t readJump(uint32_t token){return links.at((token-gamma_entry::first)/16);}
int fallback=0;
}
void ppc_icall(PPCContext&,uint8_t*,uint32_t){++fallback;}

int main(int argc,char** argv){
    using namespace gamma_entry;
    static_assert(sizeof(void*)==8);
    assert(argc==2);
    auto* f=std::fopen(argv[1],"rb");assert(f);
    std::vector<uint32_t> targets(212039);
    assert(std::fread(targets.data(),4,targets.size(),f)==targets.size());
    assert(std::fread(links.data(),4,links.size(),f)==links.size());
    assert(std::fgetc(f)==EOF);
    std::fclose(f);
    std::vector<Entry> baseline((end-first)/4);
    for(auto va:targets)assert(add(va));
    assert(!add(targets[0])&&!add(end)&&!add(code+1)&&!add(0xFFFFFFFFu));
    assert(finish(targets.size()));
    const Entry options[]={a,b,c};
    for(size_t i=0;i<targets.size();++i){
        auto id=targets[i];
        baseline[(id-first)/4]=options[i%3];
        install(id,options[i%3]);
    }
    assert(linkEdges(&readJump)==32657);
    PPCContext ctx{};
    assert(uintptr_t(a)>UINT32_MAX);
    for(auto id=first;id<end;id+=4){
        assert(plain(id)==baseline[(id-first)/4]);
        for(int j=1;j<=3;j++)assert(!plain(id+j));
        ctx.r[11]=9;ctx.ctr=13;
        auto native=resolve(ctx,id);
        if(id<code&&!(id&15)&&readJump(id)){
            const auto mapped=readJump(id);
            assert(native==baseline[(mapped-first)/4]);
            assert(ctx.r[11]==uint64_t(int64_t(int32_t(mapped)))&&ctx.ctr==ctx.r[11]);
        }else{
            assert(native==baseline[(id-first)/4]);
            assert(ctx.r[11]==9&&ctx.ctr==13);
        }
        if(native){call(ctx,nullptr,id);assert(ctx.r[3]>=11&&ctx.r[3]<=13);}
    }
    assert(called==212039+32657);
    for(uint32_t invalid:{0u,first-4,first-1,code-3,code-1,end,0x9F000000u,0xFFFFFFFFu})
        call(ctx,nullptr,invalid);
    assert(fallback==8);
    std::printf("PASS x64 directory %d callbacks, %u words, 32657 resolved branch targets, 8 invalid targets. %zu -> %zu bytes\n",
        called,(end-first)/4,baseline.size()*sizeof(Entry)+sizeof(links),bytes());
    // Alternate order to avoid giving either variant the warmer cache.
    std::array<double,11> old{},compact{};
    std::vector<uint32_t> trace(1<<20);
    uint32_t seed=1234567;
    for(auto& id:trace){
        seed=1664525u*seed+1013904223u;
        id=targets[(seed>>4)%targets.size()];
    }
    auto run=[&](auto fn){
        auto begin=std::chrono::steady_clock::now();
        for(auto id:trace)fn(id)(ctx,nullptr);
        return std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-begin).count();
    };
    for(int i=0;i<int(old.size());++i){
        auto legacy=[&]{old[i]=run([&](uint32_t k){return baseline[(k-first)/4];});};
        auto current=[&]{compact[i]=run([](uint32_t k){return plain(k);});};
        if(i&1){legacy();current();}else{current();legacy();}
    }
    assert(called==212039+32657+2*11*(1<<20));
    std::sort(old.begin(),old.end());std::sort(compact.begin(),compact.end());
    std::printf("Uniform address synthetic median for 1048576 calls, flat %.2f us vs compact %.2f us\n",old[5],compact[5]);
}