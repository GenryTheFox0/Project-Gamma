"""Honor the 10-bit scan-out ramp supplied by the existing D3D device."""
def display_ramp(s,one):
    # FILTER=1 is exclusive to BlitToSwap. Ordinary offscreen resolves keep
    # their two float4 constant buffer and do not read display values.
    s=one(s,'cbuffer R : register(b0) { float4 src_rect; float4 opts; };',r'''cbuffer R : register(b0) {
    float4 src_rect;
    float4 opts;
#if FILTER
    uint4 display_ramp[64];
#endif
};
#if FILTER
float DisplayValue(uint index, uint shift) {
    uint packed=display_ramp[index>>2][index & 3u];
    return float((packed>>shift)&1023u)*(1.0/1023.0);
}
float DisplayChannel(float input_channel,uint shift) {
    float x=saturate(input_channel)*255.0;
    uint i=uint(x);
    return lerp(DisplayValue(i,shift), DisplayValue(min(255u,i+1u),shift), frac(x));
}
#endif''')
    s=one(s,'    float4 c = img.SampleLevel(ls, i.uv / size, 0);',r'''    float4 c = img.SampleLevel(ls, i.uv / size, 0);
    if (opts.x>1.0) {
        c.rgb=float3(DisplayChannel(c.r,0),DisplayChannel(c.g,10),DisplayChannel(c.b,20));
    }''')
    s=one(s,'    void Present(const uint32_t front[6]) override;',r'''    void Present(const uint32_t front[6]) override;
    // The threaded backend replays SetGamma on the render thread, including
    // after a renderer restart. Pack all three channels into a single dword.
    struct DisplayConstants {
        float rect[4];
        float options[4];
        uint32_t ramp[256];
    } display_{};
    static_assert(sizeof(DisplayConstants)==1056);
    void SetGamma(const uint16_t* values) override {
        for (unsigned i=0;i<256;++i) {
            const auto code=[&](unsigned channel){
                return (uint32_t(values[channel*256+i])*1023u+32767u)/65535u;
            };
            display_.ramp[i]=code(0)|(code(1)<<10)|(code(2)<<20);
        }
        display_.options[0]=std::getenv("GAMMA_QA_FLAT_RAMP")?1.0f:2.0f;
        LOGR("G3 display ramp: %s 10-bit output (%u %u %u %u)",
             display_.options[0]==2?"enabled":"off",display_.ramp[0]&1023,
             display_.ramp[64]&1023,display_.ramp[128]&1023,display_.ramp[255]&1023);
    }''')
    return one(s,'''    float cb[8] = {0, 0, float(w), float(h), 1, 0, 0, 0};
    D3D12_GPU_VIRTUAL_ADDRESS addr = UploadConstants(cb, sizeof(cb));''',r'''    display_.rect[2]=float(w);
    display_.rect[3]=float(h);
    D3D12_GPU_VIRTUAL_ADDRESS addr = UploadConstants(&display_,sizeof(display_));''')
