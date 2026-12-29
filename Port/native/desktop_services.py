"""Use the title's desktop system UI in the existing XAM translation unit."""


def adapt(here, objects, source, put, one):
    api = source(objects['xam/xam'])
    # Keep keyboard, storage selection and disc handling from the SDK. Drop
    # its automatic sign-in/friends success and the focused-button shortcut.
    for start, stop, marker in [
        ('// system UI: nothing is drawn', '// (user, flags, default text,',
         'XAM_EXPORT(0x2BC, XamShowSigninUI)'),
        ('namespace {\n\nstd::string ReadWideText(', '// the console shows the error',
         'XAM_EXPORT(0x2DC, XamShowMessageBoxUIEx)'),
    ]:
        first = api.index(start)
        old = api[first:api.index(stop, first)]
        if old.count(marker) != 1:
            raise RuntimeError(f'Unexpected XAM system UI near {marker}')
        api = one(api, old, '')
    api = one(api, '''    uint32_t m = a[0];
    W32(m, 1280);
    W32(m + 4, 720);
    W32(m + 8, 0);
    W32(m + 0xC, 1);
    W32(m + 0x10, 1);''', '''    const bool wide = app::Widescreen();
    uint32_t m = a[0];
    W32(m, wide ? 1280u : 640u);
    W32(m + 4, wide ? 720u : 480u);
    W32(m + 8, 0);
    W32(m + 0xC, wide ? 1u : 0u);
    W32(m + 0x10, wide ? 1u : 0u);''')
    # Embed the implementation so changes invalidate the incremental build.
    api += '\n' + source(here / 'desktop_services.inc')
    objects['xam/xam'] = put('desktop_services.cpp', api)


if __name__ == '__main__':
    # Compile a throwaway host against the same ABI and Complete() as Beta 4.
    # Neither the installed game nor the build output is touched by this test.
    from pathlib import Path
    import json
    import subprocess as sp
    import tempfile

    here = Path(__file__).resolve().parent
    from gamma_workspace import arguments, build_root
    build = build_root() / 'build'
    plan = json.loads(sp.check_output(['ninja', '-C', build, '-t', 'compdb', '-x']))
    [unit] = [e for e in plan if 'HulkXexNative.dir/' in e['output']
              and e['output'].endswith('/runtime/xam/xam.cpp.obj')]
    cc = arguments(unit['command'].split(' -MD -MT ')[0]) + ['-I', str(here)]
    sdk = Path(unit['file']).read_text(encoding='utf-8-sig')
    code = (here / 'desktop_services_test.cpp').read_text(encoding='utf-8-sig')
    code += '\n' + sdk[sdk.index('namespace xam {'):sdk.index('uint32_t NewEnumerator(')] + '\n}\n'
    with tempfile.TemporaryDirectory(prefix='GammaDesktopServices-') as tmp:
        exe = Path(tmp) / 'desktop_services_test.exe'
        sp.run(cc + ['-UNDEBUG', '-x', 'c++', '-', '-o', str(exe), '-luser32', '-lgdi32'], input=code.encode(),
               cwd=tmp, check=True)
        sp.run([exe], cwd=tmp, check=True, timeout=20)
