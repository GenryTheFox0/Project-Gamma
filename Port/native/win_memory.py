"""Use the Windows CRT on normal memory ranges in the title's own hot paths.
The 32-bit boundary remains explicit for buffers passed back to the title.
"""
from pathlib import Path
import re
def native_blocks(root,objects,source,put):
    tree=root/'source/xexrecomp_port/generated/game'
    fill_sites=copy_sites=units=0
    for i in range(128):
        key='ppc'+str(i)
        path=objects.get(key,tree/f'ppc_recomp.{i}.cpp')
        if not path.exists():raise RuntimeError('Missing title unit '+str(i))
        raw=path.read_bytes()
        fill_sites+=raw.count(b'local_sub_82738BA0(ctx, base)')+raw.count(b'__imp__sub_82738BA0(ctx, base)')
        copy_sites+=raw.count(b'__imp__sub_82737FD0(ctx, base)')
        if b'loc_82738BD8:' not in raw and i!=52:continue
        unit=raw.decode('utf-8-sig')
        anchor='loc_82738BD8:'
        if anchor in unit:
            if unit.count(anchor)!=1 or unit.count('loc_82738BF0:')!=1: raise RuntimeError('fill layout changed')
            # Keep the byte prefix, final tail and CR/CTR handoff byte-exact.
            # Contiguous native writes use the same tracked mapping and fault
            # handler as ppc_st32. No GPU watch or page protection is bypassed.
            unit=unit.replace(anchor,'''    {
        const uint64_t bytes=uint64_t(uint32_t(ctr))*16u;
        uint32_t dest=uint32_t(r6);
        if(bytes && bytes<=0x100000000ull-dest){
            std::memset(base+dest,uint8_t(r4),size_t(bytes));
            r6+=bytes;ctr=0;
            goto loc_82738BF0;
        }
    }
loc_82738BD8:''')
            units+=1
        if i==52:
            point='PPC_FUNC(__imp__sub_82737FD0) {'
            if unit.count(point)!=1:raise RuntimeError('copy layout changed')
            unit=unit.replace(point,point+'''
    // The title ABI returns its destination in r3. Aliased physical windows,
    // overlaps, address wrap and special mappings retain the original path.
    {
        const uint32_t dst=uint32_t(ctx.r[3]),src=uint32_t(ctx.r[4]),bytes=uint32_t(ctx.r[5]);
        const uint64_t de=uint64_t(dst)+bytes,se=uint64_t(src)+bytes;
        if(!bytes||dst==src)return;
        if(dst>=65536u && src>=65536u && de<=0x100000000ull && se<=0x100000000ull &&
           (de<=src||se<=dst) && (de<=0xa0000000ull||se<=0xa0000000ull)){
            std::memcpy(base+dst,base+src,bytes);
            return;
        }
    }''')
        objects[key]=put(f'pc_unit_{i}.cpp',unit)
    if fill_sites<900 or copy_sites<860 or units<64:
        raise RuntimeError(f'Unexpected memory functions: {fill_sites}, {copy_sites}, {units}')
    print(f'Windows memory: {units} routines with bulk fill; {fill_sites} fill, {copy_sites} copy sites',flush=True)

def windows_allocations(here,base,source,one,put):
    body=source(base/'obj/memory.cpp')
    body=one(body,'    std::vector<uint8_t> commit;  // per page','    std::vector<uint8_t> commit;  // per page\n    std::vector<uint32_t> permissions{};')
    body=one(body,'        g_committed_pages += on;', '        if(!r.permissions.empty()&&(!on||!c))r.permissions[(p-start)/kPage]=r.protect;\n        g_committed_pages += on;')
    body=one(body,'bool QueryVirtual(uint32_t addr, RegionInfo& out) {', source(here/'pc_protect.inc')+'\nbool QueryVirtual(uint32_t addr, RegionInfo& out) {')
    body=one(body,'    while (n < r->commit.size() && r->commit[n] == c) n++;', '''    const auto protect=[&](uint32_t p){return r->permissions.empty()?r->protect:r->permissions[p];};
    while(n<r->commit.size() && r->commit[n]==c && (!c||protect(n)==protect(page)))++n;''')
    body=one(body,'    out.protect = c ? r->protect : 0;', '    out.protect=c?protect(page):0;')
    return put('pc_memory.cpp',body)
