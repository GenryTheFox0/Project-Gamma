// Common one-send voice recovered from the running Beta 4 graph. An active
// source, its only send and the master bus are dispatched without a temporary
// guest frame or a virtual-call trampoline. The existing views remain coherent
// for the game's control thread and for custom DSPs joining the next block.
namespace gamma_mixer {
template<class Invoke, class Loop>
bool directVoice(uint32_t mixer, uint32_t voice, uint32_t pcr, Invoke invoke, Loop loop, uint32_t& result) {
    // 828DED58 calls any title hook before processing. Never skip one, nor a
    // deferred stop, changed category, extra effect or alternative send.
    if (R32(voice) != 0x82092D30u || R32(voice+44) || R8(voice+60) || (R8(voice+61)&4u) ||
        R8(voice+69)!=1 || R32(mixer+140) || !(R8(voice+81)&1u) || (R8(voice+82)&7u)!=4)
        return false;
    const uint32_t engine=R32(voice+76), send=R32(voice+72), bus=R32(mixer+64);
    if (!engine || !send || !bus || R32(engine)!=0x82092C58u || R32(send)!=bus ||
        R32(bus)!=masterTable || !R32(send+4) || R32(R32(R32(send+4))+24)!=0x828B05C0u) return false;
    const auto lane=R8(pcr+268);
    if (lane>=6) return false;
    const auto view=R32(mixer+12+lane*8);
    // A one-shot packet may invoke title code that replaces the send list.
    // Its outer callback must keep ownership of the voice during completion.
    if (!pcm::stream(engine,view,pcr,invoke,loop,true)) return false;
    // The source is now consumed. If the matrix needs an uncommon format,
    // only the matrix falls back. Never replay the voice.
    result=process(R32(send+4),view,R32(bus+32),pcr,invoke);
    if (int32_t(result)<0) return true;
    // 828B8B00 returns one status byte from the source engine.
    AtomicAdd32(0x8307dda0u,1);
    result=0;
    if (!(R8(engine+172)&1u) && !(R8(voice+61)&4u)) result=invoke(0x828DF7E8u,{voice,0});
    if (qa()) {
        static std::atomic_flag first{};
        if (!first.test_and_set()) LOGR("GAMMA PC direct voice: PCM16 -> 5.1 matrix -> master");
    }
    return true;
}

// 828C0920 snapshots seven counters. With a registered title profiler the
// original callback still gets its timestamp and payload, before publication.
inline bool publishCounters() {
    const auto profiler=R32(0x831009f8u);
    if (!profiler || !range(profiler,4) || R32(profiler)) return false;
    constexpr uint32_t counters=0x8307dd98u;
    for (unsigned i=0;i<28;i+=4) {
        const uint32_t value=R32(counters+i);
        W32(counters+i,0);
        W32(counters+28+i,value);
    }
    if (qa()) {
        static std::atomic_flag first{};
        if (!first.test_and_set()) LOGR("GAMMA PC voice counters: Windows snapshot");
    }
    return true;
}
} // namespace gamma_mixer
