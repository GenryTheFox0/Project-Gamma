// Intact EIBruceBreakable street visuals. The stock display routine picks a
// linear far limit from the world-space bounds. It is squared later by the
// renderer (825CB7A8 / 825CB86C). Do not alter the size table, QD or physics.
#include <cstdlib>
namespace gamma_city::street {
constexpr uint32_t models[]={
#include "street_props_models.inc"
};
static_assert(std::size(models)==71 && std::is_sorted(std::begin(models),std::end(models)));
static_assert(std::adjacent_find(std::begin(models),std::end(models))==std::end(models));

double farLimit(const uint8_t* base,uint32_t display,uint32_t request,uint32_t state,double stock) {
    // All pointers touched below are already used by the title on this path.
    // 826FCD54 supplies the 64-byte display's state at +40, after a model was
    // resolved (826FC7C0), and before the render packet is constructed.
    if((stock!=100.0 && stock!=300.0) || !base || !display || !request ||
       display>UINT32_MAX-64 || request>UINT32_MAX-20 || state!=display+40 ||
       ((display|request)&3u))return stock;
    const int percent=loaded[2];
    if(percent<100 || percent>250 || percent%25 || (percent==100 && !diagnostics))return stock;
    constexpr unsigned required=levelSource|blockSource;
    if((witnesses.load(std::memory_order_relaxed)&required)!=required)return stock;
    const auto* desc=base+request;
    const uint32_t key=chunkWord(desc);
    if(!std::binary_search(std::begin(models),std::end(models),key))return stock;
    // Keep explicit clip ranges, forced distant models, alternate and broken
    // stages, non-city classes, other resources and unattached visuals intact.
    if(chunkWord(desc+4)!=2 || chunkWord(desc+12)!=0 || chunkWord(desc+16)!=0x7f7fffffu ||
       chunkWord(base+display)!=0x820740d8u)return stock;
    const uint32_t owner=chunkWord(base+display+4);
    const uint32_t resource=chunkWord(base+state+16);
    if(!owner || !resource || ((owner|resource)&3u) ||
       owner>UINT32_MAX-304 || resource>UINT32_MAX-40)return stock;
    if(chunkWord(base+owner)!=0x820035a8u || base[owner+226]!=0 ||
       chunkWord(base+owner+232)!=display || chunkWord(base+resource+8)!=0x82e67c6cu ||
       chunkWord(base+resource+12)!=key || chunkWord(base+resource+36)==0)return stock;
    const double limit=stock*double(percent)/100.;
    if(diagnostics) {
        static const bool compare=[](){
            const char* p=std::getenv("GAMMA_QA_STREET");
            return p && std::strcmp(p,"0")==0;
        }();
        // One sample per distinct model and tier. No per-draw logging.
        static std::array<std::atomic<unsigned>,std::size(models)> seen{};
        const auto i=std::lower_bound(std::begin(models),std::end(models),key)-std::begin(models);
        const unsigned bit=stock==100.0 ? 1u : 2u;
        if(!(seen[i].load(std::memory_order_relaxed)&bit) &&
           !(seen[i].fetch_or(bit,std::memory_order_relaxed)&bit))
            LOGR("PC street: model=%08X stage=0 far=%.0f->%.0f preset=%d%%",key,stock,
                 compare?stock:limit,percent);
        if(compare)return stock;
    }
    return limit;
}
}

