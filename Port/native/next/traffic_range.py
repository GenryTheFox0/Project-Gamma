"""City-only prefetch of traffic lanes and a matching distance to recycle cars.

The two tests in 82327A38 classify 312-byte lane records. Bit 1 is the
outer rectangle, bit 0 is the inner rectangle. Bit 2 is the real visibility
test and is intentionally left alone. 82328C50 consumes these flags in
priority order, enforcing the ambient car pool limit. This pass never
writes the original constant pages, the cap, transforms or physics time.
"""
from hashlib import sha256

PINS={
    '82327A38':'4d7390a7672dae73ff647fd47e8fede0da3082bd140752b4eb6638b783163254',
    '8231B8A8':'99aabcad7f206e7392ada3e1556ded02d5248708e364f480aa57d2488f079dbc',
    '8231CB20':'1063451a0b8495cebd6c148a3a01947a5d4bf0036d86c3a44ae98fce18b34ce3',
    '82328C50':'9d93b7eea0c396f215b259507543a5918f8acd7bffc36c36c763c45b7ce00fa7',
    '82320670':'42a134b3470591256dddd966a9836b99715052eb9466e1d54ce62cc1db26a170',
    '82328F28':'df665cb7a07bdf36997564ace6a6241692a3aef1b22298bf307cceefac43c147',
}
SITES=(
    ('82327A90','f11',11072,'priority'),
    ('82327A9C','f0',-22720,'outer'),
    ('8231B98C','f0',10928,'recycleSquared'),
    ('8231CB74','f0',10928,'recycleSquared'),
)
SIGNATURE='''
namespace gamma_city::traffic {
struct Range {float priority,outer,recycleSquared;};
const Range* active();
}
'''
IMPLEMENTATION='''
namespace gamma_city::traffic {
const Range* active(){
    // The title builds the cameras and traffic manager after settings load.
    // 500 is its hard cleanup boundary. Leave space for disappearing roads.
    constexpr static Range standard{150.f,375.f,150.f*150.f};
    constexpr static Range extended{175.f,425.f,175.f*175.f};
    if(loaded[0]<3000 || loaded[0]>6000 || loaded[0]%1000)return nullptr;
    return loaded[0]>=4000?&extended:&standard;
}
}
'''

def transform(unit,one):
    for entry,digest in PINS.items():
        anchor='PPC_FUNC(__imp__sub_'+entry+') {'
        a=unit.index(anchor)
        if sha256(unit[a:unit.index('\n}',a)+2].encode()).hexdigest()!=digest:
            raise ValueError('Unverified traffic logic '+entry)
    unit=one(unit,'#include "ppc_recomp_shared.h"','#include "ppc_recomp_shared.h"\n'+SIGNATURE)
    for entry in ('82327A38','8231B8A8','8231CB20'):
        anchor='PPC_FUNC(__imp__sub_'+entry+') {'
        unit=one(unit,anchor,anchor+'\n\tconst auto* pcTraffic=gamma_city::traffic::active();')
    for pc,reg,disp,field in SITES:
        body=f'// {pc} lfs {reg}, {disp}(r11)\n\t{reg} = ppc_ldf32(PPC_DISP(r11, {disp}));'
        unit=one(unit,body,body.replace('= ppc_ldf32',f'= pcTraffic ? pcTraffic->{field} : ppc_ldf32'))
    return unit

def adapt(here,root,jobs,source,put,one):
    path=jobs.get('ppc12',root/'source/xexrecomp_port/generated/game/ppc_recomp.12.cpp')
    settings=source(jobs['+settings'])
    if settings.count('inline Options loaded=original;')!=1:
        raise ValueError('Apply after city settings')
    jobs['ppc12']=put('traffic_unit_12.cpp',transform(source(path),one))
    jobs['+settings']=put('traffic_settings.cpp',settings+SIGNATURE+IMPLEMENTATION)
    print('PC traffic: 2 road zones, 2 distance checks, stock pool and 500-unit cap',flush=True)
