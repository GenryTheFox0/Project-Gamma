// GAMMA PC .USM video bridge. EoR still owns the playback timeline, input,
// subtitles, the sound driver, the surface ring, and level transitions.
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
#include "core/log.h"
extern "C" {
#include <libavformat/avformat.h>
#include <libavcodec/avcodec.h>
#include <libavutil/pixfmt.h>
#include <libswscale/swscale.h>
}

namespace gamma_movie {
using Clock = std::chrono::steady_clock;
struct Surface {
    uint32_t player, dst, pitch, bytes;
};
static thread_local Surface current{};
struct Stream {
    AVFormatContext* file=nullptr;
    AVCodecContext* decoder=nullptr;
    AVFrame* frame=nullptr;
    AVPacket* packet=nullptr;
    SwsContext* conversion=nullptr;
    int video=-1;
    int64_t index=-1,frames=0;
    uint32_t player=0;
    bool flushing=false, done=false, reported=false;
    double seconds=0, period=0;
    Clock::time_point last{};
    ~Stream(){
        sws_freeContext(conversion);
        av_frame_free(&frame);av_packet_free(&packet);
        avcodec_free_context(&decoder);
        avformat_close_input(&file);
    }
    bool open(const std::string& path){
        const auto demux=av_find_input_format("usm");
        if(!demux)return false;
        auto native=std::filesystem::path(path).u8string();
        if(avformat_open_input(&file,reinterpret_cast<const char*>(native.c_str()),demux,nullptr)<0) return false;
        // Only video is decoded here. The original sound and subtitle clocks
        // remain live. Do not spend multiple seconds of audio guessing an
        // unsupported stream or let the probe seek through a whole cutscene.
        file->probesize=262144;
        file->max_analyze_duration=150000;
        for(unsigned i=0;i<file->nb_streams;++i)
            if(file->streams[i]->codecpar->codec_type!=AVMEDIA_TYPE_VIDEO)
                file->streams[i]->discard=AVDISCARD_ALL;
        if(avformat_find_stream_info(file,nullptr)<0)return false;
        video=av_find_best_stream(file,AVMEDIA_TYPE_VIDEO,-1,-1,nullptr,0);
        if(video<0)return false;
        AVStream* v=file->streams[video];
        auto* params=v->codecpar;
        if(params->codec_id!=AV_CODEC_ID_MPEG1VIDEO && params->codec_id!=AV_CODEC_ID_MPEG2VIDEO)return false;
        if(params->width<1 || params->height<1 || params->width>4096 || params->height>2160)return false;
        const AVCodec* codec=avcodec_find_decoder(params->codec_id);
        if(!codec || !(decoder=avcodec_alloc_context3(codec)) || avcodec_parameters_to_context(decoder,params)<0) return false;
        decoder->thread_count=2;
        if(avcodec_open2(decoder,codec,nullptr)<0)return false;
        frame=av_frame_alloc();packet=av_packet_alloc();
        if(!frame||!packet)return false;
        frames=v->nb_frames;
        AVRational rate=av_guess_frame_rate(file,v,nullptr);
        if(rate.num>0 && rate.den>0)period=double(rate.den)/rate.num;
        seconds=frames*period;
        for(unsigned i=0;i<file->nb_streams;++i){
            auto* s=file->streams[i];
            if (s->duration>0 && s->time_base.den>0)
                seconds=std::max(seconds,s->duration*av_q2d(s->time_base));
        }
        LOGR("G3 native video %s %dx%d frames=%lld length=%.3f",
             std::filesystem::path(path).filename().string().c_str(),params->width,params->height,
             (long long)frames,seconds);
        return true;
    }
    // A packet may contain no image, and one image remains delayed until drain.
    int next(){
        for(;;){
            int ret=avcodec_receive_frame(decoder,frame);
            if(ret>=0){ ++index;return 0; }
            if(ret!=AVERROR(EAGAIN) || flushing)return ret;
            for(;;){
                ret=av_read_frame(file,packet);
                if(ret==AVERROR_EOF){
                    flushing=true;
                    ret=avcodec_send_packet(decoder,nullptr);
                    if(ret<0 && ret!=AVERROR_EOF)return ret;
                    break;
                }
                if(ret<0)return ret;
                if(packet->stream_index!=video){av_packet_unref(packet);continue;}
                ret=avcodec_send_packet(decoder,packet);
                av_packet_unref(packet);
                if(ret<0)return ret;
                break;
            }
        }
    }
    bool copy(const Surface& dst, uint32_t number,int w,int h,uint8_t* base){
        if(number>100000 || w!=decoder->width || h!=decoder->height ||
           dst.pitch<uint32_t(w)*4 || dst.pitch>65536 ||
           uint64_t(dst.pitch)*h>dst.bytes || uint64_t(dst.dst)+dst.bytes>0x100000000ull ||
           index>int64_t(number) || !mem::IsCommitted(dst.dst) ||
           !mem::IsCommitted(dst.dst+dst.bytes-1))return false;
        if(done)return int64_t(number)==index;
        while(index<int64_t(number)){
            if(next()<0)return false;
        }
        if(frame->width!=w || frame->height!=h || frame->format<0)return false;
        conversion=sws_getCachedContext(conversion,w,h,AVPixelFormat(frame->format),w,h,AV_PIX_FMT_ARGB,
                                         SWS_BILINEAR,nullptr,nullptr,nullptr);
        if(!conversion)return false;
        uint8_t* out[4]={base+dst.dst,nullptr,nullptr,nullptr};
        const int pitch[4]={int(dst.pitch),0,0,0};
        if(sws_scale(conversion,frame->data,frame->linesize,0,h,out,pitch)!=h)return false;
        player=dst.player;
        last=Clock::now();
        if(number==0 || number%300==0)LOGR("G3 decoded %d %dx%d pitch %u",int(number),w,h,dst.pitch);
        // Respect audio tails. Only confirm EOF when the mux metadata, the
        // actual decoder drain and the last guest frame number agree.
        if(frames>0 && index+1==frames && period>0){
            const int rc=next();
            done=rc==AVERROR_EOF;
            LOGR("G3 native video final frame=%lld confirmed_eof=%d",(long long)index,done);
        }
        return true;
    }
};
static std::mutex guard;
static std::unique_ptr<Stream> stream;
static std::string path;
static bool pending=false;
// Scope the CRI demux scheduling workaround to each movie. Never extend a
// user-specified CPU mask, nor change an unrelated process or system policy.
static DWORD_PTR prior=0, limited=0;
void Release(){
    std::lock_guard lock(guard);
    if(prior){
        DWORD_PTR mask=0,system=0;
        if(GetProcessAffinityMask(GetCurrentProcess(),&mask,&system) && mask==limited) {
            if(!SetProcessAffinityMask(GetCurrentProcess(),prior)) {
                LOGR("G3 movie CPU restore error %lu",GetLastError());
                return;
            }
            LOGR("G3 movie finished; original CPU mask restored %llx",(unsigned long long)prior);
        }
        prior=limited=0;
    }
    stream.reset();
    pending=false;
}
void Open(const std::string& name){
    std::lock_guard lock(guard);
    stream.reset();
    if (!prior && !std::getenv("GAMMA_MOVIES_MULTICORE")){
        DWORD_PTR mask=0,system=0;
        if(GetProcessAffinityMask(GetCurrentProcess(),&mask,&system) && (mask&(mask-1))) {
            const DWORD_PTR single=mask & (~mask+1);
            if(SetProcessAffinityMask(GetCurrentProcess(),single)){
                prior=mask;limited=single;
                LOGR("G3 CRI movie temporary scheduling %llx -> %llx",(unsigned long long)prior,(unsigned long long)limited);
            }
        }
    }
    path=name;
    pending=!std::getenv("GAMMA_LEGACY_USM");
}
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
    if(stream->copy(current,number,int(w),int(h),base))return true;
    LOGR("G3 video fallback: request=%u actual=%lld size=%ux%u pitch=%u bytes=%u",
         number,(long long)stream->index,w,h,pitch,current.bytes);
    stream.reset();
    return false;
}
