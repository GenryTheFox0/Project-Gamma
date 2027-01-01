"""Low-priority source-only PCM regression test. Run with python -B.

No player, loaded module, save, archive or QA capture is read or written.
Only the selected C++ functions and synthetic buffers participate.
"""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from source_edit import one, source
from test_bench import (INCLUDES, NATIVE, GENERATED, RUNTIME, compiler, include, low_priority,
                        reference_functions, scratch)
from vmx128 import correct
from next.audio import adapt

FLAGS = ('-O1', '-std=gnu++20', '-march=x86-64-v2', '-fno-strict-aliasing', '-DHULK_XEX_STATIC_BUILTIN',
         '-D_CRT_SECURE_NO_WARNINGS', *include(RUNTIME, *INCLUDES))


def reference():
    return reference_functions({52: '8273D220', 65: '828B2F20 828B3450', 66: '828C0898 828C76B0 828CA5A8 828B9D28',
                                67: '828D2C60 828DAFF8'}, 'reference')


def assembled_client():
    # Apply the two real audio adapters first. Keep intermediate compilation
    # units in memory, isolated from the installed build and its object cache.
    from win_mixer import mixer
    from mixer_pc import adapt as previous
    audio,client=mixer(source(RUNTIME/'audio/xaudio2.cpp'),source(NATIVE/'base/obj_cb/client.cpp'),one)
    units={'audio.cpp':audio,'client.cpp':client,'pcm.cpp':correct(source(GENERATED/'ppc_recomp.66.cpp'),13)}
    jobs={'audio/xaudio2':'audio.cpp','+client':'client.cpp','ppc66':'pcm.cpp',
          'ppc65':GENERATED/'ppc_recomp.65.cpp','+hw':NATIVE/'hardware_tiles.cpp'}
    def read(key):
        return units[key] if key in units else source(key)
    def put(key,text):
        units[key]=text
        return key
    previous(NATIVE,jobs,read,put,one)
    before=dict(jobs)
    adapt(NATIVE,jobs,read,put,one)
    assert {key for key in jobs if before[key]!=jobs[key]}=={'+client'}
    return units[jobs['+client']]


def test_code(pcm):
    test = one(source(NATIVE/'next/audio_test.cpp'), '// ORIGINAL FUNCTIONS', reference())
    return one(test, '// ADAPTED PCM', pcm)


def run():
    low_priority()
    # Test the overlay directly against the unmodified source component.
    jobs={'+client':NATIVE/'mixer_pc.pcm.inc'}
    adapt(NATIVE,jobs,source,lambda name,text:text,one)
    with scratch('audio-check-') as work:
        work.run([compiler(),*FLAGS,'-DNOMINMAX','-x','c++','-fsyntax-only','-'],input=assembled_client())
        print('PASS assembled client after win_mixer and mixer_pc, isolated adapter, IDLE priority',flush=True)
        work.run([work.build('audio_check',[compiler(),*FLAGS],code=test_code(jobs['+client']))])


if __name__ == '__main__':
    run()
