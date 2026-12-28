"""Differential Windows video tests using the isolated PC candidate overlays.
Run python -B next/video_pc_test.py --baseline ... --work ... [--syntax].
No game, profile, window, GPU or installed SDK file is modified.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys

NATIVE=Path(__file__).resolve().parents[1]
ROOT=NATIVE.parents[1]
SDK=ROOT/'build/_deps/hulk_xex_sdk-src/runtime'
sys.path.insert(0,str(NATIVE))
from next import video_pc,video_pc_device,system_pc


def source(p):return Path(p).read_text(encoding="utf-8-sig")
def one(txt,old,new):
    if txt.count(old)!=1:raise ValueError((old,txt.count(old)))
    return txt.replace(old,new)
def slice_text(t,a,b):
    p=t.index(a)
    return t[p:t.index(b,p+len(a))]
def function(t,a):return slice_text(t,a,'\n}')+'\n}\n'


def harness(before,jobs,reference):
    old0=source(before['ppc0'])
    now0=source(jobs['ppc0'])
    video=source(jobs['kernel/video'])
    if reference:
        # The two unsupported descriptor exports live in the WIC module.
        extra=slice_text(source(jobs['+hw']),'// 8288F5E8 passes zero.','// XAudioQueryDriverPerformance')
        video+='\nnamespace kernel {\n'+extra+'\n}\n'
    entries=[]
    addresses=[]
    source_addresses={name:pc for pc,name in re.findall(
        r'PPC_FUNC\(__imp__sub_(\w+)\) \{ GammaApi_(Vd\w+)\(ctx, base\); \}',old0)}
    for _,(ordinal,name,_) in video_pc.SLOTS.items():
        pc=source_addresses[name]
        entries.append(slice_text(now0,'PPC_FUNC(__imp__sub_'+pc+') {','\nPPC_WEAK_FUNC'))
        addresses.append(f'{{{ordinal},__imp__sub_{pc}}}')
    entries.append('struct Address {unsigned ordinal;PPCFunc* entry;};\nAddress addresses[]={'+','.join(addresses)+'};')
    d=source(jobs['xdk/d3d9'])
    entries.append(slice_text(d,'struct ResolveCall {','void ResolveTo('))
    for pc,(name,_) in video_pc_device.OPERATIONS.items():
        if reference:
            b=function(d,'HLE_FUNC(D3DDevice_'+name+') {')
            if name=='BeginVertices':
                # The reference executable has no EoR service installer.
                b=b[:b.index("    // the title's own end sets")]+'    std::abort();\n}\n'
            entries.append(b)
        else:
            entries.append(function(d,'extern "C" uint32_t GammaVideo'+name+'('))
            entries.append(function(source(jobs['ppc64']),'PPC_FUNC(__imp__sub_'+pc+') {').replace('__imp__sub_','sub_'))
    if reference:
        swap=function(d,'PPC_FUNC(GUEST(D3DDevice_Swap)) {')
        swap=swap[:swap.index('    // In direct mode, preserve')]+'    std::abort();\n}\n'
    else:
        swap=function(d,'extern "C" uint32_t GammaVideoPresent(')
        swap+=function(source(jobs['ppc64']),'PPC_FUNC(__imp__sub_82880778) {').replace('__imp__sub_','sub_')
    entries.append(swap.replace('mem::PhysicalFromVirtual(', 'ProbePhysical('))
    body=source(NATIVE/'next/video_pc_test.cpp')
    return one(one(body,'// SERVICES',video),'// ENTRIES','\n'.join(entries))


def audit_lock():
    # The only absolute read of the retired calibration lock is the high
    # half 8310 plus displacement 2924 in 8289A548. The other displacements
    # are either stack/structure offsets or use a different high half.
    folder=ROOT/'source/xexrecomp_port/generated/game'
    refs=[]
    for i in range(128):
        b=(folder/f'ppc_recomp.{i}.cpp').read_bytes()
        if b'2924' not in b:continue
        refs+=re.findall(rb'// ([0-9A-F]{8}) \w+ r\d+, (?:r\d+, )?2924(?:\(|\r?\n)',b)
    if set(refs)!={b'821BBF50',b'825C8C18',b'827489CC',b'8289A568',b'8289A618'}:
        raise RuntimeError('Review new HSIO references '+str(refs))
    print('PASS 128 code units, only two lock loads in retired calibration function',flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--baseline',required=True,type=Path)
    parser.add_argument('--work',required=True,type=Path)
    parser.add_argument('--syntax',action='store_true')
    args=parser.parse_args()
    d=args.baseline.resolve()
    z=args.work.resolve()
    if z==d or d in z.parents or z in d.parents or (z/'GAMMA.exe').exists():
        raise ValueError('Use a private working directory')
    z.mkdir(parents=True,exist_ok=True)
    def put(name,text):
        p=z/name;p.write_text(text,encoding='utf-8');return p
    def run(cmd):
        p=sp.run(cmd,cwd=z,env=dict(os.environ,TEMP=str(z),TMP=str(z)),capture_output=True,
                 creationflags=sp.IDLE_PRIORITY_CLASS|sp.CREATE_NO_WINDOW,timeout=140)
        if p.stderr:print(p.stderr.decode(errors='replace'),flush=True)
        if p.stdout:print(p.stdout.decode(errors='replace'),flush=True)
        p.check_returncode()
    jobs={'ppc'+p.stem.split('_')[-1]:p for p in d.glob('linked_unit_*.cpp')}
    jobs.update({'kernel/video':d/'api_kernel_video.cpp','+hw':d/'api_hw.cpp',
                 'kernel/xboxkrnl':d/'host64_system.cpp','kernel/boot':d/'pc_boot.cpp',
                 'xdk/d3d9':d/'next_graphics.cpp','kernel/rtl':d/'api_kernel_rtl.cpp','ppc26':d/'pc_endpoint.cpp'})
    for i in [41,42,43,44,45]:
        jobs['ppc'+str(i)]=next(d/f'{p}_{i}.cpp' for p in ['linked_unit','desktop_unit','pc_unit'] if (d/f'{p}_{i}.cpp').exists())
    system_pc.adapt(NATIVE,ROOT,jobs,source,put,one)
    before=jobs.copy()
    direct=video_pc.adapt(NATIVE,jobs,source,put,one)
    if direct!={244:3,245:4,247:3,250:2,251:2}:raise ValueError(direct)
    audit_lock()
    if any('GammaApi_Vd' in source(p) for k,p in jobs.items() if k.startswith('ppc')):
        raise RuntimeError('Remaining direct Vd call')
    plan=json.loads(sp.check_output(['ninja','-C',ROOT/'build','-t','compdb','-x']))
    def flags(k):
        label='cpu/dispatch' if k.startswith('+') else ('ppc_recomp.'+k[3:] if k.startswith('ppc') else k)
        [j]=[j for j in plan if 'HulkXexNative.dir/' in j['output'] and j['output'].endswith('/'+label+'.cpp.obj')]
        cc=j['command'].split(' -MD -MT ')[0].split()
        for path in (NATIVE/'base',NATIVE,NATIVE/'ui',NATIVE/'base/ui',NATIVE/'base/mods',(SDK/k).parent):
            cc.extend(['-I',path])
        return cc
    values={}
    for reference in (False,True):
        name='reference' if reference else 'direct'
        src=put(name+'.cpp',harness(before,before if reference else jobs,reference))
        exe=z/(name+'.exe')
        run(flags('xdk/d3d9')+['-UNDEBUG',src,'-fuse-ld=lld','-Xlinker','/threads:1','-Xlinker',
                               '/defaultlib:synchronization.lib','-o',exe])
        for address in (0,1):
            ident=name+('_address' if address else '_linked')
            data=z/(ident+'.bin')
            run([exe,data,str(address)])
            values[ident]=hashlib.sha256(data.read_bytes()).hexdigest()
    if len(set(values.values()))!=1: raise RuntimeError(values)
    print('PASS identical captures',values,flush=True)
    if args.syntax:
        for k,v in jobs.items():
            if before.get(k)==v:continue
            run(flags(k)+['-fsyntax-only',v])
            print('PASS syntax',k,flush=True)
    put('video_pc_comparison.json',json.dumps({'traces':values,'syntax':args.syntax,
            'scripts':{p.name:hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (NATIVE/'next').glob('video_pc*')}},indent=2))


if __name__=='__main__':main()
