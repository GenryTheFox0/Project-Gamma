"""Bind the 35 call sites needing trailing arguments or a fault origin.

The host router never receives a CPU context. The compiled game still has
address-taken entry points, and only the game can call its own C filters.
"""
from collections import Counter
import json,re
from pathlib import Path
from next.services import API,CALL,DECL,end

SLOTS={
    'XamShowVoiceMailUI':(118,2,'offline service'),
    'XamShowMessageBoxUI':(124,2,'typed'),
    'XamShowMessageBoxUIEx':(130,2,'typed'),
    '__C_specific_handler':(148,1,'terminal error'),
    'KeBugCheckEx':(178,9,'terminal error'),
    'RtlRaiseException':(184,5,'exception filters'),
    'KeBugCheck':(200,11,'terminal error'),
    'RtlUnwind':(205,3,'terminal error'),
}

def call(name):
    sp='uint32_t(ctx.r[1])'
    if name=='RtlRaiseException':return 'GAMMA_DISPATCH_FILTERS(ctx,base)'
    if name=='XamShowVoiceMailUI':return 'ctx.r[3]=GammaDesktopMail('+sp+')'
    if name in ('XamShowMessageBoxUI','XamShowMessageBoxUIEx'):
        fields=','.join(f'uint32_t(ctx.r[{i}])' for i in (4,5,6,7,8,10))
        return f'ctx.r[3]=GammaDesktopPrompt({sp},{fields},'+('true)' if name.endswith('Ex') else 'false)')
    cause,count={'KeBugCheck':(0,1),'KeBugCheckEx':(1,5),'RtlUnwind':(2,2),'__C_specific_handler':(3,0)}[name]
    fields=','.join(f'uint32_t(ctx.r[{3+i}])' if i<count else '0u' for i in range(5))
    return f'GammaTerminalFault({cause}u,uint32_t(ctx.lr),{sp},{fields})'

def prompts(s,one):
    s=one(s,'''bool StackAvailable(const Args& a, uint32_t last) {
    uint32_t stack = uint32_t(a.ctx.r[1]);''','''bool StackAvailable(uint32_t stack, uint32_t last) {''')
    start=s.index('uint32_t Message(const Args& a, bool extended) {')
    op=s.index('{',start)+1
    close=end(s,op)
    body=one(s[op:close],'StackAvailable(a,','StackAvailable(stack,')
    body=one(body,'a[extended ? 8 : 7], completion = a[extended ? 9 : 8];',
             '''extended ? R32(stack+kFirstStackArg) : output;
    const uint32_t completion = R32(stack+kFirstStackArg+(extended?kStackSlot:0));''')
    body=one(body,'    uint32_t count = a[3];\n','')
    for index,name in ((1,'caption'),(2,'body'),(4,'options'),(5,'selected')):
        body=body.replace(f'a[{index}]',name)
    if 'a[' in body:raise ValueError('Unbound dialog argument')
    return s[:start]+'''extern "C" uint64_t GammaDesktopPrompt(uint32_t stack,uint32_t caption,uint32_t body,
        uint32_t count,uint32_t options,uint32_t selected,uint32_t output,bool extended){'''+body+s[close:]

