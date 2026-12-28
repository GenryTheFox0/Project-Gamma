"""Merge local observations, keeping only shader references and Vulkan state."""
from pathlib import Path
import struct,sys,re
from city_warm import archive_records,keys,here,enc
draw=struct.Struct("<4Q14I")

def build(inputs,destination):
    programs={};rows={}
    archive=here.parents[1]/'Gamma-Menu-RU/RU_Game/data/xenon/SHADEREF.ARC'
    refs=archive_records(archive)
    seen=set()
    for catalog in ('shader_list.inc','next/street_shaders.inc'):
        for row in (here/catalog).read_text().splitlines():
            if not row:continue
            raw=bytes(int(x) for x in row.rsplit('{',1)[1].split('}',1)[0].split(','))
            if len(raw)!=84:raise ValueError('Option size')
            seen.add((keys(row)[0],raw[:-2]))
    for folder in inputs:
        for record in draw.iter_unpack((folder/'vk_states.bin').read_bytes()):
            if (not record[0] or record[8] not in (0,2,15) or record[9] or record[10] not in (0,37) or
                any(record[11:14]) or record[14] not in (0,130) or record[15]!=1 or record[16] not in (0,3) or record[17]):
                raise ValueError('Unreviewed Vulkan material')
            rows.setdefault(record,True)
        path=folder/'vk_programs.bin'
        if not path.exists():continue
        for h,meta,opt,key,check in enc.iter_unpack(path.read_bytes()):
            if (h,opt[:-2]) in seen:continue
            stage,words=meta&255,meta>>8
            offset=refs.get((h,words,stage))
            if offset is None or stage>1:raise ValueError('Missing source in SHADEREF')
            seen.add((h,opt[:-2]))
            programs.setdefault((key,check),f'{{0x{h:016x}ull, {{0x{key:016x}ull,0x{check:016x}ull}}, {offset}, {words}, {stage}, {{{",".join(map(str,opt))}}}}},')
    if not 50<=len(rows)<=4096 or not 1<=len(programs)<=512:raise ValueError('Invalid data')
    (destination/'vulkan_states.inc').write_text(''.join(f'{{{{0x{v:016x}ull,0x{v2:016x}ull}},{{0x{pix:016x}ull,0x{p2:016x}ull}},{{'+','.join(str(z)for z in tail)+'}},\n' for v,v2,pix,p2,*tail in rows))
    (destination/'vulkan_extra.inc').write_text('\n'.join(programs.values())+'\n')
    print('Vulkan recipes',len(rows),'extra programs',len(programs))
if __name__=='__main__':build(list(map(Path,sys.argv[1:])),Path(__file__).parent)
