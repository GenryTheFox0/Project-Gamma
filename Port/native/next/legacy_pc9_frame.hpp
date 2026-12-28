#pragma once
#include "legacy_pc9.hpp"
#include <unordered_map>

namespace gamma_pc9 {
// RGBA8 target owner for a hardware D3D9 pass. Operations involving
// StretchRect are called outside BeginScene/EndScene. Incompatible
// formats and depth resolve requests are rejected explicitly.
class Frame {
    using Surface=ComPtr<IDirect3DSurface9>;
    struct Image {
        unsigned width=0,height=0;
        ComPtr<IDirect3DTexture9> tex;
        Surface surface;
    };
    ComPtr<IDirect3DDevice9> dev_;
    Surface color_,depth_;
    ComPtr<IDirect3DQuery9> event_,occlusion_;
    bool running_=false, issued_=false;
    std::unordered_map<unsigned,Image> resolved_;
    HRESULT target(unsigned key,unsigned w,unsigned h,Image*& image);
public:
    explicit Frame(IDirect3DDevice9* dev):dev_(dev){}
    HRESULT init(unsigned w,unsigned h);
    HRESULT bind();
    HRESULT clear(unsigned flags,const float color[4],float z,unsigned stencil,const gpu::Rect* area);
    HRESULT resolve(const gpu::ResolveArgs& r);
    HRESULT copy(unsigned from,unsigned to,const gpu::Rect& src,const gpu::Rect& dst);
    HRESULT present(unsigned key);
    HRESULT query(bool start);
    HRESULT samples(unsigned& count);
    HRESULT flush();
    IDirect3DSurface9* color(){return color_.Get();}
    IDirect3DTexture9* image(unsigned key)const;
};
}
