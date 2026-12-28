// The active USA source selected 828DAFF8, signed 16-bit 5.1 at 48 kHz.
// The native path handles a 1:1 clock, including the carried sample between
// two adjacent source blocks. Other rates retain their pitch/resample code.
namespace gamma_mixer {
namespace pcm {
inline float read16(const uint8_t* src) {
    uint16_t bits;
    std::memcpy(&bits,src,2);
    return int16_t(__builtin_bswap16(bits)) * (1.f/32768.f);
}
template<unsigned Channel, unsigned Part>
inline __m128i gather(__m128i packet) {
    // Four frames occupy three 16-byte reads. Pick the two bytes of each
    // channel from its packet and put them directly into signed x86 words.
    static constexpr auto mask = [] {
        std::array<uint8_t,16> indices{};
        indices.fill(0x80);
        for (unsigned n=0; n<4; ++n) {
            unsigned byte = 12*n + Channel*2;
            if (byte/16 != Part) continue;
            indices[2*n] = uint8_t(byte%16 + 1);
            indices[2*n+1] = uint8_t(byte%16);
        }
        return indices;
    }();
    return _mm_shuffle_epi8(packet,std::bit_cast<__m128i>(mask));
}
template<unsigned Channel>
inline void lane(__m128i a, __m128i b, __m128i c, __m128 gain, const uint8_t* next, uint8_t* output) {
    auto words = _mm_or_si128(gather<Channel,0>(a),_mm_or_si128(gather<Channel,1>(b),gather<Channel,2>(c)));
    auto normalized = _mm_mul_ps(_mm_cvtepi32_ps(_mm_cvtepi16_epi32(words)),_mm_set1_ps(1.f/32768.f));
    auto scaled = _mm_mul_ps(normalized,gain);
    if (_mm_movemask_ps(_mm_cmple_ps(gain,_mm_setzero_ps()))) {
        // Even at unit rate the interpolation term sets the sign of a zero
        // at the beginning of a fade. Keep it bit exact for nonpositive gains.
        const auto following = _mm_setr_ps(normalized[1],normalized[2],normalized[3],read16(next+Channel*2));
        const auto correction = _mm_mul_ps(_mm_sub_ps(following,normalized),_mm_mul_ps(_mm_setzero_ps(),gain));
        scaled = _mm_add_ps(scaled,correction);
    }
    write(output+Channel*stride, scaled);
}
inline void four(const uint8_t* src, uint8_t* dst, __m128 gain) {
    auto a = _mm_loadu_si128(reinterpret_cast<const __m128i*>(src));
    auto b = _mm_loadu_si128(reinterpret_cast<const __m128i*>(src+16));
    auto c = _mm_loadu_si128(reinterpret_cast<const __m128i*>(src+32));
    lane<0>(a,b,c,gain,src+48,dst); lane<1>(a,b,c,gain,src+48,dst); lane<2>(a,b,c,gain,src+48,dst);
    lane<3>(a,b,c,gain,src+48,dst); lane<4>(a,b,c,gain,src+48,dst); lane<5>(a,b,c,gain,src+48,dst);
}

inline bool process(uint32_t state, uint32_t& consumed) {
    if (!range(state,88) || R32(state+76)!=0x828daff8u || R32(state+80) ||
        R8(state+12)!=1 || R8(state+13)!=speakers || R32(state+16)!=48000 ||
        R32(state+32)!=48000 || R32(state+44)!=0x3f800000u) return false;
    auto cursor=R32(state+8), end=R32(state+4);
    auto start=R32(state+28), limit=R32(state+24);
    const uint32_t fraction=R32(state+48);
    if (cursor>=end || start>=limit || limit>frames || (fraction && fraction!=0xbf800000u)) return false;
    const unsigned available=end-cursor, space=limit-start;
    const uint64_t address=uint64_t(R32(state))+uint64_t(cursor)*12;
    auto out=R32(state+20);
    const unsigned bytes=std::min(available,space+1)*12;
    if (address>UINT32_MAX || !range(uint32_t(address),bytes) || !range(out,packetBytes) ||
        (address < uint64_t(out)+packetBytes && uint64_t(out) < address+bytes)) return false;
    const auto* src=g_base+address;
    auto* dst=g_base+out+4*start;
    auto gain=readGain(g_base+state+36);
    const auto goal=readGain(g_base+state+40);
    const bool bulk=!fraction && !(space&7u) && !((out+start*4)&15u) && available>space+1;
    unsigned written=0;
    consumed=0;
    if (bulk) {
        const auto delta=(goal-gain)/float(space);
        auto lo=mix(_mm_set1_ps(delta),_mm_setr_ps(0,1,2,3),_mm_set1_ps(gain));
        auto hi=mix(_mm_set1_ps(delta),_mm_setr_ps(4,5,6,7),_mm_set1_ps(gain));
        const auto advance=_mm_set1_ps(8.f*delta);
        for (unsigned i=0;i<space;i+=8) {
            four(src+12*i,dst+4*i,lo);
            four(src+12*i+48,dst+4*i+16,hi);
            lo=_mm_add_ps(lo,advance);
            hi=_mm_add_ps(hi,advance);
        }
        consumed=written=space;
        gain=goal;
    } else {
        // The slow edge carries the last source frame to the next packet.
        // Use the same reciprocal estimate and sample-by-sample gain steps.
        const float delta=(goal-gain)*_mm_cvtss_f32(_mm_rcp_ss(_mm_set_ss(float(space))));
        auto emit=[&](bool history) {
            for (unsigned c=0;c<speakers;++c) {
                const auto sample=history?readGain(g_base+state+52+4*c):read16(src+12*consumed+2*c);
                W32(out+stride*c+4*(start+written),std::bit_cast<uint32_t>(sample*gain+0.f));
            }
            gain+=delta;
            ++written;
        };
        if (fraction) emit(true);
        while (written<space && consumed+1<available) { emit(false); ++consumed; }
        const bool carry=written<space;
        if (carry) {
            for (unsigned c=0;c<speakers;++c)
                W32(state+52+4*c,std::bit_cast<uint32_t>(read16(src+12*consumed+2*c)));
            ++consumed;
        }
        W32(state+48,carry?0xbf800000u:0);
    }
    W32(state+8,cursor+consumed);
    W32(state+28,start+written);
    W32(state+36,std::bit_cast<uint32_t>(gain));
    if (qa()) {
        static std::atomic_flag seen[2]{};
        if (!seen[bulk].test_and_set())
            LOGR("GAMMA PC PCM16: 6 channels at 48000 Hz, %s, read=%u written=%u",
                 bulk?"SSSE3":"edge",consumed,written);
    }
    return true;
}

// 828B9D28 active PCM stream. Keep start/stop transitions, pitch changes,
// finite loop cues and drains with the original sound manager. Handle the
// steady 1024-frame ring as well as ordinary multi-packet streaming.
template<class Invoke, class Loop>
bool stream(uint32_t voice, uint32_t target, uint32_t pcr, Invoke& invoke, Loop loop, bool ringOnly=false) {
    const uint32_t state=voice+184, head=voice+20;
    auto active=[&]() {
        const auto link=R32(head);
        return link==head?0u:link-R32(head+8);
    };
    auto start=[&](uint32_t item) {
        if (!R8(item+117)) {
            if (R32(voice+272)) W32(voice+272,0);
            else W32(voice+120,R32(item+28));
            W8(item+117,1);
        }
    };
    uint32_t item;
    bool ring = false;
    {
        Guard lock(pcr);
        if (!target || R8(voice+172)!=9 || R8(voice+56)!=speakers || R8(target+5)<speakers ||
            R32(target+8)!=48000 || R32(target+16)!=48000 || R32(state+76)!=0x828daff8u ||
            R32(state+80) || R32(state+44)!=0x3f800000u || R8(state+12)!=1 || R8(state+13)!=speakers ||
            R32(state+16)!=48000 || R32(state+32)!=48000) return false;
        item=active();
        if (!item) return false;
        const auto repeats=R32(item+16);
        ring=repeats==UINT32_MAX && R32(voice+180)==0;
        if ((ringOnly || repeats) && !ring) return false;
        auto cursor=R8(item+117) || R32(voice+272) ? R32(voice+120) : R32(item+28);
        auto limit=R32(item+(ring?24:32));
        if (cursor>=limit || (ring && (R32(item+20)>=limit || limit>R32(item+32)))) return false;
        if (!ring && limit-cursor<=frames) {
            const auto next=R32(R32(head));
            if (next==head || R32(next-R32(head+8)+16)) return false;
        }
        W8(target+13, speakers);
        W32(state+20,R32(target+20));
        W32(state+24,frames);
        W32(state+28,0);
        start(item);
    }
    AtomicAdd32(0x8307ddb0u,1);
    unsigned handoffs=0;
    while (item && R32(state+28)!=frames) {
        const uint32_t cursor=R32(voice+120);
        const uint32_t limit=R32(item+(R32(item+16)?24:32));
        W32(state,R32(item+8));
        W32(state+4,limit);
        W32(state+8,std::min(cursor,limit));
        uint32_t consumed;
        if (!process(state,consumed)) consumed=invoke(0x828ca5a8u,{state});
        {
            Guard lock(pcr);
            if (cursor==R32(voice+120)) W32(voice+120,cursor+consumed);
            W32(voice+168,R32(voice+168)+consumed);
        }
        if (R32(state+4)!=R32(state+8)) continue;
        const uint32_t repeats=R32(item+16);
        if (repeats) {
            // End of the ring, or a loop introduced by a control change.
            if (repeats!=UINT32_MAX) W32(item+16,repeats-1);
            W32(voice+120,R32(item+20));
            if (const auto notify=R32(voice+180)) loop(notify,R32(voice+12),R32(item+36));
            ++handoffs;
            continue;
        }
        // The title owns completion, frees the old descriptor and can enqueue
        // the next one in that callback. Never touch item again afterwards.
        invoke(R32(R32(voice+16)+92), {voice+16,item,0});
        ++handoffs;
        if (R32(state+28)==frames) break;
        Guard lock(pcr);
        item=active();
        if (item) start(item);
    }
    {
        Guard lock(pcr);
        W32(state+36,R32(state+40));
        const auto written=R32(state+28);
        if (written<frames) {
            // Exactly the remaining tail on starvation, after all decoded
            // samples. The original owner receives the same stop notification.
            for (unsigned c=0;c<R8(state+13);++c)
                std::memset(g_base+R32(state+20)+c*stride+4*written,0,4*(frames-written));
            if (R8(voice+172)&8u) invoke(R32(R32(voice)+52),{voice,1});
            else if (!active()) invoke(R32(R32(voice+16)+84),{voice+16,16,16});
        }
        const auto flags=R8(voice+172);
        if ((flags&4u) && (!R16(voice+174) || (flags&16u))) invoke(R32(R32(voice)+52),{voice,1});
    }
    if (qa()) {
        static std::atomic_flag seen[4]{};
        if (!seen[(ring?2:0)+(handoffs!=0)].test_and_set())
            LOGR("GAMMA PC voice stream: 256 frames, handoffs=%u ring=%d", handoffs, int(ring));
    }
    return true;
}
} // namespace pcm
} // namespace gamma_mixer
