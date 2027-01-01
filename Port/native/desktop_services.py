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
    from source_edit import part, source
    from test_bench import NATIVE, RUNTIME, include, scratch, unit_flags

    code = source(NATIVE / 'desktop_services_test.cpp')
    code += '\n' + part(source(RUNTIME / 'xam/xam.cpp'), 'namespace xam {', 'uint32_t NewEnumerator(') + '\n}\n'
    with scratch('GammaDesktopServices-') as work:
        flags = unit_flags('xam/xam') + include(NATIVE) + ['-luser32', '-lgdi32']
        work.run([work.build('desktop_services_test', flags, code=code)], timeout=20)
