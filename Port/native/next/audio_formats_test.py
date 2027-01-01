"""Idle-priority, source-only validation. No player, compressed audio or live files."""
from pathlib import Path
import re
import sys

from next.audio_test import FLAGS, assembled_client, test_code
from next.audio_formats import adapt
from source_edit import one, source
from test_bench import NATIVE, RUNTIME, compiler, low_priority, refused, scratch, title_function, title_unit
from win_mixer import mixer


def units():
    # Use the same context extensions and bit-offset functions as Beta 4.
    xma='#include "voice_ranges.hpp"\n'+source(RUNTIME/'audio/xma.cpp')
    xma=one(xma,'    uint32_t packet = 0;', '    uint32_t bit=0;\n    uint32_t packet = 0;')
    xma=one(xma,'}  // namespace kernel',source(NATIVE/'voice_offsets.inc')+'\n} // namespace kernel')
    output=source(RUNTIME/'audio/xaudio2.cpp')
    output=one(output,'namespace audio {',source(NATIVE/'mix.h').removeprefix('#pragma once\n')+'\nnamespace audio {')
    output=one(output,'    uint32_t next = 0;','    uint32_t next = 0;\n    gamma_audio::Headroom headroom;\n    std::vector<float> output_matrix;')
    output,_=mixer(output,source(NATIVE/'base/obj_cb/client.cpp'),one)
    original={'audio/xma':xma,'+client':assembled_client(),'audio/xaudio2':output,
              'ppc56':title_unit(56),'ppc57':title_unit(57)}
    jobs=dict(original)
    adapt(NATIVE,jobs,lambda p:source(p) if isinstance(p,Path) else p,lambda name,text:text,one)
    for key in ('ppc56','ppc57'):
        markers=r'ppc_import\(ctx, base, (\d+)\)'
        assert re.findall(markers,original[key])==re.findall(markers,jobs[key])
    assert jobs['audio/xaudio2'].count('peak=gamma_formats::unpack51(src,dest)')==1
    text=source(NATIVE/'next/audio_formats_test.cpp')
    start=xma.index('void Run(Context& c) {')
    end=xma.index('\n}',start)+2
    original_run=xma[start:end].replace('void Run(', 'void originalRun(')
    text=one(text,'// INSTALLED INTERFACES',jobs['audio/xma'])
    text=one(text,'// ORIGINAL WRITER',original_run)
    for key,pc,tag in [('ppc56','827A9D88','query'),('ppc57','827AAC40','read')]:
        for variant,data in [('original',original),('native',jobs)]:
            text=one(text,f'// {variant} {tag}', title_function(data[key],pc,f'{variant}_{tag}'))
    text=one(text,'// unused routines',refused('sub_8278EB80','__imp__sub_8278ED28','sub_8278E3B0','local_sub_82738BA0'))
    return jobs,text


def run():
    low_priority()
    jobs,text=units()
    cc=[compiler(),*FLAGS]
    with scratch('audio_formats-check-') as work:
        if '--syntax' in sys.argv:
            for key in ('+client','audio/xaudio2'):
                work.run(cc+['-DNOMINMAX','-x','c++','-fsyntax-only','-'],input=jobs[key])
                print('PASS syntax',key,flush=True)
            # Compare the actual stream after both adapters, including
            # callback timing and the fast input cursor plus history edge.
            client=jobs['+client']
            start=client.index('namespace gamma_mixer {\nnamespace pcm {')
            end=client.index('} // namespace gamma_mixer',client.index('} // namespace pcm',start))
            pcm=client[start:end+len('} // namespace gamma_mixer')]
            work.run([work.build('audio',cc,code=test_code(pcm))])
        work.run([work.build('audio_formats',cc,code=text)])


if __name__=='__main__':
    run()
