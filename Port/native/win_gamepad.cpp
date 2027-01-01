// Direct title entry points. All device selection, events, hotplug and
// vibration are PC-owned. Convert the final report at the game's ABI boundary.
#include "win_gamepad.h"
#include "pc_host.h"
#include "paths.h"
namespace kernel {uint32_t GammaLocalSignIn(uint32_t,uint32_t);}
namespace xam {uint32_t Complete(uint32_t,uint32_t,uint32_t);}
#include "core/input.h"
#include <chrono>
#include <cstdlib>
#include <atomic>
#include <array>
#include <mutex>
#include <cstring>
#include <windows.h>
extern std::atomic<bool> gamma_qa_mission;
extern "C" bool GammaTestMenuReady();
extern "C" uint16_t GammaProcessUI(PPCContext&,uint8_t*,uint16_t,int16_t&,int16_t&);
// GAMMA_TEST_PATH
namespace gamma_pc {
namespace {
int device(uint32_t slot) { return slot==0xff?0:slot<4?int(slot):-1; }
void store16(uint8_t* d,uint16_t x){d[0]=uint8_t(x>>8);d[1]=uint8_t(x);}
void store32(uint8_t* d,uint32_t x){store16(d,uint16_t(x>>16));store16(d+2,uint16_t(x));}
uint16_t read16(const uint8_t* d){return uint16_t((d[0]<<8)|d[1]);}
uint32_t read32(const uint8_t* d){return (uint32_t(read16(d))<<16)|read16(d+2);}
using State=std::array<uint8_t,12>;
State serialize(const input::Pad& p){
    State state{};auto* d=state.data();
    store16(d,p.buttons);
    d[2]=p.left_trigger; d[3]=p.right_trigger;
    store16(d+4,uint16_t(p.lx));store16(d+6,uint16_t(p.ly));
    store16(d+8,uint16_t(p.rx));store16(d+10,uint16_t(p.ry));
    return state;
}
struct Report {std::mutex lock; State last{}; uint32_t seq=0;};
Report reports[4];
uint8_t* output(PPCContext& ctx,uint8_t* b,uint32_t bytes) {
    auto offset=uint32_t(ctx.r[5]);
    if(offset<65536||offset>0xffffffffu-bytes){ctx.r[3]=ERROR_INVALID_PARAMETER;return nullptr;}
    return b+offset;
}
}
void LocalSignIn(PPCContext& ctx,uint8_t*){
    // Session already selected at process launch. No dashboard overlay,
    // fabricated window focus event or network login is involved.
    ctx.r[3]=kernel::GammaLocalSignIn(uint32_t(ctx.r[3]),uint32_t(ctx.r[4]));
}
void LocalStorage(PPCContext& ctx,uint8_t* base){
    namespace fs=std::filesystem;
    const auto at=uint32_t(ctx.r[7]);
    const auto overlapped=uint32_t(ctx.r[8]);
    std::error_code ec;
    auto directory=gamma_paths::saves();
    DWORD rc=ERROR_SUCCESS;
    if(at<65536||at>0xfffffffb)rc=ERROR_INVALID_PARAMETER;
    else if(!fs::is_directory(directory,ec)||ec)rc=ERROR_PATH_NOT_FOUND;
    else {
        const auto free=fs::space(directory,ec).available;
        if(ec)rc=ERROR_ACCESS_DENIED;
        else if(free<uint32_t(ctx.r[6]))rc=ERROR_DISK_FULL;
        else store32(base+at,1); // title's token for the selected local profile
    }
    ctx.r[3]=xam::Complete(overlapped,rc,0);
}
// Return the connected slot in r3, or report the error to the title and return -1. Slot 0 also has the keyboard.
int connected(PPCContext& ctx){
    const int slot=device(uint32_t(ctx.r[3]));
    if(slot>=0&&(!slot||input::Poll(slot).connected))return slot;
    ctx.r[3]=ERROR_DEVICE_NOT_CONNECTED;return -1;
}
void Devices(PPCContext& ctx,uint8_t* base){
    const int slot=connected(ctx);if(slot<0)return;
    auto* out=output(ctx,base,20);if(!out)return;
    std::memset(out,0,20);out[0]=1;out[1]=1;
    store16(out+4,0xf3ff);out[6]=out[7]=255;
    for(int i=8;i<16;i+=2)store16(out+i,32767);
    if(input::PadConnected(slot)){store16(out+16,65535);store16(out+18,65535);}
    ctx.r[3]=ERROR_SUCCESS;
}
void Controls(PPCContext& ctx,uint8_t* base){
    const int port=device(uint32_t(ctx.r[3]));
    if(port<0){ctx.r[3]=ERROR_DEVICE_NOT_CONNECTED;return;}
    auto* out=output(ctx,base,16);if(!out)return;
    input::Pad p=ReadControls(port);
    // GAMMA_QA_PULSES
    if(!p.connected){ctx.r[3]=ERROR_DEVICE_NOT_CONNECTED;return;}
    if(port==0)p.buttons=GammaProcessUI(ctx,base,p.buttons,p.ly,p.lx);
    auto& r=reports[port];
    const auto state=serialize(p);
    {
        std::lock_guard guard(r.lock);
        if(state!=r.last){r.last=state;++r.seq;}
        store32(out,r.seq);
        std::memcpy(out+4,state.data(),state.size());
    }
    ctx.r[3]=ERROR_SUCCESS;
}
void Vibration(PPCContext& ctx,uint8_t* base){
    const int slot=connected(ctx);if(slot<0)return;
    const auto* speeds=output(ctx,base,4);if(!speeds)return;
    if(input::PadConnected(slot))input::Rumble(slot,read16(speeds),read16(speeds+2));
    ctx.r[3]=ERROR_SUCCESS;
}
void TextEvent(PPCContext& ctx,uint8_t* base){
    const auto at=uint32_t(ctx.r[3]);
    const auto flags=uint32_t(ctx.r[4]);
    if(at<65536||at>0xfffffffb){ctx.r[3]=ERROR_INVALID_PARAMETER;return;}
    auto* out=output(ctx,base,8);if(!out)return;
    const auto wanted=read32(base+at);
    input::Keystroke k{};
    if(!(flags&2)||(!(flags&0x40000000)&&wanted!=255&&wanted!=0)||!input::TakeKeystroke(k)){
        ctx.r[3]=4306;return;
    }
    store16(out,k.vk);store16(out+2,k.unicode);store16(out+4,k.flags);
    out[6]=out[7]=0;store32(base+at,0);ctx.r[3]=ERROR_SUCCESS;
}
}
