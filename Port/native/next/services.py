"""Link the remaining PC services by their typed arguments.

The 32-bit on-disk contract remains at the edges. Normal calls carry scalar
values; only functions addressed through data need a complete caller bridge.
Some functions retain a pointer to a title structure or a trailing argument.
The linkage ledger distinguishes those from constants and removed services.
"""
import json,re
from pathlib import Path
from collections import Counter
API=re.compile(r'^GAMMA_LINKED_API\(::kernel::Library::(Kernel|Xam),(0x[\da-fA-F]+),(\w+)\)[ \t]*\{',re.M)
ARG=re.compile(r'\ba\[(\d+)\]')
WIDE=re.compile(r'\ba\.Wide\((\d+)\)')
CALL=re.compile(r'\bGammaApi_(\w+)\(ctx, base\)')
DECL=re.compile(r'^extern "C" void GammaApi_(\w+)\(PPCContext&,uint8_t\*\);\n',re.M)
INLINE={0:0xff,6:0x20449700,11:0,18:0,27:0,31:0,45:0,47:0,49:0,110:0,131:1,191:0}
# Only unbound, service-specific calls retain their address-taken bridge.
OFFLINE={13,14,16,24,25,26,29,32,41,45,47,85,96,102,108,113,114,115,117,118,119,121,122,125,126,127,129}
FRAME_PROTOCOL={118,124,130}
def end(text,pos):
    # The reviewed generated bodies have no strings with braces; strip
    # comments and quoted literals while balancing nested local scopes.
    n=1
    for m in re.finditer(r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|[{}]',text[pos:]):
        if m[0]=='{':n+=1
        elif m[0]=='}':
            n-=1
            if not n:return pos+m.start()
    raise ValueError('Missing function end')
def fields(ids,wide=()):
    return ', '.join(('uint64_t ' if int(i) in wide else 'uint32_t ')+'p'+i for i in ids)
def values(ids):
    return ', '.join(f'a[{i}]' for i in ids)
def read_fields(s,wide):
    s=WIDE.sub(lambda m:'p'+m[1],s)
    return ARG.sub(lambda m:'uint32_t(p'+m[1]+')' if int(m[1]) in wide else 'p'+m[1],s)
def helper(s,name,ids,wide=()):
    at=s.index(name+'(const Args& a')
    op=s.index('{',at)+1
    close=end(s,op)
    signature=s[at:op].replace('const Args& a',fields(ids,wide))
    body=s[op:close]
    if set(ARG.findall(body))|set(WIDE.findall(body))!=set(ids):
        raise ValueError('Helper arguments changed: '+name)
    return s[:at]+signature+read_fields(body,wide)+s[close:]
def local_profile(here,s,source,one):
    # Retain exact profile.bin format and the active DataDir. A corrupt file
    # must not be overwritten by a partial in-memory read.
    s=one(s,'#include "xam/xam.h"','''#include "xam/xam.h"
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <filesystem>''')
    a=s.index('std::string SettingsFile()');b=s.index('// the bytes a setting takes',a)
    s=s[:a]+source(here/'next/profile_pc.inc')+'\n'+s[b:]
    s=one(s,'    Load();\n    uint32_t need =','''    if(auto error=Load())return error;
    if(count>4096 || !a[6] || (count&&!ids))return kErrorInvalidParameter;
    uint32_t need =''')
    s=one(s,'    Load();\n    for (uint32_t i = 0; i < a[2]; i++) {','''    if(auto error=Load())return error;
    if(a[2]>4096 || (a[2]&&!a[3]))return kErrorInvalidParameter;
    SettingsMap pending=g_settings;
    for (uint32_t i = 0; i < a[2]; i++) {''')
    s=one(s,'        g_settings[id].assign(p, p + size);','        pending[id].assign(p, p + size);')
    s=one(s,'    Save();\n    return Complete(a[4], kErrorSuccess);','''    auto error=Save(pending);
    if(!error)g_settings.swap(pending);
    return Complete(a[4],error);''')
    return s
def prepare(here,k,s,source,one):
    if k=='xam/user':
        s=local_profile(here,s,source,one)
    if k=='kernel/files':
        s=helper(s,'Transfer','01234567')
        s=s.replace('return Transfer(a,','return Transfer('+values('01234567')+',')
    if k=='xam/content':
        s=s.replace('return CreateHulkContent(a, overlapped);','return CreateHulkContent('+values('012345')+', overlapped);')
        s=helper(s,'CreateHulkContent','012345')
        s=helper(s,'CreateContent','012345')
        s=helper(s,'SavePreview','123')
        s=s.replace('return CreateContent(a,','return CreateContent('+values('012345')+',')
        s=s.replace('SavePreview(a,','SavePreview('+values('123')+',')
    if k=='+hw':
        s=helper(s,'ReadTile','01234567',{2})
        s=one(s,'result = ReadTile(a);','result = ReadTile('+values('01234567').replace('a[2]','a.Wide(2)')+');')
        p=s.index('    for (unsigned i = 1; i <= 3; ++i)')
        s=s[:p]+'    const uint32_t outputs[]{0,a[1],a[2],a[3]};\n'+s[p:].replace('a[i]','outputs[i]')
    if k=='xam/voice':
        # The single-player build must not open the system microphone or
        # start a persistent voice capture worker for a disconnected account.
        s=one(s,'    static std::once_flag pump;', '''    if(!a[2])return kErrorInvalidParameter;
    if(app::Get().join_ip.empty()){
        W32(a[2],0);
        return kNotConnected;
    }
    static std::once_flag pump;''')
    if k=='xam/net':
        s=one(s,'        sets[i].guest = a[2 + i];','        sets[i].guest = i==0?a[2]:i==1?a[3]:a[4];')
        s=one(s,'    uint32_t dns = mem::AllocSystem(kXnDnsSize);','''    if(app::Get().join_ip.empty())return kNetDown;
    uint32_t dns = mem::AllocSystem(kXnDnsSize);
    if(!dns)return WSAENOBUFS;''')
        s=one(s,'    Init();\n    OwnXnAddr(static_cast<uint8_t*>(HostPtr(a[1])));','''    if(!NetBuffer(a[1],kXnAddrSize))return 1u;
    if(app::Get().join_ip.empty()){
        std::memset(HostPtr(a[1]),0,kXnAddrSize);
        return 1u; // XNET_GET_XNADDR_NONE
    }
    Init();
    OwnXnAddr(static_cast<uint8_t*>(HostPtr(a[1])));''')
        s=one(s,'    WSADATA wsa;','''    if(app::Get().join_ip.empty()){
            g_instance=app::Instance();
            g_local=htonl(INADDR_LOOPBACK);
            g_enet=MachineBytes();
            LOGR("PC network: offline, system-link socket and receive thread inactive");
            return;
        }
        WSADATA wsa;''')
        for label,was,meaning in [
              ('NetDll_XNetConnect','0','kNetDown'),
              ('NetDll_XNetGetConnectStatus','kConnected','0u'),
              ('NetDll_XNetGetEthernetLinkStatus','kLinkUp','0u'),
              ('NetDll_XNetQosListen','0','kNetDown')]:
            s=one(s,f'{label}) {{ return {was}; }}', f'{label}) {{ return app::Get().join_ip.empty()?{meaning}:{was}; }}')
    # App dialog endpoints have validated, conditional trailing fields, unlike
    # simple C ABI services. Leave their explicit stack checks intact.
    return s
def generate(here,jobs,source,put,one):
    contract=json.loads(source(here/'desktop_services.json'))
    signatures=json.loads(source(here/'next/profile_signatures.json'))
    registered={n:(slot,o) for slot,(l,o,n) in enumerate(contract)}
    targets={}
    for k,sigs in signatures.items():
        s=prepare(here,k,source(jobs[k]),source,one)
        code=[];pos=0;seen=set()
        for m in API.finditer(s):
            lib,ord,name=m.groups()
            slot,expected=registered[name]
            if str(slot) not in sigs:continue
            if int(ord,0)!=expected or slot in seen:
                raise ValueError(f'Bad provider {k}: {name}')
            seen.add(slot)
            if slot in FRAME_PROTOCOL:continue
            stop=end(s,m.end())
            body=s[m.end():stop]
            visible=re.sub(r'//[^\n]*','',body)
            ids=sorted({*ARG.findall(visible),*WIDE.findall(visible)},key=int)
            check={62:'2345',87:'1234567',88:'01234567',89:'0123',94:'0123458',
                   99:'1234',100:'1234',160:'01234567',161:'01234567',274:'01234567'}.get(slot,sigs[str(slot)])
            if ''.join(ids)!=check or 'ctx.' in visible:
                raise ValueError(f'{k} {name} field mismatch {ids} expected {check}')
            if slot in INLINE:
                literal=' '.join(visible.split())
                if literal not in (f'return {INLINE[slot]};',f'return {hex(INLINE[slot]).upper().replace("0X","0x")};',
                                   'return kErrorSuccess;','constexpr uint8_t noMembership = 0; return noMembership;',
                                   'constexpr uint8_t unknownCountry = 0; return unknownCountry;'):
                    raise ValueError(f'Constant changed {slot} {literal}')
                action=str(INLINE[slot])+'u'; declaration=''; impl=''
            else:
                wide=set(int(x) for x in WIDE.findall(body))
                transformed=read_fields(body,wide)
                if re.search(r'\ba(?:\[|\.|,|\))',re.sub(r'//[^\n]*|"(?:\\.|[^"\\])*"','',transformed)):
                    raise ValueError('Unbound input '+name)
                params=[];arguments=[]
                for i in ids:
                    index=int(i)
                    if index<8:
                        ty='uint64_t' if index in wide else 'uint32_t'
                        params.append(ty+' p'+i)
                        arguments.append(ty+'(ctx.r['+str(index+3)+'])')
                    else:
                        # Pass the host pointer to the trailing field, but do
                        # not dereference it until the original branch does.
                        params.append('const uint8_t* tail'+i)
                        arguments.append('base+uint32_t(ctx.r[1]+'+str(84+8*(index-8))+'u)')
                        transformed=re.sub(r'\bp'+i+r'\b','desktopStackWord(tail'+i+')',transformed)
                prototype='extern "C" uint64_t GammaDesktop_'+name+'('+', '.join(params)+')'
                action='GammaDesktop_'+name+'('+', '.join(arguments)+')'
                declaration=prototype+';'
                impl=prototype+' {'+transformed+'}\n'
            targets[name]=(slot,declaration,action)
            code.extend([s[pos:m.start()],impl,
                f'static void pcAddress_{name}(PPCContext& ctx, [[maybe_unused]] uint8_t* base){{ ctx.r[3]={action}; }}\n',
                f'static const bool pcLink_{name}=(::kernel::RegisterExport(::kernel::Library::{lib},{ord},pcAddress_{name}),true);'])
            pos=stop+1
        if seen!=set(map(int,sigs)):raise ValueError(f'Provider mismatch {k} {seen^set(map(int,sigs))}')
        code.append(s[pos:])
        out=''.join(code)
        if 'desktopStackWord(' in out:
            out='''#include <cstdint>
static uint32_t desktopStackWord(const uint8_t* p) {
    uint32_t v;__builtin_memcpy(&v,p,4);return __builtin_bswap32(v);
}
'''+out
        jobs[k]=put('windows_'+k.replace('/','_').replace('+','')+'.cpp',out)
    return targets,registered

def adapt(here,root,jobs,source,put,one,fast):
    if not fast:raise ValueError('Windows application services require system + video')
    targets,registered=generate(here,jobs,source,put,one)
    from next import system_pc
    hits=Counter()
    remaining=Counter()
    for i in range(128):
        k=f'ppc{i}'
        if k not in jobs:continue
        s=source(jobs[k])
        if 'GammaApi_' not in s:continue
        declarations=set()
        def bind(m):
            name=m[1]
            if name not in targets:
                remaining[registered[name][0]]+=1
                return m[0]
            slot,prototype,action=targets[name]
            hits[slot]+=1
            if prototype:declarations.add(prototype)
            return 'ctx.r[3] = '+action
        updated=CALL.sub(bind,s)
        if updated==s:continue
        updated=DECL.sub(lambda m:'' if m[1] in targets else m[0],updated)
        if declarations:updated='#include <cstdint>\n'+'\n'.join(sorted(declarations))+'\n'+updated
        jobs[k]=put(f'desktop_endpoints_{i}.cpp',updated)
    allowed=FRAME_PROTOCOL|{registered[n][0] for n in system_pc.EXCEPTIONS}
    if set(remaining)!=allowed:raise RuntimeError('Unreviewed register-frame paths '+str(set(remaining)^allowed))
    # Publish a ledger of actual generated call sites, not metadata from
    # before the optimisation passes. Direct operations still may need endian
    # conversion at the boundary, and address-taken imports retain trampolines.
    out=Path(jobs['cpu/dispatch']).parent
    ledger=json.loads(source(out/'pc_linkage.json'))
    video=json.loads(source(out/'video_pc.json'))
    retired={int(n):count for n,count in video['retired_or_constant'].items()}
    fallback={int(n):count for n,count in video['removed_other_sites'].items()}
    for n in (134,135,6):fallback[n]=fallback.get(n,0)+2
    fast=dict(fast)
    raw=Counter()
    for t in ledger['slots']:
        n=t['slot']
        expected=t['abi_sites']
        t['original_abi_sites']=expected
        t['abi_sites']=remaining.get(n,0)
        t['removed_sites']=fallback.get(n,0)
        t['direct_sites']=0
        if n in remaining:category='frame'
        elif n in retired:category='retired video'
        elif n in system_pc.CONSTANTS or n in INLINE:category='inline constant'
        elif n in OFFLINE:category='offline service'
        elif n in fast or n in hits:category='typed'
        elif t['direct']:category='previous PC'
        else:raise RuntimeError('unaccounted '+str(t))
        t['path']=category
        t['direct']=category in ('previous PC','typed')
        if n in hits:t['direct_sites']=hits[n]
        if n in fast:t['direct_sites']=fast[n]-int(video['removed_other_sites'].get(str(n),0))
        if category not in ('previous PC','retired video'):
            got=t['direct_sites']+t['removed_sites']+t['abi_sites']
            if got!=expected:raise RuntimeError(f'Unexpected service count {n}: {got} vs {expected}')
        raw[category]+=1
    msg=(f"PC linkage: {len(ledger['slots'])} functions, {raw['previous PC']+raw['typed']} typed, "
         f"{raw['inline constant']} inlined, {raw['retired video']} retired video, {raw['offline service']} offline, "
         f"{raw['frame']} caller-frame adapters, 0 missing")
    ledger.update(direct=raw['previous PC']+raw['typed'],abi=raw['frame'],abi_sites=sum(remaining.values()),
                  categories=dict(raw),abi_units=len({i for i in range(128)if f'ppc{i}' in jobs and CALL.search(source(jobs[f'ppc{i}']))}),
                  typed_site_counts=hits,retired_video_sites=retired)
    put('pc_linkage.json',json.dumps(ledger,indent=2))
    dispatch=one(source(jobs['cpu/dispatch']),
      'PC linkage: 312 functions, 30 direct Windows services, 282 ABI adapters, 0 missing',msg)
    jobs['cpu/dispatch']=put('desktop_typed_dispatch.cpp',dispatch)
    print(msg,flush=True)
    print(f'PC input contracts: {len(hits)} service endpoints at {sum(hits.values())} sites; {sum(remaining.values())} sites explicitly need a frame',flush=True)
