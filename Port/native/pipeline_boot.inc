// Pipeline states are reconstructed from identifiers and the current GPU's
// local shader cache. No game textures or driver blobs in the recipe file.
struct GammaState {
    HlslKey vs,ps;
    std::array<uint8_t,80> state;
};
static_assert(sizeof(PipelineKey)==96 && offsetof(PipelineKey,rt_formats)==16);
static constexpr GammaState gamma_states[]={
#include "pipeline_list.inc"
};
struct GammaPSOStats {
    std::atomic_uint done{}, cached{}, prepared{}, skipped{};
    ULONGLONG start=GetTickCount64();
    void complete() {
        if(++done==std::size(gamma_states))LOGR("G3 pipeline preparation: cached %u built %u skipped %u in %llu ms",
                      cached.load(),prepared.load(),skipped.load(),GetTickCount64()-start);
    }
};
void D3D12Backend::GammaWarmPipelines(){
    if (std::getenv("GAMMA_COMPARE_LAZY_PSO"))return;
    auto stats=std::make_shared<GammaPSOStats>();
    for(auto& row:gamma_states){
        Post([this,stats,r=&row]{
            std::shared_lock use(g_d3d12_lock);
            if(g_d3d12!=this)return;
            std::vector<uint8_t> v,p;
            if(!FindDxil(r->vs,v) || (r->ps.key && !FindDxil(r->ps,p))){
                ++stats->skipped;stats->complete();return;
            }
            PipelineKey k{};
            std::memcpy(&k.rt_formats[0],r->state.data(),r->state.size());
            k.vs=Hash64(v.data(),v.size());
            k.ps=p.empty()?0:Hash64(p.data(),p.size());
            auto id=Hash64(&k,sizeof k);
            {
                std::lock_guard lock(shared_lock_);
                if(pipelines_.contains(id)){
                    ++stats->cached;stats->complete();return;
                }
            }
            BuiltPipeline task{k,{v.data(),v.size()}};
            if(!p.empty())task.ps={p.data(),p.size()};
            auto made=MakePipeline(task);
            if(!made){++stats->skipped;stats->complete();return;}
            bool inserted=false;
            {
                std::lock_guard lock(shared_lock_);
                inserted=pipelines_.try_emplace(id,made).second;
            }
            if(inserted){
                StorePipeline(k,task.vs,task.ps,made.Get());
                ++stats->prepared;
            }else ++stats->cached;
            stats->complete();
        });
    }
}
