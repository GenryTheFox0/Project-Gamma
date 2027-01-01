def track_color(text,one):
    """Record which resolves hold the scene colour, and when."""
    text=one(text,'struct Resolved {','''struct Resolved {
    bool gamma_color = false;
    uint64_t gamma_frame = 0;''')
    text=one(text,'        dst.copied = -1;','''        dst.copied = -1;
        dst.gamma_color=!src->depth && r.dst_format==6 && r.dst_faces==1;
        dst.gamma_frame=presents_;''')
    return text

def filters(d12,one):
    d12=track_color(d12,one)
    d12=one(d12,'    uint32_t aniso = (min & 1) && mipped ? level : 0;', '''    const uint32_t fmt=uint32_t(t.format);
    const bool planar=t.dimension==xenos::Dimension::D2 && t.depth==1;
    const bool material = planar && mipped && (min&1) && (mag&1) && t.mip_max>=3 &&
                          t.width>=128 && t.height>=128 && fmt>=18 && fmt<=20;
    // Keep an atlas, HUD, depth, shadow and un-mipped image out of the LOD bias.
    if(material) {
        mip=1;
        static const bool noted=[](){LOGR("G3 native material filter: DXT mips, bias -0.375");return true;}();
    }
    // Require a matching live colour resolve; width alone also hits source art.
    if (planar && !mipped && fmt==6 && (t.width==320 || t.width==160 || t.width==80)){
        auto hit=resolved_.find(ResolvedKey(t.base,0));
        if(hit!=resolved_.end()){
            auto& src=hit->second;
            auto visible=app::Widescreen()?t.width*9/16:t.width*3/4;
            if(src.gamma_color && presents_-src.gamma_frame<=1 && src.width==t.width &&
               t.height>=visible && t.height<visible+8 && src.height>=visible && src.height<visible+8) {
                min=mag=1;
                static const bool noted=[](){LOGR("G3 native FX: linear glow reconstruction on active colour resolves");return true;}();
            }
        }
    }
    uint32_t aniso = (min & 1) && mipped ? level : 0;''')
    d12=one(d12, '    d.MipLODBias = t.lod_bias / 32.0f;', '    d.MipLODBias = t.lod_bias / 32.0f - (material ? 0.375f : 0.0f);')
    return d12
