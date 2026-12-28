#include "media_sound.h"
#include <cstdio>
#include <cmath>
#include <array>
int main(int argc,char** argv){
    int failed=0;
    for(int i=1;i<argc;++i){
        auto clip=gamma_media::LoadSound(argv[i],0);
        if(!clip){printf("failed %s\n",argv[i]);++failed;continue;}
        double squares=0;int peak=0;
        for(auto v:clip->pcm){peak=std::max(peak,std::abs(int(v)));squares+=double(v)*v;}
        printf("%s %llu frames peak=%d rms=%.3f\n",argv[i],(unsigned long long)clip->frames(),peak,std::sqrt(squares/clip->pcm.size())/32768.);
        gamma_media::Play(clip);std::array<float,256*6> bus{};
        for(uint64_t j=0;j<clip->frames()+256;j+=256){
            if(!gamma_media::Write(bus.data(),256))return 2;
            for(int t=0;t<256;++t)for(int c=0;c<6;++c){
                auto expected=c<2&&j+t<clip->frames()?clip->pcm[2*(j+t)+c]/32768.f:0.f;
                if(expected!=bus[6*t+c])return 3;
            }
        }
        gamma_media::Stop();if(gamma_media::Write(bus.data(),256))return 4;
    }
    return failed;
}
