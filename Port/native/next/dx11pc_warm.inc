// Reuse verified material ids, word counts and link state. DXIL blob keys
// do not identify DXBC. Translate each shader for the actual FXC target
// before looking it up in the SDK's own thread-safe DXBC cache.
struct Dx11Recipe {
    uint64_t identity;
    HlslKey dx12;
    uint32_t offset, words, pixel;
    std::array<uint8_t,sizeof(ShaderOptions)> opts;
};
static constexpr Dx11Recipe dx11_recipes[]={
// DX11_SHADER_RECIPES
};
static_assert(std::size(dx11_recipes)==166 && sizeof(ShaderOptions)==84);
static bool Dx11RecipeSource(const std::vector<uint8_t>& bytes,const Dx11Recipe& r,
                             std::string& hlsl,const wchar_t*& profile){
    const size_t span=size_t(r.words)*4;
    if(!span || r.offset>bytes.size() || span>bytes.size()-r.offset)return false;
    std::vector<uint32_t> code(r.words);
    for(size_t j=0;j<code.size();++j)code[j]=Be32(bytes.data()+r.offset+4*j);
    if(Hash64(code.data(),span)!=r.identity)return false;
    ShaderOptions opt;
    static_assert(std::is_trivially_copyable_v<ShaderOptions>);
    std::memcpy(&opt,r.opts.data(),sizeof(opt));
    opt.sampler_heap=false; opt.motion=false;
    std::fill(std::begin(opt.tex_flags),std::end(opt.tex_flags),uint8_t(0));
    ShaderInfo info;
    const auto stage=r.pixel?ShaderStage::Pixel:ShaderStage::Vertex;
    hlsl=TranslateShader(stage,code.data(),code.size(),opt,info,ShaderTarget::Dxbc);
    profile=r.pixel?L"ps_5_0":L"vs_5_0";
    return !hlsl.empty();
}
static void Dx11Warm(){
    static std::once_flag started;
    if(std::getenv("GAMMA_COMPARE_LAZY_SHADERS"))return;
    std::call_once(started,[]{
        struct Work{
            std::vector<uint8_t> archive;
            std::atomic<uint32_t> left{uint32_t(std::size(dx11_recipes))};
            std::atomic<uint32_t> hits{},built{},rejected{};
            ULONGLONG start=GetTickCount64();
        };
        auto w=std::make_shared<Work>();
        std::ifstream input(gamma_paths::title()/L"data/xenon/SHADEREF.ARC",std::ios::binary|std::ios::ate);
        if(!input || input.tellg()<=0 || input.tellg()>32*1024*1024)return;
        w->archive.resize(size_t(input.tellg()));
        input.seekg(0);
        if(!input.read(reinterpret_cast<char*>(w->archive.data()),std::streamsize(w->archive.size())))return;
        std::vector<const Dx11Recipe*> order;
        for(const auto& item:dx11_recipes)order.push_back(&item);
        // Keep factory / first battle ahead of street materials. Within each
        // group large pixel shaders get a head start on the background pool.
        auto heavy=[](const auto* a,const auto* b){return a->words>b->words;};
        std::stable_sort(order.begin(),order.begin()+115,heavy);
        std::stable_sort(order.begin()+115,order.end(),heavy);
        for(auto* r:order)Post([w,r]{
            const wchar_t* profile=nullptr;
            std::string hlsl;
            std::vector<uint8_t> code;
            if(!Dx11RecipeSource(w->archive,*r,hlsl,profile))++w->rejected;
            else if(FindHlsl(hlsl,profile,code,ShaderTarget::Dxbc))++w->hits;
            else if(CompileHlsl(hlsl,profile,code,ShaderTarget::Dxbc))++w->built;
            else ++w->rejected;
            if(--w->left==0)LOGR("D3D11 shader preparation: total %u cached %u built %u rejected %u in %llu ms",
                unsigned(std::size(dx11_recipes)),w->hits.load(),w->built.load(),w->rejected.load(),GetTickCount64()-w->start);
        });
    });
}
