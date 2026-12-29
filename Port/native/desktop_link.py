"""Resolve system calls when compiling the Windows player.

The compatibility implementations still consume the original caller's ABI.
The title itself has no indirect import instructions or late binding traps.
Only pointers that the title explicitly reads still use the address bridge.
"""
from collections import Counter
import json
import re
from desktop_sync import INDEX
from gamma_edition import PROFILE

DIRECT={
    111:'LocalSignIn',123:'LocalStorage',
    192:'Devices',193:'Controls',194:'Vibration',195:'TextEvent',
    293:'StartMix',294:'EndMix',295:'SubmitMix',306:'MixGain',307:'MixMask',
}
MODULES=('kernel/xboxkrnl','kernel/video','kernel/rtl','kernel/files','kernel/objects',
         'xam/net','xam/xam','xam/content','xam/user','xam/voice','xam/notify','xam/stats',
         'audio/xma','+hw')
API=re.compile(r'^([ \t]*)(KERNEL|XAM)_EXPORT\(\s*(0x[0-9a-fA-F]+|[0-9]+)\s*,\s*(\w+)\s*\)',re.M)
CALL=re.compile(r'ppc_import\(ctx, base, (\d+)\)')
# Export ordinary linker symbols. Legacy callers that obtain a function address
# still reach the exact same code through the ABI adapter registered here.
HEADER=r"""
#define GAMMA_LINKED_API(lib,ord,name) \
    static uint64_t gimpl_##name(PPCContext& ctx, const ::kernel::Args& a); \
    extern "C" void GammaApi_##name(PPCContext& ctx, uint8_t*) { ctx.r[3]=gimpl_##name(ctx, ::kernel::Args{ctx}); } \
    static const bool greg_##name=(::kernel::RegisterExport(lib, ord, GammaApi_##name),true); \
    static uint64_t gimpl_##name([[maybe_unused]] PPCContext& ctx, [[maybe_unused]] const ::kernel::Args& a)
"""
def lib(v):
    if v=='xam.xex':return '::kernel::Library::Xam'
    if v=='xboxkrnl.exe':return '::kernel::Library::Kernel'
    raise ValueError('Unknown import provider '+v)

