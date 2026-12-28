// Included in the same TU as Context and the installed XMA decoder.
namespace kernel {
namespace {
uint8_t* pcmWindow(uint32_t address,unsigned length) {
    if (address<mem::kVirtualBase || !length || uint64_t(address)+length>0x100000000ull) return nullptr;
    for (uint64_t page=address&~(mem::kPage-1);page<uint64_t(address)+length;page+=mem::kPage)
        if (!mem::IsCommitted(uint32_t(page))) return nullptr;
    return g_base+address;
}
bool pcmDisjoint(uint32_t a,unsigned an,uint32_t b,unsigned bn) {
    if (a>=mem::kPhysical64k && b>=mem::kPhysical64k) {
        a%=mem::kPhysicalSize;
        b%=mem::kPhysicalSize;
        if (uint64_t(a)+an>mem::kPhysicalSize || uint64_t(b)+bn>mem::kPhysicalSize) return false;
    }
    return uint64_t(a)+an<=b || uint64_t(b)+bn<=a;
}
inline uint8_t* pcmOutput(const Context& c) {
    static_assert(kBlockBytes==gamma_formats::blockBytes && kSubframeSamples==128);
    if ((c.channels!=1 && c.channels!=2) || c.blocks<=c.channels || c.blocks>256 ||
        c.write>=c.blocks || c.read>=c.blocks || !c.output_valid) return nullptr;
    return pcmWindow(c.output,c.blocks*kBlockBytes);
}
} // namespace

// 827A9D88 follows XMADisableContext. The normal four queries all take
// g_lock and Run() immediately returns for that same disabled context.
// Outside this fixed eight-block mode, leave all four calls to the driver.
extern "C" bool GammaXmaPositions(uint32_t handle,uint64_t* input,uint64_t* read,
                                   uint64_t* write,uint64_t* valid) {
    {
        std::lock_guard lock(g_lock);
        const auto* c=Find(handle);
        if (!c || c->enabled || !c->decoder || c->blocks!=8 || c->read>=8 || c->write>=8) return false;
        *input=(c->packet*kPacketBits+c->bit)&0x03ffffffu;
        *read=c->read;
        *write=c->write;
        *valid=c->output_valid?1u:0u;
    }
    if (std::getenv("GAMMA_QA_MUTE")) {
        static std::atomic_flag first{};
        if (!first.test_and_set()) LOGR("GAMMA PC XMA: paused ring snapshot");
    }
    return true;
}

// 827AAC40. Resolve both ranges once for this specific refill. A stream
// callback may replace either buffer on the very next call.
extern "C" bool GammaXmaCopyLane(uint32_t streams,uint32_t lane,uint32_t owner,
                                 uint32_t destination,uint32_t position,uint32_t length) {
    using namespace gamma_formats;
    if (!streams || streams>3 || lane>=streams || !length || length>ringBytes ||
        position>=ringBytes || ((position|length)&(blockBytes-1))) return false;
    // The title uses a separate linear staging branch for multistream wrap.
    // Leave that operation entirely with its original owner.
    if (streams>1 && position+length>ringBytes) return false;
    const unsigned span=streams==1?length:(length-4)*streams+4*(lane+1);
    const auto* descriptors=pcmWindow(owner,36+4*streams);
    if (!descriptors || !pcmDisjoint(destination,span,owner,36+4*streams)) return false;
    const auto address=ppc_ld32(descriptors+36+4*lane);
    if (!pcmDisjoint(address,ringBytes,destination,span)) return false;
    const auto* ring=pcmWindow(address,ringBytes);
    auto* out=pcmWindow(destination,span);
    if (!ring || !out) return false;
    copyLane(out,ring,streams,lane,position,length);
    if (std::getenv("GAMMA_QA_MUTE")) {
        static std::atomic_flag first[3]{};
        if (!first[streams-1].test_and_set()) LOGR("GAMMA PC XMA: %u stream(s), native PCM read",streams);
    }
    return true;
}
} // namespace kernel
