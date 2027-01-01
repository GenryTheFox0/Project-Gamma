"""Verify the assembled ordinal against guarded memory without launching a game."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mixer_pc import measure
from source_edit import one, source
from test_bench import NATIVE as here, include, overlay, scratch, unit_flags


def test():
    jobs = {'+hw': here/'hardware_tiles.cpp', 'audio/xaudio2': overlay('xaudio2.cpp')}
    measure(here, jobs, source, lambda name, text:text, one)
    hw = jobs['+hw']
    wave = jobs['audio/xaudio2']
    guard = hw[hw.index('bool TileSpan('):hw.index('// RT_GROUP_ICON')]
    impl = hw[hw.index('// XAudioQueryDriverPerformance,'):hw.rindex('}  // namespace kernel')]
    counter = wave[wave.index('// The XDK 21256.3'):wave.index('namespace gamma_audio {')]
    test = source(here/'audit/check_mixer_perf.cpp')
    code = test.replace('// OUTPUT TIMING', counter).replace('// BUFFER CHECK', guard).replace('// PERFORMANCE', impl)
    with scratch('GammaMixCounter-') as work:
        work.run([work.build('test', unit_flags('cpu/dispatch') + include(here), code=code)], timeout=30)


if __name__ == '__main__':
    test()
