void VulkanBackend::StopMaterialPreparation(){
    material_stop_.store(true,std::memory_order_release);
    if(material_worker_.joinable())material_worker_.join();
}
void VulkanBackend::PrepareMaterials(){
    if(std::getenv("GAMMA_COMPARE_LAZY_PSO"))return;
    try{
        material_worker_=std::thread([this]{
            SetThreadPriority(GetCurrentThread(),THREAD_PRIORITY_BELOW_NORMAL);
            try {
                const auto started=GetTickCount64();
                unsigned made=0,skipped=0;
                // Compiled shaders are written to the SDK cache by independent
                // workers. Only build pairs that are actually available.
                for(unsigned n=0;n<2000 && !warm_done_->load(std::memory_order_acquire);++n){
                    if(material_stop_.load(std::memory_order_acquire))return;
                    std::this_thread::sleep_for(std::chrono::milliseconds(10));
                }
                for(const auto& row:commonMaterials){
                    if(material_stop_.load(std::memory_order_acquire)||lost_.load())break;
                    Variant vs,ps;
                    if(!FindDxil(row.vs,vs.spirv,ShaderTarget::Spirv)||
                         (row.ps.key&&!FindDxil(row.ps,ps.spirv,ShaderTarget::Spirv))){++skipped;continue;}
                    // Own these modules locally. Never publish pointers to a
                    // temporary Variant into the renderer-owned module list.
                    PipelineKey k{};
                    k.vs=&vs;
                    if(row.ps.key)k.ps=&ps;
                    std::memcpy(reinterpret_cast<uint8_t*>(&k)+16,row.tail,sizeof(row.tail));
                    vs.module=Module(vs.spirv);
                    if(k.ps)ps.module=Module(ps.spirv);
                    VkPipeline value=VK_NULL_HANDLE;
                    if(vs.module && (!k.ps || ps.module))value=MakePipeline(k,true);
                    if(vs.module)vkDestroyShaderModule(device_,vs.module,nullptr);
                    if(ps.module)vkDestroyShaderModule(device_,ps.module,nullptr);
                    if(!value){++skipped;continue;}
                    try{
                        std::lock_guard lock(material_lock_);
                        if(prepared_.try_emplace(row,value).second)++made;
                        else vkDestroyPipeline(device_,value,nullptr);
                    }catch(...){vkDestroyPipeline(device_,value,nullptr);throw;}
                }
                LOGR("PC Vulkan materials: ready=%u skipped=%u total=%u elapsed_ms=%llu",
                     made,skipped,unsigned(std::size(commonMaterials)),GetTickCount64()-started);
            }catch(...){LOGR("Vulkan material preparation ended early; regular draws retained");}
        });
    }catch(...){LOGR("Vulkan material preparation unavailable; regular draws retained");}
}
