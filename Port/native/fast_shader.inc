// On a cache hit DXIL and the game's own reflection data are sufficient.
// The default ShaderInfo is the same except for vertex export mapping.
static bool GammaUseProgram(const Shader& src,const ShaderOptions& opt,Variant& v){
    if(opt.motion || src.info.unknown || !opt.sampler_heap)return false;
    for(const auto& item:gamma_known){
        if(item.identity!=src.hash || item.words!=src.code.size() ||
           item.pixel!=uint32_t(src.stage==ShaderStage::Pixel) ||
           std::memcmp(&opt,item.opts.data(),sizeof(opt))!=0)continue;
        if(!FindDxil(item.hlsl,v.dxil) || v.dxil.empty())return false;
        v.info=src.info;
        if(src.stage==ShaderStage::Vertex){
            uint32_t mask=0;
            for(unsigned i=0;i<16;++i)
                if(src.info.exports&(1u<<i))mask|=1u<<(opt.export_map[i]&15u);
            v.info.exports=mask;
        }
        v.key=Hash64(v.dxil.data(),v.dxil.size());
        return true;
    }
    return false;
}
