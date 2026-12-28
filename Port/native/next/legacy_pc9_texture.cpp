#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include "legacy_pc9_texture.hpp"

namespace gamma_pc9 {
HRESULT Texture::upload(IDirect3DDevice9* dev, std::span<const uint8_t> memory, const xenos::TextureFetch& t) {
    if(!dev||resource||!t.width||!t.height||t.width>8192||t.height>8192||t.pitch>16384||
       t.mip_min||t.mip_max||t.exp_adjust||memory.empty())return D3DERR_INVALIDCALL;
    if(t.dimension!=xenos::Dimension::Cube&&t.dimension!=xenos::Dimension::D2)return D3DERR_NOTAVAILABLE;
    const bool cubemap=t.dimension==xenos::Dimension::Cube;
    if(cubemap&&t.width!=t.height)return D3DERR_INVALIDCALL;
    const unsigned faces=cubemap?6:1;
    unsigned gamma=0;
    for(unsigned j=0;j<4;++j){
        if(t.sign[j]!=xenos::Sign::Unsigned&&t.sign[j]!=xenos::Sign::Gamma)return D3DERR_NOTAVAILABLE;
        if(t.swizzle[j]>5)return D3DERR_NOTAVAILABLE;
        if(t.swizzle[j]<4 && t.sign[t.swizzle[j]]==xenos::Sign::Gamma)gamma|=1u<<j;
    }
    const auto& info=xenos::Info(t.format);
    D3DFORMAT format=D3DFMT_UNKNOWN;
    switch(info.host) {
        case DXGI_FORMAT_BC1_UNORM:format=D3DFMT_DXT1;break;
        case DXGI_FORMAT_BC2_UNORM:format=D3DFMT_DXT3;break;
        case DXGI_FORMAT_BC3_UNORM:format=D3DFMT_DXT5;break;
        case DXGI_FORMAT_R8_UNORM:case DXGI_FORMAT_R8G8_UNORM:
        case DXGI_FORMAT_R8G8B8A8_UNORM:format=D3DFMT_A8R8G8B8;break;
        default:return D3DERR_NOTAVAILABLE;
    }
    const bool expand=format==D3DFMT_A8R8G8B8;
    if(!expand)for(unsigned j=0;j<4;++j)if(t.swizzle[j]!=j)return D3DERR_NOTAVAILABLE;
    auto levels=xenos::Levels(t);
    if(levels.size()!=1)return D3DERR_INVALIDCALL;
    const auto& l=levels.front();
    if(l.x+(t.width+info.block-1)/info.block>l.pitch_blocks ||
       l.y+(t.height+info.block-1)/info.block>l.rows_blocks ||
       uint64_t(l.address)+uint64_t(l.face_stride)*faces>memory.size())return D3DERR_INVALIDCALL;
    ComPtr<IDirect3DTexture9> texture;
    ComPtr<IDirect3DCubeTexture9> cube;
    HRESULT hr=cubemap?dev->CreateCubeTexture(t.width,1,0,format,D3DPOOL_MANAGED,&cube,nullptr)
                      :dev->CreateTexture(t.width,t.height,1,0,format,D3DPOOL_MANAGED,&texture,nullptr);
    if(FAILED(hr))return hr;
    for(unsigned face=0;face<faces;++face) {
        std::vector<uint8_t> bytes;
        uint32_t pitch=0;
        xenos::LoadLevel(memory.data(),t,l,face,bytes,pitch);
        unsigned count=(t.height+info.host_block-1)/info.host_block;
        if(!pitch || bytes.size()<size_t(pitch)*count || (expand && pitch<t.width*info.host_bytes))return E_FAIL;
        D3DLOCKED_RECT lock{};
        auto side=D3DCUBEMAP_FACES(face);
        hr=cubemap?cube->LockRect(side,0,&lock,nullptr,0):texture->LockRect(0,&lock,nullptr,0);
        if(FAILED(hr))return hr;
        const bool ok=lock.pBits&&lock.Pitch>=int(expand?4*t.width:pitch);
        if(ok)for(unsigned y=0;y<count;++y) {
            auto* dst=static_cast<uint8_t*>(lock.pBits)+y*lock.Pitch;
            const auto* src=bytes.data()+y*pitch;
            if(!expand){std::memcpy(dst,src,pitch);continue;}
            for(unsigned x=0;x<t.width;++x){
                uint8_t channels[6]={0,0,0,255,0,255};
                std::memcpy(channels,src+x*info.host_bytes,info.host_bytes);
                for(unsigned k=0;k<4;++k)dst[4*x+k]=channels[t.swizzle[k==3?3:2-k]];
            }
        }
        hr=cubemap?cube->UnlockRect(side,0):texture->UnlockRect(0);
        if(!ok||FAILED(hr))return E_FAIL;
    }
    if(cubemap)resource=cube;else resource=texture;
    sample={resource.Get(),t.width,t.height};
    sample.gammaMask=gamma;
    return S_OK;
}
}
