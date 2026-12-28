"""Optional, read-only animation handoff trace. Requires an explicit build
switch and both GAMMA_QA_MUTE and GAMMA_QA_SOLDIER at run time.
"""

HEADER = '''namespace gamma_soldier {
extern const bool enabled;
void sample(const uint8_t*, uint32_t, uint32_t, uint32_t, uint32_t);
}'''

# The marker is the *next* original instruction. Its operands describe the
# state at a call boundary without touching any generated register or branch.
SITES = {
    21: (
        ('8241F588 mfspr r12, 8', 'r3', '0', '0', 'dispose'),
    ),
    22: (
        ('82430AC8 lwz r11, 1216(r11)', 'r11', 'r10', '0', 'is-dead'),
        ('82433F70 cmpli cr0, r10, 0', 'r11', 'r10', 'r30', 'enclave-dead'),
        ('8243400C bl 0x82152B50', 'r3', '0', 'r30', 'enclave-dead-out'),
        ('8243567C bl 0x825B8550', 'r3', 'r31', '0', 'dead-timeout'),
    ),
    25: (
        ('824A25E8 rlwinm r11, r11, 0, 14, 14', 'r28', 'r26', 'r25', 'lethal'),
        ('8249F8F4 rlwinm r11, r11, 0, 31, 31', 'r31', 'r11', '0', 'begin-in'),
        ('8249F91C lwz r3, 1020(r31)', 'r31', '0', '0', 'begin-out'),
        ('8249F9E8 rlwinm r11, r11, 0, 31, 31', 'r31', 'r11', '0', 'full-in'),
        ('8249FA24 or r4, r30, r30', 'r31', 'r3', 'r30', 'before-drop'),
        ('8249FA2C addis r11, r0, -32252', 'r31', '0', '0', 'after-drop'),
        ('8249FA40 lwz r3, 1020(r31)', 'r31', '0', '0', 'complete'),
        ('8249FC74 lbz r11, 976(r31)', 'r31', '0', '0', 'direct-in'),
        ('8249FC98 lwz r10, 44(r3)', 'r31', 'r3', '0', 'direct-ready'),
        ('8249FCC4 addis r11, r0, -32025', 'r31', '0', '0', 'direct-begin'),
        ('8249FDBC addis r11, r0, -32252', 'r31', '0', '0', 'direct-drop'),
        ('8249FDD0 lbz r11, 1209(r31)', 'r31', '0', '0', 'direct-complete'),
        ('8249FFF8 bl 0x8218D260', 'r31', '0', '0', 'other-complete'),
        ('8249F4E8 bl 0x8218D260', 'r31', 'r30', '0', 'recover'),
        ('8249F80C addis r11, r0, -32025', 'r31', '0', '0', 'recover-out'),
        ('824A0E84 andi. r11, r11, 0x9F', 'r29', '0', '0', 'detach'),
        ('824A0EC8 lwz r11, 68(r31)', 'r29', '0', '0', 'detach-out'),
        ('824A4004 addi r25, r31, 80', 'r31', '0', '0', 'tick'),
        ('824A4E80 or r3, r31, r31', 'r31', '0', '0', 'release'),
    ),
    26: (
        ('824AE9B4 lbz r10, 1209(r30)', 'r30', 'r11', 'r3', 'death-profile'),
    ),
}


def adapt(here, root, jobs, source, put, one):
    tree = root / 'source/xexrecomp_port/generated/game'
    names = []
    for i, sites in SITES.items():
        key = f'ppc{i}'
        unit = source(jobs.get(key, tree / f'ppc_recomp.{i}.cpp'))
        header = '#include "ppc_recomp_shared.h"'
        unit = one(unit, header, header + '\n' + HEADER)
        for opcode, actor, x, y, name in sites:
            site = '0x' + opcode[:8] + 'u'
            names.append(f'case {site}: return "{name}";')
            marker = '\t// ' + opcode + '\n'
            hook = (f'\tif (gamma_soldier::enabled) gamma_soldier::sample(base, '
                    f'uint32_t({actor}), {site}, uint32_t({x}), uint32_t({y}));\n')
            unit = one(unit, marker, hook + marker)
        jobs[key] = put(f'soldier_unit_{i}.cpp', unit)
    trace = one(source(here / 'next/soldier_trace.cpp'), '// TRACE SITES', '\n'.join(names))
    jobs['+soldier_trace'] = put('soldier_trace.cpp', trace)
    print(f'PC soldier diagnostics: {len(names)} read-only events, '
          'requires GAMMA_QA_MUTE and GAMMA_QA_SOLDIER', flush=True)
