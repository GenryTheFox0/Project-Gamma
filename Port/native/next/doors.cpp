// Only the keyframe command for a carried EIBruceBreakable reaches this code.
// The title's normal transform, per-part constraints and release stay in place.
#include "cpu/ppc_ops.h"
#include "core/log.h"
#include <cstdlib>

namespace gamma_doors {
namespace {
// 821F05D8 installs 826FBB78's carry controller at +244. The update
// calls its +12 method (826FBC30) to obtain the hand target. 821EEBD0
// releases the controller. No state persists across drops or object reuse.
constexpr uint32_t carryTable = 0x82004070u;
// USA hkpLimitedHingeConstraintData. Its +16 method 825200D8 returns 2,
// the same type checked in the breakable's hinge event pass 82619640.
constexpr uint32_t hingeTable = 0x8204E724u;

bool valid(uint32_t p, uint32_t size) {
    return p >= 0x10000u && !(p & 3u) && p <= UINT32_MAX - (size - 1);
}

bool hinged(const uint8_t* base, uint32_t owner, uint32_t body) {
    if (!valid(owner, 248) || !valid(body, 168)) return false;
    const auto controller = ppc_ld32(base + owner + 244);
    if (!valid(controller, 4) || ppc_ld32(base + controller) != carryTable) return false;

    // Same live arrays as 824F7A90/824F7AA0. A master entry is 48 bytes,
    // a slave entry is one pointer. Removed parts no longer appear here.
    const uint32_t masters = ppc_ld16(base + body + 156);
    const uint32_t slaves = ppc_ld32(base + body + 164);
    if (masters > 32 || slaves > 32 || masters + slaves > 32) return false;
    for (unsigned side = 0; side != 2; ++side) {
        const auto count = side ? slaves : masters;
        if (!count) continue;
        const uint32_t stride = side ? 4 : 48;
        const auto list = ppc_ld32(base + body + (side ? 160 : 152));
        if (!valid(list, count * stride)) continue;
        for (uint32_t i = 0; i != count; ++i) {
            const auto link = ppc_ld32(base + list + i * stride);
            if (!valid(link, 28)) continue;
            if (ppc_ld32(base + link + 20) != body && ppc_ld32(base + link + 24) != body) continue;
            const auto data = ppc_ld32(base + link + 12);
            if (valid(data, 4) && ppc_ld32(base + data) == hingeTable) return true;
        }
    }
    return false;
}

bool requested(const char* key) {
    const char* value = std::getenv(key);
    return value && value[0] == '1' && !value[1];
}
}

double gain(const uint8_t* base, uint32_t owner, uint32_t body, double one, double elapsed) {
    if (!hinged(base, owner, body)) return ppc_single(one / elapsed);

    // 8256C490 turns both position and orientation errors into velocities.
    // The title clears +280 on every command, including frames with zero
    // physics steps. The solver advances in 1/60 s increments (82611610).
    // Use the original two-step response horizon for short frames. One
    // step then removes half the remaining error, two remove all of it.
    // A held pose still converges and the unpowered hinges can swing freely.
    constexpr float horizon = 2.0f / 60.0f;
    const double result = elapsed > 0.0
        ? ppc_single(one / (elapsed < horizon ? horizon : elapsed)) : 0.0;
    static const bool trace = requested("GAMMA_QA_MUTE") && requested("GAMMA_QA_DOORS");
    if (trace) {
        static std::atomic<unsigned> samples{};
        const unsigned n = samples.fetch_add(1, std::memory_order_relaxed) + 1;
        if (n <= 8 || n % 60 == 0)
            LOGR("PC doors: carried hinged body=%08X sample=%u dt=%.6f gain=%.3f->%.3f",
                 body, n, elapsed, elapsed > 0.0 ? one / elapsed : 0.0, result);
    }
    return result;
}
}
