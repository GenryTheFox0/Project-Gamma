// Compiled by check_mixer_pc.py with the project's original reference bodies.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <array>
#include <cassert>
#include <chrono>
#include <cstdio>
#include <random>
#include "kernel/kernel.h"
#include "mix.h"
#include "media_sound.h"
#include "mixer_pc.hpp"
#include "mixer_pc.inc"
#include "mixer_pc.graph.inc"
#include "mixer_pc.effects.inc"
#include "mixer_pc.pcm.inc"
#include "mixer_pc.direct.inc"

using namespace kernel;
using namespace gamma_mixer;
constexpr uint32_t first = 0x10000, extent = 0x10000, pcr = first, sp = 0x32000;
constexpr uint32_t effect = first+0x200, src = first+0x300, dst = first+0x400, routes = first+0x500;
constexpr uint32_t left = first+0x1000, right = first+0x3000;
constexpr uint32_t bus = first+0x5000, sink = bus+128, mixer = bus+512, groups = bus+1024;
constexpr uint32_t handle = 0x41550001;
namespace kernel {
uint8_t* g_base;
uint8_t TakeDisplayLock(uint32_t address) {
    assert(!R32(address)); W32(address, pcr); return 1;
}
void DropDisplayLock(uint32_t address, uint8_t prior) {
    assert(R32(address)==pcr && prior==1); W32(address, 0);
}
}
namespace mem {
bool IsCommitted(uint32_t va) { return va >= first && va < first+extent; }
}
namespace logx {
void Write(Level, const char*, ...) {}
}
void ppc_icall(PPCContext&, uint8_t*, uint32_t pc) { std::printf("Unexpected call %08X\n",pc); std::abort(); }
void ppc_jump_ctr(PPCContext&, uint8_t*) { std::abort(); }
[[noreturn]] void ppc_trap(PPCContext&, uint32_t, const char*) { std::abort(); }
PPC_FUNC(original_82738BA0) { std::memset(base+ctx.r[3], uint8_t(ctx.r[4]), size_t(ctx.r[5])); }
PPC_FUNC(original_82738458) { std::abort(); }
PPC_FUNC(original_828AE610) { std::abort(); }
PPC_FUNC(original_82737FD0) { std::memmove(base+uint32_t(ctx.r[3]),base+uint32_t(ctx.r[4]),uint32_t(ctx.r[5])); }
PPC_FUNC(original_828DF7E8) { std::abort(); }
uint64_t ppc_timebase() { return GetTickCount64()*50000ull; }

// ORIGINAL FUNCTIONS
// MOVIE MIX

