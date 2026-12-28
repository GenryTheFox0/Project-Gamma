// Rare on-demand readback. The display surface is already BGRA8 after the
// title's swizzle, gamma ramp, crop and optional grade.
bool D3D11Backend::ReadSwap(bool toPhoto) {
    ComPtr<ID3D11Texture2D> back,staging;
    if(FAILED(swap_->GetBuffer(0,IID_PPV_ARGS(&back))))return false;
    D3D11_TEXTURE2D_DESC desc{};
    back->GetDesc(&desc);
    const UINT w=desc.Width,h=desc.Height;
    if(!w||!h||desc.Format!=DXGI_FORMAT_B8G8R8A8_UNORM||desc.SampleDesc.Count!=1)return false;
    desc.BindFlags=0;desc.MiscFlags=0;
    desc.Usage=D3D11_USAGE_STAGING;desc.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
    if(FAILED(dev_->CreateTexture2D(&desc,nullptr,&staging)))return false;
    ctx_->OMSetRenderTargets(0,nullptr,nullptr);
    Unbind();
    ctx_->CopyResource(staging.Get(),back.Get());
    std::vector<uint8_t> pixels(size_t(w)*h*4);
    D3D11_MAPPED_SUBRESOURCE m{};
    if(FAILED(ctx_->Map(staging.Get(),0,D3D11_MAP_READ,0,&m)))return false;
    for(UINT y=0;y<h;++y){
        auto* row=pixels.data()+size_t(y)*w*4;
        std::memcpy(row,static_cast<const uint8_t*>(m.pData)+size_t(y)*m.RowPitch,w*4);
        for(UINT x=0;x<w;++x)row[x*4+3]=255;
    }
    ctx_->Unmap(staging.Get(),0);
    if(toPhoto)return photo::Store(pixels.data(),w,h);
    WriteBmp(cap_dir_/"present.bmp",w,h,pixels);
    LOGR("D3D11 displayed %ux%u, capture %ls",w,h,cap_dir_.c_str());
    return true;
}

uintptr_t D3D11Backend::AwardIcon(uint32_t image) {
    if(!image)return 0;
    if(auto it=award_icons_.find(image);it!=award_icons_.end())
        return reinterpret_cast<uintptr_t>(it->second.views[0].Get());
    if(award_icons_.size()>=128)return 0;
    // DECODE_ACHIEVEMENT
    if(FAILED(dev_->CreateShaderResourceView(tex.res.Get(),nullptr,&tex.views[0])))return 0;
    return reinterpret_cast<uintptr_t>(tex.views[0].Get());
}
