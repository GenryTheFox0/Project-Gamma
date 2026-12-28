uintptr_t D3D12Backend::AwardIcon(uint32_t image) {
    if(!image)return 0;
    if(auto it=award_views_.find(image);it!=award_views_.end())return it->second;
    if(award_views_.size()>=kAwardLimit)return 0;
    const auto index=UINT(award_views_.size()+1);
    auto bytes=xam::AchievementImage(image);
    if(bytes.empty()||bytes.size()>1024u*1024u)return 0;
    gamma_native::Apartment com;
    if(FAILED(com.hr)&&com.hr!=RPC_E_CHANGED_MODE)return 0;
    ComPtr<IWICImagingFactory> factory;
    ComPtr<IWICStream> stream;
    ComPtr<IWICBitmapDecoder> decoder;
    ComPtr<IWICBitmapFrameDecode> frame;
    ComPtr<IWICFormatConverter> convert;
    UINT w=0,h=0;
    if(FAILED(CoCreateInstance(CLSID_WICImagingFactory,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&factory)))||
       FAILED(factory->CreateStream(&stream))||
       FAILED(stream->InitializeFromMemory(bytes.data(),DWORD(bytes.size())))||
       FAILED(factory->CreateDecoderFromStream(stream.Get(),nullptr,WICDecodeMetadataCacheOnDemand,&decoder))||
       FAILED(decoder->GetFrame(0,&frame))||FAILED(frame->GetSize(&w,&h))||
       !w||!h||w>256||h>256||FAILED(factory->CreateFormatConverter(&convert))||
       FAILED(convert->Initialize(frame.Get(),GUID_WICPixelFormat32bppBGRA,WICBitmapDitherTypeNone,nullptr,0,WICBitmapPaletteTypeCustom)))return 0;
    std::vector<uint8_t> pixels(size_t(w)*h*4);
    if(FAILED(convert->CopyPixels(nullptr,w*4,UINT(pixels.size()),pixels.data())))return 0;
    texturedumper::Image img{DXGI_FORMAT_B8G8R8A8_UNORM,w,h,{}};
    img.levels.push_back({std::move(pixels),w*4});
    auto& tex=award_icons_[image];
    CreatePackTexture(tex,img);
    if(!tex.res)return 0;
    Transition(tex.res.Get(),tex.state,D3D12_RESOURCE_STATE_PIXEL_SHADER_RESOURCE);
    D3D12_SHADER_RESOURCE_VIEW_DESC desc{};
    desc.Format=img.format;
    desc.ViewDimension=D3D12_SRV_DIMENSION_TEXTURE2D;
    desc.Shader4ComponentMapping=D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
    desc.Texture2D.MipLevels=1;
    auto cpu=ui_heap_->GetCPUDescriptorHandleForHeapStart();
    auto gpu=ui_heap_->GetGPUDescriptorHandleForHeapStart();
    const auto offset=index*dev_->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);
    cpu.ptr+=offset;gpu.ptr+=offset;
    dev_->CreateShaderResourceView(tex.res.Get(),&desc,cpu);
    const uintptr_t ptr=uintptr_t(gpu.ptr);
    award_views_[image]=ptr;
    return ptr;
}