def apply(here,root,sdk,jobs,source,put,one):
    tree=root/'source/xexrecomp_port/generated/game'
    layout=source(tree/'ppc_func_mapping.cpp').split('const PPCImport PPCImports[] = {',1)[1]
    contract=json.loads(source(here/'desktop_services.json'))
    descriptors=[(n,int(i)) for n,i in re.findall(r'\{"([^"]+)",\s*(\d+)\}',layout)]
    if not (len(contract)==len(set(descriptors))==312 and descriptors==[(l,i) for l,i,_ in contract]):
        raise ValueError('The compiled title does not match the reviewed USA service list')
    direct=set(INDEX)|set(DIRECT)
    previous={(l,i):(slot,n) for slot,(l,i,n) in enumerate(contract) if slot not in direct}
    found={}
    for key in MODULES:
        code=source(jobs.get(key,sdk/f'{key}.cpp'))
        def publish(match):
            indent,typ,word,name=match.groups()
            ident=('xam.xex' if typ=='XAM' else 'xboxkrnl.exe',int(word,0))
            if ident not in previous:return match[0]
            number,want=previous[ident]
            if name!=want or number in found:raise ValueError(f'Service signature changed at {number}: {name} != {want}')
            found[number]=key
            return f'{indent}GAMMA_LINKED_API({lib(ident[0])},{word},{name})'
        code=API.sub(publish,code)
        jobs[key]=put('api_'+key.strip('+').replace('/','_')+'.cpp',HEADER+code)
    if len(found)!=len(previous):
        raise ValueError('Unresolved system slots '+str(set(range(len(contract)))-direct-set(found)))
    hits=Counter()
    units=0
    for i in range(128):
        key='ppc'+str(i)
        path=jobs.get(key,tree/f'ppc_recomp.{i}.cpp')
        buf=path.read_bytes()
        if b'ppc_import' not in buf:continue
        unit=buf.decode('utf-8-sig')
        used=set()
        def bind(m):
            slot=int(m[1])
            if slot not in found:raise ValueError(f'Unexpected dynamic call in {i}: {slot}')
            name=contract[slot][2]
            hits[slot]+=1
            used.add(name)
            return f'GammaApi_{name}(ctx, base)'
        unit=CALL.sub(bind,unit)
        if 'ppc_import(' in unit or 'ctx.imports' in unit:raise ValueError('Dynamic call in '+key)
        if not used:continue
        preamble='#include <cstdint>\nstruct PPCContext;\n'
        preamble+='\n'.join('extern "C" void GammaApi_'+n+'(PPCContext&,uint8_t*);' for n in sorted(used))
        jobs[key]=put(f'linked_unit_{i}.cpp',preamble+'\n'+unit)
        units+=1
    if (sum(hits.values()),units)!=(PROFILE['service_sites'],PROFILE['service_units']):
        raise ValueError(f'Unexpected title service sites {sum(hits.values())} in {units} units')

    dispatch=source(jobs['cpu/dispatch'])
    # The development DLL loader has no place in this static Windows target.
    start=dispatch.index('#if defined(_WIN32) && !defined(HULK_XEX_STATIC_BUILTIN)\n// Optional development loader.')
    dispatch=dispatch[:start]+dispatch[dispatch.index('#if defined(_WIN32) && defined(HULK_XEX_STATIC_BUILTIN)',start):]
    start=dispatch.index('// A missing import traps')
    end=dispatch.index('}  // namespace',start)
    registry='\n'.join(f'    kernel::RegisterExport({lib(contract[i][0])},{contract[i][1]},&gamma_pc::{handler});'
                        for i,handler in DIRECT.items())
    # Address resolution must agree even if a future linker drops one of the
    # static registrations. Fail on the actual name/ordinal before first use.
    groups=[]
    for library in ('xam.xex','xboxkrnl.exe'):
        group=','.join(str(ord) for l,ord,n in contract if l==library)
        groups.append('    for(unsigned n : {' + group + '})if(!kernel::FindExport('+
                      lib(library)+',n)){LOGE("Missing PC service '+library+' %u",n);std::abort();}')
    init='void CheckPcBindings(){\n'+registry+'\n'+'\n'.join(groups)
    init+='\n    LOGR("PC linkage: 312 functions, 30 direct Windows services, 282 ABI adapters, 0 missing");\n}\n\n'
    dispatch=dispatch[:start]+init+dispatch[end:]
    for marker in ('std::vector<PPCFunc*> g_imports;\n',
                   'const PPCImport* g_import_list = nullptr;\n',
                   'const PPCImport* g_import_list = PPCImports;\n',
                   '    g_import_list = PPCImports;\n',
                   'PPCFunc* const* Imports() { return g_imports.data(); }\n'):
        dispatch=one(dispatch,marker,'')
    dispatch=one(dispatch,'    BindImports();','    CheckPcBindings();')
    jobs['cpu/dispatch']=put('desktop_dispatch.cpp',dispatch)
    jobs['kernel/threads']=put('desktop_threads.cpp',one(source(jobs['kernel/threads']),
        '    ctx.imports = dispatch::Imports();','    ctx.imports = nullptr;  // ABI padding, calls use the linker'))
    report={'service_count':len(contract),'direct':len(direct),'abi':len(found),
            'dynamic_slots':len(contract)-len(found)-len(direct),'abi_sites':sum(hits.values()),'abi_units':units,
            'slots':[dict(slot=i,library=l,ordinal=j,name=n,implementation=found.get(i,DIRECT.get(i,'win_platform')),
                          direct=i in direct,abi_sites=hits[i]) for i,(l,j,n) in enumerate(contract)]}
    put('pc_linkage.json',json.dumps(report,indent=2))
    print(f'PC static linkage: {len(contract)} services; {sum(hits.values())} remaining call sites linked in {units} units',flush=True)
