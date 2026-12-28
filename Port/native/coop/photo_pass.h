#pragma once
#include "coop/photo.h"

// Display and final-sized capture must crop and grade the same source.
// The caller binds the sampled image and applies its component swizzle
// and the console display curve before applying EotGrade.
namespace photo {
inline void SetView(float* rect,uint32_t* flags,float* colour,float* ints,
                    float outputWidth,float outputHeight) {
    if (Active()) {
        const auto p=Get();
        const float inputW=rect[2], inputH=rect[3];
        rect[2]=inputW/p.zoom; rect[3]=inputH/p.zoom;
        rect[0]=(inputW-rect[2])*.5f*(1.f+p.panX);
        rect[1]=(inputH-rect[3])*.5f*(1.f+p.panY);
        flags[2]=1;
        colour[0]=p.ev; colour[1]=p.contrast; colour[2]=p.saturation;
        colour[3]=p.warmth; ints[3]=p.vignette;
    }
    flags[1]=outputWidth > rect[2]*1.01f || outputHeight > rect[3]*1.01f;
}

inline constexpr char kDisplayHlsl[]=R"(
#if FILTER
// Four weights per axis. The middle two taps share a bilinear sample.
float4 EotCubic(float2 texel, float2 size) {
    float2 center = floor(texel - .5) + .5;
    float2 f = texel - center;
    float2 a = -.5*f*(1-f)*(1-f);
    float2 d = -.5*f*f*(1-f);
    float2 c = f*(.5 + f*(2 - 1.5*f));
    float2 bc = 1 - a - d;
    float2 pos[3] = {center - 1, center + c/bc, center + 2};
    float2 weight[3] = {a,bc,d};
    float4 sum = 0;
    [unroll] for (int y=0;y<3;++y)
      [unroll] for (int x=0;x<3;++x) {
        float2 at = clamp(float2(pos[x].x,pos[y].y),.5,size-.5);
        sum += img.SampleLevel(ls, at / size, 0) * (weight[x].x * weight[y].y);
      }
    return saturate(sum);
}
float4 EotGrade(float4 displayed, float2 texel, float4 rect, float4 colour, float vig) {
    float3 rgb = displayed.rgb * exp2(.5*colour.x);
    rgb = (rgb-.5)*colour.y+.5;
    rgb = lerp(dot(rgb,float3(.2126,.7152,.0722)).xxx,rgb,colour.z);
    rgb *= 1 + colour.w * float3(.17,.015,-.17);
    float2 uv = (texel-rect.xy)/rect.zw * 2 - 1;
    rgb *= 1 - vig*smoothstep(.15,1.8,dot(uv,uv))*.85;
    return float4(saturate(rgb),displayed.a);
}
#endif
)";
} // namespace photo
