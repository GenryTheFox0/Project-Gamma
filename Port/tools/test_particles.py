"""Compile and exercise the exact particle guard emitted by all three PC renderers."""
from pathlib import Path
import tempfile, os, sys, subprocess
source_dir=Path(__file__).resolve().parents[1]/'native'
sys.path.insert(0,str(source_dir))
from gamma_fx import alias_fx

def one(code,old,new):
    assert code.count(old)==1,old
    return code.replace(old,new)

color='Target* D3D12Backend::ColorTarget(const State& s, uint32_t i, uint32_t height) {'
depth='Target* D3D12Backend::DepthTarget(const State& s, uint32_t height) {'
sample='    k.samples = HostSamples(SurfaceSamples(s));'
scale='    b.scale = b.rt ? b.rt->scale : ds->scale;'
emitted=alias_fx('\n'.join((color,depth,sample,scale)),one)
guard=emitted[:emitted.index(color)]
for file,count in [('gamma_fx.py',2),('next/dx11pc.py',2),('next/vkpc.py',2),('next/skyline.py',1)]:
    src=(source_dir/file).read_text(encoding='utf-8-sig')
    if src.count('GammaParticlePitch(s),GammaParticleHeight(s)')!=count:
        raise RuntimeError(f'{file}: check all color/depth bindings')

test=r"""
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
""" + guard + r"""
int main(int argc,char**){
    State classic;
    State wide={640,640,360,4,0x400,0,640,360};
    if(argc>1){
        assert(!GammaParticlePass(classic));
        assert(!GammaParticlePass(wide));
        return 0;
    }
    assert(GammaParticlePass(classic));
    assert(GammaParticlePitch(classic)==1040 && GammaParticleHeight(classic)==768);
    assert(GammaParticlePass(wide));
    assert(GammaParticlePitch(wide)==1280 && GammaParticleHeight(wide)==720);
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
with tempfile.TemporaryDirectory(prefix="gamma-fx-") as directory:
    work=Path(directory)
    unit=work/'particles.cpp'
    binary=work/'particles.exe'
    unit.write_text(test,encoding='utf-8')
    subprocess.run(['clang++','-std=c++20','-D_CRT_SECURE_NO_WARNINGS','-UNDEBUG',unit,'-o',binary],check=True)
    env=os.environ.copy()
    env.pop('GAMMA_COMPARE_SPLIT_FX',None)
    subprocess.run([binary],check=True,env=env)
    env['GAMMA_COMPARE_SPLIT_FX']='1'
    subprocess.run([binary,'disabled'],check=True,env=env)
print('Passed 4:3 and 16:9 particles, unrelated surfaces and comparison switch.')
