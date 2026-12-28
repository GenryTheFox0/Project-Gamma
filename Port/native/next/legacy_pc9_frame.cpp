#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include "legacy_pc9_frame.hpp"

namespace gamma_pc9 {
#define CHECK9(expr) do { HRESULT _hr_=(expr); if(FAILED(_hr_)) return _hr_; } while(false)
namespace {
bool inside(const gpu::Rect& r,unsigned w,unsigned h) {
    return r.x1>=0 && r.y1>=0 && r.x1<r.x2 && r.y1<r.y2 && unsigned(r.x2)<=w && unsigned(r.y2)<=h;
}
RECT win(const gpu::Rect& r) {return {r.x1,r.y1,r.x2,r.y2};}
DWORD channel(float v){return DWORD(std::round(std::clamp(v,0.f,1.f)*255));}
}
HRESULT Frame::init(unsigned w,unsigned h) {
    if(!dev_||!w||!h||w>8192||h>8192||color_)return D3DERR_INVALIDCALL;
    Surface color,depth;
    CHECK9(dev_->CreateRenderTarget(w,h,D3DFMT_A8R8G8B8,D3DMULTISAMPLE_NONE,0,FALSE,&color,nullptr));
    CHECK9(dev_->CreateDepthStencilSurface(w,h,D3DFMT_D24S8,D3DMULTISAMPLE_NONE,0,FALSE,&depth,nullptr));
    ComPtr<IDirect3DQuery9> event,counts;
    CHECK9(dev_->CreateQuery(D3DQUERYTYPE_EVENT,&event));
    CHECK9(dev_->CreateQuery(D3DQUERYTYPE_OCCLUSION,&counts));
    color_=std::move(color);depth_=std::move(depth);
    event_=std::move(event);occlusion_=std::move(counts);
    return S_OK;
}
HRESULT Frame::bind() {
    if(!color_)return D3DERR_INVALIDCALL;
    CHECK9(dev_->SetRenderTarget(0,color_.Get()));
    return dev_->SetDepthStencilSurface(depth_.Get());
}
HRESULT Frame::clear(unsigned flags,const float color[4],float z,unsigned stencil,const gpu::Rect* area) {
    if(!color_||(flags&~(1u|gpu::kClearZ|gpu::kClearStencil))||!flags||
       ((flags&1)&&!color)||!(z>=0&&z<=1))return D3DERR_INVALIDCALL;
    DWORD mask=(flags&1?D3DCLEAR_TARGET:0)|(flags&gpu::kClearZ?D3DCLEAR_ZBUFFER:0)|
               (flags&gpu::kClearStencil?D3DCLEAR_STENCIL:0);
    DWORD bgra=0;
    if(flags&1) {
        for(unsigned i=0;i<4;++i)if(!std::isfinite(color[i]))return D3DERR_INVALIDCALL;
        bgra=D3DCOLOR_ARGB(channel(color[3]),channel(color[0]),channel(color[1]),channel(color[2]));
    }
    D3DRECT rect{};
    if(area) {
        D3DSURFACE_DESC d{}; CHECK9(color_->GetDesc(&d));
        if(!inside(*area,d.Width,d.Height))return D3DERR_INVALIDCALL;
        rect={area->x1,area->y1,area->x2,area->y2};
    }
    CHECK9(bind());
    return dev_->Clear(area?1:0,area?&rect:nullptr,mask,bgra,1.0f-z,stencil);
}
HRESULT Frame::target(unsigned key,unsigned w,unsigned h,Image*& image) {
    if(!key||!w||!h||w>8192||h>8192)return D3DERR_INVALIDCALL;
    auto& dst=resolved_[key];
    if(!dst.surface||dst.width!=w||dst.height!=h){
        Image fresh;fresh.width=w;fresh.height=h;
        CHECK9(dev_->CreateTexture(w,h,1,D3DUSAGE_RENDERTARGET,D3DFMT_A8R8G8B8,D3DPOOL_DEFAULT,&fresh.tex,nullptr));
        CHECK9(fresh.tex->GetSurfaceLevel(0,&fresh.surface));
        CHECK9(dev_->ColorFill(fresh.surface.Get(),nullptr,0));
        dst=std::move(fresh);
    }
    image=&dst;return S_OK;
}
HRESULT Frame::resolve(const gpu::ResolveArgs& r) {
    if(!color_||r.source!=0||r.dst_format!=6||r.exp_bias||r.swap||r.dst_faces!=1||
       r.dst_face||r.dst_x<0||r.dst_y<0||r.dst_pitch>8192||r.dst_height>8192||
       r.clear&~(1u|gpu::kClearZ|gpu::kClearStencil))return D3DERR_NOTAVAILABLE;
    D3DSURFACE_DESC d{};CHECK9(color_->GetDesc(&d));
    if(!inside(r.rect,d.Width,d.Height)||unsigned(r.dst_x)>r.dst_pitch||unsigned(r.dst_y)>r.dst_height)
        return D3DERR_INVALIDCALL;
    const auto& a=r.rect;
    gpu::Rect b{r.dst_x,r.dst_y,r.dst_x+a.x2-a.x1,r.dst_y+a.y2-a.y1};
    if(!inside(b,r.dst_pitch,r.dst_height))return D3DERR_INVALIDCALL;
    Image* dst=nullptr;CHECK9(target(r.dst_base,r.dst_pitch,r.dst_height,dst));
    RECT srcRect=win(a),dstRect=win(b);
    CHECK9(dev_->StretchRect(color_.Get(),&srcRect,dst->surface.Get(),&dstRect,D3DTEXF_NONE));
    return r.clear?clear(r.clear,r.clear_color,r.clear_z,r.clear_stencil,&a):S_OK;
}
HRESULT Frame::copy(unsigned from,unsigned to,const gpu::Rect& a,const gpu::Rect& b) {
    auto entry=resolved_.find(from);
    if(entry==resolved_.end()||from==to)return D3DERR_INVALIDCALL;
    auto& src=entry->second;
    if(!inside(a,src.width,src.height)||!inside(b,src.width,src.height))return D3DERR_INVALIDCALL;
    Image* dst=nullptr;CHECK9(target(to,src.width,src.height,dst));
    RECT srcRect=win(a),dstRect=win(b);
    return dev_->StretchRect(src.surface.Get(),&srcRect,dst->surface.Get(),&dstRect,D3DTEXF_NONE);
}
HRESULT Frame::present(unsigned key) {
    auto entry=resolved_.find(key);
    if(entry==resolved_.end())return D3DERR_INVALIDCALL;
    Surface back;CHECK9(dev_->GetBackBuffer(0,0,D3DBACKBUFFER_TYPE_MONO,&back));
    CHECK9(dev_->StretchRect(entry->second.surface.Get(),nullptr,back.Get(),nullptr,D3DTEXF_LINEAR));
    return dev_->Present(nullptr,nullptr,nullptr,nullptr);
}
IDirect3DTexture9* Frame::image(unsigned key)const {
    auto it=resolved_.find(key);
    return it==resolved_.end()?nullptr:it->second.tex.Get();
}
HRESULT Frame::query(bool start) {
    if(!occlusion_||running_==start)return D3DERR_INVALIDCALL;
    CHECK9(occlusion_->Issue(start?D3DISSUE_BEGIN:D3DISSUE_END));
    running_=start;issued_=!start;return S_OK;
}
HRESULT Frame::samples(unsigned& count) {
    if(!issued_||running_)return S_FALSE;
    DWORD n=0;HRESULT hr=occlusion_->GetData(&n,sizeof(n),0);
    if(hr==S_OK)count=n;
    return hr;
}
HRESULT Frame::flush() {
    if(!event_)return D3DERR_INVALIDCALL;
    CHECK9(event_->Issue(D3DISSUE_END));
    const auto end=GetTickCount64()+5000;
    for(;;) {
        BOOL done=FALSE;HRESULT hr=event_->GetData(&done,sizeof(done),D3DGETDATA_FLUSH);
        if(FAILED(hr)||(hr==S_OK&&done))return hr;
        if(GetTickCount64()>=end)return HRESULT_FROM_WIN32(WAIT_TIMEOUT);
        Sleep(1);
    }
}
#undef CHECK9
}
