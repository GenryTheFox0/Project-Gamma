#include "media_video.hpp"
#include "media_sound.h"
#include <vector>
#include <cstdio>
int main(int argc,char** argv){
    unsigned bad=0;
    for(int i=1;i<argc;++i){
        gamma_media::Decoder film;
        if(!film.open(argv[i])||film.frames<=0){++bad;printf("Open failed %s\n",argv[i]);continue;}
        const int w=film.decoder->width,h=film.decoder->height;
        auto initial=film.frames;
        std::vector<uint8_t> pixels(size_t(w)*h*4);
        unsigned tracks=0;
        for(unsigned j=0;j<film.file->nb_streams;++j)
            tracks+=film.file->streams[j]->codecpar->codec_type==AVMEDIA_TYPE_AUDIO;
        bool okay=true;
        for(unsigned j=0;j<tracks;++j){
            auto clip=gamma_media::LoadSound(argv[i],j);
            if(!clip||!clip->frames()){okay=false;fprintf(stderr,"audio %s %u failed\n",argv[i],j);}
        }
        for(unsigned n=0;n<film.frames&&n<100000;++n){
            if(!film.output(pixels.data(),uint32_t(pixels.size()),w*4,n,w,h)||film.shown!=n){okay=false;break;}
        }
        okay=okay&&film.done&&film.shown==film.frames-1;
        printf("%s %s header=%lld displayed=%lld audio=%u\n",okay?"ok":"failed",argv[i],
            static_cast<long long>(initial),static_cast<long long>(film.shown+1),tracks);
        fflush(stdout);if(!okay)++bad;
    }
    return bad?1:0;
}
