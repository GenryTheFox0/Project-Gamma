"""Include the Windows tile reader and the three private driver exports."""


def adapt(here, objects, source, put, one):
    # Keep the registrations in a dedicated translation unit. The loader
    # resolves them through FindExport, just like the other XAM services.
    objects['+hw'] = here / 'hardware_tiles.cpp'


def check():
    """Run separately after overlays are built. Never launch the game."""
    import io
    import struct
    from PIL import Image

    from award_store import standalone
    from source_edit import part, source
    from test_bench import (CATALOGUE, NATIVE as here, RUNTIME as sdk, include, private_input, scratch,
                            unit_flags)
    blob = private_input(CATALOGUE).read_bytes()
    magic, _, allocated, used, free, _ = struct.unpack_from('>6I', blob)
    if magic != 0x58444246 or len(blob) != 547622:
        raise ValueError('Expected the verified USA catalogue')
    start = 24 + 18 * allocated + free * 8
    with scratch('GammaTileTest-') as work:
        standalone(here, work.put)
        with (work/'reference.bin').open('wb') as ref:
            def picture(kind, image_id, image):
                rgba = image.convert('RGBA')
                ref.write(struct.pack('<III', kind, image_id, rgba.width))
                ref.write(rgba.tobytes())
            for i in range(used):
                ns, image_id, offset, length = struct.unpack_from('>HQII', blob, 24 + i * 18)
                if ns == 2:
                    pos = start + offset
                    picture(9 if image_id >= 0x10000 else 0, image_id,
                            Image.open(io.BytesIO(blob[pos:pos + length])))
            icon = private_input(here/'assets/Gamma.ico')
            ico = Image.open(icon).ico
            for side, kind in [(64, 2), (32, 3)]:
                picture(kind, 0, ico.getimage((side, side)))
        # The public player resources omit this icon, so the test links its own.
        (work/'Gamma.ico').write_bytes(icon.read_bytes())
        work.run(['rc.exe', '/nologo', '/fo', work/'icon.res', work.put('icon.rc', '1 ICON "Gamma.ico"\n')])
        # Exercise the SDK's real XOVERLAPPED completion code in isolation.
        work.put('complete.inc', part(source(sdk/'xam/xam.cpp'), 'uint32_t Complete(', 'uint32_t NewEnumerator('))
        exe = work.build('HardwareTest', unit_flags('cpu/dispatch') + include(work.folder, here, here/'base', sdk),
                         here/'hardware_tiles_test.cpp', work/'icon.res', '-lwindowscodecs', '-lole32', '-luser32')
        work.run([exe, CATALOGUE])


if __name__ == '__main__':
    check()
