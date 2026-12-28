"""Small diagnostic capture for intermittent material errors. Not built into release binaries."""
def trace(d12,one):
    d12=one(d12,'    cap_shaders_.clear();','    // Reuse unique shader dumps across samples.')
    d12=one(d12,'    std::filesystem::path dir = cap_dir_ / "shaders";','    std::filesystem::path dir = cap_dir_.parent_path() / "shaders";')
    d12=one(d12,'    if (cap_) {\n        uint32_t rt = bound.rt ? bound.rt->surface.base : 0;', '''    if (cap_) {
        if (bound.w<640 || !bound.rt || bound.rt->surface.base!=1024) return;
        const auto blend=s.Reg(kRbBlendControl0);
        const auto alpha=s.Reg(kRbColorControl);
        const bool inspect = (a.prim!=4 || count<=192 || blend!=0x00010001 || (alpha&8));
        std::fprintf(cap_, "G3 drawhash %016llx %016llx  flags %x %x\\n",
            s.vs->hash,s.ps?s.ps->hash:0ull,blend,alpha);
        uint32_t rt = bound.rt ? bound.rt->surface.base : 0;''')
    d12=one(d12,'        CapState(s);\n        CapShader(s.vs, vs_opt, k.vs);','''        CapShader(s.vs, vs_opt, k.vs);''')
    d12=one(d12,'        CapConstants("vs", s.consts, vs->info);','''        if (!inspect)return;
        CapState(s);
        if(count<=60 || a.prim!=4) CapConstants("vs",s.consts,vs->info);''')
    d12=one(d12,'        CapConstants("ps", s.consts + kConstBytes, ps_info);','''        if(count<=60 || a.prim!=4) CapConstants("ps", s.consts+kConstBytes, ps_info);''')
    d12=one(d12,'    constexpr uint32_t kShownBytes = 16;', '    constexpr uint32_t kShownBytes = 32;')
    d12=one(d12,'    if (rt == cap_rt_) return false;', '    if (rt == cap_rt_) return false;')
    d12=one(d12,'    if (!cap_shaders_.insert(key).second) return;', '    if (!cap_shaders_.insert(key).second) return;')
    d12=one(d12,'void D3D12Backend::CapRaw(Resolved& r, const std::string& name) {','void D3D12Backend::CapRaw(Resolved& r, const std::string& name) {\n    return;')
    d12=one(d12,'    constexpr DXGI_FORMAT kBgra = DXGI_FORMAT_B8G8R8A8_UNORM;', '    if (!std::getenv("GAMMA_QA_PASSES"))return;\n    constexpr DXGI_FORMAT kBgra = DXGI_FORMAT_B8G8R8A8_UNORM;')
    d12=one(d12,'                WriteBmp(cap_dir_ / "present.bmp",w,h,pixels);', '''                uint32_t pink=0;
                for(size_t j=0;j<pixels.size();j+=4){
                    unsigned b=pixels[j],g=pixels[j+1],r=pixels[j+2];
                    if(r>65 && b>54 && r*10>g*13+160 && b*100>g*117+1300)++pink;
                }
                static unsigned captured=0;
                if(pink>20 || !(captured%12) || std::getenv("GAMMA_QA_TRACE_ALL"))
                    WriteBmp(cap_dir_ / "present.bmp",w,h,pixels);
                ++captured;
                LOGR("G3 magenta frame %ls area=%u",cap_dir_.filename().c_str(),pink);''')
    return d12
