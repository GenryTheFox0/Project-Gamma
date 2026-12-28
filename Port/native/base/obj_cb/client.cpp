#include <cstdlib>
#include <chrono>
#include <memory>
#include <mutex>
#include <thread>
#include "audio/xaudio2.h"
#include "kernel/exports.h"
#include "pcm.h"

namespace gamma16 {
using namespace kernel;

namespace {
static_assert(kChannels == audio::kChannels && audio::kOutputRate == 48000);
constexpr uint32_t kInvalid = 0x80070057u;
constexpr uint32_t kUnavailable = 0x80004005u;
constexpr uint32_t kQueue = 4;
bool mapped(uint32_t addr, uint32_t bytes) {
    if (!addr || bytes > UINT32_MAX-addr) return false;
    for (uint32_t va=addr; va<addr+bytes; ) {
        if (!mem::IsCommitted(va)) return false;
        uint32_t step = mem::kPage - (va & (mem::kPage-1u));
        if (step >= addr+bytes-va) break;
        va += step;
    }
    return true;
}

struct Client {
    std::recursive_mutex invoke;
    bool live = true;
    uint32_t callback, wrapper, id, packets = 0;
    bool nonzero = false;
    ~Client() { if (wrapper) mem::FreeSystem(wrapper); }
};
std::mutex registry;
std::shared_ptr<Client> registered;

std::shared_ptr<Client> find(uint32_t handle) {
    std::lock_guard lock(registry);
    return registered && registered->id == handle ? registered : nullptr;
}

void Pump(PPCContext& ctx, std::shared_ptr<Client> client) {
    using namespace std::chrono_literals;
    for (;;) {
        bool next = false;
        {
            std::lock_guard lock(client->invoke);
            if (!client->live) return;
            if (audio::QueuedBuffers() < kQueue) {
                uint32_t before = client->packets;
                CallGuest(ctx,client->callback,{client->wrapper});
                next = client->packets != before;
            }
        }
        // The title can submit asynchronously. Avoid hot polling while the
        // host drains a full queue or the client is still preparing its PCM.
        if (!next) std::this_thread::sleep_for(1ms);
    }
}
} // namespace

KERNEL_EXPORT(0x1F3, XAudioRegisterRenderDriverClient) {
    uint32_t pair = a[0], out = a[1];
    if (!mapped(pair,8) || !mapped(out,4)) return kInvalid;
    uint32_t callback = R32(pair), data = R32(pair+4);
    if (!callback || (callback&3u) || !mapped(callback,4)) return kInvalid;
    std::lock_guard lock(registry);
    if (registered || !audio::OpenOutput()) return kUnavailable;
    auto c = std::make_shared<Client>();
    c->callback = callback;
    c->wrapper = mem::AllocSystem(4);
    if (!c->wrapper) return kUnavailable;
    W32(c->wrapper,data);
    static uint16_t generation = 0;
    c->id = 0x41550000u | ++generation;
    registered = c;
    W32(out,c->id);
    LOGR("GAMMA Native16: XAudio client %08X callback %08X data %08X",c->id,callback,data);
    StartHostThread("Native16 PCM",[c](PPCContext& thread){ Pump(thread,c); });
    return kSuccess;
}

KERNEL_EXPORT(0x1F4, XAudioUnregisterRenderDriverClient) {
    auto c = find(a[0]);
    if (!c) return kInvalid;
    std::lock_guard lock(c->invoke);
    if (!c->live) return kInvalid;
    c->live = false;
    std::lock_guard owner(registry);
    registered.reset();
    LOGR("GAMMA Native16: client %08X stopped after %u packets",c->id,c->packets);
    return kSuccess;
}

KERNEL_EXPORT(0x1F5, XAudioSubmitRenderDriverFrame) {
    auto c = find(a[0]);
    uint32_t samples = a[1];
    if (!c || !mapped(samples,sizeof(Pcm))) return kInvalid;
    std::lock_guard lock(c->invoke);
    if (!c->live || audio::QueuedBuffers() >= 15) return kUnavailable;
    Pcm pcm;
    const float peak = ConvertPcm([samples](unsigned offset){return R32(samples+offset);},pcm);
    static float s_max_peak = 0.0f;
    static unsigned s_over_logs = 0;
    const bool new_max = peak > s_max_peak;
    if (new_max) s_max_peak = peak;
    if (std::getenv("GAMMA_QA_MUTE")) pcm.fill(0.0f);
    audio::Submit(pcm.data(),kFrames);
    ++c->packets;
    if (peak > 1.25f && (s_over_logs < 25 || new_max)) {
        ++s_over_logs;
        float cp[kChannels] = {};
        unsigned best_c = 0;
        for (unsigned ch=0; ch<kChannels; ++ch) {
            for (unsigned n=0; n<kFrames; ++n) {
                float v = std::bit_cast<float>(R32(samples+(ch*kFrames+n)*4));
                if (std::isfinite(v)) cp[ch] = std::max(cp[ch], std::abs(v));
            }
            if (cp[ch] > cp[best_c]) best_c = ch;
        }
        float b0 = std::bit_cast<float>(R32(samples+(best_c*kFrames+0)*4));
        float b1 = std::bit_cast<float>(R32(samples+(best_c*kFrames+1)*4));
        float b2 = std::bit_cast<float>(R32(samples+(best_c*kFrames+2)*4));
        float b3 = std::bit_cast<float>(R32(samples+(best_c*kFrames+3)*4));
        LOGR("GAMMA PCM_OVER pkt=%u peak=%.6f max=%.6f addr=%08X ch=[%.3f,%.3f,%.3f,%.3f,%.3f,%.3f] best=%u s=[%.4f,%.4f,%.4f,%.4f] q=%u",
             c->packets, peak, s_max_peak, samples, cp[0], cp[1], cp[2], cp[3], cp[4], cp[5], best_c, b0, b1, b2, b3, audio::QueuedBuffers());
    }
    if (c->packets == 1 || c->packets == 32 || c->packets == 512 || (c->packets % 400) == 0 || (peak>0 && !c->nonzero)) {
        LOGR("GAMMA Native16: PCM packet %u, peak %.6f, max_peak %.6f, muted=%d, addr=%08X, q=%u",c->packets,peak,s_max_peak,std::getenv("GAMMA_QA_MUTE")?1:0,samples,audio::QueuedBuffers());
    }
    c->nonzero |= peak>0;
    return kSuccess;
}

// This client has fixed unity category gains. No category changes are pending.
KERNEL_EXPORT(0x1F7, XAudioGetVoiceCategoryVolumeChangeMask) {
    if (!find(a[0]) || !mapped(a[1],4)) return kInvalid;
    W32(a[1],0);
    return kSuccess;
}

KERNEL_EXPORT(0x1F8, XAudioGetVoiceCategoryVolume) {
    if (!mapped(a[1],4)) return kInvalid;
    W32(a[1],std::bit_cast<uint32_t>(1.0f));
    return kSuccess;
}

} // namespace gamma16
