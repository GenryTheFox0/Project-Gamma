    static const bool trace=std::getenv("GAMMA_COLLECT_SHADER_USAGE") && std::getenv("GAMMA_QA_MUTE");
    if (trace) {
        const auto k=KeyHlsl(hlsl,profile);
        static_assert(sizeof(ShaderOptions)==84);
        if(auto* f=std::fopen("shader_usage.bin","ab")){
            const uint32_t meta=uint32_t(s->stage) | uint32_t(s->code.size())<<8;
            std::fwrite(&s->hash,8,1,f);
            std::fwrite(&meta,4,1,f);
            std::fwrite(&opt,sizeof opt,1,f);
            std::fwrite(&k.key,8,1,f);
            std::fwrite(&k.check,8,1,f);
            std::fclose(f);
        }
        LOGR("G3 program %016llx words=%zu stage=%d vpos=%d",s->hash,s->code.size(),int(s->stage),int(opt.vpos_reg));
    }
