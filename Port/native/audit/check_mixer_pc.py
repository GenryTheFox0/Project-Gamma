"""Differential test against the original local USA title functions.

Consumes only source and packaged scalar constants. Builds in a temporary
directory, never starts the game and never opens an audio endpoint.
"""

from source_edit import source
from test_bench import NATIVE as here, TitleData, reference_functions, refused, routine_table, run_with_dispatch


# Routines that the title reaches through its function table.
CALLBACKS = '828C0498 828DD1E8 828AF370 828AEFD8 828DAFF8 828B8B00 828BEEA0 828B9D28'
# Literal gains, cache-line stride, capture sentinel and two vtables.
CONSTANTS = '''82004388 82058FF8 820037EC 82001228 82000428 820005A0 82E43988 82E438A8 820935D4 820935D8 820935E4
    82092860 82092868 8204AA44 82008298 8200829C 820931D0 820931D4 82001224 82083D78 82083D7C 82092D74 82092D78
    82092D84 82092C70 82092C84 820928A8'''


def original():
    return reference_functions({
        52: '8273D220',
        53: '8273DD34',
        65: '828A98F8 828AAEF0 828B0438 828B05C0 828B2F20 828B3450 828B31C0 828B35C8 828AEFD8 828AF370 828ACD10',
        66: '828BB410 828BBA18 828C0498 828C0908 828C0910 828BAC80 828BB6B0 828C0898 828BBB88 828BA5D0 828BEE80 828C76B0 828CA5A8 828B9D28 828B8B00 828BEEA0 828C0920',
        67: '828DD508 828DED58 828DD1E8 828DFCC0 828DF4B0 828DE960 828D2C60 828DAFF8',
    }, 'original')


def constants():
    # Read them from the same package as the desktop player.
    title = TitleData()
    init = []
    for addr in [*(int(word, 16) for word in CONSTANTS.split()), *range(0x82093220, 0x82093240, 4)]:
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
    code = code.replace('// UNUSED ROUTINES', refused('original_82738458', 'original_828AE610', 'original_828DF7E8'))
    code = code.replace('// ROUTINE TABLE', routine_table(CALLBACKS, 'original_'))
    run_with_dispatch(code)


if __name__ == '__main__':
    run()
