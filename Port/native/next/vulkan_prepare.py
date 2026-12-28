"""Vulkan draw recipes for the player's own shader cache."""
def adapt(here,jobs,source,put,one):
    d=source(jobs['gpu/vulkan'])
    d='#include <shared_mutex>\n#include <thread>\n'+d
    d=one(d,'struct Variant {\n    ShaderInfo info;', 'struct Variant {\n    HlslKey boot_key{};\n    ShaderInfo info;')
    d=one(d,'    if (FindHlsl(hlsl, profile, v->spirv, ShaderTarget::Spirv)) return v.get();',
          '''    v->boot_key=KeyHlsl(hlsl,profile);
    if (FindHlsl(hlsl, profile, v->spirv, ShaderTarget::Spirv)) return v.get();''')
    state=one(source(here/'next/vulkan_prepare.inc'),'#include "vulkan_states.inc"',source(here/'next/vulkan_states.inc'))
    d=one(d,'struct ChunkRing {',state+'\nstruct ChunkRing {')
    d=one(d,'    VkPipeline MakePipeline(const PipelineKey& k);','''    VkPipeline MakePipeline(const PipelineKey& k,bool preparing=false);
    void PrepareMaterials();
    void StopMaterialPreparation();
    std::shared_ptr<std::atomic_bool> warm_done_=std::make_shared<std::atomic_bool>(false);
    std::atomic_bool material_stop_{false};
    std::mutex material_lock_;
    std::thread material_worker_;
    std::unordered_map<MaterialState,VkPipeline,MaterialHash> prepared_;''')
    d=one(d,'    uint64_t pipelines_made_ = 0;', '    std::atomic<uint64_t> pipelines_made_{0};')
    d=one(d,'    std::mutex pipeline_access_;', '    std::shared_mutex pipeline_access_;')
    assert d.count('std::lock_guard pipelineAccess(pipeline_access_);')==2
    # VkPipelineCache is created with flags=0 (internally synchronized).
    # Saving takes the exclusive side and is only requested at shutdown.
    d=d.replace('std::lock_guard pipelineAccess(pipeline_access_);','std::shared_lock pipelineAccess(pipeline_access_);')
    d=one(d,'static void VkpcPrepareSpirv(){','static void VkpcPrepareSpirv(std::shared_ptr<std::atomic_bool> ready){')
    d=one(d,'Post([work,recipe]{','Post([work,recipe,ready]{')
    d=one(d,'            if(++work->done==std::size(gamma_known))','''            if(++work->done==std::size(gamma_known)){
                ready->store(true,std::memory_order_release);''')
    d=one(d,'                     GetTickCount64()-work->start);','                     GetTickCount64()-work->start);\n            }')
    d=one(d,'    VkpcPrepareSpirv();','    VkpcPrepareSpirv(warm_done_);\n    PrepareMaterials();')
    d=one(d,'    gamma_output::VkpcSet(this,false);','    gamma_output::VkpcSet(this,false);\n    StopMaterialPreparation();')
    d=one(d,'        try { SavePipelineCache(true); }','        try { StopMaterialPreparation(); SavePipelineCache(true); }')
    d=one(d,'        for (auto& [key, p] : pipelines_) vkDestroyPipeline(device_, p, nullptr);',
          '''        for (auto& [key, p] : prepared_) vkDestroyPipeline(device_, p, nullptr);
        for (auto& [key, p] : pipelines_) vkDestroyPipeline(device_, p, nullptr);''')
    d=one(d,'VkPipeline VulkanBackend::MakePipeline(const PipelineKey& k) {',
          source(here/'next/vulkan_worker.inc')+'\nVkPipeline VulkanBackend::MakePipeline(const PipelineKey& k,bool preparing) {')
    d=one(d,'    g_perf.pipelines++;','    if(!preparing)g_perf.pipelines++;')
    d=one(d,'    std::unordered_map<uint64_t, VkPipeline> pipelines_;',
          '    std::unordered_map<MaterialState,VkPipeline,MaterialHash> pipelines_;')
    d=one(d,'''    uint64_t key = Hash64(&k, sizeof(k));
    auto [it, added] = pipelines_.try_emplace(key, VK_NULL_HANDLE);
    if (added) it->second = MakePipeline(k);''','''    const auto key=MaterialState::make(k);
    auto [it, added] = pipelines_.try_emplace(key, VK_NULL_HANDLE);
    if(added){
        {
            std::lock_guard lock(material_lock_);
            auto warmed=prepared_.find(key);
            if(warmed!=prepared_.end()){
                it->second=warmed->second;
                prepared_.erase(warmed);
            }
        }
        // Never omit a draw if a worker hasn't reached its recipe.
        if(!it->second)it->second=MakePipeline(k);
    }''')
    jobs['gpu/vulkan']=put('prepared_vulkan.cpp',d)
