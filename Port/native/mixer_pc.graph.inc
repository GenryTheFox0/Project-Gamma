// Native scheduling for the single Windows voice worker. The list links,
// current voice and notification cursors remain visible to the title. No
// guest lock calls, cross-worker barriers or temporary guest arrays here.
namespace gamma_mixer {
namespace {
template<class Invoke>
void notifications(uint32_t mixer, uint32_t pcr, unsigned phase, Invoke& invoke) {
    uint32_t next = mixer + 168 + phase*64;
    const uint32_t end = next + 64;
    for (;;) {
        uint32_t slot = 0;
        {
            Guard lock(pcr);
            while (next < end) {
                slot = next;
                next += 8;
                W32(mixer+296, slot);
                if (R32(slot)) break;
                slot = 0;
            }
            if (!slot) { W32(mixer+296, 0); return; }
        }
        // The callback may change the next notification. Do not copy a
        // snapshot or keep the graph locked across title code.
        invoke(R32(slot), R32(slot+4));
    }
}

template<class Invoke>
void processList(uint32_t mixer, uint32_t pcr, unsigned lane, uint32_t group, Invoke& invoke) {
    const auto current = mixer + 144 + lane*4;
    for (;;) {
        uint32_t voice;
        {
            Guard lock(pcr);
            auto head = R32(group+36);
            auto link = R32(head);
            voice = link - R32(head+8);
            if (link == head || !voice) break;
            const auto next = R32(link);
            if (next != link) {
                const auto prev = R32(link+4);
                W32(next+4, prev);
                W32(prev, next);
                W32(link+4, link);
                W32(link, link);
            }
            auto finished = R32(group+40);
            auto dest = voice + R32(finished+8);
            auto tail = R32(finished+4);
            W32(dest, finished);
            W32(dest+4, tail);
            W32(finished+4, dest);
            W32(tail, dest);
            W32(current, voice);
        }
        auto status = invoke(R32(R32(voice)+68), voice);
        if (int32_t(status) >= 0) AtomicAdd32(0x8307dd98u, 1);
    }
    W32(current, 0);
}
} // namespace

// 828BBB88. The single active participant always completes its own barriers.
// Outside that configuration the original multi-worker implementation owns
// all synchronization. Never fall back after dispatching a voice.
template<class Invoke, class Volume>
bool runGraph(uint32_t mixer, uint32_t pcr, Invoke invoke, Volume volume) {
    const auto workers = R32(mixer+304);
    const auto lane = R8(pcr+268);
    if (workers > 1 || lane >= 6 || R32(0x8307dd90u) != mixer || !R32(mixer+64)) return false;
    if (workers && (!R32(mixer+308+lane*4) || R64(mixer+356) || R64(mixer+364))) return false;
    notifications(mixer,pcr,0,invoke);
    volume(R32(R32(R32(mixer+64)+68)+24), mixer);
    processList(mixer,pcr,lane,mixer+80,invoke);
    for (unsigned i=0; i<R8(mixer+128); ++i)
        processList(mixer,pcr,lane,R32(mixer+124)+i*44,invoke);
    W32(mixer+140, 0);
    notifications(mixer,pcr,1,invoke);
    if (qa()) {
        static std::atomic_flag first{};
        if (!first.test_and_set())
            LOGR("GAMMA PC voice graph: lane=%u, groups=%u", unsigned(lane), 1u+R8(mixer+128));
    }
    return true;
}
} // namespace gamma_mixer
