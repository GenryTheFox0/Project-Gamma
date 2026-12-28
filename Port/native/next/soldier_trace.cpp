// Diagnostic-only observation. This code has no access to the register file
// and never writes to the title mapping or calls an animation function.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include "core/log.h"
#include <array>
#include <atomic>
#include <bit>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <xmmintrin.h>

namespace gamma_soldier {
namespace {
bool requested(const char* key) {
    const auto* value = std::getenv(key);
    return value && *value && std::strcmp(value, "0") != 0;
}
const char* eventName(uint32_t site) {
    switch (site) {
    case 0: return "delayed";
    // TRACE SITES
    default: return "unknown";
    }
}
struct Preserve {
    DWORD error = GetLastError();
    unsigned csr = _mm_getcsr();
    ~Preserve() { _mm_setcsr(csr); SetLastError(error); }
};

// Extra links might have been released while an event was being delivered.
// Snapshot only the current process's mapped data, with a bounded traversal.
// A failed optional read never dereferences a stale address or dereferences 0.
template<size_t N> struct Bytes {
    std::array<uint8_t, N> data{};
    bool read(const uint8_t* base, uint64_t address) {
        return address >= 65536 && address <= 0x100000000ull - N &&
               ReadProcessMemory(GetCurrentProcess(), base+address, data.data(), N, nullptr);
    }
    uint32_t word(unsigned offset) const {
        uint32_t value;
        std::memcpy(&value, data.data()+offset, 4);
        return __builtin_bswap32(value);
    }
    double real(unsigned offset) const { return std::bit_cast<float>(word(offset)); }
};
struct Channel {
    uint32_t object = 0, active = 0;
    double weight = 0, target = 0;
    uint32_t fading = 0;
};
Channel find(const uint8_t* base, uint32_t address, uint32_t id) {
    Bytes<28> node;
    for (unsigned depth=0; address && depth<32; ++depth) {
        if (!node.read(base, address)) return {};
        const auto key = node.word(20);
        if (key == id) {
            const auto object = node.word(24);
            Bytes<211> item;
            if (!item.read(base, object) || item.word(72) != id) return {};
            return {object, item.data[210], item.real(100), item.real(120), item.data[204]};
        }
        address = node.word(key > id ? 0 : 4);
    }
    return {};
}

// Read the same selected physical body as 82621FD0. +272 is the position
// sampled in 824A492C while a fully engaged actor is being updated.
uint32_t bodyArray(const uint8_t* base, const Bytes<100>& rig) {
    auto storage = rig.word(92);
    Bytes<4> link;
    if (storage & 1) storage &= ~1u;
    else {
        if (!link.read(base, storage)) return 0;
        storage = link.word(0);
    }
    return storage;
}
uint32_t bodyAt(const uint8_t* base, uint32_t storage, uint32_t index) {
    Bytes<4> link;
    if (!storage || index >= 4096 || !link.read(base, uint64_t(storage) + index*60 + 56)) return 0;
    return link.word(0);
}

// A stationary actor origin can accompany a moving ragdoll. Measure the
// extent of the actual rigid bodies, independent of the upright actor basis.
struct Extent {
    unsigned valid{};
    double minimum[3]{}, maximum[3]{};
    double span(unsigned axis) const { return maximum[axis] - minimum[axis]; }
    void sample(const uint8_t* base, uint32_t storage, uint32_t count) {
        if (!storage || count > 64) return;
        for (unsigned i=0; i<count; ++i) {
            const auto body = bodyAt(base, storage, i);
            Bytes<12> pos;
            if (!body || !pos.read(base, uint64_t(body)+272)) continue;
            const double p[]{pos.real(0), pos.real(4), pos.real(8)};
            if (!std::isfinite(p[0]) || !std::isfinite(p[1]) || !std::isfinite(p[2])) continue;
            for (unsigned k=0; k<3; ++k) {
                if (!valid || p[k] < minimum[k]) minimum[k] = p[k];
                if (!valid || p[k] > maximum[k]) maximum[k] = p[k];
            }
            ++valid;
        }
    }
};

struct Watch { uint32_t actor, id, ticks, flags; };
thread_local Watch records[64]{};
thread_local unsigned nextRecord{};
std::atomic<unsigned> events{};

// Some soldiers stop receiving 824A3FE8 immediately on entry to Dead.
// Check the lifetime of those same objects independently on subsequent
// input polls. A changed owner or recycled controller ends the observation.
struct Later {
    uint64_t since{};
    uint32_t actor{}, vtable{}, component{}, rig{}, manager{}, ticks{}, stage{};
};
constexpr unsigned times[] = {250, 1000, 3000, 8000};
std::mutex lock;
Later pending[32]{};
void arm(Later item) {
    std::lock_guard guard(lock);
    auto* oldest = &pending[0];
    for (auto& entry : pending) {
        if (entry.actor == item.actor) { entry = item; return; }
        if (entry.since < oldest->since) oldest = &entry;
    }
    *oldest = item;
}
void release(const Later& item) {
    std::lock_guard guard(lock);
    for (auto& entry : pending)
        if (entry.actor == item.actor && entry.since == item.since && entry.manager == item.manager)
            entry = {};
}

Watch& state(uint32_t actor, uint32_t id) {
    for (auto& entry : records)
        if (entry.actor == actor && entry.id == id) return entry;
    auto& entry = records[nextRecord++ & 63];
    entry = {actor, id, 0, 0xffffffffu};
    return entry;
}

void trace(const uint8_t* base, uint32_t actor, uint32_t site, uint32_t x, uint32_t y,
           const Later* expected = nullptr) {
    if (events.load(std::memory_order_relaxed) >= 4096) return;
    Bytes<1220> a;
    if (!a.read(base, actor)) {
        if (expected) {
            release(*expected);
            LOGR("PC soldier retired actor=%08X ms=%u reason=unmapped", actor, x);
        }
        return;
    }
    const auto id = a.word(192), health = a.word(1216);
    const auto flags = a.data[976];
    auto& seen = state(actor, id);
    if (site == 0x824A25E8u)
        seen = {actor, id, 0, 0xffffffffu};
    if (site == 0x824A4004u) {
        if (health) { seen.ticks = 0; return; }
        const bool changed = ((flags ^ seen.flags) & 0x60) != 0;
        const auto count = ++seen.ticks;
        seen.flags = flags;
        if (!changed && count != 1 && count != 4 && count != 16 && count != 60 &&
            count != 180 && count != 360 && count != 900) return;
    }
    const auto sequence = 1u + events.fetch_add(1, std::memory_order_relaxed);
    if (sequence > 4096) return;
    Bytes<53> component;
    Bytes<100> rig;
    Bytes<88> manager;
    Bytes<28> head;
    Bytes<12> pos;
    const auto phys = a.word(396);
    const bool gotComponent = component.read(base, phys);
    const auto skeleton = gotComponent ? component.word(4) : 0;
    const bool gotRig = rig.read(base, skeleton);
    const auto anim = gotRig ? rig.word(32) : 0;
    if (expected && (expected->vtable != a.word(0) || health ||
                     expected->component != phys || expected->rig != skeleton || expected->manager != anim)) {
        release(*expected);
        LOGR("PC soldier retired actor=%08X ms=%u vt=%08X hp=%d phys=%08X rig=%08X mgr=%08X",
             actor, x, a.word(0), int32_t(health), phys, skeleton, anim);
        return;
    }
    if (site == 0x8243400cu && !health && anim)
        arm({GetTickCount64(), actor, a.word(0), phys, skeleton, anim, seen.ticks, 0});
    const auto address = site == 0x8249fa24u ? x : anim;
    const bool gotManager = manager.read(base, address);
    const auto root = gotManager ? manager.word(52) : 0;
    const auto main = find(base, root, 0x7ffff800u);
    const auto blend = find(base, root, 0x7ffff801u);
    const auto clip = find(base, root, a.word(376));
    const auto active = gotManager && head.read(base, manager.word(56)) ? head.word(20) : 0;
    const auto storage = gotRig ? bodyArray(base,rig) : 0;
    const auto body = gotRig && rig.word(88) < rig.word(96) ? bodyAt(base, storage, rig.word(88)) : 0;
    const bool validPos = body && pos.read(base, uint64_t(body)+272);
    Extent extent;
    if (site == 0 || site == 0x824A4004u || site == 0x8243400Cu) extent.sample(base, storage, rig.word(96));
    LOGR("PC soldier n=%u %s pc=%08X actor=%08X id=%08X vt=%08X hp=%d t=%u "
         "flags=%02X/%02X/%02X pos=%.3f,%.3f,%.3f up=%.3f "
         "phys=%08X ready=%08X on=%u rig=%08X mgr=%08X body=%08X p=%u:%.3f,%.3f,%.3f "
         "head=%08X rag=%08X/%u/%.4g blend=%08X/%u/%.4g clip=%08X:%08X/%u/%.4g "
         "aux=%08X frame=%u enabled=%u mix=%.4g/%u bodies=%u/%u span=%.3f,%.3f,%.3f data=%08X,%08X",
         sequence, eventName(site), site, actor, id, a.word(0), int32_t(health), seen.ticks,
         unsigned(flags), unsigned(a.data[977]), unsigned(a.data[1209]),
         a.real(80), a.real(84), a.real(88), a.real(52),
         phys, gotComponent ? component.word(44) : 0,
         gotComponent ? unsigned(component.data[52]) : 0, skeleton, anim, body, unsigned(validPos),
         pos.real(0), pos.real(4), pos.real(8), active,
         main.object, main.active, main.weight, blend.object, blend.active, blend.weight,
         a.word(376), clip.object, clip.active, clip.weight, a.word(996),
         manager.word(32), unsigned(manager.data[85]), main.target, main.fading,
         extent.valid, rig.word(96), extent.span(0), extent.span(1), extent.span(2), x, y);
}
} // namespace

extern const bool enabled = requested("GAMMA_QA_MUTE") && requested("GAMMA_QA_SOLDIER");
void sample(const uint8_t* base, uint32_t actor, uint32_t site, uint32_t x, uint32_t y) {
    if (!enabled) return;
    Preserve saved;
    trace(base, actor, site, x, y);
}

void delayed(const uint8_t* base, uint64_t now) {
    if (!enabled) return;
    Preserve saved;
    Later due[32]{};
    unsigned n = 0;
    {
        std::lock_guard guard(lock);
        for (auto& entry : pending) {
            if (!entry.actor || now < entry.since + times[entry.stage]) continue;
            due[n++] = entry;
            if (++entry.stage == std::size(times)) entry = {};
        }
    }
    for (unsigned i=0; i<n; ++i) {
        auto& next = due[i];
        trace(base, next.actor, 0, uint32_t(now - next.since), next.ticks, &next);
    }
}
} // namespace gamma_soldier

namespace gamma_pc {
void SoldierObservations(const uint8_t* base) {
    gamma_soldier::delayed(base, GetTickCount64());
}
}
