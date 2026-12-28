from pathlib import Path
import re
def pc_driver(here,sdk,source,one,put,objects,d12,dispatch):
    # The supported USA image uses a single display driver and software
    # decoding contexts. All renderer work is submitted by the PC backend.
    kern=source(objects['kernel/xboxkrnl'])
    pos=kern.index('KERNEL_EXPORT(0xB1, KfAcquireSpinLock)')
    kern=kern[:pos]+'''uint8_t TakeDisplayLock(uint32_t key){ AcquireSpinLock(key);return uint8_t(Raise(kDispatchLevel)); }
void DropDisplayLock(uint32_t key,uint8_t prior){ReleaseSpinLock(key);Raise(prior);}

'''+kern[pos:]
    objects['kernel/xboxkrnl']=put('xboxkrnl.cpp',kern)
    device=source(sdk/'kernel/video.cpp')
    device='''#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include "cpu/ppc_ops.h"
'''+device
    i=device.index('namespace {')
    device=device[:i]+'''uint8_t TakeDisplayLock(uint32_t);
void DropDisplayLock(uint32_t,uint8_t);
'''+source(here/'pc_cadence.inc')+'\n'+device[device.index('KERNEL_DATA(',i):]
    i=device.index('    g_interrupt_data =')
    device=device[:i]+'''    const auto proc=a[0];
    pcPresentation.store(proc?((uint64_t(proc)<<32)|a[1]):0,std::memory_order_release);
    if(proc){
        std::call_once(pcClockStarted,StartWindowsClock);
        if(std::getenv("GAMMA_QA_MUTE"))LOGR("PC presentation: callback %08x, direct=%d",proc,int(proc==0x82884ef8u));
    }
'''+device[device.index('    return 0;',i):]
    objects['kernel/video']=put('video.cpp',device)
    i=dispatch.index('    // The title reads its interrupt status')
    dispatch=dispatch[:i]+'''    // The desktop build neither commits the graphics MMIO pages
    // nor allocates a fake hardware context array for the audio decoder.
'''+dispatch[dispatch.index('    BindImports();',i):]
    d12=one(d12,'namespace gpu {','''namespace gamma_output {
    // The renderer owns the device; keep an independent COM reference
    // only while the host display is active.
    std::mutex guard;
    Microsoft::WRL::ComPtr<ID3D12Device> active;
    bool Healthy(){std::lock_guard lock(guard);return active&&SUCCEEDED(active->GetDeviceRemovedReason());}
    void Set(ID3D12Device* device){std::lock_guard lock(guard);active=device;}
    uint32_t Canvas(){return app::Widescreen()?720u:480u;}
}
namespace gpu {''')
    d12=one(d12,'    factory_->EnumAdapterByLuid(dev_->GetAdapterLuid(),IID_PPV_ARGS(&video_adapter_));',
       '    gamma_output::Set(dev_.Get());\n    factory_->EnumAdapterByLuid(dev_->GetAdapterLuid(),IID_PPV_ARGS(&video_adapter_));')
    d12=one(d12,'D3D12Backend::~D3D12Backend() {','D3D12Backend::~D3D12Backend() {\n    gamma_output::Set(nullptr);')
    return d12,dispatch

