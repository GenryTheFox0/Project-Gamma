"""Index the title's shaders and read local shader and pipeline captures.

Recipes hold identifiers, archive offsets, options and render states only. No shader,
driver or asset payload is copied.
"""
from pathlib import Path
import re
import struct

NATIVE = Path(__file__).resolve().parent
ARCHIVE = NATIVE.parents[1]/'Gamma-Menu-RU/RU_Game/data/xenon/SHADEREF.ARC'
USAGE = struct.Struct('<QI84sQQ')
PIPELINES = (0x32505358, 112)


def hash64(code):
    mask = (1 << 64)-1
    mul = 0x9E3779B97F4A7C15
    h = len(code)*mul & mask
    top = len(code) & ~7
    for v, in struct.iter_unpack('<Q', code[:top]):
        h = ((h ^ v)*mul) & mask
        h ^= h >> 29
    h = ((h ^ int.from_bytes(code[top:], 'little'))*mul) & mask
    return h ^ (h >> 32)


def archive_records(archive=ARCHIVE):
    """Map (hash, words, stage) to the offset of each shader in the archive."""
    blob = archive.read_bytes()
    records = {}
    for match in re.finditer(rb'\x10\x2a\x11[\x00\x01]', blob):
        at = match.start()
        if at+28 > len(blob):
            continue
        stage, vsz, psz, _, _, _, desc = struct.unpack_from('>7I', blob, at)
        if not 36 <= desc <= vsz-8 or at+vsz+psz > len(blob):
            continue
        off, size = struct.unpack_from('>II', blob, at+desc)
        if off+size > psz or size % 12 or not 0 < size <= 65536:
            continue
        start = at+vsz+off
        src = blob[start:start+size]
        code = b''.join(src[i:i+4][::-1] for i in range(0, len(src), 4))
        records[(hash64(code), size//4, 1-(stage & 1))] = start
    return records


def variants(path):
    """Yield the cache key and the (hash, words, stage, options) of each captured variant."""
    for h, meta, options, key, check in USAGE.iter_unpack(path.read_bytes()):
        yield (key, check), (h, meta >> 8, meta & 255, options)


def shader_row(key, variant, offset):
    h, words, stage, options = variant
    return (f'{{0x{h:016x}ull, {{0x{key[0]:016x}ull,0x{key[1]:016x}ull}}, {offset}, {words}, {stage}, '
            f'{{{",".join(map(str, options))}}}}},')


def pipelines(cache):
    """Yield the state key, vertex key and pixel key of each pipeline in a player cache folder."""
    data = (cache/'shaders.bin').read_bytes()
    at = 8
    shaders = {}
    while at+24 <= len(data):
        key, check, size, _ = struct.unpack_from('<QQII', data, at)
        at += 24
        if at+size > len(data):
            break
        if data[at:at+4] == b'DXBC':
            shaders[data[at:at+size]] = (key, check)
        at += size
    data = (cache/'pipelines.bin').read_bytes()
    if struct.unpack_from('<II', data) != PIPELINES:
        raise ValueError('Unrecognised pipeline cache')
    at = 8
    while at+112 <= len(data):
        state = data[at:at+96]
        vs, ps, driver, _ = struct.unpack_from('<4I', data, at+96)
        at += 112
        if at+vs+ps+driver > len(data):
            break
        vertex = shaders.get(data[at:at+vs])
        pixel = shaders.get(data[at+vs:at+vs+ps]) if ps else (0, 0)
        if vertex and pixel:
            yield state, vertex, pixel
        at += vs+ps+driver


def state_row(vertex, pixel, values):
    keys = ','.join(f'{{0x{a:016x}ull,0x{b:016x}ull}}' for a, b in (vertex, pixel))
    return f'{{{keys},{{{",".join(map(str, values))}}}}},'
