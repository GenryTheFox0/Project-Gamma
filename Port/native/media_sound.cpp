#include "pc_stream.hpp"
#include "media_sound.h"
#include <algorithm>
#include <array>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <mutex>
extern "C" {
#include <libavcodec/avcodec.h>
#include <libavutil/channel_layout.h>
#include <libavutil/mem.h>
#include <libavutil/samplefmt.h>
}
namespace gamma_media {
namespace {
uint32_t be16(const uint8_t* v){return uint32_t(v[0])*256+v[1];}
uint32_t be32(const uint8_t* v){return (be16(v)<<16)+be16(v+2);}
std::mutex busLock;
std::shared_ptr<Sound> playing;

struct Decoder {
    AVCodecContext* codec=nullptr;
    AVPacket* packet=nullptr;
    AVFrame* frame=nullptr;
    ~Decoder(){av_frame_free(&frame);av_packet_free(&packet);avcodec_free_context(&codec);}
    bool open(const uint8_t* p,size_t n){
        auto* adx=avcodec_find_decoder(AV_CODEC_ID_ADPCM_ADX);
        if(!adx)return false;
        codec=avcodec_alloc_context3(adx);packet=av_packet_alloc();frame=av_frame_alloc();
        if(!codec||!packet||!frame)return false;
        codec->extradata=(uint8_t*)av_mallocz(n+AV_INPUT_BUFFER_PADDING_SIZE);
        if(!codec->extradata)return false;
        std::memcpy(codec->extradata,p,n);codec->extradata_size=int(n);
        codec->sample_rate=48000;
        av_channel_layout_default(&codec->ch_layout,2);
        return avcodec_open2(codec,adx,nullptr)>=0;
    }
    bool decode(const uint8_t* p,size_t n,Sound& clip){
        if(!n||n>0x10000||av_new_packet(packet,int(n))<0)return false;
        std::memcpy(packet->data,p,n);
        int rc=avcodec_send_packet(codec,packet);
        av_packet_unref(packet);
        if(rc<0)return false;
        while((rc=avcodec_receive_frame(codec,frame))>=0){
            if(frame->format!=AV_SAMPLE_FMT_S16P||frame->ch_layout.nb_channels!=2||
               frame->sample_rate!=48000||frame->nb_samples<=0||frame->nb_samples>65536)return false;
            const auto* l=(const int16_t*)frame->extended_data[0];
            const auto* r=(const int16_t*)frame->extended_data[1];
            for(int i=0;i<frame->nb_samples;++i){clip.pcm.push_back(l[i]);clip.pcm.push_back(r[i]);}
            av_frame_unref(frame);
        }
        return rc==AVERROR(EAGAIN)||rc==AVERROR_EOF;
    }
};
}
std::shared_ptr<Sound> LoadSound(const std::string& path,unsigned channel) {
    // The local USA streams use ADX in @SFA. The video demuxer reports
    // this as an unknown audio track. Read and validate that channel only.
    std::unique_ptr<FILE,decltype(&std::fclose)> input(_wfopen(std::filesystem::path(path).c_str(),L"rb"),&std::fclose);
    if(!input)return {};
    gamma_files::View file;
    if(!file.open(input.get()))return {};
    auto length=file.size();
    if(length>(2ull<<30))return {};
    std::vector<uint8_t> sound;
    for(uint64_t at=0;at+32<=length;){
        std::array<uint8_t,32> h;
        if(file.read(at,h.data(),32)!=32)return {};
        const uint64_t size=uint64_t(be32(&h[4]))+8;
        if(size<32||size>length-at)break;
        if(!std::memcmp(h.data(),"@SFA",4)&&h[15]==0&&h[12]==channel){
            const auto head=8u+h[9],padding=be16(&h[10]);
            if(head<32||head+padding>size)return {};
            const size_t n=size-head-padding;
            if(n>1024*1024 || sound.size()+n>16u*1024*1024)return {};
            auto old=sound.size();sound.resize(old+n);
            if(n&&file.read(at+head,sound.data()+old,uint32_t(n))!=n)return {};
            if(!old&&n>=16){
                const auto frames=be32(sound.data()+12);
                if(frames&&frames<=48000u*240u)sound.reserve(((frames+31ull)/32)*36+4096);
            }
        }
        at+=size;
    }
    if(sound.size()<32||be16(sound.data())!=0x8000||sound[4]!=3||sound[5]!=18||
       sound[6]!=4||sound[7]!=2||be32(sound.data()+8)!=48000)return {};
    const auto head=4u+be16(sound.data()+2),samples=be32(sound.data()+12);
    if(head<20||head>sound.size()||!samples||samples>48000u*240u)return {};
    const size_t bytes=((samples+31ull)/32)*36;
    if(bytes>sound.size()-head)return {};
    Decoder decoder;if(!decoder.open(sound.data(),head))return {};
    auto clip=std::make_shared<Sound>();
    clip->pcm.reserve(size_t(samples+32)*2);
    for(size_t index=0;index<bytes;){
        auto n=std::min<size_t>(36*128,bytes-index);
        if(!decoder.decode(sound.data()+head+index,n,*clip))return {};
        index+=n;
    }
    if(clip->frames()<samples)return {};
    clip->pcm.resize(size_t(samples)*2);
    return clip;
}
void Play(std::shared_ptr<Sound> clip){
    std::lock_guard lock(busLock);
    playing=std::move(clip);
}
void Stop(){Play(nullptr);}
bool Write(float* bus,uint32_t frames){
    std::lock_guard lock(busLock);
    if(!playing)return false;
    auto& clip=*playing;
    auto at=clip.queued.load(std::memory_order_relaxed);
    for(unsigned n=0;n<frames;++n,++at){
        auto* dst=bus+n*6;
        dst[0]=at<clip.frames()?clip.pcm[at*2]/32768.f:0.f;
        dst[1]=at<clip.frames()?clip.pcm[at*2+1]/32768.f:0.f;
        std::fill_n(dst+2,4,0.f);
    }
    clip.queued.store(at,std::memory_order_release);
    return true;
}
}
