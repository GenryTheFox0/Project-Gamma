// Isolated differential probe. The generated US display and D3D entry
// bodies run as built. A recorder replaces the last GPU/Win32 handoff.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <algorithm>
#include <array>
#include <bit>
#include <cassert>
#include <cstdio>
#include <random>
#include "app/app.h"
#include "kernel/exports.h"
#include "gpu/state.h"
#include "xdk/hle.h"
#include "xdk/xex_guest_runtime_api.h"
#include "xdk/eor_engine_index_allocation.h"
#include "xdk/hulk_6534_indexed_up.h"
#undef LOGR
#define LOGR(...) ((void)0)

using namespace kernel;
std::vector<uint32_t> events;
template<class... Args> void emit(Args... xs){(events.push_back(uint32_t(xs)),...);}
std::array<uint8_t,1<<20> space{};
std::array<PPCFunc*,1024> handlers{};
unsigned clocks=0,displayLocks=0,callbacks=0;
namespace kernel {
uint8_t* g_base=space.data();
void RegisterExport(Library lib,uint32_t ordinal,ExportFn fn){
    assert(lib==Library::Kernel && !handlers.at(ordinal));handlers[ordinal]=fn;
}
uint32_t RegisterData(Library,uint32_t n,uint32_t){return n;}
void StartHostThread(const char*,std::function<void(PPCContext&)>) {++clocks;}
uint8_t TakeDisplayLock(uint32_t p){assert(!displayLocks);++displayLocks;return 7;}
void DropDisplayLock(uint32_t p,uint8_t l){assert(displayLocks==1&&l==7);--displayLocks;}
uint64_t CallGuest(PPCContext&,uint32_t fn,const uint32_t* args,size_t n){
    assert(n==1 && fn==0x1234 && displayLocks==1);++callbacks;
    emit(R32(args[0]),R32(args[0]+4),R32(args[0]+8));return 0;
}
}
PPC_HOST_API uint64_t ppc_timebase(){return 0x76543210;}
namespace mem {
uint8_t* Base(){return kernel::g_base;}
bool IsCommitted(uint32_t p){return p<space.size();}
}
namespace app {
bool wide=false;
bool Widescreen(){return wide;}
void WaitWhileUnfocused(){emit(30);}
void SplashFirstFrame(){emit(31);}
void HandoverSwap(){emit(32);}
void Pace(){emit(34);}
}
namespace hulk::xex6534 {
int32_t DispatchSourceCall(uint32_t,PPCContext&,uint8_t*){return HULK_XEX_BRIDGE_CAPTURE_DISABLED;}
struct Service{bool Enabled(){return false;}} g_host_services;
}
namespace gpu {std::atomic<bool> g_capture{false};[[noreturn]] void NoRenderer(){std::abort();}}
bool g_g3_qa=false;
std::atomic<unsigned> g_dbg_draws{},g_dbg_clears{},g_dbg_resolves{};
constexpr uint32_t kDevIndices=XDK_Device_IndexBuffer;
bool HulkShaderRange(uint64_t a,uint64_t n){return a&&a<space.size()&&n<=space.size()-a;}
gpu::Rect ReadRect(uint32_t p){
    return {int32_t(R32(p)),int32_t(R32(p+4)),int32_t(R32(p+8)),int32_t(R32(p+12))};
}
void rect(const gpu::Rect* p){
    if(p)emit(1,p->x1,p->y1,p->x2,p->y2);
    else emit(0);
}
std::mutex g_lock;
bool busy=false;
bool InlineOpen(uint32_t){return busy;}
uint32_t RoomFor(uint32_t,uint32_t size){return size<=65536?0x80000:0;}
void Draw(uint32_t dev,const gpu::DrawArgs& d,uint32_t data=0,uint32_t bytes=0,uint32_t stride=0){
    emit(1,dev,d.prim,d.count,d.start,d.base_vertex,d.index32,d.index_endian,
         d.indices?d.indices-g_base:0,data,bytes,stride);
}
void StartInline(uint32_t dev,const gpu::DrawArgs& d,uint32_t data,uint32_t bytes,uint32_t stride){
    emit(2);Draw(dev,d,data,bytes,stride);
}
void ClearBound(uint32_t dev,uint32_t flags,uint32_t colour,float z,uint32_t stencil,const gpu::Rect* p){
    emit(3,dev,flags,colour,std::bit_cast<uint32_t>(z),stencil);rect(p);
}
struct Sink {void Present(const uint32_t* f){emit(33,f[0],f[1],f[2],f[3],f[4],f[5]);}} sink;
Sink* Backend(){return &sink;}
void UseCpuFences(uint32_t dev){emit(29,dev);}
bool VerticesEnded(uint32_t){return false;}
void FlushVertices(uint32_t){}
uint32_t ProbePhysical(uint32_t p){return p&0x1fffffffu;}
void GammaRingCheckpoint(uint32_t){}
template<class T> void ResolveTo(uint32_t dev,const T& c){
    emit(4,dev,c.flags,c.tex,c.dst_x,c.dst_y,c.face,c.color,std::bit_cast<uint32_t>(c.z),c.stencil);
    rect(c.rect);
}
// SERVICES
// ENTRIES
int main(int argc,char** argv){
    assert(argc==3);
    const bool byAddress=argv[2][0]=='1';
    PPCContext ctx{};ctx.r[1]=0x90000;
    auto* base=g_base;
    const uint32_t dev=0x10000,ib=0x20000,front=0x30000;
    for(unsigned w=0;w<2;++w){
        app::wide=w;
        for(auto address:addresses){
            auto ordinal=address.ordinal;
            auto fn=byAddress?handlers.at(ordinal):address.entry;
            assert(fn);
            std::memset(base+0x8000,0x55,0x100);
            ctx.r[3]=0x8010;ctx.r[4]=0x80a0;
            if(ordinal==0x1D5){ctx.r[3]=0x82884ef8u;ctx.r[4]=dev;}
            fn(ctx,base);
            emit(ordinal,ctx.r[3]);
            for(unsigned i=0;i<256;i+=4)emit(R32(0x8000+i));
        }
    }
    assert(clocks==1 && pcPresentation.load()==((uint64_t(0x82884ef8u)<<32)|dev));
    W32(dev+16544,0x1234);W32(dev+10900,0x48000);W32(0x48004,1);
    W32(dev+16700,15);W32(dev+16704,18);
    W32(dev+16572+15*8,0x80000);W32(dev+16572+15*8+4,1);
    W32(dev+16572+4,2);W32(dev+16572+12,3);
    for(unsigned i=1;i<=3;++i){
        WindowsFrameTick(ctx,dev);
        assert(R32(dev+16700)==15+i && R32(dev+16568)==i && R32(dev+16548)==i);
        assert(R32(0x48004)==unsigned(i==1) && callbacks==i && !displayLocks);
    }
    ctx.r[3]=ctx.r[4]=0;
    handlers.at(0x1D5)(ctx,base);
    assert(!pcPresentation.load());
    W32(dev+kDevIndices,ib);W32(ib+24,0x40000);W32(ib+28,16384);
    std::mt19937 gen(6534);
    for(unsigned i=0;i<4096;++i){
        for(unsigned j=0;j<6;++j)W32(front+XDK_Texture_FetchConstant+j*4,gen());
        W32(ib,(i&7)<<29);busy=(i%11)==0;
        auto invoke=[&](PPCFunc* call,std::initializer_list<uint32_t> args){
            unsigned r=3;for(uint32_t a:args)ctx.r[r++]=0xabc0000000000000ull|a;
            call(ctx,base);emit(ctx.r[3]);
        };
        auto rand32=[&]{return uint32_t(gen());};
        const auto count=(i%13?i%503:0);
        ctx.f[1]=double(rand32())/4294967295.0;
        W32(uint32_t(ctx.r[1])+92,rand32());
        for(unsigned j=0;j<6;++j)W32(0x70000+j*4,rand32());
        invoke(sub_8288DF30,{dev,4,i,count});
        invoke(sub_8288E318,{dev,4,0u-i,i%5?i:0xFFFFFFFFu,count});
        invoke(sub_8288D908,{dev,6,count,0x60000,i%7?12u:0xffffffffu});
        invoke(sub_82888C40,{dev,rand32(),i%2?0x70000u:0u,rand32(),0,rand32()});
        invoke(sub_828897F8,{dev,rand32(),i%2?0x70000u:0u,rand32(),i%3?0x70010u:0u,0,rand32(),rand32()});
        invoke(sub_8288D458,{dev,6,count,i%7?24u:0xffffffffu});
        invoke(sub_82880778,{dev,i%8?front:0u});
    }
    auto f=std::fopen(argv[1],"wb");assert(f);
    assert(std::fwrite(events.data(),sizeof(uint32_t),events.size(),f)==events.size());
    assert(!std::fclose(f));
    std::printf("PASS 22 video services x 2 canvases, clock/wait queue wraparound, 28672 draw/clear/resolve/present calls, %zu trace words\n",events.size());
}
