#pragma once
#include <algorithm>
#include <cmath>
#include <bit>
#include <cstdint>
#include <cstring>
#include <cstddef>
namespace gamma_audio {
// Read each source sample once, preserving the discrete speaker order.
inline float decode(const uint8_t* src,float* out,unsigned frames) {
    float peak=0.f;
    for(unsigned n=0;n<frames;++n){
        for(unsigned c=0;c<6;++c){
            uint32_t bits;
            std::memcpy(&bits,src+4*(frames*c+n),4);
            float f=std::bit_cast<float>(__builtin_bswap32(bits));
            if(!std::isfinite(f))f=0.f;
            out[6*n+c]=f;
            peak=std::max(peak,std::abs(f));
        }
    }
    return peak;
}
// Same routing matrix that XAudio2 uses. Link all channels to preserve
// positioning. Look ahead within a submitted block, never buffer an extra packet.
struct Headroom {
    float gain=1.f;
    void process(float* pcm,unsigned count,const float* matrix,unsigned outputs){
        if(!matrix || !outputs || !count || count>1024)return;
        float cap[1024];
        for(unsigned n=0;n<count;++n){
            auto* p=pcm+6*n;
            for(unsigned k=0;k<6;++k)if(!std::isfinite(p[k]))p[k]=0.f;
            float peak=0.f;
            for(unsigned c=0;c<outputs;++c){
                const float* row=matrix+c*6;
                float sum=0.f;
                for(unsigned j=0;j<6;++j)sum+=row[j]*p[j];
                peak=std::max(peak,std::abs(sum));
            }
            cap[n]=(peak>.985f)?.985f/peak:1.f;
        }
        for(unsigned n=count-1;n>0;--n)cap[n-1]=std::min(cap[n-1],cap[n]+.009f);
        for(unsigned n=0;n<count;++n){
            gain=std::min(cap[n],gain+.0002f);
            if(gain<1.f)for(unsigned j=0;j<6;++j)pcm[n*6+j]*=gain;
        }
    }
};
}
