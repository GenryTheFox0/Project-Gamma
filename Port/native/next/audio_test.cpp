// Assembled by audio_test.py, independent of the installation and endpoint.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <cassert>
#include <cstdio>
#include <cmath>
#include <random>
#include <vector>
#include "kernel/kernel.h"
#include "mixer_pc.hpp"
#include "mixer_pc.inc"

// ADAPTED PCM

using namespace kernel;
using namespace gamma_mixer;
constexpr unsigned first=0x10000, extent=0x10000, sp=0x2f000, pcr=first+64;
constexpr unsigned voice=first+128, state=voice+184, head=voice+20, view=first+512;
constexpr unsigned item=first+0x800, src=first+0x1000, out=first+0x7000;
constexpr unsigned driver=first+0xa000, hooks=first+0xa100;
constexpr unsigned stopped=0x82110004u, changed=0x82110008u, retired=0x8211000cu, repeat=0x82110010u;
namespace kernel {
uint8_t* g_base;
uint8_t TakeDisplayLock(uint32_t key) { assert(key==graph&&!R32(key)); W32(key,pcr); return 1; }
void DropDisplayLock(uint32_t key,uint8_t prior) {
    assert(key==graph && R32(key)==pcr && prior==1);
    W32(key,0);
}
}
namespace mem {
bool IsCommitted(uint32_t va) {
    return (va>=first && va<first+extent) || (va>=0x82092000 && va<0x82094000);
}
}
namespace logx { void Write(Level,const char*,...) {} }
namespace gamma16 { static uint32_t SubmitPacket(uint32_t,uint32_t) { std::abort(); } }
void ppc_icall(PPCContext&,uint8_t*,uint32_t) { std::abort(); }
void ppc_jump_ctr(PPCContext&,uint8_t*) { std::abort(); }
[[noreturn]] void ppc_trap(PPCContext&,uint32_t,const char*) { std::abort(); }
PPC_FUNC(reference_82738BA0) { std::memset(base+uint32_t(ctx.r[3]),uint8_t(ctx.r[4]),uint32_t(ctx.r[5])); }
// ORIGINAL FUNCTIONS

