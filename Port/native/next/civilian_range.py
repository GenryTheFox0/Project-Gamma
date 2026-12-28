"""Move ambient sidewalk spawning farther ahead on the PC city preset.

Read only the caller's saved LR in the verified USA frame. Keep scripted
requests, the density cap, timeouts, waypoint odds and all global constants
unchanged. Apply after city_fix and before native_entries.
"""
import hashlib


def _check(unit, entry, digest):
    start = unit.index('PPC_FUNC(__imp__sub_' + entry + ') {')
    if hashlib.sha256(unit[start:unit.index('\n}', start) + 2].encode()).hexdigest() != digest:
        raise ValueError('Unreviewed pedestrian routine ' + entry)


def adapt(here, root, jobs, source, put, one):
    tree = root / 'source/xexrecomp_port/generated/game'
    manager, markers = [source(jobs.get(f'ppc{i}', tree / f'ppc_recomp.{i}.cpp')) for i in (5, 12)]
    _check(manager, '82258868', 'ec2d46a1ca815668ddf889f98f1a59edf621e035951c0b81b9e24ce031cae467')
    _check(manager, '82257648', '4574ec6b932f2d936046955b9fb0036041ec92dea4ebbaae0760b2d6aabe66bc')
    _check(manager, '82258558', 'fc5655b08436dfe6fb5ed39d45e3b5f70fdcc3fd872572e219847645fca05824')
    _check(markers, '82324300', '68aa825a77b07680417004d70c665b46eaf77f923447fc3c84bb5a7438c35db4')

    # The city options are immutable after the existing game settings init.
    # Default to retail until the PC view distance has actually been loaded.
    settings = source(jobs['+settings'])
    if settings.count('inline Options loaded=original;') != 1:
        raise ValueError('Apply pedestrian range after the PC city options')
    settings += '''
namespace gamma_city::pedestrians {
bool extended() { return valid(loaded) && loaded[0] >= desktop[0]; }
}
'''
    common = '''
namespace gamma_city::pedestrians {
bool extended();
inline constexpr double forward = 150.0;
inline constexpr double retention = 75.0;
}
'''
    head = '#include "ppc_recomp_shared.h"'
    manager = one(manager, head, head + '\n' + common)
    markers = one(markers, head, head + '\n' + common)

    def guard(unit, entry, test):
        start = 'PPC_FUNC(__imp__sub_' + entry + ') {'
        return one(unit, start, start + '\n\tconst bool pcWalkers = gamma_city::pedestrians::extended() && ' + test + ';')

    # 82257970 uses the same eviction helper to obtain a slot for a separate
    # request. Only the normal EICivilianManager::Update call gets extra range.
    manager = guard(manager, '82257648', 'uint32_t(ctx.lr) == 0x82258964u')
    manager = guard(manager, '82258558', 'uint32_t(ctx.lr) == 0x82258974u')
    # 82258558 saves its own return at old SP - 8 then reserves 256 bytes.
    # Check both return sites before widening either front-facing marker gate.
    markers = guard(markers, '82324300',
                    'uint32_t(ctx.lr) == 0x822586C0u &&\n'
                    '\t    ppc_ld32(PPC_DISP(ctx.r[1], 248)) == 0x82258974u')

    def replace_load(unit, pc, reg, base, disp, field, squared=True):
        prior = (f'// {pc} lfs {reg}, {disp}(r{base})\n'
                 f'\t{reg} = ppc_ldf32(PPC_DISP(r{base}, {disp}));')
        value = 'gamma_city::pedestrians::' + field
        if squared:
            value += ' * ' + value
        return one(unit, prior, prior.replace('= ppc_ldf32', '= pcWalkers ? ' + value + ' : ppc_ldf32'))

    manager = replace_load(manager, '8225769C', 'f30', 10, -28416, 'retention')
    manager = replace_load(manager, '8225862C', 'f0', 11, 11072, 'forward', False)
    # The 50/100 falloff curve at 822586F4..82258738 is relative to the
    # projected search point, not the camera. Leave the probability curve alone.
    markers = replace_load(markers, '8232448C', 'f22', 9, 10928, 'forward')
    markers = replace_load(markers, '82324628', 'f0', 11, 10928, 'forward')
    jobs['+settings'] = put('civilian_range_settings.cpp', settings)
    jobs['ppc5'] = put('civilian_range_unit_5.cpp', manager)
    jobs['ppc12'] = put('civilian_range_unit_12.cpp', markers)
    print('PC ambient pedestrians: front and search 100->150, retention 50->75, original cap and cadence', flush=True)
