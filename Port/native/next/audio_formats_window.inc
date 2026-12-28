// The voice manager has already resolved the active packet. Preserve that
// exact selection until this packet is consumed. Never cache it across a
// handoff or a title callback, both of which may replace the source.
struct PacketInput {
    uint32_t origin, end, cursor;

    const uint8_t* window(unsigned framesWanted,uint32_t destination) const {
        if (cursor>=end) return nullptr;
        const uint64_t first=uint64_t(origin)+uint64_t(cursor)*12;
        const unsigned bytes=std::min(end-cursor,framesWanted+1)*12;
        if (first>UINT32_MAX || !range(uint32_t(first),bytes) ||
            (first<uint64_t(destination)+packetBytes && uint64_t(destination)<first+bytes)) return nullptr;
        return g_base+first;
    }
};
