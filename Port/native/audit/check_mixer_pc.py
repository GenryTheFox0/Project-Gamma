"""Differential test against the original local USA title functions.

Consumes only source and packaged scalar constants. Builds in a temporary
directory, never starts the game and never opens an audio endpoint.
"""
import json
from pathlib import Path
import re
import struct
import subprocess as sp
import sys
import tempfile

here = Path(__file__).resolve().parents[1]
root = here.parents[1]
tree = root / 'source/xexrecomp_port/generated/game'
build = root / 'build'
sdk = build / '_deps/hulk_xex_sdk-src/runtime'
sys.path.insert(0,str(here))
from vmx128 import correct


def original():
    units = {
        52: '8273D220',
        53: '8273DD34',
        65: '828A98F8 828AAEF0 828B0438 828B05C0 828B2F20 828B3450 828B31C0 828B35C8 828AEFD8 828AF370 828ACD10',
        66: '828BB410 828BBA18 828C0498 828C0908 828C0910 828BAC80 828BB6B0 828C0898 828BBB88 828BA5D0 828BEE80 828C76B0 828CA5A8 828B9D28 828B8B00 828BEEA0 828C0920',
        67: '828DD508 828DED58 828DD1E8 828DFCC0 828DF4B0 828DE960 828D2C60 828DAFF8',
    }
    declarations, bodies = [], []
    for i, addresses in units.items():
        unit = (tree / f'ppc_recomp.{i}.cpp').read_text(encoding='utf-8-sig')
        if i==66:
            unit=correct(unit,13)
        for pc in addresses.split():
            idx = unit.index(f'PPC_FUNC(__imp__sub_{pc}) {{')
            start = unit.rindex('#define PPC_SPILL', 0, idx)
            end = unit.index(f'PPC_WEAK_FUNC(sub_{pc},', idx)
            body = unit[start:end]
            assert body.count('PPC_FUNC(') == 1
            declarations.append(f'PPC_EXTERN_FUNC(original_{pc});')
            bodies.append(re.sub(r'\b(?:__imp__|local_)?sub_([0-9A-F]{8})\b', r'original_\1', body))
    return '\n'.join(declarations + bodies)


def constants():
    # Read the literal gains, cache-line stride, capture sentinel and two
    # vtables from the same package as the desktop player.
    pack = (here.parent / 'QA/Awards/Gamma-PC.gdat').read_bytes()
    pos = 14*4 + 24 + (0x8219F920 - 0x82110000)//4

    def word():
        nonlocal pos
        n = struct.unpack_from('<I', pack, pos)[0]
        pos += 4
        return n

    def take(n):
        nonlocal pos
        pos += n
        return pack[pos-n:pos]

    for _ in range(word()):
        take(word())
        take(word()*8)
    for _ in range(word()):
        take(word())
        take(8)
    ranges = []
    for _ in range(word()):
        addr = word()
        ranges.append((addr, take(word())))
    init = []
    for addr in [0x82004388, 0x82058FF8, 0x820037EC, 0x82001228, 0x82000428, 0x820005A0,
                 0x82E43988, 0x82E438A8, 0x820935D4, 0x820935D8, 0x820935E4, 0x82092860, 0x82092868,
                 0x8204AA44, 0x82008298, 0x8200829C, 0x820931D0, 0x820931D4, 0x82001224,
                 0x82083D78, 0x82083D7C, *range(0x82093220,0x82093240,4),
                 0x82092D74, 0x82092D78, 0x82092D84, 0x82092C70, 0x82092C84, 0x820928A8]:
        data = next(block[addr-va:addr-va+4] for va, block in ranges if va <= addr <= va+len(block)-4)
        init.append(f'W32({addr:#x}u, {int.from_bytes(data, "big"):#x}u);')
    return '\n'.join(init)


def run():
    template = (here/'audit/check_mixer_pc.cpp').read_text(encoding='utf-8-sig')
    media = (here/'media_sound.cpp').read_text(encoding='utf-8-sig')
    movie = 'namespace gamma_media { std::mutex busLock; std::shared_ptr<Sound> playing;\n'
    movie += media[media.index('void Play(std::shared_ptr<Sound>'):]
    code = template.replace('// ORIGINAL FUNCTIONS', original()).replace('// TITLE CONSTANTS', constants())
    code = code.replace('// MOVIE MIX', movie)
    plan = json.loads(sp.check_output(['ninja', '-C', build, '-t', 'compdb', '-x']))
    [unit] = [e for e in plan if 'HulkXexNative.dir/' in e['output']
              and e['output'].endswith('/runtime/cpu/dispatch.cpp.obj')]
    cc = unit['command'].split(' -MD -MT ')[0].split() + ['-I', str(here)]
    with tempfile.TemporaryDirectory(prefix='GammaMixDiff-') as tmp:
        exe = Path(tmp)/'test.exe'
        sp.run(cc + ['-UNDEBUG', '-x', 'c++', '-', '-o', str(exe)], input=code.encode(),
               cwd=tmp, check=True)
        sp.run([exe], cwd=tmp, check=True, timeout=30)


if __name__ == '__main__':
    run()
