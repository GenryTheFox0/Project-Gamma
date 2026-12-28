"""Use the Windows transform and resource routines in all USA title callers.

Apply after desktop_link and before native_entries. Every local compiler clone
is checked against the same source as its public entry. Only the ABI wrappers
remain in the generated units. The implementations use the normal PC compiler
and run from one shared object.
"""
import collections
import hashlib
import re


# Entry, Windows implementation, identical compiler bodies, direct call sites,
# SHA-256 of the untouched function body after universal newline decoding.
ROUTINES = {
    '826B0918': ('lookup', 38, 591, '6faf1388aff0a092f20c67717ddd408cf03524244978d4ec7a44030d397a1171'),
    '826B46B0': ('resourceKey', 39, 941, '3044ed7549d6b50b00327e973870437ba47aa8e017b37126169374df33871879'),
    '826BD6F0': ('multiply', 30, 156, '3c9bd70093e768afa13898a9a40c3d8cee7f3da9358610f13974c441c7d6d320'),
    '826BD808': ('copyMatrix', 45, 886, 'fddeec7d0b4b408868b3ef673bc9e59cbc124fa206baa88326257bd97e275f51'),
    '826BDAA8': ('identity', 35, 147, '157b351b1ff75741c8491d5b5d255024d19569ef4b04d0fa8adc2f24b9b513d7'),
}
KEYS = '|'.join(ROUTINES)
FUNCTION = re.compile(
    r'(?P<head>(?:PPC_FUNC\(__imp__sub_(?P<entry>' + KEYS + r')\)|'
    r'static void local_sub_(?P<local>' + KEYS + r')\([^\n]*\)) \{)(?P<body>.*?)\n\}', re.S)
CALL = re.compile(rb'sub_(' + KEYS.encode() + rb')\(ctx, base\)')
DECLARATIONS = 'namespace gamma_pc_data {\n' + ''.join(
    'void ' + name + '(PPCContext&, uint8_t*);\n' for name, *_ in ROUTINES.values()) + '}\n'


def adapt(here, root, jobs, source, put, one, probe=False):
    tree = root / 'source/xexrecomp_port/generated/game'
    bodies, calls, public = (collections.Counter() for _ in range(3))

    def replace(match):
        key = match['entry'] or match['local']
        name, _, _, expected = ROUTINES[key]
        if hashlib.sha256(match['body'].encode()).hexdigest() != expected:
            raise RuntimeError(f'Unreviewed source for {name} in unit {i}')
        bodies[key] += 1
        public[key] += bool(match['entry'])
        return match['head'] + f'\n    gamma_pc_data::{name}(ctx, base);\n}}'

    count = 0
    for i in range(128):
        key = f'ppc{i}'
        path = jobs.get(key, tree / f'ppc_recomp.{i}.cpp')
        data = path.read_bytes()
        if b'sub_826B' not in data:
            continue
        calls.update(item.decode() for item in CALL.findall(data))
        unit = data.decode('utf-8-sig').replace('\r\n', '\n')
        unit, changed = FUNCTION.subn(replace, unit)
        if not changed:
            continue
        header = '#include "ppc_recomp_shared.h"'
        unit = one(unit, header, header + '\n' + DECLARATIONS)
        jobs[key] = put(f'data_pc_unit_{i}.cpp', unit)
        count += 1

    for key, (name, copies, sites, _) in ROUTINES.items():
        if (bodies[key], calls[key], public[key]) != (copies, sites, 1):
            raise ValueError(f'Unexpected {name} bodies/sites/entries '
                             f'{bodies[key]}/{calls[key]}/{public[key]}')
    implementation = source(here / 'next/data_pc.cpp')
    if probe:
        implementation = '#define GAMMA_DATA_PROBE 1\n' + implementation
    jobs['+data_pc'] = put('data_pc.cpp', implementation)
    if probe:
        app = source(jobs['app/main'])
        stop = '    logx::Flush();\n    kernel::Shutdown(0);'
        app = one(app, stop, '    gamma_pc_data::report();\n' + stop)
        jobs['app/main'] = put('data_pc_main.cpp', 'namespace gamma_pc_data { void report(); }\n' + app)
    print(f'PC x64 data: {count} units, {sum(bodies.values())} implementations, '
          f'{sum(calls.values())} call sites: ' +
          ', '.join(f'{name}={calls[key]}' for key, (name, *_) in ROUTINES.items()), flush=True)
