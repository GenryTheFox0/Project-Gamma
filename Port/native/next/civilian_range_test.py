"""Offline stock/candidate pedestrian gates. The checker never opens a game or save."""
import argparse, hashlib, json, os, subprocess as sp, sys
from pathlib import Path
sys.dont_write_bytecode = True
from camera_hook_inspect import DATA, NATIVE, ROOT, dest, number, ranges, word
from civilian_range import adapt

def source(path): return path.read_text('utf-8-sig')
def one(s,a,b):
    if s.count(a)!=1: raise ValueError(a)
    return s.replace(a,b)
def between(text,start,stop):
    at=text.index(start)
    return text[at:text.index(stop,at+len(start))]
def crosscheck():
    assert hashlib.sha256(DATA).hexdigest()==source(NATIVE/'pcdata.sha256').strip()
    assert [dest(i) for i in [0x82149570,0x821664A0,0x82154E70,word(0x820091a4)]]==[0x82257648,0x82258558,0x82324300,0x82258868]
    assert [number(i) for i in [0x82009100,0x82002ab0,0x82002b40]]==[2500,10000,100]
    assert word(0x82e18574)==20 and word(0x82e18578)==0x820090a8
    print('PASS USA image. Tick 82258868, ambient update 82258558, marker 82324300, cap 20',flush=True)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--baseline',required=True,type=Path)
    parser.add_argument('--work',required=True,type=Path)
    parser.add_argument('--syntax',action='store_true')
    parser.add_argument('--syntax-only',action='store_true')
    args=parser.parse_args()
    d=args.baseline.resolve();z=args.work.resolve()
    if z==d or d in z.parents or z in d.parents or (z/'GAMMA.exe').exists():raise ValueError('Use private scratch storage')
    z.mkdir(parents=True,exist_ok=True)
    crosscheck()
    jobs={f'ppc{i}':d/f'data_pc_unit_{i}.cpp' for i in (5,12)}
    jobs['+settings']=d/'city_fix_settings.cpp'
    old={key:source(path) for key,path in jobs.items()}
    def put(name,text):
        p=z/name;p.write_text(text,'utf-8',newline='\n');return p
    def run(cmd):
        res=sp.run(cmd,cwd=z,capture_output=True,env=dict(os.environ,TEMP=str(z),TMP=str(z)),
                   creationflags=sp.IDLE_PRIORITY_CLASS|sp.CREATE_NO_WINDOW,timeout=140)
        if res.stderr:print(res.stderr.decode(errors='replace')[:1800],flush=True)
        if res.stdout:print(res.stdout.decode(errors='replace'),flush=True)
        res.check_returncode()
        return res.stdout.decode(errors='replace')
    adapt(NATIVE,ROOT,jobs,source,put,one)
    plan=json.loads(sp.check_output(['ninja','-C',ROOT/'build','-t','compdb','-x']))
    def flags(k):
        label='app/main' if k=='+settings' else 'cpu/dispatch' if k.startswith('+') else ('ppc_recomp.'+k[3:])
        job,=[j for j in plan if 'HulkXexNative.dir/' in j['output'] and j['output'].endswith('/'+label+'.cpp.obj')]
        cc=job['command'].split(' -MD -MT ')[0].split()
        for path in (NATIVE/'base',NATIVE,NATIVE/'ui',NATIVE/'base/ui',NATIVE/'base/mods'):
            cc.extend(['-I',path])
        if k=='+settings':cc.append('-DNOMINMAX')
        return cc
    if args.syntax or args.syntax_only:
        for k,v in jobs.items():
            run(flags(k)+['-fsyntax-only',v])
            print('PASS syntax',k,flush=True)
    if args.syntax_only:return
    new={key:source(path) for key,path in jobs.items()}
    test=put('pedestrian_harness.cpp',harness(old,new))
    exe=z/'pedestrian_harness.exe'
    run(flags('+test')+['-UNDEBUG',test,'-fuse-ld=lld','-Xlinker','/threads:1','-o',exe])
    result=run([exe, NATIVE.parent/'QA/StaticCity/GammaResources/Gamma-PC.gdat'])
    put('results.json',json.dumps({'test':result.splitlines(),'syntax':args.syntax,
           'pack_sha256':hashlib.sha256(DATA).hexdigest(),
           'sources':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in jobs.values()}},indent=2))

