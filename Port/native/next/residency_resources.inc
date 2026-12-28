// No recording thread is active here, and all resources older than the
// in-flight window are complete. Keep the CPU lock registration but return
// idle staging buffers. Active slots must survive until LandCpuReads.
void D3D12Backend::RetireSurfaces(bool low, bool fewTargets, uint64_t age) {
    for (auto& [base, read] : cpu_reads_) {
        for (uint32_t slot = 0; slot < kReadSlots; ++slot) {
            if (read.buffer[slot] && !read.fence[slot] && read.used[slot] < presents_ &&
                presents_ - read.used[slot] > std::min<uint64_t>(age, 120)) {
                read.buffer[slot].Reset();
                ++readback_retired_;
            }
        }
    }

    // Extensions may keep pointers to targets. The native renderer only
    // retains them in span_clears_ and cap_rt_ once a frame has finished.
    if (ext_ || cap_ || (!low && !fewTargets && targets_.size() < 96)) return;
    const auto expire = fewTargets ? uint64_t(kFrames) : age;
    bool cleaned = false;
    for (auto it = targets_.begin(); it != targets_.end();) {
        auto& target = it->second;
        if (target.touched >= presents_ || presents_ - target.touched <= expire ||
            presents_ - target.touched <= kFrames || &target == cap_rt_) {
            ++it;
            continue;
        }
        if (!cleaned) {
            cleaned = true;
            Unbind();
            targets_prepared_ = false;
        }
        span_clears_.erase(&target);
        (target.depth ? free_dsv_ : free_rtv_).push_back(target.view);
        it = targets_.erase(it);
        ++targets_retired_;
    }
}

// Read only on the owner between batches. Keep diagnostics off in play and
// report both retained memory and peak per-lane descriptor usage during QA.
void D3D12Backend::ReportResidency() {
    static const bool trace = std::getenv("GAMMA_QA_MUTE") != nullptr;
    if (!trace || (presents_ != 1 && presents_ % 600)) return;
    uint64_t mapped = 0, readback = 0, placed = 0, committed = 0;
    uint32_t worker_peak = 0;
    auto count = [&](const UploadChunks& ring) {
        for (const auto& c : ring.list) mapped += c.size;
    };
    for (const auto& lane : lanes_) {
        for (const auto& ring : lane->rings) count(ring);
        if (lane != lanes_.front()) worker_peak = std::max(worker_peak, lane->peak_views);
    }
    for (const auto& f : frames_) count(f.texels);
    for (const auto& [key, read] : cpu_reads_)
        for (const auto& r : read.buffer) if (r) readback += r->GetDesc().Width;
    for (const auto& page : stream_pages_) placed += page->alloc.used;
    for (const auto& [key, tex] : textures_) if (!tex.page && tex.res) {
        const auto desc = tex.res->GetDesc();
        const auto n = dev_->GetResourceAllocationInfo(0, 1, &desc).SizeInBytes;
        if (n != UINT64_MAX) committed += n;
    }
    DXGI_QUERY_VIDEO_MEMORY_INFO info{};
    if (video_adapter_) video_adapter_->QueryVideoMemoryInfo(0, DXGI_MEMORY_SEGMENT_GROUP_LOCAL, &info);
    LOGR("PC residency: frame=%llu usedMiB=%llu budgetMiB=%llu uploadMiB=%llu readbackMiB=%llu "
         "textures=%zu placedMiB=%llu pagesMiB=%llu committedMiB=%llu targets=%zu resolves=%zu spares=%zu "
         "rtvFree=%zu dsvFree=%zu peakOwner=%u peakWorker=%u ownerWaits=%llu batchWaits=%llu "
         "serialBatches=%llu retiredTargets=%llu retiredReads=%llu compactUploads=%llu failedUploads=%llu "
         "failedTargets=%llu failedResolves=%llu failedTextures=%llu streamRebinds=%llu",
         presents_, info.CurrentUsage >> 20, info.Budget >> 20, mapped >> 20, readback >> 20,
         textures_.size(), placed >> 20, (stream_pages_.size() * gamma4::PagePool::capacity) >> 20,
         committed >> 20, targets_.size(), resolved_.size(), spare_resolved_.size(),
         free_rtv_.size(), free_dsv_.size(), lanes_.front()->peak_views, worker_peak, owner_waits_, batch_waits_,
         serial_batches_, targets_retired_, readback_retired_, upload_fallbacks.load(), upload_failures.load(),
         failed_targets_, failed_resolves_, failed_textures_, stream_rebinds.load());
}
