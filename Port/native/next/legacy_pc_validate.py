"""Run CPU translation and real hardware tests in a new private QA directory.

Use --qa for the isolated test tree, --candidate for the Beta4 overlays
and --archive for the local SHADEREF.ARC. The optional --raw also records
the unmodified compiler failures for baseline comparison.
"""
from pathlib import Path
import argparse
import csv
from datetime import datetime
import json
import sys

sys.dont_write_bytecode=True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from next import dx11pc, legacy_pc, legacy_pc_sm3, legacy_pc9_pack, legacy_pc9_textures


from source_edit import digest,one,source
from test_bench import (GENERATED,LINK,NATIVE as here,ROOT as root,RUNTIME as sdk,Scratch,compiler,include,
                        low_priority)


def verify(directory,mode,count):
    records=list(csv.DictReader((directory/mode/'results.tsv').open(),delimiter='\t'))
    if len(records)!=count or not count:
        raise RuntimeError(f'{mode} only {len(records)}/{count} variants were checked')
    for row in records:
        if row['compile_hr']!='0' or row['device_hr']!='0' or (mode!='sm3_0' and row['native_hr']!='0'):
            raise RuntimeError(f'{mode} {row}')
        ending='ps' if row['stage']=='1' else 'vs'
        if (directory/mode/f"{row['id']}.{ending}.hlsl.cso").stat().st_size!=int(row['bytes']):
            raise RuntimeError('Compiled program size mismatch')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--qa',type=Path,required=True)
    parser.add_argument('--candidate',type=Path,required=True)
    parser.add_argument('--archive',type=Path,required=True)
    parser.add_argument('--raw',action='store_true')
    parser.add_argument('--only9',action='store_true')
    args=parser.parse_args()
    low_priority()
    job=args.candidate.resolve()
    archive=args.archive.resolve(strict=True)
    w=args.qa.resolve()/datetime.now().strftime('check-%Y%m%d-%H%M%S-%f')
    w.mkdir(parents=True,exist_ok=False)
    print('QA folder',w,flush=True)
    files=list((here/'next').glob('legacy_pc*'))+[here/'next/dx11pc.py',here/'shader_list.inc',
          here/'next/street_shaders.inc',job/'shaders.cpp',job/'next_display.cpp',archive,
          archive.parent/'index.ind',sdk/'gpu/xenos_format.cpp']
    inputs={str(p):digest(p) for p in files if p.is_file()}
    work=Scratch(w)
    def execute(command,directory=work):
        message=directory.run(command,timeout=900)
        with (w/'results.log').open('a',encoding='utf-8') as log:
            log.write(message)

    jobs={'gpu/shaders':job/'shaders.cpp','gpu/d3d12':job/'next_display.cpp'}
    dx11pc.adapt(here,root,jobs,source,work.put,one)
    legacy_pc.adapt(here,root,jobs,source,work.put,one)
    d=source(jobs['gpu/d3d11'])
    code=d.split('const char* kPassHlsl = R"(',1)[1].split(')";',1)[0]
    passes=w/'passes'
    (passes/'hlsl').mkdir(parents=True)
    variants=[('vs',0,0),('resolve',0,0),('resolve',1,0),('resolve',0,1),
              ('blit',0,0),('clear_depth',0,0),('resolve',1,0),('resolve',1,0)]
    for i,(entry,ms,filt) in enumerate(variants):
        name=str(i)+('.vs' if entry=='vs' else '.ps')+'.hlsl'
        (passes/'hlsl'/name).write_text(f'#define MS {ms}\n#define FILTER {filt}\n#define {entry} main\n'+code,encoding='utf-8')
    cc=[compiler(),'-Wno-everything','-O2','-std=gnu++20','-DHULK_XEX_STATIC_BUILTIN','-DNOMINMAX',
        '-D_CRT_SECURE_NO_WARNINGS',*include(w,here,sdk,root/'build/_deps/imgui-src',root/'build/_deps/sdl3-src/include',
        root/'build/_deps/tomlplusplus-src/include',root/'source/xexrecomp_port',GENERATED)]
    link=[*LINK]
    probe=w/'probe.exe'
    execute(cc+['-fsyntax-only',jobs['gpu/d3d11']])
    execute(cc+[here/'next/legacy_pc_extract.cpp',jobs['gpu/shaders'],'-o',w/'extract.exe']+link)
    execute([w/'extract.exe',archive])
    execute(cc+[here/'next/legacy_pc_test.cpp','-o',probe]+link+['-ld3d9','-ld3d10_1','-ld3d11','-ld3dcompiler','-luser32'])
    total=len((w/'shaders.tsv').read_text().splitlines())-1
    if args.raw:
        execute([probe,'raw3_0','raw4_0'])
    legacy_pc_sm3.convert(w)
    execute([probe,'sm3_0'])
    verify(w,'sm3_0',total)
    legacy_pc9_pack.emit(w)
    legacy_pc9_textures.extract(archive.parent,w)
    inputs['sampled-texture-bytes']=digest(w/'test-textures.bin')
    inputs['sampled-mesh-bytes']=digest(w/'test-mesh.bin')
    execute(cc+[here/'next/legacy_pc9_test.cpp',here/'next/legacy_pc9.cpp',here/'next/legacy_pc9_texture.cpp',
                here/'next/legacy_pc9_frame.cpp',
                sdk/'gpu/xenos_format.cpp','-o',w/'draw9.exe']+link+['-ld3d9','-luser32'])
    execute([w/'draw9.exe'])
    if not args.only9:
        execute([probe,'sm4_0','sm4_1'],Scratch(passes))
        execute([probe,'sm4_0','sm4_1'])
        for mode in ('sm4_0','sm4_1'):
            verify(passes,mode,len(variants))
            verify(w,mode,total)
    work.put('verified.json',json.dumps({'variants':total,'profiles':['sm3_0']+([] if args.only9 else ['sm4_0','sm4_1']),
                                    'sha256':inputs},indent=2))
    print('PASS hardware checks, local proof',w/'verified.json')


if __name__=='__main__':
    main()
