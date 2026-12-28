from pathlib import Path
here=Path(__file__).parent
def memory(s,one):
    def section(a,b,body):
        nonlocal s
        start=s.index(a);end=s.index(b,start+len(a))
        s=s[:start]+body+'\n'+s[end:]
    s=one(s,'#include <algorithm>','#include "page_pool.hpp"\n#include <algorithm>')
    s=one(s,'struct Texture {','''struct StreamPage {
    ComPtr<ID3D12Heap> heap;
    gamma4::PagePool alloc;
    bool reused=false;
};
struct Texture {
    StreamPage* page=nullptr;
    gamma4::Span range{};''')
    s=one(s,'    ComPtr<ID3D12Resource> PlaceTexture(const D3D12_RESOURCE_DESC& d, D3D12_RESOURCE_STATES state);',
            '''    ComPtr<ID3D12Resource> PlaceTexture(Texture&,const D3D12_RESOURCE_DESC&, D3D12_RESOURCE_STATES);
    void RetireTextures();''')
    s=one(s,'    std::vector<ComPtr<ID3D12Heap>> texture_heaps_;\n    uint64_t texture_heap_used_ = 0;',
            '''    std::vector<std::unique_ptr<StreamPage>> stream_pages_;
    ComPtr<IDXGIAdapter3> video_adapter_;''')
    s=one(s,'    DXGI_ADAPTER_DESC1 ad{};', '    factory_->EnumAdapterByLuid(dev_->GetAdapterLuid(),IID_PPV_ARGS(&video_adapter_));\n    DXGI_ADAPTER_DESC1 ad{};')
    section('// a committed resource per texture cost','Texture* D3D12Backend::EnsureTexture(', (here/'resident.inc').read_text())
    s=one(s,'tex.res = PlaceTexture(d, tex.state);','tex.res = PlaceTexture(tex,d, tex.state);')
    # B3 checks the current bytes directly; the extra "ahead" pass had no reader.
    assert s.count('NextHash(')==2 and 'uint64_t h = GuestHash(t, levels);' in s
    section("// a texture's hash ahead", '// EnsureTexture once per fetch','')
    section('    std::vector<Texture*> hash_ahead_;','    std::function<void(size_t)> hash_job_', '')
    for needle in ['std::function<void(size_t)> hash_job_', 'void HashAhead();','uint64_t NextHash(Texture& tex);','void TakeHash(Texture& tex);','    HashAhead();','uint64_t hashed_for =','std::atomic<uint32_t> next_state','uint64_t next_hash =','enum HashState : uint32_t','// who hashes a texture ahead']:
        s='\n'.join(l for l in s.split('\n') if needle not in l)
    s=s.replace('the guest bytes it covers, hashed ahead for the present in hashed_for','the guest bytes it covers')
    s=one(s,'    WaitFence(next.fence);','    WaitFence(next.fence);\n    RetireTextures();')
    # Never recycle a view descriptor between lookup on one worker and
    # CopyDescriptorsSimple on another. Make excess views at their final slot.
    section('    if (texture_views_.size() >= kTextureViews) {','    Lane& lane = L();','    if(texture_views_.size()>=kTextureViews)return kTextureViews;')
    s=one(s,'    dev_->CopyDescriptorsSimple(1, at, TextureView(view), D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);',
            '''    if(view==kTextureViews)dev_->CreateShaderResourceView(fits?tex->res.Get():nullptr,&v,at);
    else dev_->CopyDescriptorsSimple(1, at, TextureView(view), D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);''')
    s=s.replace('Texture pointers live as long as the backend','The view cache expires with the backing allocation')
    # Keep full 96 MiB upload slices to prevent mid-draw chunk splits on dense city frames,
    # double worker descriptor capacity (327680 * 3 < 1M Tier-1 limit), and double view cache.
    s=one(s,'constexpr uint32_t kViewsPerFrame = 1u << 18;','constexpr uint32_t kViewsPerFrame = 327680u;')
    s=one(s,'constexpr uint32_t kRenderLaneViews = kViewsPerFrame / 2;','constexpr uint32_t kRenderLaneViews = kViewsPerFrame / 4;')
    s=one(s,'constexpr uint32_t kTextureViews = 16384;','constexpr uint32_t kTextureViews = 32768;')
    s=one(s,'    int32_t copied = -1;  // the guest format a D3DX copy wrote, which block compressed fetches may read\n};',
            '    int32_t copied = -1;\n    uint64_t used = 0;\n    bool has_view = false;\n};')
    s=one(s,'    std::unordered_multimap<uint64_t, Resolved> spare_resolved_;  // earlier formats or sizes of a key',
            '    std::unordered_multimap<uint64_t, Resolved> spare_resolved_;\n    Resolved dead_resolve_{};')
    s=one(s,'    void DropResolved(uint32_t base);',
            '    void DropResolved(uint32_t base);\n    void RetireResolved(uint64_t max_age);')
    s=one(s,'    std::array<uint32_t, 11> prepared_targets_{};','    std::array<uint32_t, 13> prepared_targets_{};')
    s=one(s,'    std::array<uint32_t, 11> regs;','    std::array<uint32_t, 13> regs;')
    s=one(s,'    regs[10] = std::bit_cast<uint32_t>(scale_);',
            '    regs[10] = std::bit_cast<uint32_t>(scale_);\n    regs[11] = s.tiled_width;\n    regs[12] = s.tiled_height;')
    s=one(s,'        if (old.res) (depth ? free_dsv_ : free_rtv_).push_back(old.view);',
            '        if (old.res) { Release(old.res); Release(old.fb); (depth ? free_dsv_ : free_rtv_).push_back(old.view); }')
    s=one(s,'''    dev->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &bd, D3D12_RESOURCE_STATE_GENERIC_READ, nullptr,
                                 IID_PPV_ARGS(&c.res));
    c.res->Map(0, nullptr, reinterpret_cast<void**>(&c.map));''',
            '''    if (FAILED(dev->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &bd, D3D12_RESOURCE_STATE_GENERIC_READ, nullptr,
                                            IID_PPV_ARGS(&c.res))) ||
        FAILED(c.res->Map(0, nullptr, reinterpret_cast<void**>(&c.map)))) {
        LOGE("D3D12: upload chunk %llu bytes failed", static_cast<unsigned long long>(size));
        c.res.Reset(); c.map = nullptr; c.size = 0;
    }''')
    s=one(s,'        const UploadChunk& c = chunks.list[chunks.at];\n        uint64_t o = (c.used + align - 1) & ~(align - 1);\n        if (o + size <= c.size) return o;',
            '        const UploadChunk& c = chunks.list[chunks.at];\n        if (c.res && c.map) {\n            uint64_t o = (c.used + align - 1) & ~(align - 1);\n            if (o + size <= c.size) return o;\n        }')
    s=one(s,'''        static std::atomic<bool> logged{false};
        if (!logged.exchange(true)) LOGR("D3D12: a draw batch ran out of descriptors");
        used = 0;''',
            '''        static std::atomic<bool> logged{false};
        if (!logged.exchange(true)) LOGR("D3D12: a draw batch ran out of descriptors");
        L().tables[0].clear(); L().tables[1].clear(); L().binds = {};
        used = 0;''')
    s=one(s,'''void D3D12Backend::ReleasePackTextures() {
    for (auto& [key, pack] : pack_textures_) CurrentFrame().garbage.push_back(pack.res);''',
            '''void D3D12Backend::ReleasePackTextures() {
    Unbind();
    for (auto& [key, pack] : pack_textures_) CurrentFrame().garbage.push_back(pack.res);''')
    s=one(s,'    if (resolved == resolved_.end()) return nullptr;\n    // a block compressed fetch never reads a resolve',
            '    if (resolved == resolved_.end() || !resolved->second.res) return nullptr;\n    resolved->second.used = presents_;\n    // a block compressed fetch never reads a resolve')
    s=one(s,'''Resolved& D3D12Backend::EnsureResolved(uint64_t key, DXGI_FORMAT format, uint32_t w, uint32_t h, uint32_t faces) {
    constexpr size_t kSpares = 2;
    Resolved& dst = resolved_[key];
    if (Fits(dst, format, w, h, faces, scale_)) return dst;
    for (auto it = spare_resolved_.find(key); it != spare_resolved_.end() && it->first == key;) {
        auto next = std::next(it);
        if (it->second.scale != scale_) {
            DropSpare(it);
        } else if (Fits(it->second, format, w, h, faces, scale_)) {
            std::swap(dst, it->second);
            return dst;
        }
        it = next;
    }
    if (dst.res) {
        if (spare_resolved_.count(key) == kSpares) DropSpare(spare_resolved_.find(key));
        spare_resolved_.emplace(key, std::move(dst));
        dst = {};
    }
    if (!free_rtv_.empty()) {
        dst.view = free_rtv_.back();
        free_rtv_.pop_back();
    }
    dst.format = format;
    dst.width = w;
    dst.height = h;
    dst.faces = faces;
    dst.scale = scale_;
    uint32_t hw = uint32_t(std::ceil(w * scale_));
    uint32_t hh = uint32_t(std::ceil(h * scale_));
    D3D12_RESOURCE_DESC d = TextureDesc(format, hw, hh, faces);
    d.Flags = D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET;
    D3D12_HEAP_PROPERTIES hp{D3D12_HEAP_TYPE_DEFAULT};
    dst.state = D3D12_RESOURCE_STATE_RENDER_TARGET;
    dev_->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &d, dst.state, nullptr, IID_PPV_ARGS(&dst.res));
    dev_->CreateRenderTargetView(dst.res.Get(), nullptr, Rtv(dst.view));
    return dst;
}

void D3D12Backend::DropSpare(std::unordered_multimap<uint64_t, Resolved>::iterator it) {
    Release(it->second.res);
    free_rtv_.push_back(it->second.view);
    spare_resolved_.erase(it);
}

// guest memory at base is read again
void D3D12Backend::DropResolved(uint32_t base) {
    std::erase_if(resolved_, [&](auto& entry) {
        Resolved& r = entry.second;
        if (uint32_t(entry.first) != base) return false;
        if (r.res) {
            Release(r.res);
            free_rtv_.push_back(r.view);
        }
        return true;
    });''',
            '''Resolved& D3D12Backend::EnsureResolved(uint64_t key, DXGI_FORMAT format, uint32_t w, uint32_t h, uint32_t faces) {
    constexpr size_t kSpares = 2;
    Resolved& dst = resolved_[key];
    dst.used = presents_;
    if (Fits(dst, format, w, h, faces, scale_)) return dst;
    for (auto it = spare_resolved_.find(key); it != spare_resolved_.end() && it->first == key;) {
        auto next = std::next(it);
        if (it->second.scale != scale_ || !it->second.res) {
            DropSpare(it);
        } else if (Fits(it->second, format, w, h, faces, scale_)) {
            // Keep the found iterator alive. If the cache is full the
            // found entry itself can be the first equivalent key.
            if (dst.res) {
                std::swap(dst,it->second);
            } else {
                if (dst.has_view) free_rtv_.push_back(dst.view);
                dst = std::move(it->second);
                spare_resolved_.erase(it);
            }
            dst.used = presents_;
            return dst;
        }
        it = next;
    }
    if (dst.res) {
        if (spare_resolved_.count(key) == kSpares) DropSpare(spare_resolved_.find(key));
        spare_resolved_.emplace(key, std::move(dst));
        dst = {};
    }
    // Reclamation is restricted to the completed-frame boundary. It can
    // erase the entry being prepared or a source retained by the caller.
    if (!dst.has_view && free_rtv_.empty()) {
        if (dst.has_view) free_rtv_.push_back(dst.view);
        resolved_.erase(key);
        dead_resolve_ = {};
        return dead_resolve_;
    }
    if (!dst.has_view) {
        dst.view = free_rtv_.back();
        free_rtv_.pop_back();
        dst.has_view = true;
    }
    dst.format = format;
    dst.width = w;
    dst.height = h;
    dst.faces = faces;
    dst.scale = scale_;
    dst.used = presents_;
    uint32_t hw = uint32_t(std::ceil(w * scale_));
    uint32_t hh = uint32_t(std::ceil(h * scale_));
    D3D12_RESOURCE_DESC d = TextureDesc(format, hw, hh, faces);
    d.Flags = D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET;
    D3D12_HEAP_PROPERTIES hp{D3D12_HEAP_TYPE_DEFAULT};
    dst.state = D3D12_RESOURCE_STATE_RENDER_TARGET;
    if (FAILED(dev_->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &d, dst.state, nullptr, IID_PPV_ARGS(&dst.res))) || !dst.res) {
        if (dst.has_view) free_rtv_.push_back(dst.view);
        resolved_.erase(key);
        dead_resolve_ = {};
        return dead_resolve_;
    }
    dev_->CreateRenderTargetView(dst.res.Get(), nullptr, Rtv(dst.view));
    return dst;
}

void D3D12Backend::RetireResolved(uint64_t max_age) {
    bool removed = false;
    for (auto it = spare_resolved_.begin(); it != spare_resolved_.end();) {
        auto next = std::next(it);
        if (!it->second.res || (presents_ > it->second.used && presents_ - it->second.used > max_age && presents_ - it->second.used > kFrames)) {
            if (!removed) Unbind();
            removed = true;
            DropSpare(it);
        }
        it = next;
    }
    for (auto it = resolved_.begin(); it != resolved_.end();) {
        Resolved& r = it->second;
        if (!r.res || (presents_ > r.used && presents_ - r.used > max_age && presents_ - r.used > kFrames)) {
            if (!removed) Unbind();
            removed = true;
            if (r.res) Release(r.res);
            if (r.has_view) free_rtv_.push_back(r.view);
            it = resolved_.erase(it);
        } else {
            ++it;
        }
    }
}

void D3D12Backend::DropSpare(std::unordered_multimap<uint64_t, Resolved>::iterator it) {
    if (it->second.res) Release(it->second.res);
    if (it->second.has_view) {
        free_rtv_.push_back(it->second.view);
        it->second.has_view = false;
    }
    spare_resolved_.erase(it);
}

// guest memory at base is read again
void D3D12Backend::DropResolved(uint32_t base) {
    std::erase_if(resolved_, [&](auto& entry) {
        Resolved& r = entry.second;
        if (uint32_t(entry.first) != base) return false;
        if (r.res) Release(r.res);
        if (r.has_view) {
            free_rtv_.push_back(r.view);
            r.has_view = false;
        }
        return true;
    });''')
    s=one(s,'    swap_->ResizeBuffers(kFrames, w, h, kSwapFormat, tearing_ ? DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING : 0);\n    for (int i = 0; i < kFrames; i++) {',
            '    if (FAILED(swap_->ResizeBuffers(kFrames, w, h, kSwapFormat, tearing_ ? DXGI_SWAP_CHAIN_FLAG_ALLOW_TEARING : 0))) { lost_ = true; return; }\n    for (int i = 0; i < kFrames; i++) {')
    s=one(s,'    ID3D12PipelineState* pso = EnsureResolvePipeline(kSwapFormat, false, true);\n    if (!pso) return;',
            '    ID3D12PipelineState* pso = EnsureResolvePipeline(kSwapFormat, false, true);\n    if (!pso || !src) return;')
    # Only the display path touches lifetime. Capture must not extend it.
    marker='    if (resolved != resolved_.end()) {\n        Resolved& r = resolved->second;'
    for suffix in ('\n        BlitToSwap(', '\n        uint32_t w = uint32_t(std::ceil(r.width'):
        used='\n        r.used = presents_;' if 'BlitToSwap' in suffix else ''
        s=one(s,marker+suffix,marker.replace('resolved_.end())','resolved_.end() && resolved->second.res)')+used+suffix)
    return s
