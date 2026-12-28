// Called after ECamera is copied to the rendering scene's own stack.
// Neither the camera controller, the actor nor its input state is rewritten.
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <immintrin.h>
#include "cpu/ppc_ops.h"
#include "core/log.h"
#include "next/camera_pose.h"
#ifndef GAMMA_VIEW_EMBEDDED
#include "next/community_view.hpp"
#endif

extern "C" void __imp__sub_825E3338(PPCContext&,uint8_t*);
namespace gamma_camera {
namespace {
constexpr unsigned viewOffset=176, poseOffset=240, vpOffset=304, projectionOffset=368;
constexpr unsigned perspectiveOffset=572,planeCountOffset=1152,eyeOffset=1156;
constexpr unsigned cameraSize=1256;
std::atomic<bool> inWorld{false};
const bool qa=std::getenv("GAMMA_QA_MUTE")!=nullptr;
float value(const uint8_t* p){return ppc_ldf32(p);}
float dot(const float* a,const float* b){
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
}
bool basis(const Pose& p){
    for(auto v:p.position)if(!std::isfinite(v))return false;
    const auto* r=p.right;
    const auto* u=p.up;
    const auto* f=p.forward;
    const float cross[]={r[1]*u[2]-r[2]*u[1],r[2]*u[0]-r[0]*u[2],r[0]*u[1]-r[1]*u[0]};
    return std::abs(dot(r,r)-1.f)<.025f && std::abs(dot(u,u)-1.f)<.025f &&
           std::abs(dot(f,f)-1.f)<.025f && std::abs(dot(r,u))<.025f &&
           std::abs(dot(u,f))<.025f && std::abs(dot(f,r))<.025f &&
           dot(cross,f)<-.97f;
}
bool unpack(const uint8_t* camera,Pose& out){
    // 825E3148 writes the perspective flag and 826BFA90 builds the row
    // projection with clip.w = -eye.z. Exclude all orthographic/UI surfaces.
    if(camera[perspectiveOffset]!=1 || value(camera+projectionOffset+44)!=-1.f ||
       value(camera+projectionOffset+60)!=0.f || !(value(camera+projectionOffset)>0) ||
       !(value(camera+projectionOffset+20)>0))return false;
    const auto* p=camera+poseOffset;
    if(value(p+12)!=0.f||value(p+28)!=0.f||value(p+44)!=0.f||value(p+60)!=1.f)return false;
    for(unsigned i=0;i<3;++i){
        out.right[i]=value(p+4*i);
        out.up[i]=value(p+16+4*i);
        out.forward[i]=-value(p+32+4*i);
        out.position[i]=value(p+48+4*i);
    }
    return basis(out);
}
void pack(uint8_t* p,const Pose& pose){
    for(unsigned i=0;i<3;++i){
        ppc_stf32(p+4*i,pose.right[i]);
        ppc_stf32(p+16+4*i,pose.up[i]);
        ppc_stf32(p+32+4*i,-pose.forward[i]);
        ppc_stf32(p+48+4*i,pose.position[i]);
    }
    ppc_stf32(p+12,0.f);ppc_stf32(p+28,0.f);ppc_stf32(p+44,0.f);ppc_stf32(p+60,1.f);
}
bool validResult(const uint8_t* camera,const Pose& pose){
    if(ppc_ld32(camera+planeCountOffset)!=6)return false;
    for(unsigned i=0;i<16;++i){
        if(!std::isfinite(value(camera+viewOffset+4*i))||
           !std::isfinite(value(camera+vpOffset+4*i)))return false;
    }
    for(unsigned i=0;i<3;++i){
        if(std::abs(value(camera+eyeOffset+4*i)-pose.position[i])>.01f)return false;
    }
    return true;
}
void observe(unsigned site,const uint8_t* c,bool valid,bool changed){
    static std::atomic<unsigned> seen{0};
    static std::atomic<unsigned> frames{0};
    const auto bit=1u<<(site+(changed?6:valid?3:0));
    const bool first=!(seen.load(std::memory_order_relaxed)&bit)&&!(seen.fetch_or(bit,std::memory_order_relaxed)&bit);
    if(!first&&(!changed||frames.fetch_add(1,std::memory_order_relaxed)%120))return;
    LOGR("PC world camera: pass=%u perspective=%u valid=%u changed=%u eye=%.3f %.3f %.3f forward=%.4f %.4f %.4f fov=%.2f clip=%.2f/%.2f planes=%u",
        site,unsigned(c[572]),unsigned(valid),unsigned(changed),
        double(value(c+288)),double(value(c+292)),double(value(c+296)),
        -double(value(c+272)),-double(value(c+276)),-double(value(c+280)),
        double(value(c+536)),double(value(c+564)),double(value(c+568)),ppc_ld32(c+1152));
}
}

// The update and draw entries are independent in the USA game. Never stop
// the display clock, GPU ownership, audio callbacks or title thread here.
// Arm the freeze only after the control layer has accepted a world camera.
bool skipUpdate(){
    if(!inWorld.load(std::memory_order_acquire))return false;
    if(!holdWorld()){
        inWorld.store(false,std::memory_order_release);
        return false;
    }
    if(qa){
        static std::atomic_flag seen=ATOMIC_FLAG_INIT;
        if(!seen.test_and_set())LOGR("PC world camera: simulation held, scene submissions continue");
    }
    return true;
}

void submit(PPCContext& ctx,uint8_t* base,uint32_t stack,unsigned site){
    if(!base||site>2||stack<0x11000u||(stack&15u)||stack>0xffffffffu-2480u)return;
    const uint32_t destination=stack+(site==1?112u:96u);
    // 821BD408 returns the address of the exact destination. Reject any
    // other invocation, especially a persistent scene owner or HUD matrix.
    if(uint32_t(ctx.r[3])!=destination || uint32_t(ctx.r[1])!=stack)return;
    auto* c=base+destination;
    Pose original{};
    if(!unpack(c,original)){if(qa)observe(site,c,false,false);return;}
    Pose desired=original;
    const bool photo=overridePose(original,desired)&&basis(desired);
    if(!photo)desired=original;
    const float lens=gamma_view::horizontal(value(c+projectionOffset),value(c+projectionOffset+20));
    if(!photo && lens==1.f){
        if(qa)observe(site,c,true,false);
        return;
    }
    bool changed=true;
    if(lens!=1.f||std::memcmp(&original,&desired,sizeof(Pose))){
        // The title builds a fresh inverse, view-projection, corners and
        // all six culling planes inside this copy. The layout also contains
        // owner metadata. Keep it intact and restore all bytes on rejection.
        uint8_t backup[cameraSize];
        std::memcpy(backup,c,sizeof(backup));
        // Change the projection BEFORE recomputing VP, corners and all six planes.
        // Work only on this submission's private camera. Scene owners stay intact.
        const float targetX=value(c+projectionOffset)*lens;
        if(lens!=1.f){
            ppc_stf32(c+projectionOffset,targetX);
            ppc_stf32(c+544,value(c+projectionOffset+20)/targetX);
        }
        pack(c+poseOffset,desired);
        auto child=ctx;
        child.r[3]=destination;
        child.r[4]=destination+poseOffset;
        const unsigned control=_mm_getcsr();
        __imp__sub_825E3338(child,base);
        _mm_setcsr(control);
        if(!validResult(c,desired)||std::abs(value(c+projectionOffset)-targetX)>.0001f){
            std::memcpy(c,backup,sizeof(backup));changed=false;
            if(qa){
                static std::atomic_flag seen=ATOMIC_FLAG_INIT;
                if(!seen.test_and_set())LOGR("PC world camera: rejected rebuilt frustum");
            }
        }
    }
    if(qa&&changed&&lens!=1.f){
        static std::atomic<unsigned> done{0};
        if(!(done.fetch_or(1u<<site)&(1u<<site)))
            LOGR("GAMMA wide pass=%u aspect=%.6f lens=%.6f planes=%u",site,
              double(value(c+projectionOffset+20)/value(c+projectionOffset)),double(lens),ppc_ld32(c+planeCountOffset));
    }
    if(photo&&changed&&!inWorld.load(std::memory_order_relaxed))inWorld.store(true,std::memory_order_release);
    if(qa)observe(site,c,true,changed);
}
}
