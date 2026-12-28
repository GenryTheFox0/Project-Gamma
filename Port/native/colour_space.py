"""Carry Xenos texture colour-space flags into the D3D12 fetch, after filtering."""
def colour_space(d12,shader,one):
    # The factory light maps are half floats in the title's EXPAND format.
    # Treat ordinary fixed-point R16 textures separately as the SDK does.
    d12=one(d12,'DXGI_FORMAT HostTextureFormat(const xenos::TextureFetch& t) {', '''DXGI_FORMAT HostTextureFormat(const xenos::TextureFetch& t) {
    if(t.format==xenos::TexFormat::k_16_16_16_16_EXPAND) {
        static const bool linear=!std::getenv("GAMMA_QA_FIXED_EXPAND");
        if(linear){
            static const bool once=[](){LOGR("G3 Xenos EXPAND: half-float light maps"); return true;}();
            return DXGI_FORMAT_R16G16B16A16_FLOAT;
        }
    }''')
    # The descriptor heap has 2048 entries. Keep the low 16 bits as the real
    # sampler index. Bits 16..19 flag the post-swizzle R/G/B/A components that
    # need the console piecewise transfer function. No extra CBV is needed.
    d12=one(d12,'    c.point_ps = L().draw_resolves[1].point;',r'''    c.point_ps = L().draw_resolves[1].point;
    static_assert(kSamplerHeapSlots < 65536);
    static const bool gamma_decode = !std::getenv("GAMMA_QA_RAW_COLOUR");
    if (gamma_decode) {
        auto apply_mode = [&](const ShaderInfo& info, uint32_t* samplers) {
            for (size_t t=0;t<std::min<size_t>(info.textures.size(),32);++t) {
                const uint8_t* desc=s.fetch + info.textures[t].fetch*24;
                const uint32_t signs=(Be32(desc)>>2)&255u;
                if ((signs & (signs>>1) & 0x55u)==0) continue;
                const uint32_t components=Be32(desc+12)>>1;
                uint32_t mask=0;
                for(uint32_t c=0;c<4;++c) {
                    const uint32_t from=(components>>(3*c))&7u;
                    if(from<4 && ((signs>>(2*from))&3u)==3u) mask|=1u<<c;
                }
                samplers[t] |= mask<<16;
                if (mask) {
                    static const bool noted=[](){LOGR("G3 Xenos colour: piecewise gamma decode after texture filtering");return true;}();
                }
            }
        };
        apply_mode(vs->info,c.vs_samplers);
        apply_mode(ps_info,c.ps_samplers);
    }''')
    shader=one(shader,'    return F("g_samplers[g_%s_samplers[%u].%c]", Pixel() ? "ps" : "vs", (t & 31) / 4, "xyzw"[t % 4]);',
        '''    return F("g_samplers[g_%s_samplers[%u].%c & 65535u]", Pixel() ? "ps" : "vs", (t & 31) / 4, "xyzw"[t % 4]);''')
    shader=one(shader,'        Line("float4 ft = " + fetch + ";");',r'''        Line("float4 ft = " + fetch + ";");
        if (opt_.sampler_heap && op==kTextureFetch && t<32) {
            Line(F("uint pwl = g_%s_samplers[%u].%c >> 16;", Pixel()?"ps":"vs",t/4,"xyzw"[t%4]));
            Line("[branch] if (pwl != 0u) {");
            Line("    float4 u = saturate(ft) * 255.0;");
            Line("    float4 a = step(64.0, u), b = step(96.0, u), c = step(192.0, u);");
            Line("    float4 slope = 1.0 + a + 2.0*b + 4.0*c;");
            Line("    float4 x = u * slope - (64.0*a + 192.0*b + 768.0*c);");
            Line("    float4 linearColor = (x + trunc(x*slope*(1.0/1024.0))) * (1.0/1023.0);");
            Line("    ft = select((uint4(1,2,4,8) & pwl) != 0u,linearColor,ft);");
            Line("}");
        }''')
    return d12,shader
