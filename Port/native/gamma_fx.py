GUARD = '''static bool GammaParticlePass(const State& s) {
    // R15_Perry's 800x600 report exposed a second EDRAM layout. Each
    // 4-sample texel occupies 2x2 single-sample pixels. Pitch includes padding.
    const uint32_t pitch=SurfacePitch(s);
    const auto br=s.Reg(kPaScWindowScissorBr);
    const uint32_t h=Bits(br,16,15);
    const bool wide=pitch==640 && h==360;
    const bool classic=pitch==520 && h==384 && Bits(br,0,15)==512;
    if((!wide && !classic) || SurfaceSamples(s)!=4 || ColorInfo(s,0)!=0x400 ||
       s.Reg(kRbDepthInfo)!=0 || s.tiled_width>pitch || s.tiled_height>h)return false;
    static const bool enabled=std::getenv("GAMMA_COMPARE_SPLIT_FX")==nullptr;
    if(!enabled)return false;
    if(classic){
        static const bool active=[](){
            LOGR("GAMMA FX: 512x384 4x (pitch 520) -> 1024x768 scene and depth (pitch 1040)");
            return true;
        }();
        return active;
    }
    static const bool active=[](){
        LOGR("G3 native FX: bind the 640x360 particle pass to the full scene and depth");
        return true;
    }();
    return active;
}
static uint32_t GammaParticlePitch(const State& s){return SurfacePitch(s)*2u;}
static uint32_t GammaParticleHeight(const State& s){return Bits(s.Reg(kPaScWindowScissorBr),16,15)*2u;}
'''
COLOR = 'Target* {}::ColorTarget(const State& s, uint32_t i, uint32_t height) {{'
DEPTH = 'Target* {}::DepthTarget(const State& s, uint32_t height) {{'


def bind_particles(text, backend, surface, one):
    """Draw the half-size particle pass into the full-size scene and depth surfaces."""
    color, depth = COLOR.format(backend), DEPTH.format(backend)
    size = 'GammaParticlePitch(s),GammaParticleHeight(s)'
    text = one(text, color, GUARD + color + f'''
    if (i==0 && GammaParticlePass(s))
        return EnsureTarget({surface}{{1024,0,1,GammaParticlePitch(s)}},false,{size});''')
    text = one(text, depth, depth + f'''
    if(GammaParticlePass(s))
        return EnsureTarget({surface}{{0,0,1,GammaParticlePitch(s)}},true,{size});''')
    scale = '    b.scale = b.rt ? b.rt->scale : ds->scale;'
    return one(text, scale, scale + '''
    // Keep game units for clip space and VPOS; increase the actual viewport.
    if(GammaParticlePass(s))b.scale*=2.0f;''')


def alias_fx(d12, one):
    # The half-size 4-sample pass and full-size single-sample pass share
    # identical EDRAM addresses and sample footprints. They are the same
    # surface. EoR brackets this pass by the shader fixed in shader_fix.inc.
    d12 = bind_particles(d12, 'D3D12Backend', 'Surface', one)
    d12=one(d12,'    k.samples = HostSamples(SurfaceSamples(s));','''    const bool native_fx=GammaParticlePass(s);
    k.samples = HostSamples(native_fx ? 1u : SurfaceSamples(s));''')
    return one(d12,'    if(GammaParticlePass(s))b.scale*=2.0f;','    if(native_fx)b.scale*=2.0f;')
