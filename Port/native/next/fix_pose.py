"""Keep a dead soldier's animation and physics ownership in sync.

Apply after data_pc, before native_entries. Optional soldier tracing can be
installed either side of this pass. No timer or actor cache is needed.
"""
import hashlib
import re


PINS = {
    (22, '8243A4D8'): '49df77e586b38d2229a6788b632c3ed876a1926b80601b31b079a6f7b87be284',
    (25, '8249F9C0'): '6a19724abd6e3252e21b0ffea5b507c1f4670d66c2390d8ed171fcf75ce386e2',
    (25, '8249FC58'): 'f1e929e5a5104b2952a24cd1ef8d521bac3f52b1d4c45e6ec2141f9bee569e64',
    (25, '824A0DF8'): '6ae9299cb38a1aa8060fba5952addb2fc8f76b8304923d7348e9802f7c1d872b',
    (25, '824A1030'): '76bd2df21542f988669ca0e9518546d79c2356b0baf524dc43ba07644c4b3a13',
    (39, '825F4288'): '579a657a56b5e90c9ee27422f8897592fc3ce1ba0ef5d4bd33c653b20be0ef77',
    (50, '82715E58'): 'd1d695b64f0fdddc1f053004cf7d8e3350168446c07d0d0b529603d305736434',
    (50, '827161B8'): '2c34ea95b0e5b95a8b5702420ca876107aaf30efd9cd3fb0c5d491f2f291f20b',
}
TRACE = re.compile(r'^\tif \(gamma_soldier::enabled\) gamma_soldier::sample\([^\n]*\);\n', re.M)


def adapt(here, root, jobs, source, put, one):
    tree = root / 'source/xexrecomp_port/generated/game'
    units = {i: source(jobs.get(f'ppc{i}', tree / f'ppc_recomp.{i}.cpp'))
             for i in (22, 25, 39, 50)}
    for (i, address), digest in PINS.items():
        unit = units[i]
        start = unit.index(f'PPC_FUNC(__imp__sub_{address}) {{')
        fn = unit[start:unit.index('\n}', start) + 2]
        if hashlib.sha256(TRACE.sub('', fn).encode()).hexdigest() != digest:
            raise ValueError(f'Unreviewed soldier transition at {address}')

    # Both pickup variants own the same +932 interface. At the branch the
    # enclosing actor is in a different register in each implementation.
    for i, label, actor in ((22, '8243A5B0', 'r30'), (25, '824A0EB0', 'r29')):
        branch = f'if (cr0.eq) goto loc_{label};'
        units[i] = one(units[i], branch,
                       f'if (cr0.eq && !gamma_pose::partialPickup(base, uint32_t({actor}), '
                       f'uint32_t(r11))) goto loc_{label};')

    # The direct route already creates the physics channel, crossfades the
    # previous clip, emits HitReactComplete once and notifies the component.
    # Return through the original 112-byte frame without doing these twice.
    marker = '\t// 8249F9FC ori r11, r11, 0x40\n'
    direct = '''\tif (gamma_pose::missingStart(base, uint32_t(r31), uint32_t(r11))) {
\t\tr3 = r31;
\t\tlr = 0x8249FA50ull;
\t\tPPC_SPILL;
\t\tsub_8249FC58(ctx, base);
\t\tPPC_RELOAD;
\t\tgoto loc_8249FA50;
\t}
'''
    unit = one(units[25], marker, direct + marker)
    branch = '\t// 8249FCA8 bc 4, 2, 0x8249FD40\n\tif (!cr0.eq) goto loc_8249FD40;'
    units[25] = one(unit, branch, branch.replace('!cr0.eq',
                    '!cr0.eq && !gamma_pose::emptyStartedRig(base, uint32_t(r31))'))
    header = '#include "ppc_recomp_shared.h"'
    code = source(here / 'next/fix_pose.inc')
    for i in (22, 25):
        jobs[f'ppc{i}'] = put(f'fix_pose_unit_{i}.cpp', one(units[i], header, header + '\n' + code))
    print('PC soldier: dead-only ragdoll transitions, two carry paths, split and direct events',
          flush=True)
