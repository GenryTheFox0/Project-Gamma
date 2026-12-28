"""Vulkan shader preparation and retained GPU memory policy."""
def slice_between(t,a,b):
    s=t.index(a)
    return t[s:t.index(b,s+len(a))]
def warm(here,v,source,one):
    # Read the player's archive on the same path as D3D12. HLSL key and
    # actual bytes are recomputed for the Vulkan target, not taken from DXIL.
    src=source(here/'shader_boot.inc')
    struct=slice_between(src,'struct GammaVariantRecipe {','struct GammaWarm {')
    entries=source(here/'shader_list.inc')+'\n'+source(here/'next/street_shaders.inc')+'\n'+source(here/'next/vulkan_extra.inc')
    struct=one(struct,'#include "shader_list.inc"',entries)
    code=struct+'''static_assert(std::size(gamma_known)>=166 && std::size(gamma_known)<1024);
static void VkpcPrepareSpirv(){
    if(std::getenv("GAMMA_COMPARE_LAZY_SHADERS"))return;
    std::ifstream input(gamma_paths::title()/L"data/xenon/SHADEREF.ARC",std::ios::binary|std::ios::ate);
    if(!input || input.tellg()<=0 || input.tellg()>32*1024*1024)return;
    struct Warm {
        std::vector<uint8_t> archive;
        std::atomic_uint done{0},built{0},cached{0},bad{0};
        ULONGLONG start=GetTickCount64();
    };
    auto work=std::make_shared<Warm>();
    work->archive.resize(size_t(input.tellg()));
    input.seekg(0);
    if(!input.read(reinterpret_cast<char*>(work->archive.data()),std::streamsize(work->archive.size())))return;
    std::vector<const GammaVariantRecipe*> pending;
    for(const auto& item:gamma_known)pending.push_back(&item);
    // Keep the title, loading and early city variants ahead of long-tail work.
    std::stable_sort(pending.begin()+6,pending.end(),[](auto* a,auto* b){return a->words>b->words;});
    for(const auto* recipe:pending){
        Post([work,recipe]{
            const auto& id=*recipe;
            const size_t bytes=size_t(id.words)*4;
            if(id.words && id.offset+bytes<=work->archive.size()){
                std::vector<uint32_t> code(id.words);
                auto* p=work->archive.data()+id.offset;
                for(size_t n=0;n<code.size();++n)code[n]=Be32(p+4*n);
                if(Hash64(code.data(),bytes)==id.identity){
                    static_assert(sizeof(ShaderOptions)==84 && std::is_trivially_copyable_v<ShaderOptions>);
                    ShaderOptions opt;
                    std::memcpy(&opt,id.opts.data(),sizeof(opt));
                    opt.sampler_heap=false;opt.motion=false;
                    ShaderInfo info;
                    const auto stage=id.pixel?ShaderStage::Pixel:ShaderStage::Vertex;
                    auto hlsl=TranslateShader(stage,code.data(),code.size(),opt,info,ShaderTarget::Spirv);
                    const wchar_t* profile=id.pixel?L"ps_6_0":L"vs_6_0";
                    std::vector<uint8_t> blob;
                    if(FindHlsl(hlsl,profile,blob,ShaderTarget::Spirv))++work->cached;
                    else if(CompileHlsl(hlsl,profile,blob,ShaderTarget::Spirv))++work->built;
                    else ++work->bad;
                }else ++work->bad;
            }else ++work->bad;
            if(++work->done==std::size(gamma_known))
                LOGR("PC Vulkan SPIR-V: total=%u cached=%u compiled=%u rejected=%u elapsed_ms=%llu",
                     work->done.load(),work->cached.load(),work->built.load(),work->bad.load(),
                     GetTickCount64()-work->start);
        });
    }
}
'''
    v=one(v,'bool VulkanBackend::Init(uint32_t width, uint32_t height) {',
          code+'\nbool VulkanBackend::Init(uint32_t width, uint32_t height) {')
    v=one(v,'    gamma_output::VkpcSet(this,true);','    gamma_output::VkpcSet(this,true);\n    VkpcPrepareSpirv();')
    # A short session must retain startup pipelines, too. Always validate
    # the vendor, device and driver cache UUID before supplying opaque bytes.
    v=one(v,'    if (std::ifstream in{path, std::ios::binary}) data.assign(std::istreambuf_iterator<char>(in), {});','''    if (std::ifstream in{path,std::ios::binary|std::ios::ate}) {
        const auto n=in.tellg();
        if(n>=32 && n<=128*1024*1024) {
            data.resize(size_t(n));in.seekg(0);
            if(!in.read(data.data(),n))data.clear();
            else {
                uint32_t h[4];std::memcpy(h,data.data(),16);
                if(h[0]<32 || h[0]>data.size() || h[1]!=VK_PIPELINE_CACHE_HEADER_VERSION_ONE ||
                   h[2]!=props_.vendorID || h[3]!=props_.deviceID ||
                   std::memcmp(data.data()+16,props_.pipelineCacheUUID,VK_UUID_SIZE))
                    data.clear();
            }
        }
    }''')
    v=one(v,'|| !size) return;\n    auto data = std::make_shared<std::vector<char>>(size);',
          '|| !size || size>(128u<<20)) return;\n    auto data = std::make_shared<std::vector<char>>(size);')
    v=one(v,'    auto write = [data, size] {','''    // A queued old snapshot may finish after a synchronous shutdown write.
    static std::atomic<uint64_t> issued{0};
    const uint64_t ticket=++issued;
    auto write = [data, size,ticket] {''')
    v=one(v,'        std::lock_guard lock(writing);','''        std::lock_guard lock(writing);
        static uint64_t committed=0;
        if(ticket<committed)return;''')
    v=one(v,'        std::filesystem::rename(tmp, dir / "pipelines_vulkan.bin", ec);','''        std::filesystem::rename(tmp, dir / "pipelines_vulkan.bin", ec);
        if(!ec)committed=ticket;''')
    v=one(v,'    // new pipelines reach the cache file within a minute, the game may quit without the renderer going',
          '    // Capture new driver pipelines in short sessions, as well as clean exits.')
    v=one(v,'now - cache_saved_ > std::chrono::seconds(60)','now - cache_saved_ > std::chrono::seconds(12)')
    return v

