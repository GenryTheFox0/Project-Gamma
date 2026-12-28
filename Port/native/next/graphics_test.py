"""Offline tests for the next desktop candidate. Never imports the game builder."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

from graphics import adapt

here=Path(__file__).resolve().parent
native=here.parent
root=native.parents[1]
sdk=root/'build/_deps/hulk_xex_sdk-src/runtime'
tmp={}


def source(path):
    return Path(path).read_text(encoding='utf-8-sig')


def one(text,old,new):
    if text.count(old)!=1:
        raise RuntimeError(f'Expected unique marker {old!r}, found {text.count(old)}')
    return text.replace(old,new)


def part(text,a,b):
    i=text.index(a)
    return text[i:text.index(b,i)]


def put(name,text):
    tmp[name]=text
    return name


def candidate():
    # Read the existing 0.4.3 overlays. No files are emitted by this adapter.
    jobs={f'ppc{i}':native/f'out/host_commands_{i}.cpp' for i in [63,64,65]}
    jobs['gpu/threaded']=native/'out/host_commands_queue.cpp'
    d9,d12=adapt(native,jobs,source,put,one,source(native/'out/d3d9.cpp'),source(native/'out/d3d12.cpp'))
    jobs['xdk/d3d9']=put('graphics_device.cpp',d9)
    jobs['gpu/d3d12']=put('graphics_present.cpp',d12)
    return jobs


def syntax(jobs,d):
    plan=json.loads(sp.check_output(['ninja','-C',root/'build','-t','compdb','-x']))
    for key in ('xdk/d3d9','gpu/threaded','gpu/d3d12','ppc63','ppc64','ppc65'):
        name=key if '/' in key else 'ppc_recomp.'+key[3:]
        [job]=[it for it in plan if 'HulkXexNative.dir/' in it['output'] and it['output'].endswith('/'+name+'.cpp.obj')]
        cc=job['command'].split(' -MD -MT ')[0].split()
        p=d/jobs[key]
        p.write_text(tmp[jobs[key]],encoding='utf-8')
        for directory in (native/'base',native,native/'ui',native/'base/ui',native/'base/mods',(sdk/key).parent):
            cc.extend(['-I',directory])
        if key=='gpu/d3d12':cc.append('-DNOMINMAX')
        sp.run(cc+['-fsyntax-only',p],cwd=d,env=dict(os.environ,TEMP=str(d),TMP=str(d)),check=True)
        print('PASS syntax',key,flush=True)


def run(code,d,name):
    clang=shutil.which('clang++.exe') or r'C:\Program Files\LLVM\bin\clang++.exe'
    exe=d/(name+'.exe')
    sp.run([clang,'-std=c++20','-O2','-fno-strict-aliasing','-fuse-ld=lld','-D_CRT_SECURE_NO_WARNINGS',
            '-DHULK_XEX_STATIC_BUILTIN','-I',sdk,'-I',native,'-I',sdk/'gpu','-x','c++','-','-o',exe],
           cwd=d,env=dict(os.environ,TEMP=str(d),TMP=str(d)),input=code.encode(),check=True)
    sp.run([exe],cwd=d,check=True,timeout=30)


def device(d):
    # Run the 0.4.3 title's actual initializer as a reference. Keep platform
    # callbacks deterministic, and supply independent simulated allocators.
    code=r'''
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <functional>
#include <mutex>
#include <vector>
#include "cpu/ppc_ops.h"
#include "kernel/kernel.h"
namespace kernel { uint8_t* g_base=nullptr; }
using namespace kernel;
#undef LOGR
#undef LOGE
#define LOGR(...) ((void)0)
#define LOGE(...) ((void)0)
constexpr bool g_g3_qa=false;
namespace app {
enum class Renderer { D3D12,D3D11 };
struct Settings {Renderer renderer=Renderer::D3D12;};
Settings& Get(){static Settings s;return s;}
}
namespace hulk::xex6534 {
struct Host {bool enabled=false;bool Enabled(){return enabled;}}g_host_services;
}
namespace gpu {
struct Backend {
    std::vector<std::function<void(Backend&,uint64_t)>> pending;
    void Run(std::function<void(Backend&,uint64_t)> f){pending.push_back(f);}
    void PassSignals(){}
    void drain(){for(auto& f:pending)f(*this,0);pending.clear();}
};
[[noreturn]] void NoRenderer(){std::abort();}
}
std::recursive_mutex g_lock;
gpu::Backend owner;
gpu::Backend* g_backend=&owner;
static unsigned allocated=0,freed=0,reserved=0,released=0;
namespace mem {
bool IsCommitted(uint32_t p){return p<0x1000000;}
uint32_t AllocSystem(uint32_t n,uint32_t align){
    assert(n==128 && align==128);++allocated;return 0x90000;
}
void FreeSystem(uint32_t a){assert(a==0x90000);++freed;}
uint32_t AllocPhysical(uint32_t n,uint32_t,uint32_t,uint32_t,uint32_t){
    reserved+=n;return 0x100000;
}
void FreePhysical(uint32_t a){assert(a==0x100000);++released;}
}
[[noreturn]] void ppc_trap(PPCContext&,uint32_t,const char*){std::abort();}
PPC_FUNC(local_sub_82738BA0){std::memset(base+uint32_t(ctx.r[3]),int(ctx.r[4]),uint32_t(ctx.r[5]));}
PPC_FUNC(local_sub_8289CD78){std::abort();}
unsigned originalBytes=0;
PPC_FUNC(sub_8260A300){
    auto n=uint32_t(ctx.r[3]);originalBytes+=n;
    ctx.r[3]=n==96?0x80000:n==32?0x80100:n<0x100000?0x100000:0x100000+R32(0x70004);
}
PPC_FUNC(sub_8260A308){assert(!ctx.r[3]);}
PPC_FUNC(sub_828A9EB8){std::abort();}
PPC_FUNC(sub_82884D20){std::abort();}
PPC_FUNC(sub_82886648){std::abort();}
PPC_FUNC(sub_82886428){std::abort();}
PPC_FUNC(sub_828867E0){std::abort();}
PPC_FUNC(testImport){ctx.r[3]=0;}
void GammaRingStore(unsigned,unsigned){}
void GammaPrimaryStore(unsigned,unsigned){}
'''
    overlay=source(native/'out/d3d9.cpp')
    code+=part(overlay,'extern "C" bool GammaSubmitDeviceBatch() {','// USA 6534 device state.')
    old=source(native/'out/host_commands_64.cpp')
    pc=old.index('PPC_FUNC(__imp__sub_828869C0)')
    start=old.rindex('#define PPC_SPILL',0,pc)
    end=old.index('PPC_WEAK_FUNC(sub_828869C0',pc)
    reference=old[start:end]
    code+=reference
    code+=source(here/'graphics_device.inc')
    changed=tmp['graphics_unit_64.cpp']
    at=changed.index('PPC_FUNC(__imp__sub_828869C0)')
    code+=changed[changed.rindex('#define PPC_SPILL',0,at):changed.index('PPC_WEAK_FUNC(sub_828869C0',at)].replace(
        'PPC_FUNC(__imp__sub_828869C0)','PPC_FUNC(nextSetup)')
    code+=r'''
int main(){
    std::vector<uint8_t> bytes(0x1000000);
    g_base=bytes.data();
    constexpr uint32_t dev=0x10000,cfg=0x70000;
    PPCFunc* imports[256];for(auto& f:imports)f=testImport;
    for(unsigned i=0;i<64;i++){
        reserved=released=allocated=freed=originalBytes=0;
        std::memset(g_base+dev,0,22400);
        std::memset(g_base+cfg,0,24);
        uint32_t primary=32768u<<(i%3);
        uint32_t secondary=0x200000u<<(i%2);
        W32(cfg+4,primary);W32(cfg+12,secondary);W32(cfg+20,8u<<(i%3));
        W32(dev+22300,0x20000001);
        W32(dev+10908,i?i*2+1:0);
        W32(dev+14920,i&3);
        PPCContext ctx{};ctx.r[1]=0x60000;ctx.r[3]=dev;ctx.r[4]=cfg;ctx.imports=imports;
        std::memcpy(g_base+0x20000,g_base+dev,22400);
        auto orig=ctx;
        __imp__sub_828869C0(orig,g_base);
        assert(!orig.r[3] && originalBytes==primary+secondary+128);
        std::memcpy(g_base+0x30000,g_base+dev,22400);
        std::memcpy(g_base+dev,g_base+0x20000,22400);
        nextSetup(ctx,g_base);
        assert(ctx.r[3]==0 && allocated==1 && reserved==0 && GraphicsOwnsDevice(dev));
        assert(!R32(dev+48) && !R32(dev+10952) && !R32(dev+14896) && !R32(dev+14904));
        assert(R32(dev+10896)==0x90000 && R32(dev+10900)==0x90060);
        assert(R32(0x90000)==R32(0x80000) && R32(0x90004)==(R32(0x80004)&3));
        assert(!std::memcmp(g_base+0x90008,g_base+0x80008,88));
        assert(!std::memcmp(g_base+0x90060,g_base+0x80100,32));
        for(unsigned n=0;n<22400;n+=4){
            // These are the old packet allocation addresses, lengths and
            // cursors. No other device state may differ on the new path.
            if(n==48 || n==52 || n==56 || n==10896 || n==10900 ||
               n==14836 || n==14840 || (n>=14896 && n<=14936))continue;
            assert(R32(dev+n)==R32(0x30000+n));
        }
        GraphicsRequireStorage(dev+16,77);
        assert(!reserved);
        if(i&1){
            GraphicsRequireStorage(dev,123);GraphicsRequireStorage(dev,124);
            assert(reserved==primary+secondary);
            for(unsigned n:{48u,52u,56u,14896u,14900u,14904u,14908u,14912u,14916u,14924u,14928u,14936u})
                assert(R32(dev+n)==R32(0x30000+n));
            assert(R32(0x90004)==R32(0x80004));
        }
        ctx.r[3]=dev;ctx.r[4]=0;nextSetup(ctx,g_base);
        assert(!ctx.r[3] && !GraphicsOwnsDevice(dev) && !R32(dev+10896) && !R32(dev+10900));
        assert(!freed && !released && owner.pending.size()==1);
        owner.drain();
        assert(freed==1 && released==(i&1));
    }
    std::memset(g_base+dev,0,22400);std::memset(g_base+cfg,0,24);
    for(auto offset:{48u,10896u,10900u,10952u,14896u,14904u,21532u,21676u}){
        W32(dev+offset,1);assert(!StartDesktopSubmission(dev,cfg));W32(dev+offset,0);
    }
    W32(cfg+8,0x100000);assert(!StartDesktopSubmission(dev,cfg));W32(cfg+8,0);
    W32(cfg+16,0x200000);assert(!StartDesktopSubmission(dev,cfg));W32(cfg+16,0);
    assert(StartDesktopSubmission(dev,cfg));
    assert(desktopSubmission.primaryBytes==32768 && desktopSubmission.secondaryBytes==2097152);
    assert(desktopSubmission.segmentBytes==65536 && !desktopSubmission.fallback);
    RetireDesktopSubmission(dev);owner.drain();
    std::puts("PASS 64 startup/teardown comparisons, 32 legacy allocations on demand, external ownership guards");
}
'''
    run(code,d,'graphics_lifecycle')


def frames(d):
    queue=tmp['graphics_queue.cpp']
    d12=tmp['graphics_present.cpp']
    code=r'''
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <d3d12.h>
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <memory>
#include <random>
#include "gpu/xenos_format.h"
namespace gpu { struct Backend{}; }
'''
    decode=source(sdk/'gpu/xenos_format.cpp')
    code+=decode[:decode.index('namespace {\n\nconstexpr DXGI_FORMAT kNone')]+'\n}\n'
    code+=source(here/'graphics_frame.inc')
    code+='\nnamespace gpu {\n'
    code+=part(d12,'uint64_t ResolvedKey(uint32_t base,','\n')+'\n'
    code+=part(d12,'UINT ComponentMapping(const xenos::TextureFetch& t) {','// the resolve a fetch reads')
    code+=part(d12,'DesktopFrameView DecodeDesktopFrame(const uint32_t* words) {','bool HasDesktopPresenter(Backend& backend) {')
    code+=r'''
bool native=true;
bool HasDesktopPresenter(Backend&){return native;}
struct Command {
    uint32_t front[6]{};
    std::unique_ptr<DesktopFrameView> desktopFrame;
};
struct Model {
    Backend instance;
    Backend* inner_=&instance;
''' + part(queue,'    DesktopFrameView preparedView_{};','    uint64_t presents_ = 0;')+r'''
    void present(const uint32_t* front,Command* c){
''' + part(queue,'        if(HasDesktopPresenter(*inner_)){','        Push(std::move(c));')+r'''
        ++queued_presents_;
    }
};
}
int main(){
    using namespace gpu;
    Model model;std::mt19937 rng(6534);
    std::array<uint32_t,6> data{},frozen{};
    Command a,b;
    for(unsigned i=0;i<65536;i++){
        if(i%3)for(auto& value:data)value=rng();
        frozen=data;
        model.present(data.data(),&a);
        auto baseline=xenos::DecodeTextureFetch(frozen.data());
        data[1]^=0x80000000u;
        model.present(data.data(),&b);
        auto& got=*a.desktopFrame;
        assert(got.sequence==i*2+1 && b.desktopFrame->sequence==i*2+2);
        assert(got.resolvedKey==ResolvedKey(baseline.base,0));
        assert(got.mapping==ComponentMapping(baseline));
        assert(got.width==baseline.width && got.height==baseline.height);
        assert(got.source.base==baseline.base && got.source.format==baseline.format);
        assert(got.source.mip_base==baseline.mip_base && got.source.tiled==baseline.tiled);
    }
    native=false;model.present(data.data(),&a);
    assert(!a.desktopFrame && !std::memcmp(a.front,data.data(),sizeof(a.front)));
    std::puts("PASS 65536 frame transitions, immutable in-flight views, exact D3D12 swizzle and alternate renderer");
}
'''
    run(code,d,'graphics_frames')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--syntax',action='store_true')
    args=parser.parse_args()
    jobs=candidate()
    with tempfile.TemporaryDirectory(prefix='graphics_qa_',dir=here) as folder:
        d=Path(folder)
        device(d)
        frames(d)
        if args.syntax:syntax(jobs,d)