struct Audio {
    std::array<float, 1536> before, after;
    float peak;
    unsigned calls;
} captured{};
uint32_t answer;
namespace gamma16 {
static uint32_t SubmitPacket(uint32_t id, uint32_t pcm) {
    assert(id == handle && pcm == right);
    ++captured.calls;
    if (answer) return answer;
    captured.peak = gamma_audio::decode(g_base+pcm, captured.before.data(), 256);
    captured.after = captured.before;
    gamma_media::Write(captured.after.data(), 256);
    const float matrix[] = {1,0,.7071f,0,.7071f,0, 0,1,.7071f,0,0,.7071f};
    gamma_audio::Headroom headroom;
    headroom.process(captured.after.data(), 256, matrix, 2);
    return 0;
}
}
std::array<PPCFunc*, 402> imports{};
std::vector<PPCFunc*> lookup(3401238);
constexpr uint32_t guestHook=0x82801000, guestVoice=0x82801010, voices=first+0x8000, vt=first+0x6200;
std::vector<uint32_t> calls;
uint32_t observe(uint32_t fn, uint32_t arg) {
    assert(!R32(graph+4));
    if (fn==guestHook) assert(R32(R32(mixer+296)+4)==arg);
    else {
        assert(fn==guestVoice);
        assert(R32(mixer+144+4*R8(pcr+268))==arg);
    }
    calls.push_back(arg);
    return (arg&128)?0x80004005u:0;
}
void install() {
    imports[296]=[](PPCContext& c, uint8_t*){c.r[3]=1;};
    imports[297]=[](PPCContext& c, uint8_t*){assert(c.r[3]==1); c.r[3]=2;};
    imports[231]=[](PPCContext& c, uint8_t*){TakeDisplayLock(uint32_t(c.r[3])); c.r[3]=0;};
    imports[230]=[](PPCContext& c, uint8_t*){DropDisplayLock(uint32_t(c.r[3]),1); c.r[3]=0;};
    imports[295]=[](PPCContext& c, uint8_t*){c.r[3]=gamma16::SubmitPacket(uint32_t(c.r[3]),uint32_t(c.r[4]));};
    imports[307]=[](PPCContext& c, uint8_t*){assert(c.r[3]==handle); W32(uint32_t(c.r[4]),3); c.r[3]=0;};
    imports[306]=[](PPCContext& c, uint8_t*){W32(uint32_t(c.r[4]),123+uint32_t(c.r[3])); c.r[3]=0;};
    auto add=[](uint32_t addr, PPCFunc* fn){ lookup[(addr-0x82110000u)/4]=fn; };
    add(0x828C0498,original_828C0498);
    add(0x828DD1E8,original_828DD1E8);
    add(0x828AF370,original_828AF370);
    add(0x828AEFD8,original_828AEFD8);
    add(0x828DAFF8,original_828DAFF8);
    add(0x828B8B00,original_828B8B00);
    add(0x828BEEA0,original_828BEEA0);
    add(0x828B9D28,original_828B9D28);
    add(guestHook,[](PPCContext& c,uint8_t*){c.r[3]=observe(guestHook,uint32_t(c.r[3]));});
    add(guestVoice,[](PPCContext& c,uint8_t*){c.r[3]=observe(guestVoice,uint32_t(c.r[3]));});
}
uint32_t run(PPCFunc* routine, uint32_t a, uint32_t b=0, uint32_t c=0) {
    PPCContext ctx{};
    ctx.imports = imports.data(); ctx.table = lookup.data();
    ctx.r[1]=sp; ctx.r[3]=a; ctx.r[4]=b; ctx.r[5]=c; ctx.r[13]=pcr;
    routine(ctx,g_base);
    assert(ctx.r[1]==sp && ctx.r[13]==pcr);
    return uint32_t(ctx.r[3]);
}
using State = std::array<uint8_t, extent>;
void snapshot(State& s) {std::memcpy(s.data(), g_base+first, extent);}
void restore(const State& s) {std::memcpy(g_base+first, s.data(), extent);}
void equal(const State& s, unsigned test) {
    auto* actual = g_base+first;
    if (std::memcmp(actual, s.data(), extent)) {
        unsigned i = 0;
        while (i < extent && s[i] == actual[i]) ++i;
        std::printf("FAIL case %u byte %04X wanted %02X actual %02X\n",test,i,s[i],actual[i]);
        std::exit(2);
    }
}
void format(uint32_t view, unsigned n, uint32_t samples) {
    W8(view+5,6); W32(view+8,48000);
    W8(view+13,uint8_t(n)); W32(view+16,48000);
    W32(view+20,samples);
}
void compareRoutes() {
    std::mt19937 rng(6534);
    std::uniform_real_distribution<float> floats(-2.2f,2.2f);
    unsigned tested=0;
    State before, expected;
    for(unsigned n=0;n<2560;++n){
        const bool full = n >= 2048;
        unsigned ins=1+rng()%6,outs=1+rng()%6;
        unsigned mode=n&1,entries=(n&2)?1+rng()%36:0;
        bool same=(n%13)==0;
        bool inPlace=same || n%7==0;
        if (full) { ins=outs=6; entries=36; mode=0; same=inPlace=false; }
        uint32_t destination=same?src:dst;
        format(src,ins,left);
        format(dst,outs,inPlace?left:right);
        W8(effect+16,uint8_t(entries));
        W32(effect+20,routes);
        W8(effect+25,uint8_t(1+rng()%6)); W8(effect+26,uint8_t(mode));
        for(unsigned j=0;j<entries;++j) {
            uint32_t at=routes+j*12;
            W8(at,uint8_t(rng()%(ins+1))); W8(at+1,uint8_t(rng()%(outs+1)));
            if(full && (n&1)) { W8(at,uint8_t(j/6)); W8(at+1,uint8_t(j%6)); }
            W32(at+4,std::bit_cast<uint32_t>(j%5 ? floats(rng):1.f));
            W32(at+8,std::bit_cast<uint32_t>(j%6 ? floats(rng):0.f));
        }
        for(unsigned j=0;j<packetBytes;j+=4){
            W32(left+j,std::bit_cast<uint32_t>(floats(rng)));
            W32(right+j,std::bit_cast<uint32_t>(floats(rng)));
        }
        if (n%11==0) { W32(graph,pcr); W32(graph+4,2); W32(graph+8,pcr); W8(graph+12,1); }
        snapshot(before);
        assert(run(original_828B05C0,effect,src,destination)==0);
        snapshot(expected);
        restore(before);
        if (!entries && mode && !same && inPlace) {
            assert(!GammaPcRoute(effect,src,destination,pcr));
            equal(before,n);
            if (n%11==0) std::memset(g_base+graph,0,16);
            continue;
        }
        assert(GammaPcRoute(effect,src,destination,pcr));
        equal(expected,n);
        assert(R32(graph+4)==(n%11==0?2u:0u));
        if (n%11==0) std::memset(g_base+graph,0,16);
        ++tested;
    }
    W32(src+16,24000);
    snapshot(before);
    assert(!GammaPcRoute(effect,src,dst,pcr));
    equal(before,9999);
    std::printf("PASS matrix: %u exact blocks, 1..6 inputs/outputs, unity, gain fades, alias, add/replace, guard\n",tested);
}
void compareLists() {
    State before, expected;
    for(unsigned count=0;count<=32;++count){
        W8(mixer+128, uint8_t(count)); W32(mixer+124,groups);
        for(unsigned j=0;j<=count;++j){
            auto group=j?groups+(j-1)*44:mixer+80;
            W32(group+36,123+j); W32(group+40,789-j);
        }
        snapshot(before); run(original_828BBA18,mixer); snapshot(expected);
        restore(before); swapLists(mixer,pcr);
        equal(expected,count); assert(!R32(graph+4));
    }
    std::puts("PASS list exchange: 0..32 groups");
}
void compareMaster() {
    W32(bus,masterTable); W32(bus+32,dst); W32(bus+68,sink); W32(sink,sinkTable); W32(sink+24,handle);
    format(dst,6,right);
    State before, expected;
    auto clip=std::make_shared<gamma_media::Sound>();
    for(int j=0;j<512;++j)clip->pcm.push_back(int16_t(j*61-15900));
    for(unsigned movie=0;movie<2;++movie)for(unsigned fail=0;fail<2;++fail){
        for(unsigned j=0;j<1536;++j)W32(right+4*j,std::bit_cast<uint32_t>((int(j%67)-31)*.031f));
        answer = fail?0x80004005u:0;
        gamma_media::Play(movie?clip:nullptr);
        captured={}; clip->queued=0;
        snapshot(before);
        assert(run(original_828DD508,bus)==answer);
        snapshot(expected);
        Audio baseline=captured;
        restore(before); captured={}; clip->queued=0;
        uint32_t result=123;
        assert(master(bus,result) && result==answer);
        equal(expected,movie*2+fail);
        assert(baseline.calls==1 && !std::memcmp(&baseline,&captured,sizeof(Audio)));
        assert(clip->queued==(movie&&!fail?256:0));
        if(!fail)assert(captured.peak>.5f && captured.after[0]!=0);
    }
    uint32_t result{};
    captured={};
    W32(bus+44,1); assert(!master(bus,result)); W32(bus+44,0);
    W8(bus+61,4); assert(!master(bus,result)); W8(bus+61,0);
    W8(bus+60,1); W32(bus+36,groups); W8(groups+5,1); assert(!master(bus,result)); W8(bus+60,0);
    W32(recorder,1); assert(!master(bus,result));
    assert(!captured.calls);
    std::puts("PASS sink and master: six game channels, movie replacement, headroom, queue failure, untouched fallbacks");
}
void compareGraph() {
    State before, expected;
    for(unsigned n=0;n<128;++n) {
        std::memset(g_base+mixer,0,first+extent-mixer);
        W32(0x8307dd90u,mixer);
        W32(mixer+64,bus); W32(bus+68,sink); W32(sink+24,handle);
        const auto lane=(n/2)%6;
        W8(pcr+268,uint8_t(lane)); W32(mixer+304,n&1); W32(mixer+308+4*lane,n&1);
        W32(mixer+124,groups); W8(mixer+128,uint8_t(n%8));
        W32(vt+68,guestVoice);
        for(unsigned j=0;j<16;++j) if ((j+n)%3) {
            W32(mixer+168+j*8,guestHook); W32(mixer+172+j*8,j+100);
        }
        for(unsigned j=0;j<=n%8;++j){
            auto group=j?groups+(j-1)*44:mixer+80;
            auto pending=first+0x6400+j*64,done=pending+32;
            W32(group+36,pending); W32(group+40,done);
            W32(pending,pending); W32(pending+4,pending); W32(pending+8,12);
            W32(done,done); W32(done+4,done); W32(done+8,(n&4)?24:12);
            for(unsigned k=0;k<(n+j)%11;++k) {
                auto voice=voices+j*2048+k*128,link=voice+12,tail=R32(pending+4);
                W32(voice,vt);
                W32(link,pending); W32(link+4,tail); W32(tail,link); W32(pending+4,link);
            }
        }
        snapshot(before);
        calls.clear(); W32(0x8307dd98u,0);
        run(original_828BBB88,mixer,1);
        auto trace=calls; auto completed=R32(0x8307dd98u);
        snapshot(expected); restore(before);
        calls.clear(); W32(0x8307dd98u,0);
        auto volume=[](uint32_t h, uint32_t m) {
            assert(h==handle); W32(m+140,3); W32(m+132,123); W32(m+136,124);
        };
        assert(runGraph(mixer,pcr,observe,volume));
        equal(expected,n);
        assert(calls==trace && R32(0x8307dd98u)==completed);
        W32(mixer+304,2); calls.clear();
        assert(!runGraph(mixer,pcr,observe,volume) && calls.empty());
    }
    std::puts("PASS graph: 128 schedules, 6 lanes, pre/post callbacks, voice order, category changes, success counters");
}
constexpr uint32_t guestEffect=0x82801020, guestOutput=0x82801030;
std::vector<std::array<uint32_t,3>> connections;
unsigned failure;
uint32_t logProcessor(uint32_t obj, uint32_t in, uint32_t out) {
    connections.push_back({obj,in,out});
    return connections.size()==failure?0x80004005u:123;
}
void compareEffects() {
    auto add=[](uint32_t address,PPCFunc* call){ lookup[(address-0x82110000u)/4]=call; };
    add(guestEffect,[](PPCContext& c,uint8_t*){c.r[3]=logProcessor(uint32_t(c.r[3]),uint32_t(c.r[4]),uint32_t(c.r[5]));});
    add(guestOutput,[](PPCContext& c,uint8_t*){c.r[3]=R32(uint32_t(c.r[3])+32);});
    add(0x828BEE80,original_828BEE80);
    add(0x828B05C0,original_828B05C0);
    auto deliver=[](uint32_t fn, std::initializer_list<uint32_t> args)->uint32_t {
        auto p=args.begin();
        if (fn==guestOutput) return R32(p[0]+32);
        assert(fn==guestEffect && args.size()==3);
        return logProcessor(p[0],p[1],p[2]);
    };
    constexpr auto slot=first+0x4400, inserts=first+0x4500, sends=first+0x4600;
    constexpr auto object=first+0x4700, target=first+0x4900, table=first+0x6000;
    State before, expected;
    W32(0x8307dd90u,mixer);
    for(unsigned n=0;n<512;++n) {
        const unsigned lane=n%6;
        W8(pcr+268,uint8_t(lane));
        W32(mixer+12+lane*8,src);
        W32(mixer+16+lane*8,dst);
        W32(slot,n%3==0?0:n%3==1?src:dst);
        W32(bus+36,inserts); W8(bus+60,uint8_t(n%11));
        W32(bus+72,sends); W8(bus+69,uint8_t(n%7));
        W32(table+24,guestEffect);
        failure=(n/2)%12;
        for(unsigned j=0;j<12;++j) {
            W32(object+j*16,table);
            W32(inserts+j*8,object+j*16);
            W8(inserts+j*8+5,uint8_t((n+j)%4!=0));
            W8(inserts+j*8+6,uint8_t((n+j)%7+1));
        }
        for(unsigned j=0;j<6;++j) {
            const auto vtable=table+128*(j+1);
            W32(sends+12*j,target+64*j); W32(sends+12*j+4,object+j*16);
            W32(target+64*j,vtable); W32(target+64*j+32,src+4*j);
            W32(vtable+72,(n+j)%3==0?0x828C0498:(n+j)%3==1?0x828BEE80:guestOutput);
        }
        snapshot(before);
        connections.clear();
        bool withSends=n&1;
        auto answer=run(withSends?original_828DE960:original_828DFCC0,bus,slot);
        auto trace=connections; snapshot(expected);
        restore(before); connections.clear();
        assert(effects(bus,slot,pcr,withSends,deliver)==answer);
        assert(connections==trace); equal(expected,n);
    }
    // A real 6x6 matrix as the send processor. Only the original calls into
    // the translated body. The new path must resolve the Windows DSP itself.
    W32(slot,src); W8(bus+60,0); W8(bus+69,1);
    W32(target+32,dst); W32(table+128+72,0x828C0498);
    W32(sends+4,effect); W32(effect,table); W32(table+24,0x828B05C0);
    W32(effect+20,routes); W8(effect+16,36); W8(effect+26,0);
    format(src,6,left); format(dst,6,right);
    for(unsigned i=0;i<36;++i) {
        auto at=routes+12*i;
        W8(at,uint8_t(i/6)); W8(at+1,uint8_t(i%6));
        W32(at+4,std::bit_cast<uint32_t>(.12f)); W32(at+8,std::bit_cast<uint32_t>(.4f));
    }
    for(unsigned i=0;i<packetBytes;i+=4)W32(left+i,std::bit_cast<uint32_t>((int(i%27)-8)*.04f));
    snapshot(before); assert(run(original_828DE960,bus,slot)==0);
    snapshot(expected); restore(before);
    assert(!effects(bus,slot,pcr,true,deliver)); equal(expected,512);
    std::puts("PASS effects: 512 chains, all 7 directions, disabled slots, bank swaps, early errors, 6x6 DSP send");
}
void comparePcm() {
    constexpr unsigned state=first+0x1000, input=first+0x2000, output=first+0x6000;
    std::mt19937 rng(481024);
    State before, expected;
    for (unsigned n=0; n<2048; ++n) {
        unsigned cursor = n<1024 ? (n%4)*256 : rng()%48;
        unsigned length = n<1024 ? 1024 : cursor+1+rng()%512;
        unsigned written = n<1024 ? 0 : rng()%256;
        std::memset(g_base+state,0,96);
        std::memset(g_base+output,0x55,packetBytes);
        W32(state,input); W32(state+4,length); W32(state+8,cursor);
        W8(state+12,1); W8(state+13,6); W32(state+16,48000);
        W32(state+20,output); W32(state+24,256); W32(state+28,written); W32(state+32,48000);
        W32(state+36,std::bit_cast<uint32_t>(n<512?1.f:float(rng()%173)/142.f));
        W32(state+40,std::bit_cast<uint32_t>(n<512?1.f:float(rng()%191)/121.f));
        W32(state+44,0x3f800000); W32(state+48,n>=1024 && (n&1)?0xbf800000u:0);
        W32(state+76,0x828daff8);
        for(unsigned j=0;j<6;++j) W32(state+52+j*4,std::bit_cast<uint32_t>(float(int(rng()%13)-7)*.087f));
        for(unsigned j=0;j<length*6;++j) W16(input+2*j,uint16_t(rng()));
        snapshot(before);
        auto consumed=run(original_828CA5A8,state);
        snapshot(expected); restore(before);
        uint32_t actual;
        assert(pcm::process(state,actual));
        if (actual!=consumed) {
            std::printf("FAIL read cursor %u input=%u start=%u written=%u got=%u expected=%u\n",n,length,cursor,written,actual,consumed);
            std::exit(2);
        }
        equal(expected,n);
    }
    W32(state+44,0x3f000000);
    uint32_t count=0;
    snapshot(before); assert(!pcm::process(state,count)); equal(before,999);
    std::puts("PASS PCM16: 2048 exact 6-channel packets, 1024/256 boundaries, short reads, fades, history and cursors");
}
void rotatePacket(uint32_t record) {
    const uint32_t head=effect+20, link=record+40;
    assert(R32(head)==link && !R32(graph+4));
    const auto next=R32(link),tail=R32(head+4);
    W32(head,next); W32(next+4,head);
    W32(tail,link); W32(link+4,tail); W32(link,head); W32(head+4,link);
    W8(record+117,0);
    calls.push_back(record);
}
void compareStream() {
    constexpr auto state=effect+184, head=effect+20, item=first+0x2000, input=first+0x3000;
    constexpr auto output=first+0x7000, callback=0x82801040;
    auto complete=[](uint32_t object, uint32_t record) {
        assert(object==effect+16 && record==item);
        assert(!R32(graph+4));
        calls.push_back(record);
        auto next=R32(record+40);
        W32(head,next); W32(next+4,head);
    };
    lookup[(callback-0x82110000)/4]=[](PPCContext& c,uint8_t*) {
        if (!(c.r[3]==effect+16 && c.r[4]==item && !c.r[5] && !R32(graph+4))) {
            std::fprintf(stderr,"callback %llX %llX %llX depth %u\n",c.r[3],c.r[4],c.r[5],R32(graph+4));
            std::exit(2);
        }
        calls.push_back(uint32_t(c.r[4]));
        auto next=R32(item+40);
        W32(head,next); W32(next+4,head); c.r[3]=0;
    };
    auto invoke=[&](uint32_t fn, std::initializer_list<uint32_t> args)->uint32_t {
        assert(fn==callback && args.size()==3 && !args.begin()[2]);
        complete(args.begin()[0],args.begin()[1]);
        return 0;
    };
    auto loop=[](uint32_t,uint32_t,uint32_t){std::abort();};
    std::mt19937 rng(168);
    State before, expected;
    for(unsigned n=0;n<512;++n) {
        std::memset(g_base+first,0,extent);
        for(unsigned j=0;j<1024*6;++j) W16(input+2*j,uint16_t(rng()));
        format(dst,6,output);
        W32(effect+16,vt); W32(vt+92,callback);
        W32(head,item+40); W32(head+4,item+128+40); W32(head+8,40);
        for(auto record:{item,item+128}) {
            W32(record+8,input); W32(record+32,1024);
            W32(record+40,record==item?item+128+40:head);
            W32(record+44,record==item?head:item+40);
        }
        W8(effect+56,6); W8(effect+172,9);
        unsigned cursor=n<256?(n%4)*256:rng()%1024;
        W8(item+117,uint8_t(n%2)); W32(item+28,cursor);
        W32(effect+120,cursor); W32(effect+272,n%5==1 && !(n%2));
        W8(state+12,1); W8(state+13,6); W32(state+16,48000); W32(state+32,48000);
        W32(state+36,std::bit_cast<uint32_t>(n<256?1.f:float(rng()%157)/156.f));
        W32(state+40,std::bit_cast<uint32_t>(n<256?1.f:float(rng()%120)/121.f));
        W32(state+44,0x3f800000); W32(state+76,0x828daff8);
        snapshot(before); calls.clear(); W32(0x8307ddb0,0);
        assert(!run(original_828B9D28,effect,0,dst));
        auto trace=calls; assert(R32(0x8307ddb0)==1);
        snapshot(expected); restore(before); calls.clear(); W32(0x8307ddb0,0);
        assert(pcm::stream(effect,dst,pcr,invoke,loop));
        equal(expected,n); assert(calls==trace && R32(0x8307ddb0)==1);
    }
    W8(effect+172,11);
    snapshot(before); assert(!pcm::stream(effect,dst,pcr,invoke,loop)); equal(before,512);
    std::puts("PASS PCM voice: 512 streaming calls, callbacks, block handoff, restart positions, output and progress");
    // Recycle two different synthetic source packets for 1,048,576 frames
    // without resetting history. Compare each handoff, frame and cursor.
    W8(effect+172,9); W32(effect+120,0); W32(effect+168,0); W32(effect+272,0);
    W32(head,item+40); W32(head+4,item+128+40);
    W32(state+48,0); W32(state+36,0x3f800000);
    for (auto record:{item,item+128}) {
        auto source = record==item ? input : first+0x9000;
        W32(record+8,source); W32(record+28,0); W8(record+117,0);
        W32(record+40,record==item?item+128+40:head);
        W32(record+44,record==item?head:item+40);
        for(unsigned j=0;j<1024*6;++j) W16(source+2*j,uint16_t(rng()));
    }
    lookup[(callback-0x82110000)/4]=[](PPCContext& c,uint8_t*) {
        assert(c.r[3]==effect+16 && !c.r[5]);
        rotatePacket(uint32_t(c.r[4])); c.r[3]=0;
    };
    auto recycle=[](uint32_t fn, std::initializer_list<uint32_t> args)->uint32_t {
        assert(fn==callback && args.size()==3 && !args.begin()[2]);
        rotatePacket(args.begin()[1]);
        return 0;
    };
    unsigned transitions=0;
    for (unsigned n=0;n<4096;++n) {
        const float volume=n%17 ? 1.f : .37f;
        W32(state+40,std::bit_cast<uint32_t>(volume));
        snapshot(before); calls.clear();
        assert(run(original_828B9D28,effect,0,dst)==0);
        auto trace=calls;
        snapshot(expected); restore(before); calls.clear();
        assert(pcm::stream(effect,dst,pcr,recycle,loop)); equal(expected,n);
        assert(calls==trace && R32(state+28)==256);
        transitions+=unsigned(calls.size());
    }
    assert(transitions==1024);
    std::printf("PASS continuous PCM: 1048576 frames, %u handoffs, six channels, no drift\n",transitions);
    // The active Windows QA player's source is one perpetually recycled
    // 1024-frame buffer, with no loop callback. Refresh each quarter in place.
    W32(head,item+40); W32(head+4,item+40); W32(item+40,head); W32(item+44,head);
    W32(item+16,UINT32_MAX); W32(item+20,0); W32(item+24,1024); W8(item+117,1);
    W32(effect+120,0); W32(effect+168,0); W32(effect+180,0);
    W32(state+48,0); W32(state+36,0x3f800000); W32(state+40,0x3f800000);
    unsigned wraps=0;
    for (unsigned n=0;n<8192;++n) {
        uint32_t feed=input+(n%4)*256*12;
        for(unsigned j=0;j<256*6;++j) W16(feed+2*j,uint16_t(rng()));
        snapshot(before); calls.clear();
        assert(!run(original_828B9D28,effect,0,dst) && calls.empty());
        snapshot(expected); restore(before);
        assert(pcm::stream(effect,dst,pcr,recycle,loop)); equal(expected,n);
        assert(calls.empty() && R32(state+28)==256 && R32(item+16)==UINT32_MAX);
        assert(R32(effect+120)==((n+1)*256)%1024);
        if (!R32(effect+120)) ++wraps;
    }
    assert(wraps==2048);
    std::printf("PASS active 1024-frame PCM ring: 2097152 frames, %u wraps, fresh input, exact state and audio\n",wraps);
}
void compareDirect() {
    // Continue the active ring through all of 828DED58 and its one matrix
    // destination. No C++ test callback should be used by the direct path.
    constexpr uint32_t voice=first+0x9000, masterBus=voice+512, owner=voice+1024;
    std::memset(g_base+voice,0,first+extent-voice);
    constexpr uint32_t send=voice+1536, matrix=voice+2048, data=voice+2304, buffer=first+0xC000;
    auto unexpected=[](uint32_t fn,std::initializer_list<uint32_t>)->uint32_t{
        std::fprintf(stderr,"Unexpected direct DSP %08X\n",fn); std::exit(2);
    };
    auto loop=[](uint32_t,uint32_t,uint32_t){std::abort();};
    W8(pcr+268,4); W32(0x8307dd90u,owner); W32(owner+64,masterBus); W32(owner+12+32,dst);
    W32(voice,0x82092D30u); W32(voice+44,0); W8(voice+60,0); W8(voice+61,1);
    W8(voice+69,1); W32(voice+72,send); W32(voice+76,effect); W8(voice+81,1); W8(voice+82,4);
    W32(effect,0x82092C58u); W32(send,masterBus); W32(send+4,matrix);
    W32(matrix,0x82092890u); W8(matrix+16,36); W32(matrix+20,data); W8(matrix+26,0);
    constexpr uint32_t masterView=first+0xb000;
    W32(masterBus,masterTable); W32(masterBus+32,masterView); format(masterView,6,buffer);
    W32(0x831009f8u,first+0xBD00); W32(first+0xBD00,0);
    std::mt19937 rng(36);
    State before, expected;
    std::array<double,1024> originalUs, nativeUs;
    for (unsigned n=0;n<1024;++n) {
        std::memset(g_base+buffer,0,packetBytes);
        for(unsigned j=0;j<36;++j) {
            W8(data+j*12,uint8_t(j/6)); W8(data+j*12+1,uint8_t(j%6));
            W32(data+j*12+8,std::bit_cast<uint32_t>(float(rng()%44)/53.f));
        }
        snapshot(before);
        std::array<uint8_t,56> stats{};
        for(unsigned pass=0;pass<2;++pass) {
            // Alternate order. Timing excludes test data preparation and
            // byte comparisons. This covers one voice, not total game FPS.
            const bool native=(n+pass)%2;
            restore(before);
            std::memset(g_base+0x8307dd98u,0,56);
            const auto start=std::chrono::steady_clock::now();
            if (native) {
                uint32_t result=1;
                assert(directVoice(owner,voice,pcr,unexpected,loop,result) && result==0);
                assert(publishCounters());
            } else {
                assert(!run(original_828DED58,voice));
                run(original_828C0920,0);
            }
            auto duration=std::chrono::steady_clock::now()-start;
            (native?nativeUs:originalUs)[n]=std::chrono::duration<double,std::micro>(duration).count();
            if (!pass) {
                snapshot(expected);
                std::memcpy(stats.data(),g_base+0x8307dd98u,56);
            } else {
                assert(!std::memcmp(stats.data(),g_base+0x8307dd98u,56));
                equal(expected,n);
            }
        }
    }
    std::sort(originalUs.begin(), originalUs.end());
    std::sort(nativeUs.begin(), nativeUs.end());
    std::printf("Synthetic ring -> 36 routes -> master + counters, median/p90 us: original %.2f/%.2f Windows %.2f/%.2f\n",
                originalUs[512],originalUs[921],nativeUs[512],nativeUs[921]);
    W32(first+0xBD00,1);
    assert(!publishCounters());
    W32(first+0x2000+16,0);
    uint32_t result=1;
    snapshot(before); assert(!directVoice(owner,voice,pcr,unexpected,loop,result)); equal(before,998);
    W32(first+0x2000+16,UINT32_MAX);
    W32(voice+44,1);
    snapshot(before); assert(!directVoice(owner,voice,pcr,unexpected,loop,result)); equal(before,999);
    std::puts("PASS direct voice and counters: 1024 calls, full ring -> matrix -> master, no guest callback");
}
int main() {
    std::setvbuf(stdout,nullptr,_IONBF,0);
    g_base=static_cast<uint8_t*>(VirtualAlloc(nullptr,0x100000000ull,MEM_RESERVE,PAGE_NOACCESS));
    assert(g_base);
    for(auto at:{0x10000u,0x20000u,0x30000u,0x82000000u,0x82040000u,0x82050000u,0x82080000u,0x82090000u,0x82e40000u,0x83070000u,0x83100000u})
        assert(VirtualAlloc(g_base+at,65536,MEM_COMMIT,PAGE_READWRITE));
    // TITLE CONSTANTS
    install();
    compareRoutes(); compareLists(); compareMaster(); compareGraph(); compareEffects(); comparePcm(); compareStream(); compareDirect();
    VirtualFree(g_base,0,MEM_RELEASE);
}