def harness(old, new):
    # Compile the exact arithmetic, caller checks and conditional branches
    # from the units already transformed by the normal PC data overlay.
    def head(unit,func,test):
        anchor='PPC_FUNC(__imp__sub_'+func+') {'
        s=between(unit,anchor,'// '+func+' ')
        return one(s,anchor,'bool '+test+'(PPCContext& ctx,uint8_t* base) {')
    def gates(units,ns):
        manager=units['ppc5'];markers=units['ppc12']
        s='\nnamespace '+ns+' {\n'
        s+=head(manager,'82257648','eligible')
        s+='r30=ctx.r[3];\n'
        s+=between(manager,'// 8225768C ','loc_82257700:')
        s+='loc_82257700: return true;\nloc_8225771C: loc_8225772C: return false;\n}\n'
        s+=head(manager,'82258558','projection')
        s+=between(manager,'// 8225861C ','// 82258648 ')
        s+='ctx.f[31]=f31;ctx.f[30]=f30;ctx.f[29]=f29;return true;\n}\n'
        s+=head(markers,'82324300','linked')
        s+=between(markers,'// 8232448C ','// 82324490 ')
        s+=between(markers,'// 82324518 ','loc_82324550:')
        s+='loc_82324550: return true;\nloc_82324590:return false;\n}\n'
        s+=head(markers,'82324300','single')
        s+=between(markers,'// 823245C4 ','loc_82324634:')
        s+='loc_82324634: return true;\nloc_82324678:return false;\n}\n}\n'
        return s
    lines=['#define NOMINMAX','#define WIN32_LEAN_AND_MEAN','#include <windows.h>',
           '#include <cassert>','#include <cstdio>','#include "cpu/ppc_ops.h"']
    lines+=[source(NATIVE/'next/city_fix_options.inc'),
            between(new['ppc5'],'namespace gamma_city::pedestrians {','\n}')+'\n}',
            new['+settings'][len(old['+settings']):],gates(old,'stock'),gates(new,'candidate')]
    address,end,offset=ranges[0]
    assert address==0x82000400 and end<0x82100000
    lines.append(r"""
int main(int argc, char** argv){
    assert(argc==2);
    auto* base=static_cast<uint8_t*>(VirtualAlloc(nullptr,1ull<<32,MEM_RESERVE,PAGE_NOACCESS));
    assert(base);
    assert(VirtualAlloc(base+0x10000,0x30000,MEM_COMMIT,PAGE_READWRITE));
    assert(VirtualAlloc(base+0x82000000u,0x100000,MEM_COMMIT,PAGE_READWRITE));
    auto* f=std::fopen(argv[1],"rb"); assert(f);
""" + f'assert(!std::fseek(f,{offset},SEEK_SET));assert(std::fread(base+{address}u,1,{end-address},f)=={end-address});' + r"""
    std::fclose(f);
    unsigned tested=0;
    for(int preset=0;preset<4;++preset){
        gamma_city::loaded=preset==0?gamma_city::original:gamma_city::desktop;
        if(preset==2)gamma_city::loaded[0]=6000;
        if(preset==3)gamma_city::loaded[0]=2500; // invalid input
        const bool pc=preset==1||preset==2;
        for(int caller=0;caller<4;++caller){
            PPCContext c{};
            const bool enabled=pc&&caller==0;
            const uint32_t sp=0x20000,marker=0x21000,manager=0x24000,entry=0x26000,actor=0x27000;
            c.r[1]=sp;c.r[9]=0x82000000;c.r[26]=marker;
            c.lr=(caller&1)?0x82257974u:0x822586C0u;
            ppc_st32(base+sp+248,(caller&2)?0x82257974u:0x82258974u);
            ppc_stf32(base+sp+128,1.f);
            for(float dx:{-20.f,0.f,50.f,99.f,100.f,100.25f,120.f,149.f,150.f,150.25f,175.f}){
                for(float dz:{0.f,90.f,120.f}){
                    c.f[12]=dx;c.f[13]=dz;
                    ppc_stf32(base+marker+48,dx);ppc_stf32(base+marker+56,dz);
                    auto d2=dx*dx+dz*dz;
                    const bool retail=dx<0||d2>10000;
                    const bool expected=dx<0||d2>(enabled?22500:10000);
                    assert(stock::linked(c,base)==retail&&stock::single(c,base)==retail);
                    assert(candidate::linked(c,base)==expected&&candidate::single(c,base)==expected);
                    tested+=4;
                }
            }
            c.lr=caller==0?0x82258974u:0x82257974u;
            ppc_stf32(base+sp+88,1.f);ppc_stf32(base+sp+92,0.f);ppc_stf32(base+sp+96,0.f);
            c.f[31]=13;c.f[30]=9;c.f[29]=25;
            assert(stock::projection(c,base)&&c.f[31]==113&&c.f[30]==9&&c.f[29]==25);
            c.f[31]=13;
            assert(candidate::projection(c,base)&&c.f[31]==(enabled?163:113)&&c.f[30]==9&&c.f[29]==25);
            tested+=2;
            c.lr=caller==0?0x82258964u:0x82257974u;
            c.r[3]=manager;c.r[29]=entry;
            ppc_st32(base+entry,entry+16);ppc_st32(base+entry+16,actor);
            for(float dist:{49.f,50.f,50.5f,65.f,75.f,75.5f,160.f}){
                for(float state:{0.f,1.f,1.01f,4.f,4.01f}){
                    ppc_stf32(base+actor+80,dist);ppc_stf32(base+actor+912,state);
                    assert(stock::eligible(c,base)==(state>4||(dist>50&&state>1)));
                    assert(candidate::eligible(c,base)==(state>4||(dist>(enabled?75:50)&&state>1)));
                    tested+=2;
                }
            }
        }
    }
    assert(VirtualFree(base,0,MEM_RELEASE));
    std::printf("PASS %u branch checks: linked and standalone markers, front/back, projection, cleanup, alternate callers, retail/PC/max/invalid settings\n",tested);
}
""")
    return '\n'.join(lines)

if __name__=='__main__':main()
