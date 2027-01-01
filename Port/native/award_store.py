"""Adapt Beta 4's XDBF reader, player-local storage and XMsg routes."""
from source_edit import digest, one, part, source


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


def award_dispatch(body):
    """Cut the message routes out of the XAM overlay, for a test without the other services."""
    return (part(body, 'namespace xam {', 'uint32_t NewEnumerator(') + '\n}\n'
            'namespace kernel { using namespace xam;\n' +
            part(body, 'constexpr uint32_t kMsgInviteAccepted', '// system\n\nXAM_EXPORT(0x280') + '\n}\n')


def title_wrapper(address):
    """Return a USA title wrapper and the error helper it calls."""
    from test_bench import title_body, title_function, title_unit
    unit = title_unit(26)
    wrapper = title_body(unit, '824C63F8', local=True) + title_function(unit, address)
    if wrapper.count('ppc_import(ctx, base, 35)') != 1:
        raise RuntimeError(f'The USA title wrapper {address} has changed')
    return wrapper


def standalone(here, put):
    """Rebuild the test overlays privately, including the production VM."""
    from desktop_services import adapt as desktop_adapt
    from host_addresses import adapt as host_addresses
    from test_bench import overlay
    from win_memory import windows_allocations

    objects = {'xam/xam': overlay('pc_services.cpp'), 'xam/achievements': overlay('pc_achievements.cpp')}
    desktop_adapt(here, objects, source, put, one)
    adapt(here, objects, source, put, one)
    memory = {'kernel/memory': windows_allocations(here, here/'base', source, one, put)}
    host_addresses(here, memory, source, put, one)
    put('award_dispatch.inc', award_dispatch(source(objects['xam/xam'])))
    return objects


def check():
    import struct
    from test_bench import CATALOGUE, NATIVE, adapter_flags, include, private_input, scratch

    cc = adapter_flags('xam/achievements')
    if digest(private_input(CATALOGUE)) != 'd28aab618d444b6dcbc8dfe100145e710cf1b613d2b6cfd6597baf8aa3209b3a':
        raise ValueError('Unexpected title catalogue')
    with scratch('GammaAwardTest-') as work:
        objects = standalone(NATIVE, work.put)
        # Exercise the actual USA wrapper and its KTHREAD error read without
        # booting the game or loading any installed profile.
        work.put('award_wrapper.inc', title_wrapper('824C4C50'))
        (work/'catalogue.xdbf').write_bytes(CATALOGUE.read_bytes())
        for key, src in objects.items():
            work.check_syntax(key, src)
        exe = work.build('AwardTest', cc + include(work.folder), NATIVE/'hardware_awards_test.cpp')
        work.run([exe, 'write'], timeout=30)
        profile = work/'Игрок-1 🟢'/'achievements.bin'
        snapshot = profile.read_bytes()
        records = list(struct.iter_unpack('<IIQ', snapshot))
        assert [x[0] for x in records] == [2, 3, 4, 5]
        assert all(not x[1] and x[2] for x in records)
        work.run([exe, 'read'], timeout=30)
        assert profile.read_bytes() == snapshot
        assert not list(work.folder.rglob('*.new-*'))
        print('PASS: independent reload, 16-byte legacy records, identical first profile, no leftover .new files')


if __name__ == '__main__':
    check()