std::array<PPCFunc*,300> imports{};
PPCFunc** table;
using Snapshot=std::array<uint8_t,extent>;
using Event=std::array<uint32_t,5>;
std::vector<Event> events;
void setup() {
    assert(GetPriorityClass(GetCurrentProcess())==IDLE_PRIORITY_CLASS);
    g_base=static_cast<uint8_t*>(VirtualAlloc(nullptr,0x83090000ull,MEM_RESERVE,PAGE_NOACCESS));
    assert(g_base);
    for (unsigned at : {first,0x20000u,0x82000000u,0x82040000u,0x82080000u,0x82090000u,0x828c0000u,0x83070000u})
        assert(VirtualAlloc(g_base+at,65536,MEM_COMMIT,PAGE_READWRITE));
    // Scalar constants from the verified USA mixer, not a loaded image.
    W32(0x820005a0,0); W32(0x82001224,0x41000000); W32(0x82004388,0x40800000);
    W32(0x8204aa44,0x38000000); W32(0x82092a60,0x3f000000);
    W64(0x82008298,0x3ff0000000000000ull);
    W64(0x820931d0,0x41f0000000000000ull);
    W64(0x82083d78,0x3df0000000000000ull);
    for (unsigned i=0;i<8;++i) W32(0x82093220+4*i,std::bit_cast<uint32_t>(float(i)));
    W32(0x82092fa0,0x828daff8); W32(0x82092e74,0x828d2c60); W32(0x828ca6ec,0x828ca6f0);
    imports[296]=[](PPCContext& c,uint8_t*){c.r[3]=1;};
    imports[297]=[](PPCContext& c,uint8_t*){assert(c.r[3]==1); c.r[3]=2;};
    imports[231]=[](PPCContext& c,uint8_t*){TakeDisplayLock(uint32_t(c.r[3])); c.r[3]=0;};
    imports[230]=[](PPCContext& c,uint8_t*){DropDisplayLock(uint32_t(c.r[3]),1); c.r[3]=0;};
    table=static_cast<PPCFunc**>(VirtualAlloc(nullptr,3401238ull*sizeof(PPCFunc*),MEM_RESERVE,PAGE_NOACCESS));
    auto add=[](uint32_t pc,PPCFunc* fn) {
        auto* slot=table+((pc-0x82110000u)>>2);
        assert(VirtualAlloc(slot,sizeof(PPCFunc*),MEM_COMMIT,PAGE_READWRITE));
        *slot=fn;
    };
    add(0x828daff8,reference_828DAFF8);
    add(0x828d2c60,reference_828D2C60);
    add(stopped,[](PPCContext& c,uint8_t*){
        events.push_back({stopped,uint32_t(c.r[3]),uint32_t(c.r[4]),0,R32(graph+4)});
        c.r[3]=0;
    });
    add(changed,[](PPCContext& c,uint8_t*){
        events.push_back({changed,uint32_t(c.r[3]),uint32_t(c.r[4]),uint32_t(c.r[5]),R32(graph+4)});
        W8(voice+172,uint8_t((R8(voice+172)&~c.r[4])|c.r[5]));
        c.r[3]=0;
    });
    add(retired,[](PPCContext& c,uint8_t*){
        events.push_back({retired,uint32_t(c.r[3]),uint32_t(c.r[4]),uint32_t(c.r[5]),R32(graph+4)});
        W32(head,head); W32(head+4,head); c.r[3]=0;
    });
    add(repeat,[](PPCContext& c,uint8_t*){
        auto p=uint32_t(c.r[3]);
        events.push_back({repeat,R32(p),R32(p+4),R32(p+8),R32(graph+4)}); c.r[3]=0;
    });
}
uint32_t reference(PPCFunc* fn,uint32_t a,uint32_t b=0,uint32_t c=0) {
    PPCContext ctx{}; ctx.table=table; ctx.imports=imports.data();
    ctx.r[1]=sp; ctx.r[3]=a; ctx.r[4]=b; ctx.r[5]=c; ctx.r[13]=pcr;
    fn(ctx,g_base);
    assert(ctx.r[1]==sp && ctx.r[13]==pcr && !R32(graph+4));
    return uint32_t(ctx.r[3]);
}
void check(const Snapshot& expected,unsigned test) {
    if (!std::memcmp(expected.data(),g_base+first,extent)) return;
    unsigned j=0;
    while (j<extent && expected[j]==g_base[first+j]) ++j;
    auto at=j&~3u;
    std::printf("FAIL %u at %x expected %08X actual %08X step %.9g phase %.9g cursor %u/%u dest %u\n",
                test,at,ppc_ld32(expected.data()+at),R32(first+at),readGain(g_base+state+44),
                readGain(g_base+state+48),R32(state+8),R32(state+4),R32(state+28));
    std::exit(2);
}
std::mt19937 rng(6534);
void number(uint32_t p,float x) { W32(p,std::bit_cast<uint32_t>(x)); }
void prep(unsigned n,unsigned hz,unsigned end,unsigned cursor,unsigned offset) {
    std::memset(g_base+first,0,extent);
    std::memset(g_base+out,0x5c,packetBytes);
    for (unsigned i=0;i<end*6;++i) W16(src+2*i,uint16_t(rng()));
    W32(state,src);W32(state+4,end);W32(state+8,cursor);W8(state+12,1);W8(state+13,6);
    W32(state+16,hz);W32(state+20,out);W32(state+24,256);W32(state+28,offset);W32(state+32,48000);
    number(state+36,float(rng()%151)/128.f);number(state+40,float(rng()%128)/128.f);
    number(state+44,float(hz)/48000.f);number(state+48,0.f);
    for (unsigned c=0;c<6;++c) number(state+52+4*c,float(int(rng()%40)-20)/20.f);
    W32(state+76,0x828daff8u);
    if (n&1) { W32(state+76,0); W32(state+80,3); W32(state+44,0); }
}
void rates() {
    constexpr unsigned frequencies[]={48000,44100,22050,24000,32000,8000,96000,64000};
    Snapshot before, expected;
    for(unsigned n=0;n<2048;++n) {
        const unsigned hz=frequencies[(n/2)%8];
        const unsigned cursor=rng()%40;
        const unsigned end=n<512?1024:cursor+1+rng()%512;
        prep(n,hz,end,cursor,n<512?0:rng()%256);
        if (n%5==1) number(state+48,-float(rng()%128)/128.f);
        if (n%5==2) number(state+48,float(rng()%128)/128.f);
        if (n%5==3) number(state+48,-1.f);
        if (n%7==1) { W32(state+84,0x80); if(!(n&1)) W32(state+76,0x828d2c60); }
        std::memcpy(before.data(),g_base+first,extent);
        auto used=reference(reference_828CA5A8,state);
        std::memcpy(expected.data(),g_base+first,extent);
        std::memcpy(g_base+first,before.data(),extent);
        uint32_t actual{};
        assert(pcm::process(state,actual));
        check(expected,n);
        assert(used==actual);
    }
    std::puts("PASS 2048 PCM16x6 blocks, 8 source rates, full sample buffers, gain, history and cursor");
}
void queue(unsigned flags,unsigned length,unsigned begin,unsigned end,unsigned retries) {
    W32(voice,driver);W32(voice+16,hooks);W32(voice+12,0xa0b0c0d0u);
    W32(hooks+84,changed);W32(hooks+92,retired);W32(driver+52,stopped);
    W32(head,item+40);W32(head+4,item+40);W32(head+8,40);
    W32(item+8,src);W32(item+16,retries);W32(item+20,begin);W32(item+24,end);
    W32(item+28,0);W32(item+32,length);W32(item+36,0xdeadf00du);
    W32(item+40,head);W32(item+44,head);
    W8(voice+56,6);W8(voice+172,uint8_t(flags));W16(voice+174,1);W32(voice+180,repeat);
    number(voice+112,.7325f);
    W8(view+5,6);W32(view+8,48000);W8(view+13,1);W32(view+16,48000);W32(view+20,out);
}
auto invoke=[](uint32_t method,std::initializer_list<uint32_t> args)->uint32_t {
    auto params=args.begin();
    assert(!args.size() || method!=0x828ca5a8u); // no extra converter call
    assert(args.size()==2 || args.size()==3);
    auto last=args.size()==3?params[2]:0;
    events.push_back({method,params[0],params[1],last,R32(graph+4)});
    if (method==retired) {
        assert(params[0]==voice+16 && params[1]==item && !last);
        W32(head,head);W32(head+4,head);
    } else if (method==changed) {
        assert(params[0]==voice+16);
        W8(voice+172,uint8_t((R8(voice+172)&~params[1])|last));
    } else {
        assert(method==stopped && params[0]==voice && params[1]==1);
    }
    return 0;
};
auto loop=[](uint32_t fn,uint32_t owner,uint32_t context) {
    assert(fn==repeat && owner==0xa0b0c0d0u && context==0xdeadf00du);
    events.push_back({fn,owner,context,0,R32(graph+4)});
};
void compareVoice(unsigned n) {
    Snapshot before, expected;
    events.clear(); W32(0x8307ddb0,30);
    std::memcpy(before.data(),g_base+first,extent);
    assert(reference(reference_828B9D28,voice,0,view)==0);
    auto original=events;
    assert(R32(0x8307ddb0)==31);
    std::memcpy(expected.data(),g_base+first,extent);
    std::memcpy(g_base+first,before.data(),extent);
    events.clear(); W32(0x8307ddb0,30);
    assert(pcm::stream(voice,view,pcr,invoke,loop));
    check(expected,n);
    assert(R32(0x8307ddb0)==31 && events==original);
    assert(!R32(graph+4) && !R32(graph+8));
}
void transitions() {
    unsigned loops=0,stops=0,ends=0,controls=0;
    constexpr unsigned rates[]={48000,44100,24000,8000,96000,64000};
    constexpr unsigned repeats[]={0u,1u,2u,UINT32_MAX};
    for(unsigned n=0;n<1024;++n) {
        const auto limit=3+rng()%1022;
        const auto edge=1+rng()%limit;
        const auto start=rng()%edge;
        const auto count=repeats[(n/8)%4];
        const auto position=rng()%(count?edge:limit);
        prep(n,rates[(n/3)%6],limit,0,0);
        queue(1+2*(n%8),limit,start,edge,count);
        W16(voice+174,uint16_t(1+(n/4)%3));
        W32(voice+120,position);W32(item+28,position);W8(item+117,uint8_t(n%2));
        if (n%3==0) number(state+48,-.5f);
        if (n%3==1) number(state+48,.25f);
        if (n%5==1) W32(voice+180,0);
        if (n%7==0) W32(voice+272,1);
        compareVoice(10000+n);
        for (auto event:events) {
            loops+=event[0]==repeat;stops+=event[0]==stopped;
            ends+=event[0]==retired;controls+=event[0]==changed;
        }
    }
    assert(loops && stops && ends && controls);
    std::printf("PASS 1024 voices, %u loop hooks, %u stops, %u completions, %u flag events in exact order\n",
                loops,stops,ends,controls);
}
void continuity() {
    for(unsigned hz:{44100u,32000u,48000u,96000u}) {
        prep(1,hz,1024,0,0);
        queue(11,1024,0,1024,UINT32_MAX);
        for (unsigned n=0;n<384;++n) {
            if (n%17==0) number(state+40,float(rng()%93)/87.f);
            compareVoice(20000+n);
            assert(R32(state+28)==256);
        }
    }
    std::puts("PASS 393216 continuous six-channel frames across four looping rates");
}
void fallbacks() {
    Snapshot before;
    for(unsigned n=0;n<10;++n) {
        prep(1,48000,1024,0,0);
        queue(9,1024,0,1024,UINT32_MAX);
        switch(n) {
            case 0: W8(state+13,2); break;
            case 1: W8(state+12,3); break;
            case 2: W32(state+32,24000); break;
            case 3: W32(state+84,1); break;
            case 4: W8(voice+172,0); break;
            case 5: W8(voice+172,17); break;
            case 6: W32(item+20,1024); break;
            case 7: W32(state+16,0); break;
            case 8: W32(state+80,0); W32(state+76,0xfffffff0u); break;
            case 9: W32(voice+20,head); break;
        }
        std::memcpy(before.data(),g_base+first,extent);
        events.clear();
        assert(!pcm::stream(voice,view,pcr,invoke,loop));
        check(before,30000+n);
        assert(events.empty());
    }
    std::puts("PASS 10 unsupported states left untouched for original processing");
}
int main() {
    std::setvbuf(stdout,nullptr,_IONBF,0);
    setup();
    rates(); transitions(); continuity(); fallbacks();
    VirtualFree(g_base,0,MEM_RELEASE);
    VirtualFree(table,0,MEM_RELEASE);
}
