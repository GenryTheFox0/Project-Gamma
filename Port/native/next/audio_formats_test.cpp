// Test only the PCM interfaces. The decoder, file reader and audio device
// are never opened. Any unexpected request for actual compressed input fails.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <array>
#include <cassert>
#include <cstdio>
#include <random>
#include <vector>
#include "mix.h"
#include "kernel/exports.h"
constexpr uint32_t first=0x10000, extent=0x20000, driver=first+64, owner=first+1024;
constexpr uint32_t destination=first+0x8000, baseRing=first+0x4000, sp=0x3f000;
constexpr uint32_t bufferSize=first+512, cursorOut=first+516;
namespace kernel {
uint8_t* g_base;
ExportFn api[600]{};
void RegisterExport(Library lib,uint32_t ordinal,ExportFn fn) {
    assert(lib==Library::Kernel && ordinal<600);
    api[ordinal]=fn;
}
}
namespace mem {
bool IsCommitted(uint32_t address){return address>=first && address<first+extent;}
uint32_t AllocSystem(uint32_t,uint32_t){std::abort();}
void FreeSystem(uint32_t){std::abort();}
uint32_t VirtualFromPhysical(uint32_t){std::abort();}
}
namespace logx { void Write(Level,const char*,...) {} }

// INSTALLED INTERFACES

namespace audio {
struct XmaDecoder::Impl {};
XmaDecoder::XmaDecoder(uint32_t,uint32_t) {}
XmaDecoder::~XmaDecoder()=default;
void XmaDecoder::Packet(const uint8_t*,std::vector<int16_t>&){std::abort();}
void XmaDecoder::Jump(){std::abort();}
}
namespace kernel {
// ORIGINAL WRITER
}
using namespace kernel;
using namespace gamma_formats;
std::mt19937 rng(6534);
unsigned offset,amount,requests;
std::array<PPCFunc*,300> imports;
PPC_FUNC(sub_8278EB80) { std::abort(); }
PPC_FUNC(__imp__sub_8278ED28) { std::abort(); }
PPC_FUNC(sub_8278E3B0) { std::abort(); }
PPC_FUNC(local_sub_82738BA0) { std::abort(); }
PPC_FUNC(sub_827A9D88) {
    // The test feeds the same completed output region into both readers.
    W32(uint32_t(ctx.r[5]),offset);
    W32(uint32_t(ctx.r[6]),amount);
    ctx.r[3]=0;
}
PPC_FUNC(__imp__sub_82737FD0) {
    std::memcpy(base+uint32_t(ctx.r[3]),base+uint32_t(ctx.r[4]),uint32_t(ctx.r[5]));
}
// original query
// native query
// original read
// native read

