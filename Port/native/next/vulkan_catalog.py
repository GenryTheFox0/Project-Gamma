"""Merge local observations, keeping only shader references and Vulkan state."""
from pathlib import Path
import struct,sys
from city_warm import here,keys
from shader_catalog import archive_records,shader_row,state_row,variants
draw=struct.Struct("<4Q14I")

def build(inputs,destination):
    programs={};rows={}
    refs=archive_records()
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
        for key,variant in variants(path):
            h,_,stage,opt=variant
            if (h,opt[:-2]) in seen:continue
            offset=refs.get(variant[:3])
            if offset is None or stage>1:raise ValueError('Missing source in SHADEREF')
            seen.add((h,opt[:-2]))
            programs.setdefault(key,shader_row(key,variant,offset))
    if not 50<=len(rows)<=4096 or not 1<=len(programs)<=512:raise ValueError('Invalid data')
    (destination/'vulkan_states.inc').write_text(''.join(state_row((v,v2),(pix,p2),tail)+'\n' for v,v2,pix,p2,*tail in rows))
    (destination/'vulkan_extra.inc').write_text('\n'.join(programs.values())+'\n')
    print('Vulkan recipes',len(rows),'extra programs',len(programs))
if __name__=='__main__':build(list(map(Path,sys.argv[1:])),Path(__file__).parent)
