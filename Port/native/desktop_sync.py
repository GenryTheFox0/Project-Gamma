"""Link the USA title's lock, clock, TLS and word operations to Windows.
The call sites pass only the scalars used by each implementation. No register
file lookup, guest function table, or dispatch allocation in the common path.
"""
from pathlib import Path
import re
from collections import Counter

# Import index, ordinal, number of arguments excluding the backing bytes, symbol.
INDEX={
    171:(0x130,1,'Leave'),172:(0x125,1,'Enter'),
    177:(0x126,3,'FillWords'),180:(0x11B,3,'CompareWords'),
    182:(0x12E,1,'Init'),196:(0x141,1,'TryEnter'),197:(0x12F,1,'Init'),
    201:(0x152,0,'TlsNew'),202:(0x154,1,'TlsRead'),203:(0x155,2,'TlsWrite'),
    204:(0x153,1,'TlsFree'),288:(0x84,1,'Time'),
    198:(0xB4,2,'Drop'),199:(0xB1,1,'Take'),230:(0x89,1,'Unlock'),
    231:(0x4D,1,'Lock'),296:(0x85,0,'Begin'),297:(0xB3,1,'Restore'),
    301:(0xAE,1,'TryLock'),
}
SIGNATURES={name:n for key,n,name in INDEX.values()}
def signature(name):
    args=''.join(',uint32_t '+s for s in 'xyz'[:SIGNATURES[name]])
    return 'extern "C" uint32_t GammaWin'+name+'(uint8_t* mem'+args+')'
def call(name,ctx,mem):
    args=''.join(',uint32_t('+ctx+'.r['+str(i+3)+'])' for i in range(SIGNATURES[name]))
    return ctx+'.r[3]=GammaWin'+name+'('+mem+args+')'

