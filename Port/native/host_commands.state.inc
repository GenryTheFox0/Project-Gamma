// USA 6534 device state. Draw, Clear and Resolve snapshot the same state
// through ReadRegisters. Keep scissor coordinates in full-surface pixels:
// D3D12Backend::GuestScissor intersects them with the current tile at draw.
// Emitting per-tile PM4, advancing RingWrite and kicking MakeSpace here
// would submit unrelated fences for a command the GPU never consumes.
namespace {
struct PCSurface {
    uint32_t dev;
    mutable uint64_t result=dev;
    static constexpr uint32_t colors=12440, depth=12456, viewport=12648, clip=12676;
    static constexpr uint32_t bindingFlags=10940, modeFlags=10943;
    static constexpr uint32_t targetInfo=10368, colorInfo=10372, depthInfo=10376;
    static constexpr uint32_t scissorTL=10436, scissorBR=10440;
    static constexpr uint32_t defaultViewport=0x8208C1D8, defaultClip=0x8208C1F0;
    static_assert(XDK_Device_RenderTargets==colors && XDK_Device_DepthStencil==depth);
    static_assert(XDK_Device_Reg2000==targetInfo && XDK_Device_Reg2080+4==scissorTL);
    uint32_t get(uint32_t at) const { return R32(dev+at); }
    void set(uint32_t at,uint32_t v) const { W32(dev+at,v); }
    void mark(uint64_t bits) const { W64(dev+16,R64(dev+16)|bits); }
    static float real(uint32_t raw) { return std::bit_cast<float>(raw); }
    void setf(uint32_t offset,float v) const { set(offset,std::bit_cast<uint32_t>(v)); }
    static int32_t integer(float v) {
        if(v>=2147483648.f)return INT32_MAX;
        if(!(v>-2147483648.f))return INT32_MIN;
        return int32_t(v);
    }
    // Preserve 32-bit wrapping at the title's signed clipping comparisons.
    static int32_t add(int32_t x,int32_t y){return int32_t(uint32_t(x)+uint32_t(y));}
    bool tiled() const {
        const uint8_t flags=R8(dev+bindingFlags);
        if(flags&16u)return true;
        if(!(flags&32u))return false;
        for(unsigned i=0;i<5;++i){
            const auto target=get(colors+i*4);
            if(target && target!=get(12728+i*4))return false;
        }
        return true;
    }
    void updateBindings() const {
        const auto flags=R8(dev+bindingFlags);
        const bool active=!get(12716) && !(flags&12) && !R8(dev+12187) && tiled();
        W8(dev+bindingFlags,uint8_t((flags&~1u)|unsigned(active)));
    }
    void setCorners(int32_t x,int32_t y,int32_t right,int32_t bottom) const {
        auto corner=[&](uint32_t where,int32_t x1,int32_t y1){
            set(where,(get(where)&0x80008000u)|(uint32_t(x1)&32767u)|((uint32_t(y1)&32767u)<<16));
        };
        corner(scissorTL,x,y);
        corner(scissorBR,right,bottom);
        // The title leaves the first tile selector in r3 on a tiled draw.
        if(tiled() && get(12748))result=3;
    }
    // All native target and scissor setters commit their bounds to the
    // register shadow first. A temporary rectangle during a console-only
    // resolve need not match that shadow and must not overwrite it.
    bool rebindScissor(int32_t x,int32_t y,int32_t right,int32_t bottom) const {
        const auto tl=get(scissorTL),br=get(scissorBR);
        if(((x^tl)|(y^(tl>>16))|(right^br)|(bottom^(br>>16)))&32767u)return false;
        setCorners(x,y,right,bottom);
        return true;
    }
    // Xenos dedicates a register partition to each shader stage. D3D12
    // allocates shader registers itself. The title still queries the split
    // and expects the same dirty banks after switching its rendering pass.
    void shaderPartition(uint32_t flags,uint32_t vs,uint32_t ps) const {
        if(!vs && !ps)vs=ps=64;
        const auto split=(get(10920)&~0x7F7F0u)|((vs&127u)<<12)|((ps&127u)<<4);
        set(10920,(flags&1u)?0u:split);
        resetShaderBanks();
        if(g_g3_qa){
            static std::atomic<uint64_t> changes{0};
            const auto n=changes.fetch_add(1,std::memory_order_relaxed)+1;
            if(n==1 || n%4096==0)LOGR("PC GPU: direct shader partitions=%llu vs=%u ps=%u",n,vs,ps);
        }
    }
    void resetShaderBanks() const {
        // 82873630 sets these exact masks before re-emitting scissor.
        mark((1ull<<44)|(7ull<<39)|(1ull<<37)|0x1809e8ull);
        W64(dev+24,R64(dev+24)|(1ull<<54)|(1ull<<35)|0x80000000ull);
        W64(dev+32,R64(dev+32)|(1ull<<35)|0x80000ull);
        const auto tl=get(scissorTL),br=get(scissorBR);
        setCorners(tl&32767u,(tl>>16)&32767u,br&32767u,(br>>16)&32767u);
    }
    void scissor(uint32_t address) const {
        const auto x=integer(real(get(viewport))), y=integer(real(get(viewport+4)));
        const auto right=add(x,integer(real(get(viewport+8))));
        const auto bottom=add(y,integer(real(get(viewport+12))));
        int32_t r[4]{};
        for(unsigned i=0;i<4;++i)r[i]=int32_t(R32(address+i*4));
        if(address!=dev+clip)for(unsigned i=0;i<4;++i)set(clip+i*4,uint32_t(r[i]));
        const bool enabled=get(11856)!=0;
        setCorners(enabled?std::max(x,r[0]):x,enabled?std::max(y,r[1]):y,
                   enabled?std::min(right,r[2]):right,enabled?std::min(bottom,r[3]):bottom);
    }
    void viewportFloats(float x,float y,float w,float h,float nearZ,float farZ) const {
        auto target=get(colors);
        if(!target)target=get(depth);
        if(!target)return;
        uint32_t width,height;
        if(tiled()){
            width=get(13180);height=get(13184);
        }else{
            const auto extent=R32(target+36);
            width=(extent>>18)+1;
            height=((extent>>3)&0x7fffu)+1;
        }
        auto clipped=[](float pos,float size,uint32_t bound){
            const auto a=integer(pos);
            const auto b=std::min(add(a,integer(size)),int32_t(bound));
            return int32_t(uint32_t(b)-uint32_t(a));
        };
        int32_t nx=clipped(x,w,width),ny=clipped(y,h,height);
        if(nx<0 || ny<0)nx=ny=0;
        setf(viewport,x);setf(viewport+4,y);
        setf(viewport+8,float(nx));setf(viewport+12,float(ny));
        setf(viewport+16,nearZ);setf(viewport+20,farZ);
        set(viewport+24,0);
        scissor(dev+clip);
        const float sx=float(nx)*0.5f,sy=float(ny)*0.5f;
        setf(10504,sx);setf(10508,sx+x);
        setf(10512,-sy);setf(10516,sy+y);
        setf(10520,farZ-nearZ);setf(10524,nearZ);
        mark(0x07E00000ull);
    }
    void viewportWords(uint32_t p) const {
        viewportFloats(float(R32(p)),float(R32(p+4)),float(R32(p+8)),float(R32(p+12)),
                       real(R32(p+16)),real(R32(p+20)));
    }
    void extent(uint32_t target) const {
        const uint32_t info=R32(target+24);
        const auto samples=(info>>16)&3u;
        set(10684,samples==0?0:samples==1?0x8001u:0xC003u);
        set(targetInfo,info);
        mark(1ull<<57);
        W64(dev+32,R64(dev+32)|(1ull<<36));
        for(unsigned i=0;i<4;++i)set(clip+i*4,R32(defaultClip+i*4));
        viewportWords(defaultViewport);
    }
    void color(uint32_t slot,uint32_t target) const {
        set(colors+slot*4,target);
        if(target){
            const uint32_t n=slot?slot+1:0; // the depth register occupies the gap
            const uint64_t dirty=1ull<<(56-n);
            uint32_t info=R32(target+28);
            result=R64(dev+16);
            const uint32_t format=(info>>16)&15;
            const uint32_t srgb=get(12028+4*slot);
            if((format==2 || format==3 || format==10 || format==12) && ((format>>3)^srgb)){
                const uint32_t mask=srgb-1;
                const uint32_t converted=(((format>>1)-3)&mask)|(((format+3)<<1)&~mask);
                info=(info&0xFFF0FFFFu)|((converted&15)<<16);
                W32(target+28,info);
                result=dirty;
            }
            set(colorInfo+n*4,info);
            mark(dirty);
        }
        if(slot==0){
            uint8_t flags=R8(dev+modeFlags)&0xF7;
            if(target){
                const auto f=(R32(target+28)>>16)&15;
                if(f==5 || f==7 || f==15){flags|=8;mark(0x100000);}
            }
            W8(dev+modeFlags,flags);
            const auto surface=target?target:get(depth);
            if(surface){result=dev;extent(surface);}
            updateBindings();
        }
        const uint32_t shift=slot*4;
        const uint32_t mask=target?(get(11860+shift)&15u):0;
        set(10460,(get(10460)&~(15u<<shift))|(mask<<shift));
        mark(1ull<<37);
    }
    void bindDepth(uint32_t target) const {
        set(depth,target);
        uint8_t flags=R8(dev+10942)&0xDF;
        if(target){
            if(!get(colors))extent(target);
            set(depthInfo,R32(target+28));
            const auto control=R32(target+32);
            set(10560,control);
            flags|=uint8_t((control&1u)<<5);
            if((R8(dev+modeFlags)&32) && tiled())
                set(targetInfo,(get(targetInfo)&0x3FFFFu)|(get(13172)<<18));
            mark(1ull<<55);
        }else{
            set(10560,get(10560)&~15u);
        }
        W8(dev+10942,flags);
        updateBindings();
        const uint32_t stencil=target?(get(11876)&1u):0;
        const uint32_t z=target?(get(11880)&1u):0;
        set(10548,(get(10548)&~3u)|(stencil<<1)|z);
        mark(0x20900);
    }
};
} // namespace

