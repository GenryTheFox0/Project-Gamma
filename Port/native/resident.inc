// Static data, movies and mod packs use separate owners. Streamed title
// textures use non-RT heaps so a level transition can return space to D3D12.
ComPtr<ID3D12Resource> D3D12Backend::PlaceTexture(Texture& owner, const D3D12_RESOURCE_DESC& requested,
                                                  D3D12_RESOURCE_STATES state) {
    auto d = requested;
    ComPtr<ID3D12Resource> res;
    auto committed=[&](){
        D3D12_HEAP_PROPERTIES hp{D3D12_HEAP_TYPE_DEFAULT};
        dev_->CreateCommittedResource(&hp,D3D12_HEAP_FLAG_NONE,&requested,state,nullptr,IID_PPV_ARGS(&res));
        return res;
    };
    // Small single-layer textures are eligible for tighter placement.
    if(d.Width<=128 && d.Height<=128 && d.DepthOrArraySize==1 && d.SampleDesc.Count==1 &&
       d.Dimension==D3D12_RESOURCE_DIMENSION_TEXTURE2D && d.Flags==D3D12_RESOURCE_FLAG_NONE)
        d.Alignment=D3D12_SMALL_RESOURCE_PLACEMENT_ALIGNMENT;
    auto info=dev_->GetResourceAllocationInfo(0,1,&d);
    if(d.Alignment && (info.Alignment!=d.Alignment || info.SizeInBytes==UINT64_MAX)){
        d=requested; info=dev_->GetResourceAllocationInfo(0,1,&d);
    }
    if(!info.Alignment || !info.SizeInBytes || info.SizeInBytes>gamma4::PagePool::capacity)
        return committed();
    StreamPage* page=nullptr;
    uint64_t off=0;
    for(auto& p:stream_pages_)if(p->alloc.take(info.SizeInBytes,info.Alignment,off)){page=p.get();break;}
    if(!page){
        auto fresh=std::make_unique<StreamPage>();
        D3D12_HEAP_DESC hd{gamma4::PagePool::capacity,{D3D12_HEAP_TYPE_DEFAULT},0,D3D12_HEAP_FLAG_ALLOW_ONLY_NON_RT_DS_TEXTURES};
        if(FAILED(dev_->CreateHeap(&hd,IID_PPV_ARGS(&fresh->heap))))return committed();
        if(!fresh->alloc.take(info.SizeInBytes,info.Alignment,off))return committed();
        page=fresh.get();stream_pages_.push_back(std::move(fresh));
    }
    if(FAILED(dev_->CreatePlacedResource(page->heap.Get(),off,&d,state,nullptr,IID_PPV_ARGS(&res)))){
        page->alloc.give(off,info.SizeInBytes);
        return committed();
    }
    if(page->reused){
        D3D12_RESOURCE_BARRIER barrier{};
        barrier.Type=D3D12_RESOURCE_BARRIER_TYPE_ALIASING;
        barrier.Aliasing.pResourceAfter=res.Get();
        L().cl->ResourceBarrier(1,&barrier);
    }
    owner.page=page;owner.range={off,info.SizeInBytes};
    return res;
}

void D3D12Backend::RetireTextures(){
    // Called after lane recording and WaitFence(next.fence). The previous
    // kFrames remain protected even when the title has produced no draws.
    const bool resetViews = texture_views_.size()>=kTextureViews;
    const bool fewTargets=free_rtv_.size()<64;
    if((presents_%60)!=0 && !resetViews && !fewTargets)return;
    const auto MiB=uint64_t(1)<<20;
    DXGI_QUERY_VIDEO_MEMORY_INFO info{};
    const bool has_budget=video_adapter_ && SUCCEEDED(video_adapter_->QueryVideoMemoryInfo(
        0,DXGI_MEMORY_SEGMENT_GROUP_LOCAL,&info)) && info.Budget;
    const bool low=has_budget && info.CurrentUsage>=info.Budget-info.Budget/5;
    const uint64_t target=has_budget?std::clamp<uint64_t>(info.Budget/3,128*MiB,768*MiB):384*MiB;
    const bool crowded=stream_pages_.size()*gamma4::PagePool::capacity>target;
    const uint64_t age=low?20u:(crowded?120u:600u);
    bool expired=false;
    RetireResolved(fewTargets?kFrames:age);
    for(auto it=textures_.begin();it!=textures_.end();){
        auto& t=it->second;
        if(t.checked>=presents_ || presents_-t.checked<=age || presents_-t.checked<=kFrames){
            ++it;continue;
        }
        if(!expired)Unbind();
        // All active lists and GPU reads have retired before reusing bytes.
        auto* p=t.page;const auto span=t.range;
        it=textures_.erase(it);
        if(p){p->alloc.give(span.start,span.size);p->reused=true;}
        expired=true;
    }
    if(expired||low)std::erase_if(stream_pages_,[](const auto& page){return !page->alloc.used;});
    if(expired||resetViews){
        if(!expired)Unbind();
        texture_views_.clear();
        ++texture_view_resets_;
        for(auto& lane:lanes_) {
            lane->texture_views.clear();
            lane->view_resets=texture_view_resets_;
        }
    }
}