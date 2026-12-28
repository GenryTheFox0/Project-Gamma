// Beta 2 identified the EoR permutation shader as XXH3 5C116C0F3A34DE24
// in the US GameStop shader container. The native backend reads host-order
// uint32_t words. Match only the 42-word shader, not other VPOS users.
    auto program=Translator(stage, code, dwords, opt, info, target).Translate();
    if (stage==ShaderStage::Pixel && opt.vpos_reg>=0 && dwords==42 &&
        Hash64(code,dwords*4)==0xb805216bd18a4a3aull && !std::getenv("GAMMA_COMPARE_OLD_GRID")) {
        const std::string source="float2 vpos = floor(i.pos.xy * g_vpos_scale);";
        const auto pos=program.find(source);
        if(pos!=std::string::npos) {
            program.replace(pos,source.size(),"float2 vpos = float2(0,0); // EoR: no 4x4 permutation on host colour");
            static bool once=[](){ LOGR("G3 native FX: 5C116C0F3A34DE24, host colour phase fixed");return true;}();
        }
    }
    return program;
