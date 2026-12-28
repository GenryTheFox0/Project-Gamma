"""Instrument only isolated D3D11 test executables. No change to release."""
import re
def adapt(here,jobs,source,put,one):
    d=source(jobs['gpu/d3d11'])
    stages=['Draw','FindVariant','EnsureVariant','BindTextures','UploadTexture','BindTargets','Reserve','BindConstants','WaitFrame','RunPass','WaitForEventQuery','UploadStreams','RenderUi','ShowFrame','HashAhead','Unmap','VertexShader','PixelShader','UploadIndices','UploadDirectIndices','ResizeSwap','CopyResolve','Resolve']
    code='''
#include <cstdio>
namespace framecheck {
using Clock=std::chrono::steady_clock;
struct Probe {
    Clock::time_point begin=Clock::now(),last=begin;
    double sum[32]{},worst[32]{};
    unsigned hits[32]{};
    FILE* out=std::fopen("cost.csv","w");
    Probe(){if(out)std::fputs("frame,time,ms,STAGE_NAMES,present\\n",out);}
    void add(unsigned id,double v){
        sum[id]+=v;++hits[id];
        if(v>worst[id])worst[id]=v;
    }
    void frame(unsigned long long i) {
        auto n=Clock::now();
        if(out) {
            std::fprintf(out,"%llu,%.6f,%.3f",i,std::chrono::duration<double>(n-begin).count(),std::chrono::duration<double,std::milli>(n-last).count());
            for(unsigned k=0;k<STAGE_COUNT;k++){
                std::fprintf(out,",%.4f,%.4f,%u",sum[k],worst[k],hits[k]);sum[k]=worst[k]=0.;hits[k]=0;
            }
            std::fprintf(out,",%.4f\\n",sum[31]);sum[31]=0;
            if(i%60==0)std::fflush(out);
        }
        last=n;
    }
};
static thread_local Probe *current=nullptr;
struct Slice{
    Clock::time_point at;unsigned id;
    explicit Slice(unsigned i):at(Clock::now()),id(i){}
    ~Slice(){if(current)current->add(id,std::chrono::duration<double,std::milli>(Clock::now()-at).count());}
};
}
'''.replace('STAGE_NAMES',','.join(f'{st},{st}_max,{st}_n' for st in stages)).replace('STAGE_COUNT',str(len(stages)))
    d=one(d,'namespace gamma_output {',code+'\nnamespace gamma_output {')
    for n,stage in enumerate(stages):
        at=d.find('D3D11Backend::'+stage+'(')
        if at<0:continue
        pos=d.index('{',at)+1
        d=d[:pos]+f'\n    framecheck::Slice scopeFor{stage}({n});'+d[pos:]
    d=one(d,'    HRESULT hr = swap_->Present(vsync ? 1 : 0, !vsync && tearing_ ? DXGI_PRESENT_ALLOW_TEARING : 0);','''    HRESULT hr;
    {framecheck::Slice slice(31);
    hr = swap_->Present(vsync ? 1 : 0, !vsync && tearing_ ? DXGI_PRESENT_ALLOW_TEARING : 0);}''')
    d=one(d,'    if (diag::Perf()) LogPerf();','''    LogPerf();
    static framecheck::Probe costs;
    framecheck::current=&costs;
    costs.frame(presents_);''')
    d=one(d,'    ShowFrame(t);\n    if','    ShowFrame(t);\n'+source(here/'frame_timing.inc')+'\n    if')
    jobs['gpu/d3d11']=put('framecheck_tx.cpp',d)
    if 'gpu/vulkan' in jobs:
        vk=source(jobs['gpu/vulkan'])
        vk=one(vk,'    latency::Submitted(latency_fence_, value_);',source(here/'frame_timing.inc')+'\n    latency::Submitted(latency_fence_, value_);')
        vk=one(vk,'    if (diag::Perf()) LogPerf();','    LogPerf();')
        from next import vk_frame_test
        vk=vk_frame_test.annotate(vk,one)
        jobs['gpu/vulkan']=put('framecheck_vk.cpp',vk)

