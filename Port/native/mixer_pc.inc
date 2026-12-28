// Included in the Windows audio client, after the SDK declarations.
namespace kernel {
// Same dispatcher spin word and prior IRQL as the other title threads.
uint8_t TakeDisplayLock(uint32_t key);
void DropDisplayLock(uint32_t key, uint8_t prior);
}
namespace gamma16 { static uint32_t SubmitPacket(uint32_t handle, uint32_t samples); }

namespace gamma_mixer {
using namespace kernel;
constexpr uint32_t graph = 0x8307dd20u;
constexpr uint32_t recorder = 0x82e438a8u;
constexpr uint32_t masterTable = 0x82093590u;
constexpr uint32_t sinkTable = 0x82092848u;
constexpr uint32_t packetBytes = speakers * stride;

struct Guard {
    explicit Guard(uint32_t pcr) {
        if (!R32(graph+4) || R32(graph+8) != pcr) {
            const auto prior = kernel::TakeDisplayLock(graph);
            W32(graph+8, pcr);
            W8(graph+12, prior);
        }
        W32(graph+4, R32(graph+4) + 1);
    }
    Guard(const Guard&) = delete;
    ~Guard() {
        auto depth = R32(graph+4) - 1;
        W32(graph+4, depth);
        if (depth) return;
        auto prior = R8(graph+12);
        W8(graph+12, 0);
        W32(graph+8, 0);
        kernel::DropDisplayLock(graph, prior);
    }
};

inline bool range(uint32_t address, unsigned bytes) {
    if (address < mem::kVirtualBase || uint64_t(address) + bytes > 0x100000000ull) return false;
    for (uint64_t page = address & ~(mem::kPage - 1); page < uint64_t(address)+bytes; page += mem::kPage)
        if (!mem::IsCommitted(uint32_t(page))) return false;
    return true;
}

inline bool qa() {
    static const bool enabled = std::getenv("GAMMA_QA_MUTE") != nullptr;
    return enabled;
}

// 828B05C0 gets adjusted interfaces: the live format starts 12 bytes into
// each view. Limit the native path to standard 48 kHz packets. A different
// layout or partially overlapping stream keeps the title's own implementation.
extern "C" bool GammaPcRoute(uint32_t effect, uint32_t source, uint32_t target, uint32_t pcr) {
    if (!pcr || !range(effect,27) || !range(source,24) || !range(target,24)) return false;
    unsigned mode = R8(effect+26);
    unsigned inputs = R8(source+13), outputs = mode == 1 ? R8(effect+25) : R8(target+13);
    if (mode > 1 || !inputs || !outputs || inputs > speakers || outputs > speakers ||
        R32(source+16) != 48000 || R32(target+16) != 48000 ||
        (mode == 1 && (R32(target+8) != 48000 || outputs > R8(target+5)))) return false;
    uint32_t in = R32(source+20), out = R32(target+20);
    if (((in | out) & 15u) || !range(in, inputs*stride) || !range(out, outputs*stride)) return false;
    if (in != out && uint64_t(in) < uint64_t(out) + outputs*stride &&
        uint64_t(out) < uint64_t(in) + inputs*stride) return false;
    {
        Guard lock(pcr);
        const unsigned count = R8(effect+16);
        const uint32_t routes = R32(effect+20);
        if (count && !range(routes, count * 12)) return false;
        // The title's bulk-copy path presumes distinct storage and preclears
        // cache lines. Leave that unusual alias case entirely to its owner.
        if (!count && mode && source != target && in == out) return false;
        if (mode == 1) W8(target+13, uint8_t(outputs));
        const bool tiled = !mode && inputs == speakers && outputs == speakers &&
                           count == speakers*speakers && in != out && in < 0xA0000000u && out < 0xA0000000u;
        if (tiled) surround({g_base+in, inputs}, {g_base+out, outputs}, g_base+routes);
        else route({g_base + in, inputs}, {g_base + out, outputs}, count ? g_base + routes : nullptr,
                   count, mode != 0, source == target);
        if (qa()) {
            static std::atomic_flag first[3]{};
            if (!first[tiled ? 2 : mode].test_and_set())
                LOGR("GAMMA PC channel matrix: %u->%u routes=%u replace=%u tiled=%d", inputs, outputs, count, mode, int(tiled));
        }
    }
    return true;
}

// 828BBA18 swaps the pending and active lists under one recursive lock.
// The voice/effect jobs themselves still own their persistent decoder state.
inline void swapLists(uint32_t mixer, uint32_t pcr) {
    Guard lock(pcr);
    auto flip = [](uint32_t group) {
        auto front = R32(group+36), back = R32(group+40);
        W32(group+36, back);
        W32(group+40, front);
    };
    flip(mixer+80);
    const unsigned count = R8(mixer+128);
    const auto groups = R32(mixer+124);
    for (unsigned i = 0; i < count; ++i) flip(groups + 44*i);
}

// 828AF370 normally builds a descriptor on a guest stack, calls the optional
// capture tap and invokes import 295. Keep the tap on its original path when
// enabled. Both driver entry points now converge before queue ownership checks,
// movie replacement, speaker routing, volume and headroom.
extern "C" bool GammaPcSubmit(uint32_t sink, uint32_t view, uint32_t* result) {
    if (!sink || !view || R32(sink) != sinkTable || R32(recorder) != packetBytes) return false;
    *result = gamma16::SubmitPacket(R32(sink+24), R32(view+20));
    if (qa()) {
        static std::atomic_flag first{};
        if (!first.test_and_set()) LOGR("GAMMA PC sink: Windows submit result=%08X", *result);
    }
    return true;
}

// 828DD508 -> 828DED58 -> 828DD1E8. Only bypass the chain when there is no
// active processor, callback, deferred stop or capture. A return of false
// always precedes submission, so fallback can never enqueue the packet twice.
inline bool master(uint32_t bus, uint32_t& result) {
    if (R32(bus) != masterTable || R32(bus+44) || (R8(bus+61)&4u)) return false;
    const auto count = R8(bus+60);
    const auto effects = R32(bus+36);
    for (unsigned i = 0; i < count; ++i)
        if (R8(effects+8*i+5) & 1u) return false;
    const auto view = R32(bus+32);
    if (!view || R8(view+5) != speakers || R8(view+13) != speakers ||
        R32(view+8) != 48000 || R32(view+16) != 48000) return false;
    if (!GammaPcSubmit(R32(bus+68), view, &result)) return false;
    // As in 828B3450(flags=3), reuse the accumulation area only AFTER the
    // Windows ring owns the completed frame. Failed submissions retain it.
    if (int32_t(result) >= 0) std::memset(g_base + R32(view+20), 0, packetBytes);
    if (qa()) {
        static std::atomic_flag first{};
        if (!first.test_and_set()) LOGR("GAMMA PC master: 256 frames, 6 channels at 48000 Hz");
    }
    return true;
}
} // namespace gamma_mixer