def finish(here,root,jobs,source,put,one):
    out=Path(jobs['cpu/dispatch']).parent
    ledger=json.loads(source(out/'pc_linkage.json'))
    rows={t['name']:t for t in ledger['slots'] if t['path']=='frame'}
    if set(rows)!=set(SLOTS) or len(ledger['slots'])!=312:raise ValueError('Unexpected title mapping')
    header=source(here/'next/fault_portal.hpp').replace('#pragma once\n','')+'\n'
    seen=set()
    for key in ('kernel/rtl','kernel/xboxkrnl','xam/xam'):
        s=source(jobs[key])
        if key=='xam/xam':s=prompts(s,one)
        code=[header]
        if key=='kernel/rtl':
            code.append('#include <iterator>\n#include <vector>\n#include <cstdlib>\n#include "cpu/dispatch.h"\n')
            a=s.index('// exceptions: each frame')
            b=s.index('GAMMA_LINKED_API(',a)
            s=s[:a]+source(here/'next/fault_windows.inc')+'\n'+s[b:]
        at=0
        for match in API.finditer(s):
            lib,ordinal,name=match.groups()
            last=end(s,match.end())
            slot,sites,_=SLOTS[name]
            row=rows[name]
            if (name in seen or int(ordinal,16)!=row['ordinal'] or row['implementation']!=key or
                    row['slot']!=slot or row['abi_sites']!=sites or lib!=('Xam' if key=='xam/xam' else 'Kernel')):
                raise ValueError('Unexpected service identity '+name)
            code.append(s[at:match.start()])
            if name=='XamShowVoiceMailUI':
                body=one(s[match.end():last],'desktop::StackAvailable(a, 12)','desktop::StackAvailable(stack, 12)')
                body=one(body,'a[12]','R32(stack+kFirstStackArg+4*kStackSlot)')
                code.append('extern "C" uint64_t GammaDesktopMail(uint32_t stack){'+body+'}\n')
            code.append(f'static void pcAddress_{name}(PPCContext& ctx, [[maybe_unused]] uint8_t* base){{ {call(name)}; }}\n')
            code.append(f'static const bool pcLink_{name}=(::kernel::RegisterExport(::kernel::Library::{lib},{ordinal},pcAddress_{name}),true);')
            at=last+1
            seen.add(name)
        code.append(s[at:])
        result=''.join(code)
        if API.search(result):raise ValueError('Leftover definition in '+key)
        jobs[key]=put('pc_final_'+key.replace('/','_')+'.cpp',result)
    if seen!=set(rows):raise ValueError('Missing services '+str(set(rows)-seen))
    hits=Counter()
    units={}
    def bind(m):
        hits[m[1]]+=1
        return call(m[1])
    for i in range(128):
        k=f'ppc{i}'
        if k not in jobs:continue
        s=source(jobs[k])
        if 'GammaApi_' not in s:continue
        units[k]=dict(Counter(CALL.findall(s)))
        s=DECL.sub('',CALL.sub(bind,s))
        if 'GammaApi_' in s:raise ValueError('Unbound service '+k)
        jobs[k]=put(f'pc_final_title_{i}.cpp',header+s)
    if dict(hits)!={n:count for n,(_,count,_) in SLOTS.items()}:raise ValueError('Callsite drift '+str(hits))
    for name,row in rows.items():
        slot,n,category=SLOTS[name]
        row.update(abi_sites=0,direct_sites=n,path=category,direct=category=='typed')
        if category=='typed':ledger['typed_site_counts'][str(slot)]=n
    categories=Counter(row['path'] for row in ledger['slots'])
    direct=categories['typed']+categories['previous PC']
    ledger.update(direct=direct,abi=0,abi_sites=0,abi_units=0,categories=dict(categories),
                  final_bindings=units,address_taken_bridges_retained=True,
                  unsupported_nonlocal_unwind=True)
    if sum(categories.values())!=312 or categories['frame'] or sum(hits.values())!=35:
        raise ValueError('Service ledger incomplete')
    put('pc_linkage.json',json.dumps(ledger,indent=2))
    msg=(f"PC linkage: {len(ledger['slots'])} functions, {direct} typed, {categories['inline constant']} inlined, "
         f"{categories['retired video']} retired video, {categories['offline service']} offline, "
         f"{categories['terminal error']} terminal, {categories['exception filters']} filter path, 0 caller-frame adapters, 0 missing")
    old=source(jobs['cpu/dispatch'])
    marker=re.findall(r'PC linkage: 312 functions, [^"\n]*?0 missing',old)
    if len(marker)!=1:raise ValueError('Unrecognised linkage banner')
    jobs['cpu/dispatch']=put('pc_final_dispatch.cpp',one(old,marker[0],msg))
    print(msg,flush=True)
    print(f'PC final services: {len(hits)} endpoints across {sum(hits.values())} sites in {len(units)} units',flush=True)
