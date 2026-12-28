// Targeted replay of the actual generated size selector, descriptor copy,
// registration and update. The small memory image contains inert records.
#include <cassert>
#include <cstdio>
#include <cstring>
#include <algorithm>
#include <atomic>
#include <array>
#include <cstdint>
#include "cpu/ppc_ops.h"
#define LOGR(...) static_cast<void>(0)
// CITY_OPTIONS
// CHUNK_WORD
// POLICY
using namespace gamma_city;
constexpr uint32_t display=0x100,request=0x200,owner=0x300,model=0x500;
constexpr uint32_t state=display+40, packet=0x700, prepared=0x900;
std::array<uint8_t,4096> ram{};
uint8_t* addr(uint32_t a){
    if(a<ram.size()-4)return ram.data()+a;
    switch(a){
        // CONSTANTS
        default:std::abort();
    }
}
#undef PPC_DISP
#define PPC_DISP(r,d) addr(uint32_t(r)+(d))
void init(uint32_t key){
    ram.fill(0);
    ppc_st32(addr(display),0x820740d8);
    ppc_st32(addr(display+4),owner);
    ppc_st32(addr(owner),0x820035a8);
    ppc_st32(addr(owner+232),display);
    ppc_st32(addr(request),key);
    ppc_st32(addr(request+4),2);
    ppc_st32(addr(request+8),63);
    ppc_st32(addr(request+16),0x7f7fffff);
    ppc_st32(addr(model+8),0x82e67c6c);
    ppc_st32(addr(model+12),key);
    ppc_st32(addr(model+36),1);
    ppc_st32(addr(state+16),model);
    ppc_st32(addr(state+8),63);
    ppc_stf32(addr(state),0.f);
}
float execute(double extent,bool update){
    uint8_t* base=ram.data();
    uint64_t r28=display,r29=request,r30=state,r31=packet,r10=0,r11=0;
    double f0=0,f11=extent,f13=0;
    PPCCr cr6{};
    // SELECTOR
    r29=state;
    // PACKET
    assert(ppc_ldf32(addr(packet+72))==ppc_ldf32(addr(state+4)));
    std::memcpy(addr(prepared+16),addr(packet),192);
    r31=prepared;
    if(update){
        // UPDATE
        loc_825CB874:;
    }else{
        // CREATE
        loc_825CB7B0:;
    }
    return ppc_ldf32(addr(prepared+88));
}
int main(int argc,char**){
    const bool compare=argc>1;
    diagnostics=compare;
    witnesses=levelSource|blockSource;
    const double sizes[]={0.,1.999,2.,5.,49.999,50.,100.,200.,400.,500.};
    const int limits[]={100,100,300,300,300,1000,1000,3000,4500,4500};
    unsigned tests=0;
    for(uint32_t key:street::models){
        for(int p=100;p<=250;p+=25){
            loaded=desktop;loaded[2]=p;
            for(size_t i=0;i<std::size(sizes);++i){
                for(bool update:{false,true}){
                    init(key);
                    auto before=ram;
                    float far=float(limits[i]);
                    if(far<=300&&!compare)far=far*float(p)/100.f;
                    float observed=execute(sizes[i],update);
                    assert(observed==far*far);
                    assert(ppc_ldf32(addr(state+4))==far);
                    // The title retains its original flag change in the smallest tier.
                    assert(ppc_ld32(addr(state+8))==(sizes[i]<2?47u:63u));
                    assert(!std::memcmp(before.data()+owner,addr(owner),304));
                    assert(!std::memcmp(before.data()+model,addr(model),160));
                    assert(!std::memcmp(before.data()+request,addr(request),20));
                    ++tests;
                }
            }
        }
    }
    loaded=desktop;
    constexpr uint32_t bench=0xea70b28a;
    for(auto k : {0u,0xdeadbeefu,0x3ad4634fu,0x5f7db36eu,0x772c11ddu,0x3b720461u}){
        init(k);
        assert(execute(4,false)==90000);
    }
    for(auto at:{owner,owner+232,model+8,model+12,model+36,request+4,request+12,request+16,display,display+4,state+16}){
        init(bench);
        ppc_st32(addr(at),at==request+12?0x3f800000u:0u);
        assert(execute(5,false)==90000);
    }
    init(bench);ram[owner+226]=1;
    assert(execute(5,true)==90000);
    init(bench);
    for(unsigned src:{0u,levelSource,blockSource}){
        witnesses=src;assert(execute(5,false)==90000);
    }
    witnesses=levelSource|blockSource;
    for(int p:{0,99,124,251,300}){
        loaded[2]=p;assert(execute(5,false)==90000);
    }
    loaded=desktop;
    assert(street::farLimit(nullptr,display,request,state,300)==300);
    assert(street::farLimit(ram.data(),display,request,state+4,300)==300);
    assert(street::farLimit(ram.data(),display,request,state,301)==301);
    assert(street::farLimit(ram.data(),display,request,state,4500)==4500);
    std::printf("PASS %s: %u exact size selections, packet copies and squared cutoffs, 30 exclusion cases\n",
                compare?"QA comparison":"PC",tests);
}

