"""Idle-priority, source-only validation. No player, compressed audio or live files."""
import ctypes
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile

sys.dont_write_bytecode=True
here=Path(__file__).resolve().parent
native=here.parent
sys.path.insert(0,str(native))
from next.audio_test import one, source, assembled_client, tree, runtime, reference
from next.audio_formats import adapt
from win_mixer import mixer


def function(unit, pc, label):
    a=unit.index(f'PPC_FUNC(__imp__sub_{pc}) {{')
    start=unit.rindex('#define PPC_SPILL',0,a)
    end=unit.index(f'PPC_WEAK_FUNC(sub_{pc},',a)
    block=unit[start:end]
    assert block.count('PPC_FUNC(')==1
    block=block.replace('__imp__sub_'+pc,label)
    return block


def units():
    # Use the same context extensions and bit-offset functions as Beta 4.
    xma='#include "voice_ranges.hpp"\n'+source(runtime/'audio/xma.cpp')
    xma=one(xma,'    uint32_t packet = 0;', '    uint32_t bit=0;\n    uint32_t packet = 0;')
    xma=one(xma,'}  // namespace kernel',source(native/'voice_offsets.inc')+'\n} // namespace kernel')
    output=source(runtime/'audio/xaudio2.cpp')
    output=one(output,'namespace audio {',source(native/'mix.h').removeprefix('#pragma once\n')+'\nnamespace audio {')
    output=one(output,'    uint32_t next = 0;','    uint32_t next = 0;\n    gamma_audio::Headroom headroom;\n    std::vector<float> output_matrix;')
    output,_=mixer(output,source(native/'base/obj_cb/client.cpp'),one)
    original={'audio/xma':xma,'+client':assembled_client(),'audio/xaudio2':output,
              'ppc56':source(tree/'ppc_recomp.56.cpp'),'ppc57':source(tree/'ppc_recomp.57.cpp')}
    jobs=dict(original)
    adapt(native,jobs,lambda p:source(p) if isinstance(p,Path) else p,lambda name,text:text,one)
    for key in ('ppc56','ppc57'):
        markers=r'ppc_import\(ctx, base, (\d+)\)'
        assert re.findall(markers,original[key])==re.findall(markers,jobs[key])
    assert jobs['audio/xaudio2'].count('peak=gamma_formats::unpack51(src,dest)')==1
    text=source(here/'audio_formats_test.cpp')
    start=xma.index('void Run(Context& c) {')
    end=xma.index('\n}',start)+2
    original_run=xma[start:end].replace('void Run(', 'void originalRun(')
    text=one(text,'// INSTALLED INTERFACES',jobs['audio/xma'])
    text=one(text,'// ORIGINAL WRITER',original_run)
    for key,pc,tag in [('ppc56','827A9D88','query'),('ppc57','827AAC40','read')]:
        for variant,data in [('original',original),('native',jobs)]:
            text=one(text,f'// {variant} {tag}', function(data[key],pc,f'{variant}_{tag}'))
    return jobs,text


def run():
    win=ctypes.windll.kernel32
    win.GetCurrentProcess.restype=ctypes.c_void_p
    if not win.SetPriorityClass(ctypes.c_void_p(win.GetCurrentProcess()),sp.IDLE_PRIORITY_CLASS):
        raise OSError('Could not set test priority')
    jobs,text=units()
    compiler=Path(os.environ['ProgramFiles'])/'LLVM/bin/clang++.exe'
    flags=sp.CREATE_NO_WINDOW|sp.IDLE_PRIORITY_CLASS
    with tempfile.TemporaryDirectory(prefix='audio_formats-check-',dir=here) as path:
        cwd=Path(path)
        exe=cwd/'audio_formats.exe'
        env=dict(os.environ,TEMP=path,TMP=path)
        cc=[str(compiler),'-O1','-std=gnu++20','-march=x86-64-v2','-fno-strict-aliasing',
            '-DHULK_XEX_STATIC_BUILTIN','-D_CRT_SECURE_NO_WARNINGS','-UNDEBUG','-I',str(runtime),
            '-I',str(native),'-I',str(native/'base'),'-I',str(native/'ui'),'-I',str(native/'base/ui')]
        def execute(command,unit=None):
            output=sp.run(command,cwd=cwd,creationflags=flags,env=env,timeout=120,
                          input=unit.encode() if unit is not None else None,stdout=sp.PIPE,stderr=sp.STDOUT)
            print(output.stdout.decode('utf-8','replace').replace('\r\n','\n'),end='',flush=True)
            output.check_returncode()
        if '--syntax' in sys.argv:
            for key in ('+client','audio/xaudio2'):
                execute(cc+['-DNOMINMAX','-x','c++','-fsyntax-only','-'],jobs[key])
                print('PASS syntax',key,flush=True)
        link=cc+['-fuse-ld=lld','-Xlinker','/threads:1','-x','c++','-','-o',str(exe)]
        if '--syntax' in sys.argv:
            # Compare the actual stream after both adapters, including
            # callback timing and the fast input cursor plus history edge.
            client=jobs['+client']
            start=client.index('namespace gamma_mixer {\nnamespace pcm {')
            end=client.index('} // namespace gamma_mixer',client.index('} // namespace pcm',start))
            pcm=client[start:end+len('} // namespace gamma_mixer')]
            test=one(source(here/'audio_test.cpp'),'// ORIGINAL FUNCTIONS',reference())
            execute(link,one(test,'// ADAPTED PCM',pcm))
            execute([str(exe)])
        execute(link,text)
        execute([str(exe)])


if __name__=='__main__':
    run()