def residency(here,v,source,one):
    v=one(v,'    void Release();\n\nprivate:\n    struct Block {','''    void Release();
    uint64_t committed() const { return committed_; }
    uint64_t limit() const {
        uint64_t local=0;
        for(uint32_t i=0;i<props_.memoryHeapCount;++i)
            if(props_.memoryHeaps[i].flags&VK_MEMORY_HEAP_DEVICE_LOCAL_BIT)
                local=std::max<uint64_t>(local,props_.memoryHeaps[i].size);
        return local ? std::min<uint64_t>(4ull<<30,local/2) : (2ull<<30);
    }
private:
    uint64_t committed_=0;
    struct Block {''')
    v=one(v,'        bool own = false;','        bool own = false;\n        VkDeviceSize capacity=0;')
    v=one(v,'    if (props_.memoryTypes[type].propertyFlags & VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT) {',
          '    if (linear && (props_.memoryTypes[type].propertyFlags & VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT)) {')
    v=one(v,'        vkMapMemory(dev_, b.memory, 0, VK_WHOLE_SIZE, 0, &p);','''        if(vkMapMemory(dev_, b.memory, 0, VK_WHOLE_SIZE, 0, &p)!=VK_SUCCESS || !p){
            vkFreeMemory(dev_,b.memory,nullptr);
            return -1;
        }''')
    v=one(v,'    b.own = own;','    b.own = own;\n    b.capacity=size;\n    committed_+=size;')
    v=one(v,'    if (b.own) {\n        vkFreeMemory(dev_, b.memory, nullptr);',
          '    if (b.own) {\n        committed_-=b.capacity;\n        vkFreeMemory(dev_, b.memory, nullptr);')
    v=one(v,'    b.free[start] = size;','''    b.free[start] = size;
    // Keep one spare block per type and resource category. Only discard
    // empty blocks after the frame's timeline fence has passed.
    if(!start && size==b.capacity){
        bool spare=false;
        for(const auto& other:blocks_)
            if(&other!=&b && other.memory && other.type==b.type && other.linear==b.linear &&
               !other.own && other.free.size()==1 && other.free.begin()->second==other.capacity){
                spare=true;break;
            }
        if(spare || committed_>limit()){
            committed_-=b.capacity;
            vkFreeMemory(dev_,b.memory,nullptr);
            b=Block{};
        }
    }''')
    v=one(v,'    blocks_.clear();','    blocks_.clear();\n    committed_=0;')
    v=one(v,'struct Target {','struct Target {\n    uint64_t touched=0;')
    v=one(v,'    Target& t = targets_[map_key];','    Target& t = targets_[map_key];\n    t.touched=presents_;')
    v=one(v,'    t.depth = depth;','    t.touched=presents_;\n    t.depth = depth;')
    v=one(v,'    void HashAhead();','    void HashAhead();\n    void ReleaseColdAssets();')
    v=one(v,'void VulkanBackend::HashAhead() {','''void VulkanBackend::ReleaseColdAssets() {
    // At this point no hashing workers own texture pointers. The live
    // resolves hold data the guest may request later and are left intact.
    if(!presents_ || presents_%60 || cap_)return;
    const bool pressure=memory_.committed()>memory_.limit();
    const uint64_t idle=pressure?120ull:600ull;
    unsigned retired=0;
    if(pressure || textures_.size()>480){
        for(auto it=textures_.begin();it!=textures_.end();){
            auto& tex=it->second;
            if(tex.checked<presents_ && presents_-tex.checked>idle) {
                Retire(tex.img);it=textures_.erase(it);++retired;
            }else ++it;
        }
    }
    if(pressure || targets_.size()>96){
        for(auto it=targets_.begin();it!=targets_.end();){
            auto& rt=it->second;
            if(rt.touched<presents_ && presents_-rt.touched>idle && cap_rt_!=&rt){
                span_clears_.erase(&rt);
                Retire(rt.img);it=targets_.erase(it);++retired;
            }else ++it;
        }
    }
    if(pressure || spare_resolved_.size()>64){
        for(auto it=spare_resolved_.begin();it!=spare_resolved_.end();){
            auto here=it++;
            auto& res=here->second;
            if(res.gamma_frame<presents_ && presents_-res.gamma_frame>idle){
                DropSpare(here);++retired;
            }
        }
    }
    if(retired){stage_sets_[0]={};stage_sets_[1]={};Unbind();}
    if(std::getenv("GAMMA_QA_MUTE") && (retired || presents_%600==0))
        LOGR("PC Vulkan memory: frame=%llu reservedMiB=%llu softLimitMiB=%llu textures=%zu targets=%zu resolves=%zu spares=%zu retired=%u",
          presents_,memory_.committed()>>20,memory_.limit()>>20,textures_.size(),targets_.size(),resolved_.size(),spare_resolved_.size(),retired);
}

void VulkanBackend::HashAhead() {''')
    v=one(v,'    hash_ahead_.clear();','    hash_ahead_.clear();\n    ReleaseColdAssets();')
    return v

