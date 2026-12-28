// EIZoneLod owns a visual and a separate bounds provider. The optional
// detail pass exchanges only the visual descriptor. The original LOD3
// remains attached to the bounds provider for its entire lifetime.
#include <cstdlib>
namespace gamma_city::buildings {
struct Pair {uint32_t low,high,lowBytes,highBytes;};
constexpr Pair pairs[]={
#include "distance_models.inc"
};
static_assert(std::size(pairs)==57);
inline std::atomic<uint64_t> lowLoaded{0},highLoaded{0};
inline std::atomic<bool> collecting{false},complete{false};
inline std::atomic<unsigned> boundCount{0};
inline bool enabled(){
    // At the PC preset and higher detail levels, use the models held by
    // the city itself. An isolated QA run can disable only this part.
    static const bool compareOriginal=[](){
        const char* s=std::getenv("GAMMA_QA_CITY_LOD");
        return s&&std::strcmp(s,"0")==0;
    }();
    return loaded[2]>=150&&(!diagnostics||!compareOriginal);
}
void begin(){
    complete.store(false);
    lowLoaded.store(0);highLoaded.store(0);boundCount.store(0);
    collecting.store(true);
}
void finish(){
    if(!collecting.exchange(false))return;
    complete.store(true);
    if(diagnostics)LOGR("PC city: shared building pairs=%u",unsigned(std::popcount(lowLoaded.load()&highLoaded.load())));
}
void received(uint32_t key,uint32_t bytes){
    if(!collecting.load(std::memory_order_relaxed))return;
    for(unsigned i=0;i<std::size(pairs);++i){
        const auto& p=pairs[i];
        if(key==p.high&&bytes==p.highBytes){highLoaded.fetch_or(1ull<<i);return;}
        if(key==p.low&&bytes==p.lowBytes){lowLoaded.fetch_or(1ull<<i);return;}
    }
}
uint32_t choose(uint32_t key,uint32_t type){
    if(type!=1||!complete.load(std::memory_order_acquire)||!enabled())return key;
    const uint64_t ready=lowLoaded.load()&highLoaded.load();
    for(unsigned i=0;i<std::size(pairs);++i)
        if(key==pairs[i].low&&(ready&(1ull<<i)))return pairs[i].high;
    return key;
}
void observed(uint32_t lowId,uint32_t highId,uint32_t actual,uint32_t bounds){
    if(!diagnostics)return;
    if(actual!=highId||bounds!=lowId){
        static std::atomic_flag seen=ATOMIC_FLAG_INIT;
        if(!seen.test_and_set())
            LOGR("PC city: unexpected building model render=%08X bounds=%08X expected=%08X/%08X",
                 actual,bounds,highId,lowId);
        return;
    }
    const unsigned n=boundCount.fetch_add(1,std::memory_order_relaxed)+1;
    if(n==1||n%100==0||n==1177)LOGR("PC city: upgraded building #%u render=%08X bounds=%08X",n,actual,bounds);
}
}
