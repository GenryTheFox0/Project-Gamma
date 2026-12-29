"""Direct desktop draw and present calls in the static PC executable only."""
from collections import Counter
import re
import textwrap

from next.video_pc import body,section

# Scalars as seen by the host. A float consumes its original ABI slot. The
# two extra stack slots are read at the same offsets as kernel::Args.
OPERATIONS={
    '8288DF30':('DrawVertices', ('dev','prim','first','count')),
    '8288E318':('DrawIndexedVertices', ('dev','prim','vertex','first','count')),
    '8288D908':('DrawVerticesUP', ('dev','prim','count','data','stride')),
    '8288D458':('BeginVertices', ('dev','prim','count','stride')),
    '82888C40':('ClearF', ('dev','flags','rectangle','colour','zValue','stencil')),
    '828897F8':('Resolve', ('dev','flags','rectangle','texture','point',None,'face','colour','zValue','stencil')),
}
CALL=re.compile(r'(?P<tail>\[\[clang::musttail\]\] return )?(?<!\w)sub_('+
                '|'.join((*OPERATIONS,'82880778'))+r')\(ctx, base\);')


def typed_draws(d9,one):
    declarations=['extern "C" uint32_t GammaVideoPresent(uint32_t,uint32_t);']
    calls={'82880778':'GammaVideoPresent(uint32_t(ctx.r[3]),uint32_t(ctx.r[4]))'}
    for pc,(name,fields) in OPERATIONS.items():
        anchor=f'HLE_FUNC(D3DDevice_{name}) {{'
        a=d9.index(anchor)
        b=d9.index('\n}',a)+2
        old=d9[a:b]
        block=old[len(anchor):-2]
        declarations_for_call=[]
        args=[]
        for i,field in enumerate(fields):
            if not field:continue
            if field=='zValue':
                declarations_for_call.append('float zValue')
                args.append('float(ctx.f[1])')
                block=one(block,'float(a.Float(0))','zValue')
                continue
            # Prefix scalar inputs to avoid clashing with body-local names.
            param='arg_'+field
            declarations_for_call.append('uint32_t '+param)
            args.append(f'uint32_t(ctx.r[{3+i}])' if i<8 else f'PPC_LD32(uint32_t(ctx.r[1])+{84+(i-8)*8}u)')
            block=block.replace(f'a[{i}]',param)
            if name=='Resolve' and field=='stencil':
                block=one(block,'a[kClearStencilArg]',param)
                block=one(block,"    constexpr uint32_t kClearStencilArg = 9;  // after the float's slot\n",'')
            if param not in block:
                raise ValueError(f'Unused {field} in {name}')
        if 'a[' in block or 'a.Float' in block or 'ctx' in block:
            raise ValueError('Unchecked draw layout '+name)
        signature=f'extern "C" uint32_t GammaVideo{name}('+','.join(declarations_for_call)+')'
        declarations.append(signature+';')
        call=f'GammaVideo{name}('+','.join(args)+')'
        calls[pc]=call
        # The strong entry remains usable by address-taking/indirect callers.
        # In this translation unit Args reads the ninth stack word via R32.
        entry=call.replace('PPC_LD32(','R32(')
        d9=one(d9,old,signature+' {'+block+'\n}\nPPC_FUNC(GUEST(D3DDevice_'+name+')) {\n    ctx.r[3]='+entry+';\n}')
    return d9,'\n'.join(declarations)+'\n',calls


