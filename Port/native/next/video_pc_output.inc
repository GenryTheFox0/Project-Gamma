// The game composes to a logical backbuffer. The Windows window and DXGI
// swap chain choose their actual resolution independently (including resize).
// Keep this layout in step with the existing game camera, HUD and ramp.
namespace gamma_video {
using namespace kernel;
namespace {
struct Canvas { uint32_t width,height; bool wide; };
Canvas canvas() {
    return app::Widescreen() ? Canvas{1280,720,true} : Canvas{640,480,false};
}
}

uint32_t mode(uint32_t address) {
    const auto d=canvas();
    std::memset(HostPtr(address),0,0x30);
    W32(address,d.width);
    W32(address+4,d.height);
    W32(address+12,d.wide);
    W32(address+16,d.wide);
    W32(address+20,std::bit_cast<uint32_t>(float(kRefreshHz)));
    W32(address+24,1);
    return 0;
}

uint32_t display(uint32_t address) {
    const auto d=canvas();
    std::memset(HostPtr(address),0,0x58);
    W16(address+72,uint16_t(d.width));
    W16(address+74,uint16_t(d.height));
    W16(address+86,uint16_t(d.width));
    return 0;
}

uint32_t flags() { return canvas().wide ? 3u : 0u; }

uint32_t curve(uint32_t type,uint32_t power) {
    // SendRamp and the desktop color pass use the original BT.709 LUT.
    W32(type,2);
    W32(power,std::bit_cast<uint32_t>(1.0f/0.45f));
    return 0;
}

uint32_t attach(uint32_t proc,uint32_t device) {
    const uint64_t binding=proc ? (uint64_t(proc)<<32)|device : 0;
    pcPresentation.store(binding,std::memory_order_release);
    if(binding) {
        std::call_once(pcClockStarted,StartWindowsClock);
        pcPresentation.notify_one();
        if(std::getenv("GAMMA_QA_MUTE"))
            LOGR("PC presentation: callback %08x, direct=%d",proc,int(proc==0x82884ef8u));
    }
    return 0;
}

uint32_t start(uint32_t device) {
    // The title has a single display owner. Its spin word is also used by
    // game-side readers and must be cleared before the worker can run.
    W32(device+16712,0);
    attach(0x82884ef8u,device);
    return 1;
}

uint32_t dimensions(uint32_t device) {
    const auto d=canvas();
    W32(device+21540,d.width);
    W32(device+21544,d.height);
    W32(device+21548,d.width);
    return 0;
}
} // namespace gamma_video
