"""Emit x64 dispatch sites, preserving only externally visible address tags."""
from pathlib import Path
import re
from gamma_edition import PROFILE
CALL=re.compile(r'ppc_call\(ctx, base, (uint32_t\(ctr\)|t), 0x82110000u, 3401238\)')
def adapt(here,root,jobs,source,put,one):
    # All generated indirect call sites consume the same verified USA range.
    # Inline this small resolver at the sites; an unqualified native address
    # supplied by arbitrary game data can never be called.
    tree=root/'source/xexrecomp_port/generated/game'
    implementation=source(here/'next/native_entries.hpp').split('#pragma once\n',1)[1]
    units=total=0
    for i in range(128):
        key='ppc'+str(i)
        path=jobs.get(key,tree/f'ppc_recomp.{i}.cpp')
        buf=path.read_bytes()
        if b'ppc_call(' not in buf:continue
        unit=buf.decode('utf-8-sig')
        unit,n=CALL.subn(r'gamma_entry::call(ctx,base,\1)',unit)
        if 'ppc_call(' in unit or 'ctx.table[' in unit:raise ValueError('Unknown indirect branch '+key)
        if not n:continue
        unit=one(unit,'#include "ppc_recomp_shared.h"','#include "ppc_recomp_shared.h"\n'+implementation)
        units+=1;total+=n
        jobs[key]=put(f'pc_calls_{i}.cpp',unit)
    if not (units>=75 and 13000<=total<=13657):raise ValueError(f'Unexpected sites {total} in {units}')
    print(f'PC x64: {total} native indirect calls in {units} units',flush=True)
    boot=source(jobs['kernel/boot'])
    # Address data only exists as staging while symbols are being bound.
    boot=one(boot,'static std::array<uint32_t,slots> targets{};', 'static std::vector<uint32_t> targets(slots);')
    boot=one(boot,'uint32_t NativeTarget(uint32_t slot){','void ReleaseJumpInput(){std::vector<uint32_t>().swap(targets);}\nuint32_t NativeTarget(uint32_t slot){')
    boot=one(boot,'if(!mounted||slot<gamma16::kFirst','if(targets.empty()||!mounted||slot<gamma16::kFirst')
    jobs['kernel/boot']=put('pc_load_entries.cpp',boot)
    threads=one(source(jobs['kernel/threads']),'    ctx.table = dispatch::Table();','    ctx.table = nullptr;  // No per-thread instruction map.')
    jobs['kernel/threads']=put('pc_call_threads.cpp',threads)
    d='#include "cpu/ppc_ops.h"\n'+source(jobs['cpu/dispatch'])
    marker='namespace {\n\nstd::vector<PPCFunc*> g_table;  // one slot per code word'
    d=one(d,marker, implementation+'\n'+source(here/'next/native_entries.inc')+'''
namespace gamma_data { uint32_t NativeTarget(uint32_t); void ReleaseJumpInput(); }
namespace {''')
    d=one(d,'PPCFunc* const* Table() { return g_table.data(); }','')
    d=one(d,'    g_table.assign((g_hi - g_lo) / 4, nullptr);','''    if(g_lo!=gamma_entry::first || g_hi!=gamma_entry::end){
        LOGE("PC entry range mismatch");std::abort();
    }''')
    d=one(d,'        if (InCode(m->guest)) g_table[(m->guest - g_lo) / 4] = m->host;', '''        if(!gamma_entry::add(m->guest)){
            LOGE("PC duplicate or invalid symbol %08x",m->guest);std::abort();
        }''')
    first=d.index('    LOGR("dispatch: %zu functions over')
    last=d.index('    // The desktop build neither commits',first)
    d=d[:first]+'''    if(!gamma_entry::add(0x8287BFC0u)||!gamma_entry::add(0x8287C800u)||
       !gamma_entry::add(0x8287CDF0u)||!gamma_entry::finish(n+3)){
        LOGE("PC entry count mismatch");std::abort();
    }
    for(const auto* m=g_mappings;m->host;++m)gamma_entry::install(m->guest,m->host);
    gamma_entry::install(0x8287BFC0u,folded_8287BFC0);
    gamma_entry::install(0x8287C800u,folded_8287C800);
    gamma_entry::install(0x8287CDF0u,folded_8287CDF0);
    const auto linked=gamma_entry::linkEdges(gamma_data::NativeTarget);
    if(linked!='''+str(PROFILE['jumps'])+'''){
        LOGE("PC invalid jump targets");std::abort();
    }
    gamma_data::ReleaseJumpInput();
    LOGR("PC x64: %zu native functions, %zu resolved jumps, %zu bytes",n+3,linked,gamma_entry::bytes());
''' +d[last:]
    d=one(d,'''    if (!InCode(guest) || (guest & 3)) return nullptr;
    return g_table[(guest - g_lo) / 4];''','    return gamma_entry::plain(guest);')
    d=one(d,'namespace gamma_data { uint32_t NativeTarget(uint32_t); }\nvoid ppc_icall','void ppc_icall')
    first=d.index('    if (PPCFunc* f = dispatch::Find(target))')
    last=d.index('    LOGE("indirect call to',first)
    d=d[:first]+'''    if(auto fn=gamma_entry::resolve(ctx,target))return fn(ctx,base);
    if(auto fn=HostThunkFn(target))return fn(ctx,base);
''' +d[last:]
    if 'g_table' in d:raise RuntimeError('Unconverted sparse table')
    jobs['cpu/dispatch']=put('pc_entry_dispatch.cpp',d)
