"""Compile and exercise the exact particle guard emitted by all three PC renderers."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'native'))
from gamma_fx import COLOR,DEPTH,alias_fx,bind_particles
from source_edit import one
from test_bench import NATIVE,compiler,scratch

def emitted(backend,surface):
    """Return a small renderer after the particle edit, with its surface type and class name."""
    text=f'''{COLOR.format(backend)}
    return nullptr;
}}
{DEPTH.format(backend)}
    return nullptr;
}}
Bound {backend}::Bind(const State& s) {{
    Bound b,k;
    b.rt=ColorTarget(s,0,0);
    Target* ds=DepthTarget(s,0);
    k.samples = HostSamples(SurfaceSamples(s));
    b.scale = b.rt ? b.rt->scale : ds->scale;
    b.samples=k.samples;
    return b;
}}
'''
    if backend=='D3D12Backend':return alias_fx(text,one)
    return bind_particles(text,backend,surface,one)

skyline=(NATIVE/'next/skyline.py').read_text(encoding='utf-8-sig')
if skyline.count('GammaParticlePitch(s),GammaParticleHeight(s)')!=1:
    raise RuntimeError('next/skyline.py: check the color binding')

head,body=r"""
#include <cassert>
#include <cstdint>
#include <cstdlib>
#define LOGR(...) ((void)0)
enum Register {kPaScWindowScissorBr,kRbDepthInfo};
struct State {
    uint32_t pitch=520, width=512, height=384, samples=4, color=0x400, depth=0;
    uint32_t tiled_width=512, tiled_height=384;
    uint32_t Reg(Register r) const {return r==kRbDepthInfo?depth:(height<<16)|width;}
};
uint32_t Bits(uint32_t x,int off,int n){return (x>>off)&((1u<<n)-1);}
uint32_t SurfacePitch(const State& s){return s.pitch;}
uint32_t SurfaceSamples(const State& s){return s.samples;}
uint32_t ColorInfo(const State& s,unsigned){return s.color;}
uint32_t HostSamples(uint32_t samples){return samples;}
struct Target {float scale=1.0f; uint32_t base=0,pitch=0,height=0; bool depth=false;};
struct Bound {Target* rt=nullptr; float scale=0; uint32_t samples=0;};
struct SURFACE {uint32_t base,format,samples,pitch;};
struct BACKEND {
    Target targets[2];
    Target* EnsureTarget(SURFACE e,bool depth,uint32_t width,uint32_t height){
        assert(e.samples==1 && e.pitch==width);
        targets[depth]={1.0f,e.base,width,height,depth};
        return &targets[depth];
    }
    Target* ColorTarget(const State&,uint32_t,uint32_t);
    Target* DepthTarget(const State&,uint32_t);
    Bound Bind(const State&);
};
""",r"""
int main(int argc,char**){
    State classic;
    State wide={640,640,360,4,0x400,0,640,360};
    BACKEND backend;
    if(argc>1){
        assert(!backend.ColorTarget(classic,0,0) && !backend.DepthTarget(classic,0));
        assert(!GammaParticlePass(classic));
        assert(!GammaParticlePass(wide));
        return 0;
    }
    assert(GammaParticlePass(classic));
    assert(GammaParticlePitch(classic)==1040 && GammaParticleHeight(classic)==768);
    assert(GammaParticlePass(wide));
    assert(GammaParticlePitch(wide)==1280 && GammaParticleHeight(wide)==720);
    assert(!backend.ColorTarget(classic,1,0));
    auto bound=backend.Bind(wide);
    assert(bound.rt==&backend.targets[0] && bound.scale==2.0f);
    assert(bound.samples==BOUND_SAMPLES);
    const auto& color=backend.targets[0];
    const auto& depth=backend.targets[1];
    assert(color.base==1024 && color.pitch==1280 && color.height==720 && !color.depth);
    assert(depth.base==0 && depth.pitch==1280 && depth.height==720 && depth.depth);
    auto s=classic;
    s.samples=1; assert(!GammaParticlePass(s));
    s=classic; s.samples=2; assert(!GammaParticlePass(s));
    s=classic; s.pitch=512; assert(!GammaParticlePass(s));
    s=classic; s.pitch=560; assert(!GammaParticlePass(s));
    s=classic; s.width=511; assert(!GammaParticlePass(s));
    s=classic; s.height=360; assert(!GammaParticlePass(s));
    s=classic; s.color=0; assert(!GammaParticlePass(s));
    s=classic; s.depth=1; assert(!GammaParticlePass(s));
    s=classic; s.tiled_width=521; assert(!GammaParticlePass(s));
    s=classic; s.tiled_height=385; assert(!GammaParticlePass(s));
    s=wide; s.height=384; assert(!GammaParticlePass(s));
}
"""
with scratch('gamma-fx-') as work:
    for backend,surface,samples in [('D3D12Backend','Surface',1),('D3D11Backend','Edram',4),('VulkanBackend','Edram',4)]:
        unit=work.put(backend+'.cpp',head+emitted(backend,surface)+body)
        binary=work.build(backend,[compiler(),'-std=c++20','-D_CRT_SECURE_NO_WARNINGS',
                                   f'-DBACKEND={backend}',f'-DSURFACE={surface}',f'-DBOUND_SAMPLES={samples}'],unit)
        work.run([binary])
        work.run([binary,'disabled'],env={'GAMMA_COMPARE_SPLIT_FX':'1'})
print('Passed 4:3 and 16:9 particles, unrelated surfaces and comparison switch on all three renderers.')
