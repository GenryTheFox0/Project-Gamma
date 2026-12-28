    // QA must see the actual post-swizzle, scaled swap image. The raw front
    // resolve in FinishCapture may have its B and R channels in reverse order.
    if (capture_swap_) {
        capture_swap_=false;
        auto* back = bb_[bi].Get();
        auto desc=back->GetDesc();
        D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp{};
        UINT64 bytes=0;
        dev_->GetCopyableFootprints(&desc,0,1,0,&fp,nullptr,nullptr,&bytes);
        D3D12_HEAP_PROPERTIES heap{D3D12_HEAP_TYPE_READBACK};
        D3D12_RESOURCE_DESC buffer=BufferDesc(bytes);
        ComPtr<ID3D12Resource> staging;
        if (SUCCEEDED(dev_->CreateCommittedResource(&heap,D3D12_HEAP_FLAG_NONE,&buffer,
                               D3D12_RESOURCE_STATE_COPY_DEST,nullptr,IID_PPV_ARGS(&staging)))) {
            Transition(back,bs,D3D12_RESOURCE_STATE_COPY_SOURCE);
            D3D12_TEXTURE_COPY_LOCATION dst{staging.Get(),D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT,{}};
            dst.PlacedFootprint=fp;
            D3D12_TEXTURE_COPY_LOCATION src{back,D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX,{}};
            L().cl->CopyTextureRegion(&dst,0,0,0,&src,nullptr);
            Transition(back,bs,D3D12_RESOURCE_STATE_PRESENT);
            Submit(true);
            uint8_t* data=nullptr;
            if (SUCCEEDED(staging->Map(0,nullptr,reinterpret_cast<void**>(&data)))) {
                const uint32_t w=uint32_t(desc.Width),h=desc.Height;
                std::vector<uint8_t> pixels(size_t(w)*h*4);
                for (uint32_t y=0;y<h;++y) {
                    auto* row=pixels.data()+size_t(y)*w*4;
                    std::memcpy(row,data+fp.Offset+size_t(y)*fp.Footprint.RowPitch,size_t(w)*4);
                    for (uint32_t x=0;x<w;++x) row[x*4+3]=255;
                }
                staging->Unmap(0,nullptr);
                WriteBmp(cap_dir_ / "present.bmp",w,h,pixels);
                LOGR("G3 displayed %ux%u source %ux%u channel mapping %u%u%u%u",
                     w,h,t.width,t.height,t.swizzle[0],t.swizzle[1],t.swizzle[2],t.swizzle[3]);
            }
        }
    }
