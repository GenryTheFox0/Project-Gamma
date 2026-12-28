#pragma once
#include <atomic>
#include <cmath>

namespace gamma_view {
inline std::atomic<bool> taller{false};
inline bool laptop(double width,double height) noexcept {
    return height>0 && std::abs(width-height*1.6)<=1.0;
}
inline double ratio(bool wide,double width,double height) noexcept {
    if(!wide)return 4./3.;
    return laptop(width,height)?width/height:16./9.;
}
inline float scanout(bool wide,unsigned width,unsigned height) noexcept {
    taller.store(wide&&laptop(width,height),std::memory_order_relaxed);
    return float(ratio(wide,width,height));
}
// Keep the game's vertical field of view. A 16:10 screen sees a narrower
// world frustum. The original, wider visibility test is conservative.
inline float horizontal(float projectionX,float projectionY) noexcept {
    if(!taller.load(std::memory_order_relaxed)||!(projectionX>0.f&&projectionY>0.f))return 1.f;
    float original=projectionY/projectionX;
    return std::abs(original-16.f/9.f)<.025f?original/1.6f:1.f;
}
}
