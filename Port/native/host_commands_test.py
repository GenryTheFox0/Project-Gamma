"""Isolated Windows command tests. No game, display, driver, or shared build output."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
from host_commands import _lock_refresh, _ordered_uploads, _native_batch, _native_setup

here = Path(__file__).resolve().parent
sdk = here.parents[1] / 'build/_deps/hulk_xex_sdk-src/runtime'


def src(name):
    return (here / name).read_text(encoding='utf-8-sig')


def part(text, start, end):
    a = text.index(start)
    return text[a:text.index(end, a)]


def one(text,old,new):
    if text.count(old)!=1:
        raise RuntimeError(f'Expected unique marker {old!r}')
    return text.replace(old,new)


def run_test(code):
    clang = shutil.which('clang++.exe') or r'C:\Program Files\LLVM\bin\clang++.exe'
    with tempfile.TemporaryDirectory(prefix='gamma-commands-') as tmp:
        exe = Path(tmp) / 'test.exe'
        subprocess.run([clang, '-std=c++20', '-O2', '-ffp-contract=off', '-fno-strict-aliasing',
                        '-D_CRT_SECURE_NO_WARNINGS', '-DHULK_XEX_STATIC_BUILTIN', '-fuse-ld=lld',
                        '-I', sdk, '-I', sdk/'gpu', '-I', here, '-x', 'c++', '-', '-o', exe],
                       cwd=tmp, input=code.encode(), check=True, env=dict(os.environ, TEMP=tmp, TMP=tmp))
        subprocess.run([exe], cwd=tmp, check=True, timeout=30)


def immediate():
    d = src('out/d3d9.cpp')
    q = src('out/pc_queue.cpp')
    # Real CopyDraw and playback/ownership code. Substitute the host input
    # pointer and capture the order of the renderer's synchronous Draw calls.
    code = r'''
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdio>
#include <bit>
#include <cstring>
#include <deque>
#include <mutex>
#include <unordered_map>
#include "gpu/backend.h"
#include "gpu/xenos_format.h"
namespace gpu {
''' + part(q, '// State\'s banks', 'const uint8_t* Bank(')
    code += part(q, 'uint32_t SwapIndex32(', '// the 32 byte blocks of mask')
    code += r'''
}
namespace hulk::xex6534 {
struct Services { bool enabled=false; bool Enabled(){return enabled;} } g_host_services;
}
namespace d3d {
constexpr uint32_t kDevRingWrite=48, kDevVerticesEnd=13444;
uint8_t memory[65536]{};
void* HostPtr(uint32_t p){return memory+p;}
uint32_t R32(uint32_t p){return __builtin_bswap32(*reinterpret_cast<uint32_t*>(memory+p));}
void W32(uint32_t p,uint32_t v){*reinterpret_cast<uint32_t*>(memory+p)=__builtin_bswap32(v);}
std::atomic<uint32_t> g_dbg_draws{};
constexpr bool g_g3_qa=true;
#define LOGR(...) ((void)0)
std::mutex g_lock;
uint32_t list=0;
uint32_t RecordingTo(uint32_t){return list;}
'''
    code += part(d, 'constexpr uint32_t kStageRegs', '// by device; the map')
    code += part(d, 'constexpr size_t kConstBytes', 'std::atomic<size_t> g_pending_count')
    code += part(d, 'void ApplyLoads(', '// a draw\'s shaders')
    code += part(d, 'void PointBanks(', '// a draw\'s state read whole')
    code += part(d, 'void KeepUserData(', '// a draw on a recording device')
    code += part(d, 'struct RunTiling {', 'RunTiling TilingNow()')
    code += r'''
RunTiling TilingNow(){return {1280,720,{0,0,320,480}};}
std::deque<gpu::Command> queue;
struct Sink {
  void Draw(const gpu::State& s,const gpu::DrawArgs& d){
    assert(!d.fenced && s.tiled_width==1280 && s.predicated.y2==480);
    auto& c=queue.emplace_back();
    c.seq=s.consts[0];
    gpu::CopyDraw(d,2,false,c);
  }
  void Clear(...) {assert(false);}
  void Resolve(...) {assert(false);}
} sink;
Sink* Backend(){return &sink;}
bool Snapshot(uint32_t dev,const gpu::DrawArgs& draw,uint32_t data,uint32_t bytes,uint32_t stride,Recorded& r){
  if(!draw.count)return false;
  r.draw=draw;
  r.banks=true;r.bank_bytes[0]=memory[dev];
  gpu::StreamFetch s{};
  s.data=memory+data; s.size=bytes; s.fetch.stride=stride;
  r.streams={s,s};
  return true;
}
'''
    code += part(d, 'void ReadyState(', '// BeginVertices draws').replace('gpu::Backend* backend', 'Sink* backend')
    code += src('host_commands.inc')
    code += r'''
}
int main(){
  using namespace d3d;
  constexpr uint32_t a=1024,b=2048;
  W32(a+kDevRingWrite,0xdeadbeef); W32(b+kDevRingWrite,0xc0ffee);
  gpu::DrawArgs u{};u.count=3;
  memory[a]=10;memory[b]=20;
  StartInline(a,u,4000,12,4);StartInline(b,u,4400,12,4);
  assert(queue.empty()&&InlineOpen(a)&&InlineOpen(b));
  memory[a]=11; memory[b]=21;
  std::memset(memory+4000,0xaa,12);std::memset(memory+4400,0xbb,12);
  GammaCommitInline(b);GammaCommitInline(a);GammaCommitInline(a);
  assert(queue.size()==2 && g_dbg_draws==2 && !InlineOpen(a)&&!InlineOpen(b));
  assert(R32(a+kDevRingWrite)==0xdeadbeef && R32(b+kDevRingWrite)==0xc0ffee);
  std::memset(memory+4000,0,450);
  assert(queue[0].seq==20 && queue[1].seq==10);
  assert(queue[0].data.size()==12 && queue[0].draw.streams[0].data[11]==0xbb);
  assert(queue[1].data.size()==12 && queue[1].draw.streams[0].data[11]==0xaa);
  for(uint32_t indexSize:{2u,4u}){
    auto v=u;v.index32=indexSize==4;v.indices=memory+6000;v.base_vertex=-1;
    StartInline(a,v,4000,12,4);
    for(unsigned i=0;i<3;i++){unsigned n=i+1;std::memcpy(memory+6000+i*indexSize,&n,indexSize);}
    std::memset(memory+4000,0x35,12);
    GammaCommitInline(a);
    std::memset(memory+6000,0,12);std::memset(memory+4000,0x41,12);
    auto& c=queue.back();
    assert(c.draw.index32==v.index32 && c.draw.indices[indexSize]==2);
    assert(c.data.size()==12+3*indexSize && c.draw.streams[1].data[8]==0x35);
  }
  list=7;StartInline(a,u,4000,12,4);GammaCommitInline(a);
  assert(queue.size()==4 && g_buffers[7].Now().size()==1);
  std::memset(memory+4000,0x22,12);
  RunRecorded(&sink,g_buffers[7].Now()[0],TilingNow(),7);
  assert(queue.size()==5 && queue.back().draw.streams[0].data[10]==0x41);
  list=0;u.count=0;StartInline(a,u,4000,12,4);GammaCommitInline(a);
  assert(queue.size()==5 && !InlineOpen(a));
  hulk::xex6534::g_host_services.enabled=true;
  W32(a+kDevVerticesEnd,0x30004);
  assert(GammaCommitInline(a)==0x30004 && R32(a+kDevRingWrite)==0x30004 && queue.size()==5);
  std::puts("PASS EndVertices: order, lifetime, indices 16/32, retained replay, failure, EoR ownership");
}
'''
    run_test(code)


def ordered_uploads():
    q = _ordered_uploads(src('out/pc_queue.cpp'),one)
    # Exercise the generated queue's allocation, pending batch and refresh
    # execution code. A CPU sink records the draw/fence boundaries.
    code = r'''
#include <algorithm>
#include <cassert>
#include <cstdio>
#include <mutex>
#include <vector>
#include "gpu/backend.h"
struct Observed {
    uint32_t first,bytes;
    bool operator==(const Observed&)const=default;
};
std::vector<Observed> seen;
namespace mem {
uint32_t VirtualFromPhysical(uint32_t pa){return pa|0xa0000000u;}
void Unwatch(uint32_t va,uint32_t bytes){seen.push_back({va,bytes});}
}
namespace gpu {
''' + part(q, '// State\'s banks', 'const uint8_t* Bank(')
    code += r'''
struct Queue {
    std::mutex queue_lock_;
    std::vector<std::unique_ptr<Command>> spare_,free_,pending_;
    uint64_t recorded_=0;
'''
    code += part(q,'    void RefreshPages(', '    void PassSignals()')
    code += part(q,'    std::unique_ptr<Command> New(Op op)', '    void Flush() {')
    code += r'''
    void Flush(){
        for(auto& ptr:pending_){
            auto& c=*ptr;
            switch(c.op){
''' + part(q,'            case Op::RefreshUpload:', '            case Op::Signal:')
    code += r'''
                default:seen.push_back({uint32_t(c.op),0});break;
            }
            free_.push_back(std::move(ptr));
        }
        pending_.clear();
    }
};
}
int main(){
    using namespace gpu;
    Queue q;
    q.Push(q.New(Op::Draw));
    q.RefreshPages(0x2000,0x1000);
    q.RefreshPages(0x1000,0x1000);
    q.RefreshPages(0x2000,0x2000);
    q.RefreshPages(0x6000,0x1000);
    assert(q.pending_.size()==3 && seen.empty());
    q.Push(q.New(Op::Signal));
    q.RefreshPages(0x6000,0x1000);
    q.Push(q.New(Op::Draw));
    q.RefreshPages(0x6000,0x1000);
    assert(seen.empty());
    q.Push(q.New(Op::Present));
    const std::vector<Observed> expected{
        {uint32_t(Op::Draw),0}, {0xa0001000,0x3000}, {0xa0006000,0x1000},
        {uint32_t(Op::Signal),0},{0xa0006000,0x1000},{uint32_t(Op::Draw),0},
        {0xa0006000,0x1000},{uint32_t(Op::Present),0}};
    assert(seen==expected && q.pending_.empty());
    seen.clear();
    for(unsigned i=0;i<32;++i)q.RefreshPages(i*0x2000,0x1000);
    assert(q.pending_.empty() && seen.size()==32);
    for(unsigned i=0;i<32;++i)assert(seen[i].first==0xa0000000u+i*0x2000 && seen[i].bytes==0x1000);
    std::puts("PASS upload order, adjacent/overlap merge, draw/signal barriers, batch threshold, storage reuse");
}
'''
    run_test(code)


def surface_commands():
    # Compare against the actual recompiled 6534 routines. Only the now
    # obsolete RingWrite word and packet area are excluded from comparison.
    code = r'''
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <algorithm>
#include <array>
#include <atomic>
#include <cassert>
#include <bit>
#include <cstdio>
#include <cstring>
#include <random>
#include <mutex>
#include <thread>
#include "cpu/ppc_ops.h"
#include "kernel/kernel.h"
#include "xdk/hulk_6534_predication.h"
namespace kernel { uint8_t* g_base=nullptr; }
using namespace kernel;
namespace hulk::xex6534 {
struct Services { bool enabled=false;bool Enabled(){return enabled;} } g_host_services;
}
constexpr uint32_t XDK_Device_RenderTargets=12440, XDK_Device_DepthStencil=12456;
constexpr uint32_t XDK_Device_Reg2000=0x2880, XDK_Device_Reg2080=0x28c0;
constexpr bool g_g3_qa=false;
#undef LOGR
#define LOGR(...) ((void)0)
PPC_FUNC(sub_82886428){std::abort();}
// A lock's existing resource-fence path must run exactly as before.
static unsigned waited=0;
static std::array<uint32_t,4> waitArgs{};
PPC_FUNC(sub_82885C00){
    ++waited;
    for(unsigned i=0;i<4;++i)waitArgs[i]=uint32_t(ctx.r[3+i]);
    ctx.r[3]=0;
}
static std::recursive_mutex g_lock;
struct Renderer { unsigned submits=0;void PassSignals(){++submits;} };
static Renderer renderer;
static Renderer* g_backend=&renderer;
static struct { uint32_t select=0; } g_tiling;
PPC_FUNC(sub_8288A788){
    hulk::xex6534::SetPredication(uint32_t(ctx.r[3]),uint32_t(ctx.r[4]),R8,R32,W8,W32);
    g_tiling.select=uint32_t(ctx.r[4]);
}
[[noreturn]] void ppc_trap(PPCContext&,uint32_t,const char*){std::abort();}
PPC_FUNC(local_sub_82738BA0){std::memset(base+uint32_t(ctx.r[3]),int(ctx.r[4]),uint32_t(ctx.r[5]));}
PPC_FUNC(local_sub_8289CD78){std::abort();}
PPC_FUNC(sub_8260A300){ctx.r[3]=ctx.r[3]==96?0x51000:0x52000;}
PPC_FUNC(sub_8260A308){assert(!ctx.r[3]);}
PPC_FUNC(sub_828A9EB8){std::abort();}
void ppc_icall(PPCContext&,uint8_t*,uint32_t){std::abort();}
PPC_FUNC(local_sub_8287AF70){std::abort();}
PPC_FUNC(sub_8287B230){std::abort();}
PPC_FUNC(sub_8287AFA0){std::abort();}
static unsigned callbacks=0,importsCalled=0;
PPC_FUNC(testCallback){++callbacks;}
PPC_FUNC(testImport){++importsCalled;ctx.r[3]=0;}
static unsigned firstPage=0,byteCount=0,refreshes=0;
namespace gpu {
void RefreshUpload(Renderer&,uint32_t page,uint32_t bytes){
    firstPage=page;byteCount=bytes;++refreshes;
}
}
namespace mem {
bool IsCommitted(uint32_t p){return p<0x60000;}
bool InPhysical(uint32_t p){return p>=kPhysical64k;}
void Unwatch(uint32_t,uint32_t){std::abort();}
'''
    code += part(src('out/pc_memory.cpp'),'uint32_t PhysicalFromVirtual(uint32_t va) {','// Write tracking')
    code += '\n}\n'
    code += src('host_commands.upload.inc')
    code += src('host_commands.present.inc')
    tree = here.parents[1] / 'source/xexrecomp_port/generated/game'
    for index, names in [(63,['8287BCB0','82873630','82874AF8']),
                         (64,['8287E4C0','8287EF10','8287F188','8287F228','8287F2C0','8287F628',
                              '82884E30','8288BFE8','8288CE50','8288BC48','82885CC8','828971F8',
                              '828802D0','828829C8','8287EE18','828867E0','82886648',
                              '82884C70','82884D20','828869C0']),
                         (65,['828A0960'])]:
        data = (tree / f'ppc_recomp.{index}.cpp').read_text(encoding='utf-8-sig')
        if index==64:
            i=data.index('static void local_sub_828AB210(PPCContext& __restrict ctx, uint8_t* base) {')
            code+=data[data.rindex('#define PPC_SPILL',0,i):data.index('#undef PPC_RELOAD',i)+len('#undef PPC_RELOAD')]+'\n'
        for addr in names:
            i = data.index('PPC_FUNC(__imp__sub_'+addr+')')
            start = data.rindex('#define PPC_SPILL',0,i)
            end = data.index('PPC_WEAK_FUNC(sub_'+addr,i)
            reference = data[start:end].replace('__imp__sub_', 'sub_')
            code += reference
            if addr=='8288BC48':
                code+=_lock_refresh(reference,one).replace('PPC_FUNC(sub_8288BC48)','PPC_FUNC(nativeLock)')
            if addr=='828867E0':
                code+=_native_batch(reference,one).replace('PPC_FUNC(sub_828867E0)','PPC_FUNC(nativeWait)')
            if addr=='828869C0':
                code+=_native_setup(reference,one).replace('PPC_FUNC(sub_828869C0)','PPC_FUNC(nativeSetup)')
    code += src('host_commands.state.inc')
    code += r'''
int main(){
    auto reserve=static_cast<uint8_t*>(VirtualAlloc(nullptr,0x83200000u,MEM_RESERVE,PAGE_NOACCESS));
    assert(reserve);
    g_base=reserve;
    assert(VirtualAlloc(g_base,0x80000,MEM_COMMIT,PAGE_READWRITE));
    assert(VirtualAlloc(g_base+0x82000000u,0x100000,MEM_COMMIT,PAGE_READWRITE));
    assert(VirtualAlloc(g_base+0x83100000u,0x10000,MEM_COMMIT,PAGE_READWRITE));
    assert(VirtualAlloc(g_base+0x83070000u,0x10000,MEM_COMMIT,PAGE_READWRITE));
    W32(0x82000a44u,0x3f000000);
    const uint32_t defaults[]={0,0,0x7fffffffu,0x7fffffffu,0,0x3f800000,
                               0,0,0x7fffffffu,0x7fffffffu};
    for(unsigned i=0;i<10;++i)W32(PCSurface::defaultViewport+i*4,defaults[i]);
    std::mt19937 rand(6534);
    constexpr uint32_t dev=0x10000,surf=dev+0x4800, arg=dev+0x4a00;
    constexpr uint32_t ring=0x20000,initial=0x30000,expected=0x40000,sz=0x5000;
    struct Pair {uint32_t pc;PPCFunc* ref;};
    unsigned packets=0,count=0;
    for(auto spec:std::array<Pair,9>{{
        {0x82873630,sub_82873630},{0x82874AF8,sub_82874AF8},{0x8287BCB0,sub_8287BCB0},
        {0x8287E4C0,sub_8287E4C0},{0x8287EF10,sub_8287EF10},
        {0x8287F188,sub_8287F188},{0x8287F228,sub_8287F228},
        {0x8287F2C0,sub_8287F2C0},{0x8287F628,sub_8287F628}}}){
        unsigned r3diff=0;
        for(unsigned k=0;k<4096;++k){
            for(unsigned i=0;i<sz;i+=4)W32(dev+i,rand());
            W32(dev+48,ring);W32(dev+56,ring+0x8000);
            W32(dev+12748,rand()%9);
            W32(dev+12716,k&1?0:rand());
            W8(dev+12187,k&2?0:1);
            W32(dev+11856,k&1);
            W32(dev+13180,1280);W32(dev+13184,720);
            for(unsigned i=0;i<5;++i){
                const auto t=surf+0x40*i;
                W32(dev+12440+4*i,rand()&1?t:0);
                W32(dev+12728+4*i,(k&8)?t:0);
                W32(dev+12028+4*i,rand()&1);
                W32(t+36,((rand()%2560)<<18)|((rand()%1440)<<3));
            }
            PPCContext ctx{};ctx.r[1]=0x5fff0;ctx.r[3]=dev;ctx.r[4]=arg;
            for(unsigned i=0;i<6;++i){
                const auto f=i<4?float(int(rand()%2048)-128)+0.25f:float(rand()%2048)/2048.f;
                ctx.f[i+1]=f;
                W32(dev+12648+i*4,std::bit_cast<uint32_t>(f));
                W32(arg+i*4,i<4?(k%3==0?0x7fffffffu:rand()%4096):std::bit_cast<uint32_t>(f));
            }
            if(spec.pc==0x8287F228)ctx.r[4]=surf;
            if(spec.pc==0x82874AF8){
                ctx.r[4]=k&1;ctx.r[5]=(k>>1)&127;ctx.r[6]=128-ctx.r[5];
                if(k%11==0)ctx.r[5]=ctx.r[6]=0;
            }
            if(spec.pc==0x8287BCB0){
                for(int j=0;j<4;++j){
                    const auto packed=R32(dev+10436+(j/2)*4);
                    ctx.r[4+j]=(packed>>(16*(j&1)))&32767u;
                }
            }
            if(spec.pc==0x8287F2C0){ctx.r[4]=k&3;ctx.r[5]=(k&4)?surf:0;}
            if(spec.pc==0x8287F628)ctx.r[4]=(k&4)?surf:0;
            auto orig=ctx;
            std::memcpy(g_base+initial,g_base+dev,sz);
            spec.ref(orig,g_base);
            packets+=R32(dev+48)!=ring;
            W32(dev+48,ring);
            std::memcpy(g_base+expected,g_base+dev,sz);
            std::memcpy(g_base+dev,g_base+initial,sz);
            assert(GammaHostGraphicsCommand(spec.pc,ctx));
            assert(R32(dev+48)==ring);
            for(uint32_t off=0;off<sz;off+=4){
                if(R32(dev+off)==R32(expected+off))continue;
                std::fprintf(stderr,"%08X k=%u at +%u expected=%08X actual=%08X initial=%08X\n",
                    spec.pc,k,off,R32(expected+off),R32(dev+off),R32(initial+off));
                return 1;
            }
            r3diff+=orig.r[3]!=ctx.r[3];
            ++count;
        }
        std::printf("state %08X: 4096 matches, r3 differences=%u\n",spec.pc,r3diff);
        assert(r3diff==0);
    }
    std::printf("PASS %u device and surface states, %u ring submissions avoided\n",count,packets);
    for(auto spec:std::array<Pair,5>{{
        {0x828802D0,sub_828802D0},{0x8287EE18,sub_8287EE18},
        {0x828829C8,sub_828829C8},{0x828A0960,sub_828A0960},{0x828867E0,sub_828867E0}}}){
        unsigned invalidations=0;
        for(unsigned k=0;k<1024;++k){
            for(unsigned i=0;i<sz;i+=4)W32(dev+i,rand());
            W32(dev+48,ring);W32(dev+56,ring+0x8000);
            W32(dev+21652,0);W32(dev+11008,0);W32(dev+12748,rand()%9);
            W32(dev+13596,std::array<uint32_t,5>{0,1,2,4,0x80000000u}[k%5]);
            PPCContext ctx{};ctx.r[1]=0x5eff0;ctx.r[3]=dev;
            if(spec.pc==0x8287EE18 || spec.pc==0x828829C8)ctx.r[4]=k&3;
            auto orig=ctx;
            std::memcpy(g_base+initial,g_base+dev,sz);
            waited=0;g_tiling.select=42;spec.ref(orig,g_base);
            const auto wants=waited,selected=g_tiling.select;
            const auto args=waitArgs;
            const auto tail=R32(dev+48);
            assert(tail>ring);
            W32(dev+48,ring);
            std::memcpy(g_base+expected,g_base+dev,sz);
            std::memcpy(g_base+dev,g_base+initial,sz);
            renderer.submits=0;waited=0;g_tiling.select=42;
            if(spec.pc==0x828867E0)nativeWait(ctx,g_base);
            else assert(GammaHostGraphicsCommand(spec.pc,ctx));
            assert(wants==waited && (!wants || waitArgs==args) && selected==g_tiling.select);
            if(spec.pc==0x828802D0 || spec.pc==0x828867E0)assert(renderer.submits==1);
            if(spec.pc==0x8287EE18 || spec.pc==0x828829C8){
                // Both return their own current tail. Native writes no packets.
                assert(orig.r[3]==tail && ctx.r[3]==ring);
            }else assert(orig.r[3]==ctx.r[3]);
            assert(!std::memcmp(g_base+dev,g_base+expected,sz));
            ++invalidations;
        }
        std::printf("present/setup %08X: %u matches, no ring submission\n",spec.pc,invalidations);
    }
    // The setup routine owns allocator calls and initializes status words.
    // Compare the entire original routine with the exact patched body,
    // using fixed allocator addresses and isolated Vd service callbacks.
    for(unsigned k=0;k<32;++k){
        std::memset(g_base+dev,0,sz);
        std::memset(g_base+0x51000,0xcd,0x2000);
        std::memset(g_base+0x60000,0xcc,0x8000);
        W32(arg+4,0x8000);W32(arg+8,0x60000);
        W32(arg+12,0x8000);W32(arg+16,ring);W32(arg+20,4+(k%4));
        W32(dev+10908,k*2+1);W32(dev+14920,k&3);
        PPCContext ctx{};ctx.r[1]=0x5eff0;ctx.r[3]=dev;ctx.r[4]=arg;
        PPCFunc* exports[256];for(auto& entry:exports)entry=testImport;
        ctx.imports=exports;
        PPCFunc* hooks[]={testCallback};ctx.table=hooks;
        const bool observed=k%4!=0;
        W32(dev+21532,(k&1)?0x58000:0);
        W32(dev+21676,(k&2)?0x82110000:0);
        W32(0x58000,0x58100);W32(0x58100+24,0x82110000);W32(0x58100+28,0x82110000);
        auto orig=ctx;
        std::memcpy(g_base+initial,g_base+dev,sz);
        callbacks=importsCalled=0;
        sub_828869C0(orig,g_base);
        assert(R32(dev+48)==ring-4+60);
        W32(dev+48,ring-4);
        assert(R32(dev+10952)==19);
        if(!observed)W32(dev+10952,0);
        std::memcpy(g_base+expected,g_base+dev,sz);
        std::memcpy(g_base+0x54000,g_base+0x51000,0x2000);
        std::memcpy(g_base+0x70000,g_base+0x60000,76);
        const auto calls=importsCalled,notify=callbacks;
        assert(observed==(callbacks!=0));
        std::memcpy(g_base+dev,g_base+initial,sz);
        std::memset(g_base+0x51000,0xcd,0x2000);
        std::memset(g_base+0x60000,0xcc,0x8000);
        callbacks=importsCalled=renderer.submits=0;
        nativeSetup(ctx,g_base);
        assert(orig.r[3]==0 && ctx.r[3]==0 && importsCalled+(!observed)==calls && notify==callbacks);
        if(observed)assert(!std::memcmp(g_base+0x70000,g_base+0x60000,76));
        else for(unsigned i=0;i<76;++i)assert(R8(0x60000+i)==0xcc);
        assert(renderer.submits==1 && R32(dev+48)==ring-4);
        assert(!std::memcmp(g_base+dev,g_base+expected,sz));
        assert(!std::memcmp(g_base+0x51000,g_base+0x54000,0x2000));
    }
    std::puts("PASS setup: 32 device contexts, status, callback payloads and empty primary queue");
    // Unknown flip flags, the profiling queue, temporary scissor, and a
    // live primary buffer are left entirely to their original callers.
    W32(dev+21532,0);W32(dev+21676,0);W32(dev+10952,4);
    W32(dev+21652,2);W32(dev+10436,0);W32(dev+10440,0);
    PPCContext fallback{};fallback.r[3]=dev;
    renderer.submits=0;
    std::memcpy(g_base+initial,g_base+dev,sz);
    assert(!GammaHostGraphicsCommand(0x828802D0,fallback));
    assert(!GammaInitializeSubmission(dev));
    fallback.r[4]=1;
    assert(!GammaHostGraphicsCommand(0x8287BCB0,fallback));
    assert(!std::memcmp(g_base+initial,g_base+dev,sz));
    W32(dev+21652,0);
    assert(!GammaHostGraphicsCommand(0x828802D0,fallback));
    hulk::xex6534::g_host_services.enabled=true;
    fallback.r[4]=0;
    assert(!GammaHostGraphicsCommand(0x828802D0,fallback));
    assert(!GammaSubmitDeviceBatch() && !GammaInitializeSubmission(dev));
    assert(renderer.submits==0);
    hulk::xex6534::g_host_services.enabled=false;
    std::puts("PASS profiling, temporary scissor, occupied queue and EoR fallback boundaries");
    W32(0x83100ADCu,0x50800);W32(0x50800,dev);
    W32(0x7000+256,0x6000);W32(0x6000+332,88);
    for(auto spec:std::array<Pair,3>{{{0x8288CE50,sub_8288CE50},{0x8288BFE8,sub_8288BFE8},{0x8288BC48,sub_8288BC48}}}){
        unsigned commandCount=0,fenceCount=0;
        for(unsigned k=0;k<4096;++k){
            std::memset(g_base+dev,0,sz);
            W32(dev+48,ring);W32(dev+56,ring+0x8000);
            W32(dev+10888,k%2?88:77);
            W64(dev+11824,k%3?0xffffffffull:0x0111000000008000ull);
            const uint32_t va=0xa0000000u+(k%3)*0x20000000u+(rand()&0x0fffffffu);
            const uint32_t size=1+(rand()&0x1ffffu);
            PPCContext ctx{};ctx.r[1]=0x5eff0;ctx.r[3]=dev;ctx.r[4]=va;ctx.r[5]=size;ctx.r[13]=0x7000;
            const bool lock=spec.pc==0x8288BC48;
            if(lock){
                W32(surf,k&8?0x200001:1);W32(surf+8,k%4==0?4096:0);
                W32(surf+12,k%4==1?2048:0);W32(surf+20,0xffff0000);W32(surf+24,0xffff0000);
                ctx.r[3]=surf;ctx.r[4]=6;ctx.r[5]=k&2;ctx.r[6]=va&~0xfffu;ctx.r[7]=va&~0x1fffu;
                ctx.r[8]=va;ctx.r[9]=size;ctx.r[10]=(k>>2)&31;
                W32(uint32_t(ctx.r[1])+84,0x03000000);
            }
            auto orig=ctx;
            std::memcpy(g_base+initial,g_base+dev,sz);
            waited=0;spec.ref(orig,g_base);
            const auto wants=waited;
            const bool emitted=R32(dev+48)!=ring;
            if(emitted)assert(R32(dev+48)==ring+44);
            W32(dev+48,ring);
            std::memcpy(g_base+expected,g_base+dev,sz);
            std::memcpy(g_base+dev,g_base+initial,sz);
            waited=refreshes=0;
            if(lock)nativeLock(ctx,g_base);else assert(GammaHostGraphicsCommand(spec.pc,ctx));
            assert(waited==wants && orig.r[3]==ctx.r[3]);
            assert(!std::memcmp(g_base+dev,g_base+expected,sz));
            const bool dirty=!lock || !((k>>2)&0x12);
            assert(refreshes==unsigned(dirty));
            if(emitted){
                assert(dirty && firstPage==R32(ring+20) && byteCount==R32(ring+16));
            }
            commandCount+=refreshes;fenceCount+=waited;
        }
        std::printf("upload %08X: 4096 matches, %u dispatched ranges, %u preserved resource waits\n",
                    spec.pc,commandCount,fenceCount);
    }
    W64(dev+11824,0xffffffffull);
    std::array<std::thread,8> workers;
    for(unsigned i=0;i<workers.size();++i)
        workers[i]=std::thread([=]{
            for(unsigned n=0;n<1000;++n)
                MergeUpload(dev+11824,{i*4096+n,i*4096+n+1024});
        });
    for(auto& thread:workers)thread.join();
    assert(R64(dev+11824)==(uint64_t(7*4096+999+1024)<<32));
    assert(!RefreshUpload(0xa0000000,0,0,nullptr));
    assert(!RefreshUpload(0xdfffff80,256,0,nullptr));
    assert(!RefreshUpload(0x7f000000,256,0,nullptr));
    std::puts("PASS 8000 concurrent range merges and invalid range checks");
    VirtualFree(g_base,0,MEM_RELEASE);
}
'''
    run_test(code)


if __name__ == '__main__':
    immediate()
    ordered_uploads()
    surface_commands()
