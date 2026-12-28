// Variants encountered through the first battle. Store only offsets and
// linkage options, read the player's actual bytecode. Share the regular
// DXIL cache with first use and leave unfamiliar materials on the normal path.
struct GammaVariantRecipe {
    uint64_t identity;
    HlslKey hlsl;
    uint32_t offset;
    uint32_t words;
    uint32_t pixel;
    std::array<uint8_t,sizeof(ShaderOptions)> opts;
};
static constexpr GammaVariantRecipe gamma_known[]={
#include "shader_list.inc"
};
struct GammaWarm {
    std::function<void()> finish;
    std::vector<uint8_t> archive;
    std::atomic<uint32_t> todo{}, ready{}, bad{}, found{}, compiled{};
    ULONGLONG start=GetTickCount64();
    void complete(bool ok){
        if(!ok)++bad;
        if(++ready==todo.load()){LOGR("G3 shader preparation: total %u cached %u built %u rejected %u in %llu ms",
           todo.load(),found.load(),compiled.load(),bad.load(),GetTickCount64()-start);finish();}
    }
};
static void GammaWarmShaders(std::function<void()> finish){
    if (std::getenv("GAMMA_COMPARE_LAZY_SHADERS")) return;
    auto work=std::make_shared<GammaWarm>();
    work->finish=std::move(finish);
    work->todo=uint32_t(std::size(gamma_known));
    std::vector<const GammaVariantRecipe*> pending;
    std::vector<uint8_t> test;
    for(const auto& item:gamma_known) {
        if(FindDxil(item.hlsl,test)) {++work->found;work->complete(true);}
        else pending.push_back(&item);
    }
    if(pending.empty())return;
    std::ifstream input(gamma_paths::title()/L"data/xenon/SHADEREF.ARC",std::ios::binary|std::ios::ate);
    if(!input || input.tellg()<=0 || input.tellg()>32*1024*1024){if(work->finish)work->finish();return;}
    work->archive.resize(size_t(input.tellg()));
    input.seekg(0);
    if(!input.read(reinterpret_cast<char*>(work->archive.data()),std::streamsize(work->archive.size()))){if(work->finish)work->finish();return;}
    LOGR("G3 shader preparation: %zu missing variants",pending.size());
    // Start the substantial pixel shaders first. Ordinary runtime compiles
    // are still synchronous for a cache miss, so no draw is silently omitted.
    std::stable_sort(pending.begin(),pending.end(),[](auto* a,auto* b){return a->words>b->words;});
    for(const auto* recipe:pending){
        Post([work,recipe]{
            const auto& id=*recipe;
            const size_t bytes=size_t(id.words)*4;
            if(id.offset+bytes>work->archive.size()){work->complete(false);return;}
            std::vector<uint32_t> code(id.words);
            auto* p=work->archive.data()+id.offset;
            for(size_t n=0;n<code.size();++n)code[n]=Be32(p+4*n);
            if(Hash64(code.data(),bytes)!=id.identity){work->complete(false);return;}
            static_assert(sizeof(ShaderOptions)==84 && std::is_trivially_copyable_v<ShaderOptions>);
            ShaderOptions opt;
            std::memcpy(&opt,id.opts.data(),sizeof(opt));
            ShaderInfo info;
            auto stage=id.pixel?ShaderStage::Pixel:ShaderStage::Vertex;
            auto hlsl=TranslateShader(stage,code.data(),code.size(),opt,info);
            const wchar_t* profile=id.pixel?L"ps_6_0":L"vs_6_0";
            auto actual=KeyHlsl(hlsl,profile);
            if(actual.key!=id.hlsl.key || actual.check!=id.hlsl.check){work->complete(false);return;}
            std::vector<uint8_t> dxil;
            bool ok=CompileHlsl(hlsl,profile,dxil);
            if(ok)++work->compiled;
            work->complete(ok);
        });
    }
}