def patch_units(root,objects,source,put,one):
    # Pin all edited call sites. Do not mask an unknown MMIO address.
    tree=root/'source/xexrecomp_port/generated/game'
    def read(i):
        return source(objects.get(f'ppc{i}',tree/f'ppc_recomp.{i}.cpp'))
    def body(s,name,code):
        points=[f'PPC_FUNC(__imp__sub_{name}) {{',f'static void local_sub_{name}(PPCContext& __restrict ctx, uint8_t* base) {{']
        n=0
        for anchor in points:
            if anchor not in s:continue
            i=s.index(anchor)+len(anchor);end=s.index('\n}',i)
            s=s[:i]+'\n    '+code+s[end:]
            n+=1
        if not n:raise RuntimeError('Expected hardware routine '+name)
        return s
    def instruction(s,at,expected,new):
        mark='// '+at+' '
        if s.count(mark)!=1:raise RuntimeError('Unknown instruction '+at)
        a=s.index('\n',s.index(mark))+1;b=s.index('\n',a)
        if expected not in s[a:b]:raise RuntimeError('Instruction changed '+at+':'+s[a:b])
        return s[:a]+'\t'+new+s[b:]
    unit=read(64)
    unit='namespace gamma_output{bool Healthy();unsigned Canvas();}\n'+unit
    for name in ('82894768','828999B0'):
        # No console EDRAM training on D3D12. Only a host memory ordering
        # point is required prior to consuming the newly bound surface.
        unit=body(unit,name,'__atomic_thread_fence(__ATOMIC_SEQ_CST);')
    unit=body(unit,'82899A28','ctx.r[3]=gamma_output::Healthy()?1u:0u;')
    for at in ('828800C4','82880294','82884E1C','82885740'):
        unit=instruction(unit,at,'ppc_st32','__atomic_thread_fence(__ATOMIC_RELEASE);')
    unit=instruction(unit,'82881AB4','ppc_ld32','r9=gamma_output::Canvas();')
    unit=instruction(unit,'82881AB8','ppc_ld32','r8=r9;')
    unit=instruction(unit,'82884F94','ppc_ld32','r11=uint32_t(gamma_output::Healthy());')
    # No hardware address escapes these six local uses.
    unit=unit.replace('0x7FC80000ull','0u')
    objects['ppc64']=put('desktop_display.cpp',unit)
    for i in (65,66):
        unit=read(i)
        # Software contexts are independent handles. They never have a
        # hardware context array and no physical slot may be busy.
        unit=body(unit,'828BCD88','ppc_st32(base+0x8307dd94u,0);ctx.r[11]=0;')
        if i==66:
            unit='''#include "cpu/ppc_context.h"
extern "C" bool GammaMixWorker(PPCContext&,uint8_t*);
extern "C" bool GammaEndMix(uint32_t,bool);
extern "C" void GammaPrepareMix(uint32_t,const uint8_t*);
'''+unit
            unit=one(unit,'// 828BC96C or r31, r26, r26','GammaPrepareMix(uint32_t(r30),base+uint32_t(r1+98)); // 828BC96C or r31, r26, r26')
            unit=one(unit,'// 828BC310 mfspr r12, 8','if(GammaMixWorker(ctx,base))return; // 828BC310 mfspr r12, 8')
            for addr,call in (("828BB0E8","GammaEndMix(0,false)"),("828BBEA4","GammaEndMix(uint32_t(r23),true)")):
                k=unit.index('// '+addr+' bl 0x821A09B0')
                pos=unit.index('ppc_import(ctx, base, 265);',k)
                if pos-k>800:raise RuntimeError('unexpected audio service')
                unit=unit[:pos]+'if(!'+call+')ppc_import(ctx, base, 265);else ctx.r[3]=0;'+unit[pos+len('ppc_import(ctx, base, 265);'):]
            unit=body(unit,'828BCC10','ctx.r[3]=512u; // no hardware slot')
            for name in ('828BCCA8','828BCD60','828BD838'):
                unit=body(unit,name,'__atomic_thread_fence(__ATOMIC_SEQ_CST);')
            unit=instruction(unit,'828BDB4C','PPC_LD32','r11=0u; // no hardware slot owns a context')
            for at in ('828BE004','828BE010'):
                unit=instruction(unit,at,'PPC_ST32','__atomic_thread_fence(__ATOMIC_SEQ_CST);')
            unit=unit.replace('0x7FEA0000ull','0u')
        if '0x7FEA0000ull' in unit:raise RuntimeError('Unexpected audio register')
        objects[f'ppc{i}']=put('desktop_mix_'+str(i)+'.cpp',unit)
