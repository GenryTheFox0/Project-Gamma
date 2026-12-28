"""Offline test. Use --work outside the game and point --baseline to the build overlays."""
from pathlib import Path
import argparse, os, sys, json, hashlib, subprocess as sp
here=Path(__file__).resolve().parents[1]
root=here.parents[1]
sys.path.insert(0,str(here))
from next import street_props, camera_hook_inspect as data
from next.city_fix_test import source, one, part, digest

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--baseline',required=True,type=Path)
    parser.add_argument('--work',required=True,type=Path)
    parser.add_argument('--syntax',action='store_true')
    args=parser.parse_args()
    base=args.baseline.resolve();work=args.work.resolve()
    if work==root or root in work.parents or work==base or base in work.parents:
        raise ValueError('Provide a separate directory for the tests')
    work.mkdir(exist_ok=True,parents=True)
    env={k:v for k,v in os.environ.items() if not k.startswith('GAMMA_QA_')}
    env.update(TEMP=str(work),TMP=str(work),PYTHONDONTWRITEBYTECODE='1')
    def put(name,t):
        out=work/name;out.write_text(t,encoding='utf-8');return out
    def run(cmd,tag,extra={}):
        p=sp.run(cmd,cwd=work,capture_output=True,env={**env,**extra},
            creationflags=sp.IDLE_PRIORITY_CLASS|sp.CREATE_NO_WINDOW,timeout=110)
        (work/(tag+'.txt')).write_bytes(p.stdout+p.stderr)
        if p.returncode:
            print((p.stdout+p.stderr).decode(errors='replace')[-2500:]);p.check_returncode()
        return p.stdout.decode(errors='replace')
    jobs={f'ppc{i}':base/f'data_pc_unit_{i}.cpp' for i in [2,37,49]}
    jobs['kernel/files']=base/'city_fix_files.cpp'
    old=jobs.copy()
    street_props.adapt(here,root,jobs,source,put,one)
    assert {k for k in jobs if old[k]!=jobs[k]}=={'ppc49','kernel/files'}
    src=source(jobs['ppc49']);system=source(jobs['ppc37'])
    kernel=source(jobs['kernel/files'])
    test=source(here/'next/street_props_test.cpp')
    test=one(test,'// CITY_OPTIONS',source(here/'next/city_fix_options.inc'))
    test=one(test,'// CHUNK_WORD','namespace gamma_city {\n'+part(kernel,'inline uint32_t chunkWord(','bool applyDataset(')+'}\n')
    test=one(test,'// POLICY',street_props.implementation(here,source,one))
    test=one(test,'// SELECTOR',part(src,'// 826FC9E8 addis','loc_826FCA8C:'))
    test=one(test,'// PACKET',part(src,'// 826FBFB4 lfs','// 826FBFC4 lwz'))
    test=one(test,'// CREATE',part(system,'// 825CB794 addis','loc_825CB7B0:'))
    test=one(test,'// UPDATE',part(system,'// 825CB858 addis','loc_825CB874:'))
    values=[0x82000000+i for i in [1764,4648,10948,11072]]+[0x82010000+i for i in (14792,30872)]
    values+=[0x82e318a0+i*4 for i in range(6)]
    arms=[f'case 0x{v:08x}u:ppc_st32(ram.data()+{i*4},0x{data.word(v):08x}u);return ram.data()+{i*4};'
          for i,v in enumerate(values)]
    test=one(test,'// CONSTANTS','\n'.join(arms))
    probe=put('probe.cpp',test)
    # The existing build plan is read only. No ordinary target is built.
    plan=json.loads(sp.check_output(['ninja','-C',root/'build','-t','compdb','-x'],env=env))
    def flags(name):
        [entry]=[j for j in plan if 'HulkXexNative.dir/' in j['output'] and j['output'].endswith('/'+name+'.cpp.obj')]
        cc=entry['command'].split(' -MD -MT ')[0].split()
        for d in (here/'base',here,here/'ui',here/'base/ui',here/'base/mods',root/'build/_deps/hulk_xex_sdk-src/runtime/kernel'):
            cc.extend(['-I',d])
        return cc
    exe=work/'street_probe.exe'
    run(flags('app/main')+['-UNDEBUG',probe,'-fuse-ld=lld','-Xlinker','/threads:1','-o',exe],'compile')
    results=[run([exe],'normal'),run([exe,'comparison'],'control',{'GAMMA_QA_STREET':'0'})]
    print(''.join(results),flush=True)
    if args.syntax:
        for lib,k in [('ppc_recomp.49','ppc49'),('kernel/files','kernel/files')]:
            run(flags(lib)+['-fsyntax-only',jobs[k]],'syntax-'+k.replace('/','_'))
            print('PASS syntax',k,flush=True)
    # A modified copy of a pinned source must fail before producing outputs.
    try:
        changed=old.copy()
        changed['ppc49']=put('bad-input.cpp',one(source(old['ppc49']),'// 826FCA88 stfs','// unreviewed 826FCA88 stfs'))
        street_props.adapt(here,root,changed,source,lambda *a:sys.exit(1),one)
    except ValueError as ex:
        assert 'Unrecognized city call ABI' in str(ex)
    else: raise AssertionError('Modified function passed')
    print('PASS unknown display builder rejected')
    put('street_props_test.json',json.dumps({'results':results,'syntax':args.syntax,'altered_body_rejected':True,
        'sources':{p.name:digest(p) for p in (here/'next').glob('street_props*') if p.is_file()},
        'generated':{k:digest(jobs[k]) for k in ('ppc49','kernel/files')}},indent=2))
if __name__=='__main__':main()

