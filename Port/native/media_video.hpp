#pragma once
#include <algorithm>
#include <chrono>
#include <cstdint>
#include <filesystem>
#include <string>
extern "C" {
#include <libavformat/avformat.h>
#include <libavcodec/avcodec.h>
#include <libavutil/pixfmt.h>
#include <libswscale/swscale.h>
}
#ifndef GAMMA_VIDEO_LOG
#define GAMMA_VIDEO_LOG(...) ((void)0)
#endif
namespace gamma_media {
using Clock=std::chrono::steady_clock;
struct Decoder {
    AVFormatContext* file=nullptr;
    AVCodecContext* decoder=nullptr;
    AVFrame* frame=nullptr;
    AVPacket* packet=nullptr;
    SwsContext* conversion=nullptr;
    int video=-1;
    int64_t index=-1,frames=0;
    int64_t shown=-1;
    bool flushing=false, done=false, reported=false;
    double seconds=0, period=0;
    Clock::time_point last{};
    Decoder()=default;
    Decoder(const Decoder&)=delete;
    Decoder& operator=(const Decoder&)=delete;
    ~Decoder(){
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
        GAMMA_VIDEO_LOG("G3 native video %s %dx%d frames=%lld length=%.3f",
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
    bool output(uint8_t* pixels,uint32_t bytes,uint32_t stride,uint32_t number,int w,int h){
        if(!pixels||!decoder||number>100000 || w!=decoder->width || h!=decoder->height ||
           stride<uint32_t(w)*4 || stride>65536 || uint64_t(stride)*h>bytes || index>int64_t(number))return false;
        if(done)return int64_t(number)==shown;
        while(index<int64_t(number)){
            if(next()<0)return false;
        }
        if(frame->width!=w || frame->height!=h || frame->format<0)return false;
        conversion=sws_getCachedContext(conversion,w,h,AVPixelFormat(frame->format),w,h,AV_PIX_FMT_ARGB,
                                         SWS_BILINEAR,nullptr,nullptr,nullptr);
        if(!conversion)return false;
        uint8_t* out[4]={pixels,nullptr,nullptr,nullptr};
        const int pitch[4]={int(stride),0,0,0};
        if(sws_scale(conversion,frame->data,frame->linesize,0,h,out,pitch)!=h)return false;
        shown=number;
        last=Clock::now();
        if(number==0 || number%300==0)GAMMA_VIDEO_LOG("G3 decoded %d %dx%d pitch %u",int(number),w,h,stride);
        // Respect audio tails. Only confirm EOF when the mux metadata, the
        // actual decoder drain and the last guest frame number agree.
        if(frames>0 && index+1==frames && period>0){
            const int rc=next();
            if(rc==0){
                // Several shipped USM files contain one extra real picture.
                // Keep that decoded frame pending and show it on the next tick.
                frames=index+1;
                seconds=std::max(seconds,frames*period);
                return true;
            }
            if(rc!=AVERROR_EOF)return false;
            done=true;
            GAMMA_VIDEO_LOG("G3 native video final frame=%lld confirmed_eof=%d",(long long)index,done);
        }
        return true;
    }
};

}
