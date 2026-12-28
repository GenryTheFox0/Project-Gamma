// A command list may still read its slice after ExecuteCommandLists returns.
// The owner reserves a complete draw (or an entire worker batch), and only
// the owner may reset the cursors after waiting for all submitted lists.
void D3D12Backend::ReserveViews(uint32_t count) {
    auto& lane = L();
    const auto used = lane.views[frame_ % kFrames];
    if (used <= lane.view_count && count <= lane.view_count - used) return;
    if (!OnRenderThread() || count > lane.view_count) {
        LOGE("PC residency: invalid view request count=%u used=%u limit=%u", count, used, lane.view_count);
        throw UploadUnavailable{};
    }
    ++owner_waits_;
    Submit(true);
}

uint32_t D3D12Backend::AllocViews(uint32_t n) {
    ReserveViews(n);
    auto& lane = L();
    uint32_t& used = lane.views[frame_ % kFrames];
    const uint32_t first = uint32_t(frame_ % kFrames) * kViewsPerFrame + lane.view_base + used;
    used += n;
    lane.peak_views = std::max(lane.peak_views, used);
    return first;
}

// Prepare runs before workers, including the sampler lookups. A heap switch
// can invalidate samplers prepared at the beginning of a batch. Keep the
// already gathered input and rebind those draws serially in original order.
bool D3D12Backend::ReserveBatch(size_t count, size_t lanes) {
    const auto f = frame_ % kFrames;
    const size_t longest = count / lanes + (count % lanes != 0);
    if (longest > kBatchLaneViews / kViewsPerDraw) return false;
    for (size_t i = 0; i < lanes; ++i) {
        const auto& lane = *lanes_[i + 1];
        const size_t draws = (i + 1) * count / lanes - i * count / lanes;
        const auto used = lane.views[f];
        if (used > lane.view_count || draws * kViewsPerDraw > lane.view_count - used) {
            ++batch_waits_;
            Submit(true);
            break;
        }
    }
    return true;
}