def services(here,jobs,source,put,one):
    win=source(here/'win_platform.cpp')
    start=win.index('void init(PPCContext&')
    end=win.index('struct Binding',start)
    # Share the tested implementations of bulk memory operations in the two
    # directions. Their only context input was r3, r4 and r5.
    memory=win[win.index('void fillWords(',start):end]
    for old,new in (('fillWords','FillWords'),('compareWords','CompareWords')):
        memory=one(memory,'void '+old+'(PPCContext& c,uint8_t* b){',signature(new)+'{auto* b=mem;')
    for index,name in enumerate('xyz'):memory=memory.replace('uint32_t(c.r['+str(index+3)+'])',name)
    memory=memory.replace('c.r[3]=','return ')
    if 'c.r' in memory:raise ValueError('Unexpected bulk operation')
    bodies={
        'Enter':'lock(mem,x).enter(kernel::Current()->kthread);return 0;',
        'Leave':'lock(mem,x).leave();return 0;',
        'Init':'lock(mem,x).initialize(x);return 0;',
        'TryEnter':'return lock(mem,x).tryEnter(kernel::Current()->kthread);',
        'TlsNew':'return locals.acquire();','TlsRead':'return locals.read(x);',
        'TlsWrite':'return locals.write(x,y);','TlsFree':'return locals.release(x);',
        'Time':'FILETIME t;GetSystemTimePreciseAsFileTime(&t);kernel::W64(x,(uint64_t(t.dwHighDateTime)<<32)|t.dwLowDateTime);return 0;',
        'Lock':'pc_sync::acquireWord(reinterpret_cast<uint32_t*>(mem+x),kernel::Current()->kthread);return 0;',
        'Unlock':'pc_sync::releaseWord(reinterpret_cast<uint32_t*>(mem+x));return 0;',
        'Take':'GammaWinLock(mem,x);return pc_sync::exchangeLevel(2);',
        'Drop':'GammaWinUnlock(mem,x);return pc_sync::exchangeLevel(uint8_t(y));',
        'Begin':'return pc_sync::exchangeLevel(2);',
        'Restore':'return pc_sync::exchangeLevel(uint8_t(x));',
        'TryLock':'return pc_sync::attemptWord(reinterpret_cast<uint32_t*>(mem+x),kernel::Current()->kthread);'
    }
    definitions='\n'.join(signature(n)+'{'+impl+'}' for n,impl in bodies.items())
    adapters='\n'.join('static void bridge'+n+'(PPCContext& c,uint8_t* b){'+call(n,'c','b')+';}' for n in SIGNATURES)
    table='\n'.join(f'    {{0x{key:X},bridge{name}}},' for key,n,name in INDEX.values())
    start_end=win.index('const bool installed=',end)
    win=win[:start]+'}\n'+memory+'\n'+definitions+'\nnamespace {\n'+adapters+'\nstruct Binding{uint32_t id;PPCFunc* function;};\nconstexpr Binding services[]={\n'+table+'\n};\n'+win[start_end:]
    win+="""
namespace kernel {
uint8_t TakeDisplayLock(uint32_t address){return uint8_t(gamma_pc::GammaWinTake(g_base,address));}
void DropDisplayLock(uint32_t address,uint8_t prior){gamma_pc::GammaWinDrop(g_base,address,prior);}
}
"""
    jobs['+win_platform']=put('desktop_platform.cpp',one(win,'#include "pc_locks.hpp"','#include "pc_locks.hpp"\n'+source(here/'desktop_sync.hpp').removeprefix('#pragma once')))
    # Remove the old yield loop, its per-thread shadow and the duplicate
    # handlers. Indirect exports are bound to the same functions as above.
    kernel=source(jobs['kernel/xboxkrnl'])
    for a,b in [('thread_local uint8_t t_irql','int64_t TimeoutOf('),
                ('// the lock word holds its owner','Thread* ThreadAt('),
                ('KERNEL_EXPORT(0x85, KeRaiseIrqlToDpcLevel)','KERNEL_EXPORT(0x5F, KeEnterCriticalRegion)'),
                ('uint8_t TakeDisplayLock(uint32_t key)','// time\n'),
                ('KERNEL_EXPORT(0xAE, KeTryToAcquireSpinLockAtRaisedIrql)','KERNEL_EXPORT(0x0A, ExAllocatePoolWithTag)')]:
        start=kernel.index(a);end=kernel.index(b,start)
        kernel=kernel[:start]+kernel[end:]
    jobs['kernel/xboxkrnl']=put('desktop_system.cpp',kernel)

def adapt(here,root,jobs,source,put,one):
    services(here,jobs,source,put,one)
    tree=root/'source/xexrecomp_port/generated/game'
    mapping=source(tree/'ppc_func_mapping.cpp').split('const PPCImport PPCImports[] = {',1)[1]
    imports=re.findall(r'\{"([^"]+)",\s*(\d+)\}',mapping)
    for i,(ordinal,_,name) in INDEX.items():
        if imports[i]!=('xboxkrnl.exe',str(ordinal)):raise ValueError('Unexpected system slot '+name)
    expected=Counter()
    pat=re.compile(r'ppc_import\(ctx, base, (\d+)\)')
    count=0
    for i in range(128):
        key='ppc'+str(i)
        file=jobs.get(key,tree/f'ppc_recomp.{i}.cpp')
        buf=file.read_bytes()
        if b'ppc_import(ctx, base, ' not in buf:continue
        unit=buf.decode('utf-8-sig')
        required=set()
        def bind(m):
            slot=int(m[1])
            if slot not in INDEX:return m[0]
            expected[slot]+=1
            name=INDEX[slot][2]
            required.add(name)
            return call(name,'ctx','base')
        unit=pat.sub(bind,unit)
        if not required:continue
        count+=1
        preamble='#include <cstdint>\n'+'\n'.join(signature(n)+';' for n in sorted(required))
        jobs[key]=put(f'desktop_unit_{i}.cpp',preamble+'\n'+unit)
    if set(expected)!=set(INDEX) or sum(expected.values())<900:raise ValueError(f'Unexpected service set {expected}')
    print(f'Direct PC operations: {len(expected)} bindings at {sum(expected.values())} sites in {count} units',flush=True)
