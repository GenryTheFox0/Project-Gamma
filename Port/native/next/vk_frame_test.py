"""Vulkan test-only CPU intervals and reproducible draw state identifiers."""
def annotate(v,one):
    # Only the test target writes the binary table. No resource data or
    # pointer is included: four shader cache key halves plus draw state.
    if 'HlslKey boot_key{};' not in v:
        v=one(v,'struct Variant {\n    ShaderInfo info;','struct Variant {\n    HlslKey boot_key{};\n    ShaderInfo info;')
        v=one(v,'    if (FindHlsl(hlsl, profile, v->spirv, ShaderTarget::Spirv)) return v.get();',
               '    v->boot_key=KeyHlsl(hlsl,profile);\n    if (FindHlsl(hlsl, profile, v->spirv, ShaderTarget::Spirv)) return v.get();')
    v=one(v,'    v->boot_key=KeyHlsl(hlsl,profile);',"""    v->boot_key=KeyHlsl(hlsl,profile);
    if(auto* f=std::fopen("vk_programs.bin","ab")){
        static_assert(sizeof(ShaderOptions)==84);
        const uint32_t meta=uint32_t(s->stage)|(uint32_t(s->code.size())<<8);
        std::fwrite(&s->hash,8,1,f);
        std::fwrite(&meta,4,1,f);
        std::fwrite(&opt,sizeof opt,1,f);
        std::fwrite(&v->boot_key,16,1,f);
        std::fclose(f);
    }""")
    v=one(v,'    last_key_ = k;\n    last_pipeline_ = it->second;', '''    if(added && it->second && k.vs) {
        struct Recipe { HlslKey vs,ps; uint32_t tail[14]; } row{};
        static_assert(offsetof(PipelineKey,blend)==16 && sizeof(PipelineKey)==72 && sizeof(row)==88);
        row.vs=k.vs->boot_key;
        if(k.ps)row.ps=k.ps->boot_key;
        std::memcpy(row.tail,reinterpret_cast<const uint8_t*>(&k)+16,sizeof(row.tail));
        static auto* f=std::fopen("vk_states.bin","wb");
        if(f) {std::fwrite(&row,1,sizeof(row),f);std::fflush(f);}
    }
    last_key_ = k;
    last_pipeline_ = it->second;''')
    v=one(v,'struct PipelineKey {','''struct VkpcInterval {
    const char* name;
    std::chrono::steady_clock::time_point t=std::chrono::steady_clock::now();
    ~VkpcInterval(){
        auto ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-t).count();
        if(ms>=5.)LOGR("Vulkan CPU %s %.3fms",name,ms);
    }
};
struct PipelineKey {''')
    for key in ('MakePipeline','SavePipelineCache','WaitValue','ShowFrame','ReleaseColdAssets',
                'FindVariant','RecycleFrame','Submit','WaitForEventQuery'):
        a=v.index('VulkanBackend::'+key+'(');p=v.index('{',a)+1
        v=v[:p]+'\n    VkpcInterval check'+key+'{"'+key+'"};'+v[p:]
    return v
