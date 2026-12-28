// XDK 6534 ships the material literals in a run list at container + 0x14.
// Snapshot only validated literals. Inputs and host banks stay in guest byte order.
static void ReadMaterialLiterals(uint32_t c, uint32_t base, bool vertex,
                                 uint32_t vsz, uint32_t psz, ShaderEntry& e) {
    const uint32_t at = R32(c + 20);
    if (!at || uint64_t(at)+20 > vsz || !HulkShaderRange(uint64_t(c)+at,20)) return;
    const uint32_t list = c + at;
    const uint32_t size = R32(list+16);
    if (uint64_t(at)+20+size > vsz || !HulkShaderRange(uint64_t(list)+20,size)) return;
    const uint32_t stage = vertex ? 0u : 256u;
    for (uint32_t pos=0; pos+8<=size; pos+=8) {
        const uint32_t ent = list+20+pos;
        const uint32_t reg = R16(ent), words = R16(ent+2), offset = R32(ent+4);
        if (!words) break;
        if (reg < stage || (reg-stage)*4+words > 1024 ||
            uint64_t(offset)+words*4 > psz || !HulkShaderRange(uint64_t(base)+offset,words*4)) {
            LOGR("G3 invalid material literal reg=%u words=%u offset=%u",reg,words,offset);
            e.literals.clear();
            return;
        }
        auto& run = e.literals.emplace_back();
        run.start = reg*16;
        run.bytes.resize(words*4);
        std::memcpy(run.bytes.data(),HostPtr(base+offset),words*4);
    }
    static const bool trace = std::getenv("GAMMA_TRACE_LITERALS") != nullptr;
    if (trace && !e.literals.empty()) {
        auto& run=e.literals.front();
        LOGR("G3 %s %08x literals=%zu c%u bytes=%zu",vertex?"VS":"PS",c,e.literals.size(),run.start/16-stage,run.bytes.size());
    }
}

// ReadShaders holds g_shader_lock. Keep only the literal values across the
// unlocked interval, never ShaderEntry pointers or guest object addresses.
struct MaterialBinding {
    std::array<uint8_t, 512*16> bank;
    std::vector<std::pair<uint32_t,uint32_t>> ranges;
    void append(const ShaderEntry& entry) {
        for (const auto& run:entry.literals) {
            std::memcpy(bank.data()+run.start,run.bytes.data(),run.bytes.size());
            ranges.emplace_back(run.start,uint32_t(run.bytes.size()));
        }
    }
    void apply(uint8_t* to) const {
        for (const auto& [start,size]:ranges)
            std::memcpy(to+start,bank.data()+start,size);
    }
};
thread_local MaterialBinding t_material;
