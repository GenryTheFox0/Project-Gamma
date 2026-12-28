#pragma once
#include "legacy_pc9_fetch.hpp"
#include "gpu/shader_object.h"
#include <d3d9.h>
#include <wrl/client.h>
#include <span>
#include <vector>

// The device owner provides actual title programs and already uploaded
// texture resources. This class owns geometry and SM3 binding, not a swap
// chain, texture cache, resolve history, overlay UI or game-wide renderer.
namespace gamma_pc9 {
using Microsoft::WRL::ComPtr;
struct Program {
    uint64_t hash;
    gpu::ShaderOptions options;
    bool pixel;
    bool vertexBank;
    unsigned fetches;
    std::vector<uint8_t> slots;  // title float4 registers in SM3 order
    std::vector<D3DRESOURCETYPE> textures;
    ComPtr<IDirect3DVertexShader9> vs;
    ComPtr<IDirect3DPixelShader9> ps;
    ComPtr<IDirect3DVertexDeclaration9> decl;
    HRESULT create(IDirect3DDevice9* dev, std::span<const DWORD> words);
};
struct Sample {
    IDirect3DBaseTexture9* view=nullptr;
    unsigned width=0, height=0;
    unsigned swizzle=0x688;
    D3DTEXTUREFILTERTYPE mag=D3DTEXF_LINEAR, min=D3DTEXF_LINEAR, mip=D3DTEXF_NONE;
    D3DTEXTUREADDRESS u=D3DTADDRESS_WRAP, v=D3DTADDRESS_WRAP, w=D3DTADDRESS_WRAP;
    unsigned gammaMask=0;
};
struct PreparedDraw {
    D3DPRIMITIVETYPE topology{};
    UINT primitives=0;
    UINT stride=0;
    std::vector<float> bytes;
    std::vector<uint32_t> indices;
    bool prepare(const gpu::DrawArgs&,unsigned fetches);
};
class Material {
    ComPtr<IDirect3DDevice9> dev_;
    ComPtr<IDirect3DTexture9> bank_;
    PreparedDraw draw_;
    HRESULT uploadBank(const uint8_t* be);
public:
    explicit Material(IDirect3DDevice9* dev): dev_(dev) {}
    HRESULT draw(const gpu::State&,const gpu::DrawArgs&,const gpu::DrawConstants&,
                 const Program& vs,const Program& ps,std::span<const Sample> samples);
};
}