def strip_bridge(d9,one):
    # This player has no host-service installer. The development EoR bridge
    # takes an internal mutex even when disabled. It has no relation to the
    # desktop capture path, which remains in Present/RenderUi.
    d9=one(d9,'#include "hulk_eor_guest_bridge.h"','''#if !defined(HULK_XEX_STATIC_BUILTIN)
#error PC video requires the standalone Windows title
#endif
#include "xex_guest_runtime_api.h"
static_assert(kernel::kRegisterArgs==8 && kernel::kFirstStackArg==84 && kernel::kStackSlot==8);''')
    for name in ('SetRenderTarget','SetDepthStencilSurface'):
        a=d9.index('PPC_FUNC(GUEST(D3DDevice_'+name+')) {')
        b=d9.index('\n}',a)
        block=d9[a:b]
        if 'DispatchSourceCall(' not in block or 'GUEST_ORIG(D3DDevice_'+name+')' not in block:
            raise ValueError('Unexpected CPU surface wrapper '+name)
        d9=one(d9,block,block.split('\n')[0]+'\n    GUEST_ORIG(D3DDevice_'+name+')(ctx, base);')
    begin='    const int32_t eor_dispatch = ::hulk::xex6534::DispatchSourceCall('
    end='        eor_dispatch != HULK_XEX_BRIDGE_UNHANDLED) gpu::NoRenderer();\n'
    if d9.count(begin)!=5 or d9.count(end)!=5:raise ValueError('Changed draw capture bridge')
    for i in range(5):
        a=d9.index(begin)
        b=d9.index(end,a)+len(end)
        if 'HULK_XEX_BRIDGE_OK' not in d9[a:b]:raise ValueError('Missing capture result')
        d9=d9[:a]+d9[b:]
    a=d9.index('PPC_EXTERN_FUNC(GUEST_ORIG(D3DDevice_Swap));')
    b=d9.index('// The library asks for room',a)
    swap=d9[d9.index('        app::WaitWhileUnfocused();',a):d9.index('        ctx.r[3] = 0;',a)]
    if swap.count('Backend()->Present(front);')!=1 or swap.count('app::Pace();')!=1:
        raise ValueError('Unexpected desktop presentation')
    swap=textwrap.indent(textwrap.dedent(swap),'    ')
    d9=d9[:a]+'''extern "C" uint32_t GammaVideoPresent(uint32_t dev,uint32_t front_texture) {
'''+swap+'''    return 0;
}
PPC_FUNC(GUEST(D3DDevice_Swap)) {
    ctx.r[3]=GammaVideoPresent(uint32_t(ctx.r[3]),uint32_t(ctx.r[4]));
}

'''+d9[b:]
    # A Begin is now always committed by the explicit EndVertices adapters.
    # Do not keep a second list keyed by movement of a DMA write pointer.
    for name in ('BeginVertices','BeginIndexedVertices'):
        pos=d9.index('HLE_FUNC(D3DDevice_'+name+') {')
        begin='    if (!::hulk::xex6534::g_host_services.Enabled()) {\n'
        a=d9.index(begin,pos)
        b=d9.index('\n    }',a)
        end=d9.index('\n}',b)
        if 'StartInline(' not in d9[a:b] or 'PendingVertices p;' not in d9[b:end]:
            raise ValueError('Unexpected inline draw '+name)
        direct=textwrap.indent(textwrap.dedent(d9[a+len(begin):b]),'    ')
        d9=d9[:a]+direct+d9[end:]
    d9=section(d9,"// BeginVertices draws: the title writes","// guest memory a device's title writes")
    d9=section(d9,"// the device's last BeginVertices draw","// a command buffer's list on the render thread",
               '// Commands are committed by GammaCommitInline before replay.\n')
    d9=section(d9,"    std::vector<uint32_t> recording;","    auto it = g_buffers.find(buffer);")
    d9=section(d9,'    if (g_pending_count.load(std::memory_order_acquire))','    Commands* list = &ListOf(buffer).Now();')
    d9=section(d9,'    if (g_pending.find(dev) != g_pending.end())','    static std::atomic<uint32_t> s_qe{0};')
    d9=section(d9,'    // The independent EoR capture backend','    std::lock_guard lock(g_lock);')
    d9=one(d9,'    if (VerticesEnded(dev)) FlushVertices(dev);\n','')
    d9=one(d9,'void FlushVertices(uint32_t dev);\n','')
    d9,n=re.subn(r'^ +FlushVertices\(dev\);\n','',d9,flags=re.M)
    if n!=9:raise ValueError('Unexpected legacy flush count '+str(n))
    d9,n=re.subn(r'^std::atomic<size_t> g_pending_count = 0;.*\n','',d9,flags=re.M)
    if n!=1:raise ValueError('Unexpected legacy pending count')
    d9=one(d9,'if(!config || ::hulk::xex6534::g_host_services.Enabled() ||','if(!config ||')
    d9=one(d9,'return !::hulk::xex6534::g_host_services.Enabled() && RefreshForThread(','return RefreshForThread(')
    d9=one(d9,'if(::hulk::xex6534::g_host_services.Enabled() || R32(dev+21532) ||','if(R32(dev+21532) ||')
    check='    if(::hulk::xex6534::g_host_services.Enabled())return false;\n'
    if d9.count(check)!=2:raise ValueError('Unexpected host services probes')
    d9=d9.replace(check,'')
    # The independent TU1 unit still declares this ABI. No installed handler
    # may claim ownership of a desktop inline draw.
    d9=one(d9,'    return d3d::DiscardCompletedPendingVertices(dev, captured_by_eor != 0);',
           '    return HULK_XEX_BRIDGE_CAPTURE_DISABLED;')
    for forbidden in ('DispatchSourceCall(', 'g_host_services.', 'g_pending', 'VerticesEnded(', 'FlushVertices(', 'ring_at'):
        if forbidden in d9:raise ValueError('Unexpected static capture dependency '+forbidden)
    return d9


