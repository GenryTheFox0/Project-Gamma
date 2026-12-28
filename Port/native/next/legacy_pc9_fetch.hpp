#pragma once
#include "gpu/state.h"
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdint>
#include <cstring>

// The native D3D9 declarations receive decoded FLOAT4 attributes, in fetch
// order. StreamFetch::first and ::size are byte ranges in the stream.
namespace gamma_pc9 {
using V = std::array<float,4>;
inline uint32_t swap(uint32_t x, unsigned order) {
    switch (order) {
    case 1:return ((x & 0x00ff00ffu)<<8)|((x>>8)&0x00ff00ffu);
    case 2:return __builtin_bswap32(x);
    case 3:return (x<<16)|(x>>16);
    default:return x;
    }
}
inline float half(unsigned bits) {
    unsigned sign=(bits&0x8000)<<16,exp=(bits>>10)&31,m=bits&1023;
    if(!exp)return std::bit_cast<float>(sign | std::bit_cast<unsigned>(float(m)*0x1p-24f));
    return std::bit_cast<float>(sign|((exp==31?255u:exp+112u)<<23)|(m<<13));
}
inline float channel(uint32_t word,unsigned shift,unsigned count,unsigned flags) {
    uint32_t mask = UINT32_MAX>>(32-count);
    auto raw=(word>>shift)&mask;
    if(flags&1) {
        auto n=int32_t(raw<<(32-count))>>(32-count);
        return (flags&2)?float(n):std::max(float(n)/float(mask>>1),-1.f);
    }
    return (flags&2)?float(raw):float(raw)/float(mask);
}
inline bool decode(const gpu::StreamFetch& s, uint32_t index, V& result) {
    const auto& c=s.fetch;
    const auto fmt=c.format&63, flags=(c.format>>6)&3;
    const auto order=(s.endian | (c.format>>8))&3;
    const uint64_t address=uint64_t(c.address)+uint64_t(index)*c.stride;
    if (!s.data || address<s.first || address >= s.size) return false;
    const uint64_t relative=address-s.first;
    unsigned width=1;
    switch(fmt){
    case 6:case 7:case 16:case 17:case 25:case 31:case 33:case 36:break;
    case 26:case 32:case 34:case 37:width=2;break;
    case 57:width=3;break;
    case 35:case 38:width=4;break;
    default:return false;
    }
    if(address+4u*width>s.size)return false;
    uint32_t w[4]{};
    for(unsigned i=0;i<width;++i) {
        std::memcpy(&w[i],s.data+relative+4*i,4);
        w[i]=swap(w[i],order);
    }
    V v{0,0,0,1};
    bool fixed=true;
    auto ch=[&](unsigned at,unsigned n){return channel(w[at/32],at%32,n,flags);};
    switch(fmt){
    case 6:v={ch(0,8),ch(8,8),ch(16,8),ch(24,8)};break;
    case 7:v={ch(0,10),ch(10,10),ch(20,10),ch(30,2)};break;
    case 16:v={ch(0,11),ch(11,11),ch(22,10),1};break;
    case 17:v={ch(0,10),ch(10,11),ch(21,11),1};break;
    case 25: case 26:for(unsigned i=0;i<width*2;++i)v[i]=ch(i*16,16);break;
    case 31:case 32:fixed=false;for(unsigned i=0;i<width*2;++i)v[i]=half(w[i/2]>>(16*(i%2)));break;
    case 33:case 34:case 35:for(unsigned i=0;i<width;++i)v[i]=ch(i*32,32);break;
    case 36:case 37:case 38:case 57:fixed=false;for(unsigned i=0;i<width;++i)v[i]=std::bit_cast<float>(w[i]);break;
    }
    const int adjust=int32_t(c.format<<16)>>26;
    if(fixed && adjust)for(auto& x:v)x=std::ldexp(x,adjust);
    for(unsigned i=0;i<4;++i){
        unsigned chan=(c.swizzle>>(i*3))&7;
        result[i]=chan<4?v[chan]:float(chan==5);
    }
    return true;
}
}
