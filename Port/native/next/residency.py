"""Final D3D12 overlay for the standalone PC build, after graphics/formats."""
from pathlib import Path


def adapt(here, jobs, source, put, one):
    folder = Path(here) / 'next'
    text = source(jobs['gpu/d3d12'])

    def change(old, new):
        nonlocal text
        text = one(text, old, new)

    def replace_section(start, end, filename):
        nonlocal text
        a = text.index(start)
        b = text.index(end, a + len(start))
        change(text[a:b], source(folder / filename) + '\n')

    def guard_upload(signature, cleanup='Unbind();'):
        # Failure is local to an unfinished operation. The list still owns
        # any copies recorded earlier, and references outlive their fence.
        nonlocal text
        start = text.index('void D3D12Backend::' + signature)
        body = text.index(' {', start)
        end = text.index('\n}', body) + 2
        change(text[start:end], text[start:body] + ' try' + text[body:end] +
               ' catch (const UploadUnavailable&) { ' + cleanup + ' }')

    # Only the owner's first buffer has a permanent raw descriptor. Keep
    # a full 16 MiB per-draw reservation even when the preferred size fails.
    change('constexpr uint64_t kUploadSize = 96ull << 20;', 'constexpr uint64_t kUploadSize = 32ull << 20;')
    change('constexpr uint64_t kTexelChunk = 32ull << 20;', 'constexpr uint64_t kTexelChunk = 16ull << 20;')
    change('constexpr uint64_t kLaneChunk = kDrawUploads * 2;',
           'constexpr uint64_t kLaneChunk = kDrawUploads + (8ull << 20);')
    change('constexpr uint32_t kChunkIdleTurns = 600;', 'constexpr uint32_t kChunkIdleTurns = 120;')
    replace_section('UploadChunk MakeChunk(', '// the vertex bytes: a whole ring chunk', 'residency_upload.inc')
    change('        ring.list.push_back(MakeChunk(dev_.Get(), kUploadSize));',
           '        Room(dev_.Get(), ring, kDrawUploads, 16, kUploadSize);')
    change('    CreateHeaps();\n    if (!CreateRootSignature()) return false;\n    CreateFrames();',
           '''    try {
        CreateHeaps();
        if (!CreateRootSignature()) return false;
        CreateFrames();
    } catch (const UploadUnavailable&) {
        return false;
    }''')
    change('        dev_->CreateDescriptorHeap(&hd, IID_PPV_ARGS(&out));',
           '''        if (FAILED(dev_->CreateDescriptorHeap(&hd, IID_PPV_ARGS(&out))) || !out) {
            LOGE("PC residency: descriptor heap type=%u size=%u failed", uint32_t(t), n);
            throw UploadUnavailable{};
        }''')
    change('        Recycle(lane->rings[f]);',
           '''        Recycle(lane->rings[f], lane == lanes_.front());
        ++lane->ring_generation;
        lane->vertex_chunk = nullptr;''')
    # A full Submit(true) may recycle a ring in the middle of the same
    # frame. Even unchanged guest pages cannot keep overwritten GPU bytes.
    change('        uint64_t upload_epoch = 1;',
           '        uint64_t upload_epoch = 1;\n        uint64_t ring_generation = 1;')
    change('kept.frame == frame_ && Unwritten(kept)', 'kept.frame == L().ring_generation && Unwritten(kept)')
    change('v.res, frame_};', 'v.res, L().ring_generation};')
    # A single indexed draw can exceed the normal 16 MiB reservation.
    # Do not let a later stream use an address in a different buffer than
    # the raw SRV. Count the same distinct streams and retry the uploads
    # into one contiguous chunk, leaving previously submitted tables alone.
    change('UploadStreams(const DrawArgs& a, const ShaderInfo& vs, uint32_t min, uint32_t max);',
           'UploadStreams(const DrawArgs& a, const ShaderInfo& vs, uint32_t min, uint32_t max, uint64_t* measure = nullptr);')
    change('uint32_t max) {\n    std::vector<VertexFetchConstant>& fetch = L().stream_consts;',
           'uint32_t max, uint64_t* measure) {\n    std::vector<VertexFetchConstant>& fetch = L().stream_consts;')
    change('            uint64_t bytes = end > first ? end - first : 0;\n            const uint8_t* from = sf.data',
           '''            uint64_t bytes = end > first ? end - first : 0;
            if (measure) {
                *measure += (std::max<uint64_t>(bytes, 16) + 15) & ~uint64_t(15);
                copied.emplace_back(key, 0);
                continue;
            }
            const uint8_t* from = sf.data''')
    change('''                Alloc v = Upload(std::max<uint64_t>(bytes, 16), 16);
                if (v.res != L().vertex_chunk) {
                    static bool logged = false;
                    if (!std::exchange(logged, true)) LOGR("D3D12: vertex data past its upload chunk reads as zero");
                } else if (a.fenced) {''',
           '''                const auto wanted = std::max<uint64_t>(bytes, 16);
                const auto at = RingRoom(wanted, 16);
                auto& ring = LaneRing();
                if (ring.list[ring.at].res.Get() != L().vertex_chunk) throw VertexSplit{};
                Alloc v = Take(ring, at, wanted);
                if (a.fenced) {''')
    change('    return HeldConstants(kRootFetch, fetch.data(),', '    if (measure) return 0;\n    return HeldConstants(kRootFetch, fetch.data(),')
    change('    BindConstants(s, UploadStreams(a, vs->info, min, max), c, bound.rt, src_blend);',
           '''    // Keep streams referenced by one draw in the same raw buffer.
    D3D12_GPU_VIRTUAL_ADDRESS vertex_data = 0;
    try {
        vertex_data = UploadStreams(a, vs->info, min, max);
    } catch (const VertexSplit&) {
        uint64_t required = 4 * kConstBytes;
        UploadStreams(a, vs->info, min, max, &required);
        RingRoom(required, 16);
        BindViews(s, vs->info, ps_info);
        vertex_data = UploadStreams(a, vs->info, min, max);
        stream_rebinds.fetch_add(1, std::memory_order_relaxed);
    }
    BindConstants(s, vertex_data, c, bound.rt, src_blend);''')
    # BindFloats addresses its subspan relative to constant zero. Never
    # subtract a prefix from a GPU address at the start of a fresh chunk.
    change('        Alloc a = Upload(end - start, kCbAlign);',
           '''        Alloc a = Upload(end - start, kCbAlign);
        if (a.offset < start) {
            a = Upload(end, kCbAlign);
            a.cpu += start;
            a.gpu += start;
        }''')
    for signature in ('Draw(', 'CopyResolve(', 'BlitToSwap(', 'FullScreen(', 'CapSave(ID3D12Resource*'):
        guard_upload(signature)
    guard_upload('CreatePackTexture(', 'if (r.res) Release(std::move(r.res));')

    # An incomplete upload cannot become a cache hit on the next frame.
    change('    uint64_t checked = ~0ull;', '    bool uploaded = false;\n    uint64_t checked = ~0ull;')
    change('        if (!Unwritten(tex)) CheckBytes(tex, t, levels);\n    }',
           '''        try {
            if (!Unwritten(tex)) CheckBytes(tex, t, levels);
        } catch (const UploadUnavailable&) {
            tex.uploaded = false;
            tex.watched = false;
        }
    }
    if (!tex.uploaded) return nullptr;''')
    change('    if (h == tex.hash) {', '    if (tex.uploaded && h == tex.hash) {')
    change('    tex.hash = h;\n    tex.stable = 0;\n    UploadTexture(tex, t);',
           '''    tex.stable = 0;
    UploadTexture(tex, t);
    tex.hash = h;
    tex.uploaded = true;''')
    # Byte order and tile layout can change without changing the level
    # addresses, pitches, dimensions, format or the original guest bytes.
    change('uint64_t(HostTextureFormat(t)) << 32);',
           'uint64_t(HostTextureFormat(t)) << 32 | uint64_t(t.tiled) << 48 | uint64_t(t.endian) << 49);')
    change('            textures_.erase(key);', '            ++failed_textures_;\n            textures_.erase(key);')
    change('    pack_textures_.clear();',
           '''    for (auto& [key, tex] : textures_) {
        tex.swap = nullptr;
        tex.pack_gen = 0;
    }
    pack_textures_.clear();''')

    # A DrawBatch worker records without an owner submit. Reserve both
    # tables, including the raw vertex descriptor, before recording starts.
    change('constexpr uint32_t kPsTextures = 32;',
           '''constexpr uint32_t kPsTextures = 32;
// Include one rebind when a vertex stream exceeds its draw reservation.
constexpr uint32_t kViewsPerDraw = 2 * (1 + kVsTextures + kPsTextures);
static_assert(kViewsPerFrame * kFrames <= D3D12_MAX_SHADER_VISIBLE_DESCRIPTOR_HEAP_SIZE_TIER_1);
static_assert(kBatchLaneViews >= kViewsPerDraw);''')
    change('    uint32_t AllocViews(uint32_t n);',
           '''    uint32_t AllocViews(uint32_t n);
    void ReserveViews(uint32_t count);
    bool ReserveBatch(size_t count, size_t lanes);
    void RetireSurfaces(bool low, bool fewTargets, uint64_t age);
    void ReportResidency();
    uint64_t owner_waits_ = 0, batch_waits_ = 0, serial_batches_ = 0;
    uint64_t targets_retired_ = 0, readback_retired_ = 0;
    uint64_t failed_targets_ = 0, failed_resolves_ = 0, failed_textures_ = 0;''')
    change('        uint32_t view_base = 0;', '        uint32_t peak_views = 0;\n        uint32_t view_base = 0;')
    replace_section('uint32_t D3D12Backend::AllocViews(', 'D3D12_CPU_DESCRIPTOR_HANDLE D3D12Backend::ViewCpu(',
                    'residency_descriptors.inc')
    change('    if (lanes < 2 || !BatchesDraws()) {',
           '    if (lanes < 2 || !BatchesDraws() || !ReserveBatch(count, lanes)) {')
    change('    batch_.resize(count);', '    const auto prepared_heap = sampler_switches_;\n    batch_.resize(count);')
    change('    lane_pool_.Run(lanes, [&](size_t i) {',
           '''    if (prepared_heap != sampler_switches_ || samplers_used_ + kVsTextures + kPsTextures > kSamplerCount) {
        ++serial_batches_;
        for (size_t i = 0; i < count; ++i) {
            if (finish) finish(i);
            Draw(*batch_[i].first, *batch_[i].second);
        }
        return;
    }
    lane_pool_.Run(lanes, [&](size_t i) {''')
    change('    RingRoom(kDrawUploads, 16);',
           '''    if (OnRenderThread()) {
        ReserveViews(kViewsPerDraw);
        if (samplers_used_ + kVsTextures + kPsTextures > kSamplerCount) NextSamplerHeap();
    }
    RingRoom(kDrawUploads, 16);''')
    # Reserve once before the OM target is set, including the seven photo
    # preview blits. Submit(true) would otherwise discard that binding.
    change('    uint32_t bi = swap_->GetCurrentBackBufferIndex();',
           '''    ReserveViews(8 * kPsTextures);
    if (samplers_used_ + 2 > kSamplerCount) NextSamplerHeap();
    uint32_t bi = swap_->GetCurrentBackBufferIndex();''')
    change('    Transition(from.res.Get(), from.state, D3D12_RESOURCE_STATE_ALL_SHADER_RESOURCE);',
           '''    from.used = presents_;
    ReserveViews(kPsTextures);
    if (samplers_used_ + 2 > kSamplerCount) NextSamplerHeap();
    Transition(from.res.Get(), from.state, D3D12_RESOURCE_STATE_ALL_SHADER_RESOURCE);''')
    change('            if (!OnRenderThread()) return 0;\n            NextSamplerHeap();',
           '''            if (!OnRenderThread()) throw UploadUnavailable{};
            NextSamplerHeap();''')

    # Targets own one unique CPU descriptor until released. Replacing a
    # target in the same slot requires rebinding even though its handle
    # compares equal, since OMSetRenderTargets copied the old descriptor.
    change('    std::unordered_map<uint64_t, Target> targets_;',
           '''    struct ResidentTarget : Target { uint64_t touched = 0; };
    std::unordered_map<uint64_t, ResidentTarget> targets_;''')
    change('    Target& t = targets_[map_key];',
           '''    auto& pool = depth ? free_dsv_ : free_rtv_;
    if (pool.empty() && !targets_.contains(map_key)) {
        ++failed_targets_;
        return nullptr;
    }
    auto& entry = targets_[map_key];
    entry.touched = presents_;
    Target& t = entry;''')
    change('        span_clears_.erase(&t);\n        targets_.erase(map_key);',
           '''        ++failed_targets_;
        if (cap_rt_ == &t) cap_rt_ = nullptr;
        L().binds.valid = false;
        span_clears_.erase(&t);
        targets_.erase(map_key);''')
    change('    std::vector<uint32_t>& pool = depth ? free_dsv_ : free_rtv_;',
           '    L().binds.valid = false;')
    change('    resolved->second.used = presents_;\n    // a block compressed fetch never reads a resolve',
           '    // a block compressed fetch never reads a resolve')
    change('    return fits && !blocks ? &resolved->second : nullptr;',
           '''    if (!fits || blocks) return nullptr;
    // Prepare is the sole writer; workers only read the prepared entry.
    if (OnRenderThread()) resolved->second.used = presents_;
    return &resolved->second;''')
    change('    if (!dst.has_view && free_rtv_.empty()) {\n        if (dst.has_view) free_rtv_.push_back(dst.view);',
           '    if (!dst.has_view && free_rtv_.empty()) {\n        ++failed_resolves_;')
    change('        if (dst.has_view) free_rtv_.push_back(dst.view);\n        resolved_.erase(key);',
           '''        ++failed_resolves_;
        if (dst.has_view) free_rtv_.push_back(dst.view);
        resolved_.erase(key);''')
    # A slot can complete after the title reassigns its physical address.
    # Discard the old copy instead of interpreting it with new dimensions.
    change('    uint32_t row_pitch[kReadSlots] = {};',
           '''    uint32_t row_pitch[kReadSlots] = {};
    uint64_t layout = 0, queued_layout[kReadSlots] = {};
    uint64_t used[kReadSlots] = {};''')
    change('    std::memcpy(cpu_reads_[t.base].fetch, fetch, sizeof(CpuRead::fetch));',
           '''    auto& read = cpu_reads_[t.base];
    const auto old = xenos::DecodeTextureFetch(read.fetch);
    // Keep an in-flight lock if only the sampler or swizzle changes.
    // A -> B -> A reuse is a new allocation even when the last words match.
    if (t.base != old.base || t.format != old.format || t.endian != old.endian ||
        t.width != old.width || t.height != old.height || t.pitch != old.pitch ||
        t.tiled != old.tiled || t.packed_mips != old.packed_mips) ++read.layout;
    std::memcpy(read.fetch, fetch, sizeof(read.fetch));''')
    change('    D3D12_RESOURCE_DESC rd = from.res->GetDesc();',
           '''    if (t.width > from.width || t.height > from.height) return;
    D3D12_RESOURCE_DESC rd = from.res->GetDesc();''')
    change('    read.fence[slot] = fence_value_ + 1;',
           '''    read.queued_layout[slot] = read.layout;
    read.used[slot] = presents_;
    read.fence[slot] = fence_value_ + 1;''')
    change('            read.fence[slot] = 0;',
           '''            read.fence[slot] = 0;
            if (read.layout != read.queued_layout[slot]) continue;''')
    change('void D3D12Backend::RetireTextures(){',
           source(folder / 'residency_resources.inc') + '\nvoid D3D12Backend::RetireTextures(){')
    change('    const bool fewTargets=free_rtv_.size()<64;',
           '    const bool fewTargets=free_rtv_.size()<64 || free_dsv_.size()<16;')
    change('    RetireResolved(fewTargets?kFrames:age);',
           '    RetireSurfaces(low, fewTargets, age);\n    RetireResolved(fewTargets?kFrames:age);')
    change('    if(expired||low)std::erase_if(stream_pages_,', '    std::erase_if(stream_pages_,')
    change('    WaitFence(next.fence);\n    RetireTextures();\n    LandCpuReads();\n    next.alloc->Reset();\n    next.garbage.clear();',
           '''    WaitFence(next.fence);
    next.garbage.clear();
    LandCpuReads();
    RetireTextures();
    ReportResidency();
    next.alloc->Reset();''')

    jobs['gpu/d3d12'] = put('residency_display.cpp', text)
