"""Adapt Beta 4's XDBF reader, player-local storage and XMsg routes."""


def adapt(here, objects, source, put, one):
    awards = source(objects['xam/achievements'])
    # Keep the SDK's Achievement type, on-disk Unlock record, XDBF constants
    # and endian helpers. Embed the implementation for incremental rebuilds.
    awards = awards[:awards.index('std::map<uint16_t, std::string> ReadStrings(')]
    awards = one(awards, '#include "xam/xam.h"', '''#include "xam/xam.h"
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <algorithm>
#include <atomic>
#include <array>
#include <filesystem>
#include <utility>''')
    awards = one(awards, 'std::string g_file;', 'std::string g_override;')
    awards += source(here/'hardware_awards.hpp')
    objects['xam/achievements'] = put('pc_award_store.cpp', awards)

    api = source(objects['xam/xam'])
    marker = 'XAM_EXPORT(0x1F4, XMsgInProcessCall) {'
    api = one(api, marker, '''bool CheckAwardIO(uint32_t overlapped, uint32_t size);
uint32_t FinishAwardIO(uint32_t overlapped, uint32_t result);

''' + marker)
    music = '    if (MusicMessage(a[1], a[2], result)) return result;'
    api = one(api, music, '    if (AchievementsMessage(a[1], a[2], result)) return result;\n' + music)
    # The title's 824C4C50 wrapper checks the sign of the synchronous
    # result, then reads KTHREAD.LastError. Async calls use XOVERLAPPED.
    route = '''    if (a[1] == 0xB0008 && !CheckAwardIO(a[2], a[4])) return 0x80070057u;
    if (AchievementsMessage(a[1], a[3], result)) return FinishAwardIO(a[2], result);'''
    api = one(api, '    if (AchievementsMessage(a[1], a[3], result)) return Complete(a[2], result);', route)
    ex = '''XAM_EXPORT(0x1FC, XMsgStartIORequestEx) {
    uint32_t result = kErrorSuccess;'''
    api = one(api, ex, ex + '\n' + route)
    objects['xam/xam'] = put('pc_award_messages.cpp', api)


def standalone(here, tmp):
    """Rebuild the test overlays privately, including the production VM."""
    from desktop_services import adapt as desktop_adapt
    from host_addresses import adapt as host_addresses
    from win_memory import windows_allocations

    def put(name, data):
        destination = tmp / name
        destination.write_text(data, encoding='utf-8')
        return destination

    def source(path):
        return path.read_text(encoding='utf-8-sig')

    def one(text, old, new):
        if text.count(old) != 1:
            raise RuntimeError(f'Unexpected award source layout: {old!r}')
        return text.replace(old, new)

    objects = {'xam/xam': here/'out/pc_services.cpp', 'xam/achievements': here/'out/pc_achievements.cpp'}
    desktop_adapt(here, objects, source, put, one)
    adapt(here, objects, source, put, one)
    memory = {'kernel/memory': windows_allocations(here, here/'base', source, one, put)}
    host_addresses(here, memory, source, put, one)
    body = source(objects['xam/xam'])
    routes = body[body.index('namespace xam {'):body.index('uint32_t NewEnumerator(')] + '\n}\n'
    routes += 'namespace kernel { using namespace xam;\n'
    routes += body[body.index('constexpr uint32_t kMsgInviteAccepted'):body.index('// system\n\nXAM_EXPORT(0x280')]
    put('award_dispatch.inc', routes + '\n}\n')
    return objects


def check():
    import hashlib
    import json
    from pathlib import Path
    import struct
    import subprocess as sp
    import tempfile

    here = Path(__file__).resolve().parent
    from gamma_workspace import arguments, build_root
    build = build_root() / 'build'
    sdk = build/'_deps/hulk_xex_sdk-src/runtime'
    plan = json.loads(sp.check_output(['ninja', '-C', build, '-t', 'compdb', '-x']))
    unit = next(e for e in plan if 'HulkXexNative.dir/' in e['output']
                and e['output'].endswith('/runtime/xam/achievements.cpp.obj'))
    cc = arguments(unit['command'].split(' -MD -MT ')[0])
    cc += ['-I', str(here), '-I', str(here/'ui'), '-I', str(here/'base'), '-I', str(sdk/'xam')]
    data = (here.parent/'QA/Awards/catalogue.xdbf').read_bytes()
    if hashlib.sha256(data).hexdigest() != 'd28aab618d444b6dcbc8dfe100145e710cf1b613d2b6cfd6597baf8aa3209b3a':
        raise ValueError('Unexpected title catalogue')
    with tempfile.TemporaryDirectory(prefix='GammaAwardTest-') as name:
        tmp = Path(name)
        objects = standalone(here, tmp)
        # Exercise the actual USA wrapper and its KTHREAD error read without
        # booting the game or loading any installed profile.
        original = (build_root()/'source/xexrecomp_port/generated/game/ppc_recomp.26.cpp').read_text(
            encoding='utf-8-sig')
        helper = original.index('static void local_sub_824C63F8(PPCContext& __restrict ctx, uint8_t* base) {')
        write = original.index('PPC_FUNC(__imp__sub_824C4C50) {')
        fragment = original[helper:original.index('\n}', helper)+2] + '\n'
        fragment += original[original.rindex('#define PPC_SPILL', 0, write):
                             original.index('PPC_WEAK_FUNC(sub_824C4C50,', write)]
        if fragment.count('ppc_import(ctx, base, 35)') != 1:
            raise RuntimeError('Unexpected XUserWriteAchievements dispatch layout')
        (tmp/'award_wrapper.inc').write_text(fragment, encoding='utf-8')
        (tmp/'catalogue.xdbf').write_bytes(data)
        for src in objects.values():
            sp.run(cc + ['-c', str(src), '-o', str(src.with_suffix('.obj'))], cwd=tmp, check=True)
        exe = tmp/'AwardTest.exe'
        sp.run(cc + ['-I', str(tmp), '-UNDEBUG', str(here/'hardware_awards_test.cpp'),
                     '-fuse-ld=lld', '-o', str(exe)], cwd=tmp, check=True)
        sp.run([str(exe), 'write'], cwd=tmp, check=True, timeout=30)
        profile = tmp/'Игрок-1 🟢'/'achievements.bin'
        snapshot = profile.read_bytes()
        records = list(struct.iter_unpack('<IIQ', snapshot))
        assert [x[0] for x in records] == [2, 3, 4, 5]
        assert all(not x[1] and x[2] for x in records)
        sp.run([str(exe), 'read'], cwd=tmp, check=True, timeout=30)
        assert profile.read_bytes() == snapshot
        assert not list(tmp.rglob('*.new-*'))
        print('PASS: independent reload, 16-byte legacy records, identical first profile, no leftover .new files')


if __name__ == '__main__':
    check()
