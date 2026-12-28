// Compare the native control adapter with the game's own view/projection
// and six-plane update on a private pose, with no executable or save loaded.
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <cassert>
#include <cstdio>
#include <array>
#include <algorithm>
#include <random>
#include "cpu/ppc_ops.h"
#include "core/log.h"
#undef LOGR
#define LOGR(...) ((void)0)
#include "camera_hook.cpp"
// GAME_MATRIX_METHODS

namespace gamma_camera {
bool accepted=true,running=false;
Pose requested{},seen{};
unsigned count=0;
bool overridePose(const Pose& original,Pose& desired){
    assert(!std::memcmp(&original,&desired,sizeof(Pose)));
    seen=original;++count;
    desired=requested;
    return accepted;
}
bool holdWorld(){return running;}
}

namespace {
using namespace gamma_camera;
float clip(const uint8_t* vp,const float* xyz,unsigned column){
    auto f=[&](unsigned row){return value(vp+16*row+4*column);};
    return xyz[0]*f(0)+xyz[1]*f(1)+xyz[2]*f(2)+f(3);
}
void projection(uint8_t* c){
    // 60-degree right-handed perspective with an aspect ratio of 16:9.
    constexpr float nearZ=3.f,farZ=3000.f;
    auto put=[&](int i,float v){ppc_stf32(c+i,v);};
    const float h=std::sqrt(3.f);
    put(368,h*9.f/16.f);put(388,h);
    put(408,farZ/(nearZ-farZ));put(412,-1.f);put(424,nearZ*farZ/(nearZ-farZ));
    put(536,60.f);put(540,farZ);put(544,16.f/9.f);
    put(564,nearZ);put(568,farZ);c[572]=1;
}
Pose shot(float yaw,float pitch,int i){
    float ca=std::cos(yaw),sa=std::sin(yaw),cp=std::cos(pitch),sp=std::sin(pitch);
    return {{-123.f+.43f*i,88.f+.01f*i,107.3f-.17f*i},
            {ca,0.f,sa},{-sa*sp,cp,ca*sp},{sa*cp,sp,-ca*cp}};
}
void verify(PPCContext& ctx,uint8_t* base,unsigned i,unsigned site){
    const uint32_t sp=uint32_t(ctx.r[1]),dest=sp+(site==1?112:96);
    auto* c=base+dest;
    std::memset(base+sp,0xcd,2480);
    std::memset(c,0,1256);
    projection(c);
    const auto original=shot(.2f,.15f,0);
    pack(c+240,original);
    ctx.r[3]=dest;ctx.r[4]=dest+240;
    __imp__sub_825E3338(ctx,base);
    assert(validResult(c,original));
    ctx.r[3]=dest;
    std::array<uint8_t,2480> before;
    std::memcpy(before.data(),base+sp,before.size());
    const auto context=ctx;
    auto unchanged=[&]{assert(!std::memcmp(base+sp,before.data(),before.size()));};
    accepted=false;
    submit(ctx,base,sp,site);unchanged();
    accepted=true;
    requested=original;requested.forward[0]=NAN;
    submit(ctx,base,sp,site);unchanged();
    requested=shot(i*.006f-1.6f,.68f*std::sin(float(i)*.017f),int(i));
    const auto n=count;
    c[572]=0;submit(ctx,base,sp,site);c[572]=1;
    submit(ctx,base,sp,3);
    submit(ctx,base,sp+16,site);
    assert(count==n);unchanged();
    submit(ctx,base,sp,site);
    assert(count==n+1&&!std::memcmp(&seen,&original,sizeof(Pose)));
    assert(!std::memcmp(&context,&ctx,sizeof(PPCContext)));
    assert(validResult(c,requested));
    auto* vp=c+304;
    float look[3],delta[3];
    for(int k=0;k<3;++k){
        look[k]=requested.position[k]+requested.forward[k]*20.f;
        delta[k]=look[k]+requested.right[k]*3.f;
    }
    const float w=clip(vp,look,3);
    assert(std::abs(w-20.f)<.003f&&std::abs(clip(vp,look,0))<.003f&&std::abs(clip(vp,look,1))<.003f);
    assert(clip(vp,delta,0)>2.f&&std::abs(clip(vp,delta,1))<.003f);
    auto* old=before.data()+dest-sp;
    assert(!std::memcmp(c+368,old+368,208));
    assert(std::memcmp(c+576,old+576,576));
    assert(std::memcmp(c+1156,old+1156,60));
    assert(!std::memcmp(base+sp,before.data(),dest-sp+176));
    assert(!std::memcmp(c+1256,old+1256,2480-(dest-sp)-1256));
    // Compare with a disjoint source matrix fed to the original engine.
    auto* expected=base+0x10000;
    std::memcpy(expected,old,1256);
    pack(base+0x20000,requested);
    PPCContext check=ctx;check.r[3]=0x10000;check.r[4]=0x20000;
    __imp__sub_825E3338(check,base);
    assert(!std::memcmp(c,expected,1256));
    running=true;assert(skipUpdate());
    running=false;assert(!skipUpdate());assert(!skipUpdate());
}
}
int main(int argc,char** argv){
    assert(argc==2);
    auto* base=static_cast<uint8_t*>(VirtualAlloc(nullptr,0x82f00000ull,MEM_RESERVE,PAGE_READWRITE));
    assert(base);
    assert(VirtualAlloc(base+0x10000,0x100000,MEM_COMMIT,PAGE_READWRITE));
    assert(VirtualAlloc(base+0x82000000u,0x100000,MEM_COMMIT,PAGE_READWRITE));
    assert(VirtualAlloc(base+0x82e10000u,0x40000,MEM_COMMIT,PAGE_READWRITE));
    auto* f=std::fopen(argv[1],"rb");assert(f);
    // INITIAL_CONSTANTS
    std::fclose(f);
    assert(ppc_ldf32(base+0x82000428)==1.f && ppc_ldf32(base+0x820005d0)==-1.f);
    PPCContext ctx{};ctx.r[1]=0x90000;
    gamma_camera::running=true;
    assert(!gamma_camera::skipUpdate());
    for(unsigned i=0;i<1024;++i)
        for(unsigned site=0;site<3;++site)verify(ctx,base,i,site);
    VirtualFree(base,0,MEM_RELEASE);
    std::puts("PASS 3072 engine camera comparisons, translated and rotated world poses, unmodified projection, inverse and six frustum planes, UI/malformed guards, simulation gate");
}
