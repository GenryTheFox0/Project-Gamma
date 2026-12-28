// A failed allocation is never inserted into a ring. The caller cancels
// only the unfinished draw or copy and can try again on the next frame.
struct UploadUnavailable {};
struct VertexSplit : UploadUnavailable {};
static std::atomic<uint64_t> stream_rebinds{0};
static std::atomic<uint64_t> upload_fallbacks{0}, upload_failures{0};

UploadChunk MakeChunk(ID3D12Device* dev, uint64_t size) {
    UploadChunk c;
    D3D12_HEAP_PROPERTIES hp{D3D12_HEAP_TYPE_UPLOAD};
    D3D12_RESOURCE_DESC bd = BufferDesc(size);
    D3D12_RANGE no_reads{0, 0};
    if (FAILED(dev->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &bd,
               D3D12_RESOURCE_STATE_GENERIC_READ, nullptr, IID_PPV_ARGS(&c.res))) ||
        !c.res || FAILED(c.res->Map(0, &no_reads, reinterpret_cast<void**>(&c.map))) || !c.map)
        return {};
    c.size = size;
    return c;
}

uint64_t Room(ID3D12Device* dev, UploadChunks& chunks, uint64_t size, uint64_t align, uint64_t chunk_size) {
    if (!size || !align || (align & (align - 1)) || size > UINT32_MAX) throw UploadUnavailable{};
    for (size_t i = chunks.at; i < chunks.list.size(); ++i) {
        const auto& c = chunks.list[i];
        if (!c.res || !c.map || c.used > c.size || align - 1 > UINT64_MAX - c.used) continue;
        const uint64_t o = (c.used + align - 1) & ~(align - 1);
        if (o <= c.size && size <= c.size - o) {
            chunks.at = i;
            return o;
        }
    }
    // Draws ask for a complete draw's space before binding its raw SRV.
    // Retry just that span if a preferred multi-draw allocation cannot fit.
    constexpr uint64_t mask = D3D12_DEFAULT_RESOURCE_PLACEMENT_ALIGNMENT - 1;
    const auto minimum = (size + mask) & ~mask;
    const auto preferred = std::max(minimum, chunk_size);
    auto next = MakeChunk(dev, preferred);
    if (!next.res && preferred != minimum) {
        next = MakeChunk(dev, minimum);
        if (next.res) upload_fallbacks.fetch_add(1, std::memory_order_relaxed);
    }
    if (!next.res) {
        if (!upload_failures.fetch_add(1, std::memory_order_relaxed))
            LOGE("PC residency: upload allocation failed, requested=%llu preferred=%llu", size, preferred);
        throw UploadUnavailable{};
    }
    chunks.list.push_back(std::move(next));
    chunks.at = chunks.list.size() - 1;
    return 0;
}

Alloc Take(UploadChunks& chunks, uint64_t offset, uint64_t size) {
    if (chunks.at >= chunks.list.size()) throw UploadUnavailable{};
    auto& c = chunks.list[chunks.at];
    if (!c.map || !c.res || offset < c.used || offset > c.size || size > c.size - offset)
        throw UploadUnavailable{};
    c.used = offset + size;
    return {c.res.Get(), offset, c.map + offset, c.res->GetGPUVirtualAddress() + offset};
}

// Recycle only after the frame fence. The first owner chunk has a persistent
// CPU-side SRV in copy_heap_; worker rings and texture staging have none.
// A skipped oversized chunk at the front must age even when a later one is hot.
void Recycle(UploadChunks& chunks, bool pinned = false) {
    auto first = chunks.list.begin();
    if (pinned && first != chunks.list.end()) {
        first->used = 0;
        ++first;
    }
    chunks.list.erase(std::remove_if(first, chunks.list.end(), [](UploadChunk& c) {
        c.idle = c.used ? 0u : c.idle + 1u;
        c.used = 0;
        const auto limit = c.size > kUploadSize ? 4u : kChunkIdleTurns;
        return !c.res || !c.map || c.idle > limit;
    }), chunks.list.end());
    chunks.at = 0;
}
