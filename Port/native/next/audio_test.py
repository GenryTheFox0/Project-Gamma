"""Low-priority source-only PCM regression test. Run with python -B.

No player, loaded module, save, archive or QA capture is read or written.
Only the selected C++ functions and synthetic buffers participate.
"""
import ctypes
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile

sys.dont_write_bytecode = True
here = Path(__file__).resolve().parent
native = here.parent
root = native.parents[1]
tree = root / 'source/xexrecomp_port/generated/game'
runtime = root / 'build/_deps/hulk_xex_sdk-src/runtime'
sys.path.insert(0,str(native))
from vmx128 import correct
from next.audio import adapt


def source(path):
    return Path(path).read_text(encoding='utf-8-sig')


def one(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Unexpected marker {old[:80]}')
    return text.replace(old, new)


def reference():
    selection = {
        52: ('8273D220',),
        65: ('828B2F20','828B3450'),
        66: ('828C0898','828C76B0','828CA5A8','828B9D28'),
        67: ('828D2C60','828DAFF8'),
    }
    declarations, bodies = [], []
    for i, addresses in selection.items():
        unit = source(tree/f'ppc_recomp.{i}.cpp')
        if i==66:
            unit=correct(unit,13)
        for pc in addresses:
            index=unit.index(f'PPC_FUNC(__imp__sub_{pc}) {{')
            start=unit.rindex('#define PPC_SPILL',0,index)
            end=unit.index(f'PPC_WEAK_FUNC(sub_{pc},',index)
            body=unit[start:end]
            if body.count('PPC_FUNC(')!=1:
                raise ValueError(f'Changed function layout at {pc}')
            declarations.append(f'PPC_EXTERN_FUNC(reference_{pc});')
            bodies.append(re.sub(r'\b(?:__imp__|local_)?sub_([0-9A-F]{8})\b',r'reference_\1',body))
    return '\n'.join(declarations+bodies)


def assembled_client():
    # Apply the two real audio adapters first. Keep intermediate compilation
    # units in memory, isolated from the installed build and its object cache.
    from win_mixer import mixer
    from mixer_pc import adapt as previous
    audio,client=mixer(source(runtime/'audio/xaudio2.cpp'),source(native/'base/obj_cb/client.cpp'),one)
    units={'audio.cpp':audio,'client.cpp':client,'pcm.cpp':correct(source(tree/'ppc_recomp.66.cpp'),13)}
    jobs={'audio/xaudio2':'audio.cpp','+client':'client.cpp','ppc66':'pcm.cpp',
          'ppc65':tree/'ppc_recomp.65.cpp','+hw':native/'hardware_tiles.cpp'}
    def read(key):
        return units[key] if key in units else source(key)
    def put(key,text):
        units[key]=text
        return key
    previous(native,jobs,read,put,one)
    before=dict(jobs)
    adapt(native,jobs,read,put,one)
    assert {key for key in jobs if before[key]!=jobs[key]}=={'+client'}
    return units[jobs['+client']]


def run():
    system=ctypes.windll.kernel32
    system.GetCurrentProcess.restype=ctypes.c_void_p
    if not system.SetPriorityClass(ctypes.c_void_p(system.GetCurrentProcess()),sp.IDLE_PRIORITY_CLASS):
        raise OSError('Could not set test priority')
    flags=sp.CREATE_NO_WINDOW | sp.IDLE_PRIORITY_CLASS
    # Test the overlay directly against the unmodified source component.
    jobs={'+client':native/'mixer_pc.pcm.inc'}
    adapt(native,jobs,source,lambda name,text:text,one)
    test=source(here/'audio_test.cpp')
    code=one(one(test,'// ORIGINAL FUNCTIONS',reference()),'// ADAPTED PCM',jobs['+client'])
    compiler=Path(os.environ['ProgramFiles'])/'LLVM/bin/clang++.exe'
    with tempfile.TemporaryDirectory(prefix='audio-check-',dir=here) as path:
        temp=Path(path)
        exe=temp/'audio_check.exe'
        env=dict(os.environ,TEMP=path,TMP=path)
        cc=[str(compiler),'-O1','-std=gnu++20','-march=x86-64-v2','-fno-strict-aliasing',
            '-DHULK_XEX_STATIC_BUILTIN','-D_CRT_SECURE_NO_WARNINGS','-UNDEBUG','-I',str(runtime),
            '-I',str(native),'-fuse-ld=lld','-Xlinker','/threads:1','-x','c++','-','-o',str(exe)]
        syntax=cc[:cc.index('-fuse-ld=lld')]+['-DNOMINMAX','-I',str(native/'base'),'-I',str(native/'ui'),
                                            '-I',str(native/'base/ui'),'-x','c++','-fsyntax-only','-']
        for cmd,payload in [(syntax,assembled_client().encode()),(cc,code.encode('utf-8')),([str(exe)],None)]:
            result=sp.run(cmd,input=payload,creationflags=flags,cwd=temp,env=env,
                          stdout=sp.PIPE,stderr=sp.STDOUT,timeout=120)
            print(result.stdout.decode('utf-8',errors='replace').replace('\r\n','\n'),end='',flush=True)
            result.check_returncode()
            if cmd==syntax:
                print('PASS assembled client after win_mixer and mixer_pc, isolated adapter, IDLE priority',flush=True)


if __name__ == '__main__':
    run()
