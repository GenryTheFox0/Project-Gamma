// Inside gamma_mixer::pcm, after the signed PCM16 reader. Select the same
// signed 5.1 converters as the title. Keep all other table entries external.
namespace rate {
constexpr uint32_t linear = 0x828daff8u, edgeOnly = 0x828d2c60u;
constexpr int64_t unit = int64_t(1) << 32;
struct Plan {
    uint32_t operation = 0, pending = 0;
    float step = 0;
    explicit operator bool() const { return operation != 0; }
};

inline Plan choose(uint32_t state) {
    if (!range(state,88) || R8(state+12)!=1 || R8(state+13)!=speakers || R32(state+32)!=48000)
        return {};
    const uint32_t hz=R32(state+16);
    if (hz<8000 || hz>96000) return {};
    Plan p{R32(state+76),R32(state+80),readGain(g_base+state+44)};
    if (p.pending&3u) {
        const uint32_t options=R32(state+84);
        // Integer-rate specializations have their own treatment of history.
        if ((options&1u) && (hz==48000 || hz==24000)) return {};
        const uint32_t bank=(options&0x80u)?0u:3u;
        const uint32_t entry=0x82092e50u+4*((bank*5+1)*5+4);
        if (!range(entry,4)) return {};
        p.operation=R32(entry);
        if (p.operation!=(bank ? linear : edgeOnly)) return {};
        p.step=float(double(hz)/48000.0);
    }
    if ((p.operation!=linear && p.operation!=edgeOnly) || !(p.step>=0.125f && p.step<=2.f)) return {};
    return p;
}

inline float fraction(int64_t phase) {
    return float(uint32_t(phase)>>1)*(1.f/2147483648.f);
}

// 828C76B0 advances two four-frame gain vectors independently. The input
// positions share one fixed point accumulator even for fractional pitches.
inline void tile(const uint8_t* src, uint8_t* dst, int64_t& phase, int64_t step, __m128 gains) {
    const uint8_t* input[4];
    float part[4];
    for (unsigned j=0;j<4;++j) {
        input[j]=src+12*unsigned(phase>>32);
        part[j]=fraction(phase);
        phase+=step;
    }
    const auto weight=_mm_mul_ps(_mm_loadu_ps(part),gains);
    for (unsigned c=0;c<speakers;++c) {
        auto gather=[&](unsigned at) {
            return _mm_setr_ps(read16(input[0]+at),read16(input[1]+at),
                               read16(input[2]+at),read16(input[3]+at));
        };
        auto begin=gather(2*c), end=gather(2*c+12);
        write(dst+c*stride,mix(_mm_sub_ps(end,begin),weight,_mm_mul_ps(begin,gains)));
    }
}

// 828D2C60 uses a three-term dot product at the end of the source and for
// negative history positions. Preserve the order of its single precision
// operations instead of approximating them with the bulk interpolation.
inline void point(uint32_t state, const uint8_t* src, uint8_t* dst, int64_t phase, float gain) {
    const uint32_t bits=uint32_t(phase);
    const float part=float((bits>>1)|(bits<<31))*(1.f/2147483648.f);
    const auto weights=_mm_setr_ps(0.f,gain,(0.f-gain)*part,gain*part);
    const auto* at=phase<0?src:src+12*unsigned(phase>>32);
    for (unsigned c=0;c<speakers;++c) {
        const float a=phase<0 ? readGain(g_base+state+52+4*c) : read16(at+c*2);
        const float b=read16(at+c*2+(phase<0 ? 0 : 12));
        const auto value=_mm_dp_ps(_mm_setr_ps(0.f,a,a,b),weights,0xe1);
        ppc_st32(dst+c*stride,std::bit_cast<uint32_t>(_mm_cvtss_f32(value)));
    }
}

inline bool process(uint32_t state, uint32_t& consumed) {
    const auto plan=choose(state);
    if (!plan) return false;
    const auto cursor=R32(state+8), end=R32(state+4);
    const auto start=R32(state+28), limit=R32(state+24);
    const float initial=readGain(g_base+state+48);
    if (cursor>=end || start>=limit || limit>frames || !(initial>=-1.f && initial<=1.f)) return false;
    const unsigned available=end-cursor, space=limit-start;
    const uint64_t address=uint64_t(R32(state))+uint64_t(cursor)*12;
    const auto output=R32(state+20);
    const auto bytes=12u*std::min(available,space*2+2);
    if ((address&1u) || (output&3u) || address>UINT32_MAX || !range(uint32_t(address),bytes) ||
        !range(output,packetBytes) || (address<uint64_t(output)+packetBytes && uint64_t(output)<address+bytes))
        return false;
    float gain=readGain(g_base+state+36);
    const float goal=readGain(g_base+state+40);
    if (!std::isfinite(gain) || !std::isfinite(goal)) return false;
    if (plan.pending&3u) {
        W32(state+44,std::bit_cast<uint32_t>(plan.step));
        W32(state+76,plan.operation);
    }
    if (plan.pending) W32(state+80,0);
    const auto* src=g_base+address;
    auto* dst=g_base+output+start*4;
    int64_t phase=int64_t(double(initial)*double(unit));
    const int64_t step=int64_t(double(plan.step)*double(unit));
    const float last=float(double(plan.step)*space+double(initial));
    const bool bulk=plan.operation==linear && !(space&7u) && !((output+start*4)&15u) &&
                    phase>=0 && float(available-1)>last;
    unsigned written=0;
    if (bulk) {
        const float delta=float(double(goal-gain)/space);
        auto lo=mix(_mm_set1_ps(delta),_mm_setr_ps(0,1,2,3),_mm_set1_ps(gain));
        auto hi=mix(_mm_set1_ps(delta),_mm_setr_ps(4,5,6,7),_mm_set1_ps(gain));
        const auto advance=_mm_set1_ps(delta*8.f);
        for (; written<space; written+=8) {
            tile(src,dst+4*written,phase,step,lo);
            tile(src,dst+4*written+16,phase,step,hi);
            lo=_mm_add_ps(lo,advance);
            hi=_mm_add_ps(hi,advance);
        }
        gain=goal;
    } else {
        const float delta=(goal-gain)*_mm_cvtss_f32(_mm_rcp_ss(_mm_set_ss(float(space))));
        while (written<space && (phase<0 || unsigned(phase>>32)<available-1)) {
            point(state,src,dst+4*written,phase,gain);
            phase+=step;
            gain+=delta;
            ++written;
        }
    }
    unsigned used=phase<0 ? 0u : unsigned(phase>>32);
    if (written<space && used==available-1) {
        for(unsigned c=0;c<speakers;++c)
            W32(state+52+4*c,std::bit_cast<uint32_t>(read16(src+used*12+c*2)));
        ++used;
    } else if (written<space && used>available) {
        phase-=int64_t(used-available)*unit;
    }
    consumed=std::min(used,available);
    const float remainder=float(double(phase-int64_t(used)*unit)/double(unit));
    W32(state+8,cursor+consumed);
    W32(state+28,start+written);
    W32(state+36,std::bit_cast<uint32_t>(gain));
    W32(state+48,std::bit_cast<uint32_t>(remainder));
    if (qa()) {
        static std::atomic_flag seen[3]{};
        if (!seen[plan.pending?2:unsigned(bulk)].test_and_set())
            LOGR("GAMMA PC rate: PCM16x6, source=%u ratio=%.6f pending=%u vector=%d",R32(state+16),plan.step,plan.pending,int(bulk));
    }
    return true;
}
} // namespace rate
