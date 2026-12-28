#pragma once
#include <string>
#include <string_view>

// Shared by the shader validator and the FL10 renderer. Keep register t32,
// R32_UINT typed, one element per four bytes. Vertex descriptors retain
// their original byte offsets and strides.
namespace gamma_legacy {
inline unsigned replace(std::string& value, std::string_view old, std::string_view next) {
    size_t index = 0;
    unsigned count = 0;
    while ((index = value.find(old, index)) != std::string::npos) {
        value.replace(index, old.size(), next);
        index += next.size();
        ++count;
    }
    return count;
}
inline bool sm4(std::string& source, bool narrow, unsigned samples = 1) {
    // All supported profiles use screen derivatives. SM4 has no separate
    // "fine" derivative opcode, so only the derivative granularity differs.
    replace(source, "ddx_fine(", "ddx(");
    replace(source, "ddy_fine(", "ddy(");
    // FXC requires a literal sample index under ps_4_0. Samples() caps
    // this renderer at eight. Keep the actual count and exact averaging.
    if (narrow && source.find("#define MS 1") != std::string::npos) {
        if (samples < 2 || samples > 8) return false;
        if (replace(source, "Texture2DMS<float4> img", "Texture2DMS<float4," + std::to_string(samples) + "> img") != 1)
            return false;
        std::string sum;
        for (unsigned i = 0; i < samples; ++i) {
            std::string index = std::to_string(i);
            sum += "c += img.Load(at, " + index + ");\n";
        }
        if (replace(source, "for (uint s = 0; s < uint(opts.x); s++) c += img.Load(at, s);", sum) != 1)
            return false;
    }
    if (source.find("ByteAddressBuffer g_vertices") != std::string::npos) {
        if (replace(source, "ByteAddressBuffer g_vertices", "Buffer<uint> g_vertices") != 1) return false;
        if (replace(source, "g_vertices.Load(at)", "g_vertices.Load(at >> 2)") != 1) return false;
        for (auto i : {4,8,12}) {
            auto expr = "at + " + std::to_string(i);
            if (replace(source, "g_vertices.Load(" + expr + ")", "g_vertices.Load((" + expr + ") >> 2)") != 1) return false;
        }
        if (replace(source, "f16tof32(", "GammaHalf(") != 2) return false;
        source.insert(0,R"(
float GammaHalf1(uint bits) {
    uint signBit = (bits & 0x8000u) << 16;
    uint expBits = (bits >> 10) & 31u;
    uint mant = bits & 1023u;
    if (expBits == 0u) return asfloat(signBit | asuint(float(mant) * 5.9604644775390625e-8));
    uint exp32 = expBits == 31u ? 255u : expBits + 112u;
    return asfloat(signBit | (exp32 << 23) | (mant << 13));
}
float2 GammaHalf(uint2 u) { return float2(GammaHalf1(u.x), GammaHalf1(u.y)); }
float4 GammaHalf(uint4 u) { return float4(GammaHalf(u.xy), GammaHalf(u.zw)); }
)");
    }
    if (narrow && source.find("float4 o[16] : TEXCOORD0;") != std::string::npos) {
        for (auto i : {13,14,15})
            if (source.find("o[" + std::to_string(i) + "]") != std::string::npos) return false;
        if (replace(source, "float4 o[16] : TEXCOORD0;", "float4 o[13] : TEXCOORD0;") != 1) return false;
        if (replace(source, "v.o = o;", "[unroll] for (uint j = 0; j < 13; ++j) v.o[j] = o[j];") != 1) return false;
    }
    if (narrow && source.find("float4 v[16] : TEXCOORD0;") != std::string::npos) {
        if (replace(source, "float4 v[16] : TEXCOORD0;", "float4 v[13] : TEXCOORD0;") != 1) return false;
        if (replace(source, "k < 16; k++", "k < 13; k++") != 2) return false;
    }
    return true;
}
}
