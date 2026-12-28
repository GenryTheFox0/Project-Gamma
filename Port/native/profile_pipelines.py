from pathlib import Path
import struct
from profile_shaders import here,sys
# No adapter binaries or bytecode stored. Rebuild the validated state from the
# player's own compiled shader cache and the current adapter at run time.
signatures={}
for tag in sys.argv[1:]:
    root=here.parent/'QA'/tag/'cache'
    b=(root/'shaders.bin').read_bytes()
    at=8; shader={}
    while at+24<=len(b):
        key,check,size,crc=struct.unpack_from('<QQII',b,at); at+=24
        if at+size>len(b):break
        shader[b[at:at+size]]=(key,check)
        at+=size
    b=(root/'pipelines.bin').read_bytes()
    assert struct.unpack_from('<II',b)==(0x32505358,112)
    at=8
    while at+112<=len(b):
        k=b[at:at+96]
        vs,ps,driver,_=struct.unpack_from('<4I',b,at+96);at+=112
        if at+vs+ps+driver>len(b):break
        vertex=shader.get(b[at:at+vs])
        pixel=shader.get(b[at+vs:at+vs+ps]) if ps else (0,0)
        if vertex and pixel:signatures[k]=(vertex,pixel)
        at+=vs+ps+driver
lines=[]
for k,((v1,v2),(p1,p2)) in signatures.items():
    line=f'{{{{0x{v1:016x}ull,0x{v2:016x}ull}},{{0x{p1:016x}ull,0x{p2:016x}ull}},{{'+','.join(str(v) for v in k[16:])+'}},'
    lines.append(line)
print('pipeline recipes',len(lines))
(here/'pipeline_list.inc').write_text('\n'.join(lines)+'\n')
