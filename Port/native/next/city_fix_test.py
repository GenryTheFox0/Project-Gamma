"""Exercise the actual city overlays on a private PC test build, offline.
python -B next/city_fix_test.py --baseline <Next overlay directory> --work <private test directory> --syntax
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys
n=Path(__file__).resolve().parents[1]
root=n.parents[1]
sdk=root/'build/_deps/hulk_xex_sdk-src/runtime'
sys.path.insert(0,str(n))
from next import city_fix,distance_lod


def source(p):return Path(p).read_text(encoding="utf-8-sig")
def one(txt,old,new):
    if txt.count(old)!=1:raise ValueError((old,txt.count(old)))
    return txt.replace(old,new)
def part(text,a,b):
    s=text.index(a)
    return text[s:text.index(b,s+len(a))]
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--baseline',required=True,type=Path)
    parser.add_argument('--work',required=True,type=Path)
    parser.add_argument('--syntax',action='store_true')
    parser.add_argument('--datasets',action='store_true',help='Cross-check the five decoded members in the two DATASETS archives')
    args=parser.parse_args()
    d=args.baseline.resolve();z=args.work.resolve()
    if z==d or d in z.parents or z in d.parents or (z/'GAMMA.exe').exists():
        raise ValueError('Use a private working directory')
    z.mkdir(parents=True,exist_ok=True)
    def put(name,text):
        p=z/name;p.write_text(text,encoding='utf-8');return p
    def run(cmd,stdin=None):
        env={k:v for k,v in os.environ.items() if not k.startswith('GAMMA_QA_')}
        p=sp.run(cmd,cwd=z,env=dict(env,TEMP=str(z),TMP=str(z)),capture_output=True,input=stdin,
                 creationflags=sp.IDLE_PRIORITY_CLASS|sp.CREATE_NO_WINDOW,timeout=140)
        if p.stderr:print(p.stderr.decode(errors='replace'),flush=True)
        if p.stdout:print(p.stdout.decode(errors='replace'),flush=True)
        if p.returncode:raise RuntimeError('Test command failed with '+str(p.returncode))
        return p.stdout.decode(errors='replace')
    jobs={'+settings':n/'coop/settings.cpp','+menu':n/'ui/menu.cpp','kernel/files':d/'api_kernel_files.cpp'}
    for i in [7,11,14,38,44,46]:
        jobs['ppc'+str(i)]=next(d/f'{p}_{i}.cpp' for p in ['data_pc_unit','linked_unit','desktop_unit','pc_unit'] if (d/f'{p}_{i}.cpp').exists())
    city_fix.adapt(n,jobs,source,put,one)
    del jobs['ppc38']
    menu=source(jobs['+menu'])
    fragment=part(menu,'// The PC page is a view','#include "frontend_awards.inc"')
    fragment=fragment.replace(part(fragment,' int focus(Guest&',' void act('),'')
    t=one(source(n/'next/city_fix_test.cpp'),'// MENU_FRAGMENT',fragment)
    t=one(t,'// ARCHIVE_FRAGMENT',source(n/'next/city_fix_archive.inc')+'\n'+
          distance_lod.implementation(n,source,one)+'\n'+source(n/'next/distance_dataset.inc'))
    t=one(t,'// DATASET_TEST_FRAGMENT',source(n/'next/distance_test.cpp'))
    t=one(t,'// RENDER_FRAGMENT',source(n/'next/city_fix_render.inc'))
    src=put('probe.cpp',t)
    exe=z/'city_probe.exe'
    inputs=[root/'Beta4/Play/RU_Game/data/xenon/QUICKDAT.ARC',
            root/'Beta4/Play/TRG/Base/IncredibleHulk/games/incredible_hulk/game/data/xenon/QUICKDAT.ARC',
            root/'Beta4/Play/RU_Game/data/xenon/OBJECTS.ARC']
    extra=[f.parent/'DATASETS.ARC' for f in inputs[:2]] if args.datasets else []
    def signatures():
        return {str(p):digest(p) for p in inputs+extra}
    hashes=signatures()
    plan=json.loads(sp.check_output(['ninja','-C',root/'build','-t','compdb','-x']))
    def flags(k):
        label='app/main' if k=='+settings' else 'cpu/dispatch' if k.startswith('+') else ('ppc_recomp.'+k[3:] if k.startswith('ppc') else k)
        [j]=[j for j in plan if 'HulkXexNative.dir/' in j['output'] and j['output'].endswith('/'+label+'.cpp.obj')]
        cc=j['command'].split(' -MD -MT ')[0].split()
        for path in (n/'base',n,n/'ui',n/'base/ui',n/'base/mods',(sdk/k).parent):
            cc.extend(['-I',path])
        if k.startswith('+'):cc.append('-DNOMINMAX')
        return cc
    run(flags('+settings')+['-UNDEBUG',src,'-fuse-ld=lld','-Xlinker','/threads:1','-o',exe])
    comparison=run([exe,'--comparison'])
    if args.datasets:
        from next.distance_test import fixtures
        payload=b''.join(fixtures(p.parent) for p in extra)
        result=run([exe,*inputs,'--datasets'],payload)
    else:
        result=run([exe,*inputs])
    result=comparison+result
    if hashes!=signatures():raise RuntimeError('Archive changed')
    print('PASS',len(hashes),'unchanged archive hashes',flush=True)
    if args.syntax:
        for k,v in jobs.items():
            run(flags(k)+['-fsyntax-only',v])
            print('PASS syntax',k,flush=True)
    put('city_fix_comparison.json',json.dumps({'results':result.splitlines(),'syntax':args.syntax,
            'archive_hashes':hashes,'scripts':{p.name:digest(p) for pattern in ['city_fix*','distance*']
                                              for p in (n/'next').glob(pattern)}},indent=2))


if __name__=='__main__':main()