def device(here,jobs,units,d9,source,one):
    from gamma_workspace import build_root
    tree=build_root()/'source/xexrecomp_port/generated/game'
    symbols=source(tree/'image_symbols.h')
    for pc,(name,_) in OPERATIONS.items():
        if '#define SUB_D3DDevice_'+name+' sub_'+pc not in symbols:
            raise ValueError('Changed D3D entry '+name)
    if '#define SUB_D3DDevice_Swap sub_82880778' not in symbols:
        raise ValueError('Changed swap symbol')
    d9,decl,calls=typed_draws(strip_bridge(d9,one),one)
    for i in (41,42,43,44,45,63):
        units[i]=source(jobs.get('ppc'+str(i),tree/f'ppc_recomp.{i}.cpp'))
    # Remove just the optional capture call. Preserve the generated register
    # spills/reloads and the real inline commit in both copies of the helper.
    sites={42:1,43:1,44:2,45:1}
    for i,want in sites.items():
        call='HulkCaptureEndVertices(ctx, base);'
        if units[i].count(call)!=want or units[i].count('8288D8F8(ctx, base); PPC_RELOAD_8288D8F8;')<want:
            raise ValueError('Changed EndVertices probes in '+str(i))
        units[i]=units[i].replace(call,'')
    if 'GammaCommitInline(' not in units[44] or 'GammaCommitInline(' not in units[64]:
        raise ValueError('Both inline commit sites are required')
    # The accepted batch path still blocks on the original CPU-visible
    # completion. Remove only the alternative WAIT_UNTIL packet producer.
    u=units[64]
    u=section(u,'\tif(GammaSubmitDeviceBatch()){','    // 82886830 bl 0x82885C00',
              '''    GammaSubmitDeviceBatch();
    r3=r31;
    r4=ppc_ld32(PPC_DISP(r31,10908));
    r5=4;
    r6=0;
''')
    units[64]=u
    # The desktop state methods below cannot decline their input. Other
    # setters still have valid uncommon fallbacks (range, clip, mode).
    direct_states={63:('82873630','82874AF8'),64:('8287E4C0','8287EE18','8287EF10','8287F188',
                    '8287F228','8287F628','828829C8'),65:('828A0960',)}
    for i,pcs in direct_states.items():
        for pc in pcs:
            token=f'GammaHostGraphicsCommand(0x{pc}u,ctx)'
            units[i]=body(units[i],pc,(token,),token+';')
    # A body reached through its address has the same implementation as
    # the public draw entry. Never recurse through a weak alias.
    for pc in OPERATIONS:
        units[64]=body(units[64],pc,('// '+pc+' ',),'ctx.r[3]='+calls[pc]+';')
    totals=Counter()
    def convert(m):
        pc=m[2]
        totals[pc]+=1
        return 'ctx.r[3]='+calls[pc]+';'+(' return;' if m['tail'] else '')
    for i,text in units.items():
        new,n=CALL.subn(convert,text)
        if n or i==64:
            new=one(new,'#include "ppc_recomp_shared.h"','#include "ppc_recomp_shared.h"\n'+decl)
        units[i]=new
    if not all(totals[p] for p in ('8288DF30','8288E318','82888C40','828897F8','82880778')):
        raise ValueError('Expected desktop draw paths '+str(totals))
    return d9,{'typed_calls':dict(totals),'typed_sites':sum(totals.values()),
               'direct_states':sum(map(len,direct_states.values())),'capture_hooks_removed':sum(sites.values()),
               'capture_probes_in_d3d9':0,'dma_pending_lists':0}
