#pragma once
#include <algorithm>
#include <cstdint>
#include <cstring>
#include <immintrin.h>

namespace gamma_formats {
constexpr unsigned blockBytes=256, ringBytes=8*blockBytes;

// Format at the XAudio2 boundary: FL FR C LFE BL BR. Four frames consume
// one native vector per input and produce exactly six interleaved vectors.
// Integer classification avoids changing any finite bits, including -0.
inline __m128 floatPlane(const uint8_t* src, __m128& peak) {
    const auto order=_mm_setr_epi8(3,2,1,0,7,6,5,4,11,10,9,8,15,14,13,12);
    auto bits=_mm_shuffle_epi8(_mm_loadu_si128(reinterpret_cast<const __m128i*>(src)),order);
    auto mag=_mm_and_si128(bits,_mm_set1_epi32(0x7fffffff));
    auto ok=_mm_cmpgt_epi32(_mm_set1_epi32(0x7f800000),mag);
    peak=_mm_max_ps(peak,_mm_castsi128_ps(_mm_and_si128(mag,ok)));
    return _mm_castsi128_ps(_mm_and_si128(bits,ok));
}
inline void interleave(float* out,__m128 front,__m128 center,__m128 back) {
    _mm_storeu_ps(out,_mm_movelh_ps(front,center));
    _mm_storeu_ps(out+4,_mm_shuffle_ps(back,front,_MM_SHUFFLE(3,2,1,0)));
    _mm_storeu_ps(out+8,_mm_movehl_ps(back,center));
}
inline float unpack51(const uint8_t* src,float* out) {
    constexpr unsigned planeBytes=256*sizeof(float);
    auto peak=_mm_setzero_ps();
    for (unsigned frame=0;frame<256;frame+=4,src+=16,out+=24) {
        const auto l=floatPlane(src,peak), r=floatPlane(src+planeBytes,peak);
        const auto c=floatPlane(src+2*planeBytes,peak), sub=floatPlane(src+3*planeBytes,peak);
        const auto bl=floatPlane(src+4*planeBytes,peak),br=floatPlane(src+5*planeBytes,peak);
        interleave(out,_mm_unpacklo_ps(l,r),_mm_unpacklo_ps(c,sub),_mm_unpacklo_ps(bl,br));
        interleave(out+12,_mm_unpackhi_ps(l,r),_mm_unpackhi_ps(c,sub),_mm_unpackhi_ps(bl,br));
    }
    peak=_mm_max_ps(peak,_mm_movehl_ps(peak,peak));
    return _mm_cvtss_f32(_mm_max_ss(peak,_mm_shuffle_ps(peak,peak,0x55)));
}

// The decoder owns interleaved native PCM16. Transpose the bytes of eight
// signed samples together at the title boundary. A subframe always occupies
// one or two full blocks, even when the stereo pair wraps around an odd ring.
inline void words16(uint8_t* dst,const int16_t* src,unsigned samples) {
    const auto swap=_mm_setr_epi8(1,0,3,2,5,4,7,6,9,8,11,10,13,12,15,14);
    for (unsigned i=0;i<samples;i+=8) {
        const auto values=_mm_loadu_si128(reinterpret_cast<const __m128i*>(src+i));
        _mm_storeu_si128(reinterpret_cast<__m128i*>(dst+2*i),_mm_shuffle_epi8(values,swap));
    }
}
inline void subframe(uint8_t* ring,unsigned blocks,unsigned cursor,const int16_t* pcm,unsigned channels) {
    const unsigned tail=std::min(blocks-cursor,channels);
    words16(ring+size_t(cursor)*blockBytes,pcm,tail*128);
    if (tail<channels) words16(ring,pcm+tail*128,(channels-tail)*128);
}

// The single-stream reader returns contiguous bytes, while the two- and
// three-stream readers place a four-byte stereo pair at a fixed frame stride.
// No numeric conversion is needed between these two big-endian layouts.
inline void copyLane(uint8_t* dst,const uint8_t* ring,unsigned streams,unsigned lane,
                     unsigned position,unsigned length) {
    if (streams==1) {
        const unsigned tail=std::min(ringBytes-position,length);
        std::memcpy(dst,ring+position,tail);
        if (tail<length) std::memcpy(dst+tail,ring,length-tail);
        return;
    }
    const size_t step=streams*4;
    dst+=4*lane;
    for (unsigned i=0;i<length;i+=4) std::memcpy(dst+(i/4)*step,ring+position+i,4);
}
} // namespace gamma_formats
