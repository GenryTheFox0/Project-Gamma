"""Index native shader variants using only identifiers, options and archive offsets."""
from pathlib import Path
import collections,struct,re,sys,json
here=Path(__file__).parent.resolve()
archive=here.parents[1]/'Gamma-Menu-RU/RU_Game/data/xenon/SHADEREF.ARC'
blob=archive.read_bytes()
def hash64(code):
    mask=(1<<64)-1
    mul=0x9E3779B97F4A7C15
    h=len(code)*mul&mask
    top=len(code)&~7
    for v, in struct.iter_unpack('<Q',code[:top]):
        h=((h^v)*mul)&mask
        h^=h>>29
    h=((h^int.from_bytes(code[top:],'little'))*mul)&mask
    return h^(h>>32)
assets={}
for m in re.finditer(rb'\x10\x2a\x11[\x00\x01]',blob):
    at=m.start()
    stage,vsz,psz,_,_,_,desc=struct.unpack_from('>7I',blob,at)
    if not 36<=desc<vsz or at+vsz+psz>len(blob):continue
    off,size=struct.unpack_from('>II',blob,at+desc)
    if off+size>psz or size%12 or not 0<size<=65536:continue
    start=at+vsz+off
    src=blob[start:start+size]
    code=b''.join(src[i:i+4][::-1] for i in range(0,len(src),4))
    assets[(hash64(code),size//4,1-(stage&1))]=start
records={}
enc=struct.Struct('<QI84sQQ')
for run in sys.argv[1:]:
    raw=(here.parent/'QA'/run/'shader_usage.bin').read_bytes()
    for h,meta,opt,key,check in enc.iter_unpack(raw):
        records.setdefault((key,check),(h,meta,opt))
print('archive',len(assets),'variants',len(records))
lines=[]
miss=[]
for (key,check),(h,meta,opt) in records.items():
    count,stage=meta>>8,meta&255
    offset=assets.get((h,count,stage))
    if offset is None:
        miss.append(f'{h:016x}');continue
    lines.append(f'{{0x{h:016x}ull, {{0x{key:016x}ull,0x{check:016x}ull}}, {offset}, {count}, {stage}, {{{",".join(map(str,opt))}}}}},')
print('matched',len(lines),'missing',len(miss),miss[:8])
if len(lines)<25:raise RuntimeError('Insufficient coverage')
(here/'shader_list.inc').write_text('\n'.join(lines)+'\n')
(here/'out/shader_report.json').write_text(json.dumps({'matched':len(lines),'missing':miss,'sources':sys.argv[1:]},indent=2))
