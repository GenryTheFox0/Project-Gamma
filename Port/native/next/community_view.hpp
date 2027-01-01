#pragma once
#include <atomic>
#include <cmath>
#include <cstdint>

namespace gamma_view {
constexpr float standard=16.f/9.f;
inline std::atomic<float> sceneAspect{standard};
inline bool laptop(double width,double height) noexcept {
    return height>0 && std::abs(width-height*1.6)<=1.0;
}
// UI and pointer functions use the same safe rectangle, even on a 32:9 desktop.
inline double ratio(bool wide,double width,double height) noexcept {
    if(!wide)return 4./3.;
    return laptop(width,height)?width/height:16./9.;
}
inline float output(bool wide,unsigned w,unsigned h) noexcept {
    if(wide&&h&&double(w)/h>16./9.+.003 && double(w)/h<=4.0)
        return float(w)/float(h);
    return float(ratio(wide,w,h));
}
inline float scanout(bool wide,unsigned w,unsigned h) noexcept {
    const float a=output(wide,w,h);
    sceneAspect.store(a,std::memory_order_relaxed);
    return a;
}
inline float horizontal(float projectionX,float projectionY) noexcept {
    const float a=sceneAspect.load(std::memory_order_relaxed);
    if(a==standard||a<=1.4f||!(projectionX>0.f && projectionY>0.f))return 1.f;
    float original=projectionY/projectionX;
    return std::abs(original-standard)<.025f?original/a:1.f;
}
// Only original HUD, Scaleform and video quads. Never compress world geometry,
// shadow maps or the full-screen HDR composite. Scissors include the map's clip.
inline bool overlay(uint64_t vs,uint64_t ps) noexcept {
    // Several game programs translate to the same host shader. Cover the
    // clipped map, its stencil geometry and the unmasked ring as a unit.
    switch(vs){
    case 0x8d455e4b5ecbe991ull: case 0xc34fdd615b8b73a5ull:
    case 0x77837491b1df1651ull: case 0x84d6b67d137568f3ull:
    case 0x8074ab801a7f8d7cull: case 0x830b64db14e9c798ull:
    case 0xb462459aafbd8985ull: case 0x044e5141f1c558a6ull:
    case 0x57bc65bd60982f98ull: case 0xf005992ae5964decull:
    case 0xf69d0744ca2badd7ull: return true;
    default: break;
    }
    return ps==0x81db42ba72d0acd2ull||ps==0x724b1165be3487c7ull||
           ((vs==0x4d391b85e5f658f7ull||vs==0x105b1d1231a9d70cull)&&
                (ps==0xfa8d9eebb5b8e9dbull||ps==0xad0769f1c8b69686ull));
}
inline std::atomic<bool> mapOpen{false};
template<class Rect>
inline void mapEdges(Rect& sc,unsigned w,unsigned h) noexcept {
    if(!mapOpen.load(std::memory_order_relaxed)||sceneAspect.load(std::memory_order_relaxed)<=standard)return;
    const auto inset=long(std::lround((float(w)-float(h)*standard)*.5f));
    if(inset>0){sc.left=inset;sc.right=long(w)-inset;}
}
// Scale the left and right edges by k and move them by left.
template<class Rect>
inline void squeeze(Rect& sc,float left,float k) noexcept {
    sc.left=long(std::floor(left+sc.left*k));
    sc.right=long(std::ceil(left+sc.right*k));
}
template<class Rect>
inline void radarClear(Rect& sc,unsigned width,float scale) noexcept {
    const float a=sceneAspect.load(std::memory_order_relaxed);
    if(a<=standard||width!=1280)return;
    const float k=standard/a;
    squeeze(sc,std::ceil(width*scale)*(1.f-k)*.5f,k);
}
template<class State,class Rect>
inline void center(const State& s,unsigned width,float& left,float& extent,Rect& sc,bool equivalent=false) noexcept {
    const float a=sceneAspect.load(std::memory_order_relaxed);
    if(a<=standard||width!=1280||!s.vs||(!equivalent&&!overlay(s.vs->hash,s.ps?s.ps->hash:0)))return;
    const float scale=standard/a;
    const float newWidth=extent*scale;
    left+=(extent-newWidth)*.5f;
    extent=newWidth;
    squeeze(sc,left,scale);
}
}