extern "C" bool GammaHostGraphicsCommand(uint32_t pc,PPCContext& ctx) {
    if(::hulk::xex6534::g_host_services.Enabled())return false;
    const uint32_t dev=uint32_t(ctx.r[3]),param=uint32_t(ctx.r[4]);
    if(pc==0x8287F2C0u && param>=4)return false;
    const PCSurface surface{dev};
    switch(pc){
        case 0x82873630u:surface.resetShaderBanks();break;
        case 0x82874AF8u:surface.shaderPartition(param,uint32_t(ctx.r[5]),uint32_t(ctx.r[6]));break;
        case 0x8287BCB0u:
            if(!surface.rebindScissor(int32_t(param),int32_t(ctx.r[5]),int32_t(ctx.r[6]),int32_t(ctx.r[7])))return false;
            break;
        case 0x8287E4C0u:surface.scissor(param);break;
        case 0x8287EE18u:
            // Restore the existing device state. Both tile selection and
            // scissor were already captured in the host-side shadow.
            DirtyAllBanks(dev);
            surface.result=R32(dev+48);
            break;
        case 0x8287EF10u:surface.viewportFloats(float(ctx.f[1]),float(ctx.f[2]),float(ctx.f[3]),
                                                float(ctx.f[4]),float(ctx.f[5]),float(ctx.f[6]));break;
        case 0x8287F188u:surface.viewportWords(param);break;
        case 0x8287F228u:surface.extent(param);break;
        case 0x8287F2C0u:surface.color(param,uint32_t(ctx.r[5]));break;
        case 0x8287F628u:surface.bindDepth(param);break;
        case 0x828802D0u:
            if(!PreparePcFrame(dev,param))return false;
            break;
        case 0x828829C8u:
            W32(dev+10916,(R32(dev+10916)&~0x3000u)|((param&3u)<<12));
            surface.result=R32(dev+48);
            break;
        case 0x828A0960u:
            InitializePcBanks(dev);
            surface.result=3650;
            break;
        case 0x8288CE50u:{
            uint32_t out=0;
            if(!RefreshForThread(ctx,param,uint32_t(ctx.r[5]),&out))return false;
            surface.result=out;
            break;
        }
        case 0x8288BFE8u:
            if(!RefreshUpload(param,uint32_t(ctx.r[5]),0,nullptr))return false;
            surface.result=0;
            break;
        default:return false;
    }
    ctx.r[3]=surface.result;
    if(g_g3_qa){
        static std::atomic<uint64_t> commands=0;
        const auto n=commands.fetch_add(1,std::memory_order_relaxed)+1;
        if(n==1 || n%16384==0)LOGR("PC GPU: direct surface commands=%llu last=%08X",n,pc);
    }
    return true;
}
