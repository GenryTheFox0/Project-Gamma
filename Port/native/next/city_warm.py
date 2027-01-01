"""Create extra PC startup recipes from isolated game runs.

Inputs are read only. The output contains identifiers, offsets, options and
render states. No captured shader, driver or asset payload is copied. Unseen
variants use the ordinary synchronous path so a draw is never dropped.
"""
import argparse,json,re,sys
from pathlib import Path
here=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(here))
from shader_catalog import archive_records,pipelines,shader_row,state_row,variants
def keys(s):return tuple(int(k,16) for k in re.findall(r'0x([a-fA-F0-9]+)ull',s))
def generate(paths,dest):
    refs=archive_records()
    known={keys(s)[1:] for s in (here/'shader_list.inc').read_text().splitlines() if s}
    old=set((here/'pipeline_list.inc').read_text().splitlines())
    more={};extra=set();miss=set()
    for path in paths:
        usage=path/'shader_usage.bin'
        for key,variant in variants(usage) if usage.is_file() else ():
            if key in known:continue
            at=refs.get(variant[:3])
            if at is None:miss.add(variant[0]);continue
            more.setdefault(key,shader_row(key,variant,at))
        extra.update(state_row(vertex,pixel,state[16:]) for state,vertex,pixel in pipelines(path/'cache'))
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
