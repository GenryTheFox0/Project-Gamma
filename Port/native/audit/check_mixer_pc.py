"""Differential test against the original local USA title functions.

Consumes only source and packaged scalar constants. Builds in a temporary
directory, never starts the game and never opens an audio endpoint.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from source_edit import source
from test_bench import NATIVE as here, TitleData, include, reference_functions, scratch, unit_flags


def original():
    return reference_functions({
        52: '8273D220',
        53: '8273DD34',
        65: '828A98F8 828AAEF0 828B0438 828B05C0 828B2F20 828B3450 828B31C0 828B35C8 828AEFD8 828AF370 828ACD10',
        66: '828BB410 828BBA18 828C0498 828C0908 828C0910 828BAC80 828BB6B0 828C0898 828BBB88 828BA5D0 828BEE80 828C76B0 828CA5A8 828B9D28 828B8B00 828BEEA0 828C0920',
        67: '828DD508 828DED58 828DD1E8 828DFCC0 828DF4B0 828DE960 828D2C60 828DAFF8',
    }, 'original')


def constants():
    # Read the literal gains, cache-line stride, capture sentinel and two
    # vtables from the same package as the desktop player.
    title = TitleData()
    init = []
    for addr in [0x82004388, 0x82058FF8, 0x820037EC, 0x82001228, 0x82000428, 0x820005A0,
                 0x82E43988, 0x82E438A8, 0x820935D4, 0x820935D8, 0x820935E4, 0x82092860, 0x82092868,
                 0x8204AA44, 0x82008298, 0x8200829C, 0x820931D0, 0x820931D4, 0x82001224,
                 0x82083D78, 0x82083D7C, *range(0x82093220,0x82093240,4),
                 0x82092D74, 0x82092D78, 0x82092D84, 0x82092C70, 0x82092C84, 0x820928A8]:
        data = title.read(addr)
        init.append(f'W32({addr:#x}u, {int.from_bytes(data, "big"):#x}u);')
    return '\n'.join(init)


def run():
    template = source(here/'audit/check_mixer_pc.cpp')
    media = source(here/'media_sound.cpp')
    movie = 'namespace gamma_media { std::mutex busLock; std::shared_ptr<Sound> playing;\n'
    movie += media[media.index('void Play(std::shared_ptr<Sound>'):]
    code = template.replace('// ORIGINAL FUNCTIONS', original()).replace('// TITLE CONSTANTS', constants())
    code = code.replace('// MOVIE MIX', movie)
    with scratch('GammaMixDiff-') as work:
        work.run([work.build('test', unit_flags('cpu/dispatch') + include(here), code=code)], timeout=30)


if __name__ == '__main__':
    run()
