"""Stabilize the carried breakable's hinged physics body in the USA player."""
import hashlib


def adapt(here, root, jobs, source, put, one):
    tree = root / 'source/xexrecomp_port/generated/game'
    unit = source(jobs.get('ppc2', tree / 'ppc_recomp.2.cpp'))
    first = unit.index('\t// 821F1D04 cmpli cr6, r24, 0\n')
    last = unit.index('loc_821F1D58:', first)
    span = unit[first:last]
    if hashlib.sha256(span.encode()).hexdigest() != (
            '685311297eb4fabf37ec45db0235b4a54b7ce3a0d36f367e45c2b3bc67ba3d9c'):
        raise ValueError('Unreviewed carried body keyframe in 821F15E0')
    site = '\t// 821F1D3C fdivs f29, f30, f0, f0\n\tf29 = ppc_single(f30 / f0);'
    call = ('\t// 821F1D3C carried body keyframe gain\n'
            '\tf29 = gamma_doors::gain(base, uint32_t(r31), uint32_t(r24), f30, f0);')
    unit = unit[:first] + one(span, site, call) + unit[last:]
    header = '#include "ppc_recomp_shared.h"'
    decl = 'namespace gamma_doors { double gain(const uint8_t*, uint32_t, uint32_t, double, double); }'
    jobs['ppc2'] = put('doors_unit_2.cpp', one(unit, header, header + '\n' + decl))
    jobs['+doors'] = here / 'next/doors.cpp'
    print('PC doors: carried breakable with limited hinges, one keyframe site 821F1D3C', flush=True)
