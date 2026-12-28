// Native movie audio and video share a clock. EoR owns the input, subtitles,
// current texture pair and transitions to the next scene.
#define NOMINMAX
#include <windows.h>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <algorithm>
#include <chrono>
#include <filesystem>
#include <string>
#include <mutex>
#include <memory>
#include <vector>
#include "cpu/ppc_context.h"
#include "kernel/kernel.h"
#include "kernel/memory.h"
#include "media_sound.h"
#include "audio/xaudio2.h"
#include "core/log.h"
#include "app/app.h"
#define GAMMA_VIDEO_LOG(...) LOGR(__VA_ARGS__)
#include "media_video.hpp"

namespace gamma_movie {
using Clock = std::chrono::steady_clock;
struct Surface {
    uint32_t player, dst, pitch, bytes;
};
static thread_local Surface current{};
struct Stream : gamma_media::Decoder {
    uint32_t player=0;
    bool copy(const Surface& dst,uint32_t number,int w,int h,uint8_t* base){
        if(!dst.dst||!dst.bytes||uint64_t(dst.dst)+dst.bytes>0x100000000ull ||
           !mem::IsCommitted(dst.dst)||!mem::IsCommitted(dst.dst+dst.bytes-1))return false;
        if(!output(base+dst.dst,dst.bytes,dst.pitch,number,w,h))return false;
        player=dst.player;return true;
    }
};
static std::mutex guard;
static std::unique_ptr<Stream> stream;
static std::string path;
static bool pending=false;
static std::shared_ptr<gamma_media::Sound> clip;
static std::atomic<bool> owned=false;
void Release(){
    std::lock_guard lock(guard);
    owned=false;gamma_media::Stop();clip.reset();stream.reset();pending=false;
}
void Open(const std::string& name){
    std::lock_guard lock(guard);
    owned=false;gamma_media::Stop();clip.reset();stream.reset();
    path=name;
    pending=!std::getenv("GAMMA_LEGACY_USM");
}
#include "media_tick.inc"
bool Drained(uint32_t player){
    std::lock_guard lock(guard);
    if(!stream || !stream->done || !player || stream->player!=player)return false;
    const auto& s=*stream;
    double elapsed=std::chrono::duration<double>(Clock::now()-s.last).count();
    // Give the original player time to close itself, including the final
    // audio samples. Hand control back to EoR only after an actual EOF.
    if(elapsed<std::max(0., s.seconds-s.period*double(s.index))+.35)return false;
    if(!s.reported){
        LOGR("G3 EOS title handoff frame=%lld drained=%.3f",(long long)s.index,elapsed);
        stream->reported=true;
    }
    return true;
}
} // namespace gamma_movie

// This entry is called by EoR with a locked 32-bit ARGB movie texture.
extern "C" void __imp__sub_8284CE78(PPCContext&,uint8_t*);
extern "C" void sub_8284CE78(PPCContext& ctx,uint8_t* base) {
    using namespace gamma_movie;
    const auto saved=current;
    current={uint32_t(ctx.r[3]),uint32_t(ctx.r[4]),uint32_t(ctx.r[5]),uint32_t(ctx.r[6])};
    __imp__sub_8284CE78(ctx,base);
    current=saved;
}
// Called exactly where the old YUV converter would write into that texture.
extern "C" bool GammaMovieFrame(uint8_t* base, uint32_t number, uint32_t w, uint32_t h,
                                uint32_t dst, uint32_t pitch) {
    using namespace gamma_movie;
    if(!current.dst || dst!=current.dst || current.pitch!=pitch)return false;
    std::lock_guard lock(guard);
    if(pending){
        pending=false;
        auto movie=std::make_unique<Stream>();
        if(movie->open(path))stream=std::move(movie);
        else LOGR("G3 video fallback: stream unavailable");
    }
    if(!stream)return false;
    if(stream->copy(current,number,int(w),int(h),base)){
        if(!owned && stream->shown==0 && stream->frames>0 && stream->period>0){
            unsigned language=app::Get().language==app::kFrench?3:0;
            auto track=gamma_media::LoadSound(path,language);
            if(!track&&language){language=0;track=gamma_media::LoadSound(path,0);}
            if(track&&track->frames()&&stream->frames<=100000){
                stream->seconds=std::max(stream->seconds,double(track->frames())/48000.);
                if(std::getenv("GAMMA_QA_MUTE"))LOGR("PC stream: selected movie channel %u",language);
                clip=std::move(track);
                LOGR("GAMMA PC movie: audio clock %llu, player %08X",(unsigned long long)clip->frames(),current.player);
                gamma_media::Play(clip);owned=true;
            }
        }
        return true;
    }
    LOGR("G3 video fallback: request=%u actual=%lld size=%ux%u pitch=%u bytes=%u",
         number,(long long)stream->index,w,h,pitch,current.bytes);
    stream.reset();
    return false;
}
