"""Create extra PC startup recipes from isolated game runs.

Inputs are read only. The output contains identifiers, offsets, options and
render states. No captured shader, driver or asset payload is copied. Unseen
variants use the ordinary synchronous path so a draw is never dropped.
"""
import argparse,json,re,struct,sys,hashlib
from pathlib import Path
here=Path(__file__).resolve().parents[1]
enc=struct.Struct('<QI84sQQ')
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
def archive_records(arc):
    blob=arc.read_bytes()
    records={}
    for m in re.finditer(rb'\x10\x2a\x11[\x00\x01]',blob):
        at=m.start()
        if at+28>len(blob):continue
        stage,vsz,psz,_,_,_,desc=struct.unpack_from('>7I',blob,at)
        if not 36<=desc<=vsz-8 or at+vsz+psz>len(blob):continue
        off,size=struct.unpack_from('>II',blob,at+desc)
        if off+size>psz or size%12 or not 0<size<=65536:continue
        start=at+vsz+off
        src=blob[start:start+size]
        code=b''.join(src[i:i+4][::-1] for i in range(0,len(src),4))
        records[(hash64(code),size//4,1-(stage&1))]=start
    return records
def keys(s):return tuple(int(k,16) for k in re.findall(r'0x([a-fA-F0-9]+)ull',s))
def variants(folder):
    stream=folder/'shader_usage.bin'
    if stream.is_file():
        for h,meta,opt,key,check in enc.iter_unpack(stream.read_bytes()):
            yield (key,check),(h,meta>>8,meta&255,opt)
def states(folder):
    path=folder/'cache'
    b=(path/'shaders.bin').read_bytes()
    at=8; shader={}
    while at+24<=len(b):
        key,check,size,_=struct.unpack_from('<QQII',b,at); at+=24
        if at+size>len(b):break
        if size and b[at:at+4]==b'DXBC':shader[b[at:at+size]]=(key,check)
        at+=size
    b=(path/'pipelines.bin').read_bytes()
    if struct.unpack_from('<II',b)!=(0x32505358,112):raise ValueError('Unrecognised pipeline cache')
    at=8
    while at+112<=len(b):
        k=b[at:at+96]
        vs,ps,driver,_=struct.unpack_from('<4I',b,at+96);at+=112
        if at+vs+ps+driver>len(b):break
        v=shader.get(b[at:at+vs]);p=shader.get(b[at+vs:at+vs+ps]) if ps else (0,0)
        if v and p:
            state=','.join(map(str,k[16:]))
            yield f'{{{{0x{v[0]:016x}ull,0x{v[1]:016x}ull}},{{0x{p[0]:016x}ull,0x{p[1]:016x}ull}},{{'+state+'}},'
        at+=vs+ps+driver
def generate(paths,dest):
    archive=here.parents[1]/'Gamma-Menu-RU/RU_Game/data/xenon/SHADEREF.ARC'
    refs=archive_records(archive)
    known={keys(s)[1:] for s in (here/'shader_list.inc').read_text().splitlines() if s}
    old=set((here/'pipeline_list.inc').read_text().splitlines())
    more={};extra=set();miss=set()
    for path in paths:
        for (key,check),(h,words,stage,options) in variants(path):
            if (key,check) in known:continue
            at=refs.get((h,words,stage))
            if at is None:miss.add(h);continue
            line=f'{{0x{h:016x}ull, {{0x{key:016x}ull,0x{check:016x}ull}}, {at}, {words}, {stage}, {{{",".join(map(str,options))}}}}},'
            more.setdefault((key,check),line)
        extra.update(states(path))
    all_keys=known|set(more)|{(0,0)}
    clean=sorted(s for s in extra-old if keys(s)[:2] in all_keys and keys(s)[2:] in all_keys)
    if not more or not clean or len(more)>512 or len(clean)>2048:raise ValueError('Unexpected city trace coverage')
    dest.mkdir(exist_ok=True,parents=True)
    (dest/'street_shaders.inc').write_text('\n'.join(sorted(more.values()))+'\n',encoding='ascii')
    (dest/'street_pipelines.inc').write_text('\n'.join(clean)+'\n',encoding='ascii')
    print(json.dumps(dict(old_shaders=len(known),new_shaders=len(more),old_states=len(old),new_states=len(clean),
          skipped_hashes=len(miss),unused_states=len(extra-old)-len(clean))))
def adapt(here,jobs,source,put,one):
    d=source(jobs['gpu/d3d12'])
    for a,b in [('shader_list.inc','street_shaders.inc'),('pipeline_list.inc','street_pipelines.inc')]:
        v=source(here/a)
        extra=source(here/'next'/b)
        if not v or not extra or len(extra.splitlines())>2048:raise ValueError(b)
        d=one(d,v,v+'\n'+extra)
        print(f'PC prewarm {b} {len(v.splitlines())}+{len(extra.splitlines())}',flush=True)
    jobs['gpu/d3d12']=put('city_preload_display.cpp',d)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--dest',type=Path,required=True)
    p.add_argument('paths',nargs='+',type=Path)
    opt=p.parse_args()
    generate(opt.paths,opt.dest)
