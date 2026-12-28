// Voice processors in the USA graph have a pointer, enable bit and direction
// flags per eight-byte slot. DSPs retain ownership of their history between
// frames. The host resolves the buffers and sends in the original order.
namespace gamma_mixer {
namespace {
template<class Invoke>
uint32_t process(uint32_t effect, uint32_t input, uint32_t output, uint32_t pcr, Invoke& invoke) {
    const uint32_t fn = R32(R32(effect) + 24);
    if (fn == 0x828B05C0u && GammaPcRoute(effect,input,output,pcr)) return 0;
    if (qa()) {
        static std::atomic_uint seen[16]{};
        for (auto& item : seen) {
            unsigned unused = 0;
            if (item.compare_exchange_strong(unused, fn)) {
                LOGR("GAMMA PC dynamic DSP: %08X, input=%d output=%d", fn, int(input!=0), int(output!=0));
                break;
            }
            if (unused == fn) break;
        }
    }
    return invoke(fn, {effect,input,output});
}

template<class Invoke>
bool runProcessor(uint32_t entry, uint32_t slot, uint32_t pcr, Invoke& invoke, uint32_t& result) {
    if (!(R8(entry+5) & 1u)) { result = 0; return true; }
    const auto flags = R8(entry+6);
    uint32_t input = 0, output = 0;
    if ((flags & 6u) == 6u) {
        const uint32_t mixer = R32(0x8307dd90u);
        const unsigned lane = R8(pcr+268);
        if (!mixer || lane >= 6) return false;
        const auto banks = mixer + 12 + lane*8;
        input = R32(slot);
        output = input && input == R32(banks) ? R32(banks+4) : R32(banks);
        W32(slot,output);
    } else if (flags & 3u) input = R32(slot);
    else if (flags & 4u) output = R32(slot);
    else return false; // unknown direction: let the original entry handle it
    result = process(R32(entry),input,output,pcr,invoke);
    return true;
}

template<class Invoke>
uint32_t effects(uint32_t voice, uint32_t slot, uint32_t pcr, bool withSends, Invoke invoke) {
    uint32_t result = 0;
    for (unsigned i=0; i<R8(voice+60); ++i) {
        const auto entry = R32(voice+36)+8*i;
        if (!runProcessor(entry,slot,pcr,invoke,result))
            result = invoke(0x828DF4B0u, {voice,entry,slot});
        if (int32_t(result)<0) return result;
    }
    if (!withSends) return result;
    const auto count = R8(voice+69);
    if (count && qa()) {
        static std::atomic_flag first{};
        if (!first.test_and_set())
            LOGR("GAMMA PC effect sends: processors=%u, destinations=%u", unsigned(R8(voice+60)), unsigned(count));
    }
    for (unsigned i=0; i<R8(voice+69); ++i) {
        const uint32_t destination = R32(R32(voice+72)+12*i);
        const uint32_t getter = R32(R32(destination)+72);
        uint32_t output;
        if (getter == 0x828C0498u) output = R32(destination+32);
        else if (getter == 0x828BEE80u && R8(pcr+268)<6)
            output = R32(R32(0x8307dd90u)+12+R8(pcr+268)*8);
        else output = invoke(getter, {destination});
        const auto effect = R32(R32(voice+72)+12*i+4);
        result = process(effect,R32(slot),output,pcr,invoke);
        if (int32_t(result)<0) break;
    }
    return result;
}
} // namespace
} // namespace gamma_mixer
