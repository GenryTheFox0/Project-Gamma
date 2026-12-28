// Called only after the verified USA city-block getter and the three
// render-state builders. No shared world, material or shader state is edited.
#include <bit>
#include <cmath>
#include <cstring>
namespace gamma_city {
inline float readBig(const uint8_t* src) {
    uint32_t bits;std::memcpy(&bits,src,4);
    return std::bit_cast<float>(__builtin_bswap32(bits));
}
inline void writeBig(uint8_t* dst,float value) {
    const auto bits=__builtin_bswap32(std::bit_cast<uint32_t>(value));
    std::memcpy(dst,&bits,4);
}
void missingBlock(uint8_t* local,uint32_t found) {
    if(diagnostics&&found){
        static std::atomic_flag seen=ATOMIC_FLAG_INIT;
        if(!seen.test_and_set())LOGR("PC city: LOD getter read=%.1f",double(readBig(local)));
    }
    if(found || loaded[2]==100 || readBig(local)!=50.f)return;
    const unsigned sources=witnesses.load(std::memory_order_relaxed);
    if((sources&(levelSource|blockSource))!=(levelSource|blockSource))return;
    const float next=50.f*(float(loaded[2])/100.f);
    writeBig(local,next);
    if(diagnostics){
        static std::atomic_flag seen=ATOMIC_FLAG_INIT;
        if(!seen.test_and_set())LOGR("PC city: missing LOD property 50->%.1f",double(next));
    }
}
bool adjust(uint8_t* state,const uint8_t* originalPair,int percent) {
    if(percent<=100 || percent>160 || percent%10)return false;
    // 82C0D8C0/D8D8 register the strings FogNear and FogFar; 8262595C/97C
    // blend them into +88/+92. +76/+80 are red and green, copied twice.
    // 825E76F8..825E7718 builds [near, far, 1/(far-near), YScale].
    auto* a=state+1728;
    if(std::memcmp(a,originalPair,8))return false;
    const float start=readBig(originalPair),end=readBig(originalPair+4);
    // Authenticated day and night settings agree, including near == 0.
    // Leave alternate local volumes and all non-city distances alone.
    if(start!=0.f||end!=2000.f||readBig(a+8)!=1.f/(end-start))return false;
    const float distance=end*float(percent)/100.f;
    writeBig(a+4,distance);
    writeBig(a+8,1.f/(distance-start));
    return true;
}
void atmosphere(uint8_t* base,uint32_t stack,unsigned site){
    if(!stack || (stack&15u) || stack>UINT32_MAX-2176 || site>=3)return;
    const unsigned source=witnesses.load(std::memory_order_relaxed);
    constexpr unsigned required=levelSource|skySource;
    if((source&required)!=required)return;
    const int percent=fog.load(std::memory_order_relaxed);
    if(percent==100&&!diagnostics)return;
    const auto* originalPair=base+0x82e78040u+88;
    auto* local=base+stack+(site==1?96u:80u);
    const bool changed=adjust(local,originalPair,percent);
    if(diagnostics){
        static std::atomic<unsigned> seen{0};
        const unsigned bit=1u<<(site+(changed?3:readBig(originalPair+4)==2000.f?6:0));
        if(!(seen.load(std::memory_order_relaxed)&bit)&&!(seen.fetch_or(bit,std::memory_order_relaxed)&bit))
            LOGR("PC city: atmosphere site=%u near=%.3f far=%.3f render=%.3f reciprocal=%.9f setting=%d%% applied=%d",
                 site,double(readBig(originalPair)),double(readBig(originalPair+4)),
                 double(readBig(local+1732)),double(readBig(local+1736)),percent,int(changed));
    }
}
}
