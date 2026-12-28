static void TraceBinding(const char* stage, const gpu::State& s,const gpu::DrawArgs& d,uint32_t dev) {
    if(!s.ps || !s.vs || !s.fetch || s.ps->hash!=0x732f343b610022f9ull || s.ps->info.textures.empty())return;
    uint32_t slot=s.ps->info.textures[0].fetch;
    const auto word=[&](uint32_t slot,uint32_t idx){uint32_t x;std::memcpy(&x,s.fetch+slot*24+idx*4,4);return __builtin_bswap32(x);};
    uint32_t addr=word(slot,1);
    std::string others;
    char tag[160];
    if(dev){
        {
            uint32_t o=R32(dev+0x3100);
            std::snprintf(tag,sizeof(tag),"obj=%08x ps=%08x vs=%08x cmd=%08x stride=%d prim=%d ",o,R32(dev+kDevPixelShader),R32(dev+kDevVertexShader),RecordingTo(dev),d.streams?1:0,d.prim);others+=tag;
            if(o>0x10000 && o<0xffffef00 && !(o&3) && mem::IsCommitted(o) && mem::IsCommitted(o+0x34)){
              std::snprintf(tag,sizeof(tag),"header=%08x-%08x-%08x-%08x-%08x-%08x ",R32(o+28),R32(o+32),R32(o+36),R32(o+40),R32(o+44),R32(o+48));others+=tag;
            }
        }
        for(uint32_t i=0;i<32;++i){
            auto a=word(i,1);
            if(a && i!=slot) {
                std::snprintf(tag,sizeof(tag),"%u=%08x,",i,a);others+=tag;
            }
        }
        // Titles may keep a CPU-side texture object reference in addition to
        // the register image. Check the texture header only on confirmed refs.
        for(uint32_t i=0x27a0;i<0x3400;i+=4){
            uint32_t o=R32(dev+i);
            if(o>0x10000 && o<0xffffef00 && !(o&3) && mem::IsCommitted(o) && mem::IsCommitted(o+0x34)) {
                const auto f1=R32(o+0x20),f2=R32(o+0x24);
                if(((f1&63)==20 && (f2&8191)==127 && ((f2>>13)&8191)==31) || (f1&0xfffff03f)==(addr&0xfffff03f)){
                    std::snprintf(tag,sizeof(tag),"[%x]%08x/%08x,",i,o,f1);others+=tag;
                }
            }
        }
    }
    LOGR("G3 bind %s dev=%08x slot=%u a=%08x count=%u vs=%016llx tex=%u fro=%08x src=%s",
         stage,dev,slot,addr,d.count,s.vs->hash,(unsigned)s.ps->info.textures.size(),word(slot,0),others.c_str());
}
