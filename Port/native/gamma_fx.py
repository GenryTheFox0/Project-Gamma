def alias_fx(d12, one):
    # The 640x360 4-sample pass and 1280x720 single-sample pass share
    # identical EDRAM addresses and sample footprints. They are the same
    # surface. EoR brackets this pass by the shader fixed in shader_fix.inc.
    d12=one(d12,'Target* D3D12Backend::ColorTarget(const State& s, uint32_t i, uint32_t height) {','''static bool GammaParticlePass(const State& s) {
    if (SurfacePitch(s)!=640 || SurfaceSamples(s)!=4 || ColorInfo(s,0)!=0x400 ||
        s.Reg(kRbDepthInfo)!=0 || s.tiled_width>640 || s.tiled_height>360 ||
        Bits(s.Reg(kPaScWindowScissorBr),16,15)!=360) return false;
    static const bool active=[](){
        if(std::getenv("GAMMA_COMPARE_SPLIT_FX"))return false;
        LOGR("G3 native FX: bind the 640x360 particle pass to the full scene and depth");
        return true;
    }();
    return active;
}
Target* D3D12Backend::ColorTarget(const State& s, uint32_t i, uint32_t height) {
    if (i==0 && GammaParticlePass(s))
        return EnsureTarget(Surface{1024,0,1,1280},false,1280,720);''')
    d12=one(d12,'Target* D3D12Backend::DepthTarget(const State& s, uint32_t height) {','''Target* D3D12Backend::DepthTarget(const State& s, uint32_t height) {
    if(GammaParticlePass(s))
        return EnsureTarget(Surface{0,0,1,1280},true,1280,720);''')
    d12=one(d12,'    k.samples = HostSamples(SurfaceSamples(s));','''    const bool native_fx=GammaParticlePass(s);
    k.samples = HostSamples(native_fx ? 1u : SurfaceSamples(s));''')
    d12=one(d12,'    b.scale = b.rt ? b.rt->scale : ds->scale;','''    b.scale = b.rt ? b.rt->scale : ds->scale;
    // Keep game units for clip space and VPOS; increase the actual viewport.
    if(native_fx)b.scale*=2.0f;''')
    return d12
