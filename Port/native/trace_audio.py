from pathlib import Path
import re
def trace_unit(block):
    header = r"""
extern "C" void GammaTraceQ15(unsigned,const int*,unsigned);
static inline PPCVec GammaQ15(PPCVec b, unsigned pc) {
    auto u=(PPCs32x4)b;
    if(__builtin_expect(u[0]>32767 || u[0]<-32768 || u[1]>32767 || u[1]<-32768 ||
                        u[2]>32767 || u[2]<-32768 || u[3]>32767 || u[3]<-32768,0))
        GammaTraceQ15(pc,reinterpret_cast<const int*>(&b),1);
    return ppc_vcfsx(b,15u);
}
"""
    block=block.replace('#include "ppc_recomp_shared.h"','#include "ppc_recomp_shared.h"\n'+header)
    lines=block.splitlines()
    for i,line in enumerate(lines):
        if 'ppc_vcfsx(' in line and ', 15u)' in line:
            ip=lines[i-1].strip().split()[1]
            lines[i]=line.replace('ppc_vcfsx(', 'GammaQ15(').replace(', 15u)',', 0x'+ip+'u)')
        if 'ppc_vupkhsb(' in line or 'ppc_vupklsb(' in line:
            ip=lines[i-1].strip().split()[1]
            lines[i]=line+' {static bool hit=false; if(!hit){hit=true;GammaTraceQ15(0x'+ip+'u,nullptr,2);}}'
    return '\n'.join(lines)
