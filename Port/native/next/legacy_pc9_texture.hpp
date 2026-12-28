#pragma once
#include "legacy_pc9.hpp"
#include "gpu/xenos_format.h"

namespace gamma_pc9 {
// Bounded input for the material renderer. A single level may contain
// all six cube faces. The owner retains this object during a draw.
struct Texture {
    ComPtr<IDirect3DBaseTexture9> resource;
    Sample sample;
    HRESULT upload(IDirect3DDevice9* dev, std::span<const uint8_t> memory, const xenos::TextureFetch& desc);
};
}
