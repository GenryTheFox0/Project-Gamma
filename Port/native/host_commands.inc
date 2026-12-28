// Native immediate draws. The title still writes the data through its
// 32-bit pointer. Only an explicit EndVertices may submit this allocation.
// The owning renderer snapshots the used vertex/index ranges synchronously
// in ThreadedBackend::Draw -> CopyDraw before RoomFor can reuse the storage.
namespace {
struct InlineDraw {
    Recorded record;
    uint32_t buffer = 0, data = 0, bytes = 0;
    bool open = false;
};
std::unordered_map<uint32_t, InlineDraw> g_inline_draws; // per device, under g_lock

bool InlineOpen(uint32_t dev) {
    const auto it = g_inline_draws.find(dev);
    return it != g_inline_draws.end() && it->second.open;
}

void StartInline(uint32_t dev, const gpu::DrawArgs& draw, uint32_t data, uint32_t bytes, uint32_t stride) {
    auto& slot = g_inline_draws[dev];
    slot.record.Reset();
    slot.buffer = RecordingTo(dev);
    slot.data = data;
    slot.bytes = bytes;
    // Unknown shaders follow Snapshot's existing policy. Keep the allocation
    // writable for the title and never let a failed Begin reuse a stale draw.
    slot.open = Snapshot(dev, draw, data, bytes, stride, slot.record);
    slot.record.draw.fenced = false;
}
} // namespace

extern "C" uint32_t GammaCommitInline(uint32_t dev) {
    // The independent EoR capture backend expects to observe the old
    // end-pointer write before taking ownership. It must not be double-drawn.
    if (::hulk::xex6534::g_host_services.Enabled()) {
        const uint32_t end = R32(dev + kDevVerticesEnd);
        W32(dev + kDevRingWrite, end);
        return end;
    }
    std::lock_guard lock(g_lock);
    auto it = g_inline_draws.find(dev);
    if (it == g_inline_draws.end() || !it->second.open) return 0;
    InlineDraw& slot = it->second;
    slot.open = false;
    auto& record = slot.record;
    const bool indexed = record.draw.indices != nullptr;
    if (slot.buffer) {
        // A recorded list can be replayed after the game reuses the room.
        // Keep its data in that list, never in the pointer passed to Begin.
        KeepUserData(record, slot.data, slot.bytes);
        g_buffers[slot.buffer].Now().Add() = std::move(record);
    } else {
        RunRecorded(Backend(), record, TilingNow(), 0);
    }
    if (g_g3_qa) {
        if (!slot.buffer) g_dbg_draws.fetch_add(1, std::memory_order_relaxed);
        static uint64_t count=0, indexed_count=0, bytes=0;
        bytes+=slot.bytes;
        indexed_count+=indexed;
        if (++count==1 || count%4096==0)
            LOGR("PC GPU: direct EndVertices draws=%llu indexed=%llu vertexBytes=%llu",
                 count,indexed_count,bytes);
    }
    // r11 is volatile and dead at each patched return. The title gets no
    // synthetic DMA pointer and the render order is the PC queue's order.
    return 0;
}
