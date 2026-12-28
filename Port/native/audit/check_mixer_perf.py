"""Verify the assembled ordinal against guarded memory without launching a game."""
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile

here = Path(__file__).resolve().parents[1]
build = here.parents[1] / 'build'
sys.path.insert(0, str(here))
from mixer_pc import measure


def one(text, old, new):
    assert text.count(old) == 1
    return text.replace(old, new)


def test():
    plan = json.loads(sp.check_output(['ninja', '-C', build, '-t', 'compdb', '-x']))
    [unit] = [e for e in plan if 'HulkXexNative.dir/' in e['output']
              and e['output'].endswith('/runtime/cpu/dispatch.cpp.obj')]
    cc = unit['command'].split(' -MD -MT ')[0].split() + ['-I', str(here)]
    jobs = {'+hw': here/'hardware_tiles.cpp', 'audio/xaudio2': here/'out/xaudio2.cpp'}
    measure(here, jobs, lambda p:p.read_text(encoding='utf-8-sig'), lambda name, text:text, one)
    hw = jobs['+hw']
    wave = jobs['audio/xaudio2']
    guard = hw[hw.index('bool TileSpan('):hw.index('// RT_GROUP_ICON')]
    impl = hw[hw.index('// XAudioQueryDriverPerformance,'):hw.rindex('}  // namespace kernel')]
    counter = wave[wave.index('// The XDK 21256.3'):wave.index('namespace gamma_audio {')]
    test = (here/'audit/check_mixer_perf.cpp').read_text(encoding='utf-8-sig')
    code = test.replace('// OUTPUT TIMING', counter).replace('// BUFFER CHECK', guard).replace('// PERFORMANCE', impl)
    with tempfile.TemporaryDirectory(prefix='GammaMixCounter-') as tmp:
        exe = Path(tmp)/'test.exe'
        sp.run(cc + ['-UNDEBUG', '-x', 'c++', '-', '-o', str(exe)], input=code.encode(),
               cwd=tmp, check=True)
        sp.run([exe], cwd=tmp, check=True, timeout=30)


if __name__ == '__main__':
    test()
