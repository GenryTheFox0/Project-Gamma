"""Isolated test of the actual camera math and static caller guards."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import subprocess as sp
import sys
import camera_hook as camera
from camera_hook_inspect import NATIVE, ROOT, unit, dest, ranges, DATA

SDK=ROOT/'build/_deps/hulk_xex_sdk-src/runtime'
DATA_FILE=ROOT/'Beta4/QA/StaticCity/GammaResources/Gamma-PC.gdat'


def source(p):return Path(p).read_text(encoding="utf-8-sig")
def one(txt,old,new):
    if txt.count(old)!=1:raise ValueError((old,txt.count(old)))
    return txt.replace(old,new)


def fragment(i,name,local=False):
    text=unit(i)
    mark=('static void local_sub_'+name+'(PPCContext& __restrict ctx, uint8_t* base) {' if local else
          'PPC_FUNC(__imp__sub_'+name+') {')
    p=text.index(mark)
    a=text.rindex('#define PPC_SPILL',0,p)
    b=text.index('\n}',p)+2
    while text.startswith('\n#undef ',b):b=text.index('\n',b+1)
    return text[a:b]+'\n'


def harness():
    # Resolve the game's two fixed numeric helpers to their actual compiled
    # targets. No runtime import dispatcher is needed in this probe.
    assert dest(0x8211BBE0)==0x821E3BA0 and dest(0x821110C0)==0x821BD408
    methods=[]
    for i,name in ((1,'821E3BA0'),(8,'822BAA58'),(10,'822E5B20'),(47,'826BDC88')):
        fn=fragment(i,name)
        if i==8:fn=one(fn,'ppc_icall(ctx, base, 0x8211BBE0u)','__imp__sub_821E3BA0(ctx,base)')
        methods.append(fn)
    methods+=['#define sub_829F4F5C __imp__sub_822E5B20','#define sub_82A2E07C __imp__sub_822BAA58',
              '#define sub_825E2530 __imp__sub_825E2530']
    for name in ['826BD808','826BD6F0','826C4CE0','8273D5B0','826DCC80']:
        methods.append(fragment(38,name,True))
    for name in ['825E2128','825E2530','825E3338']:
        methods.append(fragment(38,name))
    combined=one(source(NATIVE/'next/camera_hook_test.cpp'),'// GAME_MATRIX_METHODS','\n'.join(methods))
    constants=[]
    for start,end,offset in (ranges[0],ranges[2]):
        assert ((start==0x82000400 and end<=0x82100000) or
                (start==0x82e10000 and end<=0x82e50000))
        constants.append(f'assert(!std::fseek(f,{offset},SEEK_SET));assert(std::fread(base+0x{start:08X}u,1,{end-start},f)=={end-start});')
    return one(combined,'// INITIAL_CONSTANTS','\n'.join(constants))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--baseline',required=True,type=Path)
    parser.add_argument('--work',required=True,type=Path)
    parser.add_argument('--syntax',action='store_true')
    args=parser.parse_args()
    d=args.baseline.resolve();z=args.work.resolve()
    if z==d or d in z.parents or z in d.parents or (z/'GAMMA.exe').exists():
        raise ValueError('Use a private working directory')
    z.mkdir(parents=True,exist_ok=True)
    def put(name,text):
        p=z/name;p.write_text(text,encoding='utf-8');return p
    def run(cmd):
        p=sp.run(cmd,cwd=z,env=dict(os.environ,TEMP=str(z),TMP=str(z)),capture_output=True,
                 creationflags=sp.IDLE_PRIORITY_CLASS|sp.CREATE_NO_WINDOW,timeout=140)
        if p.stderr:print(p.stderr.decode(errors='replace')[:2200],flush=True)
        if p.stdout:print(p.stdout.decode(errors='replace'),flush=True)
        if p.returncode:raise RuntimeError('Test command failed with '+str(p.returncode))
        return p.stdout.decode(errors='replace')
    jobs={}
    for i in [0,7,9,11,14,38,47]:
        jobs['ppc'+str(i)]=next(d/f'{p}_{i}.cpp' for p in ['city_fix_unit','data_pc_unit','linked_unit','desktop_unit','pc_unit'] if (d/f'{p}_{i}.cpp').exists())
    before=jobs.copy()
    camera.adapt(NATIVE,jobs,source,put,one)
    plan=json.loads(sp.check_output(['ninja','-C',ROOT/'build','-t','compdb','-x']))
    def flags(k):
        label='cpu/dispatch' if k.startswith('+') else ('ppc_recomp.'+k[3:] if k.startswith('ppc') else k)
        [j]=[j for j in plan if 'HulkXexNative.dir/' in j['output'] and j['output'].endswith('/'+label+'.cpp.obj')]
        cc=j['command'].split(' -MD -MT ')[0].split()
        for path in (NATIVE/'base',NATIVE,NATIVE/'ui',NATIVE/'base/ui',NATIVE/'base/mods',(SDK/k).parent):
            cc.extend(['-I',path])
        return cc
    src=put('test.cpp',harness())
    exe=z/'camera_test.exe'
    run(flags('+camera_hook')+['-UNDEBUG',src,'-fuse-ld=lld','-Xlinker','/threads:1','-o',exe])
    result=run([exe,DATA_FILE])
    if args.syntax:
        for k,v in jobs.items():
            if before.get(k)==v:continue
            run(flags(k)+['-fsyntax-only',v])
            print('PASS syntax',k,flush=True)
    put('camera_comparison.json',json.dumps({'results':result.splitlines(),'syntax':args.syntax,
            'data_sha256':hashlib.sha256(DATA).hexdigest(),
            'scripts':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (NATIVE/'next').glob('camera_*')}},indent=2))


if __name__=='__main__':main()