auto call(PPCFunc* routine,bool query) {
    PPCContext ctx{};
    ctx.imports=imports.data();
    ctx.r[1]=sp;ctx.r[3]=driver;ctx.r[4]=query?0:destination;
    ctx.r[5]=cursorOut;ctx.r[6]=bufferSize;
    routine(ctx,g_base);
    assert(ctx.r[1]==sp);
    return uint32_t(ctx.r[3]);
}
using Area=std::array<uint8_t,extent>;
void save(Area& area) { std::memcpy(area.data(),g_base+first,extent); }
void restore(const Area& area) { std::memcpy(g_base+first,area.data(),extent); }
void verify(const Area& expected) {
    assert(!std::memcmp(expected.data(),g_base+first,extent));
}
void endpoint() {
    std::array<uint8_t,6160> planes;
    std::array<float,1540> expected,actual;
    for(unsigned n=0;n<1024;++n) {
        auto* p=planes.data()+n%16;
        for(unsigned j=0;j<1536;++j) {
            const uint32_t bits=n<512?rng():std::bit_cast<uint32_t>(float(int(rng()%65536)-32768)/25000.f);
            ppc_st32(p+j*4,bits);
        }
        for(auto special:{0x7f800000u,0xff800000u,0x80000000u,0x7fc00001u,0x7f800001u,0x00000001u})
            ppc_st32(p+4*(rng()%1536),special);
        expected.fill(-9.f);actual=expected;
        const auto oldPeak=gamma_audio::decode(p,expected.data()+1,256);
        const auto newPeak=unpack51(p,actual.data()+1);
        assert(!std::memcmp(expected.data(),actual.data(),sizeof(expected)));
        assert(std::bit_cast<uint32_t>(oldPeak)==std::bit_cast<uint32_t>(newPeak));
    }
    std::puts("PASS 1024 x 5.1 packets, FL FR C LFE BL BR, finite and exceptional values, peak and guards");
}
void writers() {
    Area before,expected;
    unsigned tests=0;
    for(unsigned channels:{1,2})for(unsigned blocks:{3,5,8,11})for(unsigned write=0;write<blocks;write++)
        for(unsigned read=0;read<blocks;read++) {
            Context a,b;
            std::vector<int16_t> pcm(128*channels*(1+rng()%12)+13);
            for(auto& v:pcm) v=int16_t(rng());
            for(auto* c:{&a,&b}) {
                c->decoder=std::make_unique<audio::XmaDecoder>(48000,channels);
                c->pcm=pcm; c->pcm_at=5;
                c->channels=channels;c->output=baseRing;c->blocks=blocks;
                c->write=write;c->read=read;c->enabled=true;c->output_valid=true;
            }
            std::memset(g_base+baseRing-16,0x6a,blocks*256+32);
            save(before); originalRun(a); save(expected);
            restore(before); Run(b); verify(expected);
            assert(a.write==b.write && a.read==b.read && a.output_valid==b.output_valid &&
                   a.pcm_at==b.pcm_at && a.pcm==b.pcm);
            ++tests;
        }
    std::printf("PASS XMA writer, %u mono/stereo ring states, wrapped blocks, pending PCM and offsets\n",tests);
}
void readers() {
    for(unsigned n:{209,212}) imports[n]=[](PPCContext& c,uint8_t*){c.r[3]=0;};
    W32(driver+228,owner);
    for(unsigned j=0;j<3;++j) {
        W32(owner+36+4*j,baseRing+j*ringBytes);
        for(unsigned i=0;i<ringBytes;++i)W8(baseRing+j*ringBytes+i,uint8_t(rng()));
    }
    Area before,expected;
    unsigned cases=0;
    for (unsigned streams=1;streams<=3;++streams)
        for(offset=0;offset<ringBytes;offset+=256)for(amount=0;amount<=ringBytes;amount+=256) {
            W32(driver+220,streams);
            std::memset(g_base+destination-16,0xea,3*ringBytes+32);
            save(before);
            assert(!call(original_read,false));
            save(expected); restore(before);
            assert(!call(native_read,false)); verify(expected);
            assert(R32(bufferSize)==amount*streams);
            ++cases;
        }
    save(before);
    assert(!GammaXmaCopyLane(3,3,owner,destination,0,256));
    assert(!GammaXmaCopyLane(2,0,owner,destination,1792,512));
    assert(!GammaXmaCopyLane(1,0,owner,baseRing+32,0,256));
    assert(!GammaXmaCopyLane(1,0,owner,0xffffff00u,0,512));
    assert(!GammaXmaCopyLane(1,0,owner,first+extent-16,0,512));
    assert(!GammaXmaCopyLane(1,0,owner,owner,0,512));
    verify(before);
    std::printf("PASS 827AAC40: %u exact transfers, 1..3 streams, wraps and original fallback, invalid spans untouched\n",cases);
}
void positions() {
    const uint32_t handle=0x500;
    auto& c=*g_contexts.emplace(handle,std::make_unique<Context>()).first->second;
    c.decoder=std::make_unique<audio::XmaDecoder>(48000,2);
    c.blocks=8;c.channels=2;c.output=baseRing;
    W32(driver+220,1);W32(driver+228,owner);W32(owner,handle);
    imports[222]=imports[220]=[](PPCContext& c,uint8_t*){c.r[3]=1;};
    imports[210]=api[0x22C]; imports[214]=api[0x22A];
    imports[218]=[](PPCContext& c,uint8_t* b){++requests;api[0x238](c,b);};
    imports[217]=[](PPCContext& c,uint8_t* b){++requests;api[0x22B](c,b);};
    imports[216]=[](PPCContext& c,uint8_t* b){++requests;api[0x229](c,b);};
    imports[215]=[](PPCContext& c,uint8_t* b){++requests;api[0x22D](c,b);};
    Area before,expected;
    unsigned cases=0;
    for(unsigned enabled:{0,1})for(unsigned valid:{0,1})for(unsigned read=0;read<8;++read)
        for(unsigned write=0;write<8;++write) {
            c.packet=rng()%512;c.bit=rng()%16384;
            auto init=[&](){c.read=read;c.write=write;c.enabled=enabled;c.output_valid=valid;requests=0;};
            init(); save(before);
            const auto code=call(original_query,true);
            assert(requests==4);
            const uint32_t originalRead=c.read, originalWrite=c.write;
            const bool originalValid=c.output_valid;
            save(expected); restore(before); init();
            assert(code==call(native_query,true));
            verify(expected);
            assert(requests==(enabled?4u:0u) && originalRead==c.read && originalWrite==c.write && originalValid==c.output_valid);
            ++cases;
        }
    uint64_t a=1,b=2,d=3,e=4;
    assert(!GammaXmaPositions(0,&a,&b,&d,&e) && a==1 && b==2 && d==3 && e==4);
    std::printf("PASS 827A9D88: %u snapshots, disabled 4->1 locks, active driver retains its four queries\n",cases);
}
int main() {
    assert(GetPriorityClass(GetCurrentProcess())==IDLE_PRIORITY_CLASS);
    std::setvbuf(stdout,nullptr,_IONBF,0);
    g_base=static_cast<uint8_t*>(VirtualAlloc(nullptr,0x40000,MEM_RESERVE|MEM_COMMIT,PAGE_READWRITE));
    assert(g_base);
    endpoint(); writers(); readers(); positions();
    VirtualFree(g_base,0,MEM_RELEASE);
}
