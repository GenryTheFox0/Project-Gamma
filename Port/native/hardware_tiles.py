"""Include the Windows tile reader and the three private driver exports."""


def adapt(here, objects, source, put, one):
    # Keep the registrations in a dedicated translation unit. The loader
    # resolves them through FindExport, just like the other XAM services.
    objects['+hw'] = here / 'hardware_tiles.cpp'


def check():
    """Run separately after overlays are built. Never launch the game."""
    import io
    import json
    import struct
    import subprocess as sp
    import tempfile
    from pathlib import Path
    from PIL import Image

    here = Path(__file__).resolve().parent
    from gamma_workspace import arguments, build_root
    build = build_root() / 'build'
    sdk = build / '_deps/hulk_xex_sdk-src/runtime'
    catalogue = here.parent / 'QA/Awards/catalogue.xdbf'
    blob = catalogue.read_bytes()
    magic, _, allocated, used, free, _ = struct.unpack_from('>6I', blob)
    if magic != 0x58444246 or len(blob) != 547622:
        raise ValueError('Expected the verified USA catalogue')
    start = 24 + 18 * allocated + free * 8
    plan = json.loads(sp.check_output(['ninja', '-C', build, '-t', 'compdb', '-x']))
    entry = next(c for c in plan if 'HulkXexNative.dir/' in c['output']
                 and c['output'].endswith('/runtime/cpu/dispatch.cpp.obj'))
    cc = arguments(entry['command'].split(' -MD -MT ')[0])
    with tempfile.TemporaryDirectory(prefix='GammaTileTest-') as name:
        tmp = Path(name)
        from award_store import standalone
        standalone(here, tmp)
        with (tmp/'reference.bin').open('wb') as ref:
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
            ico = Image.open(here/'assets/Gamma.ico').ico
            for side, kind in [(64, 2), (32, 3)]:
                picture(kind, 0, ico.getimage((side, side)))
        # Exercise the SDK's real XOVERLAPPED completion code in isolation.
        services = (sdk/'xam/xam.cpp').read_text(encoding='utf-8-sig')
        complete = services[services.index('uint32_t Complete('):services.index('uint32_t NewEnumerator(')]
        (tmp/'complete.inc').write_text(complete, encoding='utf-8')
        exe = tmp/'HardwareTest.exe'
        sp.run(cc + ['-UNDEBUG', '-I', str(tmp), '-I', str(here), '-I', str(here/'base'),
                     '-I', str(sdk), str(here/'hardware_tiles_test.cpp'),
                     str(here/'out/gamma.res'), '-fuse-ld=lld', '-lwindowscodecs', '-lole32',
                     '-luser32', '-o', str(exe)], cwd=tmp, check=True)
        sp.run([str(exe), str(catalogue)], cwd=tmp, check=True)


if __name__ == '__main__':
    check()
