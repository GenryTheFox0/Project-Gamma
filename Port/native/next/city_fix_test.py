"""Exercise the actual city overlays on a private PC test build, offline.
python -B next/city_fix_test.py --baseline <Next overlay directory> --work <private test directory> --syntax
"""
from pathlib import Path
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from next import city_fix,distance_lod
from source_edit import digest,one,part,source
from test_bench import (NATIVE,QA,adapter_flags,find_unit,overlay_arguments,private_input,private_work)


def main():
    parser=overlay_arguments(__doc__)
    parser.add_argument('--datasets',action='store_true',help='Cross-check the five decoded members in the two DATASETS archives')
    args=parser.parse_args()
    n=NATIVE
    d,work=private_work(args.baseline,args.work)
    jobs={'+settings':n/'coop/settings.cpp','+menu':n/'ui/menu.cpp','kernel/files':d/'api_kernel_files.cpp'}
    for i in [7,11,14,38,44,46]:
        jobs['ppc'+str(i)]=find_unit(d,i,'data_pc_unit','linked_unit','desktop_unit','pc_unit')
    city_fix.adapt(n,jobs,source,work.put,one)
    del jobs['ppc38']
    menu=source(jobs['+menu'])
    fragment=part(menu,'// The PC page is a view','#include "frontend_awards.inc"')
    fragment=fragment.replace(part(fragment,' int focus(Guest&',' void act('),'')
    t=one(source(n/'next/city_fix_test.cpp'),'// MENU_FRAGMENT',fragment)
    t=one(t,'// ARCHIVE_FRAGMENT',source(n/'next/city_fix_archive.inc')+'\n'+
          distance_lod.implementation(n,source,one)+'\n'+source(n/'next/distance_dataset.inc'))
    t=one(t,'// DATASET_TEST_FRAGMENT',source(n/'next/distance_test.cpp'))
    t=one(t,'// RENDER_FRAGMENT',source(n/'next/city_fix_render.inc'))
    play=QA/'Play'
    inputs=[private_input(f) for f in (
            play/'RU_Game/data/xenon/QUICKDAT.ARC',
            play/'TRG/Base/IncredibleHulk/games/incredible_hulk/game/data/xenon/QUICKDAT.ARC',
            play/'RU_Game/data/xenon/OBJECTS.ARC')]
    extra=[f.parent/'DATASETS.ARC' for f in inputs[:2]] if args.datasets else []
    def signatures():
        return {str(p):digest(p) for p in inputs+extra}
    hashes=signatures()
    exe=work.build('city_probe',adapter_flags('+settings'),work.put('probe.cpp',t))
    comparison=work.run([exe,'--comparison'])
    if args.datasets:
        from next.distance_test import fixtures
        payload=b''.join(fixtures(p.parent) for p in extra)
        result=work.run([exe,*inputs,'--datasets'],input=payload)
    else:
        result=work.run([exe,*inputs])
    result=comparison+result
    if hashes!=signatures():raise RuntimeError('Archive changed')
    print('PASS',len(hashes),'unchanged archive hashes',flush=True)
    if args.syntax:
        for k,v in jobs.items():
            work.check_syntax(k,v)
    work.put('city_fix_comparison.json',json.dumps({'results':result.splitlines(),'syntax':args.syntax,
            'archive_hashes':hashes,'scripts':{p.name:digest(p) for pattern in ['city_fix*','distance*']
                                              for p in (n/'next').glob(pattern)}},indent=2))


if __name__=='__main__':main()
