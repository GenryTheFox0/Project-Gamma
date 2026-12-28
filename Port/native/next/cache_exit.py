"""Vulkan driver snapshot only at teardown. No allocation or file I/O in Present."""
def adapt(here,jobs,source,put,one):
    v=source(jobs['gpu/vulkan'])
    a=v.index('    // Capture new driver pipelines in short sessions')
    b=v.index('    ApplySettings();',a)
    v=v[:a]+v[b:]
    v=one(v,'    void PresentDesktop(const DesktopFrameView& image);','''    void PresentDesktop(const DesktopFrameView& image);
    void FlushAtExit() noexcept {
        if(!started_ || lost_.load())return;
        try { SavePipelineCache(true); }
        catch(...) {LOGE("Vulkan: could not flush optional driver cache");}
    }''')
    v=one(v,'    VkPipelineCache cache_ = VK_NULL_HANDLE;', '''    std::mutex pipeline_access_;
    VkPipelineCache cache_ = VK_NULL_HANDLE;''')
    v=one(v,'void VulkanBackend::SavePipelineCache(bool wait) {','''void VulkanBackend::SavePipelineCache(bool wait) {
    std::lock_guard access(pipeline_access_);
    if(!pipelines_made_||pipelines_made_==pipelines_saved_||lost_.load())return;''')
    for ptr in ('&out','&it->second'):
        marker='    if (vkCreateGraphicsPipelines(device_, cache_, 1, &gi, nullptr, '+ptr+') != VK_SUCCESS) {'
        v=one(v,marker,'    std::lock_guard pipelineAccess(pipeline_access_);\n'+marker)
    # The host normally ends with _Exit; the regular destructor is only
    # guaranteed for a backend change. The same lock gates backend removal.
    anchor='std::unique_ptr<Backend> CreateVulkanBackend()'
    v=one(v,anchor,'''void FlushFinalVulkanCache() noexcept {
    std::lock_guard lock(gamma_output::vkpcLock);
    if(auto* vk=dynamic_cast<VulkanBackend*>(gamma_output::vkpcActive))
        vk->FlushAtExit();
}
'''+anchor)
    boot=one(source(jobs['kernel/boot']),'    LOGR("Exit (%d)", code);','    if(!code)gpu::FlushFinalVulkanCache();\n    LOGR("Exit (%d)", code);')
    jobs['kernel/boot']=put('cache_close_boot.cpp','namespace gpu {void FlushFinalVulkanCache() noexcept;}\n'+boot)
    jobs['gpu/vulkan']=put('cache_close_vulkan.cpp',v)
