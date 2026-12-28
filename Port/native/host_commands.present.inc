// The USA title calls 82880770 -> 828802D0 on every frame, immediately
// before its real Swap. The old implementation emitted a flip callback and
// two WAIT_REG_MEM packets to a ring that the PC display does not read.
// The render owner consumes the preceding batch here; the existing swap
// queues the only Present, and the independent Windows clock owns vblank.
namespace {
bool PreparePcFrame(uint32_t dev,uint32_t mode) {
    // Keep the original profiler/time-stamp path and nonstandard flip modes.
    if(mode || R32(dev+21652)==2)return false;
    std::lock_guard lock(g_lock);
    ::hulk::xex6534::SetPredication(dev,0,
        [](uint32_t a){return R8(a);},[](uint32_t a){return R32(a);},
        [](uint32_t a,uint8_t v){W8(a,v);},[](uint32_t a,uint32_t v){W32(a,v);});
    g_tiling.select=0;
    if(g_backend)g_backend->PassSignals();
    W8(dev+10941,R8(dev+10941)|0x10u);
    if(g_g3_qa){
        static uint64_t frames=0;
        if(++frames==1 || frames%300==0)LOGR("PC GPU: frame preparations=%llu",frames);
    }
    return true;
}

void DirtyAllBanks(uint32_t dev) {
    for(unsigned i=0;i<5;++i)W64(dev+i*8,UINT64_MAX);
}

// Original defaults of the supplied 6534 device, including the 26 texture
// and 18 vertex fetch descriptors. The hardware training and scratch MMIO
// register packet at 828A0A70 is not part of the device's CPU-visible state.
void InitializePcBanks(uint32_t dev) {
    W64(dev+11824,UINT32_MAX);
    for(unsigned i=0;i<26;++i){
        const auto addr=dev+1152+i*24;
        W32(addr,R32(addr)&~3u);
    }
    for(unsigned i=0;i<18;++i){
        const auto addr=dev+1776+i*8;
        W32(addr,(R32(addr)&~3u)|1u);
    }
    W32(dev+10428,0x20002000u);
    W32(dev+10604,8);
    W32(dev+10708,0x000ff000u);
    W32(dev+10712,0x000ff100u);
    W32(dev+10564,R32(dev+10564)|0x80000u);
    W32(dev+10628,14);
    W32(dev+10580,4);
    W32(dev+10688,4);
    W32(dev+10768,14);
    W32(dev+10772,16);
    W32(dev+10568,R32(dev+10568)|0x10000u);
    W32(dev+10444,0x00ffffffu);
    W32(dev+10824,2);
    DirtyAllBanks(dev);
    W32(dev+10916,14);
}
} // namespace

// A batch boundary only. It never advances a guest fence or pretends the
// GPU completed it. The original 82885C00 wait remains after this point.
extern "C" bool GammaSubmitDeviceBatch() {
    if(::hulk::xex6534::g_host_services.Enabled())return false;
    std::lock_guard lock(g_lock);
    if(g_backend)g_backend->PassSignals();
    return true;
}

// 82886CBC..82886DEC is also the only startup producer of a separate
// 19-word primary-ring record. An attached debugger can subscribe to that
// exact payload; leave that path intact. For the desktop renderer, keep
// the CPU-visible limits and the empty index initialized at 82886C64.
extern "C" bool GammaInitializeSubmission(uint32_t dev) {
    if(::hulk::xex6534::g_host_services.Enabled() || R32(dev+21532) ||
       R32(dev+21676) || R32(dev+10952) || R32(dev+14900)<19)return false;
    W16(dev+10924,1);
    W16(dev+10926,2048);
    if(g_g3_qa)LOGR("PC GPU: initialized empty submission queue");
    return GammaSubmitDeviceBatch();
}
