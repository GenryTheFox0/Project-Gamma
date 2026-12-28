#pragma once
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

namespace gamma_fury {
inline constexpr uint64_t textures[]={0x9498f09649291cebull,0x635759a318c09fc2ull,0xe5fc7c0da5440aa9ull,
    0x555f35049a0f90f8ull,0x42403268963a49b8ull,0xb4ce7620150de1c9ull,0xb28c8fc581b54ea1ull};
inline constexpr uint64_t phaseKey(unsigned n){return 0xc7f7b10d00000000ull+n;}
inline unsigned bit(uint64_t k){
    for(unsigned i=0;i<7;i++)if(k==textures[i])return 1u<<i;
    return 0;
}
// Reserve distinct content IDs for the resident second set so a key press never flushes the HD cache.
inline constexpr uint64_t alt(uint64_t k){return k^0xee63f7411ba205e7ull;}
inline std::atomic<unsigned> loaded{0};
inline std::atomic<bool> requested{false},blocked{false},pauseTestPad{false};
inline std::atomic<bool> dismissTip{false},padRequest{false},inGame{false};
inline bool qa(){
    static const bool test=std::getenv("GAMMA_QA_MUTE")&&std::getenv("GAMMA_QA_FURY");
    return test;
}
void sound(bool recovery);
inline std::atomic<bool> recoverySound{false};
inline void key(){
    if(!inGame.load() || !(loaded.load()&0x0fu) || blocked.exchange(true))return;
    sound(recoverySound.load());
    requested=true;
    if(qa())std::fprintf(stderr,"FURY F7 down queued\n");
}
struct Mat {float v[3][4];};
extern const Mat clip[170][123];
struct Part {uint32_t count,size; unsigned char sig[12];unsigned char model,n,ids[31];};
extern const Part parts[15];
struct Play {
    bool red=false,active=false,reverse=false,prompt=false;
    float frame=0,weight=0;
    unsigned step=0;
    uint32_t seen=0,hero=0,age=0,mark=0;
    int ticks=0,lastTip=-60,off=0;
    Mat hip{},nextHip{}; unsigned anchor=0;bool pending=false,latched=false;
    std::chrono::steady_clock::time_point last{};
};
inline thread_local Play play;
struct Camera {float x=0,y=0,z=0,angle=0;std::atomic<bool> ready{false};};
inline Camera shot;
inline float smooth(float u){u=std::clamp(u,0.f,1.f);return u*u*(3.f-2.f*u);}
inline float read(const uint8_t* src) {
    uint32_t u;float f;std::memcpy(&u,src,4);u=__builtin_bswap32(u);std::memcpy(&f,&u,4);return f;
}
inline void write(uint8_t* dst,float f) {
    uint32_t u;std::memcpy(&u,&f,4);u=__builtin_bswap32(u);std::memcpy(dst,&u,4);
}
inline Mat matrix(const uint8_t* a){
    Mat m;
    for(int row=0;row<3;row++)for(int k=0;k<4;k++)m.v[row][k]=read(a+k*16+row*4);
    return m;
}
inline bool valid(const uint8_t* a){
    for(int i=0;i<3;i++)if(std::abs(read(a+16*i+12))>.001f)return false;
    return std::abs(read(a+60)-1.f)<.0001f;
}
// The guest's matrices stay read-only. Our 3x4 action is in bind-model coordinates.
// Keep the original hip as the world transform; legs retain the game's gait and foot contact.
template<class State,class Args>
const State& apply(const State& src,const Args& args,bool prepare=false){
    if(!args.streams||!src.vs||!src.consts||src.vs->info.fetches.empty())return src;
    const auto& f=args.streams[0];
    if(!f.data||f.first||f.size<12)return src;
    const Part* mesh=nullptr;
    auto& p=play;
    for(const auto& part:parts) {
        if(args.count!=part.count||f.size!=part.size)continue;
        if(std::memcmp(f.data,part.sig,12)){
            // The close-up face stream may receive a lip morph. Only accept that stream
            // alongside a confirmed front-end body with its unique stride and count.
            if(part.count!=4557 || p.seen!=2 || f.fetch.stride!=40)continue;
        }
        if(part.count==4239&&p.hero&&p.hero!=part.model)continue;
        mesh=&part;break;
    }
    if(!mesh)return src;
    const auto& part=*mesh;
    auto* palette=src.consts+21*16;
    if(!valid(palette))return src;
    if(args.count!=4239)p.seen=part.model;
    for(unsigned i=0;i<part.n;i++)if(part.ids[i]==1){
        const auto* a=palette+i*64;
        if(valid(a)){
            // The front-end draws one large piece before the hip is supplied. Latch
            // one root for the whole next frame, including the depth-only draws.
            if(part.model==2){p.nextHip=matrix(a);p.pending=true;}
            else if(p.seen==1&&!p.latched){p.hip=matrix(a);p.anchor=1;p.latched=true;}
        }
        break;
    }
    if(qa()&&p.active)p.mark|=1u<<unsigned(mesh-parts);
    if(prepare||part.model!=1||!p.active||p.weight<=0.f||p.anchor!=part.model)return src;
    static thread_local State local;
    alignas(16) static thread_local uint8_t buf[8192];
    local=src;std::memcpy(buf,src.consts,sizeof(buf));local.consts=buf;
    int t=std::clamp(int(p.frame),0,p.reverse?71:95);
    float u=std::clamp(p.frame-t,0.f,1.f);
    if(p.reverse)t+=97;
    for(unsigned j=0;j<part.n;j++){
        unsigned id=part.ids[j];
        const uint8_t* before=palette+64*j;
        auto* dest=buf+21*16+64*j;
        Mat m=matrix(before);
        auto& start=clip[t][id];auto& end=clip[t+1][id];
        for(int col=id<20?3:0;col<4;col++){
            float v[3];
            for(int i=0;i<3;i++)v[i]=start.v[i][col]+u*(end.v[i][col]-start.v[i][col]);
            for(int r=0;r<3;r++){
                auto* h=p.hip.v[r];
                float dst=h[0]*v[0]+h[1]*v[1]+h[2]*v[2];
                float srcval=m.v[r][col];
                if(col==3)dst+=(id<20?srcval:h[3]);
                write(dest+col*16+r*4,srcval+p.weight*(dst-srcval));
            }
        }
    }
    return local;
}
// Executed once at the presentation boundary. All passes in one frame see identical state.
template<class Post>
bool present(Post post){
    auto& p=play;
    const auto now=std::chrono::steady_clock::now();
    if(p.pending&&p.seen==2){p.hip=p.nextHip;p.anchor=2;}
    p.pending=false;
    if(p.seen){
        if(p.seen!=p.hero){p.hero=p.seen;p.age=0;}
        p.age++;
    }
    if(p.seen){inGame.store(p.hero==1);p.off=0;}
    else if(p.off<8&&++p.off==8)inGame=false;
    const bool test=qa();
    static const bool movie=qa()&&std::getenv("GAMMA_QA_MOVIE");
    bool capture=false;
    if(test){
        static const int subject=std::atoi(std::getenv("GAMMA_QA_FURY"));
        static const int delay=std::getenv("GAMMA_QA_FURY_WAIT")?std::atoi(std::getenv("GAMMA_QA_FURY_WAIT")):155;
        if(p.seen&&p.age==1)std::fprintf(stderr,"FURY mesh model=%u enabled=%x\n",p.hero,loaded.load());
        if(p.hero==subject){
            if(p.ticks>=14 || subject==2)pauseTestPad=true;
            if(subject==1){
                static const int pages=std::getenv("GAMMA_QA_PAGES")?std::atoi(std::getenv("GAMMA_QA_PAGES")):2;
                if(pages==0){
                    if(p.prompt&&p.ticks>65&&p.ticks<delay-140&&p.ticks-p.lastTip>60){
                        p.lastTip=p.ticks;
                        std::fprintf(stderr,"FURY dismiss tip t=%d\n",p.ticks);
                    }
                    dismissTip=(p.ticks-p.lastTip)<8;
                }else {
                    const int phase=p.ticks-150;
                    dismissTip=(phase>=0 && phase/55<pages && phase%55<9);
                }
            }
            if(p.seen && p.ticks==delay-100 && p.anchor==subject){
                const auto& m=p.hip.v;
                shot.x=m[0][3];shot.y=m[1][3];shot.z=m[2][3];shot.angle=std::atan2(m[0][2],m[2][2]);
                std::fprintf(stderr,"FURY base %.3f %.3f %.3f yaw %.3f\n",shot.x,shot.y,shot.z,shot.angle);
                if(subject==1&&std::getenv("GAMMA_QA_FURY_CAM"))shot.ready.store(true,std::memory_order_release);
            }
            if(p.seen)++p.ticks;
            if(p.seen&&(p.ticks==delay||p.ticks==delay+(movie?144:246)))post();
            int i=p.ticks-delay;
            if(p.seen&&i>=-40&&i<=(movie?247:400)){
                if(movie||(i%12==0||i==41||i==48))capture=true;
                if(i%12==0)std::fprintf(stderr,"FURY t=%d clip=%.2f red=%u parts=%04x\n",i,p.frame,unsigned(p.red),p.mark);
            }
        }
    }
    if(requested.exchange(false)){
        p.active=true;p.reverse=p.red;p.frame=0;
    }else if(p.active){
        float dt=movie?1.f/30.f:std::clamp(std::chrono::duration<float>(now-p.last).count(),0.f,0.10f);
        p.frame+=dt*30.f;
        if(p.frame>=(p.reverse?72.f:96.f)){
            p.active=false;p.red=!p.reverse;p.frame=p.reverse?72.f:96.f;recoverySound.store(p.red);blocked=false;
            if(test)std::fprintf(stderr,"FURY complete red=%d\n",int(p.red));
        }else p.red=p.reverse?p.frame<32.f:p.frame>=37.f;
    }
    const float color=p.reverse?1.f-smooth((p.frame-12.f)/40.f):smooth((p.frame-17.f)/37.f);
    p.step=unsigned(std::clamp(color*33.f+.5f,0.f,33.f));
    p.weight=smooth(p.frame/12.f)*smooth(((p.reverse?72.f:96.f)-p.frame)/17.f);
    p.seen=p.mark=0;p.latched=false;p.prompt=false;p.last=now;return capture;
}
}


